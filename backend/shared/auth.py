"""
Authentication and authorization dependencies shared across services.
"""

import secrets
from typing import Dict, Iterable, Any, Optional

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from .config import settings
from .security import decode_token

bearer_scheme = HTTPBearer(auto_error=False)


def _internal_token_ok(token: Optional[str]) -> bool:
    """True when the caller presents the shared service-to-service token."""
    expected = settings.INTERNAL_SERVICE_TOKEN or ""
    if not token or not expected:
        return False
    try:
        return secrets.compare_digest(token, expected)
    except Exception:
        return False


def require_authentication_or_internal(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    x_internal_token: Optional[str] = Header(default=None, alias="X-Internal-Token"),
) -> Dict[str, Any]:
    """Accept a user JWT or the internal service token.

    The internal token is how reporting and the API gateway read ingestion
    and alert snapshots without a user session. It is not forwarded by the
    gateway from external clients.
    """
    if _internal_token_ok(x_internal_token):
        return {"sub": "internal-service", "role": "system_admin", "internal": True}

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization token",
        )

    try:
        return decode_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc


def require_authentication(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> Dict[str, Any]:
    """
    Ensure a valid Bearer token is provided and return its payload.
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization token",
        )

    token = credentials.credentials
    try:
        payload = decode_token(token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    return payload


def require_roles(allowed_roles: Iterable[str]):
    """
    Dependency factory that enforces membership in the allowed role set.
    """

    allowed = set(allowed_roles)

    def verifier(
        payload: Dict[str, Any] = Depends(require_authentication),
    ) -> Dict[str, Any]:
        role = payload.get("role")
        if role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )
        return payload

    return verifier


def require_roles_or_internal(allowed_roles: Iterable[str]):
    """Like require_roles, but also accepts the internal service token."""

    allowed = set(allowed_roles)

    def verifier(
        payload: Dict[str, Any] = Depends(require_authentication_or_internal),
    ) -> Dict[str, Any]:
        role = payload.get("role")
        if role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )
        return payload

    return verifier
