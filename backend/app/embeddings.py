"""Turns text into 384 numbers that represent its meaning. Similar meanings get similar numbers."""
from functools import lru_cache

MODEL = "BAAI/bge-small-en-v1.5"  # small enough to run on an ordinary computer


@lru_cache
def _model():
    from fastembed import TextEmbedding
    return TextEmbedding(MODEL)


def embed_passages(texts: list[str]) -> list:
    return list(_model().embed(texts))


def embed_question(text: str):
    return next(iter(_model().query_embed(text)))
