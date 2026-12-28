"""Checks the live app from the outside, like a stranger would. Needs no password.

    python scripts/check_online.py BACKEND_URL WEBSITE_URL SUPABASE_URL PUBLISHABLE_KEY
"""
import sys

import httpx


def checks(backend: str, website: str, supabase: str, key: str, client: httpx.Client):
    """Gives (what should be true, whether it is)."""
    apikey = {"apikey": key}
    yield "the backend is awake", client.get(f"{backend}/api/health").status_code == 200
    yield "strangers cannot read documents", client.get(f"{backend}/api/documents").status_code == 401

    def allowed(origin: str) -> bool:
        reply = client.options(f"{backend}/api/me", headers={
            "Origin": origin, "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization"})
        return reply.headers.get("access-control-allow-origin") == origin
    yield "our website may use the backend", allowed(website)
    yield "other websites may not", not allowed("https://example.com")
    page = client.get(website)
    yield "the website opens", page.status_code == 200 and 'id="root"' in page.text
    yield "the website has its security headers", "content-security-policy" in page.headers
    settings = client.get(f"{supabase}/auth/v1/settings", headers=apikey)
    yield "strangers cannot create accounts", settings.status_code == 200 and settings.json()["disable_signup"] is True
    keys = client.get(f"{supabase}/auth/v1/.well-known/jwks.json", headers=apikey)
    yield "login tokens use a modern signing key", keys.status_code == 200 and any(
        k.get("alg") in ("ES256", "RS256") for k in keys.json()["keys"])
    for table in ("documents", "passages", "profiles", "questions", "replies", "saved_answers", "daily_questions"):
        reply = client.get(f"{supabase}/rest/v1/{table}?limit=1", headers=apikey)
        yield f"strangers cannot read the table {table}", reply.status_code >= 400 or reply.json() == []


def main() -> None:
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    addresses = [a.rstrip("/") for a in sys.argv[1:4]]
    wrong = 0
    with httpx.Client(timeout=120, follow_redirects=True) as client:  # a sleeping free server needs a minute
        for what, good in checks(*addresses, sys.argv[4], client):
            print("OK   " if good else "WRONG", what)
            wrong += not good
    sys.exit(f"{wrong} problem(s) to fix" if wrong else 0)


if __name__ == "__main__":
    main()
