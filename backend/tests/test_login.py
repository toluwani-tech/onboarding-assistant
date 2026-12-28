"""Signing in, and forged or old tokens, tested through the real web addresses."""
import base64
import hashlib
import hmac
import time

import jwt
from conftest import sign_in
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.people import set_role


def test_each_role_sees_its_own_list(get):
    assert get("/api/me", "eve").json() == {
        "name": "Eve", "role": "employee", "new_replies": 0, "waiting": 0}
    assert len(get("/api/documents", "eve").json()) == 11
    assert len(get("/api/documents", "mia").json()) == 14


def test_a_hidden_document_looks_like_a_missing_one(get):
    hidden, missing = get("/api/documents/pay-levels", "eve"), get("/api/documents/no-such-thing", "eve")
    assert (hidden.status_code, hidden.json()) == (missing.status_code, missing.json())
    assert hidden.status_code == 404
    assert "15.60" in get("/api/documents/pay-levels", "mia").json()["body"]


def test_an_account_without_a_role_is_refused(get):
    assert get("/api/documents", "new").status_code == 403


def test_wrong_password_and_unknown_email_look_the_same(login, accounts):
    wrong, unknown = sign_in(login, "eve", "nope"), sign_in(login, "nobody")
    assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json())
    assert wrong.status_code == 400


def test_a_changed_role_works_at_once(get, admin, api, login):
    token = sign_in(login, "mia").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    set_role(admin, "mia@example.test", "Mia", "employee")
    try:
        assert api.get("/api/documents/pay-levels", headers=headers).status_code == 404
    finally:
        set_role(admin, "mia@example.test", "Mia", "manager")


def forge(login, key=None, algorithm="ES256", kid=None, **changes):
    now = int(time.time())
    claims = {"iss": f"{login.state.url}/auth/v1", "sub": "00000000-0000-0000-0000-000000000000",
              "aud": "authenticated", "exp": now + 60} | changes
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, key or login.state.key,
                      algorithm=algorithm, headers={"kid": kid or login.state.key_id})


def signed_with_public_key(login):
    """A classic attack: use the public key, which anyone can download, as if it were a shared password."""
    public = login.state.key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    body = forge(login, key="x" * 32, algorithm="HS256").rsplit(".", 1)[0]
    signature = hmac.new(public, body.encode(), hashlib.sha256).digest()
    return f"{body}.{base64.urlsafe_b64encode(signature).rstrip(b'=').decode()}"


def test_forged_or_old_tokens_are_refused(api, login):
    def status(token):
        return api.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code

    assert status(forge(login)) == 403  # correctly signed: gets past the check, but has no role
    other_key = ec.generate_private_key(ec.SECP256R1())
    bad = {
        "signed by someone else": forge(login, key=other_key),
        "unknown key": forge(login, key=other_key, kid="mine"),
        "expired": forge(login, exp=int(time.time()) - 5),
        "never expires": forge(login, exp=None),
        "for something else": forge(login, aud="anon"),
        "from another project": forge(login, iss="https://evil.example/auth/v1"),
        "public key used as a password": signed_with_public_key(login),
        "no signature": jwt.encode({"sub": "x"}, None, algorithm="none", headers={"kid": login.state.key_id}),
        "nonsense": "abc",
    }
    assert {name: status(token) for name, token in bad.items()} == dict.fromkeys(bad, 401)
    assert api.get("/api/me").status_code == 401


def test_asking_gives_an_answer_with_its_source(ask):
    reply = ask("eve", "I woke up with a fever. Can I just text my manager?").json()
    assert reply["kind"] == "documents" and reply["sources"][0]["document_id"] == "sick-leave"


def test_the_ai_never_receives_manager_text_for_an_employee(ask):
    ask("eve", "How much do shift leaders earn per hour?")
    assert ask.seen and not {"pay-levels", "trial-and-warnings", "cash-and-refunds"} & set(ask.seen)
    ask.seen.clear()
    reply = ask("mia", "How much do shift leaders earn per hour?").json()
    assert "pay-levels" in ask.seen and "15.60" in reply["text"]


def test_bad_questions_and_ai_failures(ask, api):
    assert ask("eve", "  ").status_code == 422
    assert ask("eve", "x" * 501).status_code == 422
    assert ask("new", "When am I paid?").status_code == 403
    assert api.post("/api/questions", json={"text": "When am I paid?"}).status_code == 401
    failed = ask("eve", "please break the AI")
    assert (failed.status_code, failed.json()["detail"]) == (503, "The AI service is busy")
