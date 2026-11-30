"""Backend role and identity verification integrating Firebase Auth and server-side roles."""

from enum import Enum
from typing import Callable

from fastapi import Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.config import get_settings
from app.services.exceptions import AuthenticationError, AuthorizationError
from app.services.firestore_repository import FirestoreRepository, get_repository


class UserRole(str, Enum):
    """Backend-controlled application roles."""

    OPERATOR = "OPERATOR"
    SUPERVISOR = "SUPERVISOR"


class ActorIdentity(BaseModel):
    """Authenticated actor identity passed to backend domain services."""

    uid: str = Field(..., min_length=1, max_length=128)
    role: UserRole
    email: str | None = None
    auth_provider: str = Field(default="firebase")


def assert_role(actor: ActorIdentity, allowed_roles: tuple[UserRole, ...]) -> None:
    """Enforce backend role check independent of FastAPI routes."""
    if not actor.uid or not actor.uid.strip():
        raise AuthorizationError("Authenticated actor UID is required.")
    if actor.role not in allowed_roles:
        allowed = ", ".join(r.value for r in allowed_roles)
        raise AuthorizationError(
            f"Role '{actor.role.value}' is not authorized for this action. Required: {allowed}."
        )


def assert_supervisor(actor: ActorIdentity) -> None:
    """Enforce that the authenticated actor holds the SUPERVISOR role."""
    assert_role(actor, (UserRole.SUPERVISOR,))


def assert_operator_or_supervisor(actor: ActorIdentity) -> None:
    """Enforce that the authenticated actor holds OPERATOR or SUPERVISOR role."""
    assert_role(actor, (UserRole.OPERATOR, UserRole.SUPERVISOR))


async def get_current_actor(
    request: Request,
    repo: FirestoreRepository = Depends(get_repository),
) -> ActorIdentity:
    """Resolve authenticated actor from Firebase ID token and server-controlled role records.

    Fail-closed by default:
    - Verifies `Authorization: Bearer <Firebase ID token>` via Firebase Admin SDK.
    - Resolves role from server-controlled Firestore `user_roles/{uid}` (or verified custom claim).
    - Never trusts client-provided UID or role headers when a Bearer token is supplied.
    - Test identity headers are strictly disabled in production and off by default everywhere.
    """
    from app.security.firebase_auth import resolve_server_role, verify_firebase_id_token

    auth_header = request.headers.get("Authorization")
    if auth_header is not None:
        scheme, _, token = auth_header.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authorization header must use Bearer <Firebase ID token> format.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        try:
            verified = verify_firebase_id_token(token)
        except AuthenticationError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=exc.message,
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

        try:
            role = resolve_server_role(verified.uid, repo, verified.custom_claims)
        except AuthorizationError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=exc.message,
            ) from exc

        return ActorIdentity(
            uid=verified.uid,
            role=role,
            email=verified.email,
            auth_provider="firebase",
        )

    cfg = get_settings()
    if cfg.allow_test_identity_headers and cfg.environment != "production":
        uid = request.headers.get("X-Test-Actor-UID")
        role_raw = request.headers.get("X-Test-Actor-Role")
        if uid and role_raw:
            try:
                role = UserRole(role_raw.upper())
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid test actor role header.",
                    headers={"WWW-Authenticate": "Bearer"},
                ) from exc
            return ActorIdentity(
                uid=uid.strip(),
                role=role,
                email=request.headers.get("X-Test-Actor-Email"),
                auth_provider="test_header",
            )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing Authorization Bearer token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_roles(*allowed_roles: UserRole) -> Callable[[ActorIdentity], ActorIdentity]:
    """FastAPI dependency factory enforcing role-based authorization."""

    def _dependency(actor: ActorIdentity = Depends(get_current_actor)) -> ActorIdentity:
        try:
            assert_role(actor, allowed_roles)
        except AuthorizationError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=exc.message,
            ) from exc
        return actor

    return _dependency
