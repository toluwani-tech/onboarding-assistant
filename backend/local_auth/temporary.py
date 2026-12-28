"""LOCAL ONLY: an empty database in memory, for tests. Your own data is never touched."""
import shutil
import socket
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import psycopg

from app.database import ROOT, connect


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def temporary_database() -> Iterator[Callable[[str], str]]:
    """Gives a function that turns a role name into a database address."""
    port = free_port()
    server = subprocess.Popen([shutil.which("node"), "server.mjs", str(port)], cwd=ROOT / "devdb",
                              stdout=subprocess.DEVNULL)

    def url(role: str) -> str:
        return f"postgresql://{role}:x@127.0.0.1:{port}/postgres?sslmode=disable"
    try:
        for _ in range(60):
            try:
                connect(url("postgres")).close()
                break
            except psycopg.OperationalError:
                time.sleep(0.5)
        else:
            raise RuntimeError("The temporary database did not start")
        yield url
    finally:
        server.terminate()
