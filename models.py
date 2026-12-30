"""Store data. Money is integer US cents. Order lines retain the price and title."""

import json
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from flask import current_app, g
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text

db = SQLAlchemy()
categories = (
    "Protein",
    "Creatine",
    "Pre-Workout",
    "Amino Acids",
    "Vitamins",
    "Hydration",
)
statuses = {
    "Pending": ("Confirmed", "Cancelled"),
    "Confirmed": ("Shipped", "Cancelled"),
    "Shipped": ("Delivered",),
    "Delivered": (),
    "Cancelled": (),
}
_setup_lock = Lock()


def now():
    return datetime.now(UTC)


class Account(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(40), nullable=False, unique=True)
    email = db.Column(db.String(254), unique=True)
    password = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="buyer")
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    address = db.Column(db.String(400), default="")
    phone = db.Column(db.String(24), default="")
    full_name = db.Column(db.String(90), default="")
    revision = db.Column(db.Integer, default=1, nullable=False)

    def get_id(self):
        return f"{self.id}.{self.revision}"


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(110), nullable=False)
    brand = db.Column(db.String(70), nullable=False)
    description = db.Column(db.Text, nullable=False)
    cents = db.Column(db.Integer, nullable=False)
    stock = db.Column(db.Integer, nullable=False)
    category = db.Column(db.String(30), nullable=False)
    image = db.Column(db.String(200), nullable=False)
    photo = db.deferred(db.Column(db.LargeBinary))
    owner = db.Column(db.Integer, db.ForeignKey("account.id"))
    active = db.Column(db.Boolean, default=True, nullable=False)
    __table_args__ = (db.CheckConstraint("stock >= 0 AND cents > 0"),)

    def public(self):
        return {
            "id": self.id,
            "name": self.name,
            "brand": self.brand,
            "cents": self.cents,
            "stock": self.stock,
            "image": self.image,
            "category": self.category,
        }


class Purchase(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    buyer = db.Column(db.Integer, db.ForeignKey("account.id"), nullable=False)
    receipt = db.Column(db.String(80), unique=True, nullable=False)
    placed = db.Column(db.DateTime(timezone=True), nullable=False, default=now)
    status = db.Column(db.String(18), nullable=False, default="Pending")
    full_name = db.Column(db.String(90), nullable=False)
    phone = db.Column(db.String(24), nullable=False)
    address = db.Column(db.String(400), nullable=False)
    lines = db.Column(db.JSON, nullable=False)
    total = db.Column(db.BigInteger, nullable=False)


class LoginLimit(db.Model):
    bucket = db.Column(db.String(64), primary_key=True)
    since = db.Column(db.Integer, nullable=False)
    count = db.Column(db.Integer, nullable=False, default=1)


def initialize():
    """Serialize initial catalog creation across both workers and serverless instances."""
    app = current_app._get_current_object()
    with _setup_lock:
        if g.get("initial") or (
            not app.config.get("DEMO") and app.extensions.get("store_ready")
        ):
            g.store_ready = True
            return
        with db.engine.begin() as conn:
            if conn.dialect.name == "postgresql":
                conn.execute(text("SELECT pg_advisory_xact_lock(8297149)"))
            else:
                conn.exec_driver_sql("BEGIN IMMEDIATE")
            db.metadata.create_all(conn)
            if conn.scalar(db.select(Product.id).limit(1)) is None:
                source = (
                    Path(__file__).with_name("catalog.json").read_text(encoding="utf8")
                )
                conn.execute(Product.__table__.insert(), json.loads(source))
            password = app.config.get("ADMIN_PASSWORD_HASH")
            if password and not conn.scalar(
                db.select(Account.id).where(Account.username == "admin")
            ):
                conn.execute(
                    Account.__table__.insert().values(
                        username="admin", password=password, role="admin"
                    )
                )
        g.store_ready = True
        app.extensions["store_ready"] = True
