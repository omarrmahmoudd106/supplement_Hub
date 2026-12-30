import json
import secrets

from flask import Blueprint, abort, flash, redirect, render_template, request, session
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from accounts import field, valid_phone
from models import Product, Purchase, db, statuses

orders = Blueprint("orders", __name__)


def parse_lines(data):
    rows = json.loads(data)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 80:
        raise ValueError
    lines = {}
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) != 3
            or any(type(v) is not int for v in row)
        ):
            raise ValueError
        pid, qty, price = row
        if (
            pid in lines
            or not 0 < pid < 2**31
            or not 1 <= qty <= 99
            or not 0 < price < 2**31
        ):
            raise ValueError
        lines[pid] = (qty, price)
    return lines


def reserve(lines):
    snapshots = []
    total = 0
    # Acquire stock in a consistent order. Any failed condition rolls back every line.
    for pid, (qty, price) in sorted(lines.items()):
        result = db.session.execute(
            db.update(Product)
            .where(
                Product.id == pid,
                Product.active.is_(True),
                Product.currency == "EGP",
                Product.stock >= qty,
                Product.cents == price,
            )
            .values(stock=Product.stock - qty)
        )
        if result.rowcount != 1:
            raise ValueError
        product = db.session.get(Product, pid)
        total += product.cents * qty
        snapshots.append(
            {
                "id": pid,
                "qty": qty,
                "name": product.name,
                "cents": product.cents,
                "brand": product.brand,
                "currency": product.currency,
                "pack": product.spec["pack"] if product.spec else "",
                "flavor": product.spec["flavor"] if product.spec else "",
            }
        )
    return snapshots, total


@orders.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    if request.method == "GET":
        session.setdefault("receipt", secrets.token_urlsafe(24))
        return render_template("checkout.html")
    receipt = field("receipt")
    if not receipt or receipt != session.get("receipt"):
        abort(400)
    full_name, phone, address = field("full_name"), field("phone"), field("address")
    if not (
        2 <= len(full_name) <= 90 and 8 <= len(address) <= 400 and valid_phone(phone)
    ):
        flash("Check the name, phone and full delivery address.", "error")
        return render_template("checkout.html"), 422
    try:
        lines = parse_lines(field("cart"))
        snapshots, total = reserve(lines)
        purchase = Purchase(
            buyer=current_user.id,
            lines=snapshots,
            receipt=receipt,
            total=total,
            phone=phone,
            full_name=full_name,
            address=address,
        )
        db.session.add(purchase)
        db.session.commit()
    except (ValueError, IntegrityError, RecursionError):
        db.session.rollback()
        purchase = db.session.scalar(
            db.select(Purchase).filter_by(receipt=receipt, buyer=current_user.id)
        )
        if not purchase:
            flash(
                "Your cart changed or an item sold out. Review the quantities and prices.",
                "error",
            )
            return redirect("/cart")
    session.pop("receipt", None)
    session["placed"] = purchase.id
    return redirect(f"/order/{purchase.id}")


@orders.get("/orders")
@login_required
def history():
    rows = db.session.scalars(
        db.select(Purchase)
        .filter_by(buyer=current_user.id)
        .order_by(Purchase.id.desc())
    ).all()
    return render_template("orders.html", rows=rows)


def accessible_order(id):
    order = db.get_or_404(Purchase, id)
    if order.buyer != current_user.id and current_user.role != "admin":
        abort(404)
    return order


@orders.get("/order/<int:id>")
@login_required
def detail(id):
    return render_template(
        "order.html",
        order=accessible_order(id),
        placed=session.pop("placed", None) == id,
    )


@orders.post("/order/<int:id>/status")
@login_required
def change(id):
    order = accessible_order(id)
    previous = order.status
    new = field("status")
    if new not in statuses[previous] or (
        current_user.role != "admin" and (previous, new) != ("Pending", "Cancelled")
    ):
        abort(403)
    result = db.session.execute(
        db.update(Purchase)
        .where(Purchase.id == id, Purchase.status == previous)
        .values(status=new)
    )
    if result.rowcount != 1:
        db.session.rollback()
        flash("The status has already changed. Review the current order.", "error")
    else:
        if new == "Cancelled":
            for line in order.lines:
                db.session.execute(
                    db.update(Product)
                    .where(Product.id == line["id"])
                    .values(stock=Product.stock + line["qty"])
                )
        db.session.commit()
        flash(f"Order updated to {new.lower()}.")
    return redirect(f"/order/{id}")
