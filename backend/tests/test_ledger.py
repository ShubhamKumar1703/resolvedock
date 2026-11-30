"""Unit tests for transactional inventory ledger, audit trail, rollback, and FastAPI routes."""

from fastapi.testclient import TestClient
import pytest

from app.api.deps import get_ledger_service, get_repository
from app.config import Settings
from app.main import create_app
from app.models.schemas import (
    ApprovalDecision,
    AuditEventType,
    CaseStatus,
    InventoryBucket,
    ObservationSource,
)
from app.security.permissions import ActorIdentity, UserRole, get_current_actor
from app.services.exceptions import PolicyValidationError, StaleApprovalError
from app.services.firestore_repository import (
    COLLECTION_PURCHASE_ORDERS,
    COLLECTION_SUPPLIER_ASNS,
    FirestoreRepository,
)
from app.services.ledger import LedgerService
from seed_demo import DEMO_ASN_ID, DEMO_PO_ID, DEMO_SKU, DEMO_WAREHOUSE_ID, seed_demo
from tests.fake_firestore import FakeFirestoreClient


def _operator() -> ActorIdentity:
    return ActorIdentity(uid="op-ravi-01", role=UserRole.OPERATOR, email="ravi@resolvedock.local")


def _supervisor() -> ActorIdentity:
    return ActorIdentity(uid="sup-meera-01", role=UserRole.SUPERVISOR, email="meera@resolvedock.local")


def _setup_ledger() -> tuple[FakeFirestoreClient, FirestoreRepository, LedgerService]:
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    return db, repo, ledger


def test_seed_is_idempotent_on_rerun() -> None:
    db = FakeFirestoreClient()
    first = seed_demo(db)
    second = seed_demo(db)
    assert all(v == "CREATED" for v in first.values())
    assert all(v == "ALREADY_EXISTS" for v in second.values())


def test_full_demo_workflow_and_audit_trail() -> None:
    db, repo, ledger = _setup_ledger()
    op = _operator()
    sup = _supervisor()

    # 1. Create receiving case for PO-7842
    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=op)
    assert case.case_version == 1
    assert case.status == CaseStatus.OPEN
    assert case.po_snapshot.ordered_qty == 120
    assert case.asn_snapshot.declared_qty == 118

    # 2. Initial observation: 117 cartons
    obs1_resp = ledger.add_observation(
        case_id=case.case_id,
        physical_qty=117,
        damaged_qty=0,
        actor=op,
        source=ObservationSource.VOICE_GEMINI,
        transcript_excerpt="PO 7842 ke against 117 cartons aaye hain.",
    )
    assert obs1_resp.case.case_version == 2
    assert obs1_resp.observation.is_correction is False
    assert obs1_resp.observation.sequence_number == 1

    # 3. Correction: 116 cartons, 2 damaged
    obs2_resp = ledger.add_observation(
        case_id=case.case_id,
        physical_qty=116,
        damaged_qty=2,
        actor=op,
        source=ObservationSource.VOICE_GEMINI,
        transcript_excerpt="Ruko, ek carton double count ho gaya. Actual 116 hain, aur 2 damaged hain.",
    )
    assert obs2_resp.case.case_version == 3
    assert obs2_resp.observation.is_correction is True
    assert obs2_resp.observation.supersedes_observation_id == obs1_resp.observation.observation_id
    assert obs2_resp.reconciliation.po_asn_variance == 2
    assert obs2_resp.reconciliation.asn_receipt_discrepancy == 2
    assert obs2_resp.reconciliation.good_qty == 114

    # 4. Supervisor approval bound to case_version=3
    approval = ledger.record_supervisor_approval(
        case_id=case.case_id,
        expected_case_version=3,
        decision=ApprovalDecision.APPROVED,
        actor=sup,
        reason="Verified dock count and damage photos.",
    )
    assert approval.case_version == 3
    assert approval.supervisor_uid == sup.uid

    # 5. Transactional inventory commit
    receipt = ledger.commit_inventory(
        case_id=case.case_id,
        expected_case_version=3,
        approval_id=approval.approval_id,
        idempotency_key="commit-po7842-v3-001",
        actor=sup,
    )
    assert receipt.idempotent_replay is False
    assert receipt.available_delta == 114
    assert receipt.quality_hold_delta == 2
    assert receipt.missing_delta == 0
    assert receipt.balance_before.available_qty == 0
    assert receipt.balance_after.available_qty == 114
    assert receipt.balance_after.quality_hold_qty == 2
    assert receipt.balance_after.missing_qty == 0

    # 6. Verify inventory balance projection
    balance = repo.get_inventory_balance(DEMO_WAREHOUSE_ID, DEMO_SKU)
    assert balance is not None
    assert balance.available_qty == 114
    assert balance.quality_hold_qty == 2
    assert balance.missing_qty == 0

    # 7. Verify inventory movements (exactly 2: AVAILABLE +114, QUALITY_HOLD +2, zero missing)
    movements = repo.get_movements_for_case(case.case_id)
    assert len(movements) == 2
    by_bucket = {m.bucket: m.quantity_delta for m in movements}
    assert by_bucket == {
        InventoryBucket.AVAILABLE: 114,
        InventoryBucket.QUALITY_HOLD: 2,
    }

    # 8. Verify original PO and ASN documents remained immutable
    po = repo.get_purchase_order(DEMO_PO_ID)
    asn = repo.get_supplier_asn(DEMO_ASN_ID)
    assert po is not None and po.ordered_qty == 120
    assert asn is not None and asn.declared_qty == 118
    assert db.collection(COLLECTION_PURCHASE_ORDERS).document(DEMO_PO_ID).get().to_dict()["ordered_qty"] == 120
    assert db.collection(COLLECTION_SUPPLIER_ASNS).document(DEMO_ASN_ID).get().to_dict()["declared_qty"] == 118

    # 9. Verify append-only audit trail
    events = repo.get_audit_events_for_case(case.case_id)
    event_types = [e.event_type for e in events]
    assert AuditEventType.CASE_CREATED in event_types
    assert AuditEventType.OBSERVATION_ADDED in event_types
    assert AuditEventType.OBSERVATION_CORRECTED in event_types
    assert AuditEventType.CASE_VERSION_INCREMENTED in event_types
    assert AuditEventType.APPROVAL_GRANTED in event_types
    assert AuditEventType.INVENTORY_COMMITTED in event_types


def test_invalid_observation_leaves_no_partial_writes() -> None:
    db, repo, ledger = _setup_ledger()
    op = _operator()
    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=op)

    with pytest.raises(PolicyValidationError):
        ledger.add_observation(
            case_id=case.case_id,
            physical_qty=10,
            damaged_qty=15,
            actor=op,
        )

    reloaded = repo.get_case(case.case_id)
    assert reloaded is not None
    assert reloaded.case_version == 1
    assert reloaded.status == CaseStatus.OPEN
    assert repo.get_observations_for_case(case.case_id) == []


def test_failed_commit_leaves_zero_partial_writes() -> None:
    _, repo, ledger = _setup_ledger()
    op = _operator()
    sup = _supervisor()

    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=op)
    ledger.add_observation(case_id=case.case_id, physical_qty=117, damaged_qty=0, actor=op)
    approval_v2 = ledger.record_supervisor_approval(
        case_id=case.case_id,
        expected_case_version=2,
        decision=ApprovalDecision.APPROVED,
        actor=sup,
    )
    # Bump case to v3 so v2 approval is stale
    ledger.add_observation(case_id=case.case_id, physical_qty=116, damaged_qty=2, actor=op)

    with pytest.raises(StaleApprovalError):
        ledger.commit_inventory(
            case_id=case.case_id,
            expected_case_version=3,
            approval_id=approval_v2.approval_id,
            idempotency_key="failed-stale-commit-001",
            actor=sup,
        )

    # Zero partial movements, zero receipts, zero balance changes, case not committed
    assert repo.get_movements_for_case(case.case_id) == []
    assert repo.get_commit_receipt_by_idempotency_key("failed-stale-commit-001") is None
    bal = repo.get_inventory_balance(DEMO_WAREHOUSE_ID, DEMO_SKU)
    assert bal is not None
    assert bal.available_qty == 0
    assert bal.quality_hold_qty == 0
    reloaded = repo.get_case(case.case_id)
    assert reloaded is not None and reloaded.status == CaseStatus.PENDING_REVIEW


def test_fastapi_routes_and_role_enforcement() -> None:
    db, repo, ledger = _setup_ledger()
    app = create_app(Settings(environment="test"))
    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_ledger_service] = lambda: ledger

    # Unauthenticated request fails closed with 401
    unauth_client = TestClient(app)
    assert unauth_client.get(f"/api/v1/purchase-orders/{DEMO_PO_ID}").status_code == 401

    # Authenticated as OPERATOR
    current_actor = _operator()
    app.dependency_overrides[get_current_actor] = lambda: current_actor
    client = TestClient(app)

    po_resp = client.get(f"/api/v1/purchase-orders/{DEMO_PO_ID}")
    assert po_resp.status_code == 200
    assert po_resp.json()["purchase_order"]["ordered_qty"] == 120
    assert po_resp.json()["supplier_asn"]["declared_qty"] == 118

    case_resp = client.post("/api/v1/cases", json={"po_id": DEMO_PO_ID})
    assert case_resp.status_code == 201
    case_id = case_resp.json()["case_id"]

    obs_resp = client.post(
        f"/api/v1/cases/{case_id}/observations",
        json={"physical_qty": 116, "damaged_qty": 2},
    )
    assert obs_resp.status_code == 201
    assert obs_resp.json()["reconciliation"]["good_qty"] == 114

    # Operator cannot approve or commit (403)
    forbidden_approve = client.post(
        f"/api/v1/supervisor/cases/{case_id}/approvals",
        json={"case_version": 2, "decision": "APPROVED"},
    )
    assert forbidden_approve.status_code == 403

    forbidden_commit = client.post(
        f"/api/v1/supervisor/cases/{case_id}/commit",
        json={
            "case_version": 2,
            "approval_id": "APR-NONE",
            "idempotency_key": "op-attempt-001",
        },
    )
    assert forbidden_commit.status_code == 403

    # Switch authenticated actor to SUPERVISOR
    current_actor = _supervisor()
    approve_resp = client.post(
        f"/api/v1/supervisor/cases/{case_id}/approvals",
        json={"case_version": 2, "decision": "APPROVED"},
    )
    assert approve_resp.status_code == 201
    approval_id = approve_resp.json()["approval_id"]

    commit_resp = client.post(
        f"/api/v1/supervisor/cases/{case_id}/commit",
        json={
            "case_version": 2,
            "approval_id": approval_id,
            "idempotency_key": "api-commit-001",
        },
    )
    assert commit_resp.status_code == 200
    assert commit_resp.json()["available_delta"] == 114
    assert commit_resp.json()["quality_hold_delta"] == 2
    assert commit_resp.json()["missing_delta"] == 0

    detail_resp = client.get(f"/api/v1/cases/{case_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["commit_receipt"]["commit_receipt_id"] == commit_resp.json()["commit_receipt_id"]
