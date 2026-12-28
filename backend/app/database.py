"""Connecting to the database and creating its tables."""
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector
from psycopg.pq import TransactionStatus

ROOT = Path(__file__).parents[2]
LOCAL_ADMIN_URL = "postgresql://postgres:local@127.0.0.1:5434/postgres?sslmode=disable"
LOCAL_APP_URL = "postgresql://app_backend:local@127.0.0.1:5434/postgres?sslmode=disable"

# prepare_threshold=None: do not store prepared statements in the database session. Sessions can be
# shared between programs (locally, and by Supabase's connection pooler), and then the names clash.
OPTIONS = {"connect_timeout": 10, "prepare_threshold": None, "autocommit": True}


def connect(url: str | None = None) -> psycopg.Connection:
    """ADMIN connection: it skips the access rules, so never use it to answer a user's question."""
    return psycopg.connect(url or os.getenv("ADMIN_DATABASE_URL", LOCAL_ADMIN_URL), **OPTIONS)


@contextmanager
def as_person(connection: psycopg.Connection, claims: dict) -> Iterator[psycopg.Connection]:
    """Everything inside this block obeys the access rules of one signed-in person.

    "local" makes PostgreSQL forget the person when the transaction ends, so the
    next request on the same connection cannot continue as somebody else.
    """
    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise RuntimeError("as_person needs a connection with no open transaction")
    with connection.transaction():
        connection.execute("set local role authenticated")
        connection.execute("select set_config('request.jwt.claims', %s, true)", [json.dumps(claims)])
        yield connection


def migrate(db: psycopg.Connection, local: bool = True) -> list[str]:
    """Run each table file once, in order. local=False leaves out the stand-in for Supabase's own parts."""
    db.execute("create table if not exists local_migrations (name text primary key)")
    db.execute("alter table local_migrations enable row level security")  # no rules, so nobody else can read it
    done = {name for (name,) in db.execute("select name from local_migrations")}
    stand_in = [ROOT / "backend" / "local_auth" / "stand_in.sql"] if local else []
    files = [*stand_in, *sorted((ROOT / "supabase" / "migrations").glob("*.sql"))]
    new = [f for f in files if f.name not in done]
    for file in new:
        with db.transaction():
            db.execute(file.read_text("utf-8"))
            db.execute("insert into local_migrations values (%s)", [file.name])
    register_vector(db)
    return [f.name for f in new]
