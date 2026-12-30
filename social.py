"""Optional provider sign-in. Never match local accounts by email or display name."""

import os
import secrets
import time
from urllib.parse import urlencode

import requests
from flask import Blueprint, abort, current_app, flash, redirect, request, session
from flask_login import current_user, login_required, login_user, logout_user
from google.auth import exceptions as google_errors
from google.auth.transport.requests import Request
from google.oauth2 import id_token
from sqlalchemy.exc import IntegrityError

from models import Account, Purchase, SocialIdentity, db

bp = Blueprint("social", __name__, url_prefix="/auth")
GRAPH = "https://graph.facebook.com/v26.0"
CALLBACK = "/auth/facebook/callback"
LIFETIME = 600


def configure(app):
    app.config["PUBLIC_ORIGIN"] = os.getenv(
        "PUBLIC_ORIGIN", "https://supplement-hub-seven.vercel.app"
    ).rstrip("/")
    for key in ("GOOGLE_CLIENT_ID", "FACEBOOK_APP_ID", "FACEBOOK_APP_SECRET"):
        app.config[key] = os.getenv(key, "").strip()


def enabled(provider):
    cfg = current_app.config
    origin = cfg["PUBLIC_ORIGIN"]
    if cfg["PREVIEW"] or origin != request.host_url.rstrip("/"):
        return False
    if provider == "google":
        return bool(cfg["GOOGLE_CLIENT_ID"])
    return bool(
        cfg["FACEBOOK_APP_ID"]
        and cfg["FACEBOOK_APP_SECRET"]
        and origin.startswith("https://")
    )


def headers(response):
    if request.blueprint == "social":
        response.headers["Referrer-Policy"] = "no-referrer"
    if request.endpoint == "accounts.login" and enabled("google"):
        response.headers["Content-Security-Policy"] += (
            "; script-src 'self' https://accounts.google.com/gsi/client"
            "; frame-src https://accounts.google.com/gsi/"
            "; connect-src 'self' https://accounts.google.com/gsi/"
            "; style-src 'self' https://accounts.google.com/gsi/style"
        )
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"


def challenge(provider, dest):
    value = secrets.token_urlsafe(32)
    session["challenge_" + provider] = [value, int(time.time()), dest]
    return value


def consume(provider, value):
    pending = session.pop("challenge_" + provider, None)
    if not pending or not isinstance(value, str) or not value.isascii():
        return None
    expected, start, dest = pending
    if 0 <= time.time() - start <= LIFETIME and secrets.compare_digest(value, expected):
        return "/checkout" if dest == "/checkout" else "/dashboard"
    return None


def options(dest):
    return {
        "nonce": challenge("google", dest) if enabled("google") else None,
        "facebook": enabled("facebook"),
    }


def failed():
    flash(
        "Sign-in could not be completed. Try again or use your store password.", "error"
    )
    return redirect("/login")


def finish(provider, subject, dest):
    if not dest or not isinstance(subject, str) or not 1 <= len(subject) <= 255:
        return failed()
    identity = db.session.get(SocialIdentity, (provider, subject))
    if not identity:
        user = Account(
            username=provider + "_" + secrets.token_hex(8), password="", role="buyer"
        )
        db.session.add(SocialIdentity(provider=provider, subject=subject, account=user))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return failed()
    else:
        user = identity.account
    if not user.enabled or user.role == "admin":
        return failed()
    session.clear()
    login_user(user)
    session.permanent = True
    return redirect(dest)


@bp.post("/google")
def google():
    if not enabled("google") or current_user.is_authenticated:
        abort(404)
    token = request.form.get("credential", "")
    if not 1 <= len(token) <= 16384 or "challenge_google" not in session:
        return failed()
    try:
        claims = id_token.verify_oauth2_token(
            token, Request(), current_app.config["GOOGLE_CLIENT_ID"]
        )
    except (
        google_errors.GoogleAuthError,
        ValueError,
        TypeError,
        KeyError,
        requests.RequestException,
    ):
        return failed()
    return finish("google", claims.get("sub"), consume("google", claims.get("nonce")))


@bp.get("/facebook")
def facebook():
    if not enabled("facebook") or current_user.is_authenticated:
        abort(404)
    dest = "/checkout" if request.args.get("next") == "/checkout" else "/dashboard"
    query = urlencode(
        {
            "client_id": current_app.config["FACEBOOK_APP_ID"],
            "redirect_uri": current_app.config["PUBLIC_ORIGIN"] + CALLBACK,
            "response_type": "code",
            "state": challenge("facebook", dest),
            "scope": "public_profile",
        }
    )
    return redirect("https://www.facebook.com/v26.0/dialog/oauth?" + query)


@bp.get("/facebook/callback")
def facebook_callback():
    if not enabled("facebook") or current_user.is_authenticated:
        abort(404)
    dest = consume("facebook", request.args.get("state"))
    code = request.args.get("code", "")
    if not dest or not code or len(code) > 4096 or "error" in request.args:
        return failed()
    cfg = current_app.config
    try:
        exchange = requests.post(
            GRAPH + "/oauth/access_token",
            data={
                "client_id": cfg["FACEBOOK_APP_ID"],
                "client_secret": cfg["FACEBOOK_APP_SECRET"],
                "redirect_uri": cfg["PUBLIC_ORIGIN"] + CALLBACK,
                "code": code,
            },
            timeout=8,
            allow_redirects=False,
        )
        exchange.raise_for_status()
        token = exchange.json()["access_token"]
        if not isinstance(token, str) or not token:
            return failed()
        profile = requests.get(
            GRAPH + "/me",
            params={"fields": "id"},
            headers={"Authorization": "Bearer " + token},
            timeout=8,
            allow_redirects=False,
        )
        profile.raise_for_status()
        subject = profile.json()["id"]
    except (requests.RequestException, ValueError, TypeError, KeyError):
        return failed()
    return finish("facebook", subject, dest)


@bp.post("/delete")
@login_required
def delete_identity():
    """Forget the social identity and contact details. Retain anonymized receipts."""
    user = current_user._get_current_object()
    if (
        not user.identity
        or user.role != "buyer"
        or request.form.get("confirm") != "DELETE"
    ):
        abort(403)
    db.session.execute(
        db.update(Purchase)
        .where(Purchase.buyer == user.id)
        .values(full_name="Deleted account", phone="", address="")
    )
    db.session.delete(user.identity)
    user.enabled = False
    user.revision += 1
    user.username = "deleted_" + secrets.token_hex(10)
    user.full_name = user.phone = user.address = ""
    user.email = None
    db.session.commit()
    logout_user()
    session.clear()
    flash("Your social sign-in and contact details were removed.")
    return redirect("/")
