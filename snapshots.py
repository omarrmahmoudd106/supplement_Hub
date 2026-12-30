"""Low-traffic demo persistence only. Prefer PostgreSQL for a real store.

Every request uses a separate ephemeral SQLite file. A conditional write prevents
two workers from acknowledging conflicting changes to the same snapshot.
"""

import os
import re
import sqlite3
import tempfile
from pathlib import Path

import requests
from cryptography.fernet import Fernet, InvalidToken
from flask import current_app, g, request, session
from sqlalchemy.pool import NullPool

from models import db

OBJECT = "demo/store-v1.bin"
MAX_SIZE = 8 * 1024 * 1024


def may_write():
    return request.method == "POST" or request.endpoint == "social.facebook_callback"


class Busy(Exception):
    pass


class PrivateStore:
    def __init__(self, token, key):
        store = token.split("_")[3]
        if not re.fullmatch("[a-zA-Z0-9]+", store):
            raise ValueError("Invalid private store identifier")
        self.url = (
            f"https://{store.lower()}.private.blob.vercel-storage.com/{OBJECT}?cache=0"
        )
        self.headers = {"Authorization": "Bearer " + token}
        self.cipher = Fernet(key)

    def read(self):
        # Capture the storage API's version before any mutation. The HTTP
        # representation ETag can differ from the object version used by PUT.
        version = None
        if may_write():
            metadata = requests.get(
                "https://vercel.com/api/blob",
                params={"url": OBJECT},
                headers=self.headers | {"x-api-version": "13"},
                timeout=10,
                allow_redirects=False,
            )
            if metadata.status_code != 404:
                metadata.raise_for_status()
                version = metadata.json().get("etag")
                if not version:
                    raise Busy
        response = requests.get(
            self.url, headers=self.headers, timeout=10, allow_redirects=False
        )
        if response.status_code == 404 and not version:
            return None, b""
        response.raise_for_status()
        if may_write() and not version:
            raise Busy
        return version, self.cipher.decrypt(response.content)

    def save(self, etag, data):
        if len(data) > MAX_SIZE:
            raise Busy
        headers = self.headers | {
            "x-api-version": "13",
            "x-vercel-blob-access": "private",
            "x-add-random-suffix": "0",
            "x-allow-overwrite": "1" if etag else "0",
            "x-content-type": "application/octet-stream",
        }
        if etag:
            headers["x-if-match"] = etag
        result = requests.put(
            "https://vercel.com/api/blob",
            params={"pathname": OBJECT},
            headers=headers,
            data=self.cipher.encrypt(data),
            timeout=12,
            allow_redirects=False,
        )
        if result.status_code not in (200, 201):
            current_app.logger.warning(
                "Snapshot save returned HTTP %s (update=%s)",
                result.status_code,
                bool(etag),
            )
        if result.status_code in (409, 412):
            raise Busy
        if result.status_code not in (200, 201):
            result.raise_for_status()
            raise Busy


def snapshot_options():
    return {"poolclass": NullPool, "creator": lambda: sqlite3.connect(g.sqlite_path)}


def install(app, store):
    @app.before_request
    def load_demo():
        if request.endpoint in ("static", None):
            return
        try:
            g.etag, g.initial = store.read()
        except (requests.RequestException, InvalidToken, Busy) as error:
            app.logger.error(
                "Private storage read unavailable (%s)", type(error).__name__
            )
            return "Store temporarily unavailable. Please try again shortly.", 503
        g.scratch = tempfile.TemporaryDirectory()
        g.sqlite_path = Path(g.scratch.name) / "request.db"
        g.sqlite_path.write_bytes(g.initial)

    @app.after_request
    def save_demo(response):
        if not g.get("sqlite_path") or response.status_code >= 500:
            return response
        db.session.remove()
        data = g.sqlite_path.read_bytes()
        # Fresh catalogs on read-only visits need no write until the first change.
        if not may_write() or g.initial == data:
            return response
        try:
            store.save(g.etag, data)
        except (requests.RequestException, Busy) as error:
            session.clear()
            app.logger.error("Private storage write failed (%s)", type(error).__name__)
            return app.response_class(
                "Could not confirm this change. Sign in again and check your orders before retrying.",
                status=409,
                headers={"Cache-Control": "no-store"},
            )
        return response

    @app.teardown_request
    def cleanup(error=None):
        if g.get("scratch"):
            db.session.remove()
            g.scratch.cleanup()


def configured_store():
    if (
        os.getenv("STORE_MODE") == "demo"
        and os.getenv("BLOB_READ_WRITE_TOKEN")
        and os.getenv("STORE_DATA_KEY")
    ):
        return PrivateStore(
            os.environ["BLOB_READ_WRITE_TOKEN"], os.environ["STORE_DATA_KEY"]
        )
    return None
