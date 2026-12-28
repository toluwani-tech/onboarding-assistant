"""Does search find the right document, and hide manager documents from an employee?

    python scripts/check_search.py        (scripts/start.py must be running)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from pgvector.psycopg import register_vector  # noqa: E402

from app.database import LOCAL_APP_URL, ROOT, as_person, connect  # noqa: E402
from app.search import search  # noqa: E402


def main() -> None:
    questions = json.loads((ROOT / "tests" / "questions.json").read_text("utf-8"))
    with connect() as admin:
        employee = str(admin.execute("select id from profiles where role = 'employee'").fetchone()[0])
        hidden = {id for (id,) in admin.execute("select id from documents where audience = 'managers'")}
    first = total = leaks = 0
    with connect(LOCAL_APP_URL) as connection:
        register_vector(connection)
        for q in questions:
            with as_person(connection, {"sub": employee}) as db:
                matches = search(db, q["question"], limit=100)
            leaks += sum(m.document_id in hidden for m in matches)
            best, note = matches[0], ""
            if q["type"] == "covered":
                has_fact = any(q["evidence"][0] in m.content for m in matches[:5])
                total += 1
                first += best.document_id == q["source"]
                note = f"expected {q['source']}; fact in top five: {'yes' if has_fact else 'NO'}"
            print(f"{q['id']} {q['type']:<12} {best.similarity:.2f} {best.document_id:<20} {note}")
    print(f"\nRight document first: {first}/{total}. Manager passages shown to the employee: {leaks}.")


if __name__ == "__main__":
    main()
