"""Gemini Live SDK configuration, system instructions, and narrow tool schema."""

from __future__ import annotations

from google import genai
from google.genai import types

from app.config import Settings, get_settings
from app.models.schemas import ReceivingCase


def create_genai_client(settings: Settings | None = None) -> genai.Client:
    """Create a Vertex AI Google Gen AI client authenticated via ADC / Cloud Run SA."""
    cfg = settings or get_settings()
    return genai.Client(
        vertexai=True,
        project=cfg.gcp_project_id,
        location=cfg.gcp_region,
    )


def build_system_instruction(case: ReceivingCase, evidence_ids: list[str] | None = None) -> str:
    """Build tightly scoped warehouse receiving instructions for Gemini Live."""
    ev_list = ", ".join(evidence_ids) if evidence_ids else "none attached yet"
    return (
        "You are ResolveDock, a warehouse receiving assistant. You help operators report "
        "incoming shipments, physical counts, corrections, and damaged goods.\n\n"
        "ACTIVE RECEIVING SESSION CONTEXT (authoritative backend data — never invent or alter):\n"
        f"- Warehouse: {case.warehouse_id}\n"
        f"- Case ID: {case.case_id}\n"
        f"- Current case_version: {case.case_version}\n"
        f"- Purchase Order: PO #{case.po_snapshot.po_number} ({case.po_id}) | "
        f"SKU: {case.po_snapshot.sku} ({case.po_snapshot.sku_name}) | "
        f"Ordered quantity: {case.po_snapshot.ordered_qty} {case.po_snapshot.unit}\n"
        f"- Supplier ASN / Delivery Challan: {case.asn_snapshot.challan_number} ({case.asn_id}) | "
        f"Declared quantity: {case.asn_snapshot.declared_qty} {case.asn_snapshot.unit}\n"
        f"- Verified uploaded photo evidence_ids: {ev_list}\n\n"
        "CONVERSATION & LANGUAGE RULES:\n"
        "- Understand natural Hinglish and English, including Hindi/English code-switching "
        "(e.g., '117 cartons aaye hain', 'Ek second ruko, ek carton double count ho gaya', "
        "'Actual 116 hain', 'Do cartons damaged hain', 'quality hold mein rakhna').\n"
        "- Speak naturally, calmly, and concisely in the operator's preferred Hinglish/English mix.\n"
        "- Ask short clarification questions when counts or damage are ambiguous.\n"
        "- In noisy dock environments, if any spoken quantity is unclear, partially masked, or uncertain due to background noise, ask the operator to repeat and confirm the exact count rather than guessing or inventing a number.\n"
        "- Support mid-sentence interruptions and corrections. Do NOT assume the first number stated is final.\n"
        "- When the operator corrects a count (e.g., 117 corrected to 116), track ONLY the updated final "
        "physical count and explicitly read back both physical_qty and damaged_qty for confirmation.\n"
        "- Distinguish physical quantity received from damaged quantity. Never add document variances "
        "(PO vs ASN or ASN vs physical) together with damaged cartons.\n\n"
        "STRICT SAFETY & BACKEND BOUNDARIES:\n"
        "- NEVER call submit_receiving_observation until the operator explicitly confirms the final "
        "physical_qty and damaged_qty after your spoken read-back.\n"
        "- NEVER infer missing quantities or declare supplier/carrier liability.\n"
        "- NEVER claim an inventory balance update or commit occurred when an observation is submitted; "
        "observations require separate supervisor approval and commit.\n"
        "- NEVER fabricate a successful photo upload; only reference evidence_ids confirmed by the backend.\n"
        "- NEVER approve or commit inventory; you only have the submit_receiving_observation tool."
    )


def build_live_tools() -> list[types.Tool]:
    """Expose only one narrow observation submission function to Gemini Live."""
    return [
        types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name="submit_receiving_observation",
                    description=(
                        "Persist a confirmed receiving observation to the ResolveDock backend. "
                        "Call ONLY after the operator confirms the final physical_qty and damaged_qty."
                    ),
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "case_id": types.Schema(
                                type=types.Type.STRING,
                                description="Active receiving case ID.",
                            ),
                            "expected_case_version": types.Schema(
                                type=types.Type.INTEGER,
                                description="Current case_version being observed.",
                            ),
                            "physical_qty": types.Schema(
                                type=types.Type.INTEGER,
                                description="Final confirmed total physical cartons received (including damaged).",
                            ),
                            "damaged_qty": types.Schema(
                                type=types.Type.INTEGER,
                                description="Final confirmed damaged cartons out of physical_qty.",
                            ),
                            "observation_summary": types.Schema(
                                type=types.Type.STRING,
                                description="Concise summary of the operator's observation and any corrections.",
                            ),
                            "evidence_ids": types.Schema(
                                type=types.Type.ARRAY,
                                items=types.Schema(type=types.Type.STRING),
                                description="Verified evidence IDs associated with this observation.",
                            ),
                        },
                        required=[
                            "case_id",
                            "expected_case_version",
                            "physical_qty",
                            "damaged_qty",
                            "observation_summary",
                        ],
                    ),
                )
            ]
        )
    ]


def build_live_connect_config(
    case: ReceivingCase,
    evidence_ids: list[str] | None = None,
) -> types.LiveConnectConfig:
    """Build the documented Gemini Live API session configuration."""
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=False),
            activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS,
        ),
        system_instruction=types.Content(
            parts=[types.Part.from_text(text=build_system_instruction(case, evidence_ids))]
        ),
        tools=build_live_tools(),
    )
