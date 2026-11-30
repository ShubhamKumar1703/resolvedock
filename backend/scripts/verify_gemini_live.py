r"""Standalone real Gemini Live connection & Hinglish tool-calling verification script.

Run from backend/:
    .\.venv\Scripts\python.exe scripts\verify_gemini_live.py
"""

import asyncio
import sys
from pathlib import Path

from google import genai
from google.genai import types

# Allow running directly from backend/ or backend/scripts/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402


async def verify_live_session() -> int:
    cfg = get_settings()
    print(
        f"Connecting to model={cfg.gemini_live_model} "
        f"project={cfg.gcp_project_id} location={cfg.gcp_region} via ADC..."
    )

    client = genai.Client(
        vertexai=True,
        project=cfg.gcp_project_id,
        location=cfg.gcp_region,
    )

    config = types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=False),
            activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS,
        ),
        system_instruction=types.Content(
            parts=[
                types.Part.from_text(
                    text=(
                        "You are ResolveDock, a warehouse receiving assistant for case_id='CASE-VERIFY-7842', "
                        "expected_case_version=1, PO #7842 (ordered 120 cartons), ASN-7842 (declared 118 cartons). "
                        "Support Hinglish corrections. Never call submit_receiving_observation until the operator "
                        "confirms the final count."
                    )
                )
            ]
        ),
        tools=[
            types.Tool(
                function_declarations=[
                    types.FunctionDeclaration(
                        name="submit_receiving_observation",
                        description="Persist confirmed receiving observation to ResolveDock backend.",
                        parameters=types.Schema(
                            type=types.Type.OBJECT,
                            properties={
                                "case_id": types.Schema(type=types.Type.STRING),
                                "expected_case_version": types.Schema(type=types.Type.INTEGER),
                                "physical_qty": types.Schema(type=types.Type.INTEGER),
                                "damaged_qty": types.Schema(type=types.Type.INTEGER),
                                "observation_summary": types.Schema(type=types.Type.STRING),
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
        ],
    )

    async with client.aio.live.connect(model=cfg.gemini_live_model, config=config) as session:
        print("[OK] Real Gemini Live session connected.")

        # Send a 100ms silent 16kHz PCM16 mono frame to verify audio input transport
        pcm_16k = b"\x00\x00" * 1600
        await session.send_realtime_input(
            audio=types.Blob(data=pcm_16k, mime_type="audio/pcm;rate=16000")
        )
        print("[OK] Sent 16kHz PCM audio input frame.")

        # Turn 1: Hinglish mid-sentence correction without confirmation
        await session.send_client_content(
            turns=types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=(
                            "117 cartons aaye hain... ek second ruko, ek carton double count ho gaya. "
                            "Actual 116 hain, aur 2 cartons damaged hain."
                        )
                    )
                ],
            ),
            turn_complete=True,
        )

        audio_bytes = 0
        audio_mimes: set[str] = set()
        t1_transcript: list[str] = []
        async for msg in session.receive():
            if msg.tool_call:
                print("[FAIL] Premature tool_call before confirmation:", msg.tool_call)
                return 1
            sc = msg.server_content
            if sc:
                if sc.output_transcription and sc.output_transcription.text:
                    t1_transcript.append(sc.output_transcription.text)
                if sc.model_turn and sc.model_turn.parts:
                    for part in sc.model_turn.parts:
                        if part.inline_data and part.inline_data.data:
                            audio_bytes += len(part.inline_data.data)
                            if part.inline_data.mime_type:
                                audio_mimes.add(part.inline_data.mime_type)
                if sc.turn_complete:
                    break

        print(f"[OK] Turn 1 response: audio_bytes={audio_bytes}, mimes={sorted(audio_mimes)}")
        print(f"[OK] Turn 1 transcript: {''.join(t1_transcript)}")

        # Turn 2: Operator explicitly confirms
        await session.send_client_content(
            turns=types.Content(
                role="user",
                parts=[types.Part.from_text(text="Haan bilkul sahi hai, ab observation submit kar do.")],
            ),
            turn_complete=True,
        )

        tool_args = None
        t2_transcript: list[str] = []
        async for msg in session.receive():
            if msg.tool_call and msg.tool_call.function_calls:
                fc = msg.tool_call.function_calls[0]
                tool_args = dict(fc.args or {})
                print(f"[OK] Tool call received: {fc.name} args={tool_args}")
                await session.send_tool_response(
                    function_responses=[
                        types.FunctionResponse(
                            id=fc.id,
                            name=fc.name,
                            response={
                                "saved": True,
                                "case_version": 2,
                                "good_qty": 114,
                                "damaged_qty": 2,
                                "inventory_committed": False,
                            },
                        )
                    ]
                )
                continue
            sc = msg.server_content
            if sc:
                if sc.output_transcription and sc.output_transcription.text:
                    t2_transcript.append(sc.output_transcription.text)
                if sc.turn_complete:
                    break

        print(f"[OK] Turn 2 transcript: {''.join(t2_transcript)}")
        if not tool_args or tool_args.get("physical_qty") != 116 or tool_args.get("damaged_qty") != 2:
            print("[FAIL] Unexpected tool arguments:", tool_args)
            return 1

    print("[OK] Gemini Live session closed cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(verify_live_session()))
