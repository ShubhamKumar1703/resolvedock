"""Tests for seven-scenario demo reconciliation validation and safe additive provisioning."""

import pytest

from app.models.schemas import (
    ApprovalDecision,
    AsnReceiptDiscrepancyType,
    AuditEventType,
    CaseStatus,
    DamageConditionType,
    ObservationSource,
    PoAsnDiscrepancyType,
)
from app.security.permissions import ActorIdentity, UserRole
from app.services.exceptions import AuthorizationError
from app.services.firestore_repository import (
    COLLECTION_PURCHASE_ORDERS,
    COLLECTION_RECEIVING_CASES,
    FirestoreRepository,
)
from app.services.gemini_live import build_system_instruction
from app.services.ledger import LedgerService
from app.services.live_session import LiveToolExecutor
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
        ("RD-DEMO-07", 91, 2, 2, PoAsnDiscrepancyType.DECLARED_SHIPMENT_SHORTAGE, AsnReceiptDiscrepancyType.RECEIVING_SHORTAGE, DamageConditionType.DAMAGED_CARTONS_REPORTED, 3),
    ],
)
def test_all_seven_scenarios_match_backend_reconciliation_policy(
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
    assert sum(1 for p in plan if p["action"] == "CREATE") == 29  # 1 wh + 7 PO + 7 ASN + 7 bal + 7 cases
    assert repo.get_case("CASE-RD-DEMO-01") is None

    created = create_scenarios(db)
    assert sum(1 for v in created.values() if v == "CREATED") == 29

    # Re-running create must skip every doc without overwriting
    rerun = create_scenarios(db)
    assert sum(1 for v in rerun.values() if v == "CREATED") == 0
    assert sum(1 for v in rerun.values() if v == "SKIPPED") == 29

    # Protected PO-7842 and rehearsal case remain untouched
    protected_case = repo.get_case("CASE-PO-7842-c8dbdda8")
    assert protected_case is not None
    assert protected_case.status == CaseStatus.OPEN
    assert protected_case.case_version == 1

    rows = print_status(db)
    assert len(rows) == 7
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


def test_rd_demo_07_correction_authorization_approval_idempotent_commit_and_isolation() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    create_scenarios(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    op = _op()
    sup = _sup()

    case = repo.get_case("CASE-RD-DEMO-07")
    assert case is not None
    assert case.status == CaseStatus.OPEN
    assert case.case_version == 1
    assert case.po_snapshot.ordered_qty == 96
    assert case.asn_snapshot.declared_qty == 94

    # Gemini prompt carries RD-DEMO-07 context and noisy-dock clarification guidance
    instruction = build_system_instruction(case)
    assert "PO #RD-DEMO-07" in instruction
    assert "96 cartons" in instruction
    assert "94 cartons" in instruction
    assert "noisy dock environments" in instruction

    executor = LiveToolExecutor(
        case_id=case.case_id,
        current_case_version=1,
        actor=op,
        ledger=ledger,
        repo=repo,
    )

    # 1. Initial spoken count (93 physical, 0 damaged) -> v2
    obs1_res = executor.execute_function_call(
        call_id="rd7-call-1",
        name="submit_receiving_observation",
        args={
            "case_id": case.case_id,
            "expected_case_version": 1,
            "physical_qty": 93,
            "damaged_qty": 0,
            "observation_summary": "Initial spoken count 93 cartons",
        },
        latest_transcript="Is PO ke against 93 cartons receive hue hain.",
    )
    assert obs1_res["saved"] is True
    assert obs1_res["case_version"] == 2
    assert obs1_res["inventory_committed"] is False

    # 2. Interrupted mid-sentence correction (92 physical, 1 damaged) -> v3 superseding v2
    obs2_res = executor.execute_function_call(
        call_id="rd7-call-2",
        name="submit_receiving_observation",
        args={
            "case_id": case.case_id,
            "expected_case_version": 2,
            "physical_qty": 92,
            "damaged_qty": 1,
            "observation_summary": "Operator interrupted and corrected to 92 physical, 1 damaged",
        },
        latest_transcript="Ek second ruko! Actually 92 cartons hain, aur ek carton damaged hai.",
    )
    assert obs2_res["saved"] is True
    assert obs2_res["case_version"] == 3
    assert obs2_res["good_qty"] == 91
    assert obs2_res["po_asn_variance"] == 2
    assert obs2_res["asn_receipt_discrepancy"] == 2
    assert obs2_res["missing_qty"] == 0

    observations = repo.get_observations_for_case(case.case_id)
    assert len(observations) == 2
    assert observations[1].is_correction is True
    assert observations[1].supersedes_observation_id == observations[0].observation_id

    reloaded = repo.get_case(case.case_id)
    assert reloaded is not None and reloaded.reconciliation is not None
    assert all(flag.liability_determined is False for flag in reloaded.reconciliation.investigation_flags)

    # 3. Operator cannot approve or commit inventory
    with pytest.raises(AuthorizationError):
        ledger.record_supervisor_approval(
            case_id=case.case_id,
            expected_case_version=3,
            decision=ApprovalDecision.APPROVED,
            actor=op,
        )

    # 4. Supervisor approves v3 and executes idempotent commit + replay check
    apr = ledger.record_supervisor_approval(
        case_id=case.case_id,
        expected_case_version=3,
        decision=ApprovalDecision.APPROVED,
        actor=sup,
        reason="Verified noisy-dock count 92 physical and 1 damaged",
    )
    receipt = ledger.commit_inventory(
        case_id=case.case_id,
        expected_case_version=3,
        approval_id=apr.approval_id,
        idempotency_key="idem-CASE-RD-DEMO-07-v3",
        actor=sup,
    )
    assert receipt.available_delta == 91
    assert receipt.quality_hold_delta == 1
    assert receipt.missing_delta == 0
    assert receipt.idempotent_replay is False

    replay = ledger.commit_inventory(
        case_id=case.case_id,
        expected_case_version=3,
        approval_id=apr.approval_id,
        idempotency_key="idem-CASE-RD-DEMO-07-v3",
        actor=sup,
    )
    assert replay.idempotent_replay is True
    assert replay.commit_receipt_id == receipt.commit_receipt_id

    # 5. Balance & append-only audit trail + isolation from RD-DEMO-06 & PO-7842
    bal7 = repo.get_inventory_balance(DEMO_PACK_WAREHOUSE_ID, "SKU-DEMO-07")
    assert bal7 is not None
    assert (bal7.available_qty, bal7.quality_hold_qty, bal7.missing_qty) == (91, 1, 0)

    bal6 = repo.get_inventory_balance(DEMO_PACK_WAREHOUSE_ID, "SKU-DEMO-06")
    assert bal6 is not None and (bal6.available_qty, bal6.quality_hold_qty, bal6.missing_qty) == (0, 0, 0)
    blr_bal = repo.get_inventory_balance("WH-BLR-01", "SKU-001")
    assert blr_bal is not None and (blr_bal.available_qty, blr_bal.quality_hold_qty, blr_bal.missing_qty) == (0, 0, 0)

    event_types = {ev.event_type for ev in repo.get_audit_events_for_case(case.case_id)}
    assert {
        AuditEventType.CASE_CREATED,
        AuditEventType.OBSERVATION_ADDED,
        AuditEventType.OBSERVATION_CORRECTED,
        AuditEventType.APPROVAL_GRANTED,
        AuditEventType.INVENTORY_COMMITTED,
    }.issubset(event_types)
