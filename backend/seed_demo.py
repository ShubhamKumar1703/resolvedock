"""Idempotent Firestore demo seed, verification, and safe reset script for ResolveDock.

Usage:
    python seed_demo.py --mode seed
    python seed_demo.py --mode verify
    python seed_demo.py --mode reset-demo               # dry-run (safe default)
    python seed_demo.py --mode reset-demo --confirm-reset
    python seed_demo.py --mode reset-demo --confirm-reset --purge-demo-cases
"""

import argparse
import sys
from typing import Any

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore, storage
from google.cloud.firestore_v1.base_query import FieldFilter

from app.config import get_settings
from app.services.firestore_repository import (
    COLLECTION_AUDIT_EVENTS,
    COLLECTION_COMMIT_RECEIPTS,
    COLLECTION_EVIDENCE,
    COLLECTION_INVENTORY_BALANCES,
    COLLECTION_INVENTORY_MOVEMENTS,
    COLLECTION_OBSERVATIONS,
    COLLECTION_PURCHASE_ORDERS,
    COLLECTION_RECEIVING_CASES,
    COLLECTION_SUPERVISOR_APPROVALS,
    COLLECTION_SUPPLIER_ASNS,
    COLLECTION_WAREHOUSES,
    get_firestore_client,
    make_balance_id,
)

DEMO_WAREHOUSE_ID = "WH-BLR-01"
DEMO_PO_ID = "PO-7842"
DEMO_ASN_ID = "ASN-7842"
DEMO_SKU = "SKU-001"
DEMO_UNIT = "cartons"
DEMO_BALANCE_ID = make_balance_id(DEMO_WAREHOUSE_ID, DEMO_SKU)


def build_demo_documents() -> dict[str, tuple[str, str, dict[str, Any]]]:
    """Return deterministic demo seed records keyed by label -> (collection, doc_id, payload)."""
    return {
        "warehouse": (
            COLLECTION_WAREHOUSES,
            DEMO_WAREHOUSE_ID,
            {
                "warehouse_id": DEMO_WAREHOUSE_ID,
                "name": "Bengaluru Distribution Center 01",
                "city": "Bengaluru",
                "state": "Karnataka",
                "country": "IN",
                "timezone": "Asia/Kolkata",
                "active": True,
                "created_at": firestore.SERVER_TIMESTAMP,
                "updated_at": firestore.SERVER_TIMESTAMP,
            },
        ),
        "purchase_order": (
            COLLECTION_PURCHASE_ORDERS,
            DEMO_PO_ID,
            {
                "po_id": DEMO_PO_ID,
                "po_number": "7842",
                "warehouse_id": DEMO_WAREHOUSE_ID,
                "supplier_id": "SUP-IND-042",
                "supplier_name": "Bharat Precision Packaging Pvt. Ltd.",
                "sku": DEMO_SKU,
                "sku_name": "Industrial Corrugated Master Cartons (Type A)",
                "unit": DEMO_UNIT,
                "ordered_qty": 120,
                "status": "OPEN",
                "expected_delivery_date": "2026-11-30",
                "created_at": firestore.SERVER_TIMESTAMP,
            },
        ),
        "supplier_asn": (
            COLLECTION_SUPPLIER_ASNS,
            DEMO_ASN_ID,
            {
                "asn_id": DEMO_ASN_ID,
                "po_id": DEMO_PO_ID,
                "warehouse_id": DEMO_WAREHOUSE_ID,
                "supplier_id": "SUP-IND-042",
                "challan_number": "DC-2026-7842",
                "sku": DEMO_SKU,
                "unit": DEMO_UNIT,
                "declared_qty": 118,
                "carrier_name": "Deccan Express Logistics",
                "vehicle_number": "KA-01-AG-7842",
                "dispatched_at": "2026-11-29T18:30:00+05:30",
                "created_at": firestore.SERVER_TIMESTAMP,
            },
        ),
        "inventory_balance": (
            COLLECTION_INVENTORY_BALANCES,
            DEMO_BALANCE_ID,
            {
                "balance_id": DEMO_BALANCE_ID,
                "warehouse_id": DEMO_WAREHOUSE_ID,
                "sku": DEMO_SKU,
                "unit": DEMO_UNIT,
                "available_qty": 0,
                "quality_hold_qty": 0,
                "missing_qty": 0,
                "last_commit_receipt_id": None,
                "updated_at": firestore.SERVER_TIMESTAMP,
            },
        ),
    }


def seed_demo(db: Any) -> dict[str, str]:
    """Idempotently create demo documents without overwriting existing records."""
    docs = build_demo_documents()
    results: dict[str, str] = {}
    for label, (collection, doc_id, payload) in docs.items():
        ref = db.collection(collection).document(doc_id)
        try:
            ref.create(payload)
            results[f"{collection}/{doc_id}"] = "CREATED"
            print(f"[CREATED]        {collection}/{doc_id} ({label})")
        except AlreadyExists:
            results[f"{collection}/{doc_id}"] = "ALREADY_EXISTS"
            print(f"[ALREADY_EXISTS] {collection}/{doc_id} ({label}) - left untouched")
    return results


def verify_demo(db: Any) -> bool:
    """Verify required demo documents exist with expected baseline quantities."""
    checks = [
        (COLLECTION_WAREHOUSES, DEMO_WAREHOUSE_ID, {"warehouse_id": DEMO_WAREHOUSE_ID}),
        (
            COLLECTION_PURCHASE_ORDERS,
            DEMO_PO_ID,
            {"po_number": "7842", "ordered_qty": 120, "sku": DEMO_SKU, "unit": DEMO_UNIT},
        ),
        (
            COLLECTION_SUPPLIER_ASNS,
            DEMO_ASN_ID,
            {"po_id": DEMO_PO_ID, "declared_qty": 118, "sku": DEMO_SKU, "unit": DEMO_UNIT},
        ),
        (
            COLLECTION_INVENTORY_BALANCES,
            DEMO_BALANCE_ID,
            {"warehouse_id": DEMO_WAREHOUSE_ID, "sku": DEMO_SKU, "unit": DEMO_UNIT},
        ),
    ]

    all_ok = True
    for collection, doc_id, expected in checks:
        snap = db.collection(collection).document(doc_id).get()
        if not snap.exists:
            print(f"[FAIL] Missing document: {collection}/{doc_id}")
            all_ok = False
            continue
        data = snap.to_dict()
        mismatches = [
            f"{k}={data.get(k)!r} (expected {v!r})"
            for k, v in expected.items()
            if data.get(k) != v
        ]
        if mismatches:
            print(f"[FAIL] {collection}/{doc_id} mismatch: {', '.join(mismatches)}")
            all_ok = False
        else:
            print(f"[OK]   {collection}/{doc_id} verified")
    return all_ok


def reset_demo(
    db: Any,
    *,
    confirm_reset: bool = False,
    purge_demo_cases: bool = False,
) -> None:
    """Safely reset demo inventory balance (and optionally PO-7842 cases) when confirmed."""
    case_snaps = list(
        db.collection(COLLECTION_RECEIVING_CASES)
        .where(filter=FieldFilter("po_id", "==", DEMO_PO_ID))
        .stream()
    )
    case_ids = [snap.id for snap in case_snaps]

    if not confirm_reset:
        print("[DRY-RUN] Safe reset did NOT modify Firestore.")
        print(f"  Would reset balance: {COLLECTION_INVENTORY_BALANCES}/{DEMO_BALANCE_ID} -> available=0, quality_hold=0, missing=0")
        print(f"  Would ensure baseline seed documents exist ({DEMO_WAREHOUSE_ID}, {DEMO_PO_ID}, {DEMO_ASN_ID}).")
        print(f"  Found {len(case_ids)} case(s) for {DEMO_PO_ID}: {case_ids}")
        print("  Pass --confirm-reset to reset the demo balance, and optionally --purge-demo-cases to remove PO-7842 cases.")
        return

    seed_demo(db)
    db.collection(COLLECTION_INVENTORY_BALANCES).document(DEMO_BALANCE_ID).set(
        {
            "balance_id": DEMO_BALANCE_ID,
            "warehouse_id": DEMO_WAREHOUSE_ID,
            "sku": DEMO_SKU,
            "unit": DEMO_UNIT,
            "available_qty": 0,
            "quality_hold_qty": 0,
            "missing_qty": 0,
            "last_commit_receipt_id": None,
            "updated_at": firestore.SERVER_TIMESTAMP,
        }
    )
    print(f"[RESET] {COLLECTION_INVENTORY_BALANCES}/{DEMO_BALANCE_ID} -> 0 available / 0 quality_hold / 0 missing")

    if purge_demo_cases and case_ids:
        cfg = get_settings()
        gcs_client = storage.Client(project=cfg.gcp_project_id)
        case_linked_collections = (
            COLLECTION_OBSERVATIONS,
            COLLECTION_EVIDENCE,
            COLLECTION_SUPERVISOR_APPROVALS,
            COLLECTION_INVENTORY_MOVEMENTS,
            COLLECTION_COMMIT_RECEIPTS,
            COLLECTION_AUDIT_EVENTS,
        )
        for cid in case_ids:
            for ev_doc in db.collection(COLLECTION_EVIDENCE).where(filter=FieldFilter("case_id", "==", cid)).stream():
                ev_data = ev_doc.to_dict()
                bucket_name = ev_data.get("gcs_bucket")
                obj_path = ev_data.get("gcs_object_path")
                if bucket_name and obj_path:
                    try:
                        gcs_client.bucket(bucket_name).blob(obj_path).delete()
                    except Exception:
                        pass
            for col in case_linked_collections:
                for doc in db.collection(col).where(filter=FieldFilter("case_id", "==", cid)).stream():
                    doc.reference.delete()
            db.collection(COLLECTION_RECEIVING_CASES).document(cid).delete()
            print(f"[PURGED] Demo case '{cid}' and linked records/evidence")


def main() -> int:
    parser = argparse.ArgumentParser(description="ResolveDock Firestore demo seed & verification tool")
    parser.add_argument(
        "--mode",
        choices=["seed", "verify", "reset-demo"],
        default="seed",
        help="Operation mode (default: seed)",
    )
    parser.add_argument(
        "--confirm-reset",
        action="store_true",
        help="Required with --mode reset-demo to apply reset changes.",
    )
    parser.add_argument(
        "--purge-demo-cases",
        action="store_true",
        help="With --mode reset-demo --confirm-reset, also remove cases tied strictly to PO-7842.",
    )
    args = parser.parse_args()

    cfg = get_settings()
    print(f"Connecting to Firestore project={cfg.gcp_project_id}, database={cfg.firestore_database}")
    db = get_firestore_client(cfg)

    if args.mode == "seed":
        seed_demo(db)
        return 0
    if args.mode == "verify":
        return 0 if verify_demo(db) else 1
    if args.mode == "reset-demo":
        reset_demo(
            db,
            confirm_reset=args.confirm_reset,
            purge_demo_cases=args.purge_demo_cases,
        )
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
