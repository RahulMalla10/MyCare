import argparse
import getpass

from sqlalchemy import select

from app.auth.models import Session as SessionModel
from app.auth.models import User
from app.core.db import SessionLocal, init_db
from app.core.security import hash_password, validate_password


def reset_password(email: str) -> int:
    init_db()
    password = getpass.getpass("New password: ")
    confirmation = getpass.getpass("Confirm new password: ")
    if password != confirmation:
        print("Password confirmation does not match.")
        return 1
    error = validate_password(password)
    if error:
        print(error)
        return 1

    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if not user:
            print("No account found for that email.")
            return 1
        user.password_hash = hash_password(password)
        user.failed_count = 0
        user.locked_until = None
        for session in db.scalars(select(SessionModel).where(SessionModel.user_id == user.id)):
            session.revoked_at = __import__("datetime").datetime.now(__import__("datetime").UTC)
        db.commit()
        print("Password reset. Existing sessions were revoked.")
        return 0
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)
    reset = subparsers.add_parser("reset-password")
    reset.add_argument("--email", required=True)
    args = parser.parse_args()

    if args.command == "reset-password":
        raise SystemExit(reset_password(args.email))


if __name__ == "__main__":
    main()
