"""Case retrieval, reconciliation inspection, audit trail, and commit receipt endpoints."""

from fastapi import APIRouter, Depends

from app.api.deps import get_repository
from app.models.schemas import (
    AuditEvent,
    CaseDetailResponse,
    CommitReceipt,
    ReceivingCase,
    ReconciliationResult,
)
from app.security.permissions import ActorIdentity, UserRole, require_roles
from app.services.exceptions import CaseStateError, ResourceNotFoundError
from app.services.firestore_repository import FirestoreRepository

router = APIRouter(prefix="/api/v1/cases", tags=["cases"])


@router.get("", response_model=list[ReceivingCase])
async def list_cases(
    _actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    repo: FirestoreRepository = Depends(get_repository),
) -> list[ReceivingCase]:
    """List receiving cases."""
    return repo.list_cases()


@router.get("/{case_id}", response_model=CaseDetailResponse)
async def get_case_detail(
    case_id: str,
    _actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    repo: FirestoreRepository = Depends(get_repository),
) -> CaseDetailResponse:
    """Retrieve a receiving case along with observations, approvals, evidence, audit events, and receipt."""
    case = repo.get_case(case_id)
    if case is None:
        raise ResourceNotFoundError(f"Receiving case '{case_id}' not found.")

    receipt = (
        repo.get_commit_receipt_by_id(case.commit_receipt_id)
        if case.commit_receipt_id
        else None
    )
    return CaseDetailResponse(
        case=case,
        observations=repo.get_observations_for_case(case_id),
        approvals=repo.get_approvals_for_case(case_id),
        evidence=repo.get_evidence_for_case(case_id),
        audit_events=repo.get_audit_events_for_case(case_id),
        commit_receipt=receipt,
    )


@router.get("/{case_id}/reconciliation", response_model=ReconciliationResult)
async def get_case_reconciliation(
    case_id: str,
    _actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    repo: FirestoreRepository = Depends(get_repository),
) -> ReconciliationResult:
    """Retrieve deterministic three-source reconciliation for the latest observation."""
    case = repo.get_case(case_id)
    if case is None:
        raise ResourceNotFoundError(f"Receiving case '{case_id}' not found.")
    if case.reconciliation is None:
        raise CaseStateError(
            f"Receiving case '{case_id}' has no reconciliation yet; submit an observation first."
        )
    return case.reconciliation


@router.get("/{case_id}/commit-receipt", response_model=CommitReceipt)
async def get_case_commit_receipt(
    case_id: str,
    _actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    repo: FirestoreRepository = Depends(get_repository),
) -> CommitReceipt:
    """Retrieve the inventory commit receipt for a committed receiving case."""
    case = repo.get_case(case_id)
    if case is None:
        raise ResourceNotFoundError(f"Receiving case '{case_id}' not found.")
    if not case.commit_receipt_id:
        raise ResourceNotFoundError(
            f"Receiving case '{case_id}' has not been committed yet."
        )
    receipt = repo.get_commit_receipt_by_id(case.commit_receipt_id)
    if receipt is None:
        raise ResourceNotFoundError(
            f"Commit receipt '{case.commit_receipt_id}' not found."
        )
    return receipt


@router.get("/{case_id}/audit-events", response_model=list[AuditEvent])
async def get_case_audit_events(
    case_id: str,
    _actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    repo: FirestoreRepository = Depends(get_repository),
) -> list[AuditEvent]:
    """Retrieve chronological append-only application audit events for a case."""
    case = repo.get_case(case_id)
    if case is None:
        raise ResourceNotFoundError(f"Receiving case '{case_id}' not found.")
    return repo.get_audit_events_for_case(case_id)
