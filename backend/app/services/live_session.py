"""Live receiving session orchestration, tool execution, and WebSocket bridging."""

from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass, field
import logging
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from google.genai import types

from app.models.schemas import AddObservationResponse, ObservationSource, ReceivingCase
from app.security.permissions import ActorIdentity
from app.services.exceptions import (
    CaseAlreadyCommittedError,
    CaseVersionMismatchError,
    PolicyValidationError,
    ResolveDockError,
)
from app.services.firestore_repository import FirestoreRepository
from app.services.gemini_live import build_live_connect_config, create_genai_client
from app.services.ledger import LedgerService

logger = logging.getLogger("resolvedock.live_session")


def _parse_strict_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PolicyValidationError(
            f"Tool argument '{field_name}' must be an integer, got {type(value).__name__}."
        )
    return value


@dataclass
class LiveToolExecutor:
    """Validates and executes Gemini Live tool calls against the deterministic backend."""

    case_id: str
    current_case_version: int
    actor: ActorIdentity
    ledger: LedgerService
    repo: FirestoreRepository
    attached_evidence_ids: list[str] = field(default_factory=list)
    processed_call_ids: set[str] = field(default_factory=set)
    _submitted_fingerprints: dict[tuple[int, int, int], dict[str, Any]] = field(
        default_factory=dict
    )
    last_saved_response: AddObservationResponse | None = None

    def register_evidence_id(self, evidence_id: str) -> None:
        if evidence_id and evidence_id not in self.attached_evidence_ids:
            self.attached_evidence_ids.append(evidence_id)

    def execute_function_call(
        self,
        *,
        call_id: str,
        name: str,
        args: dict[str, Any] | None,
        latest_transcript: str | None = None,
    ) -> dict[str, Any]:
        """Execute a Gemini FunctionCall safely and return a structured FunctionResponse payload."""
        if name != "submit_receiving_observation":
            return {
                "saved": False,
                "error_code": "UNSUPPORTED_TOOL",
                "detail": f"Tool '{name}' is not permitted in ResolveDock.",
            }

        if call_id and call_id in self.processed_call_ids:
            return {
                "saved": False,
                "duplicate_suppressed": True,
                "error_code": "DUPLICATE_CALL_ID",
                "detail": "This tool call was already processed.",
            }

        raw = dict(args or {})
        try:
            arg_case_id = str(raw.get("case_id") or "").strip()
            if arg_case_id != self.case_id:
                raise PolicyValidationError(
                    f"Tool case_id '{arg_case_id}' does not match active case '{self.case_id}'."
                )

            expected_version = _parse_strict_int(
                raw.get("expected_case_version"), "expected_case_version"
            )
            physical_qty = _parse_strict_int(raw.get("physical_qty"), "physical_qty")
            damaged_qty = _parse_strict_int(raw.get("damaged_qty"), "damaged_qty")
            summary = str(raw.get("observation_summary") or "").strip()

            raw_ev_ids = raw.get("evidence_ids") or []
            if not isinstance(raw_ev_ids, list):
                raise PolicyValidationError("evidence_ids must be a list of strings.")

            # Filter tool-provided evidence IDs against real persisted case evidence
            known_case_ev_ids = {
                ev.evidence_id for ev in self.repo.get_evidence_for_case(self.case_id)
            }
            merged_ev_ids: list[str] = []
            for eid in [*self.attached_evidence_ids, *(str(x) for x in raw_ev_ids)]:
                if eid in known_case_ev_ids and eid not in merged_ev_ids:
                    merged_ev_ids.append(eid)

            fingerprint = (expected_version, physical_qty, damaged_qty)
            if fingerprint in self._submitted_fingerprints:
                if call_id:
                    self.processed_call_ids.add(call_id)
                return {
                    **self._submitted_fingerprints[fingerprint],
                    "duplicate_suppressed": True,
                }

            saved = self.ledger.add_observation(
                case_id=self.case_id,
                physical_qty=physical_qty,
                damaged_qty=damaged_qty,
                actor=self.actor,
                expected_case_version=expected_version,
                source=ObservationSource.VOICE_GEMINI,
                transcript_excerpt=latest_transcript,
                notes=summary or None,
                evidence_ids=merged_ev_ids,
            )

            self.current_case_version = saved.case.case_version
            self.last_saved_response = saved
            if call_id:
                self.processed_call_ids.add(call_id)

            payload = {
                "saved": True,
                "case_id": saved.case.case_id,
                "observation_id": saved.observation.observation_id,
                "previous_case_version": expected_version,
                "case_version": saved.case.case_version,
                "status": saved.case.status.value,
                "physical_qty": saved.observation.physical_qty,
                "damaged_qty": saved.observation.damaged_qty,
                "good_qty": saved.reconciliation.good_qty,
                "po_asn_variance": saved.reconciliation.po_asn_variance,
                "asn_receipt_discrepancy": saved.reconciliation.asn_receipt_discrepancy,
                "missing_qty": saved.reconciliation.inventory_proposal.missing_qty,
                "evidence_ids": saved.observation.evidence_ids,
                "inventory_committed": False,
                "message": (
                    "Observation saved for supervisor review. "
                    "Inventory has NOT been committed yet."
                ),
            }
            self._submitted_fingerprints[fingerprint] = payload
            return payload

        except CaseVersionMismatchError as exc:
            latest = self.repo.get_case(self.case_id)
            if latest:
                self.current_case_version = latest.case_version
            return {
                "saved": False,
                "error_code": exc.error_code,
                "detail": exc.message,
                "current_case_version": self.current_case_version,
            }
        except (PolicyValidationError, CaseAlreadyCommittedError, ResolveDockError) as exc:
            return {
                "saved": False,
                "error_code": exc.error_code,
                "detail": exc.message,
            }


class ReceivingLiveSession:
    """Bridges an authenticated browser WebSocket to a Gemini Live session."""

    def __init__(
        self,
        *,
        websocket: WebSocket,
        case: ReceivingCase,
        actor: ActorIdentity,
        ledger: LedgerService,
        repo: FirestoreRepository,
        model: str,
        genai_client: Any | None = None,
    ) -> None:
        self.websocket = websocket
        self.case = case
        self.actor = actor
        self.ledger = ledger
        self.repo = repo
        self.model = model
        self.genai_client = genai_client or create_genai_client()

        existing_ev = [ev.evidence_id for ev in repo.get_evidence_for_case(case.case_id)]
        self.executor = LiveToolExecutor(
            case_id=case.case_id,
            current_case_version=case.case_version,
            actor=actor,
            ledger=ledger,
            repo=repo,
            attached_evidence_ids=existing_ev,
        )
        self._recent_operator_transcripts: list[str] = []
        self._closed = False

    async def _send_ws(self, payload: dict[str, Any]) -> None:
        if not self._closed:
            await self.websocket.send_json(payload)

    async def run(self) -> None:
        """Open Gemini Live session and run bidirectional forwarding until close."""
        config = build_live_connect_config(self.case, self.executor.attached_evidence_ids)
        try:
            async with self.genai_client.aio.live.connect(
                model=self.model,
                config=config,
            ) as session:
                logger.info(
                    "Gemini Live session started (case_id=%s, version=%s, actor=%s, model=%s)",
                    self.case.case_id,
                    self.case.case_version,
                    self.actor.uid,
                    self.model,
                )
                await self._send_ws(
                    {
                        "type": "session_ready",
                        "case_id": self.case.case_id,
                        "case_version": self.executor.current_case_version,
                        "model": self.model,
                        "input_audio_mime": "audio/pcm;rate=16000",
                        "output_audio_mime": "audio/pcm;rate=24000",
                    }
                )

                recv_task = asyncio.create_task(self._forward_gemini_to_ws(session))
                send_task = asyncio.create_task(self._forward_ws_to_gemini(session))

                done, pending = await asyncio.wait(
                    {recv_task, send_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)

                for task in done:
                    exc = task.exception()
                    if exc and not isinstance(exc, (WebSocketDisconnect, asyncio.CancelledError)):
                        raise exc
        except WebSocketDisconnect:
            logger.info("Operator disconnected WebSocket (case_id=%s)", self.case.case_id)
        except Exception as exc:
            logger.exception("Gemini Live session error for case_id=%s", self.case.case_id)
            try:
                await self._send_ws(
                    {
                        "type": "error",
                        "error_code": "GEMINI_LIVE_ERROR",
                        "detail": "Voice session encountered an error. You can reconnect or use manual observation submission.",
                    }
                )
            except Exception:
                pass
        finally:
            self._closed = True
            logger.info("Gemini Live session closed (case_id=%s)", self.case.case_id)

    async def _forward_ws_to_gemini(self, session: Any) -> None:
        while not self._closed:
            message = await self.websocket.receive_json()
            msg_type = str(message.get("type") or "")

            if msg_type == "audio":
                b64_data = str(message.get("data") or "")
                if not b64_data:
                    continue
                pcm_bytes = base64.b64decode(b64_data)
                mime = str(message.get("mime_type") or "audio/pcm;rate=16000")
                await session.send_realtime_input(
                    audio=types.Blob(data=pcm_bytes, mime_type=mime)
                )
            elif msg_type == "audio_stream_end":
                await session.send_realtime_input(audio_stream_end=True)
            elif msg_type == "text":
                text = str(message.get("text") or "").strip()
                if not text:
                    continue
                self._recent_operator_transcripts.append(text)
                await session.send_client_content(
                    turns=types.Content(
                        role="user",
                        parts=[types.Part.from_text(text=text)],
                    ),
                    turn_complete=True,
                )
            elif msg_type == "evidence_attached":
                ev_id = str(message.get("evidence_id") or "").strip()
                if ev_id:
                    self.executor.register_evidence_id(ev_id)
                    await session.send_client_content(
                        turns=types.Content(
                            role="user",
                            parts=[
                                types.Part.from_text(
                                    text=(
                                        f"[System note: Operator uploaded verified damage photo "
                                        f"evidence_id={ev_id} to private storage for case {self.case.case_id}.]"
                                    )
                                )
                            ],
                        ),
                        turn_complete=False,
                    )
            elif msg_type == "stop":
                break

    async def _forward_gemini_to_ws(self, session: Any) -> None:
        # AsyncSession.receive() yields messages for one model turn and stops on turn_complete,
        # so loop across turns until the session closes or yields no further messages.
        while not self._closed:
            received_any = False
            async for msg in session.receive():
                received_any = True
                if msg.tool_call and msg.tool_call.function_calls:
                    responses: list[types.FunctionResponse] = []
                    transcript_excerpt = " | ".join(self._recent_operator_transcripts[-4:]) or None
                    for fc in msg.tool_call.function_calls:
                        call_id = fc.id or ""
                        name = fc.name or ""
                        result = self.executor.execute_function_call(
                            call_id=call_id,
                            name=name,
                            args=dict(fc.args or {}),
                            latest_transcript=transcript_excerpt,
                        )
                        responses.append(
                            types.FunctionResponse(
                                id=call_id,
                                name=name,
                                response=result,
                            )
                        )
                        if result.get("saved") and self.executor.last_saved_response is not None:
                            await self._send_ws(
                                {
                                    "type": "observation_saved",
                                    "payload": self.executor.last_saved_response.model_dump(
                                        mode="json"
                                    ),
                                }
                            )
                        elif not result.get("saved") and not result.get("duplicate_suppressed"):
                            await self._send_ws(
                                {
                                    "type": "tool_rejected",
                                    "error_code": result.get("error_code"),
                                    "detail": result.get("detail"),
                                    "current_case_version": self.executor.current_case_version,
                                }
                            )

                    await session.send_tool_response(function_responses=responses)
                    continue

                sc = msg.server_content
                if not sc:
                    continue

                if sc.interrupted:
                    await self._send_ws({"type": "interrupted"})

                if sc.input_transcription and sc.input_transcription.text:
                    text = sc.input_transcription.text
                    self._recent_operator_transcripts.append(text)
                    await self._send_ws(
                        {
                            "type": "transcript",
                            "speaker": "operator",
                            "text": text,
                        }
                    )

                if sc.output_transcription and sc.output_transcription.text:
                    await self._send_ws(
                        {
                            "type": "transcript",
                            "speaker": "agent",
                            "text": sc.output_transcription.text,
                        }
                    )

                if sc.model_turn and sc.model_turn.parts:
                    for part in sc.model_turn.parts:
                        if part.inline_data and part.inline_data.data:
                            await self._send_ws(
                                {
                                    "type": "audio",
                                    "mime_type": part.inline_data.mime_type or "audio/pcm;rate=24000",
                                    "data": base64.b64encode(part.inline_data.data).decode("ascii"),
                                }
                            )
                        elif part.text:
                            await self._send_ws(
                                {
                                    "type": "transcript",
                                    "speaker": "agent",
                                    "text": part.text,
                                }
                            )

                if sc.turn_complete:
                    await self._send_ws(
                        {
                            "type": "turn_complete",
                            "case_version": self.executor.current_case_version,
                        }
                    )
            if not received_any:
                break
