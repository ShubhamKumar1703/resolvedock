# ResolveDock — Six-Scenario Demo Case Catalog

**Last Updated:** 2026-11-30  
**GCP Project:** `resolvedock-hackathon` (Firestore `(default)`, Native mode)  
**Provisioning Script:** `backend/seed_demo_scenarios.py`  
**Demo Sandbox Warehouse:** `WH-DEMO-01` (*Bengaluru Demo Pack Sandbox Dock (Isolated)*)

---

## 1. Inventory Isolation & Repeat-Run Policy

- Every demo scenario (`RD-DEMO-01` through `RD-DEMO-06`) has its **own dedicated PO, ASN, SKU (`SKU-DEMO-01` .. `SKU-DEMO-06`), Case ID (`CASE-RD-DEMO-01` .. `CASE-RD-DEMO-06`), and Inventory Balance document (`inventory_balances/WH-DEMO-01__SKU-DEMO-01..06`)**.
- Committing all six scenarios sequentially will **never** mix quantities across scenarios and will **never** touch the baseline warehouse **`WH-BLR-01`**, baseline **`PO-7842` / `ASN-7842`**, baseline balance **`WH-BLR-01__SKU-001`**, or protected rehearsal case **`CASE-PO-7842-c8dbdda8`**.
- **Cumulative Repeat-Run Warning:** Clicking **`New Receiving Case`** on an already-committed PO creates a new `OPEN` case on that same SKU, so committing it **adds cumulatively** onto the existing `WH-DEMO-01__SKU-DEMO-0X` balance (e.g., `114 + 114 = 228`). Clean `0/0/0` repeats require a developer-provisioned new isolated SKU/PO fixture (not manual deletion/resets by Sristi).
- **Verified Live Provisioned State (read-only check `2026-11-30`):** All 6 scenarios (`CASE-RD-DEMO-01` .. `CASE-RD-DEMO-06`) exist at `OPEN`, `v1`, `obs=0`, `evd=0`, `apr=0`, `balance=0/0/0`; `CASE-PO-7842-c8dbdda8` remains `OPEN v1` and `WH-BLR-01__SKU-001` remains `0/0/0`. *(Note: once Sristi runs trials, progressed cases move to `PENDING_REVIEW`, `APPROVED`, or `COMMITTED`.)*
- **Scenario 5 (`RD-DEMO-05`) Correction Modes:** Mode A (conversational correction before first save -> 1 saved observation `99`, `v2`, **recommended**) or Mode B (persisted append-only `#1=100` `v2` + `#2 CORRECTION=99` `v3`).

---

## 2. Six-Scenario Reference Matrix

| Scenario ID | Display Name | PO ID | ASN ID (`Challan`) | SKU | Case ID | Ordered | ASN | Initial Spoken | Final Physical | Damaged | Good | PO vs ASN | ASN vs Phys | Expected Inventory Commit |
|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`RD-DEMO-01`** | Normal Receipt | `PO-DEMO-01` | `ASN-DEMO-01` (`DC-DEMO-01`) | `SKU-DEMO-01` | `CASE-RD-DEMO-01` | 120 | 120 | 120 | **120** | **0** | **120** | 0 (`MATCH`) | 0 (`MATCH`) | `+120 AVAILABLE`, `0 QUALITY_HOLD`, `0 MISSING` |
| **`RD-DEMO-02`** | Physical Shortage | `PO-DEMO-02` | `ASN-DEMO-02` (`DC-DEMO-02`) | `SKU-DEMO-02` | `CASE-RD-DEMO-02` | 100 | 100 | 97 | **97** | **0** | **97** | 0 (`MATCH`) | 3 (`RECEIVING_SHORTAGE`) | `+97 AVAILABLE`, `0 QUALITY_HOLD`, `0 MISSING` |
| **`RD-DEMO-03`** | Damaged Cartons | `PO-DEMO-03` | `ASN-DEMO-03` (`DC-DEMO-03`) | `SKU-DEMO-03` | `CASE-RD-DEMO-03` | 80 | 80 | 80 | **80** | **3** | **77** | 0 (`MATCH`) | 0 (`MATCH`) | `+77 AVAILABLE`, `+3 QUALITY_HOLD`, `0 MISSING` |
| **`RD-DEMO-04`** | ASN Discrepancy | `PO-DEMO-04` | `ASN-DEMO-04` (`DC-DEMO-04`) | `SKU-DEMO-04` | `CASE-RD-DEMO-04` | 150 | 148 | 148 | **148** | **0** | **148** | 2 (`DECLARED_SHIPMENT_SHORTAGE`) | 0 (`MATCH`) | `+148 AVAILABLE`, `0 QUALITY_HOLD`, `0 MISSING` |
| **`RD-DEMO-05`** | Voice Correction | `PO-DEMO-05` | `ASN-DEMO-05` (`DC-DEMO-05`) | `SKU-DEMO-05` | `CASE-RD-DEMO-05` | 100 | 100 | 100 → **99** | **99** | **0** | **99** | 0 (`MATCH`) | 1 (`RECEIVING_SHORTAGE`) | `+99 AVAILABLE`, `0 QUALITY_HOLD`, `0 MISSING` |
| **`RD-DEMO-06`** | Combined Discrepancy & Damage *(Main Demo)* | `PO-DEMO-06` | `ASN-DEMO-06` (`DC-DEMO-06`) | `SKU-DEMO-06` | `CASE-RD-DEMO-06` | 120 | 118 | 117 → **116** | **116** | **2** | **114** | 2 (`DECLARED_SHIPMENT_SHORTAGE`) | 2 (`RECEIVING_SHORTAGE`) | `+114 AVAILABLE`, `+2 QUALITY_HOLD`, `0 MISSING` |

---

## 3. Deterministic Classification & Policy Guarantees (`policy_engine.py`)

- Every scenario above was tested directly against `reconcile_receiving()` (`backend/tests/test_demo_scenarios.py`):
  - **`PO vs ASN Variance`** (`ordered_qty - asn_declared_qty`) is always tracked separately (`DECLARED_SHIPMENT_SHORTAGE` or `MATCH`).
  - **`ASN vs Physical Discrepancy`** (`asn_declared_qty - physical_qty`) is always tracked separately (`RECEIVING_SHORTAGE` or `MATCH`).
  - **`Physical Damage`** (`damaged_qty`) routes strictly to `QUALITY_HOLD` (`DAMAGED_CARTONS_REPORTED` or `NONE`).
  - **`missing_qty`** in `inventory_proposal` is **always `0`**; document shortages are never booked as lost/missing inventory.
  - **`liability_determined`** on every `InvestigationFlag` is **always `false`**; ResolveDock never blames suppliers or carriers automatically.
  - **`requires_supervisor_review`** is `true` for every case (including `RD-DEMO-01`), so all six scenarios follow the complete Operator → Supervisor Approve → Atomic Commit lifecycle cleanly.

---

## 4. Provisioning Status & Sample Photos

Run anytime from `C:\Program Files\BlackMatter\HellRaiser\resolvedock\backend` to check live status without writing to Firestore:

```powershell
.\.venv\Scripts\python.exe seed_demo_scenarios.py --status
```

Harmless synthetic sample PNG evidence images (valid PNG, `< 4 KB`, zero real/confidential data):
- **Scenario 3 (`RD-DEMO-03`):** `docs/sample-evidence/rd_demo_03_damaged_cartons_sample.png`
- **Scenario 6 (`RD-DEMO-06`):** `docs/sample-evidence/rd_demo_06_damaged_cartons_sample.png`

Full operator/supervisor step-by-step guide: [`docs/RESOLVEDOCK_DEMO_HANDOVER_AND_RECORDING_PLAYBOOK.md`](./RESOLVEDOCK_DEMO_HANDOVER_AND_RECORDING_PLAYBOOK.md).
