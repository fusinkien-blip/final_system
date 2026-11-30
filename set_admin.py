"""Change the administrator login on an EXISTING database.

    py set_admin.py admin@kinjii123 admin@fusin123

It replaces the email and password of the demo admin (admin@campusbadge.test) if it exists,
otherwise of the first administrator, otherwise it creates a new administrator.
Run it with no arguments to be asked for the email and password instead.
"""
import getpass
import sys

import database as db
from exceptions import CampusBadgeError, ValidationError
from models import Administrator, User

OLD_DEMO_ADMIN = "admin@campusbadge.test"


def set_admin(email, password):
    person = Administrator(None, "System Administrator", email, User.hash_password(password), "active", "", "ICT Office")
    with db.db_session(immediate=True) as conn:
        clash = db.get_user_by_email(conn, person.email)
        target = db.get_user_by_email(conn, OLD_DEMO_ADMIN)
        if target is None or target["role"] != "admin":
            target = conn.execute("SELECT * FROM users WHERE role = 'admin' ORDER BY id LIMIT 1").fetchone()
        if clash is not None and (target is None or clash["id"] != target["id"]):
            raise ValidationError(f"{person.email} is already used by another account.")
        record = person.to_record()
        if target is None:
            db.create_user(conn, record)
            action = "created"
        else:
            db.update_user_credentials(conn, target["id"], record["email"], record["password_hash"])
            action = "updated"
        db.log_activity(conn, None, "admin_credentials", f"administrator {action}: {person.email}")
    print(f"Administrator {action}. Log in with: {person.email}")


def main():
    if len(sys.argv) == 3:
        email, password = sys.argv[1], sys.argv[2]
    else:
        email = input("New admin email: ").strip()
        password = getpass.getpass("New admin password: ")
    try:
        db.init_db()
        set_admin(email, password)
    except CampusBadgeError as exc:
        print("Could not change the admin:", exc.message)


if __name__ == "__main__":
    main()
