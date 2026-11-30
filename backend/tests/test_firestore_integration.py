"""Real GCP Firestore integration tests executed against resolvedock-hackathon (default).

These tests use Application Default Credentials (ADC) to execute actual Firestore
transactions, versioned approvals, idempotency replays, and concurrent commit checks
against isolated ITEST-* documents, cleaning up all created test artifacts afterward.
"""

from concurrent.futures import ThreadPoolExecutor
import uuid

from google.cloud import firestore
import pytest

from app.config import get_settings
from app.models.schemas import (
    ApprovalDecision,
    AuditEventType,
    CaseStatus,
    InventoryBucket,
    ObservationSource,
)
from app.security.permissions import ActorIdentity, UserRole
from app.services.exceptions import CaseAlreadyCommittedError, StaleApprovalError
from app.services.firestore_repository import (
    COLLECTION_AUDIT_EVENTS,
    COLLECTION_COMMIT_RECEIPTS,
    COLLECTION_INVENTORY_BALANCES,
    COLLECTION_INVENTORY_MOVEMENTS,
    COLLECTION_OBSERVATIONS,
    COLLECTION_PURCHASE_ORDERS,
    COLLECTION_RECEIVING_CASES,
    COLLECTION_SUPERVISOR_APPROVALS,
    COLLECTION_SUPPLIER_ASNS,
    COLLECTION_WAREHOUSES,
    FirestoreRepository,
    get_firestore_client,
    make_balance_id,
)
from app.services.ledger import LedgerService


def _operator() -> ActorIdentity:
    return ActorIdentity(uid="itest-op-01", role=UserRole.OPERATOR, email="itest-op@resolvedock.local")


def _supervisor() -> ActorIdentity:
    return ActorIdentity(uid="itest-sup-01", role=UserRole.SUPERVISOR, email="itest-sup@resolvedock.local")


def _seed_isolated_fixture(
    db: firestore.Client,
    suffix: str,
) -> tuple[str, str, str, str, str]:
    wh_id = f"WH-ITEST-{suffix}"
    po_id = f"PO-ITEST-{suffix}"
    asn_id = f"ASN-ITEST-{suffix}"
    sku = f"SKU-ITEST-{suffix}"
    bal_id = make_balance_id(wh_id, sku)

    db.collection(COLLECTION_WAREHOUSES).document(wh_id).set(
        {
            "warehouse_id": wh_id,
            "name": "Integration Test Warehouse",
            "city": "Bengaluru",
            "state": "Karnataka",
            "country": "IN",
            "timezone": "Asia/Kolkata",
            "active": True,
            "created_at": firestore.SERVER_TIMESTAMP,
        }
    )
    db.collection(COLLECTION_PURCHASE_ORDERS).document(po_id).set(
        {
            "po_id": po_id,
            "po_number": f"7842-{suffix}",
            "warehouse_id": wh_id,
            "supplier_id": "SUP-ITEST",
            "supplier_name": "Integration Test Supplier",
            "sku": sku,
            "sku_name": "Test Corrugated Cartons",
            "unit": "cartons",
            "ordered_qty": 120,
            "status": "OPEN",
            "created_at": firestore.SERVER_TIMESTAMP,
        }
    )
    db.collection(COLLECTION_SUPPLIER_ASNS).document(asn_id).set(
        {
            "asn_id": asn_id,
            "po_id": po_id,
            "warehouse_id": wh_id,
            "supplier_id": "SUP-ITEST",
            "challan_number": f"DC-ITEST-{suffix}",
            "sku": sku,
            "unit": "cartons",
            "declared_qty": 118,
            "carrier_name": "Test Carrier",
            "vehicle_number": "KA-01-IT-0001",
            "created_at": firestore.SERVER_TIMESTAMP,
        }
    )
    db.collection(COLLECTION_INVENTORY_BALANCES).document(bal_id).set(
        {
            "balance_id": bal_id,
            "warehouse_id": wh_id,
            "sku": sku,
            "unit": "cartons",
            "available_qty": 0,
            "quality_hold_qty": 0,
            "missing_qty": 0,
            "last_commit_receipt_id": None,
            "updated_at": firestore.SERVER_TIMESTAMP,
        }
    )
    return wh_id, po_id, asn_id, sku, bal_id


def _cleanup_isolated_fixture(
    db: firestore.Client,
    wh_id: str,
    po_id: str,
    asn_id: str,
    bal_id: str,
    case_ids: list[str],
) -> None:
    from google.cloud.firestore_v1.base_query import FieldFilter

    for cid in case_ids:
        for col in (
            COLLECTION_OBSERVATIONS,
            COLLECTION_SUPERVISOR_APPROVALS,
            COLLECTION_INVENTORY_MOVEMENTS,
            COLLECTION_COMMIT_RECEIPTS,
            COLLECTION_AUDIT_EVENTS,
        ):
            for snap in db.collection(col).where(filter=FieldFilter("case_id", "==", cid)).stream():
                snap.reference.delete()
        db.collection(COLLECTION_RECEIVING_CASES).document(cid).delete()

    db.collection(COLLECTION_INVENTORY_BALANCES).document(bal_id).delete()
    db.collection(COLLECTION_SUPPLIER_ASNS).document(asn_id).delete()
    db.collection(COLLECTION_PURCHASE_ORDERS).document(po_id).delete()
    db.collection(COLLECTION_WAREHOUSES).document(wh_id).delete()


@pytest.mark.integration
def test_real_firestore_full_workflow_and_idempotency() -> None:
    cfg = get_settings()
    db = get_firestore_client(cfg)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)

    suffix = uuid.uuid4().hex[:8]
    wh_id, po_id, asn_id, sku, bal_id = _seed_isolated_fixture(db, suffix)
    created_cases: list[str] = []

    try:
        op = _operator()
        sup = _supervisor()

        # 1. Create receiving case (v1)
        case = ledger.create_receiving_case(po_id=po_id, actor=op)
        created_cases.append(case.case_id)
        assert case.case_version == 1

        # 2. Initial observation 117 cartons (v2)
        obs1 = ledger.add_observation(
            case_id=case.case_id,
            physical_qty=117,
            damaged_qty=0,
            actor=op,
            source=ObservationSource.VOICE_GEMINI,
        )
        assert obs1.case.case_version == 2

        # 3. Correction 116 cartons, 2 damaged -> 114 good (v3)
        obs2 = ledger.add_observation(
            case_id=case.case_id,
            physical_qty=116,
            damaged_qty=2,
            actor=op,
            source=ObservationSource.VOICE_GEMINI,
        )
        assert obs2.case.case_version == 3
        assert obs2.reconciliation.po_asn_variance == 2
        assert obs2.reconciliation.asn_receipt_discrepancy == 2
        assert obs2.reconciliation.good_qty == 114

        # 4. Supervisor approval at v3
        approval = ledger.record_supervisor_approval(
            case_id=case.case_id,
            expected_case_version=3,
            decision=ApprovalDecision.APPROVED,
            actor=sup,
            reason="Integration test approval",
        )

        # 5. Atomic Firestore transactional commit
        idem_key = f"itest-commit-{suffix}"
        receipt = ledger.commit_inventory(
            case_id=case.case_id,
            expected_case_version=3,
            approval_id=approval.approval_id,
            idempotency_key=idem_key,
            actor=sup,
        )
        assert receipt.idempotent_replay is False
        assert receipt.available_delta == 114
        assert receipt.quality_hold_delta == 2
        assert receipt.missing_delta == 0
        assert receipt.committed_at is not None

        # 6. Verify persisted Firestore balance & movements
        bal = repo.get_inventory_balance(wh_id, sku)
        assert bal is not None
        assert bal.available_qty == 114
        assert bal.quality_hold_qty == 2
        assert bal.missing_qty == 0

        movements = repo.get_movements_for_case(case.case_id)
        assert len(movements) == 2
        assert {m.bucket: m.quantity_delta for m in movements} == {
            InventoryBucket.AVAILABLE: 114,
            InventoryBucket.QUALITY_HOLD: 2,
        }

        # 7. Retry commit with same idempotency_key -> replay, zero duplicate movements
        replay = ledger.commit_inventory(
            case_id=case.case_id,
            expected_case_version=3,
            approval_id=approval.approval_id,
            idempotency_key=idem_key,
            actor=sup,
        )
        assert replay.idempotent_replay is True
        assert replay.commit_receipt_id == receipt.commit_receipt_id
        assert len(repo.get_movements_for_case(case.case_id)) == 2
        bal_after_replay = repo.get_inventory_balance(wh_id, sku)
        assert bal_after_replay is not None
        assert bal_after_replay.available_qty == 114
        assert bal_after_replay.quality_hold_qty == 2

        # 8. Verify audit trail persisted in Firestore
        events = repo.get_audit_events_for_case(case.case_id)
        event_types = {e.event_type for e in events}
        assert {
            AuditEventType.CASE_CREATED,
            AuditEventType.OBSERVATION_ADDED,
            AuditEventType.OBSERVATION_CORRECTED,
            AuditEventType.CASE_VERSION_INCREMENTED,
            AuditEventType.APPROVAL_GRANTED,
            AuditEventType.INVENTORY_COMMITTED,
        }.issubset(event_types)

        reloaded_case = repo.get_case(case.case_id)
        assert reloaded_case is not None and reloaded_case.status == CaseStatus.COMMITTED
    finally:
        _cleanup_isolated_fixture(db, wh_id, po_id, asn_id, bal_id, created_cases)


@pytest.mark.integration
def test_real_firestore_stale_approval_and_concurrent_commit() -> None:
    cfg = get_settings()
    db = get_firestore_client(cfg)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)

    suffix = uuid.uuid4().hex[:8]
    wh_id, po_id, asn_id, sku, bal_id = _seed_isolated_fixture(db, suffix)
    created_cases: list[str] = []

    try:
        op = _operator()
        sup = _supervisor()

        # Case A: approve v2, bump to v3, verify stale approval rejected
        case_a = ledger.create_receiving_case(po_id=po_id, actor=op)
        created_cases.append(case_a.case_id)
        ledger.add_observation(case_id=case_a.case_id, physical_qty=117, damaged_qty=0, actor=op)
        apr_v2 = ledger.record_supervisor_approval(
            case_id=case_a.case_id,
            expected_case_version=2,
            decision=ApprovalDecision.APPROVED,
            actor=sup,
        )
        ledger.add_observation(case_id=case_a.case_id, physical_qty=116, damaged_qty=2, actor=op)

        with pytest.raises(StaleApprovalError):
            ledger.commit_inventory(
                case_id=case_a.case_id,
                expected_case_version=3,
                approval_id=apr_v2.approval_id,
                idempotency_key=f"itest-stale-{suffix}",
                actor=sup,
            )

        bal_mid = repo.get_inventory_balance(wh_id, sku)
        assert bal_mid is not None and bal_mid.available_qty == 0 and bal_mid.quality_hold_qty == 0

        # Case B: concurrent commits with distinct idempotency keys against real Firestore
        case_b = ledger.create_receiving_case(po_id=po_id, actor=op)
        created_cases.append(case_b.case_id)
        obs_b = ledger.add_observation(case_id=case_b.case_id, physical_qty=116, damaged_qty=2, actor=op)
        apr_b = ledger.record_supervisor_approval(
            case_id=case_b.case_id,
            expected_case_version=obs_b.case.case_version,
            decision=ApprovalDecision.APPROVED,
            actor=sup,
        )

        def _commit_distinct(idx: int):
            try:
                r = ledger.commit_inventory(
                    case_id=case_b.case_id,
                    expected_case_version=obs_b.case.case_version,
                    approval_id=apr_b.approval_id,
                    idempotency_key=f"itest-conc-{suffix}-{idx}",
                    actor=sup,
                )
                return ("OK", r)
            except CaseAlreadyCommittedError:
                return ("ALREADY_COMMITTED", None)

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(_commit_distinct, range(3)))

        assert sum(1 for status, _ in results if status == "OK") == 1
        assert sum(1 for status, _ in results if status == "ALREADY_COMMITTED") == 2

        bal_final = repo.get_inventory_balance(wh_id, sku)
        assert bal_final is not None
        assert bal_final.available_qty == 114
        assert bal_final.quality_hold_qty == 2
        assert bal_final.missing_qty == 0
        assert len(repo.get_movements_for_case(case_b.case_id)) == 2
    finally:
        _cleanup_isolated_fixture(db, wh_id, po_id, asn_id, bal_id, created_cases)
