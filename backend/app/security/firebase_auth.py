"""Firebase Admin SDK initialization, ID token verification, and server-side role resolution."""

from __future__ import annotations

import logging
import threading
from typing import Any

import firebase_admin
from firebase_admin import auth as fb_auth
from pydantic import BaseModel, Field

from app.config import get_settings
from app.security.permissions import UserRole
from app.services.exceptions import AuthenticationError, AuthorizationError
from app.services.firestore_repository import FirestoreRepository

logger = logging.getLogger("resolvedock.auth")

_FIREBASE_APP_LOCK = threading.Lock()


class VerifiedFirebaseToken(BaseModel):
    """Normalized identity extracted from a verified Firebase ID token."""

    uid: str = Field(..., min_length=1)
    email: str | None = None
    email_verified: bool = False
    custom_claims: dict[str, Any] = Field(default_factory=dict)


def get_firebase_app(project_id: str | None = None) -> firebase_admin.App:
    """Initialize (once) and return the Firebase Admin App using ADC.

    Never uses service-account JSON private keys; relies on local ADC during
    development and the attached runtime service account on Cloud Run.
    """
    cfg = get_settings()
    resolved_project_id = project_id or cfg.gcp_project_id

    with _FIREBASE_APP_LOCK:
        if firebase_admin._apps:
            existing = firebase_admin.get_app()
            existing_project = existing.project_id
            if existing_project and existing_project != resolved_project_id:
                raise AuthenticationError(
                    f"Firebase Admin initialized for '{existing_project}', expected '{resolved_project_id}'.",
                    error_code="FIREBASE_INIT_ERROR",
                )
            return existing

        try:
            app = firebase_admin.initialize_app(
                options={"projectId": resolved_project_id}
            )
            logger.info("Initialized Firebase Admin SDK for project=%s via ADC", resolved_project_id)
            return app
        except Exception as exc:
            logger.exception("Failed to initialize Firebase Admin SDK")
            raise AuthenticationError(
                f"Firebase Admin initialization failed: {exc}",
                error_code="FIREBASE_INIT_ERROR",
            ) from exc


def verify_firebase_id_token(
    id_token: str,
    *,
    check_revoked: bool = True,
    project_id: str | None = None,
) -> VerifiedFirebaseToken:
    """Verify a Firebase ID token and reject missing, invalid, expired, or revoked tokens."""
    token = id_token.strip()
    if not token:
        raise AuthenticationError("Missing Firebase ID token.", error_code="MISSING_TOKEN")

    app = get_firebase_app(project_id=project_id)
    try:
        decoded = fb_auth.verify_id_token(token, app=app, check_revoked=check_revoked)
    except fb_auth.ExpiredIdTokenError as exc:
        raise AuthenticationError("Firebase ID token has expired.", error_code="TOKEN_EXPIRED") from exc
    except fb_auth.RevokedIdTokenError as exc:
        raise AuthenticationError("Firebase ID token has been revoked.", error_code="TOKEN_REVOKED") from exc
    except fb_auth.UserDisabledError as exc:
        raise AuthenticationError("User account has been disabled.", error_code="USER_DISABLED") from exc
    except fb_auth.InvalidIdTokenError as exc:
        raise AuthenticationError("Invalid Firebase ID token.", error_code="INVALID_TOKEN") from exc
    except fb_auth.CertificateFetchError as exc:
        logger.exception("Failed to fetch Firebase public certificates")
        raise AuthenticationError(
            "Unable to verify Firebase token certificates.",
            error_code="AUTH_UNAVAILABLE",
        ) from exc
    except ValueError as exc:
        raise AuthenticationError("Malformed Firebase ID token.", error_code="INVALID_TOKEN") from exc
    except Exception as exc:
        logger.exception("Unexpected Firebase token verification error")
        raise AuthenticationError("Authentication verification failed.", error_code="INVALID_TOKEN") from exc

    uid = str(decoded.get("uid") or decoded.get("sub") or "").strip()
    if not uid:
        raise AuthenticationError("Verified token is missing user UID.", error_code="INVALID_TOKEN")

    standard_keys = {
        "iss",
        "aud",
        "auth_time",
        "user_id",
        "sub",
        "iat",
        "exp",
        "email",
        "email_verified",
        "firebase",
        "uid",
    }
    custom_claims = {k: v for k, v in decoded.items() if k not in standard_keys}

    return VerifiedFirebaseToken(
        uid=uid,
        email=decoded.get("email"),
        email_verified=bool(decoded.get("email_verified", False)),
        custom_claims=custom_claims,
    )


def resolve_server_role(
    uid: str,
    repo: FirestoreRepository,
    custom_claims: dict[str, Any] | None = None,
) -> UserRole:
    """Resolve user role strictly from server-controlled records.

    Resolution order:
    1. Firestore `user_roles/{uid}` document (server-managed).
    2. Verified Firebase ID token custom claim `role` (server-signed).
    Fails closed (AuthorizationError / 403) if no valid active role is assigned.
    """
    record = repo.get_user_role_record(uid)
    if record is not None:
        if record.get("active") is False:
            raise AuthorizationError("User role assignment is inactive.")
        raw_role = str(record.get("role") or "").upper()
        try:
            return UserRole(raw_role)
        except ValueError as exc:
            raise AuthorizationError(
                f"Invalid server role '{raw_role}' configured for user '{uid}'."
            ) from exc

    if custom_claims and "role" in custom_claims:
        raw_claim = str(custom_claims["role"] or "").upper()
        try:
            return UserRole(raw_claim)
        except ValueError as exc:
            raise AuthorizationError(
                f"Invalid custom claim role '{raw_claim}' for user '{uid}'."
            ) from exc

    raise AuthorizationError(
        f"No server-assigned role found for user '{uid}'. Contact an administrator."
    )
