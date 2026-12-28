"""What happens to one question: first the documents, then saved answers, then the managers."""
from collections.abc import Callable
from contextlib import AbstractContextManager

import psycopg

from . import inbox
from .ai import Writer
from .answers import answer
from .search import search


class TooManyWaiting(Exception):
    pass


class DailyLimitReached(Exception):
    pass


def respond(question: str, open_database: Callable[[], AbstractContextManager[psycopg.Connection]],
            writer: Writer, per_person: int = 1000, everyone: int = 1000) -> dict:
    """open_database must act for the person who asks (see as_person). May raise AIError."""
    with open_database() as db:
        if not db.execute("select private.take_question(%s, %s)", [per_person, everyone]).fetchone()[0]:
            raise DailyLimitReached
        passages = search(db, question)
    # The database connection is already given back here: the AI takes seconds, and others need it.
    if found := answer(question, passages, writer):
        return {"kind": "documents", "demo": writer.demo, "text": found.text, "sources": found.sources}
    vector = inbox.meaning(question)
    with open_database() as db:
        if saved := inbox.find_saved(db, vector):
            return {"kind": "saved", "demo": writer.demo, "saved": saved}
        send(db, question)
    return {"kind": "sent", "demo": writer.demo}


def send(db: psycopg.Connection, question: str) -> None:
    if not inbox.send_to_managers(db, question):
        raise TooManyWaiting
