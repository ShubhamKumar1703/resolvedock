"""Operator & shared receiving intake endpoints (POs, ASNs, cases, observations)."""

from fastapi import APIRouter, Depends, status

from app.api.deps import get_ledger_service, get_repository
from app.models.schemas import (
    AddObservationRequest,
    AddObservationResponse,
    CreateCaseRequest,
    InventoryBalance,
    Observation,
    PurchaseOrder,
    PurchaseOrderWithASN,
    ReceivingCase,
)
from app.security.permissions import ActorIdentity, UserRole, require_roles
from app.services.exceptions import ResourceNotFoundError
from app.services.firestore_repository import FirestoreRepository
from app.services.ledger import LedgerService

router = APIRouter(prefix="/api/v1", tags=["intake"])


@router.get("/purchase-orders", response_model=list[PurchaseOrder])
async def list_purchase_orders(
    _actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    repo: FirestoreRepository = Depends(get_repository),
) -> list[PurchaseOrder]:
    """List available purchase orders."""
    return repo.list_purchase_orders()


@router.get("/purchase-orders/{po_id}", response_model=PurchaseOrderWithASN)
async def get_purchase_order(
    po_id: str,
    _actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    repo: FirestoreRepository = Depends(get_repository),
) -> PurchaseOrderWithASN:
    """Retrieve a purchase order and its linked supplier ASN."""
    po = repo.get_purchase_order(po_id)
    if po is None:
        raise ResourceNotFoundError(f"Purchase Order '{po_id}' not found.")
    asn = repo.get_asn_for_po(po_id)
    return PurchaseOrderWithASN(purchase_order=po, supplier_asn=asn)


@router.get("/inventory/balances/{warehouse_id}/{sku}", response_model=InventoryBalance)
async def get_inventory_balance(
    warehouse_id: str,
    sku: str,
    _actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    repo: FirestoreRepository = Depends(get_repository),
) -> InventoryBalance:
    """Retrieve current inventory balance projection for a warehouse and SKU."""
    balance = repo.get_inventory_balance(warehouse_id, sku)
    if balance is None:
        raise ResourceNotFoundError(
            f"Inventory balance not found for warehouse '{warehouse_id}' and SKU '{sku}'."
        )
    return balance


@router.post("/cases", response_model=ReceivingCase, status_code=status.HTTP_201_CREATED)
async def create_case(
    payload: CreateCaseRequest,
    actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    ledger: LedgerService = Depends(get_ledger_service),
) -> ReceivingCase:
    """Create a receiving case anchored to immutable PO and ASN snapshots."""
    return ledger.create_receiving_case(
        po_id=payload.po_id,
        asn_id=payload.asn_id,
        case_id=payload.case_id,
        actor=actor,
    )


@router.post(
    "/cases/{case_id}/observations",
    response_model=AddObservationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_case_observation(
    case_id: str,
    payload: AddObservationRequest,
    actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    ledger: LedgerService = Depends(get_ledger_service),
) -> AddObservationResponse:
    """Append a physical count / damage observation and compute deterministic reconciliation."""
    return ledger.add_observation(
        case_id=case_id,
        physical_qty=payload.physical_qty,
        damaged_qty=payload.damaged_qty,
        actor=actor,
        expected_case_version=payload.expected_case_version,
        source=payload.source,
        transcript_excerpt=payload.transcript_excerpt,
        notes=payload.notes,
        evidence_ids=payload.evidence_ids,
    )


@router.get("/cases/{case_id}/observations", response_model=list[Observation])
async def list_case_observations(
    case_id: str,
    _actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    repo: FirestoreRepository = Depends(get_repository),
) -> list[Observation]:
    """List append-only observations for a receiving case."""
    case = repo.get_case(case_id)
    if case is None:
        raise ResourceNotFoundError(f"Receiving case '{case_id}' not found.")
    return repo.get_observations_for_case(case_id)
