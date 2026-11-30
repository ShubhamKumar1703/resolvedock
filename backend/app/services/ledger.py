"""Transactional case lifecycle, version-bound approvals, audit trail, and inventory ledger."""

from datetime import datetime, timezone
import logging
from typing import Any
import uuid

from google.api_core.exceptions import GoogleAPICallError
from google.cloud import firestore

from app.models.schemas import (
    ASNSnapshot,
    AddObservationResponse,
    ApprovalDecision,
    AuditEventType,
    BalanceSnapshot,
    CaseStatus,
    CommitReceipt,
    InventoryBucket,
    Observation,
    ObservationSource,
    POSnapshot,
    ReceivingCase,
    SupervisorApproval,
)
from app.security.permissions import (
    ActorIdentity,
    assert_operator_or_supervisor,
    assert_supervisor,
)
from app.services.exceptions import (
    CaseAlreadyCommittedError,
    CaseStateError,
    CaseVersionMismatchError,
    IdempotencyConflictError,
    InvalidApprovalError,
    ResolveDockError,
    ResourceNotFoundError,
    StaleApprovalError,
)
from app.services.firestore_repository import (
    COLLECTION_AUDIT_EVENTS,
    COLLECTION_COMMIT_RECEIPTS,
    COLLECTION_INVENTORY_BALANCES,
    COLLECTION_INVENTORY_MOVEMENTS,
    COLLECTION_OBSERVATIONS,
    COLLECTION_PURCHASE_ORDERS,
    COLLECTION_RECEIVING_CASES,
    COLLECTION_SUPERVISOR_APPROVALS,
    COLLECTION_SUPPLIER_ASNS,
    FirestoreRepository,
    make_balance_id,
    make_idempotency_doc_id,
)
from app.services.policy_engine import reconcile_receiving

logger = logging.getLogger("resolvedock.ledger")


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _audit_payload(
    *,
    event_id: str,
    case_id: str,
    actor: ActorIdentity,
    event_type: AuditEventType,
    case_version: int,
    source_references: dict[str, Any] | None = None,
    transaction_references: dict[str, Any] | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "case_id": case_id,
        "actor_uid": actor.uid,
        "actor_role": actor.role.value,
        "event_type": event_type.value,
        "case_version": case_version,
        "timestamp": firestore.SERVER_TIMESTAMP,
        "source_references": source_references or {},
        "transaction_references": transaction_references or {},
        "details": details or {},
    }


class LedgerService:
    """Orchestrates receiving cases, versioned observations, approvals, and atomic commits."""

    def __init__(self, db: Any, repo: FirestoreRepository | None = None) -> None:
        self.db = db
        self.repo = repo or FirestoreRepository(db)

    def create_receiving_case(
        self,
        *,
        po_id: str,
        actor: ActorIdentity,
        asn_id: str | None = None,
        case_id: str | None = None,
    ) -> ReceivingCase:
        """Create a new receiving case with frozen PO and ASN snapshots."""
        assert_operator_or_supervisor(actor)

        po = self.repo.get_purchase_order(po_id)
        if po is None:
            raise ResourceNotFoundError(f"Purchase Order '{po_id}' not found.")

        asn = self.repo.get_supplier_asn(asn_id) if asn_id else self.repo.get_asn_for_po(po_id)
        if asn is None:
            raise ResourceNotFoundError(
                f"Supplier ASN not found for Purchase Order '{po_id}'."
            )
        if asn.po_id != po.po_id:
            raise CaseStateError(
                f"Supplier ASN '{asn.asn_id}' does not belong to Purchase Order '{po.po_id}'."
            )

        resolved_case_id = (case_id or f"CASE-{po.po_id}-{uuid.uuid4().hex[:8]}").strip()
        po_snapshot = POSnapshot(
            po_id=po.po_id,
            po_number=po.po_number,
            supplier_id=po.supplier_id,
            supplier_name=po.supplier_name,
            sku=po.sku,
            sku_name=po.sku_name,
            unit=po.unit,
            ordered_qty=po.ordered_qty,
        )
        asn_snapshot = ASNSnapshot(
            asn_id=asn.asn_id,
            challan_number=asn.challan_number,
            sku=asn.sku,
            unit=asn.unit,
            declared_qty=asn.declared_qty,
            carrier_name=asn.carrier_name,
            vehicle_number=asn.vehicle_number,
        )

        case_ref = self.db.collection(COLLECTION_RECEIVING_CASES).document(resolved_case_id)
        event_id = _new_id("EVT")
        audit_ref = self.db.collection(COLLECTION_AUDIT_EVENTS).document(event_id)

        @firestore.transactional
        def _txn_create(transaction: Any) -> None:
            existing = case_ref.get(transaction=transaction)
            if existing.exists:
                raise CaseStateError(f"Receiving case '{resolved_case_id}' already exists.")

            case_doc = {
                "case_id": resolved_case_id,
                "warehouse_id": po.warehouse_id,
                "po_id": po.po_id,
                "asn_id": asn.asn_id,
                "sku": po.sku,
                "unit": po.unit,
                "po_snapshot": po_snapshot.model_dump(),
                "asn_snapshot": asn_snapshot.model_dump(),
                "case_version": 1,
                "observation_count": 0,
                "status": CaseStatus.OPEN.value,
                "latest_observation_id": None,
                "latest_physical_qty": None,
                "latest_damaged_qty": None,
                "reconciliation": None,
                "latest_approval_id": None,
                "latest_approval_version": None,
                "commit_receipt_id": None,
                "created_by_uid": actor.uid,
                "created_by_role": actor.role.value,
                "created_at": firestore.SERVER_TIMESTAMP,
                "updated_at": firestore.SERVER_TIMESTAMP,
            }
            audit_doc = _audit_payload(
                event_id=event_id,
                case_id=resolved_case_id,
                actor=actor,
                event_type=AuditEventType.CASE_CREATED,
                case_version=1,
                source_references={
                    "po_id": po.po_id,
                    "po_number": po.po_number,
                    "asn_id": asn.asn_id,
                    "challan_number": asn.challan_number,
                },
                details={"ordered_qty": po.ordered_qty, "asn_declared_qty": asn.declared_qty},
            )
            transaction.create(case_ref, case_doc)
            transaction.create(audit_ref, audit_doc)

        try:
            _txn_create(self.db.transaction())
        except ResolveDockError:
            raise
        except GoogleAPICallError as exc:
            logger.exception("Firestore error creating case %s", resolved_case_id)
            raise ResolveDockError(
                f"Failed to create receiving case: {exc}",
                error_code="FIRESTORE_ERROR",
                status_code=503,
            ) from exc

        created = self.repo.get_case(resolved_case_id)
        if created is None:
            raise ResolveDockError("Case created but could not be reloaded.", status_code=500)
        return created

    def add_observation(
        self,
        *,
        case_id: str,
        physical_qty: int,
        damaged_qty: int,
        actor: ActorIdentity,
        expected_case_version: int | None = None,
        source: ObservationSource = ObservationSource.API,
        transcript_excerpt: str | None = None,
        notes: str | None = None,
        evidence_ids: list[str] | None = None,
    ) -> AddObservationResponse:
        """Append an observation/correction and increment case_version atomically."""
        assert_operator_or_supervisor(actor)

        case_ref = self.db.collection(COLLECTION_RECEIVING_CASES).document(case_id)
        obs_id = _new_id("OBS")
        obs_ref = self.db.collection(COLLECTION_OBSERVATIONS).document(obs_id)
        evt_obs_id = _new_id("EVT")
        evt_ver_id = _new_id("EVT")
        evt_obs_ref = self.db.collection(COLLECTION_AUDIT_EVENTS).document(evt_obs_id)
        evt_ver_ref = self.db.collection(COLLECTION_AUDIT_EVENTS).document(evt_ver_id)

        @firestore.transactional
        def _txn_add_obs(transaction: Any) -> dict[str, Any]:
            case_snap = case_ref.get(transaction=transaction)
            if not case_snap.exists:
                raise ResourceNotFoundError(f"Receiving case '{case_id}' not found.")

            case_data = case_snap.to_dict()
            if case_data["status"] == CaseStatus.COMMITTED.value:
                raise CaseAlreadyCommittedError(
                    f"Receiving case '{case_id}' is already committed and cannot be modified."
                )

            current_version = int(case_data["case_version"])
            if expected_case_version is not None and current_version != expected_case_version:
                raise CaseVersionMismatchError(
                    f"Receiving case '{case_id}' is at version {current_version}, "
                    f"but observation targeted version {expected_case_version}."
                )

            ordered_qty = case_data["po_snapshot"]["ordered_qty"]
            asn_declared_qty = case_data["asn_snapshot"]["declared_qty"]

            # Deterministic calculation & strict validation before any writes
            reconciliation = reconcile_receiving(
                ordered_qty=ordered_qty,
                asn_declared_qty=asn_declared_qty,
                physical_qty=physical_qty,
                damaged_qty=damaged_qty,
            )

            previous_version = int(case_data["case_version"])
            new_version = previous_version + 1
            seq = int(case_data.get("observation_count", 0)) + 1
            prior_obs_id = case_data.get("latest_observation_id")
            is_correction = prior_obs_id is not None

            obs_doc = {
                "observation_id": obs_id,
                "case_id": case_id,
                "sequence_number": seq,
                "case_version": new_version,
                "physical_qty": physical_qty,
                "damaged_qty": damaged_qty,
                "is_correction": is_correction,
                "supersedes_observation_id": prior_obs_id,
                "source": source.value,
                "transcript_excerpt": transcript_excerpt,
                "notes": notes,
                "evidence_ids": list(evidence_ids or []),
                "actor_uid": actor.uid,
                "actor_role": actor.role.value,
                "created_at": firestore.SERVER_TIMESTAMP,
            }

            obs_event_type = (
                AuditEventType.OBSERVATION_CORRECTED
                if is_correction
                else AuditEventType.OBSERVATION_ADDED
            )
            obs_audit_doc = _audit_payload(
                event_id=evt_obs_id,
                case_id=case_id,
                actor=actor,
                event_type=obs_event_type,
                case_version=new_version,
                source_references={
                    "po_id": case_data["po_id"],
                    "asn_id": case_data["asn_id"],
                    "observation_id": obs_id,
                    "supersedes_observation_id": prior_obs_id,
                    "evidence_ids": list(evidence_ids or []),
                },
                details={
                    "physical_qty": physical_qty,
                    "damaged_qty": damaged_qty,
                    "good_qty": reconciliation.good_qty,
                    "is_correction": is_correction,
                    "source": source.value,
                },
            )
            ver_audit_doc = _audit_payload(
                event_id=evt_ver_id,
                case_id=case_id,
                actor=actor,
                event_type=AuditEventType.CASE_VERSION_INCREMENTED,
                case_version=new_version,
                source_references={"observation_id": obs_id},
                details={
                    "previous_version": previous_version,
                    "new_version": new_version,
                    "prior_approval_invalidated": case_data.get("latest_approval_id") is not None,
                },
            )

            transaction.create(obs_ref, obs_doc)
            transaction.update(
                case_ref,
                {
                    "case_version": new_version,
                    "observation_count": seq,
                    "status": CaseStatus.PENDING_REVIEW.value,
                    "latest_observation_id": obs_id,
                    "latest_physical_qty": physical_qty,
                    "latest_damaged_qty": damaged_qty,
                    "reconciliation": reconciliation.model_dump(),
                    "updated_at": firestore.SERVER_TIMESTAMP,
                },
            )
            transaction.create(evt_obs_ref, obs_audit_doc)
            transaction.create(evt_ver_ref, ver_audit_doc)

            return {"reconciliation": reconciliation}

        try:
            result = _txn_add_obs(self.db.transaction())
        except ResolveDockError:
            raise
        except GoogleAPICallError as exc:
            logger.exception("Firestore error adding observation to case %s", case_id)
            raise ResolveDockError(
                f"Failed to record observation: {exc}",
                error_code="FIRESTORE_ERROR",
                status_code=503,
            ) from exc

        updated_case = self.repo.get_case(case_id)
        obs_snap = obs_ref.get()
        if updated_case is None or not obs_snap.exists:
            raise ResolveDockError("Observation recorded but could not be reloaded.", status_code=500)

        return AddObservationResponse(
            case=updated_case,
            observation=Observation.model_validate(obs_snap.to_dict()),
            reconciliation=result["reconciliation"],
        )

    def record_supervisor_approval(
        self,
        *,
        case_id: str,
        expected_case_version: int,
        decision: ApprovalDecision,
        actor: ActorIdentity,
        reason: str | None = None,
    ) -> SupervisorApproval:
        """Record a supervisor approval or rejection bound to an exact case_version."""
        assert_supervisor(actor)

        case_ref = self.db.collection(COLLECTION_RECEIVING_CASES).document(case_id)
        approval_id = _new_id("APR")
        approval_ref = self.db.collection(COLLECTION_SUPERVISOR_APPROVALS).document(approval_id)
        event_id = _new_id("EVT")
        audit_ref = self.db.collection(COLLECTION_AUDIT_EVENTS).document(event_id)

        @firestore.transactional
        def _txn_approve(transaction: Any) -> None:
            case_snap = case_ref.get(transaction=transaction)
            if not case_snap.exists:
                raise ResourceNotFoundError(f"Receiving case '{case_id}' not found.")

            case_data = case_snap.to_dict()
            if case_data["status"] == CaseStatus.COMMITTED.value:
                raise CaseAlreadyCommittedError(
                    f"Receiving case '{case_id}' is already committed."
                )
            if not case_data.get("latest_observation_id") or not case_data.get("reconciliation"):
                raise CaseStateError(
                    f"Receiving case '{case_id}' has no observations to review."
                )

            current_version = int(case_data["case_version"])
            if current_version != expected_case_version:
                raise CaseVersionMismatchError(
                    f"Case '{case_id}' is at version {current_version}, "
                    f"but approval targeted version {expected_case_version}."
                )

            reconciliation_snapshot = case_data["reconciliation"]
            approval_doc = {
                "approval_id": approval_id,
                "case_id": case_id,
                "case_version": expected_case_version,
                "supervisor_uid": actor.uid,
                "supervisor_role": actor.role.value,
                "decision": decision.value,
                "reason": reason,
                "reconciliation_snapshot": reconciliation_snapshot,
                "created_at": firestore.SERVER_TIMESTAMP,
            }

            next_status = (
                CaseStatus.APPROVED.value
                if decision == ApprovalDecision.APPROVED
                else CaseStatus.REJECTED.value
            )
            audit_type = (
                AuditEventType.APPROVAL_GRANTED
                if decision == ApprovalDecision.APPROVED
                else AuditEventType.APPROVAL_REJECTED
            )
            audit_doc = _audit_payload(
                event_id=event_id,
                case_id=case_id,
                actor=actor,
                event_type=audit_type,
                case_version=expected_case_version,
                source_references={
                    "po_id": case_data["po_id"],
                    "asn_id": case_data["asn_id"],
                    "approval_id": approval_id,
                    "observation_id": case_data.get("latest_observation_id"),
                },
                details={"decision": decision.value, "reason": reason},
            )

            transaction.create(approval_ref, approval_doc)
            transaction.update(
                case_ref,
                {
                    "status": next_status,
                    "latest_approval_id": approval_id,
                    "latest_approval_version": expected_case_version,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                },
            )
            transaction.create(audit_ref, audit_doc)

        try:
            _txn_approve(self.db.transaction())
        except ResolveDockError:
            raise
        except GoogleAPICallError as exc:
            logger.exception("Firestore error recording approval for case %s", case_id)
            raise ResolveDockError(
                f"Failed to record supervisor approval: {exc}",
                error_code="FIRESTORE_ERROR",
                status_code=503,
            ) from exc

        snap = approval_ref.get()
        if not snap.exists:
            raise ResolveDockError("Approval recorded but could not be reloaded.", status_code=500)
        return SupervisorApproval.model_validate(snap.to_dict())

    def commit_inventory(
        self,
        *,
        case_id: str,
        expected_case_version: int,
        approval_id: str,
        idempotency_key: str,
        actor: ActorIdentity,
    ) -> CommitReceipt:
        """Atomically validate approval + version and commit inventory movements & balances."""
        assert_supervisor(actor)

        cleaned_key = idempotency_key.strip()
        if not cleaned_key:
            raise PolicyValidationError("idempotency_key must not be blank.")

        idem_doc_id = make_idempotency_doc_id(cleaned_key)
        receipt_ref = self.db.collection(COLLECTION_COMMIT_RECEIPTS).document(idem_doc_id)
        case_ref = self.db.collection(COLLECTION_RECEIVING_CASES).document(case_id)
        approval_ref = self.db.collection(COLLECTION_SUPERVISOR_APPROVALS).document(approval_id)
        event_id = _new_id("EVT")
        audit_ref = self.db.collection(COLLECTION_AUDIT_EVENTS).document(event_id)

        @firestore.transactional
        def _txn_commit(transaction: Any) -> dict[str, Any]:
            # --- 1. ALL FIRESTORE READS FIRST (strictly before any writes) ---
            receipt_snap = receipt_ref.get(transaction=transaction)
            case_snap = case_ref.get(transaction=transaction)
            approval_snap = approval_ref.get(transaction=transaction)

            po_snap = None
            asn_snap = None
            balance_snap = None
            balance_ref = None

            if case_snap.exists:
                case_data_preview = case_snap.to_dict()
                po_ref = self.db.collection(COLLECTION_PURCHASE_ORDERS).document(
                    case_data_preview["po_id"]
                )
                asn_ref = self.db.collection(COLLECTION_SUPPLIER_ASNS).document(
                    case_data_preview["asn_id"]
                )
                balance_id = make_balance_id(
                    case_data_preview["warehouse_id"], case_data_preview["sku"]
                )
                balance_ref = self.db.collection(COLLECTION_INVENTORY_BALANCES).document(balance_id)

                po_snap = po_ref.get(transaction=transaction)
                asn_snap = asn_ref.get(transaction=transaction)
                balance_snap = balance_ref.get(transaction=transaction)

            # --- 2. IDEMPOTENCY & VALIDATION CHECKS (no writes yet) ---
            if receipt_snap.exists:
                existing_receipt = receipt_snap.to_dict()
                if existing_receipt["case_id"] != case_id:
                    raise IdempotencyConflictError(
                        f"Idempotency key '{cleaned_key}' is already bound to case "
                        f"'{existing_receipt['case_id']}', not '{case_id}'."
                    )
                return {"replay": True, "receipt": CommitReceipt.model_validate(existing_receipt)}

            if not case_snap.exists:
                raise ResourceNotFoundError(f"Receiving case '{case_id}' not found.")

            case_data = case_snap.to_dict()
            if case_data["status"] == CaseStatus.COMMITTED.value:
                raise CaseAlreadyCommittedError(
                    f"Receiving case '{case_id}' has already been committed under receipt "
                    f"'{case_data.get('commit_receipt_id')}'."
                )

            current_version = int(case_data["case_version"])
            if current_version != expected_case_version:
                raise CaseVersionMismatchError(
                    f"Receiving case '{case_id}' is at version {current_version}, "
                    f"expected version {expected_case_version}."
                )

            physical_qty = case_data.get("latest_physical_qty")
            damaged_qty = case_data.get("latest_damaged_qty")
            if physical_qty is None or damaged_qty is None:
                raise CaseStateError(
                    f"Receiving case '{case_id}' has no submitted physical observation."
                )

            if not approval_snap.exists:
                raise InvalidApprovalError(f"Supervisor approval '{approval_id}' not found.")

            approval_data = approval_snap.to_dict()
            if approval_data["case_id"] != case_id:
                raise InvalidApprovalError(
                    f"Approval '{approval_id}' belongs to case '{approval_data['case_id']}', "
                    f"not '{case_id}'."
                )
            if approval_data["decision"] != ApprovalDecision.APPROVED.value:
                raise InvalidApprovalError(
                    f"Approval '{approval_id}' has decision '{approval_data['decision']}' "
                    "and does not authorize inventory commit."
                )
            if approval_data.get("supervisor_role") != "SUPERVISOR" or not approval_data.get(
                "supervisor_uid"
            ):
                raise InvalidApprovalError("Approval lacks verified supervisor credentials.")

            approved_version = int(approval_data["case_version"])
            if approved_version != current_version:
                raise StaleApprovalError(
                    f"Approval '{approval_id}' was granted for case_version {approved_version}, "
                    f"which is stale because case '{case_id}' is now at case_version {current_version}."
                )

            if po_snap is None or not po_snap.exists or asn_snap is None or not asn_snap.exists:
                raise ResourceNotFoundError(
                    f"Source PO or ASN for case '{case_id}' could not be found."
                )

            po_data = po_snap.to_dict()
            asn_data = asn_snap.to_dict()

            # Recompute deterministic reconciliation inside the transaction
            reconciliation = reconcile_receiving(
                ordered_qty=int(po_data["ordered_qty"]),
                asn_declared_qty=int(asn_data["declared_qty"]),
                physical_qty=int(physical_qty),
                damaged_qty=int(damaged_qty),
            )

            avail_before = 0
            hold_before = 0
            missing_before = 0
            if balance_snap is not None and balance_snap.exists:
                bal_data = balance_snap.to_dict()
                avail_before = int(bal_data.get("available_qty", 0))
                hold_before = int(bal_data.get("quality_hold_qty", 0))
                missing_before = int(bal_data.get("missing_qty", 0))

            avail_delta = reconciliation.inventory_proposal.available_qty
            hold_delta = reconciliation.inventory_proposal.quality_hold_qty
            missing_delta = 0

            avail_after = avail_before + avail_delta
            hold_after = hold_before + hold_delta
            missing_after = missing_before + missing_delta

            balance_before = BalanceSnapshot(
                available_qty=avail_before,
                quality_hold_qty=hold_before,
                missing_qty=missing_before,
            )
            balance_after = BalanceSnapshot(
                available_qty=avail_after,
                quality_hold_qty=hold_after,
                missing_qty=missing_after,
            )

            # --- 3. ALL FIRESTORE WRITES AFTER ALL READS ---
            movement_ids: list[str] = []
            movement_writes: list[tuple[Any, dict[str, Any]]] = []

            if avail_delta > 0:
                mov_avail_id = f"MOV-{idem_doc_id}-AVAILABLE"
                movement_ids.append(mov_avail_id)
                movement_writes.append(
                    (
                        self.db.collection(COLLECTION_INVENTORY_MOVEMENTS).document(mov_avail_id),
                        {
                            "movement_id": mov_avail_id,
                            "commit_receipt_id": idem_doc_id,
                            "idempotency_key": cleaned_key,
                            "case_id": case_id,
                            "case_version": current_version,
                            "approval_id": approval_id,
                            "warehouse_id": case_data["warehouse_id"],
                            "sku": case_data["sku"],
                            "unit": case_data["unit"],
                            "bucket": InventoryBucket.AVAILABLE.value,
                            "quantity_delta": avail_delta,
                            "actor_uid": actor.uid,
                            "created_at": firestore.SERVER_TIMESTAMP,
                        },
                    )
                )

            if hold_delta > 0:
                mov_hold_id = f"MOV-{idem_doc_id}-QUALITY_HOLD"
                movement_ids.append(mov_hold_id)
                movement_writes.append(
                    (
                        self.db.collection(COLLECTION_INVENTORY_MOVEMENTS).document(mov_hold_id),
                        {
                            "movement_id": mov_hold_id,
                            "commit_receipt_id": idem_doc_id,
                            "idempotency_key": cleaned_key,
                            "case_id": case_id,
                            "case_version": current_version,
                            "approval_id": approval_id,
                            "warehouse_id": case_data["warehouse_id"],
                            "sku": case_data["sku"],
                            "unit": case_data["unit"],
                            "bucket": InventoryBucket.QUALITY_HOLD.value,
                            "quantity_delta": hold_delta,
                            "actor_uid": actor.uid,
                            "created_at": firestore.SERVER_TIMESTAMP,
                        },
                    )
                )

            for mov_ref, mov_doc in movement_writes:
                transaction.create(mov_ref, mov_doc)

            assert balance_ref is not None
            balance_doc = {
                "balance_id": make_balance_id(case_data["warehouse_id"], case_data["sku"]),
                "warehouse_id": case_data["warehouse_id"],
                "sku": case_data["sku"],
                "unit": case_data["unit"],
                "available_qty": avail_after,
                "quality_hold_qty": hold_after,
                "missing_qty": missing_after,
                "last_commit_receipt_id": idem_doc_id,
                "updated_at": firestore.SERVER_TIMESTAMP,
            }
            transaction.set(balance_ref, balance_doc)

            receipt_doc = {
                "commit_receipt_id": idem_doc_id,
                "idempotency_key": cleaned_key,
                "case_id": case_id,
                "case_version": current_version,
                "approval_id": approval_id,
                "warehouse_id": case_data["warehouse_id"],
                "po_id": case_data["po_id"],
                "asn_id": case_data["asn_id"],
                "sku": case_data["sku"],
                "unit": case_data["unit"],
                "available_delta": avail_delta,
                "quality_hold_delta": hold_delta,
                "missing_delta": 0,
                "balance_before": balance_before.model_dump(),
                "balance_after": balance_after.model_dump(),
                "movement_ids": movement_ids,
                "committed_by_uid": actor.uid,
                "committed_by_role": actor.role.value,
                "committed_at": firestore.SERVER_TIMESTAMP,
            }
            transaction.create(receipt_ref, receipt_doc)

            audit_doc = _audit_payload(
                event_id=event_id,
                case_id=case_id,
                actor=actor,
                event_type=AuditEventType.INVENTORY_COMMITTED,
                case_version=current_version,
                source_references={
                    "po_id": case_data["po_id"],
                    "asn_id": case_data["asn_id"],
                    "approval_id": approval_id,
                    "observation_id": case_data.get("latest_observation_id"),
                },
                transaction_references={
                    "commit_receipt_id": idem_doc_id,
                    "idempotency_key": cleaned_key,
                    "movement_ids": movement_ids,
                    "balance_id": make_balance_id(case_data["warehouse_id"], case_data["sku"]),
                },
                details={
                    "available_delta": avail_delta,
                    "quality_hold_delta": hold_delta,
                    "missing_delta": 0,
                    "balance_after": balance_after.model_dump(),
                },
            )
            transaction.create(audit_ref, audit_doc)

            transaction.update(
                case_ref,
                {
                    "status": CaseStatus.COMMITTED.value,
                    "commit_receipt_id": idem_doc_id,
                    "reconciliation": reconciliation.model_dump(),
                    "updated_at": firestore.SERVER_TIMESTAMP,
                },
            )
            return {"replay": False}

        try:
            outcome = _txn_commit(self.db.transaction(max_attempts=10))
        except ResolveDockError:
            raise
        except GoogleAPICallError as exc:
            logger.exception("Firestore transaction failure committing case %s", case_id)
            raise ResolveDockError(
                f"Inventory commit transaction failed: {exc}",
                error_code="FIRESTORE_TRANSACTION_ERROR",
                status_code=503,
            ) from exc

        if outcome["replay"]:
            receipt: CommitReceipt = outcome["receipt"]
            receipt.idempotent_replay = True
            return receipt

        saved_receipt = self.repo.get_commit_receipt_by_id(idem_doc_id)
        if saved_receipt is None:
            raise ResolveDockError("Commit succeeded but receipt could not be reloaded.", status_code=500)
        saved_receipt.idempotent_replay = False
        return saved_receipt
