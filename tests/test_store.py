"""Exercise the public store and the owner boundary against isolated data."""

import io
import json
import re
import secrets
import tempfile
import unittest
from pathlib import Path

from werkzeug.security import generate_password_hash

from main import create_app
from models import Account, Product, Purchase, db


class StoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.password = secrets.token_urlsafe(24)
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": secrets.token_urlsafe(48),
                "SQLALCHEMY_DATABASE_URI": "sqlite:///" + temp.name + "/test.db",
                "SQLALCHEMY_ENGINE_OPTIONS": {},
                "ADMIN_PASSWORD_HASH": generate_password_hash(self.password),
                "SESSION_COOKIE_SECURE": False,
                "PREVIEW": False,
                "DEMO": False,
            }
        )
        self.client = self.app.test_client()

    def post(self, target, fields, page=None, client=None):
        c = client or self.client
        html = c.get(page or target).text
        token = re.search('name="csrf_token" value="([^"]+)"', html)[1]
        return c.post(target, data={"csrf_token": token, **fields})

    def signup(self):
        response = self.post(
            "/signup",
            {
                "username": "test_user",
                "email": "test@example.org",
                "password": self.password,
                "role": "admin",
            },
        )
        self.assertEqual(response.status_code, 302)

    def owner(self):
        c = self.app.test_client()
        response = self.post(
            "/login", {"username": "admin", "password": self.password}, client=c
        )
        self.assertEqual(response.status_code, 302)
        return c

    def place(self, lines):
        self.client.get("/checkout")
        with self.client.session_transaction() as session:
            receipt = session["receipt"]
        return self.post(
            "/checkout",
            {
                "full_name": "Demo Buyer",
                "phone": "01000000000",
                "address": "Demo street, apartment 2",
                "receipt": receipt,
                "cart": json.dumps(lines),
            },
        )

    def stock(self):
        with self.app.app_context():
            return db.session.get(Product, 1).stock

    def test_catalog(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertIn("Creatine Monohydrate", self.client.get("/shop").text)
        self.assertEqual(self.client.get("/product/9999").status_code, 404)
        with self.app.app_context():
            self.assertEqual(Product.query.count(), 24)

    def test_registration_permissions_and_csrf(self):
        self.assertEqual(self.client.post("/signup").status_code, 400)
        self.signup()
        for path in ("/admin", "/seller", "/add_product", "/edit_product/1"):
            self.assertEqual(self.client.get(path).status_code, 403)
        with self.app.app_context():
            self.assertEqual(
                Account.query.filter_by(username="test_user").one().role, "buyer"
            )

    def test_role_and_listing(self):
        self.signup()
        owner = self.owner()
        with self.app.app_context():
            uid = Account.query.filter_by(username="test_user").one().id
        self.post(f"/admin/users/{uid}", {"role": "seller"}, "/admin", owner)
        self.assertEqual(self.client.get("/dashboard").status_code, 302)
        self.post("/login", {"username": "test_user", "password": self.password})
        self.assertEqual(self.client.get("/seller").status_code, 200)
        self.assertEqual(self.client.get("/edit_product/1").status_code, 403)
        sample = Path(__file__).parents[1] / "public/products/zma.webp"
        payload = {
            "name": "New item",
            "brand": "Sample",
            "price": "12.30",
            "stock": "4",
            "category": "Vitamins",
            "description": "Test only",
        }
        resp = self.post(
            "/add_product",
            payload | {"image": (io.BytesIO(sample.read_bytes()), "sample.webp")},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.client.get("/media/25.webp").mimetype, "image/webp")
        self.post("/product/25/visibility", {}, "/seller")
        self.assertEqual(self.client.get("/product/25").status_code, 404)

    def test_order_cancel_and_restock_once(self):
        self.signup()
        response = self.place([[1, 2, 470000]])
        self.assertEqual(response.location, "/order/1")
        self.assertEqual(self.stock(), 98)
        cancel = "/order/1/status"
        self.post(cancel, {"status": "Cancelled"}, "/order/1")
        self.assertEqual(self.stock(), 100)
        self.assertEqual(
            self.post(cancel, {"status": "Cancelled"}, "/order/1").status_code, 403
        )
        self.assertEqual(self.stock(), 100)

    def test_order_permissions(self):
        self.signup()
        self.place([[1, 1, 470000]])
        self.assertEqual(
            self.post(
                "/order/1/status", {"status": "Confirmed"}, "/order/1"
            ).status_code,
            403,
        )
        another = self.app.test_client()
        self.post(
            "/signup",
            {
                "username": "other",
                "email": "other@example.org",
                "password": self.password,
            },
            client=another,
        )
        self.assertEqual(another.get("/order/1").status_code, 404)
        owner = self.owner()
        for status in ("Confirmed", "Shipped", "Delivered"):
            self.assertEqual(
                self.post(
                    "/order/1/status", {"status": status}, "/order/1", owner
                ).status_code,
                302,
            )
        self.assertIn("Delivered", self.client.get("/order/1").text)

    def test_bad_order_rolls_back(self):
        self.signup()
        for lines in (
            [[1, 1, 1]],
            [[1, 1, 470000], [4, 38, 160000]],
            [[1, 1, 470000], [1, 1, 470000]],
            [[1, -1, 470000]],
        ):
            self.assertEqual(self.place(lines).location, "/cart")
            self.assertEqual(self.stock(), 100)
        with self.app.app_context():
            self.assertEqual(Purchase.query.count(), 0)


if __name__ == "__main__":
    unittest.main()
