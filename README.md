# ResolveDock

**Evidence-to-Resolution Orchestration for Warehouse Receiving Exceptions**

ResolveDock is a voice-and-visual agentic workflow automation system built for the **Build with Google Gemini Hackathon**. It complements an existing Warehouse Management System (WMS) — it is **not** a replacement WMS — by connecting Purchase Orders (POs), Supplier Advance Shipment Notices (ASNs), natural Hinglish/English operator voice reporting via Gemini Live, private damage photo evidence, version-bound supervisor approvals, and atomic, idempotent inventory commits into structured exception cases.

---

## 1. Problem Statement

On busy warehouse receiving docks, discrepancies — short shipments, damaged cartons, and miscounts — are frequently communicated verbally, written on loose paper slips, or messaged out-of-band. By the time a supervisor reviews the discrepancy:

- Exact counts and mid-count corrections are lost or disputed.
- Supplier ASN variances are mixed up with dock shortages or transit damage.
- Evidence photos circulate insecurely without checksums or version context.
- Inventory adjustments risk stale approvals or duplicate commits.

## 2. ResolveDock Solution

ResolveDock introduces **Evidence-to-Resolution Orchestration** across two role-separated workspaces backed by deterministic server-side rules:

1. **Voice-first intake without AI stock authority:** Workers report physical and damaged carton counts naturally in Hinglish or English over Gemini Live, including mid-sentence self-corrections. Gemini reads numbers back and requires explicit confirmation before saving an observation.
2. **Typed-turn & manual confirmation fallbacks:** Operators can always fall back to a live typed turn or a manual observation confirmation form if microphone audio is unavailable.
3. **Private, hash-verified photo evidence:** Damage photos are validated, hashed (`SHA-256`), and stored in a private Google Cloud Storage (GCS) bucket (`resolvedock-hackathon-evidence`) served only through authenticated backend endpoints.
4. **Independent variance separation:** The deterministic policy engine separates `PO vs ASN` variance from `ASN vs Physical` discrepancy and `Damaged` cartons (`QUALITY_HOLD`), never auto-assigning supplier or carrier blame.
5. **Version-bound supervisor governance & atomic commit:** Supervisors inspect all three sources, observation transcripts, and photo evidence on one screen, approve or reject a specific `case_version`, and execute an idempotent Firestore ledger commit (`AVAILABLE`, `QUALITY_HOLD`, `MISSING`).

## 3. Key Capabilities

- Live bidirectional audio streaming (`16 kHz` PCM input / `24 kHz` PCM output) and interruption handling (barge-in) via **Gemini Live (`gemini-3.8-live`)** on Vertex AI (`asia-south1`), plus push-to-talk noisy-dock mode and typed-turn fallback.
- Deterministic integer validation and reconciliation (`backend/app/services/policy_engine.py`).
- Append-only receiving observations and corrections linked by `supersedes_observation_id` and monotonic `case_version`.
- Stale-approval protection (`StaleApprovalError` if an observation changes after approval) and idempotent transactional commits (`commit_receipts/{idem_doc_id}`).
- Firebase Authentication (`Email/Password`) with server-controlled RBAC (`user_roles/{uid}`) separating `OPERATOR` and `SUPERVISOR`.
- Chronological application audit timeline (`/cases`) covering case creation, observations, evidence uploads, approvals/rejections, and inventory commits.

## 4. Flagship Warehouse Receiving Demo

### Core Baseline Scenario (`PO-7842`)

| Stage | Detail |
|---|---|
| Warehouse / SKU | `WH-BLR-01` / `SKU-001` |
| Purchase Order | `PO-7842` (`120` ordered cartons) |
| Supplier ASN | `ASN-7842` (`118` declared cartons) |
| Operator Hinglish Speech | Reports `117`, self-corrects to `116` physical cartons, `2` damaged cartons, then explicitly confirms |
| Deterministic Reconciliation | `PO vs ASN Variance = 2`, `ASN vs Physical Discrepancy = 2`, `Good = 114`, `Damaged = 2` |
| Supervisor Commit Result | `AVAILABLE: +114`, `QUALITY_HOLD: +2`, `MISSING: 0` |

### Six Isolated Recording Scenarios (`WH-DEMO-01`)

To support multi-scenario demonstrations without colliding balances, six isolated scenarios (`RD-DEMO-01` through `RD-DEMO-06`) exist in `WH-DEMO-01` (`SKU-DEMO-01`..`SKU-DEMO-06`), seeded via `backend/seed_demo_scenarios.py`:

- `RD-DEMO-01`: Clean Match (`120` ordered / `120` ASN / `120` physical / `0` damaged)
- `RD-DEMO-02`: Physical Shortage (`100` / `100` / `97` / `0`)
- `RD-DEMO-03`: Damaged Cartons (`80` / `80` / `80` / `3` + photo evidence)
- `RD-DEMO-04`: ASN Discrepancy (`150` / `148` / `148` / `0`)
- `RD-DEMO-05`: Voice Self-Correction (`100` / `100` / `100 -> 99` / `0`)
- `RD-DEMO-06`: Full End-to-End Multi-Exception (`120` / `118` / `117 -> 116` / `2` + photo evidence)

## 5. Architecture Overview

ResolveDock runs as a FastAPI backend (`backend/`) and a Next.js App Router frontend (`frontend/`), backed by Google Cloud services in `resolvedock-hackathon` (`asia-south1`).

See [`docs/architecture.md`](docs/architecture.md) for full component and transaction design details.

```text
Next.js UI (Operator / Supervisor / Cases)
   ├── HTTPS REST (Firebase Bearer ID Token) ──▶ FastAPI Backend
   └── WebSocket /api/v1/live/ws (Auth Frame + PCM Audio / Text)
                                                    ├── Vertex AI Gemini Live (gemini-3.8-live)
                                                    ├── Policy Engine & Transactional Ledger (Firestore)
                                                    ├── Firebase Admin Auth + Server RBAC (user_roles)
                                                    └── Private GCS Evidence Storage (SHA-256)
```

## 6. Gemini Live Integration

- **Transport:** Browser captures microphone audio via Web Audio API, downsamples to `16 kHz` 16-bit mono PCM (`audio/pcm;rate=16000`), and streams base64 frames over `/api/v1/live/ws`.
- **WebSocket Authentication:** First frame must be `{"type": "auth", "token": "<Firebase ID token>", "case_id": "..."}` within `WS_AUTH_TIMEOUT_SECONDS` (closes `4401`/`4403` on failure).
- **Audio Output & Barge-In:** Gemini returns `audio/pcm;rate=24000`, input/output transcriptions, and `interrupted` signals (`START_OF_ACTIVITY_INTERRUPTS`) so frontend playback halts immediately when the operator speaks.
- **Narrow Tool Boundary (`LiveToolExecutor`):** Gemini exposes only `submit_receiving_observation`, guarded by `case_id` lock, `expected_case_version` verification, deduplication, verified `evidence_ids`, and `LedgerService.add_observation`.
- **Guardrail:** Gemini never calculates final inventory totals, approves exceptions, or commits stock.

## 7. Backend Architecture (`backend/`)

- `app/api/`: HTTP endpoints (`auth.py`, `intake.py`, `cases.py`, `evidence.py`, `supervisor.py`, `deps.py`) and live voice WebSocket gateway (`live_ws.py`).
- `app/services/`: Deterministic validation/reconciliation (`policy_engine.py`), atomic Firestore ledger (`ledger.py`), repository abstractions (`firestore_repository.py`), private GCS handler (`evidence_storage.py`), Gemini Live adapter & tool executor (`gemini_live.py`, `live_session.py`), domain exceptions (`exceptions.py`).
- `app/security/`: Firebase ID token verification (`firebase_auth.py`) and server-side RBAC dependencies (`permissions.py`).
- `app/models/`: Pydantic v2 request/response and domain schemas (`schemas.py`).
- `Dockerfile`: Cloud Run–ready Python 3.12 non-root container (`PORT=8080`).

## 8. Frontend Architecture (`frontend/`)

Built with Next.js 15 App Router, React 19, TypeScript, Tailwind CSS v4, and Lucide icons:

- `/` — Operations overview & live backend health card (`BackendStatusCard`).
- `/login` — Firebase Email/Password sign-in with role-based redirect (`OPERATOR -> /receiving`, `SUPERVISOR -> /supervisor`).
- `/receiving` — Operator dock workspace with scenario/PO selector, case creation, Gemini Live voice & typed-turn panel, sticky bottom streaming controls + push-to-talk, private GCS photo upload & SHA-256 gallery, reconciliation summary, and manual confirmation fallback.
- `/supervisor` — `SUPERVISOR`-gated exception queue (`PENDING_REVIEW` prioritized), live `warehouse_id / sku` inventory balance banner, three-source comparison cards, observation transcript review, GCS photo gallery, version-bound approve/reject workflow, and idempotent commit flow.
- `/cases` — Searchable case browser, chronological append-only audit timeline, evidence gallery, and commit receipts.

## 9. Firestore Data Model (12 Collections)

| Collection | Document ID Pattern | Purpose |
|---|---|---|
| `warehouses` | `{warehouse_id}` | Warehouse metadata & timezone |
| `purchase_orders` | `{po_id}` | Immutable PO header (`ordered_qty`, `sku`) |
| `supplier_asns` | `{asn_id}` | Supplier ASN / delivery challan (`declared_qty`) |
| `receiving_cases` | `{case_id}` | Frozen PO/ASN snapshots, `case_version`, `status`, reconciliation, `commit_receipt_id` |
| `observations` | `OBS-{uuid}` | Append-only physical & damaged counts (`VOICE_GEMINI` / `MANUAL`), `supersedes_observation_id` |
| `evidence` | `EVD-{uuid}` | Private GCS metadata (`gcs_bucket`, `gcs_object_path`, `sha256`, `size_bytes`, `uploaded_by_uid`) |
| `supervisor_approvals` | `APR-{uuid}` | Version-bound `APPROVED` / `REJECTED` records with `reconciliation_snapshot` |
| `inventory_movements` | `MOV-{idem_doc_id}-{BUCKET}` | Immutable movement records (`AVAILABLE`, `QUALITY_HOLD`) written atomically |
| `inventory_balances` | `{warehouse_id}__{sku}` | Materialized inventory projection (`available_qty`, `quality_hold_qty`, `missing_qty`) |
| `commit_receipts` | `idem_{sha256(idempotency_key)[:32]}` | Deterministic idempotency receipt (`balance_before`, `balance_after`, `movement_ids`) |
| `audit_events` | `EVT-{uuid}` | Append-only application event timeline |
| `user_roles` | `{firebase_uid}` | Server-controlled RBAC (`OPERATOR` / `SUPERVISOR`, `active`, `email`) |

## 10. Authentication & Role Separation

- Clients authenticate directly with **Firebase Authentication (Email/Password)** and pass `Authorization: Bearer <Firebase ID token>`.
- FastAPI verifies tokens via Firebase Admin SDK (`check_revoked=True`) initialized with **Google Cloud Application Default Credentials (ADC)**.
- Roles (`OPERATOR`, `SUPERVISOR`) are resolved server-side from `user_roles/{uid}` (or verified server claims). Client-sent identity headers are ignored unless `ALLOW_TEST_IDENTITY_HEADERS=true` in non-production environments.
- Only `SUPERVISOR` actors can access `/supervisor` endpoints, record approvals/rejections, or trigger inventory commits (`403 Forbidden` for `OPERATOR`).

## 11. Evidence Storage & Audit Trail

- `POST /api/v1/cases/{case_id}/evidence` validates MIME type (`image/jpeg`, `image/png`, `image/webp`), magic bytes, and size (`<= 10 MB`), computes `SHA-256`, uploads privately to `gs://resolvedock-hackathon-evidence`, verifies existence, and records Firestore metadata + `EVIDENCE_UPLOADED` audit event.
- Photos have no public URLs; retrieval goes exclusively through authenticated `GET /api/v1/cases/{case_id}/evidence/{evidence_id}/content` (`Cache-Control: private, no-store`).
- Audit events are recorded chronologically in `audit_events` as an append-only application log (standard Firestore security rules apply; this prototype does not claim cryptographic ledger immutability or WORM/tamper-proof compliance storage).

## 12. Technology Stack

- **AI / Voice:** Vertex AI Gemini Live (`gemini-3.8-live`), `google-genai` SDK, Web Audio API (`PCM 16 kHz / 24 kHz`)
- **Backend:** Python 3.12, FastAPI, Pydantic v2, Uvicorn, Google Cloud Firestore, Google Cloud Storage, Firebase Admin SDK
- **Frontend:** Next.js 15, React 19, TypeScript, Tailwind CSS v4, Firebase JS SDK, Lucide React
- **Testing:** `pytest` (unit + Firestore/Firebase/GCS integration markers), Node native test runner (`--experimental-strip-types`), ESLint, `tsc`

## 13. Repository Structure

```text
resolvedock/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers & Gemini Live WebSocket
│   │   ├── models/         # Pydantic v2 domain & API schemas
│   │   ├── security/       # Firebase Admin token auth & RBAC
│   │   └── services/       # Policy engine, Firestore ledger, GCS & Gemini Live
│   ├── scripts/            # Gemini Live verification utility
│   ├── tests/              # Unit tests + optional GCP integration tests
│   ├── .env.example
│   ├── Dockerfile
│   ├── provision_users.py  # Firebase Auth + user_roles provisioning CLI
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── seed_demo.py        # Baseline PO-7842 seed / verify / safe reset CLI
│   └── seed_demo_scenarios.py # 6-scenario demo pack status & seed CLI
├── docs/
│   ├── architecture.md
│   ├── DEMO_SCRIPT_AND_USER_GUIDE.md
│   ├── RESOLVEDOCK_FINAL_DEMO_HANDOVER_AND_RECORDING_PLAYBOOK.docx
│   ├── RESOLVEDOCK_DEMO_CASE_CATALOG.docx
│   ├── RESOLVEDOCK_DEMO_RECORDING_SHOTLIST.docx
│   ├── RESOLVEDOCK_FINAL_HANDOVER_VALIDATION_REPORT.md
│   ├── audit-screenshots/
│   └── sample-evidence/
├── frontend/
│   ├── src/                # Next.js App Router pages, components, hooks, libs
│   ├── tests/              # Case isolation & demo-pack frontend unit tests
│   ├── .env.example
│   └── package.json
├── scripts/
│   └── setup-windows.ps1   # Local Windows setup script
├── .gitignore
└── README.md
```

## 14. Local Setup Instructions

### Prerequisites

- **Python 3.12** (`py -3.12`)
- **Node.js 22 LTS** & `npm`
- **Git**
- **Google Cloud CLI (`gcloud`)** authenticated with Application Default Credentials (`gcloud auth application-default login`) targeting `resolvedock-hackathon`

### Automated Setup (Windows PowerShell)

```powershell
.\scripts\setup-windows.ps1
```

This creates `backend\.venv`, installs `backend\requirements.txt`, runs `npm install` in `frontend\`, and initializes `backend\.env` and `frontend\.env.local` from their `.env.example` templates if missing.

## 15. Environment Configuration

Copy the tracked example files (never commit `backend/.env` or `frontend/.env.local`):

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
```

- **Backend (`backend/.env`):** Uses `GCP_PROJECT_ID`, `GCP_REGION`, `FIRESTORE_DATABASE`, `GCS_EVIDENCE_BUCKET`, `GEMINI_LIVE_MODEL`, and local server/CORS settings. Authentication relies on `gcloud auth application-default login` locally (no service-account JSON key files).
- **Frontend (`frontend/.env.local`):** Copy Firebase Web App config (`NEXT_PUBLIC_FIREBASE_API_KEY`, `NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN`, `NEXT_PUBLIC_FIREBASE_PROJECT_ID`, `NEXT_PUBLIC_FIREBASE_APP_ID`, etc.) from **Firebase Console -> Project Settings -> General -> Your apps -> Web app**.

## 16. Running Backend and Frontend

Open two terminal windows inside `resolvedock\`:

**Terminal 1 — Backend (FastAPI):**

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Verify health: `http://127.0.0.1:8000/api/v1/health`

**Terminal 2 — Frontend (Next.js):**

```powershell
cd frontend
npm run dev
```

Or run a production build locally (`npm run build; npm run start`) on `http://localhost:3000`.

## 17. Testing Instructions

### Non-Destructive Checks (No Cloud Writes)

```powershell
# Backend isolated unit tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v -m "not integration"

# Read-only demo scenario status check (reads Firestore, makes no writes)
.\.venv\Scripts\python.exe seed_demo_scenarios.py --status

# Frontend lint, typecheck, unit tests & production build
cd ..\frontend
npm run lint
npm run typecheck
node --experimental-strip-types --test tests/phase_7_7_case_isolation.test.mjs tests/demo_pack_selection.test.mjs
npm run build
```

### Optional Cloud Integration Tests (Writes Isolated Test Fixtures & Cleans Up)

Requires active ADC credentials (`gcloud auth application-default login`) and `NEXT_PUBLIC_FIREBASE_API_KEY` in `frontend/.env.local`:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v -m integration
```

## 18. Demo Walkthrough & Handover Package

The repository includes an audited, self-contained demo & recording handover package in `docs/`:

- **Primary Handover Playbook:** [`docs/RESOLVEDOCK_FINAL_DEMO_HANDOVER_AND_RECORDING_PLAYBOOK.docx`](docs/RESOLVEDOCK_FINAL_DEMO_HANDOVER_AND_RECORDING_PLAYBOOK.docx)
- **Six-Scenario Matrix:** [`docs/RESOLVEDOCK_DEMO_CASE_CATALOG.docx`](docs/RESOLVEDOCK_DEMO_CASE_CATALOG.docx)
- **Recording Shotlist:** [`docs/RESOLVEDOCK_DEMO_RECORDING_SHOTLIST.docx`](docs/RESOLVEDOCK_DEMO_RECORDING_SHOTLIST.docx)
- **Handover Audit Verdict:** [`docs/RESOLVEDOCK_FINAL_HANDOVER_VALIDATION_REPORT.md`](docs/RESOLVEDOCK_FINAL_HANDOVER_VALIDATION_REPORT.md)
- **Live `PO-7842` Demo Guide:** [`docs/DEMO_SCRIPT_AND_USER_GUIDE.md`](docs/DEMO_SCRIPT_AND_USER_GUIDE.md)

Read-only status checks (`seed_demo_scenarios.py --status`, `seed_demo.py --mode verify`) inspect provisioned cases without mutating Firestore. Avoid destructive resets during recording unless specifically re-initializing the baseline.

## 19. Known Limitations & Honest Verification Status

### Implemented & Verified
- **Backend deterministic policy engine, ledger transactions, RBAC, GCS validation & Gemini tool executor:** Implemented and covered by automated unit tests (`-m "not integration"`) and earlier integration runs against `resolvedock-hackathon` (see `docs/phase7-e2e-validation-report.md`).
- **Frontend build, lint, TypeScript types, case-isolation & demo-pack selection logic:** Verified locally via ESLint, `tsc --noEmit`, Node tests, and `next build`, plus unauthenticated route/health browser smoke checks documented in `docs/PHASE_7_8_FINAL_ACCEPTANCE_AND_DEMO_READINESS_REPORT.md`.

### Explicit Boundaries & Untested Areas
- **No external WMS/ERP connectors:** POs, ASNs, and balances live in ResolveDock's seeded Firestore collections for this hackathon POC.
- **No verified production deployment:** Although a Cloud Run–ready `backend/Dockerfile` exists, ResolveDock is tested locally and has not been validated as a deployed multi-user production service.
- **Physical microphone audio & barge-in (`NOT TESTED` by automation):** End-to-end live microphone Hinglish speech capture across `RD-DEMO-01`..`06` and barge-in interruption require human headset testing in a live browser session before recording.
- **Post-Phase-7.7 authenticated multi-scenario UI walkthrough (`NOT TESTED` on seeded `RD-DEMO-01`..`06`):** Preserved intentionally at `OPEN v1 / 0/0/0` prior to handover so demo baselines remain clean.
- **No AI-autonomous approvals or commits:** Gemini cannot approve exceptions or mutate inventory; only authenticated `SUPERVISOR` actors trigger deterministic ledger commits.
- **Application audit log only:** `audit_events` is append-only in application logic rather than an immutable cryptographic/WORM ledger.

## 20. Security Considerations

- **Never commit secrets:** `.env`, `.env.local`, `.env.*` (except `!.env.example`), `*.key`, `*.pem`, `*service-account*.json`, and `*credentials*.json` are ignored by `.gitignore`.
- **No service-account JSON keys:** Local development uses `gcloud auth application-default login` (ADC); Cloud Run uses an attached IAM service account.
- **Firebase client config:** `NEXT_PUBLIC_FIREBASE_*` keys are public Firebase web client identifiers; protection relies on Firebase Auth + server-side `user_roles/{uid}` RBAC + backend token verification (`check_revoked=True`) + private GCS access.
- **No hardcoded demo passwords:** Passwords for `operator@resolvedock.demo` and `supervisor@resolvedock.demo` are omitted from source code and handover documents.
- **Test header safeguard:** Ensure `ALLOW_TEST_IDENTITY_HEADERS=false` in all shared/cloud environments (strictly ignored when `ENVIRONMENT=production`).
