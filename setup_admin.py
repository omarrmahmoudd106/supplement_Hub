"""Create local first-run settings, never print authentication secrets."""

import secrets
from getpass import getpass
from pathlib import Path

from werkzeug.security import generate_password_hash

if __name__ == "__main__":
    password = getpass("Choose the initial admin password (12+ characters): ")
    if len(password) < 12 or password != getpass("Confirm password: "):
        raise SystemExit("Password too short or confirmation did not match.")
    path = Path(__file__).with_name(".env")
    with path.open("x", encoding="utf8") as target:
        path.chmod(0o600)
        target.write(f"SECRET_KEY={secrets.token_urlsafe(48)}\n")
        target.write(f"ADMIN_PASSWORD_HASH={generate_password_hash(password)}\n")
    print("Local configuration saved. Sign in as admin after starting the app.")
