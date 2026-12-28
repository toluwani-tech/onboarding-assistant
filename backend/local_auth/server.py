"""LOCAL ONLY: a small imitation of Supabase's login service, so you can develop without an account.

It answers the same two addresses the app uses. The real Supabase replaces it by changing SUPABASE_URL.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

import jwt
import psycopg
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def password_matches(password: str, stored: str) -> bool:
    salt = base64.b64decode(stored.split("$")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


NOBODY = hash_password(secrets.token_urlsafe())


def create_account(db: psycopg.Connection, email: str, password: str) -> None:
    db.execute("insert into auth.users (email, encrypted_password) values (%s, %s)",
               [email.lower(), hash_password(password)])


class Login(BaseModel):
    email: str
    password: str


def create_app(connect_admin, public_url: str) -> FastAPI:
    app = FastAPI(title="Local login service")
    # A new key at every start: old local sessions simply stop working.
    key, key_id = ec.generate_private_key(ec.SECP256R1()), secrets.token_hex(8)
    app.state.key, app.state.key_id = key, key_id

    @app.get("/auth/v1/.well-known/jwks.json")
    def public_keys():
        public = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(key.public_key()))
        return {"keys": [public | {"kid": key_id, "alg": "ES256", "use": "sig"}]}

    @app.post("/auth/v1/token")
    def sign_in(login: Login, grant_type: str):
        if grant_type != "password":
            raise HTTPException(400, "Only grant_type=password works locally")
        with connect_admin() as db:
            row = db.execute("select id, encrypted_password from auth.users where email = %s",
                             [login.email.lower()]).fetchone()
        # Check a password even when the account is unknown, so both cases take equally long.
        if not password_matches(login.password, row[1] if row else NOBODY) or not row:
            raise HTTPException(400, "Invalid login credentials")
        now = int(time.time())
        token = jwt.encode(
            {"iss": f"{public_url}/auth/v1", "sub": str(row[0]), "aud": "authenticated",
             "role": "authenticated", "email": login.email.lower(), "iat": now, "exp": now + 3600},
            key, algorithm="ES256", headers={"kid": key_id})
        return {"access_token": token, "token_type": "bearer", "expires_in": 3600}

    return app


def local_app() -> FastAPI:
    from app.database import connect
    return create_app(connect, os.environ["SUPABASE_URL"])
