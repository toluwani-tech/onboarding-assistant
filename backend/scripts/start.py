"""Starts everything on your computer: database, local login service, backend and web page.

    python scripts/start.py      (stop with Ctrl+C; data is kept in backend/.data)
"""
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psycopg
from dotenv import dotenv_values

BACKEND = Path(__file__).parents[1]
sys.path.insert(0, str(BACKEND))
from app.database import LOCAL_ADMIN_URL, LOCAL_APP_URL, ROOT, connect, migrate  # noqa: E402
from app.documents import load  # noqa: E402
from app.people import set_role  # noqa: E402
from local_auth.server import create_account  # noqa: E402

ACCOUNTS = BACKEND / ".data" / "demo-accounts.json"
PEOPLE = [("employee@harbourspoon.test", "Demo employee", "employee"),
          ("manager@harbourspoon.test", "Demo manager", "manager")]


def add_demo_people(db: psycopg.Connection) -> None:
    if db.execute("select 1 from auth.users").fetchone():
        return
    passwords = {email: secrets.token_urlsafe(9) for email, _, _ in PEOPLE}
    ACCOUNTS.write_text(json.dumps(passwords, indent=2), "utf-8")
    with db.transaction():
        for email, name, role in PEOPLE:
            create_account(db, email, passwords[email])
            set_role(db, email, name, role)


def main() -> None:
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        sys.exit("Please install Node.js first: https://nodejs.org")
    if not (ROOT / "devdb" / "node_modules").exists():
        subprocess.run([npm, "ci"], cwd=ROOT / "devdb", check=True)
    if not (ROOT / "frontend" / "node_modules").exists():
        subprocess.run([npm, "ci"], cwd=ROOT / "frontend", check=True)
    ACCOUNTS.parent.mkdir(exist_ok=True)
    settings = {k: v for k, v in dotenv_values(BACKEND / ".env").items() if v}
    env = os.environ | settings | {"SUPABASE_URL": "http://127.0.0.1:5435", "APP_DATABASE_URL": LOCAL_APP_URL,
                        "ADMIN_DATABASE_URL": LOCAL_ADMIN_URL}
    web = [sys.executable, "-m", "uvicorn", "--no-access-log", "--log-level", "warning", "--port"]
    running = [subprocess.Popen([node, "server.mjs", "5434", str(BACKEND / ".data" / "pg")],
                                cwd=ROOT / "devdb")]
    try:
        for _ in range(60):
            if running[0].poll() is not None:
                sys.exit("The database did not start. Is it already running in another window?")
            try:
                db = connect(LOCAL_ADMIN_URL)
                break
            except psycopg.OperationalError:
                time.sleep(0.5)
        else:
            sys.exit("The database took too long to start")
        with db:
            print("New table files run:", ", ".join(migrate(db)) or "none")
            documents, passages = load(db, ROOT / "documents")
            print(f"Loaded {documents} documents as {passages} passages")
            add_demo_people(db)
        running.append(subprocess.Popen([*web, "5435", "--factory", "local_auth.server:local_app"],
                                        cwd=BACKEND, env=env))
        running.append(subprocess.Popen([*web, "8100", "app.main:app"], cwd=BACKEND, env=env))
        running.append(subprocess.Popen([node, "node_modules/vite/bin/vite.js", "--logLevel", "warn"],
                                        cwd=ROOT / "frontend", env=env))
        print("Answers come from", "Gemini" if env.get("GEMINI_API_KEY") else
              "Claude" if env.get("ANTHROPIC_API_KEY") else "the demo writer (no API key)")
        print("Ready: http://localhost:5174   Stop: Ctrl+C\n"
              "Demo passwords: backend/.data/demo-accounts.json", flush=True)
        while all(p.poll() is None for p in running):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for process in reversed(running):
            process.terminate()


if __name__ == "__main__":
    main()
