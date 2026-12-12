"""Verifying Supabase login tokens (JWTs).

Every protected endpoint depends on `get_current_user`. The token is checked
for signature, expiry, issuer (our Supabase project), audience and role, so a
token from another project, an anon key, or a service-role key is rejected.
"""

import uuid
from dataclasses import dataclass
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings

ASYMMETRIC_ALGORITHMS = ["ES256", "RS256", "EdDSA"]
AUDIENCE = "authenticated"


@dataclass(frozen=True)
class AuthenticatedUser:
    id: uuid.UUID
    email: str | None
    claims: dict[str, Any]


class TokenVerifier:
    """Verifies Supabase access tokens.

    Asymmetric keys (current Supabase default) are fetched from the project's
    public JWKS endpoint and cached. The legacy HS256 shared secret is used
    only if configured.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._jwks: jwt.PyJWKClient | None = None
        if settings.supabase_url:
            self._jwks = jwt.PyJWKClient(
                f"{settings.supabase_issuer}/.well-known/jwks.json",
                cache_keys=True,
                lifespan=600,
            )

    def verify(self, token: str) -> dict[str, Any]:
        if not self._settings.supabase_url:
            raise jwt.InvalidTokenError("Auth is not configured (SUPABASE_URL is empty)")

        algorithm = jwt.get_unverified_header(token).get("alg")
        if algorithm == "HS256":
            if not self._settings.supabase_jwt_secret:
                raise jwt.InvalidTokenError("HS256 tokens are not accepted")
            key: Any = self._settings.supabase_jwt_secret
            algorithms = ["HS256"]
        else:
            assert self._jwks is not None
            key = self._jwks.get_signing_key_from_jwt(token).key
            algorithms = ASYMMETRIC_ALGORITHMS

        claims = jwt.decode(
            token,
            key,
            algorithms=algorithms,
            audience=AUDIENCE,
            issuer=self._settings.supabase_issuer,
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
        if claims.get("role") != "authenticated":
            raise jwt.InvalidTokenError("Token is not a signed-in user token")
        return claims


_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthenticatedUser:
    if credentials is None:
        raise _unauthorized("Not signed in")
    verifier: TokenVerifier = request.app.state.token_verifier
    try:
        # Key fetching uses blocking HTTP; keep it off the event loop.
        claims = await run_in_threadpool(verifier.verify, credentials.credentials)
        user_id = uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError):
        raise _unauthorized("Invalid or expired session") from None
    return AuthenticatedUser(id=user_id, email=claims.get("email"), claims=claims)


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
