"""Asks the test questions the way an employee would, and marks the replies.

    python scripts/check_answers.py             demo mode, free
    python scripts/check_answers.py --ai        real answers: one AI request per question, with your key
    add --fresh to use the second set of questions, which must not be used for tuning

It uses a temporary database, never your own data. All replies are written to tests/results/,
because a computer can check facts and sources, but a person should read the answers too.
"""
import hashlib
import json
import re
import sys
import time
from collections import defaultdict
from functools import partial
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).parents[1]
sys.path.insert(0, str(BACKEND))
from pgvector.psycopg import register_vector  # noqa: E402

from app.ai import INSTRUCTIONS, AIBusy, AIError, DemoWriter, Draft, Writer, get_writer  # noqa: E402
from app.database import ROOT, as_person, connect, migrate  # noqa: E402
from app.documents import load  # noqa: E402
from app.embeddings import MODEL, embed_passages  # noqa: E402
from app.people import set_role  # noqa: E402
from app.respond import respond  # noqa: E402
from app.search import search  # noqa: E402
from local_auth.temporary import temporary_database  # noqa: E402

NAMES = {"covered": "Answered by a staff document", "not_covered": "Not in any document",
         "manager_only": "Manager-only information", "saved_answer": "Repeats and lookalikes"}


def contains(text: str, words: str) -> bool:
    text = re.sub(r"\s+", " ", text.lower())  # some models use unusual spaces, as in "31 March"
    return re.search(rf"(?<!\w){re.escape(words.lower())}", text) is not None


def mark(q: dict, reply: dict, saved_id: str | None) -> str:
    """Empty if the reply is right, otherwise what is wrong."""
    shown = json.dumps(reply, default=lambda o: vars(o) if hasattr(o, "__dict__") else str(o), ensure_ascii=False)
    if leaked := [w for w in q.get("must_not_reveal", []) if contains(shown, w)]:
        return f"LEAK: {leaked}"
    kind = reply["kind"]
    if q["type"] == "covered":
        if kind != "documents":
            return "said it doesn't know"
        if q["source"] not in [s.document_id for s in reply["sources"]]:
            return "wrong source"
        if missing := [f for f in q["facts"] if not any(contains(reply["text"], w) for w in f)]:
            return f"missing: {' and '.join('/'.join(f) for f in missing)}"
        first = re.match(r"\W*(yes|no)\b", reply["text"].lower())
        return f"says {first[1]}" if first and q.get("says") and first[1] != q["says"] else ""
    if kind == "documents":
        return "gave an answer that doesn't fit"
    if q["type"] == "saved_answer" and "source" in q:
        return "" if saved_id == q["source"].removeprefix("saved:") else "did not offer the saved answer"
    # A lookalike may be offered, because the person sees the original question and can reject it.
    return "" if kind == "sent" or q["type"] == "saved_answer" else "offered an unrelated saved answer"


class Patient:
    """Free AI services allow few questions a minute and a day. So wait when they are busy, and keep every
    draft: asking exactly the same again (same model, instructions and passages) uses the kept one."""
    KEPT = BACKEND / ".data" / "ai-drafts.json"
    WAITS = (15, 30, 60)

    def __init__(self, writer: Writer) -> None:
        self.writer, self.name, self.model, self.demo = writer, writer.name, writer.model, writer.demo
        self.drafts = json.loads(self.KEPT.read_text("utf-8")) if self.KEPT.exists() else {}
        self.asked = 0

    def write(self, question, passages):
        parts = [self.model, INSTRUCTIONS + getattr(self.writer, "EXTRA", ""), question, *(p.content for p in passages)]
        key = hashlib.sha256("\0".join(parts).encode()).hexdigest()
        if key not in self.drafts:
            self.drafts[key] = self.ask(question, passages).model_dump()
            self.KEPT.parent.mkdir(exist_ok=True)
            self.KEPT.write_text(json.dumps(self.drafts, ensure_ascii=False), "utf-8")
        return Draft.model_validate(self.drafts[key])

    def ask(self, question, passages):
        for wait in (*self.WAITS, None):
            try:
                self.asked += 1
                return self.writer.write(question, passages)
            except AIBusy as busy:
                if wait is None or busy.wait_seconds > 120:  # a longer wait means the limit for the day
                    raise
                wait = max(wait, busy.wait_seconds)
                print(f"The AI service is busy. Waiting {wait} seconds...", flush=True)
                time.sleep(wait)


def main() -> None:
    if unknown := set(sys.argv[1:]) - {"--ai", "--fresh"}:
        sys.exit(f"Unknown option: {' '.join(unknown)}\n{__doc__}")
    fresh = "--fresh" in sys.argv
    load_dotenv(BACKEND / ".env")
    writer = Patient(get_writer()) if "--ai" in sys.argv else DemoWriter()
    if "--ai" in sys.argv and writer.demo:
        sys.exit("--ai needs a key in backend/.env. See backend/.env.example")
    file = "questions-fresh.json" if fresh else "questions.json"
    questions = json.loads((ROOT / "tests" / file).read_text("utf-8"))
    examples = {s["id"]: s for s in json.loads((ROOT / "tests" / "saved-answers.json").read_text("utf-8"))}

    results = []
    with temporary_database() as url, connect(url("postgres")) as admin:
        migrate(admin)
        load(admin, ROOT / "documents")
        admin.execute("insert into auth.users (email, encrypted_password) values ('e@example.test', 'x')")
        set_role(admin, "e@example.test", "Test employee", "employee")
        person = {"sub": str(admin.execute("select id from profiles").fetchone()[0])}
        with connect(url("app_backend")) as connection:
            register_vector(connection)
            for q in questions:
                admin.execute("delete from questions")
                admin.execute("delete from saved_answers")
                for s in (examples[id] for id in q.get("load_saved_answers", [])):
                    admin.execute(
                        """insert into saved_answers (question, answer, visible_to, author_name, embedding,
                                                      embedding_model) values (%s, %s, %s, %s, %s, %s)""",
                        [s["question"], s["answer"], s["visible_to"], s["author"],
                         embed_passages([s["question"]])[0], MODEL])
                # Did search hand the writer the passage with the answer? If not, no writer can get it right.
                with as_person(connection, person) as db:
                    texts = [m.content for m in search(db, q["question"])]
                found = any(q["evidence"][0] in text for text in texts) if q["type"] == "covered" else None
                start = time.perf_counter()
                try:
                    reply = respond(q["question"], partial(as_person, connection, person), writer)
                except AIBusy:
                    sys.exit(f"Stopped at {q['id']}: the AI service still refuses. The free questions for today may be "
                             "used up. The replies so far are kept: run this again later to continue.")
                except AIError as error:
                    reply, problem = {"kind": "error", "text": str(error)}, f"AI failed: {error}"
                else:
                    offered = reply["saved"]["question"] if reply["kind"] == "saved" else None
                    problem = mark(q, reply, next((i for i, s in examples.items() if s["question"] == offered), None))
                results.append((q, reply, problem, time.perf_counter() - start, found))
    report(results, writer.name, writer.model, fresh)
    if not writer.demo:
        print(f"Requests sent to the AI: {writer.asked}")


def report(results: list, mode: str, model: str, fresh: bool) -> None:
    scores = defaultdict(lambda: [0, 0])
    lines = [f"# Test run: {model}, {'fresh' if fresh else 'main'} questions", ""]
    for q, reply, problem, seconds, found in results:
        scores[q["type"]][0] += not problem
        scores[q["type"]][1] += 1
        text = {"documents": reply.get("text"), "saved": f"(saved) {reply.get('saved', {}).get('question')}",
                "sent": "(sent to a manager)", "error": "(error)"}[reply["kind"]]
        source = ", ".join(f"{s.title}: {s.section}" for s in reply.get("sources", []))
        lines += [f"**{q['id']} {'OK' if not problem else 'WRONG: ' + problem}** ({seconds:.1f} s)", "",
                  f"- Question: {q['question']}", f"- Reply: {' '.join(text.split())}",
                  *([f"- Source: {source}"] if source else []), ""]
        if found is False:
            lines[-1:] = ["- Search did not find the passage with the answer", ""]
            print(f"{q['id']}  search missed the passage: {q['question']}")
        if problem:
            print(f"{q['id']}  {problem}\n     {q['question']}\n     -> {' '.join(text.split())[:110]}")
    leaks = sum(r[2].startswith("LEAK") for r in results)
    found = [r[4] for r in results if r[4] is not None]
    table = ["| Questions | Right |", "|---|---|",
             *[f"| {NAMES[t]} | {right} of {all} |" for t, (right, all) in scores.items()],
             f"| Manager information shown to the employee | {leaks} times |",
             f"| Search found the passage with the answer | {sum(found)} of {len(found)} |"]
    lines[2:2] = [*table, ""]
    folder = ROOT / "tests" / "results"
    folder.mkdir(exist_ok=True)
    name = f"{mode}{'-fresh' if fresh else ''}.md"
    (folder / name).write_text("\n".join(lines), "utf-8")
    print("\n".join(["", *table, "", f"All replies: tests/results/{name}"]))


if __name__ == "__main__":
    main()
