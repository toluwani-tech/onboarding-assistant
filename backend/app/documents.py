"""Reads the document files, splits them into passages and stores them."""
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import psycopg

from .embeddings import MODEL, embed_passages

AUDIENCES = ("staff", "managers")


@dataclass
class Document:
    id: str
    title: str
    audience: str
    updated_on: date
    body: str


def read_document(path: Path) -> Document:
    match = re.fullmatch(r"---\n(.*?)\n---\n(.*)", path.read_text("utf-8"), re.DOTALL)
    if not match:
        raise ValueError(f"{path.name}: the details between the --- lines are missing")
    details = dict(line.split(": ", 1) for line in match[1].splitlines())
    if missing := {"id", "title", "audience", "updated"} - details.keys():
        raise ValueError(f"{path.name}: missing {', '.join(sorted(missing))}")
    # SECURITY: folder and label must agree, so a manager document put in the
    # wrong folder (or given the wrong label) stops the load instead of leaking.
    if details["audience"] not in AUDIENCES or details["audience"] != path.parent.name:
        raise ValueError(
            f"{path.name}: audience '{details['audience']}' does not match folder '{path.parent.name}'")
    return Document(details["id"], details["title"], details["audience"],
                    date.fromisoformat(details["updated"]), match[2].strip())


def split(document: Document) -> list[tuple[str, str]]:
    """One passage per '## ' section, as (section, content). Each passage starts with the
    document title and section name, so it makes sense when read alone."""
    intro, *sections = re.split(r"^## ", document.body, flags=re.MULTILINE)
    intro = re.sub(r"^# .*\n?", "", intro).strip()
    parts = [("Introduction", intro)] if intro else []
    for section in sections:
        name, _, text = section.partition("\n")
        if text.strip():
            parts.append((name.strip(), text.strip()))
    return [(name, f"{document.title}: {name}\n{text}") for name, text in parts]


def load(db: psycopg.Connection, folder: Path) -> tuple[int, int]:
    """Make the database match the folder. It all succeeds, or nothing changes."""
    documents = [read_document(path) for path in sorted(folder.rglob("*.md"))]
    if not documents:
        raise ValueError(f"No documents found in {folder}")
    if len({d.id for d in documents}) != len(documents):
        raise ValueError("Two documents have the same id")
    passages = [(d.id, section, content) for d in documents for section, content in split(d)]
    vectors = embed_passages([content for _, _, content in passages])

    with db.transaction(), db.cursor() as cursor:
        cursor.execute("delete from documents")  # also deletes their passages
        cursor.executemany(
            "insert into documents (id, title, audience, updated_on, body) values (%s, %s, %s, %s, %s)",
            [(d.id, d.title, d.audience, d.updated_on, d.body) for d in documents])
        cursor.executemany(
            "insert into passages (document_id, section, content, embedding, embedding_model)"
            " values (%s, %s, %s, %s, %s)",
            [(*p, v, MODEL) for p, v in zip(passages, vectors, strict=True)])
    return len(documents), len(passages)
