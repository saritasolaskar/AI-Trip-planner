import sys
from . import db


def main():
    if len(sys.argv) != 2:
        print("Usage: python -m backend.promote_admin email@example.com")
        return

    email = sys.argv[1].strip().lower()

    db.init()

    if db.set_user_role(email, "admin"):
        print(f"Successfully promoted {email} to admin.")
    else:
        print("Account not found. Register this email first.")


if __name__ == "__main__":
    main()