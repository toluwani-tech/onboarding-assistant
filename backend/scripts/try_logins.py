"""Signs in as both demo people and shows what each may see.

    python scripts/try_logins.py       (scripts/start.py must be running)
"""
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

PASSWORDS = json.loads((Path(__file__).parents[1] / ".data" / "demo-accounts.json").read_text("utf-8"))


def call(url: str, token: str | None = None, body: dict | None = None):
    headers = {"Content-Type": "application/json"} | ({"Authorization": f"Bearer {token}"} if token else {})
    try:
        with urlopen(Request(url, json.dumps(body).encode() if body else None, headers)) as reply:
            return reply.status, json.load(reply)
    except HTTPError as error:
        return error.code, json.load(error)


print("Not signed in:", call("http://127.0.0.1:8100/api/documents"))
for email, password in PASSWORDS.items():
    _, session = call("http://127.0.0.1:5435/auth/v1/token?grant_type=password",
                      body={"email": email, "password": password})
    token = session["access_token"]
    _, me = call("http://127.0.0.1:8100/api/me", token)
    _, documents = call("http://127.0.0.1:8100/api/documents", token)
    status, _ = call("http://127.0.0.1:8100/api/documents/pay-levels", token)
    print(f"{me['name']} ({me['role']}) sees {len(documents)} documents. Opening 'pay-levels': {status}")
