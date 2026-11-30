"""Authenticated user identity and role inspection endpoint."""

from fastapi import APIRouter, Depends

from app.models.schemas import AuthMeResponse
from app.security.permissions import ActorIdentity, UserRole, require_roles

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.get("/me", response_model=AuthMeResponse)
async def get_auth_me(
    actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
) -> AuthMeResponse:
    """Return the backend-verified identity and server-assigned role for the caller."""
    return AuthMeResponse(
        uid=actor.uid,
        email=actor.email,
        role=actor.role.value,  # type: ignore[arg-type]
        auth_provider=actor.auth_provider,
    )
