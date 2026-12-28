"""Gives an existing account a role, or changes it.

    python scripts/set_role.py person@example.com "Full Name" employee
    add --online after set_role.py for the real Supabase (uses backend/.env.online)
"""
import sys
from pathlib import Path

from dotenv import dotenv_values

BACKEND = Path(__file__).parents[1]
sys.path.insert(0, str(BACKEND))
from app.database import connect  # noqa: E402
from app.people import set_role  # noqa: E402

online = "--online" in sys.argv
values = [a for a in sys.argv[1:] if a != "--online"]
if len(values) != 3 or values[2] not in ("employee", "manager"):
    sys.exit(__doc__)
url = dotenv_values(BACKEND / ".env.online").get("ADMIN_DATABASE_URL") if online else None
if online and not url:
    sys.exit("Put ADMIN_DATABASE_URL in backend/.env.online first")
try:
    with connect(url) as db:
        set_role(db, *values)
except ValueError as error:
    sys.exit(str(error))
print("Done")
