# ResolveDock Architecture Overview (Phases 1–4)

## Isolation & Workspace Boundaries

All application source code, dependencies, tests, scripts, and Git history live exclusively inside `HellRaiser/resolvedock/`. Existing hackathon presentation files at `HellRaiser/` remain untouched.

## System Architecture

- **Frontend (`frontend/`)**: Next.js App Router, TypeScript, Tailwind CSS, Lucide icons, Firebase Auth client, Web Audio API & WebSocket client for Gemini Live.
  - Operator workspace (`/receiving`): PO #7842 / ASN-7842 receiving, Gemini Live Hinglish voice & text fallback, private GCS photo upload & preview, manual confirmation fallback, and committed receipt confirmation.
  - Supervisor workspace (`/supervisor`): Role-gated (`SUPERVISOR`) exception queue, live `WH-BLR-01 / SKU-001` balance, three-source PO/ASN/Physical comparison, append-only observation history, private GCS photo gallery, version-bound approval/rejection, and idempotent transactional inventory commit.
  - Case detail & audit trail (`/cases`): Searchable case list, chronological append-only application audit timeline, evidence artifacts, and commit receipts.
  - Authentication (`/login`): Firebase Email/Password sign-in.
- **Backend (`backend/`)**: Python 3.12, FastAPI, Pydantic v2, Google Cloud Firestore, Google Cloud Storage, Firebase Admin SDK, Google Gen AI SDK.
  - `app/api/`: Route modules (`auth.py`, `intake.py`, `cases.py`, `evidence.py`, `live_ws.py`, `supervisor.py`, `deps.py`)
  - `app/services/`: Core logic (`policy_engine.py`, `ledger.py`, `firestore_repository.py`, `evidence_storage.py`, `gemini_live.py`, `live_session.py`, `exceptions.py`)
  - `app/security/`: Authentication & RBAC (`firebase_auth.py`, `permissions.py`)
  - `app/models/`: Pydantic domain & API schemas (`schemas.py`)
- **Cloud Infrastructure (`resolvedock-hackathon`, `asia-south1`)**:
  - Cloud Run (backend container with runtime service account `resolvedock-backend@resolvedock-hackathon.iam.gserviceaccount.com`)
  - Firestore Native `(default)`
  - Private GCS evidence bucket `gs://resolvedock-hackathon-evidence`
  - Firebase Authentication (Email/Password + backend-verified roles)

## Firestore Data Model (11 Collections)

| Collection | Document ID Pattern | Purpose |
| :--- | :--- | :--- |
| `warehouses` | `{warehouse_id}` (e.g. `WH-BLR-01`) | Warehouse metadata & timezone |
| `purchase_orders` | `{po_id}` (e.g. `PO-7842`) | Immutable PO master record (`ordered_qty = 120`) |
| `supplier_asns` | `{asn_id}` (e.g. `ASN-7842`) | Immutable Supplier ASN / delivery challan (`declared_qty = 118`) |
| `receiving_cases` | `{case_id}` | Case header with frozen `po_snapshot`, `asn_snapshot`, `case_version`, `status`, latest reconciliation, and `commit_receipt_id` |
| `observations` | `OBS-{uuid}` | Append-only receiving counts & corrections linked to `case_id`, `case_version`, and `supersedes_observation_id` |
| `evidence` | `EVD-{uuid}` | Private GCS photo evidence metadata (`gcs_bucket`, `gcs_object_path`, `sha256`, `size_bytes`, `uploaded_by_uid`) |
| `supervisor_approvals` | `APR-{uuid}` | Version-bound supervisor `APPROVED` / `REJECTED` decisions with `reconciliation_snapshot` |
| `inventory_movements` | `MOV-{idem_doc_id}-{BUCKET}` | Immutable movement records (`AVAILABLE`, `QUALITY_HOLD`) written atomically on commit |
| `inventory_balances` | `{warehouse_id}__{sku}` (e.g. `WH-BLR-01__SKU-001`) | Materialized stock balance projection (`available_qty`, `quality_hold_qty`, `missing_qty`) |
| `commit_receipts` | `idem_{sha256(idempotency_key)[:32]}` | Deterministic idempotency record & commit receipt (`balance_before`, `balance_after`, `movement_ids`) |
| `audit_events` | `EVT-{uuid}` | Append-only audit events (`CASE_CREATED`, `OBSERVATION_ADDED`, `OBSERVATION_CORRECTED`, `CASE_VERSION_INCREMENTED`, `APPROVAL_GRANTED`, `APPROVAL_REJECTED`, `INVENTORY_COMMITTED`) |
| `user_roles` | `{firebase_uid}` | Server-controlled RBAC role assignments (`OPERATOR` / `SUPERVISOR`, `active`, `email`) |

## Deterministic Reconciliation & Transaction Safety

1. **Deterministic Policy Engine (`policy_engine.py`)**:
   - Validates strict non-negative integers (`bool`, `float`, `str`, `None`, negatives, and `damaged_qty > physical_qty` are rejected).
   - Computes `po_asn_variance = ordered_qty - asn_declared_qty`, `asn_receipt_discrepancy = asn_declared_qty - physical_qty`, and `good_qty = physical_qty - damaged_qty`.
   - Proposes `AVAILABLE: +good_qty`, `QUALITY_HOLD: +damaged_qty`, `MISSING: 0`.
   - Separates PO-vs-ASN and ASN-vs-receipt variances as independent investigation items without concluding supplier or carrier liability.
2. **Case Versioning & Stale Approval Prevention (`ledger.py`)**:
   - Every observation or correction is append-only and increments `case_version` inside a Firestore transaction.
   - Supervisor approvals bind `approval_id` to the exact `case_version`. Any subsequent case edit bumps `case_version`, making prior approvals stale (`StaleApprovalError` on commit).
3. **Atomic & Idempotent Inventory Commit (`ledger.py`)**:
   - Executes inside a Firestore transaction with all reads performed strictly before all writes.
   - Checks `commit_receipts/{idem_doc_id}` first; retries with the same `idempotency_key` for the same `case_id` return the existing `CommitReceipt` (`idempotent_replay=True`) without duplicating movements or balances.
   - Reuses of an `idempotency_key` across different cases raise `IdempotencyConflictError`.
   - Failed validations abort before any writes so no partial inventory state can persist.

## Gemini Live Voice Gateway & Private GCS Evidence (Phase 6)

- **Gemini Live (`gemini-3.8-live` on `asia-south1`)**:
  - Browser captures microphone audio via Web Audio API, downsamples to 16kHz 16-bit mono PCM (`audio/pcm;rate=16000`), and streams base64 frames over `/api/v1/live/ws`.
  - First WebSocket frame must authenticate with `{"type": "auth", "token": "<Firebase ID token>", "case_id": "..."}` (`4401`/`4403` on failure).
  - Gemini Live returns `audio/pcm;rate=24000`, streaming input/output transcriptions, and `interrupted` signals (`START_OF_ACTIVITY_INTERRUPTS`) that stop browser playback immediately.
  - Exposes a single narrow tool: `submit_receiving_observation`, guarded by `LiveToolExecutor` (deduplication, `case_id` + `expected_case_version` checks, verified `evidence_ids`, deterministic `LedgerService.add_observation`).
- **Private GCS Photo Evidence (`gs://resolvedock-hackathon-evidence`)**:
  - Multipart upload (`POST /api/v1/cases/{case_id}/evidence`) validates MIME type (`image/jpeg`, `image/png`, `image/webp`), magic bytes, and size (`<= 10 MB`), computes SHA-256, uploads privately via ADC/SA, verifies blob existence, stores Firestore metadata, and appends `EVIDENCE_UPLOADED` to `audit_events`.
  - Photos are streamed only through the authenticated `GET /api/v1/cases/{case_id}/evidence/{evidence_id}/content` endpoint (`Cache-Control: private, no-store`).

## Security Boundaries

- **Firebase Authentication & Server-Side RBAC**:
  - Frontend signs in via Firebase Authentication (`Email/Password`) and sends `Authorization: Bearer <Firebase ID token>` to all protected API routes.
  - Backend verifies tokens via Firebase Admin SDK (`check_revoked=True`) initialized with ADC (never service-account JSON keys).
  - Roles (`OPERATOR`, `SUPERVISOR`) are resolved strictly from server-controlled `user_roles/{uid}` Firestore documents (or verified server-signed custom claims). Client headers cannot grant or elevate roles, and `ALLOW_TEST_IDENTITY_HEADERS` is strictly ignored when `ENVIRONMENT=production`.
- Gemini handles conversational interpretation and read-back only; it never performs authoritative quantity calculations, approvals, or inventory commits.
- Only `SUPERVISOR` actors may record approvals or execute inventory commits (`OPERATOR` requests are rejected with `403 Forbidden`).
- Local development uses Google Cloud ADC (`gcloud auth application-default login`); Cloud Run uses its attached service account. No service-account JSON keys are created or committed.
