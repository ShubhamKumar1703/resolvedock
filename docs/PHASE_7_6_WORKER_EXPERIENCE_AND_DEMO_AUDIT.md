# ResolveDock — Phase 7.6: Worker Experience, Responsive UI & Demo Journey Audit

**Audit Date:** 2026-11-30  
**Target Workspace:** `C:\Program Files\BlackMatter\HellRaiser\resolvedock\`  
**Mode:** Strictly Inspection & Recommendation Only (zero code edits, zero data/credential/cloud mutations)  
**Reference Documents Inspected:**  
- `docs/DASHBOARD_UI_UX_AND_JOURNEY_AUDIT.md`  
- `docs/PHASE_7_5_DASHBOARD_POLISH_REPORT.md`

---

## 1. Executive Verdict

**POC & Architecture Verdict:** **Suitable for the Build with Google Gemini Hackathon POC**, **BEST demonstrated Desktop-First (Option A)**.

The Phase 7.5 P1 polish resolved desktop header overflow across `1024px`, `1280px`, and `1440px`, fixed role-aware login routing and nav visibility, cleared prefilled `"116"` / `"2"` manual input defaults on fresh cases, and prevented `CaseReviewPanel` from wiping approval confirmation banners.

However, this deep Phase 7.6 inspection uncovered **1 subtle workflow bug (`useGeminiLive` + pending photo state not resetting on case switch)**, **1 remaining demo-answer text leak**, and **clear layout/ergonomic limits on mobile & mid-session voice access**:

1. **Desktop-First Demo Required (`1280x800` / `1440x900`):** Mobile renders cleanly without horizontal overflow, **but** mobile is unsuitable for a primary live hackathon stage demo due to a 4-row (`156.76px`) stacked navbar, `27.99px` sub-44px nav pills, Workspace cards pushed below `y = 883px`, `Start Voice Session` pushed near/below the initial fold on `/receiving`, an 8-column horizontally scrolling supervisor queue table, and **HTTPS requirements for physical mobile `getUserMedia()` microphone access** over LAN.
2. **State Isolation Bug When Creating/Switching Cases (`P1`):** Creating or selecting another case on `/receiving` clears manual quantity inputs properly (`L82-91, 208-210`), **but does NOT stop an active `useGeminiLive` WebSocket, clear `transcripts`/`liveError` (`useGeminiLive.ts:35, 118-237`), or clear `selectedFile`/`localPreviewUrl`/`photoCaption`/`photoSuccess` (`receiving/page.tsx:65-70, 205-226`)**.
3. **Voice Control Placement (`P1`):** Keeping **Start / Stop Voice Session** accessible in a sticky bottom bar (with a slim live `WS` / `Mic` / speaking status strip) improves worker ergonomics during photo upload and reconciliation inspection **only if implemented as a streaming session toggle** rather than disguised as press-and-hold Push-to-Talk.
4. **Demo Answer Still Shown in Empty Transcript Hint (`P1`):** Before the worker speaks, the empty-transcript prompt (`receiving/page.tsx:602`) displays `"PO 7842 ke against 117 cartons aaye hain... ek second ruko, actual 116 hain aur 2 damaged hain."` — literally giving away the demo numbers (`117`, `116`, `2`).

**Live Firestore Snapshot Observed (Read-Only):**  
- `purchase_orders`: `[('PO-7842', 120)]`  
- `receiving_cases`: `[('CASE-PO-7842-c8dbdda8', 'OPEN', 1)]` (existing rehearsal case; left untouched)  
- `inventory_balances/WH-BLR-01__SKU-001`: `available_qty: 0`, `quality_hold_qty: 0`, `missing_qty: 0`, `last_commit_receipt_id: None`

---

## 2. Desktop vs. Mobile Recommendation (5-Viewport Analysis)

### 2.1 Measured Responsive Behaviour Across Target Viewports
*(Desktop `1440x900`, `1280x800`, `1024x768` and Mobile `390x844`, `375x812` inspected via live Playwright/browser against the current Phase 7.5 build + JSX/CSS code inspection of `/receiving` and `/supervisor`.)*

| Metric / Criterion | Desktop `1440x900` | Desktop `1280x800` | Compact Desktop `1024x768` | Mobile `390x844` | Mobile `375x812` |
|---|---|---|---|---|---|
| **Header Height & Rows (`AppShell.tsx`)** | `64.8px`, 1 row (`phase_7_5_overview_1280` behavior) | `64.8px`, 1 row ([screenshot](./audit-screenshots/phase_7_5_overview_1280.png)) | `64.8px`, 1 row ([screenshot](./audit-screenshots/phase_7_5_overview_1024.png)) | **`156.76px`, 4 stacked rows** ([screenshot](./audit-screenshots/phase_7_6_overview_390.png)) | **`156.76px`, 4 stacked rows** ([screenshot](./audit-screenshots/phase_7_6_overview_375.png)) |
| **Horizontal Overflow** | None (`Sign In` right edge `1336 <= 1440`) | None (`0..1280`) | None (`Sign In` right `984.8 <= 1008.8` on `/`) | None (`maxRight <= 375.2` on `/`) | None (`maxRight <= 344` on `/`) |
| **First Workspace Card (`y` start)** | Above fold (`< 900px`) | Above fold (`< 800px`) | Near bottom of fold (`< 768px` scroll) | **`y = 883.14px` (below `844px` fold!)** | **`y = 883.14px` (below `812px` fold!)** |
| **Nav Pill Touch Target Height** | `36px` | `36px` | `27.99px` (mouse ok) | **`27.99px` (below 44px touch min)** | **`27.99px` (below 44px touch min)** |
| **Worker Receiving (`/receiving`, JSX analysis)** | Clean 2-col (`lg:col-span-7` Voice + `lg:col-span-5` Obs/Photo/Manual) side-by-side (`L437-936`) | Clean 2-col side-by-side; voice controls + transcript + reconciliation visible together | Clean 2-col (`lg` = `>=1024px`)! Slightly tighter cards | Collapses to single column; 4-row header (`~157px`) + 5-tile PO header (`grid-cols-2`, `L397`) pushes voice panel to **`~560–600px`**, photo upload below `~1150px` | Single column; **1600px+ total vertical scroll**, voice control scrolls offscreen during photo upload |
| **Supervisor Review (`/supervisor`, JSX analysis)** | Full 4 KPI cards (`grid-cols-4`), 8-col queue table without table scroll, wide comparison cards | Same; queue + Case Review Panel cohesive | `lg:grid-cols-4` KPIs fit; 8-col queue table tight but legible | KPI cards `2x2`; **8-col queue table requires horizontal scroll (`overflow-x-auto`, `supervisor/page.tsx:247`)**; 5-tile Source Comparison wraps `2+2+1` | Same + heavy vertical scrolling (~2500px+) between queue rows and Commit section |
| **Voice & Photo Reachability** | Voice button + upload + submit reachable in one viewport scroll | Very comfortable; keyboard + live voice + photo seamless | Usable; `hidden xl:block` keeps header 1 row | Requires scrolling past `~560px` header+PO before seeing `Start Voice Session`, then scrolling down ~600px+ for Photo, then back up for Voice/Reconciliation | Even tighter; `Re-check` button already wraps inside `BackendStatusCard` |

### 2.2 Technical Mobile Constraints Found in Code
1. **Browser `getUserMedia` Secure Context Restriction (`useAudioCapture.ts:108-118`):** Mobile browsers (Android Chrome, iOS Safari) strictly block `navigator.mediaDevices.getUserMedia()` on non-HTTPS LAN origins (e.g., `http://192.168.1.104:3000`). Only `localhost` on the same machine—or an HTTPS deployment—works cleanly without origin flags.
2. **AudioContext Sample Rate & Deprecated Processor (`useAudioCapture.ts:133, 180`):** Capture relies on `ctx.createScriptProcessor(2048, 1, 1)` and playback initializes `new AudioContext({ sampleRate: 24000 })`. On physical iOS Safari devices, custom-sample-rate `AudioContext` + `ScriptProcessorNode` frequently stalls or requires strict user-gesture unlock per context.
3. **Layout Density & Sticky Ergonomics Missing (`AppShell.tsx:36-112`, `receiving/page.tsx:350-430`):** While nothing breaks horizontally on `390x844` or `375x812`, a responsive stack is **not mobile-first ergonomics**: 4 header rows + 5 dark metadata tiles + 64-line transcript box + Reconciliation card + Photo card + Manual fallback require excessive back-and-forth vertical scrolling.

### 2.3 Recommendation: **Option A — Desktop-First Demonstration**

| Option | Verdict | Rationale |
|---|---|---|
| **A. Desktop-First Demonstration (`1280x800` or `1440x900`)** | **RECOMMENDED** | Both worker (`/receiving` side-by-side `7:5` columns) and supervisor (`/supervisor` 4-KPI + 8-col queue + 3-col comparison) were architected for desktop. `localhost` bypasses HTTPS mic blocking on desktop Chrome/Edge, two browser windows (Normal = Operator, Incognito = Supervisor) switch cleanly with zero network risk, and every Phase 7.5 header fix keeps `Sign Out` visible on one crisp `64.8px` row. |
| **B. Mobile-First Demonstration** | **NOT Recommended** | High failure risk on demo day: 4-row stacked header (`157px`), excessive scroll between voice and photo panels, tiny `28px` nav tap targets, horizontally scrolling supervisor table, and HTTPS mic permission hurdles. |
| **C. Desktop Supervisor + Mobile Worker Hybrid** | **Conditional Future Option Only** | Requires deploying frontend + backend behind HTTPS (`wss://`), testing iOS/Android `AudioContext(24000)` + `ScriptProcessorNode` live, compacting the mobile header (collapsible menu or single action bar), and adding a sticky bottom voice control. Too risky without a dedicated mobile pass before hackathon judging. |

---

## 3. Worker Voice Interaction Placement & Sticky Bottom Bar Evaluation

### 3.1 Current Voice Control Audit (`receiving/page.tsx`, `useGeminiLive.ts`, `useAudioCapture.ts`)

- **Where `Start Voice Session` currently sits (`receiving/page.tsx:467-519`):**
  - Inside the left column (`lg:col-span-7`) white card `"Gemini Live Hinglish Voice Session"`, positioned directly below the `AppShell` header (`64.8px` desktop / `156.76px` mobile) and the dark PO/ASN header block (`PO #7842` + 5 metric tiles, `L350-429`).
- **Scrolling required:**
  - **Desktop (`1280x800`):** Appears around `y ≈ 330–360px` — visible immediately above the fold when a case is active. However, if the user scrolls down to inspect Observation History or Upload Photo Evidence / Manual Fallback (especially at `1024x768`), the `Start/Stop Voice Session` button scrolls off the top.
  - **Mobile (`390x844`):** Appears around `y ≈ 560–600px`. Once scrolled down to Photo Upload (`#localPreviewUrl`, `Upload Evidence Photo`) or Manual Fallback, **all voice controls and speaking badges leave the viewport completely**.
- **Where status states appear (`receiving/page.tsx:449-464, 550-584`):**
  - **Connection & Mic badges (`L450-463`):** `WS: disconnected | connecting | connected | error` and `Mic: idle | requesting | granted | denied | unsupported`.
  - **Listening / Speaking indicators (`L550-584`):** Two side-by-side status pills inside the voice card:
    - `"Operator speaking..."` (RMS > `0.015`, `useAudioCapture.ts:146`) vs `"Operator mic idle"`
    - `"ResolveDock speaking..."` (`activeSourcesRef.current.size > 0`, `L200`) vs `"Agent audio idle"`
  - **Processing / Thinking state:** **Not explicitly represented** in UI (deferred P2 item). Between end of operator speech (or `sendTextTurn`) and first `audio`/`transcript` frame, both indicators show `"idle"`.
  - **How user stops session (`L490-498`, `useGeminiLive.ts:98-116`):** Clicks red **`Stop Voice Session`** button (replaces `Start Voice Session` when `connectionState === "connected"`). Sends `{ type: "stop" }`, stops mic capture & audio playback, closes WebSocket, sets `"disconnected"`.
  - **What happens after WebSocket disconnect (`useGeminiLive.ts:226-236`):**
    - `readyRef.current = false`, `audio.stopCapture()` runs (note: **`audio.stopPlayback()` is NOT called in `ws.onclose`**, only on explicit `stopSession()` or `interrupted`).
    - If `ev.code` is `4401`/`4403`, sets `liveError` + `connectionState = "error"`. For any other unexpected close where state wasn't already `"error"`, it falls back silently to `"disconnected"` (`L234`), showing `"Start Voice Session"` again (while **`Reconnect` button at `L500` only renders when `connectionState === "error"`**).
  - **How user confirms the observation:** Gemini reads back `physical_qty` and `damaged_qty`; user confirms aloud (or via typed turn); Gemini calls `submit_receiving_observation` -> backend emits `observation_saved` (`useGeminiLive.ts:197-205`) -> UI triggers `refreshCase` + updates `Persisted Observation & Reconciliation`.
  - **How mic permission is communicated (`L461-463`, `useGeminiLive.ts:171-177`):** `Mic: denied | unsupported | granted` pill at top-right of voice panel + `"Voice Session Notice"` / system transcript message telling operator they can type or use the manual form.

### 3.2 Evaluation of Proposed Bottom-Positioned `Start/Stop Voice Session` Control

| Question | Audit Assessment |
|---|---|
| **Streaming Audio vs. Press-and-Hold Push-to-Talk (CRITICAL Distinction)** | `useAudioCapture.ts` + `useGeminiLive.ts` implement a **continuous bidirectional audio stream** over `/api/v1/live/ws` (16kHz PCM16 frames emitted continuously via `onaudioprocess` + server-side VAD/barge-in handling `interrupted`). Moving a button to the bottom does **not** make it press-and-hold PTT—nor should it pretend to be one. In streaming mode, a single **Start / Stop Voice Session** toggle starts and sustains the hands-free dock conversation so the worker does not have to keep a thumb pinned while counting cartons or snapping a damage photo! *(Existing optional `"Push-to-talk (noisy dock mode)"` checkbox at `L511-518` can stay as an advanced secondary toggle.)* |
| **Is a Sticky Bottom Start/Stop Control Appropriate Without Changing Audio Architecture?** | **Yes — recommended as a P1 usability improvement** if/when another polish phase is approved. It binds directly to `live.startSession` / `live.stopSession` and existing `live.connectionState`, `live.isOperatorSpeaking`, `live.isAgentSpeaking`, `live.permissionState`—requiring **zero changes** to `useGeminiLive.ts`, `useAudioCapture.ts`, WebSocket frames, or backend. |
| **Layout Constraints to Respect** | 1. Render the sticky bottom bar **only when `activeCase !== null && activeCase.status !== "COMMITTED"`**.<br>2. Add `pb-24` bottom padding on the `/receiving` root container (`L341`) so the bar never covers `AppShell`'s `<footer>` (`AppShell.tsx:119`) or the `Confirm & Submit Observation` button (`L923`).<br>3. Include compact live `WS` / `Mic` / speaking pill + single **Start Voice Session** / **Stop Voice Session** action button (min `44px` height on mobile) + secondary `Hold to Speak` pill only if `pushToTalk === true`.<br>4. Note: keeping a compact copy in a fixed bottom bar avoids duplicating conflicting states because both read the exact same `live` hook state. |

---

## 4. New Receiving Case & Prefilled Data Audit

### 4.1 Complete 9-Step Data & State Trace

| Step | Action | Source & UI Behaviour (`receiving/page.tsx`, `useGeminiLive.ts`) |
|---|---|---|
| 1 | Worker opens `/receiving` | Calls `fetchPurchaseOrder("PO-7842")` + `listReceivingCases()`. Auto-selects first non-`COMMITTED` case if one exists (`L128-132`); **if none exist**, renders `"Click New Receiving Case above..."` (`L432`). |
| 2 | Worker clicks `New Receiving Case` | Calls `createReceivingCase("PO-7842", ..., poData.supplier_asn.asn_id)` -> backend snapshots PO & ASN (`ledger.py:121-167`), sets `status="OPEN"`, `case_version=1`, `latest_physical_qty=null`, `latest_damaged_qty=null`. |
| 3 | PO-7842 & ASN-7842 displayed | PO (`120` ordered) & ASN (`118` declared) load automatically from `poData` (`L356-409`). **Warning:** JSX fallbacks at `L401, L407` have `?? 120` and `?? 118` if `poData` were missing. |
| 4 | Worker clicks `Start Voice Session` | Opens WS `/api/v1/live/ws`, authenticates first frame, opens `gemini-3.8-live` session (`session_ready`), starts 16kHz mic capture. **BUG FOUND:** If a previous case had a transcript or open WS, `useGeminiLive` does **not** reset on `caseId` change! |
| 5 | Worker speaks `117` | Streamed as 16kHz PCM audio -> Gemini emits `transcript` (`speaker: "operator"`) + spoken response. Nothing saved to DB yet. |
| 6 | Worker corrects to `116` | Gemini tracks updated physical quantity `116` per `build_system_instruction` (`gemini_live.py:45-46`). Still in memory only (no premature DB save). |
| 7 | Worker reports `2` damaged & confirms | Gemini reads back `116 physical, 2 damaged`, waits for confirmation (`L50-51`), then calls `submit_receiving_observation` -> backend creates Observation `#1`, bumps `case_version` to `v2`, calculates reconciliation (`good_qty: 114`), emits `observation_saved` -> UI calls `refreshCase` & syncs `manualPhysical="116"`, `manualDamaged="2"` (`L82-91`). |
| 8 | Worker uploads damage photo | Selects local file -> sees local-only preview -> clicks `Upload Evidence Photo` -> private GCS upload + SHA-256 + `notifyEvidenceAttached(evidence_id)` if WS open. **BUG FOUND:** `selectedFile` / `localPreviewUrl` / `photoCaption` / `photoSuccess` are **not cleared** when switching cases! |
| 9 | Manual submission (alternative or correction) | Worker types counts into empty inputs (for fresh case) -> clicks `Confirm & Submit Observation (vX)` -> posts `source: "MANUAL_UI"` + `expected_case_version` -> updates reconciliation cleanly. |

### 4.2 Data Provenance Classification Table

| Displayed Field / Value | Screen / Location | Exact Classification | Code Basis |
|---|---|---|---|
| `PO-7842`, `SKU-001`, `120 cartons`, Supplier, `ASN-7842`, `118 cartons`, Challan, Carrier | `/receiving` header, `/supervisor` Comparison | **Seeded source data** retrieved via **Retrieved backend data** (`GET /api/v1/purchase-orders/PO-7842` & `case.po_snapshot` / `asn_snapshot`) | `receiving/page.tsx:121, 357-409`; `ledger.py:122-140` |
| `?? "7842"`, `?? "WH-BLR-01"`, `?? 120`, `?? 118` fallbacks in JSX | `/receiving` (`L357, 360, 401, 407`) | **Frontend default / hard-coded value** (fallback only if `poData` fails to load) | `receiving/page.tsx:39, 357-408` |
| `case_id`, `case_version (v1/v2)`, `status (OPEN/PENDING_REVIEW)` | `/receiving` header & `/supervisor` queue | **Retrieved backend data** (Firestore `receiving_cases`) | `ledger.py:153-174` |
| Transcript bubbles (`operator` & `agent`), tool parameters before save | `/receiving` live transcript feed | **Gemini-generated interpretation** (streamed over WS until confirmed) | `useGeminiLive.ts:192-194`; `gemini_live.py:39-51` |
| `Physical Cartons`, `Damaged Cartons`, `notes` typed in Manual form; photo file & `photoCaption` | `/receiving` manual form & upload box | **Worker-entered data** (starts empty `""` on new case) | `receiving/page.tsx:57-59, 65-67, 886-921` |
| Empty-transcript hint example (`"117 ... actual 116 hain aur 2 damaged hain"`) & Supervisor note `placeholder` (`"Verified 116 ... 2 damaged"`) | `receiving/page.tsx:602`, `CaseReviewPanel.tsx:563` | **Frontend default / hard-coded value (DEMO-ANSWER LEAK)** | `receiving/page.tsx:600-603`, `CaseReviewPanel.tsx:563` |
| `Good (114)`, `PO vs ASN Variance (2)`, `ASN vs Physical Discrepancy (2)`, `Proposed Missing (0)`, `AVAILABLE (+114)`, `QUALITY_HOLD (+2)` | `/receiving` Reconciliation & `/supervisor` Comparison | **Backend-calculated value** (deterministic policy engine; never calculated by Gemini or hardcoded by frontend) | `ledger.py` / `policy_engine.py` rendered at `receiving/page.tsx:669-705` |
| `evidence_id`, `size_bytes`, `sha256`, `approval_id`, `commit_receipt_id`, `Live Warehouse Balance` | Evidence cards, Approval receipt, Balance bar | **Backend-calculated / Backend-persisted retrieved data** | `evidence_storage.py`, `CaseReviewPanel.tsx:501-544`, `supervisor/page.tsx:163-183` |

### 4.3 Specific Verification Questions (Yes / No + Evidence)

| Verification Question | Result | Evidence / Details |
|---|---|---|
| Are PO & ASN info automatically retrieved? | **YES** | `useEffect` on mount fetches `/api/v1/purchase-orders/PO-7842` (`receiving/page.tsx:121`). |
| Are ordered (`120`) and ASN (`118`) quantities displayed accurately? | **YES** | Shown in dark header tiles (`L398-409`) and Supervisor Source Document Comparison (`CaseReviewPanel.tsx:265-275`). |
| Does manual Physical quantity start empty (`""`) on a new case? | **YES** | `useState("")` (`L57`), and `refreshCase()` sets `""` when `latest_physical_qty === null` (`L82-86`). **Note:** after a *voice* observation saves, `refreshCase` fills `116` so the operator sees current persisted values. |
| Does manual Damaged quantity start empty (`""`) on a new case? | **YES** | `useState("")` (`L58`), synced cleanly by `refreshCase()` (`L87-91`). |
| Can a new case accidentally inherit a previous case's **quantities**? | **NO** | Fixed in Phase 7.5: `refreshCase` & `load` assign `""` whenever `latest_*_qty === null` (`L82-91, 134-144`). |
| Does the **transcript / conversation** start clean on a new/switched case? | **NO (BUG FOUND)** | `useGeminiLive.ts:35, 118-237` does **not** reset `transcripts`, `liveError`, `activeModel`, or call `stopSession()` when `caseId` changes! If Case 1 had a transcript or live WS, creating/selecting Case 2 inherits Case 1's transcript and keeps WS pointed at Case 1! |
| Can a **photograph** from another case accidentally remain visible? | **PARTIAL (BUG ON UNUPLOADED PREVIEW)** | Saved GCS photos (`activeCaseDetail?.evidence`) are strictly per-case and do NOT leak. **However**, `selectedFile`, `localPreviewUrl`, `photoCaption`, `photoError`, and `photoSuccess` (`L65-70`) are **NOT cleared** in `handleCreateCase()` (`L205-226`) or case dropdown `onChange` (`L371-375`)! A pending local preview or `"Uploaded to private GCS..."` banner from Case 1 stays visible on Case 2. |
| Is the worker shown the expected demo answer before reporting it? | **YES (EXACT NUMBERS LEAKED IN PROMPT)** | `receiving/page.tsx:602` shows the sample Hinglish line containing exact demo counts **`117`**, **`116`**, and **`2 damaged`** whenever the transcript is empty! Also `CaseReviewPanel.tsx:563` placeholder mentions `116` and `2`. |

---

## 5. Worker Journey Usability Assessment (10 Steps)

| Step | Current Friction / Clarity Assessment | Verdict |
|---|---|---|
| **1. Login (`/login`)** | Clean Email/Password form; post-Phase-7.5 routes `OPERATOR` straight to `/receiving` and hides `Supervisor Review` in navbar. | **Good** |
| **2. Receiving Workspace Arrival (`/receiving`)** | Shows PO-7842 + ASN-7842 context clearly. If a previous rehearsal left an open case, it auto-selects it cleanly (`L128-132`). | **Good** |
| **3. New-Case Initiation** | `New Receiving Case` button (`L385-393`) is obvious in the dark header, **except** switching from an earlier case leaks old `useGeminiLive` transcripts (`useGeminiLive.ts`) and unuploaded local photo preview/success banner (`receiving/page.tsx`). | **Needs P1 Fix** |
| **4. Purchase-Order Context** | `PO Ordered: 120` and `ASN Declared: 118` are clear reference cards (`L398-409`). Hardcoded fallback `?? 120` / `?? 118` (`L401, 407`) should avoid masking API failures cleanly (`"—"`). | **Minor P2** |
| **5. Voice Session Start/Stop** | Above the fold on desktop, **560–600px down on mobile**; scrolls away while using Photo Upload or Manual Fallback. | **Needs P1 Sticky Bar** |
| **6. Conversation & Correction** | Streaming Hinglish + read-back + transcript bubbles (`operator`/`agent`/`system`) work intuitively; missing `"Processing / Thinking"` pill causes slight uncertainty during multi-second LLM latency. | **Good (P2 indicator deferred)** |
| **7. Observation Confirmation** | Worker confirms aloud, Gemini saves via tool, right panel updates immediately. Clear distinction between spoken confirmation and saved DB record. | **Good** |
| **8. Photo Upload** | `"Local preview only — NOT uploaded to GCS yet"` amber warning (`L783`) is super clear! Minor gap: after uploading, there is no `<10 MB / JPEG, PNG, WebP>` hint (`P2`), and gallery shows less metadata than supervisor view. | **Good** |
| **9. Manual Submission** | Empty fields with clear placeholders on fresh case (`L886-914`), explicit `Confirm & Submit Observation (vX)` button (`L923-932`), version-guarded. | **Good** |
| **10. Final Status Clarity** | `"Pending supervisor review"` feedback + case `STATUS` badge (`PENDING_REVIEW`) + `"Not yet committed; requires supervisor approval"` (`L704`) clearly communicate handoff to Supervisor. | **Good** |

---

## 6. Supervisor Journey Usability Assessment (11 Steps)

**Key Finding:** **YES — the supervisor can complete the entire workflow (discover -> review -> approve -> commit -> verify live balance) on one single `/supervisor` screen** without hunting across unrelated screens, with an optional link to `/cases?caseId=...` for full audit inspection.

| Step | Assessment | Evidence (`supervisor/page.tsx`, `CaseReviewPanel.tsx`) |
|---|---|---|
| **1. Login & Landing** | Direct `/login` routes `SUPERVISOR -> /supervisor` via backend `/api/v1/auth/me`. `Sign Out` and email badge stay visible in desktop header. | `login/page.tsx`, `AppShell.tsx` |
| **2. Pending Case Discovery** | Sorted deterministically (`PENDING_REVIEW` first, `supervisor/page.tsx:27-33`); amber `Pending Supervisor Review` KPI card stands out immediately (`L205-210`). | `supervisor/page.tsx:27-33, 205-210` |
| **3. Case Opening** | Single click on any queue row loads `CaseDetailResponse` right underneath the queue (`L268, 316-321`). | `supervisor/page.tsx:266-321` |
| **4. PO/ASN/Physical Comparison** | 5-tile strip (`Ordered`, `Declared`, `Physical`, `Damaged`, `Good`) + 3 separate discrepancy cards (`PO vs ASN`, `ASN vs Physical`, `Damage`) make variances effortless to grasp at a glance. | `CaseReviewPanel.tsx:260-334` |
| **5. Observation History** | Chronological append-only cards show `sequence_number`, `vX`, `VOICE_GEMINI`/`MANUAL_UI`, `CORRECTION` tag, transcript quote, actor UID, and linked `evidence_ids`. | `CaseReviewPanel.tsx:339-425` |
| **6. Photo Evidence** | `<EvidenceGallery />` fetches private GCS images via Bearer token and displays SHA-256, bytes, caption, uploader UID, and timestamp. | `EvidenceGallery.tsx:1-154` |
| **7–8. Approval & Version-Bound Feedback** | Two-step confirmation box explicitly states `bound to case_version vX`. Phase 7.5 fix ensures the green `Recorded APPROVED...` banner stays visible across refresh (`L66-92`). Minor P1 note: supervisor input `placeholder` (`L563`) references `"116 physical cartons and 2 damaged"`. | `CaseReviewPanel.tsx:66-92, 549-626` |
| **9–10. Inventory Commit & Receipt** | Clear `"Approved for Commit"` box displays deterministic `idempotency_key`; 2-step `Commit Inventory Transaction` -> `Execute Inventory Commit` renders `COMMIT SUCCESSFUL` with receipt ID, deltas, `balance_before -> balance_after`, and refreshes the top live balance bar (`WH-BLR-01 / SKU-001`). | `CaseReviewPanel.tsx:126-190, 487-546, 629-687` |
| **11. Audit Timeline** | Compact preview sits directly at the bottom of `CaseReviewPanel` (`L729-762`) with one-click `"Open in Cases & Audit view →"` to `/cases?caseId=...`. | `CaseReviewPanel.tsx:729-762`, `cases/page.tsx` |

---

## 7. Complete Executable Hackathon Demo Rehearsal Plan

**Recommended Setup:** Desktop Chrome/Edge (`1280x800` or `1440x900`), **Window 1 (Normal)** for Worker, **Window 2 (Incognito)** for Supervisor, headset/mic allowed on `http://localhost:3000`, clean baseline DB (`Cases: []`, balances `0/0/0`), sample crushed-carton image `< 10 MB` on Desktop.

### PART A — Worker Journey (Window 1 — Live Desktop)

| Step | Screen / Page | User Action | Mode | What Audience Should See | Expected System Response | Prep Required |
|---|---|---|---|---|---|---|
| **A1** | `/` (Overview) | Open `http://localhost:3000` | **Click / Narrate** | `RESOLVEDOCK · LIVE OPERATIONS` banner + green `Online · ResolveDock API v0.1.0` | Backend health `200 OK` | Start backend & frontend terminals |
| **A2** | `/login` | Enter `operator@resolvedock.demo` + password, click `Sign In` | **Type / Copy-Paste** (email ok to copy-paste) | Auto-redirect to `/receiving`; **`Supervisor Review` hidden** in nav; `OPERATOR` badge + `Sign Out` visible | Firebase Auth + `/api/v1/auth/me` verifies `OPERATOR` role | Known demo password; clear any old rehearsal case if starting fresh |
| **A3** | `/receiving` Header | Point to `PO Ordered: 120`, `ASN Declared: 118`; click **`New Receiving Case`** | **Click** | New `CASE-PO-7842-...` created at `v1`, `STATUS: OPEN`; Manual Fallback inputs **completely blank** | `POST /api/v1/cases` freezes PO/ASN snapshots in Firestore | Ensure PO-7842 is seeded |
| **A4** | `/receiving` Voice Card | Click **`Start Voice Session`** | **Click** | `WS: connected`, `Mic: granted`, system message `"Connected to gemini-3.8-live..."` | WS `/api/v1/live/ws` authenticates & starts 16kHz PCM mic stream | Allow browser mic permission; wear headphones in noisy room |
| **A5** | `/receiving` Voice Card | Speak Hinglish initial count + mid-sentence correction + damage | **SPEAK LIVE (DO NOT COPY-PASTE)** | `Operator speaking...` lights up; transcript captures Hinglish; `ResolveDock speaking...` replies asking to confirm `116` physical & `2` damaged | Gemini Live processes streaming PCM16 audio & self-correction | Speak clearly: *"PO 7842 ke against 117 cartons aaye hain... ek second ruko, actual 116 hain, aur 2 damaged hain."* |
| **A6** | `/receiving` Evidence Card | Click `Choose File`, pick photo, optionally type caption, click **`Upload Evidence Photo`** | **Click / Copy-Paste** (caption ok to copy-paste) | `"Local preview only — NOT uploaded to GCS yet"` amber card -> green `"Uploaded to private GCS: EVD-... SHA-256 ..."` + thumbnail | `POST .../evidence` validates magic bytes, computes SHA-256, stores in private GCS, notifies live WS | Crushed-carton JPEG/PNG/WebP `< 10 MB` ready on Desktop |
| **A7** | `/receiving` Voice + Right Column | Say *"Haan, sahi hai, confirm. Save kar do."* | **SPEAK LIVE** | System message `"Backend persisted observation #1..."`; Case bumps to **`v2` (`PENDING_REVIEW`)**; Reconciliation shows `116 Physical`, `2 Damaged`, `114 Good`, `PO-ASN: 2`, `ASN-Phys: 2`, `Missing: 0` | Gemini calls `submit_receiving_observation`; deterministic backend saves Observation #1 & calculates split | Speak clearly; wait ~2s for tool round-trip |
| **A8** | `/receiving` Top Bar | Click **`Sign Out`** | **Click** | Clean redirect back to `/login` | Clears operator session | — |

### PART B — Supervisor Journey (Window 2 — Incognito Desktop)

| Step | Screen / Page | User Action | Mode | What Audience Should See | Expected System Response | Prep Required |
|---|---|---|---|---|---|---|
| **B1** | `/login` | Enter `supervisor@resolvedock.demo` + password, click `Sign In` | **Type / Copy-Paste** (safe) | Auto-redirect to `/supervisor`; `Supervisor Review` nav link + `SUPERVISOR` badge + `Sign Out` visible | Firebase Auth + `/api/v1/auth/me` verifies `SUPERVISOR` | Keep Window 2 in Incognito |
| **B2** | `/supervisor` | Point to **Live Warehouse Balance (`0 / 0 / 0`)**, click `CASE-PO-7842-...` (`PENDING_REVIEW`) | **Click** | 3-Source Comparison (`120 / 118 / 116 / 2 / 114`), 3 non-attributive discrepancy cards (`liability_determined: false`), Hinglish transcript history, private GCS photo gallery with SHA-256 | `listReceivingCases`, `fetchInventoryBalance`, `fetchCaseDetail`, authenticated `/evidence/.../content` blob load | — |
| **B3** | `/supervisor` (`CaseReviewPanel`) | Optionally type review note (safe to paste), click **`Approve Receiving Exception (v2)`** -> **`Confirm APPROVED`** | **Type / Click** | 2-step confirmation dialog (`bound to case_version v2`); after confirm, green **`Recorded APPROVED (APR-...) bound to case version v2`** banner **stays visible**, status -> `APPROVED` | `POST .../approvals` records version-bound `SupervisorApproval` | Note: if rehearsal leaves a `COMMITTED` case later, reset before final stage demo |
| **B4** | `/supervisor` (`CaseReviewPanel`) | Point to deterministic `Idempotency Key`, click **`Commit Inventory Transaction`** -> **`Execute Inventory Commit`** | **Click** | Green **`COMMIT SUCCESSFUL`** panel with `commit_receipt_id`, deltas (`+114 AVAIL / +2 HOLD / 0 MISSING`), `Balance Before -> After: (0/0) -> (114/2)` | Atomic Firestore transaction writes ledger movements, receipt, and balance | — |

### PART C — Final Inventory Outcome & Audit Verification (Window 2)

| Step | Screen / Page | User Action | Mode | What Audience Should See | Expected System Response | Prep Required |
|---|---|---|---|---|---|---|
| **C1** | `/supervisor` Header | Scroll to top dark banner | **Scroll / Point** | **Live Warehouse Balance (`WH-BLR-01 / SKU-001`)**: `AVAILABLE: 114 cartons`, `QUALITY_HOLD: 2 cartons`, `MISSING: 0 cartons`; `Committed Cases: 1` | Real-time Firestore balance projection matches commit | — |
| **C2** | `/cases` (Audit Trail) | Click **`Open in Cases & Audit view →`** (or `Cases & Audit` nav) | **Click** | Complete chronological audit timeline (`CASE_CREATED` -> `OBSERVATION_RECORDED` -> `EVIDENCE_ATTACHED` -> `APPROVAL_GRANTED` -> `INVENTORY_COMMITTED`), commit receipt, and private photo gallery | `fetchCaseDetail` loads immutable audit trail | — |

### Live vs. Copy-Paste Quick Rule
- **MUST be live (never pre-filled or pasted for the real demo):** **Step A5** (speaking Hinglish count + mid-sentence correction `117 -> 116`, `2 damaged`), **Step A7** (spoken confirmation), **Step A6** (actual file upload), **Steps B3–B4** (clicking Approve & Commit).
- **Safe to copy-paste / speed up:** Login emails/passwords (`A2`, `B1`), optional photo caption (`A6`), optional supervisor review note (`B3`).

### Failure Fallback Plan (Live Stage Safety Net)

| Failure Scenario | Immediate Live Fallback Action | Honest Disclosure Scope |
|---|---|---|
| **1. Mic permission denied / Room audio echo prevents voice recognition** | Enable **`Push-to-talk (noisy dock mode)`** first (`L511-518`) OR type the Hinglish count + correction into **`Type Hinglish/English turn into live Gemini session...`** (`L628-649`) and click **Send**. | Tests Gemini Live WS session, Hinglish NLU, correction logic, and tool persistence. **Does NOT prove physical microphone speech capture.** |
| **2. Gemini Live WS / Vertex AI connection drops or errors (`WS: error`)** | Click **`Reconnect`** (`L500-509`). If still unavailable, switch immediately to **Manual Observation Confirmation (Fallback)** (`L860-934`): type `116` and `2`, click `Confirm & Submit Observation`, then continue Part A6 + Parts B & C identically. | Demonstrates deterministic reconciliation, private GCS evidence, version-bound approval, and atomic ledger commit cleanly. **Does NOT prove Gemini Live voice recognition or spoken confirmation.** |
| **3. Total venue Wi-Fi outage** | Switch to a pre-recorded local MP4 of a clean end-to-end run captured during rehearsal while walking through the local architecture slides. | Shows recorded run cleanly rather than stalling the pitch. |

---

## 8. Ranked Recommendations (`P0`, `P1`, `P2`, `No Change`)

| Priority | Spotlight Area | Specific Issue & File Reference | Concrete Recommendation (Without Redesign) |
|---|---|---|---|
| **P0** | *None* | Zero blockers for a **Desktop-First** hackathon demo (`53/53` pytest, `0` lint/TS errors, real GCP & Gemini Live integrated). | Proceed with Desktop-First rehearsal immediately. |
| **P1** | **#2 New-Case State Isolation** | `useGeminiLive.ts:35, 118-237` does NOT stop WS or clear `transcripts` / `liveError` when `caseId` changes! Switching or creating a case inherits old transcripts and keeps WS bound to old `case_id`. | Add a `useEffect([caseId])` inside `useGeminiLive.ts` that calls `stopSession()` and clears `transcripts([])`, `liveError(null)`, `activeModel(null)` whenever `caseId` changes. |
| **P1** | **#2 / #5 Pending Photo Isolation** | `receiving/page.tsx:65-70, 205-226, 371-375` leaves `selectedFile`, `localPreviewUrl`, `photoCaption`, `photoError`, and `photoSuccess` intact when creating/switching cases. | Create a `resetCaseScopedUi()` helper in `receiving/page.tsx` clearing photo preview/caption/upload banners & manual messages whenever creating or switching cases. |
| **P1** | **#5 Avoid Leaking Demo Answers** | `receiving/page.tsx:602` shows exact demo numbers (`"117 ... actual 116 ... 2 damaged"`); `CaseReviewPanel.tsx:563` shows `"116 ... 2 damaged"` in the reason placeholder. | Replace those strings with neutral generic examples (e.g., `"e.g. '48 cartons received, 1 torn box — wait, total 49 cartons'"` and `"e.g. Verified physical count and photo evidence against ASN"`). |
| **P1** | **#1 / #4 Sticky Bottom Voice Control** | `Start / Stop Voice Session` (`receiving/page.tsx:467-519`) scrolls out of sight when uploading photos or inspecting reconciliation (especially on `1024px` and mobile). | Add a conditional sticky bottom action bar when `activeCase && activeCase.status !== "COMMITTED"` showing live `WS`/`Mic`/speaking status pill + a prominent **Start / Stop Voice Session** toggle (streaming control, NOT fake PTT) + `pb-24` container spacing. |
| **P1** | **#6 Rehearsal Hygiene Tooling / Guard** | Active rehearsal leaves `CASE-PO-7842-...` in Firestore (like `CASE-PO-7842-c8dbdda8` observed today); if `receiving/page.tsx:128-129` auto-opens a leftover `OPEN`/`PENDING_REVIEW` case on stage, judges see leftover state. | Keep a clean non-destructive reset step in rehearsal prep **or** surface a clear `"Active Case"` banner cue reminding the presenter when an existing open case was resumed vs newly created. |
| **P2** | **#3 Mobile Usability (Post-Hackathon)** | `AppShell.tsx` 4-row `156.76px` header + `27.99px` nav pills (`phase_7_6_overview_390.png`, `phase_7_6_overview_375.png`); `receiving/page.tsx:401,407` `?? 120` / `?? 118` JSX fallbacks; `useAudioCapture.ts` `ScriptProcessorNode` + iOS `AudioContext(24000)`; `ws.onclose` missing `"Processing"` & disconnect notice. | Replace `?? 120`/`?? 118` with `"—"`; collapse mobile header to a compact drawer/single action bar; migrate `ScriptProcessorNode` to `AudioWorkletNode`; host over HTTPS before physical mobile testing. |
| **No Change** | **#6 Worker -> Supervisor Core Flow** | Role-aware `/login` routing, hidden `Supervisor Review` for `OPERATOR`, empty manual fallback inputs, single-screen `/supervisor` review (`CaseReviewPanel`), version-bound `409` guards, deterministic `idempotency_key` commit, and audit timeline. | **Keep untouched.** The Navy/Teal visual system, single-screen supervisor dashboard, and strict AI/Ledger separation are strong and demo-ready. |

---

## 9. Screenshots & Source File Reference Index

### Verified Screenshots (`resolvedock/docs/audit-screenshots/`)
- **Desktop `1280x800` (Phase 7.5 current build):** [`phase_7_5_overview_1280.png`](./audit-screenshots/phase_7_5_overview_1280.png)
- **Compact Desktop `1024x768` (Phase 7.5 current build):** [`phase_7_5_overview_1024.png`](./audit-screenshots/phase_7_5_overview_1024.png)
- **Mobile `390x844` (Phase 7.6 live capture):** [`phase_7_6_overview_390.png`](./audit-screenshots/phase_7_6_overview_390.png) — confirms `156.76px` 4-row header, `27.99px` nav pills, Workspace cards below `y = 883px`.
- **Mobile `375x812` (Phase 7.6 live capture):** [`phase_7_6_overview_375.png`](./audit-screenshots/phase_7_6_overview_375.png) — confirms vertical fold compression (`Re-check` wrapping, Workspace cards below fold, zero horizontal overflow).
- **Historical Supervisor Committed View (Phase 7 E2E):** [`historical_supervisor_committed_dashboard.png`](./audit-screenshots/historical_supervisor_committed_dashboard.png)

### Key Source Files Inspected
- [`frontend/src/app/receiving/page.tsx`](file:///c:/Program%20Files/BlackMatter/HellRaiser/resolvedock/frontend/src/app/receiving/page.tsx) (Lines 1–948)
- [`frontend/src/hooks/useGeminiLive.ts`](file:///c:/Program%20Files/BlackMatter/HellRaiser/resolvedock/frontend/src/hooks/useGeminiLive.ts) (Lines 1–288)
- [`frontend/src/hooks/useAudioCapture.ts`](file:///c:/Program%20Files/BlackMatter/HellRaiser/resolvedock/frontend/src/hooks/useAudioCapture.ts) (Lines 1–233)
- [`frontend/src/app/supervisor/page.tsx`](file:///c:/Program%20Files/BlackMatter/HellRaiser/resolvedock/frontend/src/app/supervisor/page.tsx) (Lines 1–333)
- [`frontend/src/components/supervisor/CaseReviewPanel.tsx`](file:///c:/Program%20Files/BlackMatter/HellRaiser/resolvedock/frontend/src/components/supervisor/CaseReviewPanel.tsx) (Lines 1–765)
- [`frontend/src/components/shared/AppShell.tsx`](file:///c:/Program%20Files/BlackMatter/HellRaiser/resolvedock/frontend/src/components/shared/AppShell.tsx) (Lines 1–138)
- [`backend/app/services/gemini_live.py`](file:///c:/Program%20Files/BlackMatter/HellRaiser/resolvedock/backend/app/services/gemini_live.py) (Lines 22–62)
