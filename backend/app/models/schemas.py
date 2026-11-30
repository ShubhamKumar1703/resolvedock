"""Pydantic schemas for ResolveDock domain entities, reconciliation, and APIs."""

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# --- System ---


class HealthResponse(BaseModel):
    """Health check payload returned by /health and /api/v1/health."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    gcp_project_id: str
    gcp_region: str
    timestamp_utc: datetime


# --- Enums ---


class CaseStatus(str, Enum):
    OPEN = "OPEN"
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    COMMITTED = "COMMITTED"


class ObservationSource(str, Enum):
    VOICE_GEMINI = "VOICE_GEMINI"
    MANUAL_UI = "MANUAL_UI"
    API = "API"


class ApprovalDecision(str, Enum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class InventoryBucket(str, Enum):
    AVAILABLE = "AVAILABLE"
    QUALITY_HOLD = "QUALITY_HOLD"


class AuditEventType(str, Enum):
    CASE_CREATED = "CASE_CREATED"
    OBSERVATION_ADDED = "OBSERVATION_ADDED"
    OBSERVATION_CORRECTED = "OBSERVATION_CORRECTED"
    CASE_VERSION_INCREMENTED = "CASE_VERSION_INCREMENTED"
    EVIDENCE_UPLOADED = "EVIDENCE_UPLOADED"
    APPROVAL_GRANTED = "APPROVAL_GRANTED"
    APPROVAL_REJECTED = "APPROVAL_REJECTED"
    INVENTORY_COMMITTED = "INVENTORY_COMMITTED"


class PoAsnDiscrepancyType(str, Enum):
    MATCH = "MATCH"
    DECLARED_SHIPMENT_SHORTAGE = "DECLARED_SHIPMENT_SHORTAGE"
    DECLARED_SHIPMENT_OVERAGE = "DECLARED_SHIPMENT_OVERAGE"


class AsnReceiptDiscrepancyType(str, Enum):
    MATCH = "MATCH"
    RECEIVING_SHORTAGE = "RECEIVING_SHORTAGE"
    RECEIVING_OVERAGE = "RECEIVING_OVERAGE"


class DamageConditionType(str, Enum):
    NONE = "NONE"
    DAMAGED_CARTONS_REPORTED = "DAMAGED_CARTONS_REPORTED"


# --- Core Source Documents ---


class Warehouse(BaseModel):
    warehouse_id: str
    name: str
    city: str
    state: str
    country: str = "IN"
    timezone: str = "Asia/Kolkata"
    active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PurchaseOrder(BaseModel):
    po_id: str
    po_number: str
    warehouse_id: str
    supplier_id: str
    supplier_name: str
    sku: str
    sku_name: str
    unit: str = "cartons"
    ordered_qty: int = Field(..., ge=0)
    status: str = "OPEN"
    expected_delivery_date: str | None = None
    created_at: datetime | None = None


class SupplierASN(BaseModel):
    asn_id: str
    po_id: str
    warehouse_id: str
    supplier_id: str
    challan_number: str
    sku: str
    unit: str = "cartons"
    declared_qty: int = Field(..., ge=0)
    carrier_name: str
    vehicle_number: str
    dispatched_at: str | None = None
    created_at: datetime | None = None


class PurchaseOrderWithASN(BaseModel):
    purchase_order: PurchaseOrder
    supplier_asn: SupplierASN | None = None


# --- Deterministic Reconciliation ---


class InvestigationFlag(BaseModel):
    code: str
    category: Literal["PO_ASN_VARIANCE", "ASN_RECEIPT_DISCREPANCY", "DAMAGE_EVIDENCE"]
    quantity: int
    summary: str
    liability_determined: Literal[False] = False


class InventoryMovementProposal(BaseModel):
    available_qty: int = Field(..., ge=0)
    quality_hold_qty: int = Field(..., ge=0)
    missing_qty: Literal[0] = 0


class ReconciliationResult(BaseModel):
    """Deterministic three-source reconciliation output from policy_engine."""

    ordered_qty: int = Field(..., ge=0)
    asn_declared_qty: int = Field(..., ge=0)
    physical_qty: int = Field(..., ge=0)
    damaged_qty: int = Field(..., ge=0)
    good_qty: int = Field(..., ge=0)

    po_asn_variance: int
    asn_receipt_discrepancy: int

    po_asn_discrepancy_type: PoAsnDiscrepancyType
    asn_receipt_discrepancy_type: AsnReceiptDiscrepancyType
    damage_condition_type: DamageConditionType

    inventory_proposal: InventoryMovementProposal
    investigation_flags: list[InvestigationFlag] = Field(default_factory=list)
    requires_supervisor_review: bool = True
    notes: list[str] = Field(default_factory=list)


# --- Receiving Cases, Observations & Evidence ---


class POSnapshot(BaseModel):
    po_id: str
    po_number: str
    supplier_id: str
    supplier_name: str
    sku: str
    sku_name: str
    unit: str
    ordered_qty: int


class ASNSnapshot(BaseModel):
    asn_id: str
    challan_number: str
    sku: str
    unit: str
    declared_qty: int
    carrier_name: str
    vehicle_number: str


class EvidenceRecord(BaseModel):
    evidence_id: str
    case_id: str
    observation_id: str | None = None
    gcs_bucket: str
    gcs_object_path: str
    content_type: str
    size_bytes: int = Field(..., ge=0)
    sha256: str | None = None
    caption: str | None = None
    uploaded_by_uid: str
    uploaded_by_role: str
    uploaded_at: datetime | None = None


class Observation(BaseModel):
    observation_id: str
    case_id: str
    sequence_number: int = Field(..., ge=1)
    case_version: int = Field(..., ge=1)
    physical_qty: int = Field(..., ge=0)
    damaged_qty: int = Field(..., ge=0)
    is_correction: bool = False
    supersedes_observation_id: str | None = None
    source: ObservationSource = ObservationSource.API
    transcript_excerpt: str | None = None
    notes: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    actor_uid: str
    actor_role: str
    created_at: datetime | None = None


class ReceivingCase(BaseModel):
    case_id: str
    warehouse_id: str
    po_id: str
    asn_id: str
    sku: str
    unit: str
    po_snapshot: POSnapshot
    asn_snapshot: ASNSnapshot
    case_version: int = Field(..., ge=1)
    observation_count: int = Field(default=0, ge=0)
    status: CaseStatus
    latest_observation_id: str | None = None
    latest_physical_qty: int | None = None
    latest_damaged_qty: int | None = None
    reconciliation: ReconciliationResult | None = None
    latest_approval_id: str | None = None
    latest_approval_version: int | None = None
    commit_receipt_id: str | None = None
    created_by_uid: str
    created_by_role: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


# --- Approvals, Ledger, Balances, Receipts, Audit ---


class SupervisorApproval(BaseModel):
    approval_id: str
    case_id: str
    case_version: int = Field(..., ge=1)
    supervisor_uid: str
    supervisor_role: str
    decision: ApprovalDecision
    reason: str | None = None
    reconciliation_snapshot: ReconciliationResult
    created_at: datetime | None = None


class InventoryMovement(BaseModel):
    movement_id: str
    commit_receipt_id: str
    idempotency_key: str
    case_id: str
    case_version: int = Field(..., ge=1)
    approval_id: str
    warehouse_id: str
    sku: str
    unit: str
    bucket: InventoryBucket
    quantity_delta: int = Field(..., ge=0)
    actor_uid: str
    created_at: datetime | None = None


class InventoryBalance(BaseModel):
    balance_id: str
    warehouse_id: str
    sku: str
    unit: str
    available_qty: int = Field(..., ge=0)
    quality_hold_qty: int = Field(..., ge=0)
    missing_qty: int = Field(default=0, ge=0)
    last_commit_receipt_id: str | None = None
    updated_at: datetime | None = None


class BalanceSnapshot(BaseModel):
    available_qty: int
    quality_hold_qty: int
    missing_qty: int


class CommitReceipt(BaseModel):
    commit_receipt_id: str
    idempotency_key: str
    case_id: str
    case_version: int = Field(..., ge=1)
    approval_id: str
    warehouse_id: str
    po_id: str
    asn_id: str
    sku: str
    unit: str
    available_delta: int = Field(..., ge=0)
    quality_hold_delta: int = Field(..., ge=0)
    missing_delta: Literal[0] = 0
    balance_before: BalanceSnapshot
    balance_after: BalanceSnapshot
    movement_ids: list[str]
    committed_by_uid: str
    committed_by_role: str
    committed_at: datetime | None = None
    idempotent_replay: bool = False


class AuditEvent(BaseModel):
    event_id: str
    case_id: str
    actor_uid: str
    actor_role: str
    event_type: AuditEventType
    case_version: int = Field(..., ge=1)
    timestamp: datetime | None = None
    source_references: dict[str, Any] = Field(default_factory=dict)
    transaction_references: dict[str, Any] = Field(default_factory=dict)
    details: dict[str, Any] = Field(default_factory=dict)


# --- API Request / Response Models ---


class CreateCaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    po_id: str = Field(..., min_length=1)
    asn_id: str | None = None
    case_id: str | None = Field(default=None, min_length=1, max_length=128)


class AddObservationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    physical_qty: int = Field(..., ge=0)
    damaged_qty: int = Field(default=0, ge=0)
    expected_case_version: int | None = Field(default=None, ge=1)
    source: ObservationSource = ObservationSource.API
    transcript_excerpt: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list)


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_version: int = Field(..., ge=1)
    decision: ApprovalDecision
    reason: str | None = Field(default=None, max_length=1000)


class CommitInventoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_version: int = Field(..., ge=1)
    approval_id: str = Field(..., min_length=1)
    idempotency_key: str = Field(..., min_length=4, max_length=128)


class CaseDetailResponse(BaseModel):
    case: ReceivingCase
    observations: list[Observation]
    approvals: list[SupervisorApproval]
    evidence: list[EvidenceRecord]
    audit_events: list[AuditEvent]
    commit_receipt: CommitReceipt | None = None


class AddObservationResponse(BaseModel):
    case: ReceivingCase
    observation: Observation
    reconciliation: ReconciliationResult


class UserRoleRecord(BaseModel):
    uid: str
    email: str | None = None
    role: Literal["OPERATOR", "SUPERVISOR"]
    active: bool = True
    updated_at: datetime | None = None


class AuthMeResponse(BaseModel):
    uid: str
    email: str | None = None
    role: Literal["OPERATOR", "SUPERVISOR"]
    auth_provider: str
