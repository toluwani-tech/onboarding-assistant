import threading
import time
from uuid import uuid4

import pytest
import uvicorn
from fastapi.testclient import TestClient
from pgvector.psycopg import register_vector

from app.database import ROOT, as_person, connect, migrate
from app.documents import load
from app.people import set_role
from local_auth.server import create_account, create_app
from local_auth.temporary import free_port, temporary_database


@pytest.fixture(scope="session")
def database_url():
    with temporary_database() as url:
        yield url


@pytest.fixture(scope="session")
def admin(database_url):
    with connect(database_url("postgres")) as connection:
        migrate(connection)
        load(connection, ROOT / "documents")
        yield connection


@pytest.fixture(scope="session")
def app_connection(admin, database_url):
    """The backend's own connection, with its limited rights."""
    with connect(database_url("app_backend")) as connection:
        register_vector(connection)
        yield connection


@pytest.fixture
def person(admin):
    """Creates a person and returns their token contents. role=None: an account without a role."""
    def create(role):
        email = f"{uuid4()}@example.test"
        admin.execute("insert into auth.users (email, encrypted_password) values (%s, 'x')", [email])
        if role:
            set_role(admin, email, f"Test {role}", role)
        id = admin.execute("select id from auth.users where email = %s", [email]).fetchone()[0]
        return {"sub": str(id), "role": "authenticated"}
    return create


@pytest.fixture
def acting(app_connection, person):
    return lambda role: as_person(app_connection, person(role))


@pytest.fixture(scope="session")
def login(admin, database_url):
    """The local login service on a real port, because the backend fetches its public key from there."""
    url = f"http://127.0.0.1:{(port := free_port())}"
    service = create_app(lambda: connect(database_url("postgres")), url)
    server = uvicorn.Server(uvicorn.Config(service, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    service.state.url = url
    yield service
    server.should_exit = True
    thread.join()


@pytest.fixture(scope="session")
def api(login, database_url):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("SUPABASE_URL", login.state.url)
        patch.setenv("APP_DATABASE_URL", database_url("app_backend"))
        patch.setenv("WEB_ORIGIN", "https://staff.example.test")
        patch.setenv("QUESTIONS_PER_PERSON", "1000")
        patch.setenv("QUESTIONS_PER_DAY", "1000")
        from app.main import app
        with TestClient(app) as client:
            yield client


@pytest.fixture(scope="session")
def accounts(admin, login):
    for name, role in (("eve", "employee"), ("mia", "manager"), ("new", None)):
        create_account(admin, f"{name}@example.test", "test-password")
        if role:
            set_role(admin, f"{name}@example.test", name.title(), role)


def sign_in(login, name, password="test-password"):
    return TestClient(login).post("/auth/v1/token?grant_type=password",
                                  json={"email": f"{name}@example.test", "password": password})


@pytest.fixture
def get(api, login, accounts):
    def get(path, name):
        token = sign_in(login, name).json()["access_token"]
        return api.get(path, headers={"Authorization": f"Bearer {token}"})
    return get


@pytest.fixture
def ask(api, login, accounts):
    from app.ai import AIError, DemoWriter, get_writer
    from app.main import app
    seen = []

    class Spy(DemoWriter):
        def write(self, question, passages):
            seen.extend(p.document_id for p in passages)
            if "break the AI" in question:
                raise AIError("The AI service is busy")
            return super().write(question, passages)

    def ask(name, text):
        token = sign_in(login, name).json()["access_token"]
        return api.post("/api/questions", json={"text": text}, headers={"Authorization": f"Bearer {token}"})
    app.dependency_overrides[get_writer] = Spy
    ask.seen = seen
    yield ask
    app.dependency_overrides.clear()
