# ResolveDock — `RD-DEMO-07` Noisy-Dock Voice Receiving Test Plan

**Scenario ID:** `RD-DEMO-07`  
**Purpose:** Evaluate and demonstrate genuine real-microphone Hinglish voice intake, interruption (barge-in), mid-sentence quantity correction, and damage reporting under three levels of physical industrial warehouse background noise.

---

## 1. Isolated Scenario Fixture Identity & Target Numbers

| Field | Value |
|---|---|
| Scenario | `RD-DEMO-07` — `[RD-DEMO-07] Noisy-Dock Voice Receiving — Industrial Strapping Coils` |
| Warehouse / SKU | `WH-DEMO-01` / `SKU-DEMO-07` |
| Balance Document ID | `WH-DEMO-01__SKU-DEMO-07` (starts at `0 / 0 / 0`) |
| Purchase Order | `PO-DEMO-07` (`PO #RD-DEMO-07`, **Ordered:** `96 cartons`) |
| Supplier ASN | `ASN-DEMO-07` (`Challan DC-DEMO-07`, **Declared:** `94 cartons`) |
| Seeded Open Case | `CASE-RD-DEMO-07` (`OPEN`, `v1`) |
| Initial Spoken Count | `93 cartons` |
| Corrected Spoken Physical Count | `92 cartons` |
| Damaged Cartons | `1 carton` |
| Expected Good Quantity | `91 cartons` |
| Expected Discrepancies | `PO vs ASN: 2 (DECLARED_SHIPMENT_SHORTAGE)`, `ASN vs Physical: 2 (RECEIVING_SHORTAGE)`, `Damaged: 1 (DAMAGED_CARTONS_REPORTED)`, `Missing: 0` |
| Expected Inventory After Commit | `AVAILABLE: +91`, `QUALITY_HOLD: +1`, `MISSING: 0` |
| Sample Damage Photo Asset | `docs/sample-evidence/rd_demo_07_damaged_carton_sample.png` |

> **Isolation Rule:** `RD-DEMO-07` is completely isolated from `RD-DEMO-06` (`COMMITTED` on `SKU-DEMO-06`), `RD-DEMO-01`..`RD-DEMO-05`, and `PO-7842` (`WH-BLR-01__SKU-001`).

---

## 2. Local Startup & Scenario Selection

Start both local servers in two separate PowerShell terminals inside `C:\Program Files\BlackMatter\HellRaiser\resolvedock\`:

```powershell
# Terminal 1 — FastAPI Backend
cd "C:\Program Files\BlackMatter\HellRaiser\resolvedock\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
# Terminal 2 — Next.js Frontend
cd "C:\Program Files\BlackMatter\HellRaiser\resolvedock\frontend"
npm run start
```

>(Or `npm run dev` if testing uncommitted dev build; use `npm run build; npm run start` for crisp recording speed.)

### Selecting `RD-DEMO-07`
1. Open Chrome/Edge (`100%` zoom) -> go to `http://localhost:3000/login`.
2. Sign in with `operator@resolvedock.demo` and the operator password (never stored in files).
3. On `/receiving`, open the dropdown **`Demo Scenario / PO`** and select **`[RD-DEMO-07] Noisy-Dock Voice Receiving — Industrial Strapping Coils (96 cartons · 1 case)`**.
4. Verify the header reads: `PO #RD-DEMO-07`, `CASE-RD-DEMO-07`, `v1`, `OPEN`, `PO Ordered: 96 cartons`, `ASN Declared: 94 cartons`.
5. Click **`Start Voice Session`** and allow microphone access (`WS: connected`, `Mic: granted`, `Audio: streaming (<chunks>)`).

---

## 3. Repeatable 3-Level Background Noise Test Protocol

Use an **external device or speaker** (phone, tablet, or Bluetooth speaker) placed ~`1–1.5 m` from your laptop/headset mic playing a real YouTube industrial warehouse ambience track (forklift beeps, pallet jacks, metal clatter, dock ambient hum). **Do not use typed text turns or manual forms during Test A/B/C noise evaluation.**

### Reference Natural Hinglish Utterances (Do Not Read Robotically)
1. **Utterance 1 (initial wrong count):**  
   *"Is PO ke against 93 cartons receive hue hain."*
2. **Utterance 2 (interruption / mid-sentence correction + damage):** *(Pause ~1–2s after speaking or barge in once Gemini starts replying)*  
   *"Ek second, ruko! Maine galat count kiya. Actually 92 cartons hain, aur ek carton damaged hai."*
3. **Utterance 3 (explicit confirmation after Gemini read-back):**  
   *"Haan, 92 physical cartons aur 1 damaged carton. Please submit kar do."*

---

### Test A — Quiet Baseline (No External Noise)
- **Setup:** Quiet room; YouTube warehouse noise OFF; hands-free mode (`Push-to-talk` unchecked).
- **Check:**
  1. `Audio: streaming (<chunks>)` counter increments live.
  2. Utterance 1 -> pause -> Utterance 2 triggers Hinglish correction (`93` discarded -> `92` physical, `1` damaged) without pre-confirmation save.
  3. Test **operator interruption (barge-in):** speak Utterance 2 while `ResolveDock speaking...` is active -> confirm card flips to `Agent interrupted` and playback audio cuts off cleanly.
  4. Confirm with Utterance 3 -> backend persists observation (`92` physical, `1` damaged, `91` good).
- **Repetitions:** Run 2–3 spoken cycles (only confirm/save on clean complete trial, or stop session before final confirm when testing speech recognition alone so `CASE-RD-DEMO-07` stays clean until the recording take).

### Test B — Moderate Industrial Warehouse Noise (~Realistic Dock Ambience)
- **Setup:** Play YouTube warehouse ambience at moderate speaker volume (`~40–50%` external device volume). Keep laptop/mic at normal operator speaking distance (`~30–50 cm`).
- **Sub-pass B1 (Hands-Free VAD):** Speak Utterance 1 -> pause -> Utterance 2 -> check if background noise falsely triggers `Agent interrupted` before operator speaks or confuses `93` vs `92`.
- **Sub-pass B2 (Push-to-Talk Comparison, if needed):** Enable **`Push-to-talk (noisy dock mode)`**, hold **`Hold to Speak (Push-to-Talk)`**, verify badge switches cleanly between `Audio: PTT gated (<chunks>)` and `Audio: streaming (<chunks>)`, speak, release.
- **Pass Criteria:** Gemini accurately reads back `92 physical, 1 damaged` (or asks for clarification instead of guessing), and persists `92 / 1 / 91` only after Utterance 3 confirmation.

### Test C — High Industrial Warehouse Noise (Stress Ceiling Test)
- **Setup:** Increase external speaker volume noticeably (`~75–85%` external speaker volume with sharp forklift/pallet impacts).
- **Execution:** Repeat Utterance 1 -> Utterance 2 -> Utterance 3 first in hands-free mode, then (if hands-free VAD false-triggers or drops words) with **`Push-to-talk (noisy dock mode)`**.
- **Strict Honesty Rule:** If Gemini mis-hears a digit, drops transcription, loops waiting due to ambient VAD (`START_OF_ACTIVITY_INTERRUPTS` falsely interrupted by loud clatter), or fails to extract `92` / `1`, **record the exact failure mode**. Do **not** type a text turn to mask a failed audio trial during noise benchmarking.

---

## 4. Photo Evidence, Supervisor Review & Inventory Commit

1. In `/receiving`, upload **`docs/sample-evidence/rd_demo_07_damaged_carton_sample.png`** with caption `1 crushed corner carton from Bay 7` -> confirm green private GCS confirmation + `SHA-256` digest.
2. Verify `/receiving` shows `PO Ordered: 96`, `ASN Declared: 94`, `Physical: 92`, `Damaged: 1`, `Good: 91`, `PO vs ASN: 2`, `ASN vs Physical: 2`, status `PENDING_REVIEW`.
3. In a **second Incognito browser window**, log in as `supervisor@resolvedock.demo`.
4. Select `CASE-RD-DEMO-07` -> inspect all 3 discrepancy cards (`PO vs ASN = 2`, `ASN vs Physical = 2`, `Damaged = 1`), inspect the voice transcript in Observation History, and inspect the private GCS photo in Section C.
5. Click **`Approve Receiving Exception (v2)`** -> **`Confirm APPROVED`** -> **`Commit Inventory Transaction`** -> **`Execute Inventory Commit`**.
6. Verify top live balance for `WH-DEMO-01 / SKU-DEMO-07` updates to **`AVAILABLE: 91, QUALITY_HOLD: 1, MISSING: 0`**, and verify chronological audit events in `/cases`.

---

## 5. Trial Recording Log Sheet

| Condition | Mode (Hands-Free / PTT) | Mic & `Audio:` Streaming OK? | Hinglish `93 -> 92` + `1 damaged` Understood? | Barge-In Triggered Cleanly? | Gemini Asked Clarify vs Guessed? | Saved Count (`Physical / Damaged`) | Exact Notes / Failures |
|---|---|---|---|---|---|---|---|
| **Test A (Quiet)** — Trial 1 | | | | | | | |
| **Test A (Quiet)** — Trial 2 | | | | | | | |
| **Test B (Moderate Noise)** — Hands-Free | | | | | | | |
| **Test B (Moderate Noise)** — PTT | | | | | | | |
| **Test C (High Noise)** — Hands-Free | | | | | | | |
| **Test C (High Noise)** — PTT | | | | | | | |

---

## 6. Known Technical Limitations of the Current Audio Pipeline

1. **Browser `ScriptProcessorNode` & Default WebRTC DSP Only:** `frontend/src/hooks/useAudioCapture.ts` relies on browser `getUserMedia` flags (`echoCancellation: true`, `noiseSuppression: true`, `autoGainControl: true`) and a fixed `rms > 0.015` threshold for the `Operator speaking...` UI indicator. There is no custom client-side VAD, bandpass filter, neural denoiser, or calibrated decibel meter.
2. **Gemini Automatic VAD Sensitivity:** Under high transient speaker noise (loud forklift clanks), server-side `START_OF_ACTIVITY_INTERRUPTS` may occasionally interpret background spikes as operator speech during Gemini playback in hands-free mode; **Push-to-talk (noisy dock mode)** gates outbound audio frames until held down.
3. **Diagnostic Scope:** The `Audio: streaming (<chunks>)` badge proves real PCM16 frames left the browser over an authenticated ready WebSocket, not ambient SPL/dB measurement.
