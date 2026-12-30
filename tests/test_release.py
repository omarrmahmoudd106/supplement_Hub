import json
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from main import create_app
from models import Account, Product, SocialIdentity, db


class Store:
    data = b""
    version = 0

    def read(self):
        return self.version, self.data

    def save(self, version, data):
        assert version == self.version
        self.version += 1
        self.data = data


class ReleaseTests(unittest.TestCase):
    origin = "https://store.example"

    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-only",
                "PREVIEW": False,
                "ADMIN_PASSWORD_HASH": "test-hash",
                "SQLALCHEMY_DATABASE_URI": "sqlite://",
                "GOOGLE_CLIENT_ID": "test.apps.googleusercontent.com",
                "FACEBOOK_APP_ID": "123",
                "FACEBOOK_APP_SECRET": "test",
                "PUBLIC_ORIGIN": self.origin,
            }
        )
        self.client = self.app.test_client()

    def get(self, url):
        return self.client.get(url, base_url=self.origin)

    def post(self, url, token, **data):
        return self.client.post(
            url,
            data=dict(csrf_token=token, **data),
            base_url=self.origin,
            headers={"Referer": self.origin + "/login"},
        )

    def csrf(self, html):
        return re.search('name="csrf_token" value="([^"]+)"', html)[1]

    def challenge(self):
        html = self.get("/login?next=/checkout").text
        return self.csrf(html), re.search('data-nonce="([^"]+)"', html)[1]

    def test_keys_off(self):
        self.app.config.update(GOOGLE_CLIENT_ID="", FACEBOOK_APP_SECRET="")
        page = self.get("/login")
        self.assertNotIn("accounts.google.com", page.headers["Content-Security-Policy"])
        self.assertNotIn("/auth/facebook", page.text)
        self.assertNotIn("/google.js", page.text)
        self.assertEqual(self.get("/auth/facebook").status_code, 404)
        self.assertEqual(
            self.post("/auth/google", self.csrf(page.text)).status_code, 404
        )

    def test_wrong_origin(self):
        self.assertNotIn("google-signin", self.client.get("/login").text)
        self.assertEqual(self.client.get("/auth/facebook").status_code, 404)

    @patch("social.id_token.verify_oauth2_token")
    def test_google_success_and_deletion(self, verify):
        token, nonce = self.challenge()
        verify.return_value = {
            "sub": "subject",
            "nonce": nonce,
            "email": "admin@example.com",
        }
        with self.app.app_context():
            Account.query.filter_by(role="admin").one().email = "admin@example.com"
            db.session.commit()
        result = self.post("/auth/google", token, credential="mock")
        self.assertEqual(verify.call_args.args[2], self.app.config["GOOGLE_CLIENT_ID"])
        self.assertEqual(result.location, "/checkout")
        self.assertEqual(self.get("/admin").status_code, 403)
        with self.app.app_context():
            self.assertEqual(SocialIdentity.query.one().account.role, "buyer")
            self.assertEqual(Account.query.count(), 2)
        page = self.get("/profile")
        self.assertNotIn("Change password", page.text)
        self.assertEqual(
            self.post("/auth/delete", self.csrf(page.text), confirm="DELETE").location,
            "/",
        )
        with self.app.app_context():
            self.assertEqual(SocialIdentity.query.count(), 0)

    @patch("social.id_token.verify_oauth2_token")
    def test_bad_google_response(self, verify):
        token, nonce = self.challenge()
        verify.return_value = {"sub": "subject", "nonce": "bad"}
        self.assertEqual(
            self.post("/auth/google", token, credential="reply").location, "/login"
        )
        verify.return_value = {"sub": "subject", "nonce": nonce}
        self.assertEqual(
            self.post("/auth/google", token, credential="reply").location, "/login"
        )
        token, _ = self.challenge()
        verify.side_effect = ValueError()
        self.assertEqual(
            self.post("/auth/google", token, credential="reply").location, "/login"
        )
        with self.app.app_context():
            self.assertEqual(SocialIdentity.query.count(), 0)

    @patch("social.requests.post")
    def test_facebook_invalid_state(self, exchange):
        self.get("/auth/facebook")
        response = self.get("/auth/facebook/callback?code=demo&state=invalid")
        self.assertEqual(response.location, "/login")
        exchange.assert_not_called()

    @patch("social.requests.get")
    @patch("social.requests.post")
    def test_facebook_demo_snapshot(self, exchange, profile):
        store = Store()
        app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-only",
                "PREVIEW": False,
                "DEMO_STORE": store,
                "PUBLIC_ORIGIN": self.origin,
                "FACEBOOK_APP_ID": "123",
                "FACEBOOK_APP_SECRET": "test",
            }
        )
        self.client = app.test_client()
        exchange.return_value.json.return_value = {"access_token": "sample"}
        profile.return_value.json.return_value = {"id": "123"}
        url = urlsplit(self.get("/auth/facebook?next=https://other.example").location)
        query = parse_qs(url.query)
        self.assertEqual(url.hostname, "www.facebook.com")
        self.assertEqual(
            query["redirect_uri"], [self.origin + "/auth/facebook/callback"]
        )
        reply = self.get("/auth/facebook/callback?code=demo&state=" + query["state"][0])
        self.assertEqual(reply.location, "/dashboard")
        self.assertEqual(store.version, 1)
        self.assertEqual(self.get("/orders").status_code, 200)
        self.assertEqual(self.get("/admin").status_code, 403)
        self.assertEqual(self.get("/shop").text.count('class="product"'), 24)
        self.assertNotIn(b"sample", store.data)

    def test_catalog_integrity(self):
        data = json.loads(Path("catalog.json").read_text())
        self.assertEqual(len(data), 24)
        self.assertEqual(len({row["brand"] for row in data}), 11)
        for i, row in enumerate(data, 1):
            page = self.get(f"/product/{i}")
            self.assertEqual(page.status_code, 200)
            self.assertIn(row["source"], page.text)
            self.assertIn("EGP", page.text)
            self.assertTrue(Path("public" + row["image"]).exists())

    def test_legacy_migration(self):
        store = Store()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "old.db"
            with sqlite3.connect(path) as conn:
                conn.executescript("""
CREATE TABLE product(id INTEGER PRIMARY KEY, name TEXT, brand TEXT, category TEXT, stock INTEGER,
 description TEXT, image TEXT, photo BLOB, active BOOLEAN, cents INTEGER, owner INTEGER);
INSERT INTO product VALUES(12,'Legacy','Legacy','Protein',6,'Old','/old.webp',NULL,1,4999,NULL);
""")
            conn.close()
            store.data = path.read_bytes()
            self.client = create_app(
                {
                    "TESTING": True,
                    "SECRET_KEY": "test",
                    "PREVIEW": False,
                    "DEMO_STORE": store,
                }
            ).test_client()
            self.assertEqual(self.get("/product/12").status_code, 404)
            self.assertEqual(self.get("/product/13").status_code, 200)
            self.assertEqual(
                self.post(
                    "/signup",
                    self.csrf(self.get("/signup").text),
                    username="demo",
                    email="test@example.com",
                    password="password-testing",
                ).status_code,
                302,
            )
            self.assertEqual(self.get("/shop").text.count('class="product"'), 24)
            path.write_bytes(store.data)
            with sqlite3.connect(path) as conn:
                self.assertEqual(
                    conn.execute(
                        "select currency, cents, stock, active from product where id=12"
                    ).fetchone(),
                    ("USD", 4999, 6, 0),
                )
                self.assertEqual(
                    conn.execute("select count(*) from product").fetchone(), (25,)
                )
            conn.close()

    def test_old_receipt(self):
        from models import Purchase

        self.get("/")
        with self.app.app_context():
            self.assertEqual(Purchase(lines=[{"id": 1}]).currency, "USD")
            self.assertEqual(self.app.jinja_env.filters["money"](4999, "USD"), "$49.99")
            self.assertEqual(db.session.get(Product, 1).currency, "EGP")
