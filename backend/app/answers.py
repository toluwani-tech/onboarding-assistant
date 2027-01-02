"""Turns a draft from the AI into an answer we are willing to show, or into "I don't know"."""
import logging
import re
from dataclasses import dataclass

from .ai import Draft, Writer
from .search import Match

log = logging.getLogger("uvicorn.error")


@dataclass
class Source:
    document_id: str
    title: str
    section: str
    text: str  # the whole section, shown under the answer in case the AI left out something important


@dataclass
class Answer:
    text: str
    sources: list[Source]


# "One" is left out of answers, because it is often not a number ("no one", "one of them").
NUMBER_WORDS = dict(zip(
    "two three four five six seven eight nine ten eleven twelve fifteen twenty thirty forty fifty sixty".split(),
    "2 3 4 5 6 7 8 9 10 11 12 15 20 30 40 50 60".split(), strict=True))


def _plain(text: str) -> str:
    """Ignore differences that do not change the meaning: layout, bold marks, capitals and curly quotes."""
    text = re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", text, flags=re.MULTILINE)  # "- " and "1. " in lists
    text = re.sub(r"(?<=[.!?:])\s+(?:-|\d{1,2}\.)\s+", " ", text)  # the same when a list is copied on one line
    text = text.replace("**", "").replace("|", " ").replace("\u2019", "'").replace("\u2011", "-")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


def _numbers(text: str) -> set[str]:
    """Every number, whether written as "3" or "three"."""
    text = _plain(text)
    words = {NUMBER_WORDS[w] for w in re.findall(r"[a-z]+", text) if w in NUMBER_WORDS}
    return words | set(re.findall(r"\d+(?:[.,:]\d+)*", text))


def problem_with(draft: Draft, question: str, passages: list[Match]) -> str | None:
    """Why this draft must not be shown, or None. The AI may invent things, so we check its proof ourselves."""
    if not draft.answer.strip() or not draft.quotes:
        return "no proof given"
    for quote in draft.quotes:
        if not 1 <= quote.passage <= len(passages):
            return "names a passage that does not exist"
        words = _plain(quote.words).strip(" .\"'\u2026")  # dots or quote marks around it
        if len(words) < 8 or words not in _plain(passages[quote.passage - 1].content):
            return "quotes words that are not in the passage"
    proof = " ".join(passages[q.passage - 1].content for q in draft.quotes)
    known = _numbers(proof) | _numbers(question) | ({"1"} if re.search(r"\bone\b", proof.lower()) else set())
    if _numbers(draft.answer) - known:
        return "contains a number that is not in its sources"
    return None


def answer(question: str, passages: list[Match], writer: Writer) -> Answer | None:
    """None means: we don't know."""
    if not passages:
        return None
    draft = writer.write(question, passages)
    if not draft.answered:
        return None
    if problem := problem_with(draft, question, passages):
        log.warning("Answer held back: %s", problem)
        return None
    sources: dict[tuple[str, str], Source] = {}
    for quote in draft.quotes:
        p = passages[quote.passage - 1]
        section_text = p.content.split("\n", 1)[1]  # without the "title: section" line
        sources.setdefault((p.document_id, p.section), Source(p.document_id, p.title, p.section, section_text))
    return Answer(draft.answer.strip(), list(sources.values()))
