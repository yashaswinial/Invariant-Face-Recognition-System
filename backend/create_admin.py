
import getpass
import re

from psycopg.types.json import Jsonb

from database import get_connection
from services.auth_service import hash_password


def main():
    print("\n=== Create Admin Account ===\n")

    name = input("Admin name: ").strip()
    email = input("Admin email: ").strip().lower()

    if not name:
        print("Error: Admin name cannot be empty.")
        return

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        print("Error: Please enter a valid email address.")
        return

    password = getpass.getpass("Admin password (minimum 8 characters): ")
    confirm = getpass.getpass("Confirm password: ")

    if password != confirm:
        print("Error: Passwords do not match.")
        return

    try:
        # Use the same Argon2 password hashing as the application.
        password_hash = hash_password(password)

        with get_connection() as connection:
            with connection.cursor() as cursor:

                # Avoid creating a duplicate account.
                cursor.execute(
                    """
                    SELECT user_id
                    FROM users
                    WHERE LOWER(email) = %s
                    """,
                    (email,),
                )

                if cursor.fetchone() is not None:
                    print(
                        "Error: An account with this email already exists. "
                        "No account was changed."
                    )
                    return

                # Create the administrator account.
                cursor.execute(
                    """
                    INSERT INTO users
                        (name, email, password_hash, role, is_active)
                    VALUES (%s, %s, %s, 'ADMIN', TRUE)
                    RETURNING user_id, name, email, role
                    """,
                    (name, email, password_hash),
                )

                admin = cursor.fetchone()

                # Record the account creation in the audit log.
                cursor.execute(
                    """
                    INSERT INTO audit_logs
                        (user_id, event_type, details)
                    VALUES (%s, %s, %s)
                    """,
                    (
                        admin[0],
                        "ADMIN_ACCOUNT_CREATED",
                        Jsonb({"email": admin[2]}),
                    ),
                )

        print("\nAdmin account created successfully!")
        print(f"User ID: {admin[0]}")
        print(f"Name: {admin[1]}")
        print(f"Email: {admin[2]}")
        print(f"Role: {admin[3]}")
        print("\nYou can now try logging in with this account.")

    except ValueError as error:
        print(f"Input error: {error}")

    except Exception as error:
        print(f"\nAdmin creation failed: {error}")
        print("Check the error before trying again.")


if __name__ == "__main__":
    main()
