"""Privately provision one new LUMEN operator from the backend working directory."""

import getpass
import json
import sys
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

sys.path.insert(0, str(Path.cwd()))

from sqlalchemy import select
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.user import User


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Run this script in an interactive Windows terminal.")
    with SessionLocal() as db:
        names = set(db.scalars(select(User.username).where(
            User.username.in_(("operator", "lumen_operator"))
        )))
        name = "lumen_operator" if "operator" in names else "operator"
        if name in names:
            raise SystemExit("Both account names exist. No account was changed.")
        print(f"New operator username: {name}")
        password = getpass.getpass("New password: ")
        if len(password) < 12 or password != getpass.getpass("Confirm password: "):
            raise SystemExit("Passwords must match and contain at least 12 characters.")
        db.add(User(username=name, password_hash=hash_password(password), role="operator", is_active=True))
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise SystemExit("Account creation failed. Existing accounts were preserved.") from None

    request = Request(
        "http://127.0.0.1:8001/auth/login",
        data=json.dumps({"username": name, "password": password}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=12) as response:
            result = json.load(response)
        verified = result.get("username") == name and result.get("role") == "operator" and bool(result.get("access_token"))
    except Exception:
        verified = False
    if not verified:
        raise SystemExit(f"Created {name}, but login could not be verified. Check LUMEN and sign in with the password you entered.")
    print(f"Created {name} and verified the existing login endpoint.")


if __name__ == "__main__":
    main()
