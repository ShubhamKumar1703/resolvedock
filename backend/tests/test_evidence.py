"""Unit tests for private GCS photo evidence validation, upload, audit, and retrieval."""

import hashlib
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api.deps import get_evidence_service
from app.config import Settings
from app.main import create_app
from app.models.schemas import AuditEventType
from app.security.permissions import ActorIdentity, UserRole, get_current_actor
from app.services.evidence_storage import EvidenceStorageService
from app.services.firestore_repository import FirestoreRepository, get_repository
from app.services.ledger import LedgerService
from seed_demo import DEMO_PO_ID, seed_demo
from tests.fake_firestore import FakeFirestoreClient

# Valid minimal 1x1 PNG bytes
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)


class _FakeBlob:
    def __init__(self, bucket_dict: dict[str, tuple[bytes, str]], name: str) -> None:
        self._store = bucket_dict
        self.name = name
        self.metadata: dict[str, str] = {}

    def upload_from_string(self, data: bytes, content_type: str = "") -> None:
        self._store[self.name] = (data, content_type)

    def exists(self) -> bool:
        return self.name in self._store

    def download_as_bytes(self) -> bytes:
        return self._store[self.name][0]

    def delete(self) -> None:
        self._store.pop(self.name, None)


class _FakeBucket:
    def __init__(self, store: dict[str, tuple[bytes, str]]) -> None:
        self._store = store

    def blob(self, path: str) -> _FakeBlob:
        return _FakeBlob(self._store, path)


class _FakeStorageClient:
    def __init__(self) -> None:
        self.buckets: dict[str, dict[str, tuple[bytes, str]]] = {}

    def bucket(self, name: str) -> _FakeBucket:
        return _FakeBucket(self.buckets.setdefault(name, {}))


def _setup_app(max_bytes: int = 10 * 1024 * 1024):
    db = FakeFirestoreClient()
    seed_demo(db)
    repo = FirestoreRepository(db)
    ledger = LedgerService(db, repo=repo)
    op = ActorIdentity(uid="op-ev-01", role=UserRole.OPERATOR, email="op@resolvedock.demo")
    case = ledger.create_receiving_case(po_id=DEMO_PO_ID, actor=op)
    obs = ledger.add_observation(
        case_id=case.case_id, physical_qty=116, damaged_qty=2, actor=op
    )

    storage = _FakeStorageClient()
    settings = Settings(environment="test", evidence_max_bytes=max_bytes)
    ev_service = EvidenceStorageService(
        db, repo=repo, storage_client=storage, settings=settings
    )

    app = create_app(settings)
    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_evidence_service] = lambda: ev_service
    return app, db, repo, storage, case.case_id, obs.observation.observation_id, op


def test_evidence_upload_metadata_audit_and_authorized_download() -> None:
    app, db, repo, storage, case_id, obs_id, op = _setup_app()

    # Unauthenticated upload/download fails closed (401)
    unauth = TestClient(app)
    assert (
        unauth.post(
            f"/api/v1/cases/{case_id}/evidence",
            files={"file": ("damage.png", VALID_PNG_BYTES, "image/png")},
        ).status_code
        == 401
    )

    # Authenticated operator upload succeeds
    app.dependency_overrides[get_current_actor] = lambda: op
    client = TestClient(app)

    upload_resp = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files={"file": ("damage.png", VALID_PNG_BYTES, "image/png")},
        data={"observation_id": obs_id, "caption": "2 crushed cartons"},
    )
    assert upload_resp.status_code == 201
    body = upload_resp.json()
    ev_id = body["evidence_id"]
    expected_sha = hashlib.sha256(VALID_PNG_BYTES).hexdigest()
    assert body["sha256"] == expected_sha
    assert body["size_bytes"] == len(VALID_PNG_BYTES)
    assert body["observation_id"] == obs_id
    assert body["uploaded_by_uid"] == op.uid
    assert body["gcs_bucket"] == "resolvedock-hackathon-evidence"
    assert body["gcs_object_path"] == f"cases/{case_id}/evidence/{ev_id}.png"

    # Stored in private fake GCS bucket
    bucket_objs = storage.buckets["resolvedock-hackathon-evidence"]
    assert body["gcs_object_path"] in bucket_objs

    # Audit event recorded with evidence references
    events = repo.get_audit_events_for_case(case_id)
    ev_audits = [e for e in events if e.event_type == AuditEventType.EVIDENCE_UPLOADED]
    assert len(ev_audits) == 1
    assert ev_audits[0].source_references["evidence_id"] == ev_id
    assert ev_audits[0].source_references["sha256"] == expected_sha

    # Authorized content download returns exact bytes with private cache header
    dl_resp = client.get(f"/api/v1/cases/{case_id}/evidence/{ev_id}/content")
    assert dl_resp.status_code == 200
    assert dl_resp.content == VALID_PNG_BYTES
    assert dl_resp.headers["cache-control"] == "private, no-store"

    # Unauthenticated download rejected (401)
    app.dependency_overrides.pop(get_current_actor)
    assert (
        client.get(f"/api/v1/cases/{case_id}/evidence/{ev_id}/content").status_code
        == 401
    )


def test_evidence_rejects_invalid_mime_spoofed_bytes_and_oversized_file() -> None:
    app, _, _, _, case_id, _, op = _setup_app(max_bytes=20)
    app.dependency_overrides[get_current_actor] = lambda: op
    client = TestClient(app)

    # Unsupported MIME type
    bad_mime = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files={"file": ("doc.txt", b"hello", "text/plain")},
    )
    assert bad_mime.status_code == 422

    # Spoofed PNG magic bytes
    spoofed = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files={"file": ("fake.png", b"NOTAPNG!!", "image/png")},
    )
    assert spoofed.status_code == 422

    # Oversized file (> 20 bytes)
    oversized = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        files={"file": ("big.png", VALID_PNG_BYTES, "image/png")},
    )
    assert oversized.status_code == 413
