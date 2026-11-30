r"""Safe, idempotent additive demo scenario pack provisioning & status tool.

Provisions seven isolated demonstration scenarios (RD-DEMO-01 through RD-DEMO-07)
under dedicated demo warehouse ``WH-DEMO-01`` with distinct SKUs and inventory
balances so scenarios never contaminate each other or existing ``PO-7842`` /
``WH-BLR-01`` data.

Usage:
    .\.venv\Scripts\python.exe seed_demo_scenarios.py --dry-run
    .\.venv\Scripts\python.exe seed_demo_scenarios.py --create
    .\.venv\Scripts\python.exe seed_demo_scenarios.py --status
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import sys
from typing import Any

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore

from app.config import get_settings
from app.security.permissions import ActorIdentity, UserRole
from app.services.firestore_repository import (
    COLLECTION_INVENTORY_BALANCES,
    COLLECTION_PURCHASE_ORDERS,
    COLLECTION_RECEIVING_CASES,
    COLLECTION_SUPPLIER_ASNS,
    COLLECTION_WAREHOUSES,
    FirestoreRepository,
    get_firestore_client,
    make_balance_id,
)
from app.services.ledger import LedgerService

DEMO_PACK_WAREHOUSE_ID = "WH-DEMO-01"
DEMO_PACK_UNIT = "cartons"
PROTECTED_IDS = frozenset(
    {
        "WH-BLR-01",
        "PO-7842",
        "ASN-7842",
        "WH-BLR-01__SKU-001",
        "CASE-PO-7842-c8dbdda8",
    }
)

SEED_ACTOR = ActorIdentity(
    uid="system-demo-pack-seeder",
    role=UserRole.OPERATOR,
    email="demo-seeder@resolvedock.local",
    auth_provider="seed_cli",
)


@dataclass(frozen=True)
class DemoScenarioSpec:
    scenario_id: str
    display_name: str
    po_id: str
    po_number: str
    asn_id: str
    challan_number: str
    sku: str
    sku_name: str
    supplier_id: str
    supplier_name: str
    carrier_name: str
    vehicle_number: str
    ordered_qty: int
    asn_declared_qty: int
    intended_physical_qty: int
    intended_damaged_qty: int
    requires_photo: bool


DEMO_SCENARIOS: tuple[DemoScenarioSpec, ...] = (
    DemoScenarioSpec(
        scenario_id="RD-DEMO-01",
        display_name="Normal Receipt",
        po_id="PO-DEMO-01",
        po_number="RD-DEMO-01",
        asn_id="ASN-DEMO-01",
        challan_number="DC-DEMO-01",
        sku="SKU-DEMO-01",
        sku_name="[RD-DEMO-01] Normal Receipt — Standard Corrugated Boxes",
        supplier_id="SUP-DEMO-01",
        supplier_name="Kaveri Industrial Packaging Pvt. Ltd.",
        carrier_name="Southern Freight Carriers",
        vehicle_number="KA-05-DM-0101",
        ordered_qty=120,
        asn_declared_qty=120,
        intended_physical_qty=120,
        intended_damaged_qty=0,
        requires_photo=False,
    ),
    DemoScenarioSpec(
        scenario_id="RD-DEMO-02",
        display_name="Physical Shortage",
        po_id="PO-DEMO-02",
        po_number="RD-DEMO-02",
        asn_id="ASN-DEMO-02",
        challan_number="DC-DEMO-02",
        sku="SKU-DEMO-02",
        sku_name="[RD-DEMO-02] Physical Shortage — Shrink-Wrap Master Packs",
        supplier_id="SUP-DEMO-02",
        supplier_name="Narmada Protective Films Ltd.",
        carrier_name="Vanguard Surface Lines",
        vehicle_number="KA-05-DM-0202",
        ordered_qty=100,
        asn_declared_qty=100,
        intended_physical_qty=97,
        intended_damaged_qty=0,
        requires_photo=False,
    ),
    DemoScenarioSpec(
        scenario_id="RD-DEMO-03",
        display_name="Damaged Cartons",
        po_id="PO-DEMO-03",
        po_number="RD-DEMO-03",
        asn_id="ASN-DEMO-03",
        challan_number="DC-DEMO-03",
        sku="SKU-DEMO-03",
        sku_name="[RD-DEMO-03] Damaged Cartons — Export Cushion Sleeves",
        supplier_id="SUP-DEMO-03",
        supplier_name="Vindhya Foam & Kraft Industries",
        carrier_name="Sahyadri Cargo Movers",
        vehicle_number="KA-05-DM-0303",
        ordered_qty=80,
        asn_declared_qty=80,
        intended_physical_qty=80,
        intended_damaged_qty=3,
        requires_photo=True,
    ),
    DemoScenarioSpec(
        scenario_id="RD-DEMO-04",
        display_name="ASN Discrepancy",
        po_id="PO-DEMO-04",
        po_number="RD-DEMO-04",
        asn_id="ASN-DEMO-04",
        challan_number="DC-DEMO-04",
        sku="SKU-DEMO-04",
        sku_name="[RD-DEMO-04] ASN Discrepancy — Heavy-Duty Pallet Liners",
        supplier_id="SUP-DEMO-04",
        supplier_name="Godavari Poly-Pack Corporation",
        carrier_name="Dakshin Logistics Network",
        vehicle_number="KA-05-DM-0404",
        ordered_qty=150,
        asn_declared_qty=148,
        intended_physical_qty=148,
        intended_damaged_qty=0,
        requires_photo=False,
    ),
    DemoScenarioSpec(
        scenario_id="RD-DEMO-05",
        display_name="Voice Correction",
        po_id="PO-DEMO-05",
        po_number="RD-DEMO-05",
        asn_id="ASN-DEMO-05",
        challan_number="DC-DEMO-05",
        sku="SKU-DEMO-05",
        sku_name="[RD-DEMO-05] Voice Correction — Electronics Cushion Kits",
        supplier_id="SUP-DEMO-05",
        supplier_name="Aravalli Shield Packaging Co.",
        carrier_name="MetroLine Freight LLP",
        vehicle_number="KA-05-DM-0505",
        ordered_qty=100,
        asn_declared_qty=100,
        intended_physical_qty=99,
        intended_damaged_qty=0,
        requires_photo=False,
    ),
    DemoScenarioSpec(
        scenario_id="RD-DEMO-06",
        display_name="Combined Discrepancy & Damage",
        po_id="PO-DEMO-06",
        po_number="RD-DEMO-06",
        asn_id="ASN-DEMO-06",
        challan_number="DC-DEMO-06",
        sku="SKU-DEMO-06",
        sku_name="[RD-DEMO-06] Combined Discrepancy & Damage — Master Cartons (Main Demo)",
        supplier_id="SUP-DEMO-06",
        supplier_name="Bharat Precision Packaging Pvt. Ltd.",
        carrier_name="Deccan Express Logistics",
        vehicle_number="KA-01-AG-7842",
        ordered_qty=120,
        asn_declared_qty=118,
        intended_physical_qty=116,
        intended_damaged_qty=2,
        requires_photo=True,
    ),
    DemoScenarioSpec(
        scenario_id="RD-DEMO-07",
        display_name="Noisy-Dock Voice Receiving",
        po_id="PO-DEMO-07",
        po_number="RD-DEMO-07",
        asn_id="ASN-DEMO-07",
        challan_number="DC-DEMO-07",
        sku="SKU-DEMO-07",
        sku_name="[RD-DEMO-07] Noisy-Dock Voice Receiving — Industrial Strapping Coils",
        supplier_id="SUP-DEMO-07",
        supplier_name="Satpura Industrial Fasteners & Packaging Ltd.",
        carrier_name="Peninsula Heavy Freight Lines",
        vehicle_number="KA-05-DM-0707",
        ordered_qty=96,
        asn_declared_qty=94,
        intended_physical_qty=92,
        intended_damaged_qty=1,
        requires_photo=True,
    ),
)


def _case_id_for(spec: DemoScenarioSpec) -> str:
    return f"CASE-{spec.scenario_id}"


def _build_warehouse_doc() -> dict[str, Any]:
    return {
        "warehouse_id": DEMO_PACK_WAREHOUSE_ID,
        "name": "Bengaluru Demo Pack Sandbox Dock (Isolated)",
        "city": "Bengaluru",
        "state": "Karnataka",
        "country": "IN",
        "timezone": "Asia/Kolkata",
        "active": True,
        "created_at": firestore.SERVER_TIMESTAMP,
        "updated_at": firestore.SERVER_TIMESTAMP,
    }


def _build_po_doc(spec: DemoScenarioSpec) -> dict[str, Any]:
    return {
        "po_id": spec.po_id,
        "po_number": spec.po_number,
        "warehouse_id": DEMO_PACK_WAREHOUSE_ID,
        "supplier_id": spec.supplier_id,
        "supplier_name": spec.supplier_name,
        "sku": spec.sku,
        "sku_name": spec.sku_name,
        "unit": DEMO_PACK_UNIT,
        "ordered_qty": spec.ordered_qty,
        "status": "OPEN",
        "expected_delivery_date": "2026-11-30",
        "created_at": firestore.SERVER_TIMESTAMP,
    }


def _build_asn_doc(spec: DemoScenarioSpec) -> dict[str, Any]:
    return {
        "asn_id": spec.asn_id,
        "po_id": spec.po_id,
        "warehouse_id": DEMO_PACK_WAREHOUSE_ID,
        "supplier_id": spec.supplier_id,
        "challan_number": spec.challan_number,
        "sku": spec.sku,
        "unit": DEMO_PACK_UNIT,
        "declared_qty": spec.asn_declared_qty,
        "carrier_name": spec.carrier_name,
        "vehicle_number": spec.vehicle_number,
        "dispatched_at": "2026-11-30T08:30:00+05:30",
        "created_at": firestore.SERVER_TIMESTAMP,
    }


def _build_balance_doc(spec: DemoScenarioSpec) -> dict[str, Any]:
    balance_id = make_balance_id(DEMO_PACK_WAREHOUSE_ID, spec.sku)
    return {
        "balance_id": balance_id,
        "warehouse_id": DEMO_PACK_WAREHOUSE_ID,
        "sku": spec.sku,
        "unit": DEMO_PACK_UNIT,
        "available_qty": 0,
        "quality_hold_qty": 0,
        "missing_qty": 0,
        "last_commit_receipt_id": None,
        "updated_at": firestore.SERVER_TIMESTAMP,
    }


def _assert_not_protected(doc_id: str) -> None:
    if doc_id in PROTECTED_IDS:
        raise RuntimeError(f"Safety violation: refused to target protected ID '{doc_id}'.")


def _inspect_plan(db: Any) -> list[dict[str, str]]:
    """Inspect current Firestore state and classify every planned document."""
    plan: list[dict[str, str]] = []

    def check_doc(
        collection: str,
        doc_id: str,
        expected_fields: dict[str, Any] | None = None,
        description: str = "",
    ) -> None:
        _assert_not_protected(doc_id)
        snap = db.collection(collection).document(doc_id).get()
        if not snap.exists:
            plan.append(
                {
                    "collection": collection,
                    "doc_id": doc_id,
                    "action": "CREATE",
                    "detail": description or "Missing; will create",
                }
            )
            return

        data = snap.to_dict() or {}
        if expected_fields:
            mismatches = [
                f"{k}={data.get(k)!r} != {v!r}"
                for k, v in expected_fields.items()
                if data.get(k) != v
            ]
            if mismatches:
                plan.append(
                    {
                        "collection": collection,
                        "doc_id": doc_id,
                        "action": "CONFLICT",
                        "detail": "; ".join(mismatches),
                    }
                )
                return

        plan.append(
            {
                "collection": collection,
                "doc_id": doc_id,
                "action": "SKIP",
                "detail": "Already exists (untouched)",
            }
        )

    check_doc(
        COLLECTION_WAREHOUSES,
        DEMO_PACK_WAREHOUSE_ID,
        {"warehouse_id": DEMO_PACK_WAREHOUSE_ID},
        "Isolated demo sandbox warehouse",
    )

    for spec in DEMO_SCENARIOS:
        check_doc(
            COLLECTION_PURCHASE_ORDERS,
            spec.po_id,
            {
                "po_id": spec.po_id,
                "warehouse_id": DEMO_PACK_WAREHOUSE_ID,
                "ordered_qty": spec.ordered_qty,
                "sku": spec.sku,
            },
            f"{spec.scenario_id} PO ({spec.ordered_qty} cartons)",
        )
        check_doc(
            COLLECTION_SUPPLIER_ASNS,
            spec.asn_id,
            {
                "asn_id": spec.asn_id,
                "po_id": spec.po_id,
                "declared_qty": spec.asn_declared_qty,
                "sku": spec.sku,
            },
            f"{spec.scenario_id} ASN ({spec.asn_declared_qty} cartons)",
        )
        balance_id = make_balance_id(DEMO_PACK_WAREHOUSE_ID, spec.sku)
        check_doc(
            COLLECTION_INVENTORY_BALANCES,
            balance_id,
            {
                "balance_id": balance_id,
                "warehouse_id": DEMO_PACK_WAREHOUSE_ID,
                "sku": spec.sku,
            },
            f"{spec.scenario_id} isolated inventory balance",
        )
        case_id = _case_id_for(spec)
        check_doc(
            COLLECTION_RECEIVING_CASES,
            case_id,
            {
                "case_id": case_id,
                "po_id": spec.po_id,
                "asn_id": spec.asn_id,
                "warehouse_id": DEMO_PACK_WAREHOUSE_ID,
            },
            f"{spec.scenario_id} OPEN receiving case",
        )

    return plan


def dry_run(db: Any) -> tuple[list[dict[str, str]], bool]:
    """Perform a read-only inspection and print all planned additive writes."""
    plan = _inspect_plan(db)
    has_conflict = any(item["action"] == "CONFLICT" for item in plan)

    create_count = sum(1 for item in plan if item["action"] == "CREATE")
    skip_count = sum(1 for item in plan if item["action"] == "SKIP")
    conflict_count = sum(1 for item in plan if item["action"] == "CONFLICT")

    print("[DRY-RUN] Zero Firestore writes executed.")
    for item in plan:
        tag = {
            "CREATE": "[WOULD CREATE]",
            "SKIP": "[EXISTS - SKIP]",
            "CONFLICT": "[CONFLICT - REFUSE]",
        }[item["action"]]
        print(f"  {tag:19s} {item['collection']}/{item['doc_id']} — {item['detail']}")

    print(
        f"Summary: {create_count} would create, {skip_count} existing skipped, {conflict_count} conflicts."
    )
    return plan, (not has_conflict)


def create_scenarios(db: Any) -> dict[str, str]:
    """Idempotently provision missing demo scenario docs without overwriting existing records."""
    plan = _inspect_plan(db)
    conflicts = [item for item in plan if item["action"] == "CONFLICT"]
    if conflicts:
        details = "; ".join(
            f"{c['collection']}/{c['doc_id']} ({c['detail']})" for c in conflicts
        )
        raise RuntimeError(
            f"Refusing to write due to conflicting existing documents: {details}"
        )

    results: dict[str, str] = {}
    planned_map = {(item["collection"], item["doc_id"]): item["action"] for item in plan}

    def safe_create(collection: str, doc_id: str, payload: dict[str, Any]) -> None:
        _assert_not_protected(doc_id)
        if planned_map.get((collection, doc_id)) != "CREATE":
            results[f"{collection}/{doc_id}"] = "SKIPPED"
            print(f"[EXISTS - SKIP] {collection}/{doc_id}")
            return
        try:
            db.collection(collection).document(doc_id).create(payload)
            results[f"{collection}/{doc_id}"] = "CREATED"
            print(f"[CREATED]       {collection}/{doc_id}")
        except AlreadyExists:
            results[f"{collection}/{doc_id}"] = "SKIPPED"
            print(f"[EXISTS - SKIP] {collection}/{doc_id}")

    safe_create(COLLECTION_WAREHOUSES, DEMO_PACK_WAREHOUSE_ID, _build_warehouse_doc())
    for spec in DEMO_SCENARIOS:
        safe_create(COLLECTION_PURCHASE_ORDERS, spec.po_id, _build_po_doc(spec))
        safe_create(COLLECTION_SUPPLIER_ASNS, spec.asn_id, _build_asn_doc(spec))
        safe_create(
            COLLECTION_INVENTORY_BALANCES,
            make_balance_id(DEMO_PACK_WAREHOUSE_ID, spec.sku),
            _build_balance_doc(spec),
        )

    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    for spec in DEMO_SCENARIOS:
        case_id = _case_id_for(spec)
        _assert_not_protected(case_id)
        existing_case = repo.get_case(case_id)
        if existing_case is not None:
            results[f"{COLLECTION_RECEIVING_CASES}/{case_id}"] = "SKIPPED"
            print(
                f"[EXISTS - SKIP] {COLLECTION_RECEIVING_CASES}/{case_id} "
                f"(status={existing_case.status.value}, v{existing_case.case_version}, obs={existing_case.observation_count})"
            )
            continue

        created_case = ledger.create_receiving_case(
            po_id=spec.po_id,
            asn_id=spec.asn_id,
            case_id=case_id,
            actor=SEED_ACTOR,
        )
        results[f"{COLLECTION_RECEIVING_CASES}/{case_id}"] = "CREATED"
        print(
            f"[CREATED]       {COLLECTION_RECEIVING_CASES}/{created_case.case_id} "
            f"(status={created_case.status.value}, v{created_case.case_version})"
        )

    return results


def print_status(db: Any) -> list[dict[str, Any]]:
    """Read and print current status across all seven demo scenarios + baseline guard."""
    repo = FirestoreRepository(db)
    rows: list[dict[str, Any]] = []

    print(
        f"{'Scenario':<11} {'PO ID':<11} {'ASN ID':<12} {'Case ID':<17} "
        f"{'Status':<15} {'Ver':<4} {'Obs':<4} {'Evd':<4} {'Apr':<4} "
        f"{'Balance (A/Q/M)':<16} {'Commit Receipt'}"
    )
    print("-" * 126)

    for spec in DEMO_SCENARIOS:
        case_id = _case_id_for(spec)
        po = repo.get_purchase_order(spec.po_id)
        asn = repo.get_supplier_asn(spec.asn_id)
        case = repo.get_case(case_id)
        bal = repo.get_inventory_balance(DEMO_PACK_WAREHOUSE_ID, spec.sku)

        obs_count = len(repo.get_observations_for_case(case_id)) if case else 0
        evd_count = len(repo.get_evidence_for_case(case_id)) if case else 0
        apr_count = len(repo.get_approvals_for_case(case_id)) if case else 0

        bal_str = (
            f"{bal.available_qty}/{bal.quality_hold_qty}/{bal.missing_qty}"
            if bal
            else "MISSING"
        )
        status_str = case.status.value if case else "NOT_PROVISIONED"
        ver_str = f"v{case.case_version}" if case else "-"
        receipt_str = (case.commit_receipt_id or "-") if case else "-"

        row = {
            "scenario_id": spec.scenario_id,
            "po_exists": po is not None,
            "asn_exists": asn is not None,
            "case_id": case_id,
            "status": status_str,
            "version": case.case_version if case else None,
            "observations": obs_count,
            "evidence": evd_count,
            "approvals": apr_count,
            "balance": bal_str,
            "commit_receipt_id": case.commit_receipt_id if case else None,
        }
        rows.append(row)

        print(
            f"{spec.scenario_id:<11} {spec.po_id:<11} {spec.asn_id:<12} {case_id:<17} "
            f"{status_str:<15} {ver_str:<4} {obs_count:<4} {evd_count:<4} {apr_count:<4} "
            f"{bal_str:<16} {receipt_str}"
        )

    baseline_case = repo.get_case("CASE-PO-7842-c8dbdda8")
    baseline_bal = repo.get_inventory_balance("WH-BLR-01", "SKU-001")
    print("-" * 126)
    print(
        "Protected Baseline Check: "
        f"CASE-PO-7842-c8dbdda8="
        f"{baseline_case.status.value + ' v' + str(baseline_case.case_version) if baseline_case else 'NOT_FOUND'} | "
        f"WH-BLR-01__SKU-001="
        f"{f'{baseline_bal.available_qty}/{baseline_bal.quality_hold_qty}/{baseline_bal.missing_qty}' if baseline_bal else 'NOT_FOUND'}"
    )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(
        description="ResolveDock additive 7-scenario demo provisioning & status utility"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--dry-run",
        action="store_true",
        help="Show planned additive writes without touching Firestore (default).",
    )
    group.add_argument(
        "--create",
        action="store_true",
        help="Idempotently create missing demo scenario documents without overwriting existing data.",
    )
    group.add_argument(
        "--status",
        action="store_true",
        help="Display status of all 7 demo scenarios and protected baseline.",
    )
    args = parser.parse_args()

    cfg = get_settings()
    print(
        f"Target Firestore: project={cfg.gcp_project_id}, database={cfg.firestore_database}"
    )
    db = get_firestore_client(cfg)

    if args.status:
        print_status(db)
        return 0
    if args.create:
        create_scenarios(db)
        return 0

    _, ok = dry_run(db)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
