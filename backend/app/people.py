"""Giving people a role. Only for administrators."""
import psycopg


def set_role(db: psycopg.Connection, email: str, full_name: str, role: str) -> None:
    row = db.execute(
        """insert into profiles (id, full_name, role)
           select id, %s, %s from auth.users where email = %s
           on conflict (id) do update set full_name = excluded.full_name, role = excluded.role
           returning id""", [full_name, role, email.lower()]).fetchone()
    if not row:
        raise ValueError(f"No account uses the email {email}")
