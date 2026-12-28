"""The database rules, tested from the backend's own connection."""
import pytest
from psycopg.errors import InsufficientPrivilege

from app.database import as_person
from app.search import search

MANAGER_DOCUMENTS = {"pay-levels", "trial-and-warnings", "cash-and-refunds"}


def visible(db, table="passages", column="document_id"):
    return {id for (id,) in db.execute(f"select {column} from {table}")}


def test_employees_see_staff_documents_only(acting):
    with acting("employee") as db:
        assert len(visible(db, "documents", "id")) == 11
        assert not visible(db, "documents", "id") & MANAGER_DOCUMENTS
        assert visible(db) == visible(db, "documents", "id")


def test_managers_see_everything(acting):
    with acting("manager") as db:
        assert len(visible(db, "documents", "id")) == 14
        assert visible(db) >= MANAGER_DOCUMENTS


def test_an_account_without_a_role_sees_nothing(acting):
    with acting(None) as db:
        assert not visible(db) and not visible(db, "documents", "id")


def test_search_obeys_the_rules(acting):
    question = "How much do shift leaders earn per hour?"
    with acting("manager") as db:
        assert search(db, question)[0].document_id == "pay-levels"
    with acting("employee") as db:
        found = {m.document_id for m in search(db, question, limit=100)}
        assert found and not found & MANAGER_DOCUMENTS


def test_employees_see_only_their_own_profile(acting, person):
    person("manager")
    with acting("employee") as db:
        assert db.execute("select role from profiles").fetchall() == [("employee",)]


@pytest.mark.parametrize("sql", [
    "update profiles set role = 'manager'",
    "insert into profiles values (gen_random_uuid(), 'x', 'manager')",
    "update documents set audience = 'staff'",
    "delete from passages",
    "truncate documents cascade",
    "select encrypted_password from auth.users",
])
@pytest.mark.parametrize("role", ["employee", "manager"])
def test_nobody_can_change_data_or_read_passwords(acting, role, sql):
    with pytest.raises(InsufficientPrivilege), acting(role) as db:
        db.execute(sql)


def test_claiming_to_be_a_manager_does_not_help(app_connection, person):
    claims = person("employee") | {"user_metadata": {"role": "manager"}, "user_role": "manager"}
    with as_person(app_connection, claims) as db:
        assert not visible(db) & MANAGER_DOCUMENTS


@pytest.mark.parametrize("sql", ["select * from documents", "select * from profiles",
                                 "set role service_role", "set role postgres"])
def test_the_backend_has_no_rights_of_its_own(app_connection, sql):
    with pytest.raises(InsufficientPrivilege):
        app_connection.execute(sql)


def test_visitors_who_are_not_signed_in_get_nothing(admin):
    for table in ("documents", "passages", "profiles", "questions", "replies", "saved_answers"):
        with pytest.raises(InsufficientPrivilege), admin.transaction():
            admin.execute("set local role anon")
            admin.execute(f"select * from {table}")


def test_the_next_request_does_not_inherit_the_previous_person(app_connection, acting):
    with acting("manager") as db:
        assert visible(db)
    assert app_connection.execute("select current_user::text").fetchone() == ("app_backend",)
    claims = app_connection.execute("select current_setting('request.jwt.claims', true)").fetchone()[0]
    assert not claims


def test_acting_for_two_people_at_once_is_refused(app_connection, person):
    manager, employee = person("manager"), person("employee")
    with as_person(app_connection, manager):
        with pytest.raises(RuntimeError), as_person(app_connection, employee):
            pass


def test_every_table_has_row_level_security(admin):
    assert admin.execute("select relname::text from pg_class where relkind in ('r', 'p')"
                         " and not relrowsecurity and relnamespace = 'public'::regnamespace").fetchall() == []
