"""From an unanswered question to a saved answer, and who may see or do what."""
from datetime import UTC, datetime, timedelta

import pytest
from conftest import sign_in
from psycopg.errors import InsufficientPrivilege, UniqueViolation

from app.database import as_person
from app.embeddings import MODEL, embed_passages

SECRET = "We plan to add an extra waiter from February."
NOBODY = "00000000-0000-0000-0000-000000000000"


@pytest.fixture(autouse=True)
def empty(admin, accounts):
    """Start clean, and leave nothing behind for other tests."""
    def clear():
        admin.execute("delete from questions")
        admin.execute("delete from saved_answers")
    clear()
    yield
    clear()


@pytest.fixture
def web(api, login):
    """web("eve", "GET", "/inbox") sends a request as Eve."""
    tokens = {}

    def web(name, method, path, body=None):
        if name not in tokens:
            tokens[name] = sign_in(login, name).json()["access_token"]
        return api.request(method, "/api" + path, json=body, headers={"Authorization": f"Bearer {tokens[name]}"})
    return web


def reply_path(web):
    return f"/inbox/{web('mia', 'GET', '/inbox').json()[0]['id']}/reply"


def test_the_whole_loop(ask, web):
    assert ask("eve", "Can I keep my bike behind the restaurant?").json()["kind"] == "sent"
    waiting = web("mia", "GET", "/inbox").json()
    assert [(q["text"], q["asked_by"]) for q in waiting] == [("Can I keep my bike behind the restaurant?", "Eve")]
    assert web("mia", "GET", "/me").json()["waiting"] == 1

    form = {"answer": "Yes, in the rack.", "visible_to": "everyone", "question": "Can I keep my bike here?"}
    assert web("mia", "POST", reply_path(web), form).status_code == 204
    assert web("mia", "GET", "/inbox").json() == []

    assert web("eve", "GET", "/me").json()["new_replies"] == 1
    mine = web("eve", "GET", "/my-questions").json()[0]
    assert (mine["reply"], mine["author_name"], mine["is_new"]) == ("Yes, in the rack.", "Mia", True)
    assert web("eve", "POST", "/my-questions/seen", [mine["id"]]).status_code == 204
    assert web("eve", "GET", "/me").json()["new_replies"] == 0

    # The next person gets it at once, with the original question. Eve is not named.
    reply = ask("eve", "Can I keep my bicycle here?").json()
    assert reply["kind"] == "saved"
    assert {k: reply["saved"][k] for k in ("question", "answer", "author_name")} == {
        "question": "Can I keep my bike here?", "answer": "Yes, in the rack.", "author_name": "Mia"}
    assert web("mia", "GET", "/inbox").json() == []


def test_a_wrong_match_can_be_sent_on(ask, web):
    ask("eve", "Can I keep my bike behind the restaurant?")
    web("mia", "POST", reply_path(web),
        {"answer": "Yes.", "visible_to": "everyone", "question": "Can I keep my bike behind the restaurant?"})
    car = "Can I park my car behind the restaurant?"
    reply = ask("eve", car).json()
    assert reply["kind"] == "saved" and "bike" in reply["saved"]["question"]
    assert web("eve", "POST", "/my-questions", {"text": car}).status_code == 204
    assert web("mia", "GET", "/inbox").json()[0]["text"] == car


def test_a_managers_only_answer_stays_with_managers(ask, web):
    ask("eve", "Can we have more staff on Friday nights?")
    form = {"answer": SECRET, "visible_to": "managers", "question": "Can we have more staff on Friday nights?"}
    path = reply_path(web)
    assert web("mia", "POST", path, form).status_code == 422  # the separate reply is missing
    assert web("mia", "POST", path, form | {"reply": "We will tell everyone when we know."}).status_code == 204
    assert web("eve", "GET", "/my-questions").json()[0]["reply"] == "We will tell everyone when we know."
    again = ask("eve", "Are we getting an extra person on Friday nights?")
    assert again.json()["kind"] == "sent" and "February" not in again.text
    assert ask("mia", "Are we getting an extra person on Friday nights?").json()["saved"]["answer"] == SECRET


def test_a_personal_reply_is_not_saved(ask, web):
    ask("eve", "Can I get Finnish lessons through work?")
    web("mia", "POST", reply_path(web), {"answer": "Yes, you can.", "visible_to": "person"})
    assert web("eve", "GET", "/my-questions").json()[0]["reply"] == "Yes, you can."
    assert web("mia", "GET", "/saved-answers").json() == []


def test_the_manager_must_choose_who_sees_it(ask, web):
    ask("eve", "Can I get Finnish lessons through work?")
    assert web("mia", "POST", reply_path(web), {"answer": "Yes"}).status_code == 422


def test_the_second_manager_is_told_and_nothing_is_saved_twice(ask, web):
    ask("eve", "Can I get Finnish lessons through work?")
    path = reply_path(web)
    form = {"answer": "Yes", "visible_to": "everyone", "question": "Finnish lessons?"}
    assert [web("mia", "POST", path, form).status_code for _ in range(2)] == [204, 409]
    assert len(web("mia", "GET", "/saved-answers").json()) == 1
    assert web("mia", "POST", f"/inbox/{NOBODY}/reply", form).status_code == 404


def test_saved_answers_can_be_changed_and_removed(ask, web):
    ask("eve", "Can I get Finnish lessons through work?")
    web("mia", "POST", reply_path(web),
        {"answer": "Yes", "visible_to": "everyone", "question": "Can I get Finnish lessons?"})
    path = f"/saved-answers/{web('mia', 'GET', '/saved-answers').json()[0]['id']}"
    # Changing the question also changes what it is matched with.
    change = {"question": "Can I keep my bike behind the restaurant?", "answer": "No", "visible_to": "everyone"}
    assert web("mia", "PUT", path, change).status_code == 204
    assert ask("eve", "Can I keep my bicycle behind the restaurant?").json()["saved"]["answer"] == "No"
    assert [web("mia", "DELETE", path).status_code for _ in range(2)] == [204, 404]
    assert ask("eve", "Can I keep my bicycle behind the restaurant?").json()["kind"] == "sent"


def test_asking_again_makes_no_copy_and_there_is_a_limit(web):
    for text in ["Is there wifi?", "is there WIFI?", *[f"Question number {n}" for n in range(19)]]:
        assert web("eve", "POST", "/my-questions", {"text": text}).status_code == 204
    assert len(web("mia", "GET", "/inbox").json()) == 20
    assert web("eve", "POST", "/my-questions", {"text": "One more"}).status_code == 429


def test_an_ai_failure_does_not_bother_managers(ask, web):
    assert ask("eve", "please break the AI").status_code == 503
    assert web("mia", "GET", "/inbox").json() == []


@pytest.mark.parametrize("method, path, body", [
    ("GET", "/inbox", None),
    ("GET", "/saved-answers", None),
    ("POST", f"/inbox/{NOBODY}/reply", {"answer": "x", "visible_to": "person"}),
    ("PUT", f"/saved-answers/{NOBODY}", {"question": "xxx", "answer": "x", "visible_to": "everyone"}),
    ("DELETE", f"/saved-answers/{NOBODY}", None),
])
def test_employees_cannot_use_manager_pages(web, method, path, body):
    assert web("eve", method, path, body).status_code == 403


# Below: the database rules alone, as if the Python checks above had been forgotten.

@pytest.fixture
def data(admin, app_connection, person):
    """A question from another employee, and a managers-only answer. Returns the question's id."""
    asker = person("employee")
    with as_person(app_connection, asker) as db:
        id = db.execute("insert into questions (text) values ('Private?') returning id").fetchone()[0]
    admin.execute("""insert into saved_answers (question, answer, visible_to, author_name, embedding, embedding_model)
                     values ('Friday?', %s, 'managers', 'x', %s, %s)""",
                  [SECRET, embed_passages(["Friday?"])[0], MODEL])
    return id


def test_rules_hide_other_peoples_questions_and_manager_answers(acting, data):
    with acting("employee") as db:
        for table in ("questions", "replies", "saved_answers"):
            assert db.execute(f"select * from {table}").fetchall() == []
        assert db.execute("update questions set seen_at = now()").rowcount == 0
        assert db.execute("delete from saved_answers").rowcount == 0
        assert db.execute("update saved_answers set visible_to = 'everyone'").rowcount == 0


@pytest.mark.parametrize("sql", [
    "insert into replies (question_id, text) values (%(id)s, 'fake')",
    "insert into saved_answers (question, answer, visible_to, embedding, embedding_model)"
    " select 'fake', 'fake', 'everyone', array_fill(0.1::real, array[384])::vector, 'x'",
    "insert into questions (text, asked_by) values ('fake', gen_random_uuid())",
    "update questions set text = 'changed'",
])
def test_rules_stop_employees_from_writing(acting, data, sql):
    with pytest.raises(InsufficientPrivilege), acting("employee") as db:
        db.execute(sql, {"id": data})


def test_an_account_without_a_role_cannot_ask(acting):
    with pytest.raises(InsufficientPrivilege), acting(None) as db:
        db.execute("insert into questions (text) values ('Hello?')")


def test_managers_cannot_write_under_another_name(acting, data):
    with pytest.raises(InsufficientPrivilege), acting("manager") as db:
        db.execute("insert into replies (question_id, text, author_name) values (%s, 'x', 'The owner')", [data])
    with acting("manager") as db:
        db.execute("insert into replies (question_id, text) values (%s, 'x')", [data])
        assert db.execute("select author_name from replies").fetchone() == ("Test manager",)
    with pytest.raises(UniqueViolation), acting("manager") as db:
        db.execute("insert into replies (question_id, text) values (%s, 'again')", [data])


def test_saved_answers_keep_the_exact_time(ask, web):
    """A bare date showed "yesterday" shortly after midnight in Finland."""
    ask("eve", "Can I get Finnish lessons through work?")
    web("mia", "POST", reply_path(web), {"answer": "Yes", "visible_to": "everyone", "question": "Finnish lessons?"})
    saved = datetime.fromisoformat(web("mia", "GET", "/saved-answers").json()[0]["updated_on"])
    assert abs(datetime.now(UTC) - saved) < timedelta(minutes=2)
