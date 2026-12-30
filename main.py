"""Supplement Hub. Flask entrypoint for local development and Vercel."""

import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, g, redirect, render_template, request, url_for
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from sqlalchemy.pool import NullPool
from werkzeug.exceptions import HTTPException

import snapshots
import social
from accounts import accounts
from management import management
from models import Account, Product, categories, db, initialize, statuses
from orders import orders

load_dotenv(Path(__file__).with_name(".env"), interpolate=False)
login = LoginManager()
login.login_view = "accounts.login"
login.login_message = "Sign in to continue."


@login.user_loader
def load_account(key):
    try:
        uid, revision = map(int, key.split("."))
    except (ValueError, AttributeError):
        return None
    user = db.session.get(Account, uid)
    return user if user and user.enabled and user.revision == revision else None


def create_app(settings=None):
    hosted = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
    uri = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or ""
    secret = os.getenv("SECRET_KEY", "")
    password = os.getenv("ADMIN_PASSWORD_HASH", "")
    if uri.startswith(("postgres://", "postgresql://")):
        uri = "postgresql+psycopg://" + uri.split("://", 1)[1]
    remote = uri.startswith("postgresql+psycopg://")
    store = (settings or {}).get("DEMO_STORE") or (
        snapshots.configured_store() if hosted and not remote else None
    )
    # No personal data or orders on an unconfigured serverless deployment.
    preview = hosted and not (
        (remote or store)
        and len(secret) >= 32
        and password.startswith(("scrypt:", "pbkdf2:"))
    )
    if preview:
        uri, password = "sqlite://", ""
    app = Flask(__name__, static_folder="public", static_url_path="")
    app.config.update(
        SECRET_KEY=secret or secrets.token_urlsafe(48),
        SQLALCHEMY_DATABASE_URI=uri or "sqlite:///store.db",
        SQLALCHEMY_ENGINE_OPTIONS={
            "poolclass": NullPool,
            "connect_args": {"prepare_threshold": None, "connect_timeout": 10},
        }
        if remote and not preview
        else {},
        ADMIN_PASSWORD_HASH=password,
        PREVIEW=preview,
        SESSION_COOKIE_SECURE=hosted,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        MAX_CONTENT_LENGTH=3 * 1024 * 1024,
        WTF_CSRF_TIME_LIMIT=10800,
    )
    if store and not preview:
        app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite:////tmp/hub-request.db",
            SQLALCHEMY_ENGINE_OPTIONS=snapshots.snapshot_options(),
            DEMO=True,
        )
    social.configure(app)
    if settings:
        app.config.update(settings)
    db.init_app(app)
    login.init_app(app)
    if app.config.get("DEMO"):
        snapshots.install(app, store)

    @app.before_request
    def prepare():
        if request.endpoint in ("static", None):
            return
        if app.config["PREVIEW"] and (
            request.method not in ("GET", "HEAD", "OPTIONS")
            or request.blueprint in ("accounts", "orders", "management", "social")
        ):
            return render_template("preview.html", catalog=[]), 503
        initialize()

    CSRFProtect(app)
    app.register_blueprint(social.bp)
    app.register_blueprint(accounts)
    app.register_blueprint(orders)
    app.register_blueprint(management)

    @app.after_request
    def protect(resp):
        resp.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "same-origin",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            }
        )
        social.headers(resp)
        if request.endpoint != "static":
            resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.template_filter("money")
    def money(value, currency="EGP"):
        if currency == "USD":
            return f"${value // 100:,}.{value % 100:02}"
        extra = f".{value % 100:02}" if value % 100 else ""
        return f"EGP {value // 100:,}{extra}"

    def products():
        if "products" not in g:
            g.products = db.session.scalars(
                db.select(Product)
                .filter_by(active=True, currency="EGP")
                .order_by(Product.id)
            ).all()
        return g.products

    @app.context_processor
    def store_context():
        return {
            "categories": categories,
            "statuses": statuses,
            "preview": app.config["PREVIEW"],
            "catalog": [p.public() for p in products()] if g.get("store_ready") else [],
        }

    @app.get("/")
    def home():
        all_products = products()
        reps = {
            c: next((p for p in all_products if p.category == c), None)
            for c in categories
        }
        picks = [p for p in reps.values() if p and p.stock]
        return render_template(
            "home.html",
            reps=reps,
            hero=[
                p
                for n in (97, 99, 92)
                for p in all_products
                if p.image == f"/products/egypt-{n}.webp" and p.stock
            ],
            brand_count=len({p.brand for p in all_products}),
            picks=(picks + [p for p in all_products if p.stock and p not in picks])[:4],
        )

    @app.get("/shop")
    @app.get("/wishlist")
    def shop():
        return render_template(
            "shop.html", items=products(), saved=request.path == "/wishlist"
        )

    @app.get("/product/<int:id>")
    def product(id):
        p = db.first_or_404(db.select(Product).filter_by(id=id, active=True))
        others = [i for i in products() if i.id != id]
        return render_template(
            "product.html",
            p=p,
            related=sorted(others, key=lambda i: i.category != p.category)[:4],
        )

    @app.get("/cart")
    def cart():
        return render_template("cart.html")

    @app.get("/privacy")
    def privacy():
        return render_template("privacy.html")

    @app.get("/about")
    def about():
        return render_template("about.html")

    @app.get("/favicon.ico")
    def favicon():
        return redirect(url_for("static", filename="mark.svg"))

    @app.errorhandler(HTTPException)
    def http_error(e):
        return render_template(
            "error.html",
            code=e.code,
            message={
                400: "This form may have expired. Refresh the page and try again.",
                403: "You don’t have permission to open this page.",
                404: "We couldn’t find this page.",
                413: "Choose a smaller image. The maximum upload size is 2 MB.",
                429: "Too many attempts. Please try again in 15 minutes.",
            }.get(e.code, e.name),
        ), e.code

    return app


app = create_app()
if __name__ == "__main__":
    app.run()
