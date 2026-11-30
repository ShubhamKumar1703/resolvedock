"""Firestore client factory and repository abstraction for ResolveDock."""

from functools import lru_cache
import hashlib
import logging
from typing import Any

from google.api_core.exceptions import GoogleAPICallError
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from app.config import Settings, get_settings
from app.models.schemas import (
    AuditEvent,
    CommitReceipt,
    EvidenceRecord,
    InventoryBalance,
    InventoryMovement,
    Observation,
    PurchaseOrder,
    ReceivingCase,
    SupervisorApproval,
    SupplierASN,
    Warehouse,
)
from app.services.exceptions import ResolveDockError

logger = logging.getLogger("resolvedock.firestore")

# Firestore collection constants (11 domain entities)
COLLECTION_WAREHOUSES = "warehouses"
COLLECTION_PURCHASE_ORDERS = "purchase_orders"
COLLECTION_SUPPLIER_ASNS = "supplier_asns"
COLLECTION_RECEIVING_CASES = "receiving_cases"
COLLECTION_OBSERVATIONS = "observations"
COLLECTION_EVIDENCE = "evidence"
COLLECTION_SUPERVISOR_APPROVALS = "supervisor_approvals"
COLLECTION_INVENTORY_MOVEMENTS = "inventory_movements"
COLLECTION_INVENTORY_BALANCES = "inventory_balances"
COLLECTION_AUDIT_EVENTS = "audit_events"
COLLECTION_COMMIT_RECEIPTS = "commit_receipts"
COLLECTION_USER_ROLES = "user_roles"


def make_balance_id(warehouse_id: str, sku: str) -> str:
    """Deterministic document ID for warehouse + SKU inventory balance."""
    return f"{warehouse_id}__{sku}"


def make_idempotency_doc_id(idempotency_key: str) -> str:
    """Deterministic, Firestore-safe document ID derived from an idempotency key."""
    digest = hashlib.sha256(idempotency_key.strip().encode("utf-8")).hexdigest()[:32]
    return f"idem_{digest}"


@lru_cache
def _cached_firestore_client(project_id: str, database: str) -> firestore.Client:
    return firestore.Client(project=project_id, database=database)


def get_firestore_client(settings: Settings | None = None) -> firestore.Client:
    """Return a Firestore client authenticated via local ADC or attached Cloud Run SA."""
    cfg = settings or get_settings()
    return _cached_firestore_client(cfg.gcp_project_id, cfg.firestore_database)


class FirestoreRepository:
    """Read-oriented repository for ResolveDock Firestore collections."""

    def __init__(self, client: Any) -> None:
        self.db = client

    def _get_doc_data(self, collection: str, doc_id: str) -> dict[str, Any] | None:
        try:
            snap = self.db.collection(collection).document(doc_id).get()
        except GoogleAPICallError as exc:
            logger.exception("Firestore read error on %s/%s", collection, doc_id)
            raise ResolveDockError(
                f"Firestore read failure on {collection}/{doc_id}: {exc}",
                error_code="FIRESTORE_ERROR",
                status_code=503,
            ) from exc
        if not snap.exists:
            return None
        return snap.to_dict()

    def _query_by_field(self, collection: str, field: str, value: Any) -> list[dict[str, Any]]:
        try:
            query = self.db.collection(collection).where(filter=FieldFilter(field, "==", value))
            return [snap.to_dict() for snap in query.stream()]
        except GoogleAPICallError as exc:
            logger.exception("Firestore query error on %s (%s == %s)", collection, field, value)
            raise ResolveDockError(
                f"Firestore query failure on {collection}: {exc}",
                error_code="FIRESTORE_ERROR",
                status_code=503,
            ) from exc

    def _list_collection(self, collection: str, limit: int = 100) -> list[dict[str, Any]]:
        try:
            return [snap.to_dict() for snap in self.db.collection(collection).limit(limit).stream()]
        except GoogleAPICallError as exc:
            logger.exception("Firestore list error on %s", collection)
            raise ResolveDockError(
                f"Firestore list failure on {collection}: {exc}",
                error_code="FIRESTORE_ERROR",
                status_code=503,
            ) from exc

    def get_warehouse(self, warehouse_id: str) -> Warehouse | None:
        data = self._get_doc_data(COLLECTION_WAREHOUSES, warehouse_id)
        return Warehouse.model_validate(data) if data else None

    def get_purchase_order(self, po_id: str) -> PurchaseOrder | None:
        data = self._get_doc_data(COLLECTION_PURCHASE_ORDERS, po_id)
        return PurchaseOrder.model_validate(data) if data else None

    def list_purchase_orders(self, limit: int = 50) -> list[PurchaseOrder]:
        docs = self._list_collection(COLLECTION_PURCHASE_ORDERS, limit=limit)
        orders = [PurchaseOrder.model_validate(d) for d in docs]
        orders.sort(key=lambda item: item.po_id)
        return orders

    def get_supplier_asn(self, asn_id: str) -> SupplierASN | None:
        data = self._get_doc_data(COLLECTION_SUPPLIER_ASNS, asn_id)
        return SupplierASN.model_validate(data) if data else None

    def get_asn_for_po(self, po_id: str) -> SupplierASN | None:
        docs = self._query_by_field(COLLECTION_SUPPLIER_ASNS, "po_id", po_id)
        if not docs:
            return None
        asns = [SupplierASN.model_validate(d) for d in docs]
        asns.sort(key=lambda item: item.asn_id)
        return asns[0]

    def get_case(self, case_id: str) -> ReceivingCase | None:
        data = self._get_doc_data(COLLECTION_RECEIVING_CASES, case_id)
        return ReceivingCase.model_validate(data) if data else None

    def list_cases(self, limit: int = 50) -> list[ReceivingCase]:
        docs = self._list_collection(COLLECTION_RECEIVING_CASES, limit=limit)
        cases = [ReceivingCase.model_validate(d) for d in docs]
        cases.sort(key=lambda item: item.case_id)
        return cases

    def get_observations_for_case(self, case_id: str) -> list[Observation]:
        docs = self._query_by_field(COLLECTION_OBSERVATIONS, "case_id", case_id)
        observations = [Observation.model_validate(d) for d in docs]
        observations.sort(key=lambda item: item.sequence_number)
        return observations

    def get_approvals_for_case(self, case_id: str) -> list[SupervisorApproval]:
        docs = self._query_by_field(COLLECTION_SUPERVISOR_APPROVALS, "case_id", case_id)
        approvals = [SupervisorApproval.model_validate(d) for d in docs]
        approvals.sort(key=lambda item: (item.case_version, item.approval_id))
        return approvals

    def get_evidence_for_case(self, case_id: str) -> list[EvidenceRecord]:
        docs = self._query_by_field(COLLECTION_EVIDENCE, "case_id", case_id)
        records = [EvidenceRecord.model_validate(d) for d in docs]
        records.sort(key=lambda item: item.evidence_id)
        return records

    def get_audit_events_for_case(self, case_id: str) -> list[AuditEvent]:
        docs = self._query_by_field(COLLECTION_AUDIT_EVENTS, "case_id", case_id)
        events = [AuditEvent.model_validate(d) for d in docs]
        events.sort(
            key=lambda item: (
                item.case_version,
                item.timestamp.isoformat() if item.timestamp else "",
                item.event_id,
            )
        )
        return events

    def get_inventory_balance(self, warehouse_id: str, sku: str) -> InventoryBalance | None:
        balance_id = make_balance_id(warehouse_id, sku)
        data = self._get_doc_data(COLLECTION_INVENTORY_BALANCES, balance_id)
        return InventoryBalance.model_validate(data) if data else None

    def get_commit_receipt_by_id(self, commit_receipt_id: str) -> CommitReceipt | None:
        data = self._get_doc_data(COLLECTION_COMMIT_RECEIPTS, commit_receipt_id)
        return CommitReceipt.model_validate(data) if data else None

    def get_commit_receipt_by_idempotency_key(self, idempotency_key: str) -> CommitReceipt | None:
        doc_id = make_idempotency_doc_id(idempotency_key)
        return self.get_commit_receipt_by_id(doc_id)

    def get_movements_for_case(self, case_id: str) -> list[InventoryMovement]:
        docs = self._query_by_field(COLLECTION_INVENTORY_MOVEMENTS, "case_id", case_id)
        movements = [InventoryMovement.model_validate(d) for d in docs]
        movements.sort(key=lambda item: item.movement_id)
        return movements

    def get_user_role_record(self, uid: str) -> dict[str, Any] | None:
        """Retrieve server-controlled role record from Firestore user_roles/{uid}."""
        return self._get_doc_data(COLLECTION_USER_ROLES, uid)


def get_repository() -> FirestoreRepository:
    """Return FirestoreRepository backed by the configured Firestore client."""
    return FirestoreRepository(get_firestore_client())
