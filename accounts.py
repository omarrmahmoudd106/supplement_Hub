import hashlib
import re
import time

from flask import Blueprint, abort, flash, redirect, render_template, request, session
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from models import Account, LoginLimit, db
from social import options

accounts = Blueprint("accounts", __name__)


def field(name):
    return request.form.get(name, "").strip()


def valid_phone(value):
    return (
        len(value) <= 24
        and re.fullmatch(r"\+?[0-9 ().-]+", value)
        and 7 <= len(re.sub(r"\D", "", value)) <= 15
    )


def throttle(identifier):
    """Use a database-backed, time-bounded counter, including across cold starts."""
    key = hashlib.sha256(identifier.encode()).hexdigest()
    now = int(time.time())
    db.session.execute(db.delete(LoginLimit).where(LoginLimit.since <= now - 900))
    hits = db.session.get(LoginLimit, key, with_for_update=True, populate_existing=True)
    if hits:
        if hits.count >= 10:
            abort(429)
        hits.count += 1
    else:
        db.session.add(LoginLimit(bucket=key, since=now))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(429)
    return key


@accounts.route("/signup", methods=["GET", "POST"])
@accounts.route("/login", methods=["GET", "POST"])
def login():
    signup = request.path == "/signup"
    dest = "/checkout" if request.args.get("next") == "/checkout" else "/dashboard"
    if current_user.is_authenticated:
        return redirect(dest)
    if request.method == "POST":
        identity = field("username").lower()
        email = field("email").lower()
        password = request.form.get("password", "")
        if not identity or len(identity) > 254 or not 1 <= len(password) <= 128:
            abort(400)
        if signup:
            if not re.fullmatch(r"[a-z0-9_]{3,40}", identity) or identity == "admin":
                flash(
                    "Choose a different username with 3–40 letters, numbers or underscores.",
                    "error",
                )
            elif len(email) > 254 or not re.fullmatch(
                r"[^\s@]+@[^\s@]+\.[^\s@]+", email
            ):
                flash("Enter a valid email address.", "error")
            elif len(password) < 10:
                flash("Use at least 10 characters for your password.", "error")
            else:
                user = Account(
                    username=identity,
                    email=email,
                    password=generate_password_hash(password),
                )
                db.session.add(user)
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    flash("This username or email is already registered.", "error")
                else:
                    session.clear()
                    login_user(user)
                    return redirect(dest)
        else:
            user = db.session.scalar(
                db.select(Account).where(
                    (Account.username == identity) | (Account.email == identity)
                )
            )
            key = throttle(user.username if user else identity)
            if (
                user
                and user.enabled
                and user.password
                and check_password_hash(user.password, password)
            ):
                db.session.execute(
                    db.delete(LoginLimit).where(LoginLimit.bucket == key)
                )
                db.session.commit()
                session.clear()
                login_user(user)
                session.permanent = True
                return redirect(dest)
            flash("Check your sign-in details or contact the store owner.", "error")
    return render_template(
        "auth.html", signup=signup, dest=dest, providers=options(dest)
    )


@accounts.post("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect("/")


@accounts.get("/dashboard")
@login_required
def dashboard():
    return redirect(
        {"admin": "/admin", "seller": "/seller"}.get(current_user.role, "/orders")
    )


@accounts.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        if field("action") == "password":
            if current_user.identity:
                abort(403)
            new = request.form.get("new_password", "")
            if not check_password_hash(
                current_user.password, request.form.get("old_password", "")
            ):
                flash("Your current password was incorrect.", "error")
            elif not 12 <= len(new) <= 128:
                flash("Choose a password with 12–128 characters.", "error")
            else:
                current_user.password = generate_password_hash(new)
                current_user.revision += 1
                db.session.commit()
                logout_user()
                session.clear()
                flash("Password changed. Sign in again.")
                return redirect("/login")
        else:
            if (
                len(field("full_name")) > 90
                or len(field("address")) > 400
                or (field("phone") and not valid_phone(field("phone")))
            ):
                flash("Check the contact details and try again.", "error")
            else:
                current_user.full_name = field("full_name")
                current_user.address = field("address")
                current_user.phone = field("phone")
                db.session.commit()
                flash("Delivery details saved.")
        return redirect("/profile")
    return render_template("profile.html")
