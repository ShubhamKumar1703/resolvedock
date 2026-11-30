# ResolveDock — Demo Recording Shot List & Master Timing Plan

**Target Recorder:** Sristi  
**Recommended Format:** Desktop-First (`1280x800` or `1440x900` in Chrome or Edge at `100%` zoom)  
**Recommended Primary Video:** Short Intro + Full End-to-End **Scenario 6 (`RD-DEMO-06` — Combined Discrepancy & Damage)** (~6–8 minutes total)  
**Detailed Instructions:** See [`docs/RESOLVEDOCK_DEMO_HANDOVER_AND_RECORDING_PLAYBOOK.md`](./RESOLVEDOCK_DEMO_HANDOVER_AND_RECORDING_PLAYBOOK.md)

---

## 1. Main Video Shot List (Recommended Single Recording)

| Shot # | Est. Time | Screen / Route | What Screen Shows | Narration & Spoken Action | Required Visual Proof | Omit / Hide |
|---|---|---|---|---|---|---|
| **1** | `0:00 – 0:45` | **Overview** (`http://localhost:3000`) | Hero banner (`RESOLVEDOCK · LIVE OPERATIONS`), green `Online · ResolveDock API v0.1.0`, 3 workspace cards | Explain problem (dock shouts/paper) & non-WMS design (Firestore-backed adapter, AI captures observations, humans commit stock). | Green `Online` health badge | DevTools, personal tabs, Windows notifications |
| **2** | `0:45 – 1:15` | **Login** (`/login` in Normal Browser) | `Sign in to ResolveDock`, email `operator@resolvedock.demo` | Explain role-based Firebase Auth verified on backend. Click `Sign In`. | Auto-landing on `/receiving`, **`Supervisor Review` hidden** in header, `OPERATOR` badge + `Sign Out` visible | **NEVER show password typing clearly or paste passwords in public notes** |
| **3** | `1:15 – 2:00` | **Receiving Dock** (`/receiving`) | Scenario dropdown (`[RD-DEMO-06] ...`), `PO Ordered: 120 cartons`, `ASN Declared: 118 cartons`, `CASE-RD-DEMO-06` (`OPEN`, `v1`), **blank** manual quantity fields | Point out 120 PO vs 118 ASN gap, confirm `CASE-RD-DEMO-06` selected & `OPEN` (`v1`). | `PO Ordered: 120`, `ASN Declared: 118`, `v1`, `OPEN` | Do not open unrelated PO-7842 rehearsal case unless intentional |
| **4** | `2:00 – 3:45` | **Gemini Live Voice Session** (`/receiving`, left column + sticky bar) | `WS: connected`, `Mic: granted`, `Operator speaking...`, live transcript bubbles, `ResolveDock speaking...` | Click **Start Voice Session**. Speak Hinglish first count (`"Is PO ke against 117 cartons aaye hain"`), pause 1–2s, self-correct (`116` + `2 damaged`), listen to Gemini read-back, speak `"Haan, 116 physical aur 2 damaged bilkul sahi hai. Submit kar do."` *(Note: typed-turn fallback is WS-only and never proves physical mic speech.)* | Transcript updates + Gemini audio reply + system line `Backend persisted observation #1 (v2)...` + right-hand Reconciliation `116 / 2 / 114` | Mute/avoid speaker echo (use headphones!) |
| **5** | `3:45 – 4:30` | **Damage Photo Evidence** (`/receiving`, right column) | Local amber preview (`NOT uploaded to GCS yet`), optional caption, green `Uploaded to private GCS: EVD-... SHA-256 ...`, thumbnail | Pick `rd_demo_06_damaged_cartons_sample.png`, point out amber local-only notice, click `Upload Evidence Photo`. Explain private GCS + SHA-256 + non-liability rule. Click **`Sign Out`** (or keep Window 1 cleanly aside). | Green GCS confirmation + SHA-256 hash + thumbnail | Any personal desktop folders |
| **6** | `4:30 – 5:15` | **Supervisor Login & Queue** (`/login` -> `/supervisor` in **Incognito Window**) | `SUPERVISOR` badge, `Warehouse Receiving Exceptions`, **Live Warehouse Balance (`WH-DEMO-01 / SKU-DEMO-06`): `0 AVAILABLE / 0 QUALITY_HOLD / 0 MISSING`**, `CASE-RD-DEMO-06` (`PENDING_REVIEW`) | Sign in as `supervisor@resolvedock.demo`, point to **0/0/0** isolated balance, click `CASE-RD-DEMO-06`. | `PENDING_REVIEW` row + `0 / 0 / 0` balance before approval | Switch cleanly to Incognito without exposing password |
| **7** | `5:15 – 6:15` | **Supervisor Case Review Panel** (`/supervisor`) | **A.** 3-Source Comparison (`120 / 118 / 116 / 2 / 114`) + 3 separate cards (`PO-ASN: 2`, `ASN-Phys: 2`, `Damage: 2`); **B.** Hinglish transcript; **C.** GCS photo gallery; **D.** Proposed movements | Zoom briefly or scroll steadily through A → B → C → D. Point out that variances are kept separate, zero liability inferred, and nothing committed yet. | All 3 discrepancy cards + Hinglish quote + private photo thumbnail + `Proposed Inventory Movements` | Wait patiently; don't rush scrolling |
| **8** | `6:15 – 7:15` | **Approve & Atomic Commit** (`/supervisor`) | Note input -> **Approve Receiving Exception (v2)** -> confirmation dialog -> **Confirm APPROVED** -> green persistent banner -> **Commit Inventory Transaction** -> **Execute Inventory Commit** | Narrate version-bound approval (`v2`) and `idempotency_key` safety. Execute Commit. Scroll up to top dark banner showing **`AVAILABLE: 114 cartons`, `QUALITY_HOLD: 2 cartons`, `MISSING: 0 cartons`**. Refresh page (`F5`) once to show balance remains `114 / 2 / 0` (no duplicate movement). | Green `Recorded APPROVED`, green `COMMIT SUCCESSFUL` receipt, updated `114 / 2 / 0` header balance after refresh | Do not alter ledger |
| **9** | `7:15 – 8:00` | **Cases & Audit** (`/cases?caseId=CASE-RD-DEMO-06`) | Chronological audit timeline (`CASE_CREATED` -> `OBSERVATION_ADDED` -> `EVIDENCE_UPLOADED` -> `APPROVAL_GRANTED` -> `INVENTORY_COMMITTED`), receipt, photo gallery | Close with concise summary: Hinglish voice -> private photo -> deterministic 3-way split -> human approval -> idempotent commit -> full audit history (never claim tamper-proof). | Full audit timeline & commit receipt | Any terminal windows |

---

## 2. Optional Companion Trial Matrix (Running All 6 Scenarios Safely)

Do **not** cram all 6 into the main hackathon pitch video unless you record a separate appendix clip. Run all 6 cleanly as trials in order:

| Trial # | Scenario | Key Proof Point | Photo Upload? | Expected Final Balance (`WH-DEMO-01 / SKU-DEMO-0X`) |
|---|---|---|---|---|
| **1** | `RD-DEMO-01` (Normal Receipt) | Clean `120 / 120 / 120 / 0` happy path | No | `120 AVAILABLE / 0 QUALITY_HOLD / 0 MISSING` |
| **2** | `RD-DEMO-02` (Physical Shortage) | `100` PO / `100` ASN / `97` received (`RECEIVING_SHORTAGE = 3`, `0 MISSING` in ledger) | No | `97 AVAILABLE / 0 QUALITY_HOLD / 0 MISSING` |
| **3** | `RD-DEMO-03` (Damaged Cartons) | `80 / 80 / 80` with `3` damaged + sample photo (`rd_demo_03_damaged_cartons_sample.png`) | **Yes** | `77 AVAILABLE / 3 QUALITY_HOLD / 0 MISSING` |
| **4** | `RD-DEMO-04` (ASN Discrepancy) | `150` PO vs `148` ASN vs `148` physical (`DECLARED_SHIPMENT_SHORTAGE = 2`, `0 MISSING`) | No | `148 AVAILABLE / 0 QUALITY_HOLD / 0 MISSING` |
| **5** | `RD-DEMO-05` (Voice Correction) | Mode A: `100 -> pause -> 99` before save (`1` obs, `v2`); or Mode B: `#1=100` then `#2 CORRECTION=99` (`v3`) | No | `99 AVAILABLE / 0 QUALITY_HOLD / 0 MISSING` |
| **6** | `RD-DEMO-06` (Combined Exception) | **Main Video:** `120` PO / `118` ASN / `117 -> 116` physical / `2` damaged + photo | **Yes** | `114 AVAILABLE / 2 QUALITY_HOLD / 0 MISSING` |

**File Naming Suggestion:**
- `01_ResolveDock_Main_Demo_RD_DEMO_06.mp4`
- `02_ResolveDock_All_Six_Scenarios_Trials.mp4` *(optional appendix)*
