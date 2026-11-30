"""Tests for six-scenario demo reconciliation validation and safe additive provisioning."""

import pytest

from app.models.schemas import (
    ApprovalDecision,
    AsnReceiptDiscrepancyType,
    CaseStatus,
    DamageConditionType,
    ObservationSource,
    PoAsnDiscrepancyType,
)
from app.security.permissions import ActorIdentity, UserRole
from app.services.firestore_repository import (
    COLLECTION_PURCHASE_ORDERS,
    COLLECTION_RECEIVING_CASES,
    FirestoreRepository,
)
from app.services.ledger import LedgerService
from app.services.policy_engine import reconcile_receiving
from seed_demo import DEMO_ASN_ID, DEMO_PO_ID, seed_demo
from seed_demo_scenarios import (
    DEMO_PACK_WAREHOUSE_ID,
    DEMO_SCENARIOS,
    create_scenarios,
    dry_run,
    print_status,
)
from tests.fake_firestore import FakeFirestoreClient


def _op() -> ActorIdentity:
    return ActorIdentity(uid="op-demo-test", role=UserRole.OPERATOR, email="operator@resolvedock.demo")


def _sup() -> ActorIdentity:
    return ActorIdentity(uid="sup-demo-test", role=UserRole.SUPERVISOR, email="supervisor@resolvedock.demo")


@pytest.mark.parametrize(
    ("scenario_id", "exp_good", "exp_po_asn", "exp_asn_phys", "exp_po_type", "exp_asn_type", "exp_dmg_type", "exp_flag_count"),
    [
        ("RD-DEMO-01", 120, 0, 0, PoAsnDiscrepancyType.MATCH, AsnReceiptDiscrepancyType.MATCH, DamageConditionType.NONE, 0),
        ("RD-DEMO-02", 97, 0, 3, PoAsnDiscrepancyType.MATCH, AsnReceiptDiscrepancyType.RECEIVING_SHORTAGE, DamageConditionType.NONE, 1),
        ("RD-DEMO-03", 77, 0, 0, PoAsnDiscrepancyType.MATCH, AsnReceiptDiscrepancyType.MATCH, DamageConditionType.DAMAGED_CARTONS_REPORTED, 1),
        ("RD-DEMO-04", 148, 2, 0, PoAsnDiscrepancyType.DECLARED_SHIPMENT_SHORTAGE, AsnReceiptDiscrepancyType.MATCH, DamageConditionType.NONE, 1),
        ("RD-DEMO-05", 99, 0, 1, PoAsnDiscrepancyType.MATCH, AsnReceiptDiscrepancyType.RECEIVING_SHORTAGE, DamageConditionType.NONE, 1),
        ("RD-DEMO-06", 114, 2, 2, PoAsnDiscrepancyType.DECLARED_SHIPMENT_SHORTAGE, AsnReceiptDiscrepancyType.RECEIVING_SHORTAGE, DamageConditionType.DAMAGED_CARTONS_REPORTED, 3),
    ],
)
def test_all_six_scenarios_match_backend_reconciliation_policy(
    scenario_id: str,
    exp_good: int,
    exp_po_asn: int,
    exp_asn_phys: int,
    exp_po_type: PoAsnDiscrepancyType,
    exp_asn_type: AsnReceiptDiscrepancyType,
    exp_dmg_type: DamageConditionType,
    exp_flag_count: int,
) -> None:
    spec = next(s for s in DEMO_SCENARIOS if s.scenario_id == scenario_id)
    res = reconcile_receiving(
        ordered_qty=spec.ordered_qty,
        asn_declared_qty=spec.asn_declared_qty,
        physical_qty=spec.intended_physical_qty,
        damaged_qty=spec.intended_damaged_qty,
    )
    assert res.good_qty == exp_good
    assert res.po_asn_variance == exp_po_asn
    assert res.asn_receipt_discrepancy == exp_asn_phys
    assert res.po_asn_discrepancy_type == exp_po_type
    assert res.asn_receipt_discrepancy_type == exp_asn_type
    assert res.damage_condition_type == exp_dmg_type
    assert res.inventory_proposal.available_qty == exp_good
    assert res.inventory_proposal.quality_hold_qty == spec.intended_damaged_qty
    assert res.inventory_proposal.missing_qty == 0
    assert len(res.investigation_flags) == exp_flag_count
    assert all(flag.liability_determined is False for flag in res.investigation_flags)


def test_dry_run_performs_zero_writes_and_create_is_idempotent() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)

    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    ledger.create_receiving_case(
        po_id=DEMO_PO_ID,
        asn_id=DEMO_ASN_ID,
        case_id="CASE-PO-7842-c8dbdda8",
        actor=_op(),
    )

    plan, ok = dry_run(db)
    assert ok is True
    assert sum(1 for p in plan if p["action"] == "CREATE") == 25  # 1 wh + 6 PO + 6 ASN + 6 bal + 6 cases
    assert repo.get_case("CASE-RD-DEMO-01") is None

    created = create_scenarios(db)
    assert sum(1 for v in created.values() if v == "CREATED") == 25

    # Re-running create must skip every doc without overwriting
    rerun = create_scenarios(db)
    assert sum(1 for v in rerun.values() if v == "CREATED") == 0
    assert sum(1 for v in rerun.values() if v == "SKIPPED") == 25

    # Protected PO-7842 and rehearsal case remain untouched
    protected_case = repo.get_case("CASE-PO-7842-c8dbdda8")
    assert protected_case is not None
    assert protected_case.status == CaseStatus.OPEN
    assert protected_case.case_version == 1

    rows = print_status(db)
    assert len(rows) == 6
    assert all(r["status"] == "OPEN" and r["version"] == 1 for r in rows)


def test_create_refuses_to_overwrite_conflicting_po_or_existing_observed_case() -> None:
    db = FakeFirestoreClient()
    create_scenarios(db)

    # Record an observation on CASE-RD-DEMO-05 (initial 100, correction 99)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    obs1 = ledger.add_observation(
        case_id="CASE-RD-DEMO-05",
        physical_qty=100,
        damaged_qty=0,
        actor=_op(),
        expected_case_version=1,
        source=ObservationSource.VOICE_GEMINI,
    )
    obs2 = ledger.add_observation(
        case_id="CASE-RD-DEMO-05",
        physical_qty=99,
        damaged_qty=0,
        actor=_op(),
        expected_case_version=2,
        source=ObservationSource.VOICE_GEMINI,
    )
    assert obs2.observation.is_correction is True
    assert obs2.observation.supersedes_observation_id == obs1.observation.observation_id
    assert obs2.case.case_version == 3

    # Re-running create must preserve CASE-RD-DEMO-05 at v3 without overwriting
    rerun = create_scenarios(db)
    assert rerun[f"{COLLECTION_RECEIVING_CASES}/CASE-RD-DEMO-05"] == "SKIPPED"
    reloaded = repo.get_case("CASE-RD-DEMO-05")
    assert reloaded is not None and reloaded.case_version == 3

    # Conflicting PO ordered_qty triggers explicit refusal
    db.collection(COLLECTION_PURCHASE_ORDERS).document("PO-DEMO-01").update({"ordered_qty": 999})
    with pytest.raises(RuntimeError, match="Refusing to write"):
        create_scenarios(db)


def test_six_scenarios_have_isolated_inventory_balances_across_commits() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    create_scenarios(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)

    for spec in DEMO_SCENARIOS:
        case_id = f"CASE-{spec.scenario_id}"
        res = ledger.add_observation(
            case_id=case_id,
            physical_qty=spec.intended_physical_qty,
            damaged_qty=spec.intended_damaged_qty,
            actor=_op(),
            expected_case_version=1,
            source=ObservationSource.VOICE_GEMINI,
        )
        apr = ledger.record_supervisor_approval(
            case_id=case_id,
            expected_case_version=res.case.case_version,
            decision=ApprovalDecision.APPROVED,
            actor=_sup(),
            reason=f"Approved {spec.scenario_id}",
        )
        receipt = ledger.commit_inventory(
            case_id=case_id,
            expected_case_version=res.case.case_version,
            approval_id=apr.approval_id,
            idempotency_key=f"idem-{case_id}-v{res.case.case_version}",
            actor=_sup(),
        )
        bal = repo.get_inventory_balance(DEMO_PACK_WAREHOUSE_ID, spec.sku)
        assert bal is not None
        assert bal.available_qty == spec.intended_physical_qty - spec.intended_damaged_qty
        assert bal.quality_hold_qty == spec.intended_damaged_qty
        assert bal.missing_qty == 0
        assert bal.last_commit_receipt_id == receipt.commit_receipt_id

    # Original WH-BLR-01__SKU-001 balance remains completely unaffected (0/0/0)
    blr_bal = repo.get_inventory_balance("WH-BLR-01", "SKU-001")
    assert blr_bal is not None
    assert blr_bal.available_qty == 0
    assert blr_bal.quality_hold_qty == 0
    assert blr_bal.missing_qty == 0
