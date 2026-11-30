# ResolveDock — Demo Handover & Recording Playbook (Beginner's Step-by-Step Guide for Sristi)

**Prepared For:** Sristi (Operator, Supervisor Walkthrough & Demo Recorder)  
**App URL:** `http://localhost:3000`  
**Backend Health URL:** `http://127.0.0.1:8000/api/v1/health`  
**Recommended Screen Size:** Desktop `1280x800` or `1440x900` (Google Chrome or Microsoft Edge, 100% browser zoom)

> **Important Security Note:** Passwords are **never** written in this guide. Ask the project owner directly for:
> - **Operator password:** `[ENTER OPERATOR PASSWORD]` for `operator@resolvedock.demo`
> - **Supervisor password:** `[ENTER SUPERVISOR PASSWORD]` for `supervisor@resolvedock.demo`

---

## Section A — Purpose & Overview

### What ResolveDock Does
ResolveDock helps warehouse teams record and resolve **receiving exceptions** when a truck arrives at the dock (shortages, damaged cartons, or mismatches between the Purchase Order, the Supplier's Advance Shipment Notice / ASN, and the physical count).

### Roles in This Demonstration
- **Operator (Dock Worker):** Logs in as `operator@resolvedock.demo`, picks the incoming Purchase Order / demo scenario, speaks natural Hinglish counts into Gemini Live (even correcting themselves mid-sentence), uploads a damage photo if needed, and confirms the count.
- **Supervisor (QA / Shift Lead):** Logs in as `supervisor@resolvedock.demo` in a separate browser window, compares all three numbers (PO vs ASN vs Physical), inspects the voice transcript and private photo, explicitly approves that exact case version, and clicks to commit inventory.
- **Recorder (Sristi):** Operates the steps smoothly on desktop while recording screen + voice + Gemini audio clearly.

### What the Six Scenarios Prove
1. **`RD-DEMO-01` — Normal Receipt:** Clean `120 / 120 / 120` receipt with zero exceptions.
2. **`RD-DEMO-02` — Physical Shortage:** Physical count (`97`) is less than ASN (`100`) — tracked separately without auto-blaming the supplier or marking inventory as missing.
3. **`RD-DEMO-03` — Damaged Cartons:** All `80` cartons arrived, `3` are damaged — routes `77` to `AVAILABLE` and `3` to `QUALITY_HOLD` with a private damage photo.
4. **`RD-DEMO-04` — ASN Discrepancy:** PO ordered `150`, supplier ASN declared `148`, all `148` arrived — flags the PO-vs-ASN gap without misclassifying it as a dock shortage or missing stock.
5. **`RD-DEMO-05` — Voice Correction:** Demonstrates two-step voice count and natural Hinglish correction (`100` corrected to `99`).
6. **`RD-DEMO-06` — Combined Discrepancy & Damage *(Main Pitch Demo)*:** Combines PO-vs-ASN variance (`120 vs 118`), ASN-vs-Physical discrepancy (`118 vs 116`), mid-sentence Hinglish correction (`117 -> 116`), `2` damaged cartons with private GCS photo evidence, `114 AVAILABLE / 2 QUALITY_HOLD / 0 MISSING` inventory commit, and full audit history.

### Honest Scope & Boundaries (What This Demo Proves & Does NOT Claim)
- **Does prove:** Real Firebase Authentication, server-checked roles, live Gemini Live streaming Hinglish voice -> observation tool calls, private Google Cloud Storage photo uploads with SHA-256 checksums, deterministic backend reconciliation, version-bound supervisor approval, and atomic, idempotent Firestore inventory commits.
- **Uses a Firestore-backed WMS-style adapter:** Do **not** claim ResolveDock is connected to an external SAP/Oracle ERP right now. It is designed as a companion layer next to a WMS.
- **Gemini never approves or commits stock:** Gemini can only submit a confirmed observation. Only the human Supervisor approves and commits inventory.
- **Audit trail wording:** Say *"append-only audit history"* or *"recorded history of events"*. Never describe the audit trail as "tamper-proof".

---

## Section B — Prerequisites & Startup Instructions

Follow these steps before starting any recording:

1. **Log into Windows** cleanly and close unrelated chat apps (WhatsApp Web, Slack, Discord, email pop-ups) so no private notifications appear during recording.
2. **Turn on Focus Assist / Do Not Disturb** in Windows (`Settings -> System -> Focus` or Windows Action Center).
3. **Verify Internet Connection:** Voice streaming, Firebase Login, Firestore, and Cloud Storage require active internet.
4. **Plug in Headphones / Headset with Microphone:**
   - Strongly recommended so Gemini's spoken voice coming from your speakers does **not** echo back into your microphone.
   - Check Windows Sound settings (`Right-click speaker icon -> Sound settings`) to confirm your headset microphone moves when you speak and output plays through your headphones.
5. **Check if the Backend & Frontend Are Already Running:**
   - Open Google Chrome (or Microsoft Edge).
   - Visit **`http://127.0.0.1:8000/api/v1/health`**. You should see JSON containing `"status":"ok"`.
   - Visit **`http://localhost:3000`**. You should see a green badge reading **`Online · ResolveDock API v0.1.0`**.
6. **If Either Server Is NOT Running, Start Them Manually:**
   - Press `Win + R`, type `powershell`, press Enter. Open **two** PowerShell windows.
   - In **PowerShell Window 1 (Backend)**:
     ```powershell
     cd "C:\Program Files\BlackMatter\HellRaiser\resolvedock\backend"
     .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
     ```
     Wait until you see: `Uvicorn running on http://127.0.0.1:8000`.
   - In **PowerShell Window 2 (Frontend)**:
     ```powershell
     cd "C:\Program Files\BlackMatter\HellRaiser\resolvedock\frontend"
     npm run start
     ```
     Wait until you see: `✓ Ready in ...`.
7. **Verify the Six Demo Scenarios Exist in Firestore (Read-Only Check):**
   - Ask the project owner if first-time provisioning (`--create`) was already run. *(Provisioning was verified complete on 2026-11-30.)*
   - To inspect current scenario status read-only (optional), run:
     ```powershell
     cd "C:\Program Files\BlackMatter\HellRaiser\resolvedock\backend"
     .\.venv\Scripts\python.exe seed_demo_scenarios.py --status
     ```
   - Fresh unstarted scenarios appear as `OPEN`, `v1`, and `0/0/0`. If you already ran earlier trials, finished scenarios will appear as `PENDING_REVIEW`, `APPROVED`, or `COMMITTED` with non-zero balances — that is normal (see **Section 9** for lifecycle & status details). *(Minimize terminal windows before recording.)*
8. **Check Browser Microphone Permission:**
   - Open `http://localhost:3000` in Chrome/Edge.
   - Click the **tune / lock icon** on the left side of the address bar -> set **Microphone** to **Allow**.
9. **Locate the Harmless Sample Damage Photos:**
   - Open File Explorer once and note this folder path for Scenarios 3 and 6:
     `C:\Program Files\BlackMatter\HellRaiser\resolvedock\docs\sample-evidence\`
   - Files inside:
     - `rd_demo_03_damaged_cartons_sample.png` *(for Scenario 3)*
     - `rd_demo_06_damaged_cartons_sample.png` *(for Scenario 6)*
   *(ResolveDock does not use a live browser webcam API; clicking **Choose File** lets you select one of these safe PNG images from File Explorer.)*

---

## Section C — Recording Setup (Sristi's Checklist)

> Note: OBS Studio is not installed by default at `C:\Program Files\obs-studio\`. Use Windows built-in **Snipping Tool** (recommended) or **Xbox Game Bar**, or use OBS Studio only if you already have it installed.

### Option 1 — Built-in Windows Snipping Tool (Recommended on Windows 11)
1. Press `Win + Shift + S` (or search **Snipping Tool** in Start menu) and click the **Video camera icon** (`Record`).
2. Click **`+ New`**, drag a clean rectangle around your Chrome/Edge desktop window (set your browser window to around **`1280x800`** or **maximized at `1440x900`**, zoom at **`100%`**).
3. In the top recording toolbar:
   - Make sure the **Microphone icon** is **ON** (unmuted) and your headset mic is selected.
   - Turn **System audio** **ON** so Gemini Live's spoken Hindi/English voice reply is also captured in the video.
4. Click **Start** -> wait out the 3-second countdown.

### Option 2 — Optional OBS Studio (Only if Already Installed on Your PC)
1. Open **OBS Studio**.
2. Set `Settings -> Video`: Base & Output Resolution to **`1280x800`** or **`1920x1080` / `1440x900`**.
3. Under **Sources**, add **Window Capture** targeting Chrome (`ResolveDock` window) — or **Display Capture** if recording switching between Chrome Window 1 & Window 2 (Incognito). Close all unrelated apps first!
4. Under **Audio Mixer**, verify both **Mic/Aux** (your voice) and **Desktop Audio** (Gemini's voice) bars bounce green/yellow without peaking into red.

### 10-Second Pre-Flight Test Recording (Mandatory)
1. Record a **10-second test video** while speaking one sentence on `/` Overview.
2. Stop recording, save into a clean folder like `C:\Users\<YourName>\Videos\ResolveDock_Demo\`.
3. Open the saved MP4 and verify:
   - Text on ResolveDock cards is sharp and readable.
   - Your voice is loud and clear.
   - No passwords, tokens, URL bars showing private keys, or browser DevTools (`F12`) appear on screen.
4. **Final Recording File Names:**
   - `01_ResolveDock_Main_Demo_RD_DEMO_06.mp4`
   - `02_ResolveDock_Trial_RD_DEMO_01_to_05.mp4` *(optional if recording trials)*

---

## Section D — Application Login & Dual-Window Navigation

You will use **two separate browser windows** so Operator and Supervisor never log each other out:
- **Browser Window 1 (Normal Chrome/Edge):** Operator (`operator@resolvedock.demo`)
- **Browser Window 2 (Incognito / InPrivate `Ctrl + Shift + N`):** Supervisor (`supervisor@resolvedock.demo`)

### Exact Routes
- **`http://localhost:3000/`** — Public Overview console (`Online · ResolveDock API v0.1.0` + 3 workspace cards).
- **`http://localhost:3000/login`** — Firebase Email/Password sign-in card (`Sign in to ResolveDock`).
- **`http://localhost:3000/receiving`** — Operator Receiving Dock (auto-opens after Operator login).
- **`http://localhost:3000/supervisor`** — Supervisor Review Dashboard (auto-opens after Supervisor login; hidden from Operator navbar).
- **`http://localhost:3000/cases`** — Exception Cases & Audit Trail (accessible to both roles).

### How to Sign In & Check Who Is Logged In
1. Go to **`http://localhost:3000/login`** (or click top-right **`Sign In`**).
2. Type the email in **`Email address`** and password in **`Password`**. Click **`Sign In`**.
   - Operator logs in -> opens **`/receiving`** automatically. Top-right shows `operator@resolvedock.demo`, green pill **`OPERATOR`**, and **`Sign Out`**. Notice **`Supervisor Review` does NOT appear** in the top navigation bar.
   - Supervisor logs in (in Incognito Window 2) -> opens **`/supervisor`** automatically. Top-right shows `supervisor@resolvedock.demo`, pill **`SUPERVISOR`**, **`Sign Out`**, and **`Supervisor Review`** IS visible in the top bar.
3. To log out anytime: click **`Sign Out`** in the top-right corner of the navy header.

---

## Section E — Six Complete Test-Case Scripts

> **Tip before running trials:** Every scenario uses its own PO (`PO-DEMO-01` to `PO-DEMO-06`) and isolated balance (`WH-DEMO-01 / SKU-DEMO-01` to `SKU-DEMO-06`). Run them one at a time cleanly!

---

### SCENARIO 1: `RD-DEMO-01` — Normal Receipt

#### 1. Scenario Overview
- **Scenario ID:** `RD-DEMO-01` | **Name:** Normal Receipt
- **Purpose:** Show a clean happy-path delivery where PO, ASN, and Physical quantities all match with zero damage.
- **PO:** `PO-DEMO-01` (`ordered_qty: 120 cartons`) | **ASN:** `ASN-DEMO-01` (`declared_qty: 120 cartons`)
- **Case ID:** `CASE-RD-DEMO-01` | **Warehouse:** `WH-DEMO-01` (`SKU-DEMO-01`)
- **Expected Quantities:** Physical `120`, Damaged `0`, Good `120`
- **Expected Result:** `PO vs ASN: 0 (MATCH)`, `ASN vs Physical: 0 (MATCH)`, `NONE` damage; commits `+120 AVAILABLE / 0 QUALITY_HOLD / 0 MISSING`.

#### 2. Before Starting
- Log in with `operator@resolvedock.demo` in Browser Window 1.
- Confirm page is `/receiving`.
- In the top-right dropdown (**`Select demo scenario or purchase order`**), pick **`[RD-DEMO-01] Normal Receipt — Standard Corrugated Boxes (120 cartons · 1 case)`**.
- Confirm dark header shows: **`PO Ordered: 120 cartons`**, **`ASN Declared: 120 cartons`**, **`Active Case: CASE-RD-DEMO-01`**, **`Case Version: v1`**, **`Status: OPEN`**, and amber banner **`Resumed existing case CASE-RD-DEMO-01`**. Manual fallback boxes must be **blank**.

#### 3. Exact Operator Instructions

| Step | When | Where | What to click | What to type | What to say (Hindi/English) | Expected screen response |
|---|---|---|---|---|---|---|
| 1 | Ready to start | Top dark header dropdown | Pick `RD-DEMO-01` in Scenario selector | — | *(optional narration)* "First scenario: clean normal delivery for 120 cartons." | `CASE-RD-DEMO-01`, `PO Ordered: 120`, `ASN Declared: 120`, `OPEN`, `v1`. |
| 2 | Starting voice | Voice panel or Sticky bottom bar | **`Start Voice Session`** (allow mic if asked) | — | — | `WS: connected`, `Mic: granted`, system note `Connected to gemini-3.8-live...`. |
| 3 | Once `WS: connected` | Hands-free mic | — | — | 🎤 **Speak:** *"PO ke against 120 cartons receive hue hain. Sabhi cartons theek condition mein hain. Koi damage nahi hai."* | `Operator speaking...` lights up; transcript shows your words; `ResolveDock speaking...` reads back `120 physical, 0 damaged` and asks to confirm. |
| 4 | After agent read-back | Hands-free mic | — | — | 🎤 **Speak:** *"Haan, sahi hai. Confirm kar do."* | Transcript shows `Backend persisted observation #1 (v2): 120 physical, 0 damaged, 120 good.` Status becomes `PENDING_REVIEW`, version `v2`. |
| 5 | After save | Voice panel or Sticky bottom bar | **`Stop Voice Session`** | — | — | `WS: disconnected`, mic stops. |

*(**Fallback Only:** If physical voice does not confirm, type the Hinglish sentence into `Type Hinglish/English turn into live Gemini session...` and click **Send** — note that typed text proves Gemini WebSocket NLU only, **not** physical microphone speech. Second fallback: enter `120` and `0` in **Manual Observation Confirmation (Fallback)** and click `Confirm & Submit Observation (v1)`.)*

#### 4. Photo Evidence Instructions
- **Not required** for Scenario 1 (no damaged cartons). Leave Photo Evidence empty.

#### 5. Expected Reconciliation
- **Ordered:** `120` | **ASN Declared:** `120` | **Physical:** `120` | **Damaged:** `0` | **Good:** `120`
- **PO vs ASN Variance:** `0 (MATCH)` | **ASN vs Physical Discrepancy:** `0 (MATCH)` | **Missing Movement:** `0`

#### 6. Supervisor Instructions
1. Switch to **Incognito Browser Window 2**, open `http://localhost:3000/login`, sign in as `supervisor@resolvedock.demo` + `[ENTER SUPERVISOR PASSWORD]`.
2. On `/supervisor`, click the row **`CASE-RD-DEMO-01`** (`PENDING_REVIEW`, `120 / 0 / 120`).
3. Confirm header bar shows **`Live Warehouse Balance (WH-DEMO-01 / SKU-DEMO-01): AVAILABLE: 0 cartons, QUALITY_HOLD: 0 cartons, MISSING: 0 cartons`**.
4. Verify Section A (`120 / 120 / 120 / 0 / 120`), Section B (observation `#1`), and Section D (`+120 AVAILABLE`, `0 QUALITY_HOLD`, `0 MISSING`).
5. Type optional note: `Verified 120 cartons received matching PO and ASN.` -> click **`Approve Receiving Exception (v2)`** -> click **`Confirm APPROVED`**.
6. Verify green banner **`Recorded APPROVED (APR-...) bound to case version v2`** stays visible.
7. Click **`Commit Inventory Transaction`** -> click **`Execute Inventory Commit`**.
8. Verify green **`COMMIT SUCCESSFUL`** receipt and top balance now shows **`AVAILABLE: 120 cartons, QUALITY_HOLD: 0 cartons, MISSING: 0 cartons`**.
9. Press **`F5`** (browser refresh) and confirm balance **remains `120 / 0 / 0`** (no duplicate movement).

#### 7. Recording Instructions
- Keep full desktop browser visible; pause 2 seconds on the `120 / 0 / 0` balance before moving on. Do not show login password typing.

#### 8. Troubleshooting
- *Mic permission denied:* Click the address-bar lock icon -> Allow Microphone -> reload -> re-select `RD-DEMO-01`.
- *Agent didn't save yet:* Say clearly *"Haan confirm, 120 physical aur 0 damaged save kar do."*
- *Case missing in Supervisor view:* Click **`Refresh Cases & Balances`**.

---

### SCENARIO 2: `RD-DEMO-02` — Physical Shortage

#### 1. Scenario Overview
- **Scenario ID:** `RD-DEMO-02` | **Name:** Physical Shortage
- **Purpose:** Show a physical receiving shortage (`97` vs `100` declared) tracked cleanly as `RECEIVING_SHORTAGE` without blaming the carrier or booking `missing_qty`.
- **PO:** `PO-DEMO-02` (`100 cartons`) | **ASN:** `ASN-DEMO-02` (`100 cartons`)
- **Case ID:** `CASE-RD-DEMO-02` | **Warehouse:** `WH-DEMO-01` (`SKU-DEMO-02`)
- **Expected Quantities:** Physical `97`, Damaged `0`, Good `97`
- **Expected Result:** `PO vs ASN: 0 (MATCH)`, `ASN vs Physical: 3 (RECEIVING_SHORTAGE)`; commits `+97 AVAILABLE / 0 QUALITY_HOLD / 0 MISSING`.

#### 2. Before Starting
- In Window 1 (`/receiving`, logged in as `operator@resolvedock.demo`), select **`[RD-DEMO-02] Physical Shortage — Shrink-Wrap Master Packs (100 cartons · 1 case)`** in the Scenario selector.
- Verify `CASE-RD-DEMO-02`, `v1`, `OPEN`, `PO Ordered: 100`, `ASN Declared: 100`.

#### 3. Exact Operator Instructions

| Step | When | Where | What to click | What to type | What to say (Hindi/English) | Expected screen response |
|---|---|---|---|---|---|---|
| 1 | Scenario selected | Sticky bar or Voice card | **`Start Voice Session`** | — | — | `WS: connected`, `Mic: granted`. |
| 2 | Session ready | Hands-free mic | — | — | 🎤 **Speak:** *"Is PO ke against 97 cartons hi physically receive hue hain. ASN mein 100 declared hain. Koi carton damaged nahi hai."* | Transcript updates; Gemini reads back `97 physical, 0 damaged` (noting 3 shortage against ASN) and asks to confirm. |
| 3 | Agent asks confirmation | Hands-free mic | — | — | 🎤 **Speak:** *"Haan, 97 physical aur 0 damaged sahi hai. Submit kar do."* | Observation `#1` saved (`v2`, `PENDING_REVIEW`). |
| 4 | After save | Sticky bar or Voice card | **`Stop Voice Session`** | — | — | `WS: disconnected`. |

#### 4. Photo Evidence Instructions
- **Not required** for Scenario 2 (`0` damaged cartons).

#### 5. Expected Reconciliation
- **Ordered:** `100` | **ASN Declared:** `100` | **Physical:** `97` | **Damaged:** `0` | **Good:** `97`
- **PO vs ASN Variance:** `0 (MATCH)` | **ASN vs Physical Discrepancy:** `3 (RECEIVING_SHORTAGE)` | **Missing Movement:** `0`

#### 6. Supervisor Instructions
1. Switch to Window 2 (`/supervisor`), click **`Refresh Cases & Balances`**, then click row **`CASE-RD-DEMO-02`**.
2. Verify balance bar shows `WH-DEMO-01 / SKU-DEMO-02: 0 / 0 / 0`.
3. Inspect Card 2 (**`2. ASN vs Physical Discrepancy: 3 cartons / RECEIVING_SHORTAGE`**) and confirm it states *"Not booked as missing inventory"* and zero automatic blame.
4. Click **`Approve Receiving Exception (v2)`** -> **`Confirm APPROVED`** -> confirm green persistent banner.
5. Click **`Commit Inventory Transaction`** -> **`Execute Inventory Commit`**.
6. Verify top balance bar updates to **`AVAILABLE: 97 cartons, QUALITY_HOLD: 0 cartons, MISSING: 0 cartons`**. Refresh (`F5`) once to prove balance remains `97 / 0 / 0`.

#### 7. Recording Instructions
- Pause briefly on Card 2 (`RECEIVING_SHORTAGE: 3`, `Not booked as missing inventory`) so viewers see ResolveDock does not write unverified shortages off as missing stock.

#### 8. Troubleshooting
- *Wrong case shown in Supervisor balance bar:* Ensure you clicked the **`CASE-RD-DEMO-02`** row so `balanceTarget` switches to `SKU-DEMO-02`.

---

### SCENARIO 3: `RD-DEMO-03` — Damaged Cartons

#### 1. Scenario Overview
- **Scenario ID:** `RD-DEMO-03` | **Name:** Damaged Cartons
- **Purpose:** Show damaged goods routed to `QUALITY_HOLD` separately from `AVAILABLE` stock, supported by private GCS photo evidence.
- **PO:** `PO-DEMO-03` (`80 cartons`) | **ASN:** `ASN-DEMO-03` (`80 cartons`)
- **Case ID:** `CASE-RD-DEMO-03` | **Warehouse:** `WH-DEMO-01` (`SKU-DEMO-03`)
- **Expected Quantities:** Physical `80`, Damaged `3`, Good `77`
- **Expected Result:** `PO vs ASN: 0 (MATCH)`, `ASN vs Physical: 0 (MATCH)`, `DAMAGED_CARTONS_REPORTED (3)`; commits `+77 AVAILABLE / +3 QUALITY_HOLD / 0 MISSING`.

#### 2. Before Starting
- In Window 1 (`/receiving`, logged in as `operator@resolvedock.demo`), select **`[RD-DEMO-03] Damaged Cartons — Export Cushion Sleeves (80 cartons · 1 case)`**.
- Verify `CASE-RD-DEMO-03`, `v1`, `OPEN`, `PO Ordered: 80`, `ASN Declared: 80`.

#### 3. Exact Operator Instructions

| Step | When | Where | What to click | What to type | What to say (Hindi/English) | Expected screen response |
|---|---|---|---|---|---|---|
| 1 | Scenario selected | Sticky bar / Voice card | **`Start Voice Session`** | — | — | `WS: connected`, `Mic: granted`. |
| 2 | Session ready | Hands-free mic | — | — | 🎤 **Speak:** *"80 cartons receive hue hain. Unmein se 3 cartons damaged hain. Baaki 77 cartons theek condition mein hain."* | Gemini reads back `80 physical, 3 damaged` (77 good) and asks to confirm. |
| 3 | Before or after speaking | Right column Photo panel | Complete **Section 4 Photo Evidence** steps below (`rd_demo_03_damaged_cartons_sample.png`) | Optional caption: `3 dented export sleeves on pallet` | *(Wait for upload success)* | Green GCS upload message + live WS notified (`Uploaded photo evidence EVD-... attached to session`). |
| 4 | Ready to save | Hands-free mic | — | — | 🎤 **Speak:** *"Haan, 80 physical aur 3 damaged confirm hai. Save kar do."* | Observation `#1` saved (`v2`, `PENDING_REVIEW`). Reconciliation shows `80 Physical`, `3 Damaged`, `77 Good`. |
| 5 | After save | Sticky bar / Voice card | **`Stop Voice Session`** | — | — | `WS: disconnected`. |

#### 4. Photo Evidence Instructions
1. Under **Damage Photo Evidence (Private GCS)**, click **`Choose File`**.
2. Browse to `C:\Program Files\BlackMatter\HellRaiser\resolvedock\docs\sample-evidence\` and select **`rd_demo_03_damaged_cartons_sample.png`**.
3. Confirm the yellow local warning box appears: **`Local preview only (rd_demo_03_damaged_cartons_sample.png) — NOT uploaded to GCS yet`**.
4. In the caption box, type: `3 damaged export cushion cartons`.
5. Click **`Upload Evidence Photo`**.
6. Wait for green confirmation: **`Uploaded to private GCS: EVD-... (3766 bytes, SHA-256 ...)`** and thumbnail under **Saved GCS Evidence (1)**.

#### 5. Expected Reconciliation
- **Ordered:** `80` | **ASN Declared:** `80` | **Physical:** `80` | **Damaged:** `3` | **Good:** `77`
- **Inventory Proposal:** `+77 AVAILABLE`, `+3 QUALITY_HOLD`, `0 MISSING`

#### 6. Supervisor Instructions
1. Switch to Window 2 (`/supervisor`), click **`Refresh Cases & Balances`**, click row **`CASE-RD-DEMO-03`**.
2. Verify Section C (**Private GCS Photo Evidence**) loads the image with SHA-256 checksum & uploader UID, and Section A Card 3 shows **`3 cartons / DAMAGED_CARTONS_REPORTED`**.
3. Click **`Approve Receiving Exception (v2)`** -> **`Confirm APPROVED`** -> **`Commit Inventory Transaction`** -> **`Execute Inventory Commit`**.
4. Verify top balance updates to **`AVAILABLE: 77 cartons, QUALITY_HOLD: 3 cartons, MISSING: 0 cartons`**. Refresh (`F5`) once to verify no duplicate movement.

#### 7. Recording Instructions
- Point out the amber `"Local preview only — NOT uploaded to GCS yet"` banner before uploading, then show the SHA-256 hash in Supervisor review.

#### 8. Troubleshooting
- *Photo upload fails:* Ensure file is `< 10 MB` and `.png/.jpg/.webp`; retry `Upload Evidence Photo`.

---

### SCENARIO 4: `RD-DEMO-04` — ASN Discrepancy

#### 1. Scenario Overview
- **Scenario ID:** `RD-DEMO-04` | **Name:** ASN Discrepancy
- **Purpose:** Show a supplier paperwork gap (`150` on PO vs `148` on supplier ASN, and `148` arrived cleanly) without mislabeling it as a dock shortage or missing stock.
- **PO:** `PO-DEMO-04` (`150 cartons`) | **ASN:** `ASN-DEMO-04` (`148 cartons`)
- **Case ID:** `CASE-RD-DEMO-04` | **Warehouse:** `WH-DEMO-01` (`SKU-DEMO-04`)
- **Expected Quantities:** Physical `148`, Damaged `0`, Good `148`
- **Expected Result:** `PO vs ASN: 2 (DECLARED_SHIPMENT_SHORTAGE)`, `ASN vs Physical: 0 (MATCH)`; commits `+148 AVAILABLE / 0 QUALITY_HOLD / 0 MISSING`.

#### 2. Before Starting
- In Window 1 (`/receiving`), select **`[RD-DEMO-04] ASN Discrepancy — Heavy-Duty Pallet Liners (150 cartons · 1 case)`**.
- Verify `CASE-RD-DEMO-04`, `v1`, `OPEN`, `PO Ordered: 150 cartons`, `ASN Declared: 148 cartons`.

#### 3. Exact Operator Instructions

| Step | When | Where | What to click | What to type | What to say (Hindi/English) | Expected screen response |
|---|---|---|---|---|---|---|
| 1 | Scenario selected | Sticky bar / Voice card | **`Start Voice Session`** | — | — | `WS: connected`, `Mic: granted`. |
| 2 | Session ready | Hands-free mic | — | — | 🎤 **Speak:** *"PO mein 150 cartons hain, lekin supplier ASN mein 148 declared hain. Physical counting mein bhi 148 cartons mile hain. Koi damage nahi hai."* | Gemini reads back `148 physical, 0 damaged` and asks to confirm. |
| 3 | Agent asks confirmation | Hands-free mic | — | — | 🎤 **Speak:** *"Haan, 148 physical aur 0 damaged sahi hai. Confirm kar do."* | Observation `#1` saved (`v2`, `PENDING_REVIEW`). |
| 4 | After save | Sticky bar / Voice card | **`Stop Voice Session`** | — | — | `WS: disconnected`. |

#### 4. Photo Evidence Instructions
- **Not required** for Scenario 4 (`0` damaged cartons).

#### 5. Expected Reconciliation
- **Ordered:** `150` | **ASN Declared:** `148` | **Physical:** `148` | **Damaged:** `0` | **Good:** `148`
- **PO vs ASN Variance:** `2 (DECLARED_SHIPMENT_SHORTAGE)` | **ASN vs Physical Discrepancy:** `0 (MATCH)` | **Missing Movement:** `0`

#### 6. Supervisor Instructions
1. Switch to Window 2 (`/supervisor`), click **`Refresh Cases & Balances`**, click row **`CASE-RD-DEMO-04`**.
2. Point out **Card 1 (`1. PO vs ASN Variance: 2 cartons / DECLARED_SHIPMENT_SHORTAGE`)** vs **Card 2 (`0 / MATCH`)**.
3. Click **`Approve Receiving Exception (v2)`** -> **`Confirm APPROVED`** -> **`Commit Inventory Transaction`** -> **`Execute Inventory Commit`**.
4. Verify top balance updates to **`AVAILABLE: 148 cartons, QUALITY_HOLD: 0 cartons, MISSING: 0 cartons`**. Refresh (`F5`) once to verify stability.

#### 7. Recording Instructions
- Emphasize: *"All 148 cartons the supplier said they dispatched arrived intact—only the PO-to-ASN document discrepancy is flagged for procurement follow-up."*

#### 8. Troubleshooting
- If Gemini asks whether `150` arrived instead of `148`, reply firmly: *"Nahi, physical count 148 hi hai."*

---

### SCENARIO 5: `RD-DEMO-05` — Voice Correction

#### 1. Scenario Overview
- **Scenario ID:** `RD-DEMO-05` | **Name:** Voice Correction
- **Purpose:** Show natural Hinglish speech, mid-session clarification, and correction from `100` to `99`.
- **PO:** `PO-DEMO-05` (`100 cartons`) | **ASN:** `ASN-DEMO-05` (`100 cartons`)
- **Case ID:** `CASE-RD-DEMO-05` | **Warehouse:** `WH-DEMO-01` (`SKU-DEMO-05`)
- **Expected Quantities:** Initial spoken `100`, Corrected final Physical `99`, Damaged `0`, Good `99`
- **Expected Result:** `PO vs ASN: 0 (MATCH)`, `ASN vs Physical: 1 (RECEIVING_SHORTAGE)`; commits `+99 AVAILABLE / 0 QUALITY_HOLD / 0 MISSING`.

> **IMPORTANT — Two Explicitly Separate Correction Modes (Choose One Before Starting):**
> - **Mode A — Conversational Correction Before First Save *(RECOMMENDED for Main Trials & Recording)*:** Operator says `100`, pauses, then corrects to `99` **before** confirming any save. Gemini submits **1 persisted observation (`#1`, `v2`, `99` physical, `0` damaged)**. Do **not** expect or claim 2 saved database observations in Mode A.
> - **Mode B — Persisted Append-Only Correction *(Optional Audit-Trail Proof)*:** Operator first confirms `100` (`#1`, `v2`), **and then** records a second observation correcting to `99` (`#2 [CORRECTION]`, `v3`, with `Supersedes observation: OBS-...`). Original `#1` remains intact in Firestore history, and Supervisor must approve **`v3`**.

#### 2. Before Starting
- In Window 1 (`/receiving`), select **`[RD-DEMO-05] Voice Correction — Electronics Cushion Kits (100 cartons · 1 case)`**.
- Verify `CASE-RD-DEMO-05`, `v1`, `OPEN`, `PO Ordered: 100`, `ASN Declared: 100`, manual inputs blank.

#### 3. Exact Operator Instructions

##### Mode A — Conversational Correction Before First Save *(Recommended)*

| Step | When | Where | What to click | What to type | What to say (Hindi/English) | Expected screen response |
|---|---|---|---|---|---|---|
| 1 | Scenario selected | Sticky bar / Voice card | **`Start Voice Session`** | — | — | `WS: connected`, `Mic: granted`. |
| 2 | Session ready | Hands-free mic | — | — | 🎤 **Speak Turn 1:** *"PO ke against 100 cartons aaye hain."* | `Operator speaking...` -> transcript shows `100`. |
| 3 | **PAUSE 2–3 sec** | Listen on headphones | — | — | *(Wait for Gemini to reply — do NOT confirm 100)* | `ResolveDock speaking...` responds calmly in Hinglish. |
| 4 | After Gemini stops speaking | Hands-free mic | — | — | 🎤 **Speak Turn 2 (Correction):** *"Ek second, maine dobara count kiya. Actual mein 99 cartons hain, 100 nahi. Koi damage nahi hai."* | Transcript shows correction; Gemini reads back **`99 physical, 0 damaged`** and asks to confirm. |
| 5 | Confirm `99` | Hands-free mic | — | — | 🎤 **Speak Confirmation:** *"Haan, 99 bilkul sahi hai. Submit kar do."* | System saves **1 observation**: `#1 (v2): 99 physical, 0 damaged, 99 good`. Status becomes `PENDING_REVIEW` (`v2`). |
| 6 | After save | Sticky bar / Voice card | **`Stop Voice Session`** | — | — | `WS: disconnected`. |

##### Mode B — Persisted Append-Only Correction *(If Explicitly Showing 2 Stored Observations)*

| Step | When | Where | What to click / do | What to say / enter | Expected screen response |
|---|---|---|---|---|---|
| 1 | Start on `CASE-RD-DEMO-05 (v1 · OPEN)` | Voice card | **`Start Voice Session`** | 🎤 Say *"100 cartons receive hue hain, koi damage nahi hai."* -> when asked, say *"Haan, 100 confirm kar do."* | Observation **`#1 (v2)`** saved with `100 physical, 0 damaged`; version becomes **`v2` (`PENDING_REVIEW`)**. |
| 2 | Immediately after `#1` is visible | Voice card (still connected) | — | 🎤 Say *"Ek second, maine dobara count kiya. Correction hai: actual mein 99 cartons hain, 100 nahi, 0 damaged. Confirm kar do."* | Observation **`#2 (v3) [CORRECTION]`** saved! Observation History shows **both `#1 (100)` and `#2 (99)`**, status `PENDING_REVIEW`, version **`v3`**. |
| 3 | After `#2` is visible | Sticky bar / Voice card | **`Stop Voice Session`** | — | `WS: disconnected`. |

#### 4. Photo Evidence Instructions
- **Not required** for Scenario 5 (`0` damaged cartons).

#### 5. Expected Reconciliation
- **Ordered:** `100` | **ASN Declared:** `100` | **Physical:** `99` | **Damaged:** `0` | **Good:** `99`
- **ASN vs Physical Discrepancy:** `1 (RECEIVING_SHORTAGE)` | **Missing Movement:** `0`

#### 6. Supervisor Instructions
1. Switch to Window 2 (`/supervisor`), click **`Refresh Cases & Balances`**, click row **`CASE-RD-DEMO-05`**.
2. Verify **Section A** shows `Physical Received: 99` (never `100`).
3. Verify **Section B (Append-Only Observation History)**:
   - **If Mode A:** Shows `#1 (v2) = 99` with the Hinglish transcript excerpt containing your `100 -> 99` correction.
   - **If Mode B:** Shows **both** `#1 (v2) = 100` and `#2 (v3) [CORRECTION] = 99` with `Supersedes observation: OBS-...` (proving `#1` was never deleted).
4. Click **`Approve Receiving Exception`** matching the current version (**`v2`** in Mode A, or **`v3`** in Mode B) -> **`Confirm APPROVED`** -> **`Commit Inventory Transaction`** -> **`Execute Inventory Commit`**.
5. Verify top balance updates to **`AVAILABLE: 99 cartons, QUALITY_HOLD: 0 cartons, MISSING: 0 cartons`**. Refresh (`F5`) once to confirm `99 / 0 / 0`.

#### 7. Recording Instructions
- Pause visibly for 2 seconds between Turn 1 (`100`) and Turn 2 (`99`) so viewers clearly hear Gemini process the correction. State out loud whether you are demonstrating Mode A (single-save conversational correction) or Mode B (append-only second observation).

#### 8. Troubleshooting
- *If Gemini saved `100` early during Mode A:* Simply continue directly into **Mode B Step 2** on the same case (`v2 -> v3`). Remember in Supervisor Review to verify `v3` and confirm `#2 [CORRECTION]` supersedes `#1`.
- *Voice fallback disclosure:* If mic fails, typed turns test Gemini WS only (do not prove physical mic capture); Manual Fallback (`99`, `0`) tests backend reconciliation only.

---

### SCENARIO 6: `RD-DEMO-06` — Combined Discrepancy & Damage *(MAIN DEMO)*

#### 1. Scenario Overview
- **Scenario ID:** `RD-DEMO-06` | **Name:** Combined Discrepancy & Damage (Main Demo)
- **Purpose:** Flagship end-to-end ResolveDock demonstration proving Hinglish voice + self-correction (`117 -> 116`) + `2` damaged cartons + private GCS photo + 3 separated variances + human version-bound approval + atomic idempotent commit + audit history.
- **PO:** `PO-DEMO-06` (`120 cartons`) | **ASN:** `ASN-DEMO-06` (`118 cartons`)
- **Case ID:** `CASE-RD-DEMO-06` | **Warehouse:** `WH-DEMO-01` (`SKU-DEMO-06`)
- **Expected Quantities:** Initial spoken `117`, Corrected final Physical `116`, Damaged `2`, Good `114`
- **Expected Result:** `PO vs ASN: 2 (DECLARED_SHIPMENT_SHORTAGE)`, `ASN vs Physical: 2 (RECEIVING_SHORTAGE)`, `Physical Damage: 2 (DAMAGED_CARTONS_REPORTED)`; commits **`+114 AVAILABLE / +2 QUALITY_HOLD / 0 MISSING`**.

#### 2. Before Starting
- Browser Window 1 (Normal) logged in as `operator@resolvedock.demo` on `/receiving`.
- Select **`[RD-DEMO-06] Combined Discrepancy & Damage — Master Cartons (Main Demo) (120 cartons · 1 case)`**.
- Verify dark header: **`PO Ordered: 120 cartons`**, **`ASN Declared: 118 cartons`**, **`Active Case: CASE-RD-DEMO-06`**, **`v1`**, **`OPEN`**, manual inputs blank.
- Have `docs/sample-evidence/rd_demo_06_damaged_cartons_sample.png` ready on Desktop/folder.

#### 3. Exact Operator Instructions

| Step | When | Where | What to click | What to type | What to say (Hindi/English) | Expected screen response |
|---|---|---|---|---|---|---|
| 1 | Starting Scenario 6 | Receiving header | Confirm `RD-DEMO-06` & `CASE-RD-DEMO-06` selected | — | *(brief narration)* "PO ordered 120, supplier ASN declared 118. Now the worker starts live voice." | `120 cartons`, `118 cartons`, `CASE-RD-DEMO-06 (v1 · OPEN)`. |
| 2 | Starting voice | Sticky bar or Voice card | **`Start Voice Session`** | — | — | `WS: connected`, `Mic: granted`. |
| 3 | Session ready | Hands-free mic | — | — | 🎤 **Speak Part 1:** *"Is PO ke against 117 cartons aaye hain."* *(Note: Scenario 6 carries the same 120/118 -> 116/2 story under PO `RD-DEMO-06` in isolated `WH-DEMO-01`.)* | `Operator speaking...` lights up; transcript captures initial `117`. |
| 4 | **PAUSE 1–2 sec** | Hands-free mic | — | — | 🎤 **Speak Correction:** *"Ek second, ruko, ek carton double count ho gaya. Actual 116 hain, aur 2 cartons damaged hain."* | Transcript captures correction; `ResolveDock speaking...` reads back **`116 physical, 2 damaged`** and asks to confirm. |
| 5 | Upload photo before confirming | Right column Photo panel | Follow **Section 4 Photo Evidence** (`rd_demo_06_damaged_cartons_sample.png`) | Caption: `2 crushed master cartons` | *(Wait for upload success)* | Green GCS success banner + SHA-256 + WS system line `Uploaded photo evidence EVD-... attached to session.` |
| 6 | Confirm observation | Hands-free mic | — | — | 🎤 **Speak Confirmation:** *"Haan, 116 physical aur 2 damaged bilkul sahi hai. Submit kar do."* | Transcript shows `Backend persisted observation #1 (v2): 116 physical, 2 damaged, 114 good.` Right panel fills cleanly! Case becomes `PENDING_REVIEW`, `v2`. |
| 7 | Done receiving | Sticky bar / Top-right | **`Stop Voice Session`**, then **`Sign Out`** | — | — | Clean sign-out to `/login`. |

#### 4. Photo Evidence Instructions
1. Under **Damage Photo Evidence (Private GCS)**, click **`Choose File`**.
2. Pick `C:\Program Files\BlackMatter\HellRaiser\resolvedock\docs\sample-evidence\rd_demo_06_damaged_cartons_sample.png`.
3. Show the yellow notice: **`Local preview only (...) — NOT uploaded to GCS yet`**.
4. Type optional caption: `2 crushed master cartons on dock`.
5. Click **`Upload Evidence Photo`**.
6. Verify green message: **`Uploaded to private GCS: EVD-... (3264 bytes, SHA-256 ...)`** and thumbnail under **Saved GCS Evidence (1)**.

#### 5. Expected Reconciliation
- **Ordered:** `120` | **ASN Declared:** `118` | **Physical:** `116` | **Damaged:** `2` | **Good:** `114`
- **1. PO vs ASN Variance:** `2` (`DECLARED_SHIPMENT_SHORTAGE`) — separate doc investigation
- **2. ASN vs Physical Discrepancy:** `2` (`RECEIVING_SHORTAGE`) — separate dock investigation, **0 missing stock**
- **3. Physical Damage:** `2` (`DAMAGED_CARTONS_REPORTED`) — routed to `QUALITY_HOLD`, photos are supporting evidence only, **zero liability inferred**

#### 6. Supervisor Instructions
1. Open **Incognito Browser Window 2**, go to `http://localhost:3000/login`, sign in as `supervisor@resolvedock.demo` + `[ENTER SUPERVISOR PASSWORD]`.
2. On `/supervisor`, point out **`Live Warehouse Balance (WH-DEMO-01 / SKU-DEMO-06): AVAILABLE: 0 cartons, QUALITY_HOLD: 0 cartons, MISSING: 0 cartons`**.
3. Click **`CASE-RD-DEMO-06`** (`PENDING_REVIEW`, `v2`).
4. Review **Section A** (`120 / 118 / 116 / 2 / 114` + all 3 separate discrepancy cards), **Section B** (voice transcript & source `VOICE_GEMINI`), **Section C** (private GCS photo + SHA-256), **Section D** (`+114 AVAILABLE`, `+2 QUALITY_HOLD`, `0 MISSING`).
5. Type Supervisor Note: `Verified 116 physical cartons and 2 damaged cartons with private GCS photo against ASN-DEMO-06.`
6. Click **`Approve Receiving Exception (v2)`** -> point out *"bound to case_version v2"* -> click **`Confirm APPROVED`**.
7. Verify green banner **`Recorded APPROVED (APR-...) bound to case version v2`** stays visible!
8. Scroll to dark **"Approved for Commit"** box -> point out **`Idempotency Key`** -> click **`Commit Inventory Transaction`** -> click **`Execute Inventory Commit`**.
9. Verify green **`COMMIT SUCCESSFUL`** receipt showing `+114 AVAIL / +2 HOLD / 0 MISSING` and `Balance Before -> After: (0/0) -> (114/2)`.
10. Scroll to top dark banner: balance is now **`AVAILABLE: 114 cartons, QUALITY_HOLD: 2 cartons, MISSING: 0 cartons`**.
11. Press **`F5`** (browser reload) -> re-verify **`114 / 2 / 0`** (does not duplicate movement!).
12. Click **`Open in Cases & Audit view →`** (at bottom of review panel) to inspect the complete chronological audit trail (`/cases?caseId=CASE-RD-DEMO-06`).

#### 7. Recording Instructions
- Keep `/supervisor` visible long enough to read all 3 discrepancy cards clearly (don't rush).
- Pause 2 seconds on the green `COMMIT SUCCESSFUL` receipt, 2 seconds on the top `114 / 2 / 0` balance after pressing `F5`, and 3 seconds on the `/cases` Audit Timeline before ending.
- **Do NOT show:** passwords, PowerShell terminals, Firebase Console, or browser DevTools (`F12`).

#### 8. Troubleshooting
- *Mic permission denied:* Lock icon in address bar -> Allow Mic -> refresh page -> re-select `RD-DEMO-06`.
- *Voice drops (`WS: error`):* Click **`Reconnect`** (sticky bar or voice card). **Fallback 1:** type Hinglish turn into **`Type Hinglish/English turn...`** -> **Send** *(explicitly note this proves WS + Gemini NLU only, **not** physical microphone speech)*. **Fallback 2:** use **Manual Observation Confirmation (Fallback)** entering `116` and `2` *(explicitly disclose this only proves backend reconciliation, not Gemini Live)*.
- *Stale `409` warning during Approval:* Means another observation updated the case version; click Refresh / review the new `v3` values, then Approve `v3`.
- *Network glitch on Commit:* Wait cleanly — ResolveDock automatically checks the existing commit receipt and reuses the same `idempotency_key` so stock is never double-counted.

---

## Section 8 — Recommended Recording Order & Timing Plan

Record in **two separate sessions** (do not cram 6 scenarios into one 25-minute pitch video!):

1. **Main Pitch Video (`01_ResolveDock_Main_Demo_RD_DEMO_06.mp4` — ~6–8 minutes):**
   - Brief Intro on `/` (`0:45`) -> Worker `RD-DEMO-06` voice + correction + photo + observation save (`3:30`) -> Sign Out -> Supervisor Incognito review + version-bound Approve + Idempotent Commit + `F5` check + `/cases` Audit Timeline (`3:00`).
2. **All-Six Trial Run (`02_ResolveDock_All_Six_Scenarios_Trials.mp4` — optional or pre-check):**
   - Walk through `RD-DEMO-01` -> `RD-DEMO-02` -> `RD-DEMO-03` -> `RD-DEMO-04` -> `RD-DEMO-05` -> `RD-DEMO-06` sequentially. Because every scenario has its own isolated balance `WH-DEMO-01__SKU-DEMO-01..06`, all six end with clean exact balances!

Full shot-by-shot narration & timing: [`docs/RESOLVEDOCK_DEMO_RECORDING_SHOTLIST.md`](./RESOLVEDOCK_DEMO_RECORDING_SHOTLIST.md).

---

## Section 9 — Reset, Reuse & Case Lifecycle Policy

> **WARNING — CUMULATIVE INVENTORY ON REPEAT RUNS (READ THIS CAREFULLY):**  
> ResolveDock stores inventory per `(warehouse_id, sku)`. If `CASE-RD-DEMO-06` (`WH-DEMO-01 / SKU-DEMO-06`) has **already been committed** (`114 AVAILABLE / 2 QUALITY_HOLD`), clicking **`New Receiving Case`** on `PO-DEMO-06` creates a brand-new `OPEN` case (`v1`) — **it does NOT reset `SKU-DEMO-06` back to `0/0/0`!** If you commit a second run on `PO-DEMO-06`, the balance will **add cumulatively** (for example `114 + 114 = 228 AVAILABLE` and `2 + 2 = 4 QUALITY_HOLD`).  
> - **For a clean `0/0/0` repeat run:** Do **not** create new SKU/PO documents manually or delete committed cases. Ask the developer to provision a new isolated demo SKU/PO fixture (or approve a targeted reset before final stage capture).

### Rules You MUST Follow
- **Never delete cases, observations, photos, approvals, or audit events after a trial.**
- **Never run `seed_demo.py --mode reset-demo --confirm-reset --purge-demo-cases`** without explicit approval from the project owner.
- **Preserve `CASE-PO-7842-c8dbdda8`** (`PO-7842` baseline rehearsal case on `WH-BLR-01`).
- **A `COMMITTED` case is finished and immutable.** You cannot add new observations or commit it again.
- **Developer-only first-time provisioning:** `seed_demo_scenarios.py --create` was already run additively once; `--status` is safe and read-only anytime.

### Understanding Terms
- **First-time provisioning:** Developer runs `seed_demo_scenarios.py --create` once to seed `WH-DEMO-01`, `PO-DEMO-01..06`, `ASN-DEMO-01..06`, balances, and initial `OPEN` cases.
- **Fresh unstarted scenario:** Provisioned case in **`OPEN`** status (`v1`, 0 observations) with **`0/0/0`** SKU balance.
- **Resuming an `OPEN` case:** Selecting a scenario in `/receiving` whose case is still `OPEN` (`v1`); an amber banner confirms it resumed cleanly.
- **Submitting an observation (`PENDING_REVIEW`):** Saving confirmed counts (`OPEN -> PENDING_REVIEW`, `v1 -> v2`, or `v2 -> v3` on correction).
- **Approving a case (`APPROVED`):** Supervisor authorizes that exact `case_version` (`PENDING_REVIEW -> APPROVED`); inventory balance is still `0/0/0`.
- **Committing inventory (`COMMITTED`):** Supervisor writes ledger movements once (`APPROVED -> COMMITTED`); balance updates atomically.
- **Cumulative repeated run:** Clicking **`New Receiving Case`** under a PO whose earlier case is already `COMMITTED`; preserves old case history and **adds** new committed stock onto that SKU's existing balance.

### Status Lookup Table (Real Backend Statuses)

| UI Status Badge | Meaning for Sristi | What Can You Do Next? |
|---|---|---|
| *(No cases listed under PO)* | No receiving case created yet for this PO | Click **`New Receiving Case`** on `/receiving` |
| **`OPEN`** (`v1`) | Fresh case, waiting for first worker count | Start Voice Session or Manual Observation on `/receiving` |
| **`PENDING_REVIEW`** (`v2+`) | Observation saved; waiting for Supervisor review | Add photo / correction on `/receiving`, OR Review & Approve on `/supervisor` |
| **`APPROVED`** | Current version approved; stock has NOT moved yet | Click **`Commit Inventory Transaction`** on `/supervisor` |
| **`COMMITTED`** | Inventory committed once; case is read-only | Inspect receipt & audit history (`/cases`); expect cumulative balance if creating a new case on same PO |
| **`REJECTED`** | Supervisor rejected that version; commit blocked | Operator may record a corrected observation (`PENDING_REVIEW`) or end the case |

---

## Section 9.5 — Honest Limitations & Untested Features (What Sristi Must Verify Live)

Be transparent with judges if asked:
- **Untested by automated checks before handover:** Because demo passwords are kept private by the project owner, **live authenticated browser login (`operator@resolvedock.demo` / `supervisor@resolvedock.demo`), physical headset microphone speech in Hinglish, audible Gemini 24kHz voice playback, barge-in interruption, live photo upload in browser, and multi-case switching in browser** were NOT executed by the automated tool — you will verify them during your rehearsal before recording!
- **Desktop-first only:** Tested on `1440x900`, `1280x800`, and `1024x768`. Mobile browsers require HTTPS for microphone access and are deferred post-hackathon.
- **Single-PO / Six-Scenario Sandbox:** `WH-DEMO-01 / SKU-DEMO-01..06` isolates all six scenarios cleanly from `WH-BLR-01 / PO-7842`. No live external ERP/WMS is connected.

---

## Section 10 — Printable Quick-Reference Checklists

### Operator Checklist
- [ ] Signed in as `operator@resolvedock.demo` (`OPERATOR` pill visible, `Supervisor Review` hidden)
- [ ] Correct scenario selected (`RD-DEMO-01` .. `RD-DEMO-06`)
- [ ] Correct PO Ordered & ASN Declared quantities visible
- [ ] `WS: connected` & `Mic: granted` confirmed
- [ ] Natural Hinglish quantities spoken (and correction spoken cleanly for Scenarios 5 & 6)
- [ ] Gemini read back the exact final counts; spoken confirmation given
- [ ] Damage photo uploaded from `docs/sample-evidence/` (for Scenarios 3 & 6)
- [ ] Persisted Observation & Reconciliation shows expected `Good` & `Damaged` split (`PENDING_REVIEW`)
- [ ] Signed out (`Sign Out`) cleanly before Supervisor session

### Supervisor Checklist
- [ ] Opened separate Incognito window & signed in as `supervisor@resolvedock.demo` (`SUPERVISOR` pill visible)
- [ ] Selected exact case (`CASE-RD-DEMO-01` .. `CASE-RD-DEMO-06`)
- [ ] Checked `Live Warehouse Balance (WH-DEMO-01 / SKU-DEMO-0X)` before commit
- [ ] Verified PO, ASN, Physical, Damaged, Good, and separated discrepancy cards (no inferred liability)
- [ ] Inspected Observation History transcript & Private GCS Photo Gallery + SHA-256
- [ ] Verified exact `case_version` (`v2`+) on `Approve Receiving Exception` -> confirmed green `Recorded APPROVED` banner
- [ ] Clicked `Commit Inventory Transaction` -> `Execute Inventory Commit` -> saw `COMMIT SUCCESSFUL` receipt
- [ ] Verified top balance updated & refreshed (`F5`) to confirm zero duplicate movement
- [ ] Opened `Cases & Audit` (`/cases`) and confirmed full timeline

### Recorder Checklist
- [ ] Browser at `1280x800` or `1440x900`, zoom `100%`, Windows Focus Assist ON
- [ ] Unrelated apps/tabs closed; no passwords or DevTools visible
- [ ] Headphones on; 10-second mic + system audio test recording verified
- [ ] Key transitions captured calmly with 2-second pauses (voice transcript, photo green banner, approval, commit receipt, `F5` balance, audit timeline)
- [ ] Final MP4 file saved & playback-checked (`video + both voices audible`)
