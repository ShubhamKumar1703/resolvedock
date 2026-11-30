"""Real Firebase Authentication + real Firestore integration tests.

Creates ephemeral test accounts in Firebase Auth, signs in via Firebase Identity
Toolkit Email/Password REST API to obtain genuine Google-signed ID tokens, and
exercises FastAPI routes end-to-end without mocking token verification.
All ephemeral users and Firestore role records are deleted in finally.
"""

from pathlib import Path
import uuid

from fastapi.testclient import TestClient
from firebase_admin import auth as fb_auth
from google.cloud import firestore
import httpx
import pytest

from app.config import get_settings
from app.main import create_app
from app.security.firebase_auth import get_firebase_app
from app.services.firestore_repository import COLLECTION_USER_ROLES, get_firestore_client
from seed_demo import DEMO_PO_ID


def _read_firebase_web_api_key() -> str:
    env_local = Path(__file__).resolve().parents[2] / "frontend" / ".env.local"
    if env_local.exists():
        for line in env_local.read_text(encoding="utf-8").splitlines():
            if line.startswith("NEXT_PUBLIC_FIREBASE_API_KEY="):
                val = line.split("=", 1)[1].strip()
                if val:
                    return val
    pytest.skip("NEXT_PUBLIC_FIREBASE_API_KEY not found in frontend/.env.local")


def _sign_in_with_password(api_key: str, email: str, password: str) -> str:
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={api_key}"
    resp = httpx.post(
        url,
        json={"email": email, "password": password, "returnSecureToken": True},
        timeout=15.0,
    )
    resp.raise_for_status()
    return str(resp.json()["idToken"])


@pytest.mark.integration
def test_real_firebase_login_rbac_and_revocation() -> None:
    cfg = get_settings()
    api_key = _read_firebase_web_api_key()
    fb_app = get_firebase_app(cfg.gcp_project_id)
    db = get_firestore_client(cfg)

    suffix = uuid.uuid4().hex[:8]
    op_email = f"itest-op-{suffix}@resolvedock.demo"
    sup_email = f"itest-sup-{suffix}@resolvedock.demo"
    pw = f"ResolveDock!{suffix}9"

    created_uids: list[str] = []
    try:
        op_user = fb_auth.create_user(email=op_email, password=pw, email_verified=True, app=fb_app)
        created_uids.append(op_user.uid)
        sup_user = fb_auth.create_user(email=sup_email, password=pw, email_verified=True, app=fb_app)
        created_uids.append(sup_user.uid)

        db.collection(COLLECTION_USER_ROLES).document(op_user.uid).set(
            {
                "uid": op_user.uid,
                "email": op_email,
                "role": "OPERATOR",
                "active": True,
                "updated_at": firestore.SERVER_TIMESTAMP,
            }
        )
        db.collection(COLLECTION_USER_ROLES).document(sup_user.uid).set(
            {
                "uid": sup_user.uid,
                "email": sup_email,
                "role": "SUPERVISOR",
                "active": True,
                "updated_at": firestore.SERVER_TIMESTAMP,
            }
        )

        op_token = _sign_in_with_password(api_key, op_email, pw)
        sup_token = _sign_in_with_password(api_key, sup_email, pw)

        client = TestClient(create_app(cfg))

        # 1. Missing token -> 401
        assert client.get("/api/v1/auth/me").status_code == 401

        # 2. Tampered token -> 401
        assert (
            client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {op_token}tampered"},
            ).status_code
            == 401
        )

        # 3. Real operator token -> 200 with OPERATOR role & can read PO-7842
        op_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {op_token}"})
        assert op_me.status_code == 200
        assert op_me.json()["uid"] == op_user.uid
        assert op_me.json()["role"] == "OPERATOR"
        assert op_me.json()["auth_provider"] == "firebase"

        po_resp = client.get(
            f"/api/v1/purchase-orders/{DEMO_PO_ID}",
            headers={"Authorization": f"Bearer {op_token}"},
        )
        assert po_resp.status_code == 200
        assert po_resp.json()["purchase_order"]["ordered_qty"] == 120

        # 4. Operator denied supervisor approval & commit even with forged headers -> 403
        assert (
            client.post(
                "/api/v1/supervisor/cases/NONEXISTENT/approvals",
                headers={
                    "Authorization": f"Bearer {op_token}",
                    "X-Test-Actor-Role": "SUPERVISOR",
                },
                json={"case_version": 1, "decision": "APPROVED"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/supervisor/cases/NONEXISTENT/commit",
                headers={
                    "Authorization": f"Bearer {op_token}",
                    "X-Test-Actor-Role": "SUPERVISOR",
                },
                json={
                    "case_version": 1,
                    "approval_id": "APR-NONE",
                    "idempotency_key": "op-blocked-001",
                },
            ).status_code
            == 403
        )

        # 5. Real supervisor token -> 200 with SUPERVISOR role & passes supervisor RBAC
        sup_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sup_token}"})
        assert sup_me.status_code == 200
        assert sup_me.json()["uid"] == sup_user.uid
        assert sup_me.json()["role"] == "SUPERVISOR"

        # Passes supervisor auth/RBAC guard and reaches domain lookup (404 for nonexistent case)
        sup_approve = client.post(
            "/api/v1/supervisor/cases/NONEXISTENT/approvals",
            headers={"Authorization": f"Bearer {sup_token}"},
            json={"case_version": 1, "decision": "APPROVED"},
        )
        assert sup_approve.status_code == 404

        # 6. Revoked token -> rejected with 401 (check_revoked=True)
        fb_auth.revoke_refresh_tokens(op_user.uid, app=fb_app)
        revoked_resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {op_token}"},
        )
        assert revoked_resp.status_code == 401
    finally:
        for uid in created_uids:
            try:
                db.collection(COLLECTION_USER_ROLES).document(uid).delete()
            except Exception:
                pass
            try:
                fb_auth.delete_user(uid, app=fb_app)
            except Exception:
                pass
