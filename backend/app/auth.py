"""Checks who is asking. Supabase signs people in; we only check its signature."""
import os
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


def issuer() -> str:
    return os.environ["SUPABASE_URL"].rstrip("/") + "/auth/v1"


@lru_cache
def _public_keys(address: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{address}/.well-known/jwks.json", timeout=5)


def read_token(token: str) -> dict:
    """The token's contents, only if Supabase signed it for signed-in users and it has not expired."""
    key = _public_keys(issuer()).get_signing_key_from_jwt(token)
    # SECURITY: we choose the allowed algorithms. Trusting the token's own choice would allow forgeries.
    return jwt.decode(token, key.key, algorithms=["ES256", "RS256"], audience="authenticated",
                      issuer=issuer(), options={"require": ["exp", "sub", "iss", "aud"]})


def signed_in(header: Annotated[HTTPAuthorizationCredentials | None,
                                Depends(HTTPBearer(auto_error=False))]) -> dict:
    if header:
        try:
            return read_token(header.credentials)
        except jwt.PyJWKClientConnectionError:
            raise HTTPException(503, "The login service cannot be reached") from None
        except jwt.PyJWTError:
            pass  # fall through: never explain why a token was refused
    raise HTTPException(401, "Please sign in", headers={"WWW-Authenticate": "Bearer"})
