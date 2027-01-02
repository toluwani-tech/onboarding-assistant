"""The backend's web addresses."""
import os
from collections.abc import Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pgvector.psycopg import register_vector
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from . import inbox
from .ai import AIError, Writer, get_writer
from .auth import issuer, signed_in
from .database import OPTIONS, as_person
from .respond import DailyLimitReached, TooManyWaiting, respond, send


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Stop at once if a setting is missing. The hosting service then keeps the previous version running.
    issuer()
    get_writer()
    with ConnectionPool(os.environ["APP_DATABASE_URL"], kwargs=OPTIONS, min_size=1, max_size=5,
                        configure=register_vector) as pool:
        app.state.pool = pool
        yield


app = FastAPI(title="Onboarding assistant", lifespan=lifespan)
# Online, the web page has another address than the backend. Browsers then ask whether that page may call us.
app.add_middleware(CORSMiddleware, allow_origins=[o for o in [os.getenv("WEB_ORIGIN", "").rstrip("/")] if o],
                   allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.get("/api/health")
def health():
    """For the hosting service, and to wake a sleeping server. Names the AI service, and says nothing about the data."""
    return {"ok": True, "ai": get_writer().name}


Person = Annotated[dict, Depends(signed_in)]


@contextmanager
def database_for(request: Request, person: dict) -> Iterator[psycopg.Connection]:
    """A database connection that can only see what this person may see."""
    with request.app.state.pool.connection() as connection, as_person(connection, person) as db:
        if not db.execute("select private.my_role()").fetchone()[0]:
            raise HTTPException(403, "Your account has no role yet. Ask a manager")
        yield db


def my_database(request: Request, person: Person) -> Iterator[psycopg.Connection]:
    with database_for(request, person) as db:
        yield db


# scope="function": finish saving before the reply is sent, so "done" really means done.
MyDatabase = Annotated[psycopg.Connection, Depends(my_database, scope="function")]


def managers_database(db: MyDatabase) -> psycopg.Connection:
    """A clear refusal for employees. The database rules protect the data even without this."""
    if db.execute("select private.my_role()").fetchone()[0] != "manager":
        raise HTTPException(403, "Only managers can do this")
    return db


ManagersDatabase = Annotated[psycopg.Connection, Depends(managers_database, scope="function")]


@app.get("/api/me")
def me(db: MyDatabase):
    name, role = db.execute("select full_name, role from profiles where id = auth.uid()").fetchone()
    return {"name": name, "role": role, **inbox.counts(db, role)}


# There is no "if manager" below on purpose: the database already leaves out what this person may not see.
@app.get("/api/documents")
def list_documents(db: MyDatabase):
    rows = db.execute("select id, title, updated_on from documents order by title")
    return [{"id": id, "title": title, "updated_on": updated} for id, title, updated in rows]


@app.get("/api/documents/{document_id}")
def read_document(document_id: str, db: MyDatabase):
    row = db.execute("select title, updated_on, body from documents where id = %s", [document_id]).fetchone()
    if not row:  # the same reply for "does not exist" and "not for you", so nothing is given away
        raise HTTPException(404, "I couldn't find this document")
    return {"id": document_id, "title": row[0], "updated_on": row[1], "body": row[2]}


class Question(BaseModel):
    text: inbox.QuestionText


@app.post("/api/questions")
def ask(question: Question, request: Request, person: Person, writer: Annotated[Writer, Depends(get_writer)]):
    try:
        return respond(question.text, lambda: database_for(request, person), writer,
                       int(os.getenv("QUESTIONS_PER_PERSON", "40")), int(os.getenv("QUESTIONS_PER_DAY", "200")))
    except AIError as error:  # a failure is not the same as "the documents don't say"
        raise HTTPException(503, str(error)) from None


@app.exception_handler(DailyLimitReached)
def daily_limit_reached(request: Request, error: DailyLimitReached):
    return JSONResponse({"detail": "The limit for today is reached. Please ask a manager, or try again tomorrow"}, 429)


@app.exception_handler(TooManyWaiting)
def too_many_waiting(request: Request, error: TooManyWaiting):
    detail = "You already have many questions waiting. Please wait for some replies first"
    return JSONResponse({"detail": detail}, 429)


@app.post("/api/my-questions", status_code=204)
def send_anyway(question: Question, db: MyDatabase):
    """For "This isn't what I asked"."""
    send(db, question.text)


@app.get("/api/my-questions")
def my_questions(db: MyDatabase):
    return inbox.my_questions(db)


@app.post("/api/my-questions/seen", status_code=204)
def mark_seen(ids: list[UUID], db: MyDatabase):
    inbox.mark_seen(db, ids)


@app.get("/api/inbox")
def waiting_questions(db: ManagersDatabase):
    return inbox.waiting(db)


@app.post("/api/inbox/{question_id}/reply", status_code=204)
def reply(question_id: UUID, form: inbox.ManagerReply, db: ManagersDatabase):
    vector = inbox.meaning(form.question) if form.question else None
    try:
        inbox.reply(db, question_id, form, vector)
    except UniqueViolation:
        raise HTTPException(409, "Another manager has already answered this question") from None
    except ForeignKeyViolation:
        raise HTTPException(404, "This question no longer exists") from None


@app.get("/api/saved-answers")
def saved_answers(db: ManagersDatabase):
    return inbox.list_saved(db)


@app.put("/api/saved-answers/{id}", status_code=204)
def change_saved_answer(id: UUID, saved: inbox.SavedAnswer, db: ManagersDatabase):
    if not inbox.change_saved(db, id, saved, inbox.meaning(saved.question)):
        raise HTTPException(404, "This answer no longer exists")


@app.delete("/api/saved-answers/{id}", status_code=204)
def remove_saved_answer(id: UUID, db: ManagersDatabase):
    if not inbox.remove_saved(db, id):
        raise HTTPException(404, "This answer no longer exists")
