"""Unit tests for Gemini Live configuration, tool execution, and WebSocket auth."""

from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from firebase_admin import auth as fb_auth

from app.config import Settings
from app.main import create_app
from app.models.schemas import CaseStatus, ObservationSource
from app.security.permissions import ActorIdentity, UserRole
from app.services.firestore_repository import (
    COLLECTION_EVIDENCE,
    COLLECTION_USER_ROLES,
    FirestoreRepository,
    get_repository,
)
from app.services.gemini_live import (
    build_live_connect_config,
    build_live_tools,
    build_system_instruction,
)
from app.services.ledger import LedgerService
from app.services.live_session import LiveToolExecutor
from seed_demo import DEMO_PO_ID, seed_demo
from tests.fake_firestore import FakeFirestoreClient


def _operator() -> ActorIdentity:
    return ActorIdentity(uid="op-voice-01", role=UserRole.OPERATOR, email="op@resolvedock.demo")


def test_narrow_tool_surface_and_system_instruction() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=_operator())

    tools = build_live_tools()
    assert len(tools) == 1
    decls = tools[0].function_declarations
    assert decls is not None and len(decls) == 1
    assert decls[0].name == "submit_receiving_observation"

    instruction = build_system_instruction(case, ["EVD-TEST-1"])
    assert "PO #7842" in instruction
    assert "120 cartons" in instruction
    assert "118 cartons" in instruction
    assert "EVD-TEST-1" in instruction
    assert "NEVER approve or commit inventory" in instruction

    cfg = build_live_connect_config(case, ["EVD-TEST-1"])
    assert cfg.input_audio_transcription is not None
    assert cfg.output_audio_transcription is not None


def test_live_tool_executor_hinglish_correction_and_duplicate_prevention() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    op = _operator()
    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=op)

    # Seed verified evidence record for case
    db.collection(COLLECTION_EVIDENCE).document("EVD-REAL-1").set(
        {
            "evidence_id": "EVD-REAL-1",
            "case_id": case.case_id,
            "gcs_bucket": "resolvedock-hackathon-evidence",
            "gcs_object_path": f"cases/{case.case_id}/evidence/EVD-REAL-1.jpg",
            "content_type": "image/jpeg",
            "size_bytes": 1024,
            "sha256": "abc123",
            "uploaded_by_uid": op.uid,
            "uploaded_by_role": op.role.value,
        }
    )

    executor = LiveToolExecutor(
        case_id=case.case_id,
        current_case_version=1,
        actor=op,
        ledger=ledger,
        repo=repo,
        attached_evidence_ids=["EVD-REAL-1"],
    )

    # Invalid arguments rejected without saving
    bad_qty = executor.execute_function_call(
        call_id="call-bad-1",
        name="submit_receiving_observation",
        args={
            "case_id": case.case_id,
            "expected_case_version": 1,
            "physical_qty": 5,
            "damaged_qty": 7,
            "observation_summary": "Invalid",
        },
    )
    assert bad_qty["saved"] is False
    assert bad_qty["error_code"] == "POLICY_VALIDATION_ERROR"

    # Unsupported tool rejected
    bad_tool = executor.execute_function_call(
        call_id="call-bad-tool",
        name="commit_inventory",
        args={},
    )
    assert bad_tool["saved"] is False
    assert bad_tool["error_code"] == "UNSUPPORTED_TOOL"

    # First observation (117)
    res1 = executor.execute_function_call(
        call_id="call-1",
        name="submit_receiving_observation",
        args={
            "case_id": case.case_id,
            "expected_case_version": 1,
            "physical_qty": 117,
            "damaged_qty": 0,
            "observation_summary": "Initial count 117",
            "evidence_ids": ["EVD-FAKE-NOT-SAVED"],
        },
        latest_transcript="117 cartons aaye hain",
    )
    assert res1["saved"] is True
    assert res1["case_version"] == 2
    assert res1["evidence_ids"] == ["EVD-REAL-1"]
    assert res1["inventory_committed"] is False

    # Duplicate call_id suppressed
    dup_call = executor.execute_function_call(
        call_id="call-1",
        name="submit_receiving_observation",
        args={
            "case_id": case.case_id,
            "expected_case_version": 1,
            "physical_qty": 117,
            "damaged_qty": 0,
            "observation_summary": "Retry",
        },
    )
    assert dup_call["duplicate_suppressed"] is True

    # Stale expected_case_version rejected
    stale = executor.execute_function_call(
        call_id="call-stale",
        name="submit_receiving_observation",
        args={
            "case_id": case.case_id,
            "expected_case_version": 1,
            "physical_qty": 116,
            "damaged_qty": 2,
            "observation_summary": "Stale version",
        },
    )
    assert stale["saved"] is False
    assert stale["error_code"] == "CASE_VERSION_MISMATCH"
    assert stale["current_case_version"] == 2

    # Valid Hinglish correction at case_version=2 -> 116 physical, 2 damaged, 114 good
    res2 = executor.execute_function_call(
        call_id="call-2",
        name="submit_receiving_observation",
        args={
            "case_id": case.case_id,
            "expected_case_version": 2,
            "physical_qty": 116,
            "damaged_qty": 2,
            "observation_summary": "Corrected from 117 to 116 with 2 damaged",
        },
        latest_transcript="Ruko, actual 116 hain aur 2 cartons damaged hain",
    )
    assert res2["saved"] is True
    assert res2["case_version"] == 3
    assert res2["physical_qty"] == 116
    assert res2["damaged_qty"] == 2
    assert res2["good_qty"] == 114
    assert res2["po_asn_variance"] == 2
    assert res2["asn_receipt_discrepancy"] == 2
    assert res2["missing_qty"] == 0

    # Same-fingerprint duplicate call with new call_id suppressed
    dup_fp = executor.execute_function_call(
        call_id="call-2-retry",
        name="submit_receiving_observation",
        args={
            "case_id": case.case_id,
            "expected_case_version": 2,
            "physical_qty": 116,
            "damaged_qty": 2,
            "observation_summary": "Duplicate",
        },
    )
    assert dup_fp["duplicate_suppressed"] is True

    obs_history = repo.get_observations_for_case(case.case_id)
    assert len(obs_history) == 2
    assert obs_history[0].physical_qty == 117
    assert obs_history[1].physical_qty == 116
    assert obs_history[1].is_correction is True
    assert obs_history[1].source == ObservationSource.VOICE_GEMINI
    assert repo.get_case(case.case_id).status == CaseStatus.PENDING_REVIEW


def test_websocket_auth_and_barge_in_flow_with_mocked_gemini() -> None:
    db = FakeFirestoreClient()
    seed_demo(db)
    db.collection(COLLECTION_USER_ROLES).document("uid-op-ws").set(
        {"uid": "uid-op-ws", "email": "op@resolvedock.demo", "role": "OPERATOR", "active": True}
    )
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    case = ledger.create_receiving_case(
        po_id=DEMO_PO_ID,
        actor=ActorIdentity(uid="uid-op-ws", role=UserRole.OPERATOR),
    )

    app = create_app(Settings(environment="test"))
    app.dependency_overrides[get_repository] = lambda: repo
    client = TestClient(app)

    # 1. Invalid token rejected
    with (
        patch("app.security.firebase_auth.get_firebase_app", return_value=object()),
        patch(
            "app.security.firebase_auth.fb_auth.verify_id_token",
            side_effect=fb_auth.InvalidIdTokenError("bad"),
        ),
    ):
        with client.websocket_connect("/api/v1/live/ws") as ws:
            ws.send_json({"type": "auth", "token": "bad-token", "case_id": case.case_id})
            err = ws.receive_json()
            assert err["type"] == "error"
            assert err["error_code"] == "INVALID_TOKEN"

    # 2. Valid operator token + mocked Gemini Live session with interruption & tool call
    class _FakeGeminiSession:
        def __init__(self) -> None:
            self.closed = False
            self.sent_inputs: list[object] = []
            self.tool_responses: list[object] = []
            self._turn_emitted = False

        async def send_realtime_input(self, **kwargs):
            self.sent_inputs.append(kwargs)

        async def send_client_content(self, **kwargs):
            self.sent_inputs.append(kwargs)

        async def send_tool_response(self, **kwargs):
            self.tool_responses.append(kwargs)

        async def receive(self):
            if self._turn_emitted:
                return
            self._turn_emitted = True
            # Simulate interruption + agent transcript + tool call
            yield SimpleNamespace(
                tool_call=None,
                server_content=SimpleNamespace(
                    interrupted=True,
                    input_transcription=SimpleNamespace(text="Actual 116 hain, 2 damaged."),
                    output_transcription=None,
                    model_turn=None,
                    turn_complete=False,
                ),
            )
            yield SimpleNamespace(
                tool_call=SimpleNamespace(
                    function_calls=[
                        SimpleNamespace(
                            id="fc-ws-1",
                            name="submit_receiving_observation",
                            args={
                                "case_id": case.case_id,
                                "expected_case_version": 1,
                                "physical_qty": 116,
                                "damaged_qty": 2,
                                "observation_summary": "116 cartons, 2 damaged",
                            },
                        )
                    ]
                ),
                server_content=None,
            )
            yield SimpleNamespace(
                tool_call=None,
                server_content=SimpleNamespace(
                    interrupted=False,
                    input_transcription=None,
                    output_transcription=SimpleNamespace(text="Saved 116 cartons."),
                    model_turn=None,
                    turn_complete=True,
                ),
            )

    fake_session = _FakeGeminiSession()

    class _FakeLive:
        @asynccontextmanager
        async def connect(self, **_kwargs):
            yield fake_session

    fake_genai_client = SimpleNamespace(aio=SimpleNamespace(live=_FakeLive()))

    with (
        patch("app.security.firebase_auth.get_firebase_app", return_value=object()),
        patch(
            "app.security.firebase_auth.fb_auth.verify_id_token",
            return_value={"uid": "uid-op-ws", "email": "op@resolvedock.demo"},
        ),
        patch("app.services.live_session.create_genai_client", return_value=fake_genai_client),
    ):
        with client.websocket_connect("/api/v1/live/ws") as ws:
            ws.send_json({"type": "auth", "token": "valid-op-tok", "case_id": case.case_id})
            ready = ws.receive_json()
            assert ready["type"] == "session_ready"
            assert ready["case_id"] == case.case_id

            events = []
            for _ in range(5):
                msg = ws.receive_json()
                events.append(msg)
                if msg["type"] == "turn_complete":
                    break
            ws.send_json({"type": "stop"})

            types_seen = [e["type"] for e in events]
            assert "interrupted" in types_seen
            assert "observation_saved" in types_seen
            saved_ev = next(e for e in events if e["type"] == "observation_saved")
            assert saved_ev["payload"]["reconciliation"]["good_qty"] == 114
            assert len(fake_session.tool_responses) == 1
