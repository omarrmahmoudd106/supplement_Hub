import re
from decimal import Decimal
from functools import wraps
from io import BytesIO

from flask import Blueprint, Response, abort, flash, redirect, render_template, request
from flask_login import current_user, login_required
from PIL import Image, ImageOps

from accounts import field
from models import Account, Product, Purchase, categories, db

management = Blueprint("management", __name__)


def staff(func):
    @wraps(func)
    @login_required
    def checked(*args, **kwargs):
        if current_user.role not in ("seller", "admin"):
            abort(403)
        return func(*args, **kwargs)

    return checked


def managed_product(id):
    p = db.get_or_404(Product, id)
    if current_user.role != "admin" and current_user.id != p.owner:
        abort(403)
    return p


@management.get("/seller")
@management.get("/admin")
@staff
def dashboard():
    admin = current_user.role == "admin"
    if not admin and request.path == "/admin":
        abort(403)
    query = db.select(Product).order_by(Product.id.desc())
    if not admin:
        query = query.filter_by(owner=current_user.id)
    items = db.session.scalars(query).all()
    users = (
        db.session.scalars(db.select(Account).order_by(Account.id.desc())).all()
        if admin
        else []
    )
    orders = (
        db.session.scalars(db.select(Purchase).order_by(Purchase.id.desc())).all()
        if admin
        else []
    )
    return render_template(
        "dashboard.html", items=items, users=users, rows=orders, admin=admin
    )


@management.post("/admin/users/<int:id>")
@staff
def update_user(id):
    if current_user.role != "admin":
        abort(403)
    user = db.get_or_404(Account, id)
    if user.role == "admin":
        abort(403)
    if field("action") == "toggle":
        user.enabled = not user.enabled
    elif field("role") in ("buyer", "seller"):
        user.role = field("role")
    else:
        abort(400)
    if not user.enabled or user.role != "seller":
        db.session.execute(
            db.update(Product).where(Product.owner == id).values(active=False)
        )
    user.revision += 1
    db.session.commit()
    flash("Account updated.")
    return redirect("/admin#users")


def convert_upload(file):
    raw = file.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        abort(413)
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as src:
            if src.width * src.height > 12_000_000 or src.is_animated:
                raise ValueError
            img = ImageOps.exif_transpose(src).convert("RGBA")
            img.thumbnail((1000, 1000))
            buf = BytesIO()
            img.save(buf, format="WEBP", quality=87)
            return buf.getvalue()
    except (Image.DecompressionBombError, OSError, ValueError, SyntaxError) as exc:
        raise ValueError(
            "Use a still JPG, PNG or WebP image up to 12 megapixels."
        ) from exc


@management.route("/add_product", methods=["GET", "POST"])
@management.route("/edit_product/<int:id>", methods=["GET", "POST"])
@staff
def edit(id=None):
    p = managed_product(id) if id else None
    if request.method == "POST":
        try:
            if not (
                1 <= len(field("name")) <= 110
                and 1 <= len(field("brand")) <= 70
                and 1 <= len(field("description")) <= 1800
                and field("category") in categories
            ):
                raise ValueError("Check the brand, name, category and description.")
            if (
                not re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,2})?", field("price"))
                or Decimal(field("price")) <= 0
            ):
                raise ValueError(
                    "Enter a positive price with up to two decimal places."
                )
            if not re.fullmatch("[0-9]{1,6}", field("stock")):
                raise ValueError("Enter a whole stock quantity up to 999999.")
            upload = request.files.get("image")
            if not upload and not p:
                raise ValueError("Choose a product image.")
            photo = convert_upload(upload) if upload else None
            if p:
                # Do not overwrite a stock reduction that occurred while this form was open.
                locked = db.session.scalar(
                    db.select(Product)
                    .filter_by(id=id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                if str(locked.stock) != field("original"):
                    flash(
                        "Stock changed while editing. Reloaded the latest quantity.",
                        "error",
                    )
                    return redirect(f"/edit_product/{id}")
            else:
                p = Product(owner=current_user.id, image="")
                db.session.add(p)
            # A changed product or price must not inherit another listing's source.
            if photo or (p.name, p.brand, p.category, p.cents) != (
                field("name"),
                field("brand"),
                field("category"),
                int(Decimal(field("price")) * 100),
            ):
                p.spec = None
            p.currency = "EGP"
            p.name, p.brand, p.category = (
                field("name"),
                field("brand"),
                field("category"),
            )
            p.description = field("description")
            p.cents = int(Decimal(field("price")) * 100)
            p.stock = int(field("stock"))
            db.session.flush()
            if photo:
                p.photo = photo
                p.image = f"/media/{p.id}.webp"
            db.session.commit()
            flash("Product saved.")
            return redirect("/dashboard")
        except ValueError as exc:
            flash(str(exc), "error")
    return render_template("edit.html", p=p)


@management.post("/product/<int:id>/visibility")
@staff
def visibility(id):
    p = managed_product(id)
    if p.currency != "EGP":
        flash("Set a new EGP price before publishing this archived USD item.", "error")
        return redirect(f"/edit_product/{p.id}")
    p.active = not p.active
    db.session.commit()
    flash("Product published." if p.active else "Product archived.")
    return redirect("/dashboard")


@management.get("/media/<int:id>.webp")
def media(id):
    p = db.get_or_404(Product, id)
    if not p.active:
        if not current_user.is_authenticated:
            abort(404)
        managed_product(id)
    if not p.photo:
        abort(404)
    return Response(p.photo, mimetype="image/webp")
