"""Authenticated damage photo evidence upload and private retrieval endpoints."""

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status

from app.api.deps import get_evidence_service
from app.models.schemas import EvidenceRecord
from app.security.permissions import ActorIdentity, UserRole, require_roles
from app.services.evidence_storage import EvidenceStorageService
from app.services.exceptions import ResourceNotFoundError
from app.services.firestore_repository import FirestoreRepository, get_repository

router = APIRouter(prefix="/api/v1/cases/{case_id}/evidence", tags=["evidence"])


@router.post("", response_model=EvidenceRecord, status_code=status.HTTP_201_CREATED)
async def upload_case_evidence(
    case_id: str,
    file: UploadFile = File(...),
    observation_id: str | None = Form(default=None),
    caption: str | None = Form(default=None),
    actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    evidence_service: EvidenceStorageService = Depends(get_evidence_service),
) -> EvidenceRecord:
    """Upload a damage photo to private GCS and record Firestore evidence metadata."""
    content = await file.read()
    return evidence_service.upload_evidence(
        case_id=case_id,
        file_bytes=content,
        content_type=file.content_type or "",
        actor=actor,
        observation_id=observation_id or None,
        caption=caption or None,
    )


@router.get("", response_model=list[EvidenceRecord])
async def list_case_evidence(
    case_id: str,
    _actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    repo: FirestoreRepository = Depends(get_repository),
) -> list[EvidenceRecord]:
    """List verified evidence metadata records associated with a receiving case."""
    case = repo.get_case(case_id)
    if case is None:
        raise ResourceNotFoundError(f"Receiving case '{case_id}' not found.")
    return repo.get_evidence_for_case(case_id)


@router.get("/{evidence_id}/content")
async def get_evidence_content(
    case_id: str,
    evidence_id: str,
    actor: ActorIdentity = Depends(require_roles(UserRole.OPERATOR, UserRole.SUPERVISOR)),
    evidence_service: EvidenceStorageService = Depends(get_evidence_service),
) -> Response:
    """Stream private evidence photo bytes for an authenticated operator or supervisor."""
    data, content_type, filename = evidence_service.download_evidence_bytes(
        case_id=case_id,
        evidence_id=evidence_id,
        actor=actor,
    )
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'inline; filename="{filename}"',
        },
    )
