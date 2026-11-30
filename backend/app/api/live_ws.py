"""Authenticated WebSocket gateway for Gemini Live receiving sessions."""

import asyncio
import logging

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.api.deps import get_ledger_service
from app.config import get_settings
from app.models.schemas import CaseStatus
from app.security.firebase_auth import resolve_server_role, verify_firebase_id_token
from app.security.permissions import ActorIdentity, UserRole, assert_operator_or_supervisor
from app.services.exceptions import AuthenticationError, AuthorizationError
from app.services.firestore_repository import FirestoreRepository, get_repository
from app.services.ledger import LedgerService
from app.services.live_session import ReceivingLiveSession

logger = logging.getLogger("resolvedock.live_ws")

router = APIRouter(prefix="/api/v1/live", tags=["live"])


@router.websocket("/ws")
async def gemini_live_websocket(
    websocket: WebSocket,
    repo: FirestoreRepository = Depends(get_repository),
    ledger: LedgerService = Depends(get_ledger_service),
) -> None:
    """Operator WebSocket endpoint with first-frame Firebase ID token authentication."""
    cfg = get_settings()
    await websocket.accept()

    # 1. Authenticate first frame before establishing any Gemini Live session
    try:
        auth_msg = await asyncio.wait_for(
            websocket.receive_json(),
            timeout=float(cfg.ws_auth_timeout_seconds),
        )
    except asyncio.TimeoutError:
        await websocket.send_json(
            {"type": "error", "error_code": "AUTH_TIMEOUT", "detail": "Authentication handshake timed out."}
        )
        await websocket.close(code=4401)
        return
    except WebSocketDisconnect:
        return
    except Exception:
        await websocket.send_json(
            {"type": "error", "error_code": "INVALID_AUTH_FRAME", "detail": "Expected JSON auth frame."}
        )
        await websocket.close(code=4401)
        return

    if not isinstance(auth_msg, dict) or auth_msg.get("type") != "auth":
        await websocket.send_json(
            {"type": "error", "error_code": "UNAUTHENTICATED", "detail": "First message must be type='auth'."}
        )
        await websocket.close(code=4401)
        return

    token = str(auth_msg.get("token") or "").strip()
    case_id = str(auth_msg.get("case_id") or "").strip()
    if not token or not case_id:
        await websocket.send_json(
            {
                "type": "error",
                "error_code": "UNAUTHENTICATED",
                "detail": "Auth frame requires token and case_id.",
            }
        )
        await websocket.close(code=4401)
        return

    try:
        verified = verify_firebase_id_token(token)
        role: UserRole = resolve_server_role(verified.uid, repo, verified.custom_claims)
        actor = ActorIdentity(
            uid=verified.uid,
            role=role,
            email=verified.email,
            auth_provider="firebase",
        )
        assert_operator_or_supervisor(actor)
    except AuthenticationError as exc:
        logger.warning("WebSocket authentication rejected (%s)", exc.error_code)
        await websocket.send_json(
            {"type": "error", "error_code": exc.error_code, "detail": exc.message}
        )
        await websocket.close(code=4401)
        return
    except AuthorizationError as exc:
        logger.warning("WebSocket authorization rejected for uid=%s", verified.uid if "verified" in locals() else "unknown")
        await websocket.send_json(
            {"type": "error", "error_code": exc.error_code, "detail": exc.message}
        )
        await websocket.close(code=4403)
        return

    case = repo.get_case(case_id)
    if case is None:
        await websocket.send_json(
            {
                "type": "error",
                "error_code": "RESOURCE_NOT_FOUND",
                "detail": f"Receiving case '{case_id}' not found.",
            }
        )
        await websocket.close(code=4404)
        return

    if case.status == CaseStatus.COMMITTED:
        await websocket.send_json(
            {
                "type": "error",
                "error_code": "CASE_ALREADY_COMMITTED",
                "detail": f"Receiving case '{case_id}' is already committed.",
            }
        )
        await websocket.close(code=4409)
        return

    # 2. Launch Gemini Live session bound to verified actor and receiving case
    live_session = ReceivingLiveSession(
        websocket=websocket,
        case=case,
        actor=actor,
        ledger=ledger,
        repo=repo,
        model=cfg.gemini_live_model,
    )
    await live_session.run()
