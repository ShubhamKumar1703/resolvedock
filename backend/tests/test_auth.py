"""Unit tests for Firebase ID token verification, server-side roles, and RBAC."""

from unittest.mock import patch

from fastapi.testclient import TestClient
from firebase_admin import auth as fb_auth

from app.config import Settings
from app.main import create_app
from app.services.firestore_repository import (
    COLLECTION_USER_ROLES,
    FirestoreRepository,
    get_repository,
)
from seed_demo import DEMO_PO_ID, seed_demo
from tests.fake_firestore import FakeFirestoreClient


def _build_test_client(
    *,
    environment: str = "test",
    allow_test_identity_headers: bool = False,
) -> tuple[TestClient, FakeFirestoreClient]:
    db = FakeFirestoreClient()
    seed_demo(db)
    db.collection(COLLECTION_USER_ROLES).document("uid-op-01").set(
        {
            "uid": "uid-op-01",
            "email": "operator@resolvedock.demo",
            "role": "OPERATOR",
            "active": True,
        }
    )
    db.collection(COLLECTION_USER_ROLES).document("uid-sup-01").set(
        {
            "uid": "uid-sup-01",
            "email": "supervisor@resolvedock.demo",
            "role": "SUPERVISOR",
            "active": True,
        }
    )
    db.collection(COLLECTION_USER_ROLES).document("uid-inactive").set(
        {
            "uid": "uid-inactive",
            "email": "inactive@resolvedock.demo",
            "role": "SUPERVISOR",
            "active": False,
        }
    )

    repo = FirestoreRepository(db)
    settings = Settings(
        environment=environment,
        allow_test_identity_headers=allow_test_identity_headers,
    )

    with patch("app.security.permissions.get_settings", return_value=settings):
        app = create_app(settings)

    app.dependency_overrides[get_repository] = lambda: repo
    return TestClient(app), db


def test_missing_and_malformed_tokens_rejected_401() -> None:
    client, _ = _build_test_client()

    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get(f"/api/v1/purchase-orders/{DEMO_PO_ID}").status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Basic abc"}).status_code
        == 401
    )
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer   "}).status_code
        == 401
    )


def test_invalid_expired_and_revoked_tokens_rejected_401() -> None:
    client, _ = _build_test_client()

    with patch("app.security.firebase_auth.get_firebase_app", return_value=object()):
        with patch(
            "app.security.firebase_auth.fb_auth.verify_id_token",
            side_effect=fb_auth.InvalidIdTokenError("bad signature"),
        ):
            r = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid-tok"})
            assert r.status_code == 401

        with patch(
            "app.security.firebase_auth.fb_auth.verify_id_token",
            side_effect=fb_auth.ExpiredIdTokenError("expired", cause=None),
        ):
            r = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer exp-tok"})
            assert r.status_code == 401
            assert "expired" in r.json()["detail"].lower()

        with patch(
            "app.security.firebase_auth.fb_auth.verify_id_token",
            side_effect=fb_auth.RevokedIdTokenError("revoked"),
        ):
            r = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer rev-tok"})
            assert r.status_code == 401
            assert "revoked" in r.json()["detail"].lower()


def test_operator_cannot_elevate_role_or_approve_or_commit() -> None:
    client, _ = _build_test_client()

    def _verify_op(token: str, app=None, check_revoked: bool = True):
        assert token == "op-token"
        assert check_revoked is True
        return {"uid": "uid-op-01", "email": "operator@resolvedock.demo", "email_verified": True}

    with (
        patch("app.security.firebase_auth.get_firebase_app", return_value=object()),
        patch("app.security.firebase_auth.fb_auth.verify_id_token", side_effect=_verify_op),
    ):
        # Forged role headers cannot elevate OPERATOR to SUPERVISOR
        me = client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": "Bearer op-token",
                "X-Test-Actor-UID": "uid-sup-01",
                "X-Test-Actor-Role": "SUPERVISOR",
            },
        )
        assert me.status_code == 200
        assert me.json()["uid"] == "uid-op-01"
        assert me.json()["role"] == "OPERATOR"
        assert me.json()["auth_provider"] == "firebase"

        # Operator can create case and add observation
        case_resp = client.post(
            "/api/v1/cases",
            headers={"Authorization": "Bearer op-token"},
            json={"po_id": DEMO_PO_ID},
        )
        assert case_resp.status_code == 201
        case_id = case_resp.json()["case_id"]

        obs_resp = client.post(
            f"/api/v1/cases/{case_id}/observations",
            headers={"Authorization": "Bearer op-token"},
            json={"physical_qty": 116, "damaged_qty": 2},
        )
        assert obs_resp.status_code == 201

        # Operator is denied supervisor approval and commit (403)
        approve_resp = client.post(
            f"/api/v1/supervisor/cases/{case_id}/approvals",
            headers={
                "Authorization": "Bearer op-token",
                "X-Test-Actor-Role": "SUPERVISOR",
            },
            json={"case_version": 2, "decision": "APPROVED"},
        )
        assert approve_resp.status_code == 403

        commit_resp = client.post(
            f"/api/v1/supervisor/cases/{case_id}/commit",
            headers={
                "Authorization": "Bearer op-token",
                "X-Test-Actor-Role": "SUPERVISOR",
            },
            json={
                "case_version": 2,
                "approval_id": "APR-FAKE",
                "idempotency_key": "op-cannot-commit-001",
            },
        )
        assert commit_resp.status_code == 403


def test_supervisor_token_approves_and_commits_inventory() -> None:
    client, _ = _build_test_client()

    def _verify(token: str, app=None, check_revoked: bool = True):
        if token == "op-token":
            return {"uid": "uid-op-01", "email": "operator@resolvedock.demo"}
        if token == "sup-token":
            return {"uid": "uid-sup-01", "email": "supervisor@resolvedock.demo"}
        raise fb_auth.InvalidIdTokenError("unknown")

    with (
        patch("app.security.firebase_auth.get_firebase_app", return_value=object()),
        patch("app.security.firebase_auth.fb_auth.verify_id_token", side_effect=_verify),
    ):
        case_id = client.post(
            "/api/v1/cases",
            headers={"Authorization": "Bearer op-token"},
            json={"po_id": DEMO_PO_ID},
        ).json()["case_id"]

        client.post(
            f"/api/v1/cases/{case_id}/observations",
            headers={"Authorization": "Bearer op-token"},
            json={"physical_qty": 116, "damaged_qty": 2},
        )

        me = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer sup-token"})
        assert me.status_code == 200
        assert me.json()["role"] == "SUPERVISOR"

        apr = client.post(
            f"/api/v1/supervisor/cases/{case_id}/approvals",
            headers={"Authorization": "Bearer sup-token"},
            json={"case_version": 2, "decision": "APPROVED"},
        )
        assert apr.status_code == 201
        approval_id = apr.json()["approval_id"]

        commit = client.post(
            f"/api/v1/supervisor/cases/{case_id}/commit",
            headers={"Authorization": "Bearer sup-token"},
            json={
                "case_version": 2,
                "approval_id": approval_id,
                "idempotency_key": "sup-auth-commit-001",
            },
        )
        assert commit.status_code == 200
        assert commit.json()["available_delta"] == 114
        assert commit.json()["quality_hold_delta"] == 2


def test_unassigned_or_inactive_user_fails_closed_403() -> None:
    client, _ = _build_test_client()

    with patch("app.security.firebase_auth.get_firebase_app", return_value=object()):
        with patch(
            "app.security.firebase_auth.fb_auth.verify_id_token",
            return_value={"uid": "uid-no-role", "email": "nobody@resolvedock.demo"},
        ):
            r = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer tok"})
            assert r.status_code == 403

        with patch(
            "app.security.firebase_auth.fb_auth.verify_id_token",
            return_value={"uid": "uid-inactive", "email": "inactive@resolvedock.demo"},
        ):
            r = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer tok"})
            assert r.status_code == 403


def test_production_rejects_test_identity_headers() -> None:
    db = FakeFirestoreClient()
    repo = FirestoreRepository(db)
    prod_settings = Settings(environment="production", allow_test_identity_headers=True)

    app = create_app(prod_settings)
    app.dependency_overrides[get_repository] = lambda: repo
    client = TestClient(app)

    with patch("app.security.permissions.get_settings", return_value=prod_settings):
        r = client.get(
            "/api/v1/auth/me",
            headers={
                "X-Test-Actor-UID": "uid-sup-01",
                "X-Test-Actor-Role": "SUPERVISOR",
            },
        )
        assert r.status_code == 401
