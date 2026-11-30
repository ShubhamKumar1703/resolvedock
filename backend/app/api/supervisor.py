"""Protected supervisor-only approval and transactional inventory commit endpoints."""

from fastapi import APIRouter, Depends, status

from app.api.deps import get_ledger_service
from app.models.schemas import (
    ApprovalRequest,
    CommitInventoryRequest,
    CommitReceipt,
    SupervisorApproval,
)
from app.security.permissions import ActorIdentity, UserRole, require_roles
from app.services.ledger import LedgerService

router = APIRouter(prefix="/api/v1/supervisor", tags=["supervisor"])


@router.post(
    "/cases/{case_id}/approvals",
    response_model=SupervisorApproval,
    status_code=status.HTTP_201_CREATED,
)
async def create_supervisor_approval(
    case_id: str,
    payload: ApprovalRequest,
    actor: ActorIdentity = Depends(require_roles(UserRole.SUPERVISOR)),
    ledger: LedgerService = Depends(get_ledger_service),
) -> SupervisorApproval:
    """Record a supervisor approval or rejection bound to an exact case_version."""
    return ledger.record_supervisor_approval(
        case_id=case_id,
        expected_case_version=payload.case_version,
        decision=payload.decision,
        actor=actor,
        reason=payload.reason,
    )


@router.post("/cases/{case_id}/commit", response_model=CommitReceipt)
async def commit_case_inventory(
    case_id: str,
    payload: CommitInventoryRequest,
    actor: ActorIdentity = Depends(require_roles(UserRole.SUPERVISOR)),
    ledger: LedgerService = Depends(get_ledger_service),
) -> CommitReceipt:
    """Execute atomic, idempotent inventory commit for an approved receiving case."""
    return ledger.commit_inventory(
        case_id=case_id,
        expected_case_version=payload.case_version,
        approval_id=payload.approval_id,
        idempotency_key=payload.idempotency_key,
        actor=actor,
    )
