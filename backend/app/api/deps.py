"""FastAPI dependency providers for repository and ledger services."""

from fastapi import Depends

from app.services.evidence_storage import EvidenceStorageService, get_storage_client
from app.services.firestore_repository import FirestoreRepository, get_repository
from app.services.ledger import LedgerService


def get_ledger_service(
    repo: FirestoreRepository = Depends(get_repository),
) -> LedgerService:
    """Return LedgerService backed by the configured Firestore client."""
    return LedgerService(repo.db, repo=repo)


def get_evidence_service(
    repo: FirestoreRepository = Depends(get_repository),
) -> EvidenceStorageService:
    """Return EvidenceStorageService backed by Firestore and private GCS."""
    return EvidenceStorageService(
        repo.db,
        repo=repo,
        storage_client=get_storage_client(),
    )
