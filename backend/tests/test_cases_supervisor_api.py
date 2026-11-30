"""Tests for Phase 7 cases, audit-events, commit-receipt, approval, and commit APIs."""

from fastapi.testclient import TestClient

from app.api.deps import get_ledger_service
from app.config import Settings
from app.main import create_app
from app.models.schemas import AuditEventType
from app.security.permissions import ActorIdentity, UserRole, get_current_actor
from app.services.firestore_repository import FirestoreRepository, get_repository
from app.services.ledger import LedgerService
from seed_demo import DEMO_PO_ID, seed_demo
from tests.fake_firestore import FakeFirestoreClient


def _operator() -> ActorIdentity:
    return ActorIdentity(uid="op-p7-01", role=UserRole.OPERATOR, email="operator@resolvedock.demo")


def _supervisor() -> ActorIdentity:
    return ActorIdentity(uid="sup-p7-01", role=UserRole.SUPERVISOR, email="supervisor@resolvedock.demo")


def test_audit_events_and_commit_receipt_endpoints() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)

    actor_holder = {"actor": _operator()}
    app = create_app(Settings(environment="test"))
    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_ledger_service] = lambda: ledger

    # Unauthenticated blocked (401)
    unauth = TestClient(app)
    assert unauth.get("/api/v1/cases/NONEXISTENT/audit-events").status_code == 401

    app.dependency_overrides[get_current_actor] = lambda: actor_holder["actor"]
    client = TestClient(app)

    assert client.get("/api/v1/cases/NONEXISTENT/audit-events").status_code == 404

    case = client.post("/api/v1/cases", json={"po_id": DEMO_PO_ID}).json()
    case_id = case["case_id"]

    # Commit receipt not present yet -> 404
    assert client.get(f"/api/v1/cases/{case_id}/commit-receipt").status_code == 404

    client.post(
        f"/api/v1/cases/{case_id}/observations",
        json={"physical_qty": 117, "damaged_qty": 0, "expected_case_version": 1},
    )
    client.post(
        f"/api/v1/cases/{case_id}/observations",
        json={"physical_qty": 116, "damaged_qty": 2, "expected_case_version": 2},
    )

    # Switch to supervisor
    actor_holder["actor"] = _supervisor()
    apr = client.post(
        f"/api/v1/supervisor/cases/{case_id}/approvals",
        json={"case_version": 3, "decision": "APPROVED", "reason": "Verified count and photos"},
    )
    assert apr.status_code == 201
    approval_id = apr.json()["approval_id"]

    commit = client.post(
        f"/api/v1/supervisor/cases/{case_id}/commit",
        json={
            "case_version": 3,
            "approval_id": approval_id,
            "idempotency_key": f"commit-{case_id}-v3-{approval_id}",
        },
    )
    assert commit.status_code == 200
    assert commit.json()["idempotent_replay"] is False

    # Replay with same idempotency key returns replay=True without duplicate stock
    replay = client.post(
        f"/api/v1/supervisor/cases/{case_id}/commit",
        json={
            "case_version": 3,
            "approval_id": approval_id,
            "idempotency_key": f"commit-{case_id}-v3-{approval_id}",
        },
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True
    assert replay.json()["commit_receipt_id"] == commit.json()["commit_receipt_id"]

    # Commit receipt endpoint returns saved receipt
    receipt_resp = client.get(f"/api/v1/cases/{case_id}/commit-receipt")
    assert receipt_resp.status_code == 200
    assert receipt_resp.json()["available_delta"] == 114
    assert receipt_resp.json()["quality_hold_delta"] == 2
    assert receipt_resp.json()["missing_delta"] == 0

    # Chronological audit events endpoint includes full trace
    audit_resp = client.get(f"/api/v1/cases/{case_id}/audit-events")
    assert audit_resp.status_code == 200
    types_list = [e["event_type"] for e in audit_resp.json()]
    assert AuditEventType.CASE_CREATED.value in types_list
    assert AuditEventType.OBSERVATION_ADDED.value in types_list
    assert AuditEventType.OBSERVATION_CORRECTED.value in types_list
    assert AuditEventType.CASE_VERSION_INCREMENTED.value in types_list
    assert AuditEventType.APPROVAL_GRANTED.value in types_list
    assert AuditEventType.INVENTORY_COMMITTED.value in types_list


def test_supervisor_rejection_and_stale_version_conflict_via_api() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)

    actor_holder = {"actor": _operator()}
    app = create_app(Settings(environment="test"))
    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_ledger_service] = lambda: ledger
    app.dependency_overrides[get_current_actor] = lambda: actor_holder["actor"]
    client = TestClient(app)

    case_id = client.post("/api/v1/cases", json={"po_id": DEMO_PO_ID}).json()["case_id"]
    client.post(
        f"/api/v1/cases/{case_id}/observations",
        json={"physical_qty": 116, "damaged_qty": 2},
    )

    # Operator cannot reject or approve
    assert (
        client.post(
            f"/api/v1/supervisor/cases/{case_id}/approvals",
            json={"case_version": 2, "decision": "REJECTED", "reason": "Test"},
        ).status_code
        == 403
    )

    # Supervisor stale version conflict -> 409
    actor_holder["actor"] = _supervisor()
    stale_apr = client.post(
        f"/api/v1/supervisor/cases/{case_id}/approvals",
        json={"case_version": 1, "decision": "APPROVED"},
    )
    assert stale_apr.status_code == 409

    # Supervisor rejection -> 201 and cannot commit
    rej = client.post(
        f"/api/v1/supervisor/cases/{case_id}/approvals",
        json={"case_version": 2, "decision": "REJECTED", "reason": "Photo blurry"},
    )
    assert rej.status_code == 201
    rej_id = rej.json()["approval_id"]

    commit_rejected = client.post(
        f"/api/v1/supervisor/cases/{case_id}/commit",
        json={
            "case_version": 2,
            "approval_id": rej_id,
            "idempotency_key": f"commit-rej-{case_id}",
        },
    )
    assert commit_rejected.status_code == 400
