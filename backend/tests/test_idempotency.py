"""Unit tests for inventory commit idempotency and concurrency safety."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.models.schemas import ApprovalDecision
from app.security.permissions import ActorIdentity, UserRole
from app.services.exceptions import CaseAlreadyCommittedError, IdempotencyConflictError
from app.services.firestore_repository import FirestoreRepository
from app.services.ledger import LedgerService
from seed_demo import DEMO_PO_ID, DEMO_SKU, DEMO_WAREHOUSE_ID, seed_demo
from tests.fake_firestore import FakeFirestoreClient


def _operator() -> ActorIdentity:
    return ActorIdentity(uid="op-01", role=UserRole.OPERATOR)


def _supervisor() -> ActorIdentity:
    return ActorIdentity(uid="sup-01", role=UserRole.SUPERVISOR)


def _prepare_approved_case(
    ledger: LedgerService,
) -> tuple[str, int, str]:
    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=_operator())
    obs = ledger.add_observation(
        case_id=case.case_id,
        physical_qty=116,
        damaged_qty=2,
        actor=_operator(),
    )
    approval = ledger.record_supervisor_approval(
        case_id=case.case_id,
        expected_case_version=obs.case.case_version,
        decision=ApprovalDecision.APPROVED,
        actor=_supervisor(),
    )
    return case.case_id, obs.case.case_version, approval.approval_id


def test_duplicate_commit_retry_returns_existing_receipt_without_duplicate_stock() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    sup = _supervisor()

    case_id, version, approval_id = _prepare_approved_case(ledger)

    first = ledger.commit_inventory(
        case_id=case_id,
        expected_case_version=version,
        approval_id=approval_id,
        idempotency_key="idem-retry-key-001",
        actor=sup,
    )
    assert first.idempotent_replay is False

    second = ledger.commit_inventory(
        case_id=case_id,
        expected_case_version=version,
        approval_id=approval_id,
        idempotency_key="idem-retry-key-001",
        actor=sup,
    )
    assert second.idempotent_replay is True
    assert second.commit_receipt_id == first.commit_receipt_id
    assert second.movement_ids == first.movement_ids

    bal = repo.get_inventory_balance(DEMO_WAREHOUSE_ID, DEMO_SKU)
    assert bal is not None
    assert bal.available_qty == 114
    assert bal.quality_hold_qty == 2
    assert bal.missing_qty == 0
    assert len(repo.get_movements_for_case(case_id)) == 2


def test_idempotency_key_reused_for_different_case_raises_conflict() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    sup = _supervisor()

    case1_id, ver1, apr1 = _prepare_approved_case(ledger)
    case2_id, ver2, apr2 = _prepare_approved_case(ledger)

    ledger.commit_inventory(
        case_id=case1_id,
        expected_case_version=ver1,
        approval_id=apr1,
        idempotency_key="shared-key-conflict",
        actor=sup,
    )

    with pytest.raises(IdempotencyConflictError):
        ledger.commit_inventory(
            case_id=case2_id,
            expected_case_version=ver2,
            approval_id=apr2,
            idempotency_key="shared-key-conflict",
            actor=sup,
        )


def test_concurrent_commits_same_idempotency_key_no_duplicate_stock() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    sup = _supervisor()

    case_id, version, approval_id = _prepare_approved_case(ledger)

    def _run_commit(_idx: int):
        return ledger.commit_inventory(
            case_id=case_id,
            expected_case_version=version,
            approval_id=approval_id,
            idempotency_key="concurrent-same-key-001",
            actor=sup,
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        receipts = list(pool.map(_run_commit, range(6)))

    assert len({r.commit_receipt_id for r in receipts}) == 1
    assert sum(1 for r in receipts if not r.idempotent_replay) == 1
    assert sum(1 for r in receipts if r.idempotent_replay) == 5

    bal = repo.get_inventory_balance(DEMO_WAREHOUSE_ID, DEMO_SKU)
    assert bal is not None
    assert bal.available_qty == 114
    assert bal.quality_hold_qty == 2
    assert len(repo.get_movements_for_case(case_id)) == 2


def test_concurrent_commits_different_keys_only_one_succeeds() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    sup = _supervisor()

    case_id, version, approval_id = _prepare_approved_case(ledger)

    def _attempt(idx: int):
        try:
            receipt = ledger.commit_inventory(
                case_id=case_id,
                expected_case_version=version,
                approval_id=approval_id,
                idempotency_key=f"concurrent-distinct-{idx}",
                actor=sup,
            )
            return ("OK", receipt)
        except CaseAlreadyCommittedError:
            return ("ALREADY_COMMITTED", None)

    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(_attempt, range(4)))

    ok_count = sum(1 for status, _ in outcomes if status == "OK")
    conflict_count = sum(1 for status, _ in outcomes if status == "ALREADY_COMMITTED")
    assert ok_count == 1
    assert conflict_count == 3

    bal = repo.get_inventory_balance(DEMO_WAREHOUSE_ID, DEMO_SKU)
    assert bal is not None
    assert bal.available_qty == 114
    assert bal.quality_hold_qty == 2
    assert len(repo.get_movements_for_case(case_id)) == 2
