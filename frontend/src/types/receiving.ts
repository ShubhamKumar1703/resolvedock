export type CaseStatus =
  | "OPEN"
  | "PENDING_REVIEW"
  | "APPROVED"
  | "REJECTED"
  | "COMMITTED";

export type ObservationSource = "VOICE_GEMINI" | "MANUAL_UI" | "API";

export interface PurchaseOrder {
  po_id: string;
  po_number: string;
  warehouse_id: string;
  supplier_id: string;
  supplier_name: string;
  sku: string;
  sku_name: string;
  unit: string;
  ordered_qty: number;
  status: string;
  expected_delivery_date: string | null;
}

export interface SupplierASN {
  asn_id: string;
  po_id: string;
  warehouse_id: string;
  supplier_id: string;
  challan_number: string;
  sku: string;
  unit: string;
  declared_qty: number;
  carrier_name: string;
  vehicle_number: string;
  dispatched_at: string | null;
}

export interface PurchaseOrderWithASN {
  purchase_order: PurchaseOrder;
  supplier_asn: SupplierASN | null;
}

export interface InvestigationFlag {
  code: string;
  category: "PO_ASN_VARIANCE" | "ASN_RECEIPT_DISCREPANCY" | "DAMAGE_EVIDENCE";
  quantity: number;
  summary: string;
  liability_determined: false;
}

export interface InventoryMovementProposal {
  available_qty: number;
  quality_hold_qty: number;
  missing_qty: 0;
}

export interface ReconciliationResult {
  ordered_qty: number;
  asn_declared_qty: number;
  physical_qty: number;
  damaged_qty: number;
  good_qty: number;
  po_asn_variance: number;
  asn_receipt_discrepancy: number;
  po_asn_discrepancy_type: string;
  asn_receipt_discrepancy_type: string;
  damage_condition_type: string;
  inventory_proposal: InventoryMovementProposal;
  investigation_flags: InvestigationFlag[];
  requires_supervisor_review: boolean;
  notes: string[];
}

export interface POSnapshot {
  po_id: string;
  po_number: string;
  supplier_id: string;
  supplier_name: string;
  sku: string;
  sku_name: string;
  unit: string;
  ordered_qty: number;
}

export interface ASNSnapshot {
  asn_id: string;
  challan_number: string;
  sku: string;
  unit: string;
  declared_qty: number;
  carrier_name: string;
  vehicle_number: string;
}

export interface EvidenceRecord {
  evidence_id: string;
  case_id: string;
  observation_id: string | null;
  gcs_bucket: string;
  gcs_object_path: string;
  content_type: string;
  size_bytes: number;
  sha256: string | null;
  caption: string | null;
  uploaded_by_uid: string;
  uploaded_by_role: string;
  uploaded_at: string | null;
}

export interface Observation {
  observation_id: string;
  case_id: string;
  sequence_number: number;
  case_version: number;
  physical_qty: number;
  damaged_qty: number;
  is_correction: boolean;
  supersedes_observation_id: string | null;
  source: ObservationSource;
  transcript_excerpt: string | null;
  notes: string | null;
  evidence_ids: string[];
  actor_uid: string;
  actor_role: string;
  created_at: string | null;
}

export interface ReceivingCase {
  case_id: string;
  warehouse_id: string;
  po_id: string;
  asn_id: string;
  sku: string;
  unit: string;
  po_snapshot: POSnapshot;
  asn_snapshot: ASNSnapshot;
  case_version: number;
  observation_count: number;
  status: CaseStatus;
  latest_observation_id: string | null;
  latest_physical_qty: number | null;
  latest_damaged_qty: number | null;
  reconciliation: ReconciliationResult | null;
  latest_approval_id: string | null;
  latest_approval_version: number | null;
  commit_receipt_id: string | null;
  created_by_uid: string;
  created_by_role: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface AuditEvent {
  event_id: string;
  case_id: string;
  actor_uid: string;
  actor_role: string;
  event_type: string;
  case_version: number;
  timestamp: string | null;
  source_references: Record<string, unknown>;
  transaction_references: Record<string, unknown>;
  details: Record<string, unknown>;
}

export type ApprovalDecision = "APPROVED" | "REJECTED";

export interface SupervisorApproval {
  approval_id: string;
  case_id: string;
  case_version: number;
  supervisor_uid: string;
  supervisor_role: string;
  decision: ApprovalDecision;
  reason: string | null;
  reconciliation_snapshot: ReconciliationResult;
  created_at: string | null;
}

export interface BalanceSnapshot {
  available_qty: number;
  quality_hold_qty: number;
  missing_qty: number;
}

export interface CommitReceipt {
  commit_receipt_id: string;
  idempotency_key: string;
  case_id: string;
  case_version: number;
  approval_id: string;
  warehouse_id: string;
  po_id: string;
  asn_id: string;
  sku: string;
  unit: string;
  available_delta: number;
  quality_hold_delta: number;
  missing_delta: 0;
  balance_before: BalanceSnapshot;
  balance_after: BalanceSnapshot;
  movement_ids: string[];
  committed_by_uid: string;
  committed_by_role: string;
  committed_at: string | null;
  idempotent_replay: boolean;
}

export interface InventoryBalance {
  balance_id: string;
  warehouse_id: string;
  sku: string;
  unit: string;
  available_qty: number;
  quality_hold_qty: number;
  missing_qty: number;
  last_commit_receipt_id: string | null;
  updated_at: string | null;
}

export interface CaseDetailResponse {
  case: ReceivingCase;
  observations: Observation[];
  approvals: SupervisorApproval[];
  evidence: EvidenceRecord[];
  audit_events: AuditEvent[];
  commit_receipt: CommitReceipt | null;
}

export interface AddObservationResponse {
  case: ReceivingCase;
  observation: Observation;
  reconciliation: ReconciliationResult;
}

export interface TranscriptItem {
  id: string;
  speaker: "operator" | "agent" | "system";
  text: string;
  timestamp: string;
}

export type LiveServerMessage =
  | {
      type: "session_ready";
      case_id: string;
      case_version: number;
      model: string;
      input_audio_mime: string;
      output_audio_mime: string;
    }
  | { type: "audio"; mime_type: string; data: string }
  | { type: "transcript"; speaker: "operator" | "agent"; text: string }
  | { type: "interrupted" }
  | { type: "turn_complete"; case_version: number }
  | { type: "observation_saved"; payload: AddObservationResponse }
  | {
      type: "tool_rejected";
      error_code?: string;
      detail?: string;
      current_case_version?: number;
    }
  | { type: "error"; error_code?: string; detail?: string };
