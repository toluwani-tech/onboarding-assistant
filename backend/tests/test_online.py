"""The parts that only matter once the app is on the internet."""
import httpx
import pytest

from scripts.check_online import checks
from scripts.setup_online import backend_url


def preflight(api, origin):
    return api.options("/api/me", headers={"Origin": origin, "Access-Control-Request-Method": "GET",
                                           "Access-Control-Request-Headers": "authorization"})


def test_only_our_own_website_may_call_the_backend(api, login):
    ours = "https://staff.example.test"
    assert preflight(api, ours).headers["access-control-allow-origin"] == ours
    assert "access-control-allow-origin" not in preflight(api, "https://evil.example").headers


def test_health_needs_no_sign_in(api):
    assert api.get("/api/health").json() == {"ok": True, "ai": "demo"}


def test_the_daily_limits(ask, admin, monkeypatch):
    admin.execute("delete from daily_questions")
    monkeypatch.setenv("QUESTIONS_PER_PERSON", "2")
    question = "When am I paid?"
    assert [ask("eve", question).status_code for _ in range(3)] == [200, 200, 429]
    assert ask("mia", question).status_code == 200  # another person still can
    monkeypatch.setenv("QUESTIONS_PER_DAY", "3")
    refused = ask("mia", question)
    assert refused.status_code == 429 and "limit for today" in refused.json()["detail"]
    admin.execute("update daily_questions set day = day - 1")
    assert ask("eve", question).status_code == 200  # a new day
    admin.execute("delete from daily_questions")


def test_a_refused_question_never_reaches_the_ai(ask, monkeypatch):
    monkeypatch.setenv("QUESTIONS_PER_PERSON", "0")
    ask.seen.clear()
    assert ask("eve", "When am I paid?").status_code == 429 and ask.seen == []


@pytest.mark.parametrize("admin_url, expected", [
    ("postgresql://postgres.abc:p%40ss@aws-1-eu-north-1.pooler.supabase.com:5432/postgres",
     "postgresql://app_backend.abc:s%2Fcret@aws-1-eu-north-1.pooler.supabase.com:5432/postgres?sslmode=require"),
    ("postgresql://postgres:x@db.abc.supabase.co:5432/postgres",
     "postgresql://app_backend:s%2Fcret@db.abc.supabase.co:5432/postgres?sslmode=require")])
def test_the_backends_own_database_address(admin_url, expected):
    assert backend_url(admin_url, "s/cret") == expected


def test_a_new_password_can_be_set_without_sending_it(admin):
    from psycopg import sql
    scrambled = admin.pgconn.encrypt_password(b"secret", b"app_backend", b"scram-sha-256").decode()
    admin.execute(sql.SQL("alter role app_backend password {}").format(sql.Literal(scrambled)))
    assert scrambled.startswith("SCRAM-SHA-256$") and "secret" not in scrambled


def online(leaky):
    def handle(request):
        path, origin = request.url.path, request.headers.get("origin")
        if path == "/api/health":
            return httpx.Response(200, json={"ok": True})
        if path == "/api/me":
            fine = leaky or origin == "https://web"
            return httpx.Response(200, headers={"access-control-allow-origin": origin} if fine else {})
        if path == "/api/documents":
            return httpx.Response(200 if leaky else 401)
        if path.endswith("settings"):
            return httpx.Response(200, json={"disable_signup": not leaky})
        if path.endswith("jwks.json"):
            return httpx.Response(200, json={"keys": [] if leaky else [{"alg": "ES256"}]})
        if path.startswith("/rest/"):
            return httpx.Response(200, json=[{"id": 1}] if leaky else [])
        return httpx.Response(200, text='<div id="root">', headers={} if leaky else {"content-security-policy": "x"})
    client = httpx.Client(transport=httpx.MockTransport(handle))
    return dict(checks("https://api", "https://web", "https://db", "key", client))


def test_the_outside_check_notices_a_badly_set_up_app():
    assert all(online(leaky=False).values())
    wrong = [what for what, good in online(leaky=True).items() if not good]
    assert len(wrong) == 12  # everything except: backend awake, our website allowed, website opens
