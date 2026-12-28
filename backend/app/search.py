"""Finds the passages whose meaning is closest to a question."""
from dataclasses import dataclass

import psycopg

from .embeddings import MODEL, embed_question


@dataclass
class Match:
    document_id: str
    title: str
    section: str
    content: str
    similarity: float  # higher means closer in meaning; 1 is the most possible


def search(db: psycopg.Connection, question: str, limit: int = 5) -> list[Match]:
    """Pass a connection from as_person: the database then searches only what that person may read."""
    # <=> is pgvector's cosine distance: 0 means the same direction, so similarity = 1 - distance.
    rows = db.execute(
        """select d.id, d.title, p.section, p.content, 1 - (p.embedding <=> %(v)s) as similarity
             from passages p join documents d on d.id = p.document_id
            where p.embedding_model = %(model)s
            order by p.embedding <=> %(v)s, p.id
            limit %(limit)s""",
        {"v": embed_question(question), "model": MODEL, "limit": limit})
    return [Match(*row) for row in rows]
