from pathlib import Path
import sys
from getpass import getpass


# ============================================================
# PROJECT PATH
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


# ============================================================
# IMPORTS
# ============================================================

from app.database.session import SessionLocal
from app.models.user import User
from app.core.security import hash_password


# ============================================================
# OPERATOR DETAILS
# ============================================================

USERNAME = "operator"


ROLE = "operator"


# ============================================================
# CREATE USER
# ============================================================

def main():

    db = SessionLocal()

    try:

        existing_user = (
            db.query(User)
            .filter(
                User.username == USERNAME
            )
            .first()
        )

        if existing_user:

            print(
                f"User '{USERNAME}' already exists."
            )

            return


        password = getpass("New operator password: ")
        if not password:
            raise SystemExit("A password is required.")
        new_user = User(
            username=USERNAME,
            password_hash=hash_password(
                password
            ),
            role=ROLE,
            is_active=True
        )


        db.add(new_user)

        db.commit()

        db.refresh(new_user)


        print()
        print("======================================")
        print(" OPERATOR ACCOUNT CREATED")
        print("======================================")
        print(f"Username : {USERNAME}")
        print(f"Role     : {ROLE}")
        print(f"User ID  : {new_user.user_id}")
        print("======================================")
        print()


    except Exception as error:

        db.rollback()

        print(
            f"Failed to create operator: {error}"
        )

        raise


    finally:

        db.close()


if __name__ == "__main__":
    main()