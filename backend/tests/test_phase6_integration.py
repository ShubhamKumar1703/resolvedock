"""Real GCP Phase 6 integration tests (real Gemini Live + real Firestore + real private GCS).

No mocks are used in these tests. All ephemeral Firestore records, Auth users, and
private GCS blobs are cleaned up in finally blocks without touching seeded PO-7842 data.
"""

from pathlib import Path
import hashlib
import uuid

from fastapi.testclient import TestClient
from firebase_admin import auth as fb_auth
from google.cloud import firestore, storage
from google.genai import types
import httpx
import pytest

from app.config import get_settings
from app.main import create_app
from app.models.schemas import AuditEventType
from app.security.firebase_auth import get_firebase_app
from app.security.permissions import ActorIdentity, UserRole
from app.services.firestore_repository import (
    COLLECTION_AUDIT_EVENTS,
    COLLECTION_EVIDENCE,
    COLLECTION_INVENTORY_BALANCES,
    COLLECTION_OBSERVATIONS,
    COLLECTION_PURCHASE_ORDERS,
    COLLECTION_RECEIVING_CASES,
    COLLECTION_SUPPLIER_ASNS,
    COLLECTION_USER_ROLES,
    COLLECTION_WAREHOUSES,
    FirestoreRepository,
    get_firestore_client,
    make_balance_id,
)
from app.services.gemini_live import build_live_connect_config, create_genai_client
from app.services.ledger import LedgerService
from app.services.live_session import LiveToolExecutor

VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _read_firebase_web_api_key() -> str:
    env_local = Path(__file__).resolve().parents[2] / "frontend" / ".env.local"
    if env_local.exists():
        for line in env_local.read_text(encoding="utf-8").splitlines():
            if line.startswith("NEXT_PUBLIC_FIREBASE_API_KEY="):
                val = line.split("=", 1)[1].strip()
                if val:
                    return val
    pytest.skip("NEXT_PUBLIC_FIREBASE_API_KEY missing in frontend/.env.local")


def _sign_in(api_key: str, email: str, password: str) -> str:
    resp = httpx.post(
        f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={api_key}",
        json={"email": email, "password": password, "returnSecureToken": True},
        timeout=15.0,
    )
    resp.raise_for_status()
    return str(resp.json()["idToken"])


def _seed_isolated_case_fixture(
    db: firestore.Client,
    suffix: str,
) -> tuple[str, str, str, str]:
    wh_id = f"WH-P6IT-{suffix}"
    po_id = f"PO-P6IT-{suffix}"
    asn_id = f"ASN-P6IT-{suffix}"
    sku = f"SKU-P6IT-{suffix}"
    bal_id = make_balance_id(wh_id, sku)

    db.collection(COLLECTION_WAREHOUSES).document(wh_id).set(
        {
            "warehouse_id": wh_id,
            "name": "Phase 6 Integration Warehouse",
            "city": "Bengaluru",
            "state": "Karnataka",
            "country": "IN",
            "timezone": "Asia/Kolkata",
            "active": True,
        }
    )
    db.collection(COLLECTION_PURCHASE_ORDERS).document(po_id).set(
        {
            "po_id": po_id,
            "po_number": "7842",
            "warehouse_id": wh_id,
            "supplier_id": "SUP-IT",
            "supplier_name": "Integration Supplier",
            "sku": sku,
            "sku_name": "Industrial Cartons",
            "unit": "cartons",
            "ordered_qty": 120,
            "status": "OPEN",
        }
    )
    db.collection(COLLECTION_SUPPLIER_ASNS).document(asn_id).set(
        {
            "asn_id": asn_id,
            "po_id": po_id,
            "warehouse_id": wh_id,
            "supplier_id": "SUP-IT",
            "challan_number": "DC-2026-7842",
            "sku": sku,
            "unit": "cartons",
            "declared_qty": 118,
            "carrier_name": "Deccan Express",
            "vehicle_number": "KA-01-AG-7842",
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
        }
    )
    return wh_id, po_id, asn_id, bal_id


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
            COLLECTION_EVIDENCE,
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
@pytest.mark.asyncio
async def test_real_gemini_live_hinglish_correction_and_firestore_persistence() -> None:
    cfg = get_settings()
    db = get_firestore_client(cfg)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)

    suffix = uuid.uuid4().hex[:8]
    wh_id, po_id, asn_id, bal_id = _seed_isolated_case_fixture(db, suffix)
    created_cases: list[str] = []

    try:
        op = ActorIdentity(uid=f"itest-op-{suffix}", role=UserRole.OPERATOR)
        case = ledger.create_receiving_case(po_id=po_id, actor=op)
        created_cases.append(case.case_id)
        assert case.case_version == 1

        executor = LiveToolExecutor(
            case_id=case.case_id,
            current_case_version=case.case_version,
            actor=op,
            ledger=ledger,
            repo=repo,
        )

        client = create_genai_client(cfg)
        live_config = build_live_connect_config(case)

        async with client.aio.live.connect(
            model=cfg.gemini_live_model,
            config=live_config,
        ) as session:
            # Turn 1: Hinglish mid-sentence correction without confirmation
            await session.send_client_content(
                turns=types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(
                            text=(
                                "117 cartons aaye hain... ek second ruko, ek carton double count "
                                "ho gaya. Actual 116 hain, aur 2 cartons damaged hain."
                            )
                        )
                    ],
                ),
                turn_complete=True,
            )

            audio_bytes = 0
            async for msg in session.receive():
                assert not msg.tool_call, "Gemini must not submit before confirmation"
                sc = msg.server_content
                if sc:
                    if sc.model_turn and sc.model_turn.parts:
                        for part in sc.model_turn.parts:
                            if part.inline_data and part.inline_data.data:
                                audio_bytes += len(part.inline_data.data)
                    if sc.turn_complete:
                        break
            assert audio_bytes > 0

            # Turn 2: Operator confirms -> Gemini calls submit_receiving_observation -> real Firestore write
            await session.send_client_content(
                turns=types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(
                            text="Haan, 116 physical aur 2 damaged bilkul sahi hai. Submit kar do."
                        )
                    ],
                ),
                turn_complete=True,
            )

            tool_saved = False
            async for msg in session.receive():
                if msg.tool_call and msg.tool_call.function_calls:
                    responses = []
                    for fc in msg.tool_call.function_calls:
                        res = executor.execute_function_call(
                            call_id=fc.id or "",
                            name=fc.name or "",
                            args=dict(fc.args or {}),
                            latest_transcript="117 -> 116, 2 damaged",
                        )
                        if res.get("saved"):
                            tool_saved = True
                        responses.append(
                            types.FunctionResponse(
                                id=fc.id,
                                name=fc.name,
                                response=res,
                            )
                        )
                    await session.send_tool_response(function_responses=responses)
                    continue
                if msg.server_content and msg.server_content.turn_complete:
                    break

            assert tool_saved is True

        # Verify persisted Firestore state
        reloaded = repo.get_case(case.case_id)
        assert reloaded is not None
        assert reloaded.case_version == 2
        assert reloaded.latest_physical_qty == 116
        assert reloaded.latest_damaged_qty == 2
        assert reloaded.reconciliation is not None
        assert reloaded.reconciliation.good_qty == 114
        assert reloaded.reconciliation.po_asn_variance == 2
        assert reloaded.reconciliation.asn_receipt_discrepancy == 2
        assert reloaded.reconciliation.inventory_proposal.missing_qty == 0
    finally:
        _cleanup_isolated_fixture(db, wh_id, po_id, asn_id, bal_id, created_cases)


@pytest.mark.integration
def test_real_private_gcs_evidence_upload_metadata_and_auth_retrieval() -> None:
    cfg = get_settings()
    api_key = _read_firebase_web_api_key()
    fb_app = get_firebase_app(cfg.gcp_project_id)
    db = get_firestore_client(cfg)
    gcs = storage.Client(project=cfg.gcp_project_id)
    ledger = LedgerService(db)

    suffix = uuid.uuid4().hex[:8]
    wh_id, po_id, asn_id, bal_id = _seed_isolated_case_fixture(db, suffix)
    op_email = f"itest-p6-ev-{suffix}@resolvedock.demo"
    pw = f"ResolveDock!{suffix}9"
    created_cases: list[str] = []
    created_uids: list[str] = []
    uploaded_blob_paths: list[str] = []

    try:
        user = fb_auth.create_user(email=op_email, password=pw, email_verified=True, app=fb_app)
        created_uids.append(user.uid)
        db.collection(COLLECTION_USER_ROLES).document(user.uid).set(
            {"uid": user.uid, "email": op_email, "role": "OPERATOR", "active": True}
        )
        token = _sign_in(api_key, op_email, pw)

        op_actor = ActorIdentity(uid=user.uid, role=UserRole.OPERATOR, email=op_email)
        case = ledger.create_receiving_case(po_id=po_id, actor=op_actor)
        created_cases.append(case.case_id)

        client = TestClient(create_app(cfg))

        # Upload real PNG to private GCS bucket via authenticated API
        upload_resp = client.post(
            f"/api/v1/cases/{case.case_id}/evidence",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("damaged-carton.png", VALID_PNG_BYTES, "image/png")},
            data={"caption": "Integration test damaged carton photo"},
        )
        assert upload_resp.status_code == 201
        ev = upload_resp.json()
        uploaded_blob_paths.append(ev["gcs_object_path"])

        expected_sha = hashlib.sha256(VALID_PNG_BYTES).hexdigest()
        assert ev["sha256"] == expected_sha
        assert ev["gcs_bucket"] == cfg.gcs_evidence_bucket
        assert ev["uploaded_by_uid"] == user.uid

        # Verify object actually exists in private GCS bucket
        blob = gcs.bucket(cfg.gcs_evidence_bucket).blob(ev["gcs_object_path"])
        assert blob.exists()
        assert blob.download_as_bytes() == VALID_PNG_BYTES

        # Verify Firestore audit event created
        audits = FirestoreRepository(db).get_audit_events_for_case(case.case_id)
        assert any(a.event_type == AuditEventType.EVIDENCE_UPLOADED for a in audits)

        # Unauthenticated download rejected (401)
        assert (
            client.get(f"/api/v1/cases/{case.case_id}/evidence/{ev['evidence_id']}/content").status_code
            == 401
        )

        # Authenticated download returns exact bytes
        dl = client.get(
            f"/api/v1/cases/{case.case_id}/evidence/{ev['evidence_id']}/content",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert dl.status_code == 200
        assert dl.content == VALID_PNG_BYTES
    finally:
        for obj_path in uploaded_blob_paths:
            try:
                gcs.bucket(cfg.gcs_evidence_bucket).blob(obj_path).delete()
            except Exception:
                pass
        _cleanup_isolated_fixture(db, wh_id, po_id, asn_id, bal_id, created_cases)
        for uid in created_uids:
            try:
                db.collection(COLLECTION_USER_ROLES).document(uid).delete()
            except Exception:
                pass
            try:
                fb_auth.delete_user(uid, app=fb_app)
            except Exception:
                pass
