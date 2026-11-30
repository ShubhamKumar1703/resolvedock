"""Private Google Cloud Storage evidence upload, retrieval, and Firestore metadata."""

from __future__ import annotations

from functools import lru_cache
import hashlib
import logging
from typing import Any
import uuid

from google.api_core.exceptions import GoogleAPICallError
from google.cloud import firestore, storage

from app.config import Settings, get_settings
from app.models.schemas import AuditEventType, EvidenceRecord
from app.security.permissions import ActorIdentity, assert_operator_or_supervisor
from app.services.exceptions import (
    CaseStateError,
    PolicyValidationError,
    ResolveDockError,
    ResourceNotFoundError,
)
from app.services.firestore_repository import (
    COLLECTION_AUDIT_EVENTS,
    COLLECTION_EVIDENCE,
    FirestoreRepository,
)

logger = logging.getLogger("resolvedock.evidence")

ALLOWED_IMAGE_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def _matches_magic_bytes(content_type: str, data: bytes) -> bool:
    if content_type == "image/jpeg":
        return len(data) >= 3 and data[:3] == b"\xff\xd8\xff"
    if content_type == "image/png":
        return len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n"
    if content_type == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


@lru_cache
def _cached_storage_client(project_id: str) -> storage.Client:
    return storage.Client(project=project_id)


def get_storage_client(settings: Settings | None = None) -> storage.Client:
    cfg = settings or get_settings()
    return _cached_storage_client(cfg.gcp_project_id)


class EvidenceStorageService:
    """Stores damage photographs in private GCS and records metadata in Firestore."""

    def __init__(
        self,
        db: Any,
        *,
        repo: FirestoreRepository | None = None,
        storage_client: Any | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.cfg = settings or get_settings()
        self.db = db
        self.repo = repo or FirestoreRepository(db)
        self.storage = storage_client or get_storage_client(self.cfg)

    def upload_evidence(
        self,
        *,
        case_id: str,
        file_bytes: bytes,
        content_type: str,
        actor: ActorIdentity,
        observation_id: str | None = None,
        caption: str | None = None,
    ) -> EvidenceRecord:
        """Validate image, upload bytes to private GCS, verify storage, and record audit trail."""
        assert_operator_or_supervisor(actor)

        normalized_type = (content_type or "").split(";", 1)[0].strip().lower()
        if normalized_type not in ALLOWED_IMAGE_TYPES:
            raise PolicyValidationError(
                f"Unsupported image MIME type '{normalized_type}'. Allowed: image/jpeg, image/png, image/webp."
            )

        if not file_bytes:
            raise PolicyValidationError("Uploaded image file is empty.")

        if len(file_bytes) > self.cfg.evidence_max_bytes:
            raise ResolveDockError(
                f"Image exceeds maximum allowed size of {self.cfg.evidence_max_bytes} bytes.",
                error_code="PAYLOAD_TOO_LARGE",
                status_code=413,
            )

        if not _matches_magic_bytes(normalized_type, file_bytes):
            raise PolicyValidationError(
                f"File contents do not match declared MIME type '{normalized_type}'."
            )

        case = self.repo.get_case(case_id)
        if case is None:
            raise ResourceNotFoundError(f"Receiving case '{case_id}' not found.")

        if observation_id:
            obs_snap = self.db.collection("observations").document(observation_id).get()
            if not obs_snap.exists or obs_snap.to_dict().get("case_id") != case_id:
                raise CaseStateError(
                    f"Observation '{observation_id}' does not belong to case '{case_id}'."
                )

        evidence_id = f"EVD-{uuid.uuid4().hex[:12]}"
        ext = ALLOWED_IMAGE_TYPES[normalized_type]
        object_path = f"cases/{case_id}/evidence/{evidence_id}{ext}"
        sha256_hex = hashlib.sha256(file_bytes).hexdigest()

        bucket = self.storage.bucket(self.cfg.gcs_evidence_bucket)
        blob = bucket.blob(object_path)
        blob.metadata = {
            "evidence_id": evidence_id,
            "case_id": case_id,
            "uploaded_by_uid": actor.uid,
            "sha256": sha256_hex,
        }

        try:
            blob.upload_from_string(file_bytes, content_type=normalized_type)
            if not blob.exists():
                raise ResolveDockError(
                    "GCS upload did not verify object existence.",
                    error_code="GCS_VERIFICATION_FAILED",
                    status_code=502,
                )
        except ResolveDockError:
            raise
        except GoogleAPICallError as exc:
            logger.exception("GCS upload failed for case=%s", case_id)
            raise ResolveDockError(
                f"Failed to upload evidence photo to Cloud Storage: {exc}",
                error_code="GCS_UPLOAD_ERROR",
                status_code=503,
            ) from exc

        event_id = f"EVT-{uuid.uuid4().hex[:12]}"
        ev_doc = {
            "evidence_id": evidence_id,
            "case_id": case_id,
            "observation_id": observation_id,
            "gcs_bucket": self.cfg.gcs_evidence_bucket,
            "gcs_object_path": object_path,
            "content_type": normalized_type,
            "size_bytes": len(file_bytes),
            "sha256": sha256_hex,
            "caption": caption.strip() if caption else None,
            "uploaded_by_uid": actor.uid,
            "uploaded_by_role": actor.role.value,
            "uploaded_at": firestore.SERVER_TIMESTAMP,
        }
        audit_doc = {
            "event_id": event_id,
            "case_id": case_id,
            "actor_uid": actor.uid,
            "actor_role": actor.role.value,
            "event_type": AuditEventType.EVIDENCE_UPLOADED.value,
            "case_version": case.case_version,
            "timestamp": firestore.SERVER_TIMESTAMP,
            "source_references": {
                "evidence_id": evidence_id,
                "observation_id": observation_id,
                "gcs_bucket": self.cfg.gcs_evidence_bucket,
                "gcs_object_path": object_path,
                "sha256": sha256_hex,
            },
            "transaction_references": {},
            "details": {
                "content_type": normalized_type,
                "size_bytes": len(file_bytes),
                "note": "Photograph is supporting evidence only; does not independently establish liability.",
            },
        }

        try:
            self.db.collection(COLLECTION_EVIDENCE).document(evidence_id).create(ev_doc)
            self.db.collection(COLLECTION_AUDIT_EVENTS).document(event_id).create(audit_doc)
        except GoogleAPICallError as exc:
            logger.exception("Firestore metadata write failed for evidence=%s", evidence_id)
            try:
                blob.delete()
            except Exception:
                pass
            raise ResolveDockError(
                f"Failed to persist evidence metadata: {exc}",
                error_code="FIRESTORE_ERROR",
                status_code=503,
            ) from exc

        saved_snap = self.db.collection(COLLECTION_EVIDENCE).document(evidence_id).get()
        return EvidenceRecord.model_validate(saved_snap.to_dict())

    def download_evidence_bytes(
        self,
        *,
        case_id: str,
        evidence_id: str,
        actor: ActorIdentity,
    ) -> tuple[bytes, str, str]:
        """Download private evidence image bytes for an authorized operator or supervisor."""
        assert_operator_or_supervisor(actor)

        snap = self.db.collection(COLLECTION_EVIDENCE).document(evidence_id).get()
        if not snap.exists:
            raise ResourceNotFoundError(f"Evidence '{evidence_id}' not found.")

        record = EvidenceRecord.model_validate(snap.to_dict())
        if record.case_id != case_id:
            raise ResourceNotFoundError(
                f"Evidence '{evidence_id}' does not belong to case '{case_id}'."
            )

        bucket = self.storage.bucket(record.gcs_bucket)
        blob = bucket.blob(record.gcs_object_path)
        try:
            data = blob.download_as_bytes()
        except GoogleAPICallError as exc:
            logger.exception("GCS download failed for evidence=%s", evidence_id)
            raise ResolveDockError(
                f"Failed to retrieve evidence photo: {exc}",
                error_code="GCS_DOWNLOAD_ERROR",
                status_code=503,
            ) from exc

        ext = ALLOWED_IMAGE_TYPES.get(record.content_type, ".bin")
        return data, record.content_type, f"{record.evidence_id}{ext}"
