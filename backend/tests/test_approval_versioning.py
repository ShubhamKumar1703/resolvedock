"""Unit tests for case versioning, version-bound supervisor approvals, and RBAC."""

import pytest

from app.models.schemas import ApprovalDecision, CaseStatus
from app.security.permissions import ActorIdentity, UserRole
from app.services.exceptions import (
    AuthorizationError,
    CaseVersionMismatchError,
    InvalidApprovalError,
    StaleApprovalError,
)
from app.services.firestore_repository import FirestoreRepository
from app.services.ledger import LedgerService
from seed_demo import DEMO_PO_ID, DEMO_SKU, DEMO_WAREHOUSE_ID, seed_demo
from tests.fake_firestore import FakeFirestoreClient


def _operator() -> ActorIdentity:
    return ActorIdentity(uid="op-01", role=UserRole.OPERATOR)


def _supervisor() -> ActorIdentity:
    return ActorIdentity(uid="sup-01", role=UserRole.SUPERVISOR)


def test_case_modification_invalidates_prior_approval() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    op = _operator()
    sup = _supervisor()

    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=op)
    assert case.case_version == 1

    obs1 = ledger.add_observation(case_id=case.case_id, physical_qty=117, damaged_qty=0, actor=op)
    assert obs1.case.case_version == 2

    approval_v2 = ledger.record_supervisor_approval(
        case_id=case.case_id,
        expected_case_version=2,
        decision=ApprovalDecision.APPROVED,
        actor=sup,
    )

    # Operator corrects count after approval -> increments version to 3
    obs2 = ledger.add_observation(case_id=case.case_id, physical_qty=116, damaged_qty=2, actor=op)
    assert obs2.case.case_version == 3
    assert obs2.case.status == CaseStatus.PENDING_REVIEW

    # Old v2 approval must be rejected even if caller passes current version 3
    with pytest.raises(StaleApprovalError):
        ledger.commit_inventory(
            case_id=case.case_id,
            expected_case_version=3,
            approval_id=approval_v2.approval_id,
            idempotency_key="stale-v2-attempt-1",
            actor=sup,
        )

    # Old v2 approval must also fail if caller passes stale version 2
    with pytest.raises(CaseVersionMismatchError):
        ledger.commit_inventory(
            case_id=case.case_id,
            expected_case_version=2,
            approval_id=approval_v2.approval_id,
            idempotency_key="stale-v2-attempt-2",
            actor=sup,
        )

    # Fresh approval at v3 succeeds
    approval_v3 = ledger.record_supervisor_approval(
        case_id=case.case_id,
        expected_case_version=3,
        decision=ApprovalDecision.APPROVED,
        actor=sup,
    )
    receipt = ledger.commit_inventory(
        case_id=case.case_id,
        expected_case_version=3,
        approval_id=approval_v3.approval_id,
        idempotency_key="valid-v3-commit",
        actor=sup,
    )
    assert receipt.case_version == 3
    assert receipt.available_delta == 114
    assert receipt.quality_hold_delta == 2

    bal = repo.get_inventory_balance(DEMO_WAREHOUSE_ID, DEMO_SKU)
    assert bal is not None and bal.available_qty == 114 and bal.quality_hold_qty == 2


def test_approval_wrong_expected_version_rejected() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    ledger = LedgerService(db)
    op = _operator()
    sup = _supervisor()

    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=op)
    ledger.add_observation(case_id=case.case_id, physical_qty=116, damaged_qty=2, actor=op)

    with pytest.raises(CaseVersionMismatchError):
        ledger.record_supervisor_approval(
            case_id=case.case_id,
            expected_case_version=1,  # Case is now at version 2
            decision=ApprovalDecision.APPROVED,
            actor=sup,
        )


def test_rejected_approval_cannot_commit_inventory() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    ledger = LedgerService(db)
    op = _operator()
    sup = _supervisor()

    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=op)
    obs = ledger.add_observation(case_id=case.case_id, physical_qty=116, damaged_qty=2, actor=op)
    rejected = ledger.record_supervisor_approval(
        case_id=case.case_id,
        expected_case_version=obs.case.case_version,
        decision=ApprovalDecision.REJECTED,
        actor=sup,
        reason="Missing damage photo evidence.",
    )
    assert rejected.decision == ApprovalDecision.REJECTED

    with pytest.raises(InvalidApprovalError):
        ledger.commit_inventory(
            case_id=case.case_id,
            expected_case_version=obs.case.case_version,
            approval_id=rejected.approval_id,
            idempotency_key="rejected-commit-attempt",
            actor=sup,
        )


def test_operator_cannot_approve_or_commit() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    ledger = LedgerService(db)
    op = _operator()
    sup = _supervisor()

    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=op)
    obs = ledger.add_observation(case_id=case.case_id, physical_qty=116, damaged_qty=2, actor=op)

    with pytest.raises(AuthorizationError):
        ledger.record_supervisor_approval(
            case_id=case.case_id,
            expected_case_version=obs.case.case_version,
            decision=ApprovalDecision.APPROVED,
            actor=op,
        )

    approval = ledger.record_supervisor_approval(
        case_id=case.case_id,
        expected_case_version=obs.case.case_version,
        decision=ApprovalDecision.APPROVED,
        actor=sup,
    )

    with pytest.raises(AuthorizationError):
        ledger.commit_inventory(
            case_id=case.case_id,
            expected_case_version=obs.case.case_version,
            approval_id=approval.approval_id,
            idempotency_key="operator-forbidden-commit",
            actor=op,
        )
