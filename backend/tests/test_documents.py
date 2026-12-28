import pytest

from app.database import ROOT, connect
from app.documents import load, read_document, split
from app.search import search

FILES = ROOT / "documents"


def write(folder, audience="staff", label="staff", id="x"):
    path = folder / audience / f"{id}.md"
    path.parent.mkdir(exist_ok=True)
    details = f"id: {id}\ntitle: T\naudience: {label}\nupdated: 2026-01-01"
    path.write_text(f"---\n{details}\n---\n\n# T\n\nHi\n", "utf-8")
    return path


def test_each_section_becomes_a_passage_that_names_its_document():
    passages = split(read_document(FILES / "staff" / "sick-leave.md"))
    assert [name for name, _ in passages] == [
        "Telling us", "Proof of illness", "Stomach illness", "Becoming ill at work"]
    assert passages[0][1].startswith("When you are ill: Telling us\nCall the restaurant")


def test_text_before_the_first_section_is_kept():
    passages = split(read_document(FILES / "staff" / "allergies.md"))
    assert "Never guess" in passages[0][1]


def test_a_manager_document_in_the_staff_folder_is_refused(tmp_path):
    with pytest.raises(ValueError, match="does not match folder"):
        read_document(write(tmp_path, audience="staff", label="managers"))


def test_loading_twice_does_not_make_copies(admin):
    count = "select (select count(*) from documents), (select count(*) from passages)"
    before = admin.execute(count).fetchone()
    load(admin, FILES)
    assert admin.execute(count).fetchone() == before
    assert before[0] == 14


def test_a_failed_load_keeps_the_old_documents(admin, tmp_path):
    write(tmp_path)
    write(tmp_path, id="y").write_text("no details", "utf-8")
    with pytest.raises(ValueError):
        load(admin, tmp_path)
    assert admin.execute("select count(*) from documents").fetchone() == (14,)


def test_search_finds_meaning_not_only_words(admin):
    # The document says "trainers", never "sneakers".
    assert search(admin, "Can I wear my sneakers to work?")[0].document_id == "uniform"


def test_programs_can_repeat_queries_one_after_another(database_url):
    """Remembered queries from one connection used to crash the next one."""
    for _ in range(2):
        with connect(database_url("postgres")) as other:
            for n in range(8):
                assert other.execute("select %s::int", [n]).fetchone() == (n,)
