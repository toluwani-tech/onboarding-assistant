"""Prepares the real Supabase database: tables, access rules, the backend's password and the documents.

    python scripts/setup_online.py

Put ADMIN_DATABASE_URL in backend/.env.online first (Supabase > Connect > Session pooler).
Safe to run again: tables are made once, documents are replaced, questions and answers are kept.
Each run gives the backend a new password, so copy APP_DATABASE_URL to Render again afterwards.
"""
import secrets
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

from dotenv import dotenv_values
from psycopg import sql

BACKEND = Path(__file__).parents[1]
sys.path.insert(0, str(BACKEND))
from app.database import ROOT, connect, migrate  # noqa: E402
from app.documents import load  # noqa: E402

FILE = BACKEND / ".env.online"


def backend_url(admin_url: str, password: str) -> str:
    """The same address for the limited role. Supabase's pooler wants the project name after the role."""
    parts = urlsplit(admin_url)
    _, dot, project = (parts.username or "").partition(".")
    host = f"{parts.hostname}:{parts.port or 5432}"
    return urlunsplit((parts.scheme, f"app_backend{dot}{project}:{quote(password, safe='')}@{host}", parts.path,
                       "sslmode=require", ""))


def main() -> None:
    admin_url = dotenv_values(FILE).get("ADMIN_DATABASE_URL")
    if not admin_url:
        sys.exit(f"Put ADMIN_DATABASE_URL in {FILE} first")
    print("This changes the database at", urlsplit(admin_url).hostname)
    if input("Type yes to continue: ").strip().lower() != "yes":
        sys.exit("Nothing was changed")
    with connect(admin_url) as db:
        if not db.execute("""select 1 from information_schema.columns where table_schema = 'auth'
                              and table_name = 'users' and column_name = 'raw_app_meta_data'""").fetchone():
            sys.exit("This does not look like a Supabase database. Nothing was changed")
        print("New table files run:", ", ".join(migrate(db, local=False)) or "none")
        documents, passages = load(db, ROOT / "documents")
        print(f"Loaded {documents} documents as {passages} passages")
        password = secrets.token_urlsafe(32)
        # Send only a scrambled form, so the password itself cannot appear in the database's logs.
        scrambled = db.pgconn.encrypt_password(password.encode(), b"app_backend", b"scram-sha-256").decode()
        db.execute(sql.SQL("alter role app_backend password {}").format(sql.Literal(scrambled)))
    lines = [line for line in FILE.read_text("utf-8").splitlines() if not line.startswith("APP_DATABASE_URL=")]
    FILE.write_text("\n".join([*lines, f"APP_DATABASE_URL={backend_url(admin_url, password)}"]) + "\n", "utf-8")
    print("Done. Copy APP_DATABASE_URL from backend/.env.online to Render")


if __name__ == "__main__":
    main()
