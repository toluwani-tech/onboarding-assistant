"""Questions for managers, their replies, and answers saved for the next person.

Every function gets a connection from as_person, so the database decides what each person may do.
"""
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, StringConstraints, model_validator

from .embeddings import MODEL, embed_passages

QuestionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
AnswerText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]

# How alike two questions must be before we OFFER the saved answer. It cannot decide that they mean the
# same: "park my car" scores higher against "keep my bike" than some real repeats do. The person decides.
OFFER_FROM = 0.74
MAX_WAITING = 20


class SavedAnswer(BaseModel):
    question: QuestionText
    answer: AnswerText
    visible_to: Literal["everyone", "managers"]


class ManagerReply(BaseModel):
    answer: AnswerText
    visible_to: Literal["everyone", "managers", "person"]  # no default: the manager must choose
    question: QuestionText | None = None  # the wording others will see
    reply: AnswerText | None = None       # what the person gets when the answer is for managers only

    @model_validator(mode="after")
    def check_parts(self):
        if self.visible_to != "person" and not self.question:
            raise ValueError("A saved answer needs its question")
        if self.visible_to == "managers" and not self.reply:
            raise ValueError("Write a separate reply, because this person will not see the answer")
        return self


def meaning(question: str):
    return embed_passages([question])[0]


def _rows(db: psycopg.Connection, sql: str, values=()) -> list[dict]:
    with db.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(sql, values).fetchall()


def find_saved(db: psycopg.Connection, vector) -> dict | None:
    rows = _rows(db, """select id, question, answer, author_name, updated_on, 1 - (embedding <=> %(v)s) as similarity
                          from saved_answers where embedding_model = %(model)s
                         order by embedding <=> %(v)s, id limit 1""", {"v": vector, "model": MODEL})
    if not rows or rows[0].pop("similarity") < OFFER_FROM:
        return None
    return rows[0]


def send_to_managers(db: psycopg.Connection, text: str) -> bool:
    """False if this person already has too many waiting. Asking the same again does not make a copy."""
    waiting = [t.lower() for (t,) in db.execute(
        """select text from questions q where asked_by = auth.uid()
              and not exists (select 1 from replies r where r.question_id = q.id)""")]
    if text.lower() in waiting:
        return True
    if len(waiting) >= MAX_WAITING:
        return False
    db.execute("insert into questions (text) values (%s)", [text])
    return True


def my_questions(db: psycopg.Connection) -> list[dict]:
    return _rows(db, """select q.id, q.text, q.asked_at, r.text as reply, r.author_name, r.replied_at,
                               r.question_id is not null and q.seen_at is null as is_new
                          from questions q left join replies r on r.question_id = q.id
                         where q.asked_by = auth.uid()
                         order by coalesce(r.replied_at, q.asked_at) desc, q.id""")


def mark_seen(db: psycopg.Connection, ids: list[UUID]) -> None:
    """Only the replies that were on screen, so one that arrives meanwhile stays new."""
    db.execute("""update questions q set seen_at = now()
                   where id = any(%s) and asked_by = auth.uid() and seen_at is null
                     and exists (select 1 from replies r where r.question_id = q.id)""", [ids])


def waiting(db: psycopg.Connection) -> list[dict]:
    return _rows(db, """select q.id, q.text, q.asked_at, p.full_name as asked_by
                          from questions q join profiles p on p.id = q.asked_by
                         where not exists (select 1 from replies r where r.question_id = q.id)
                         order by q.asked_at, q.id""")


def counts(db: psycopg.Connection, role: str) -> dict:
    new = sum(q["is_new"] for q in my_questions(db))
    return {"new_replies": new, "waiting": len(waiting(db)) if role == "manager" else 0}


def reply(db: psycopg.Connection, question_id: UUID, form: ManagerReply, vector) -> None:
    """The reply and the saved answer are stored together, or not at all."""
    text = form.reply if form.visible_to == "managers" else form.answer
    db.execute("insert into replies (question_id, text) values (%s, %s)", [question_id, text])
    if form.visible_to != "person":
        db.execute("""insert into saved_answers (question, answer, visible_to, embedding, embedding_model)
                      values (%s, %s, %s, %s, %s)""", [form.question, form.answer, form.visible_to, vector, MODEL])


def list_saved(db: psycopg.Connection) -> list[dict]:
    return _rows(db, """select id, question, answer, visible_to, author_name, updated_on
                          from saved_answers order by updated_on desc, question, id""")


def change_saved(db: psycopg.Connection, id: UUID, saved: SavedAnswer, vector) -> bool:
    return db.execute("""update saved_answers set question = %s, answer = %s, visible_to = %s,
                                embedding = %s, embedding_model = %s where id = %s""",
                      [saved.question, saved.answer, saved.visible_to, vector, MODEL, id]).rowcount == 1


def remove_saved(db: psycopg.Connection, id: UUID) -> bool:
    return db.execute("delete from saved_answers where id = %s", [id]).rowcount == 1
