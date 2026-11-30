"""Thread-safe in-memory Firestore test double for isolated unit tests.

NOTE: This test double is used ONLY for unit tests. Live GCP Firestore
transactions are tested separately in tests/test_firestore_integration.py.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import threading
from typing import Any

from google.api_core.exceptions import AlreadyExists, NotFound
from google.cloud import firestore


def _materialize_timestamps(obj: Any, now: datetime) -> Any:
    if obj is firestore.SERVER_TIMESTAMP:
        return now
    if isinstance(obj, dict):
        return {k: _materialize_timestamps(v, now) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_materialize_timestamps(v, now) for v in obj]
    return copy.deepcopy(obj)


class FakeDocumentSnapshot:
    def __init__(self, reference: FakeDocumentReference, data: dict[str, Any] | None) -> None:
        self.reference = reference
        self.id = reference.id
        self._data = copy.deepcopy(data) if data is not None else None
        self.exists = self._data is not None

    def to_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self._data) if self._data is not None else {}


class FakeDocumentReference:
    def __init__(self, db: FakeFirestoreClient, collection_name: str, doc_id: str) -> None:
        self._db = db
        self._collection = collection_name
        self.id = doc_id

    def get(self, transaction: FakeTransaction | None = None) -> FakeDocumentSnapshot:
        if transaction is not None:
            return transaction._read(self)
        with self._db._lock:
            col = self._db._store.get(self._collection, {})
            return FakeDocumentSnapshot(self, col.get(self.id))

    def set(self, data: dict[str, Any]) -> None:
        now = datetime.now(timezone.utc)
        with self._db._lock:
            col = self._db._store.setdefault(self._collection, {})
            col[self.id] = _materialize_timestamps(data, now)

    def create(self, data: dict[str, Any]) -> None:
        now = datetime.now(timezone.utc)
        with self._db._lock:
            col = self._db._store.setdefault(self._collection, {})
            if self.id in col:
                raise AlreadyExists(f"Document {self._collection}/{self.id} already exists")
            col[self.id] = _materialize_timestamps(data, now)

    def update(self, data: dict[str, Any]) -> None:
        now = datetime.now(timezone.utc)
        with self._db._lock:
            col = self._db._store.setdefault(self._collection, {})
            if self.id not in col:
                raise NotFound(f"Document {self._collection}/{self.id} not found")
            col[self.id].update(_materialize_timestamps(data, now))

    def delete(self) -> None:
        with self._db._lock:
            col = self._db._store.get(self._collection, {})
            col.pop(self.id, None)


class FakeQuery:
    def __init__(
        self,
        db: FakeFirestoreClient,
        collection_name: str,
        filters: list[tuple[str, str, Any]] | None = None,
        limit_count: int | None = None,
    ) -> None:
        self._db = db
        self._collection = collection_name
        self._filters = filters or []
        self._limit = limit_count

    def where(self, filter: Any = None, **kwargs: Any) -> FakeQuery:  # noqa: A002
        field = filter.field_path
        op = filter.op_string
        val = filter.value
        return FakeQuery(
            self._db,
            self._collection,
            filters=[*self._filters, (field, op, val)],
            limit_count=self._limit,
        )

    def limit(self, count: int) -> FakeQuery:
        return FakeQuery(self._db, self._collection, filters=self._filters, limit_count=count)

    def stream(self) -> list[FakeDocumentSnapshot]:
        with self._db._lock:
            col = self._db._store.get(self._collection, {})
            results: list[FakeDocumentSnapshot] = []
            for doc_id, data in col.items():
                if self._matches(data):
                    ref = FakeDocumentReference(self._db, self._collection, doc_id)
                    results.append(FakeDocumentSnapshot(ref, data))
            if self._limit is not None:
                results = results[: self._limit]
            return results

    def _matches(self, data: dict[str, Any]) -> bool:
        for field, op, val in self._filters:
            if op == "==":
                if data.get(field) != val:
                    return False
            else:
                raise NotImplementedError(f"Operator '{op}' not implemented in FakeQuery")
        return True


class FakeCollectionReference:
    def __init__(self, db: FakeFirestoreClient, collection_name: str) -> None:
        self._db = db
        self._name = collection_name

    def document(self, doc_id: str) -> FakeDocumentReference:
        return FakeDocumentReference(self._db, self._name, doc_id)

    def where(self, filter: Any = None, **kwargs: Any) -> FakeQuery:  # noqa: A002
        return FakeQuery(self._db, self._name).where(filter=filter)

    def limit(self, count: int) -> FakeQuery:
        return FakeQuery(self._db, self._name, limit_count=count)

    def stream(self) -> list[FakeDocumentSnapshot]:
        return FakeQuery(self._db, self._name).stream()


class FakeTransaction:
    """Simulates Firestore read-before-write enforcement and atomic commit/rollback."""

    def __init__(self, db: FakeFirestoreClient) -> None:
        self._db = db
        self._write_started = False
        self._ops: list[tuple[str, FakeDocumentReference, dict[str, Any]]] = []

        # Required by @firestore.transactional decorator internals
        self._id: bytes | None = b"fake-txn"
        self._max_attempts = 3
        self._read_only = False

    @property
    def in_progress(self) -> bool:
        return self._id is not None

    def _begin(self, retry_id: Any = None) -> None:
        self._id = b"fake-txn"
        self._write_started = False
        self._ops.clear()

    def _clean_up(self) -> None:
        self._id = None
        self._ops.clear()

    def _rollback(self) -> None:
        self._ops.clear()
        self._id = None

    def _commit(self) -> list[Any]:
        now = datetime.now(timezone.utc)
        for op, ref, payload in self._ops:
            col = self._db._store.setdefault(ref._collection, {})
            if op == "create":
                if ref.id in col:
                    raise AlreadyExists(f"Document {ref._collection}/{ref.id} already exists")
                col[ref.id] = _materialize_timestamps(payload, now)
            elif op == "set":
                col[ref.id] = _materialize_timestamps(payload, now)
            elif op == "update":
                if ref.id not in col:
                    raise NotFound(f"Document {ref._collection}/{ref.id} not found")
                col[ref.id].update(_materialize_timestamps(payload, now))
        self._id = None
        return []

    def _read(self, ref: FakeDocumentReference) -> FakeDocumentSnapshot:
        if self._write_started:
            raise RuntimeError("Firestore transaction violation: read attempted after write!")
        col = self._db._store.get(ref._collection, {})
        return FakeDocumentSnapshot(ref, col.get(ref.id))

    def create(self, ref: FakeDocumentReference, data: dict[str, Any]) -> None:
        self._write_started = True
        self._ops.append(("create", ref, copy.deepcopy(data)))

    def set(self, ref: FakeDocumentReference, data: dict[str, Any]) -> None:
        self._write_started = True
        self._ops.append(("set", ref, copy.deepcopy(data)))

    def update(self, ref: FakeDocumentReference, data: dict[str, Any]) -> None:
        self._write_started = True
        self._ops.append(("update", ref, copy.deepcopy(data)))


class FakeFirestoreClient:
    """Thread-safe in-memory Firestore client for unit testing."""

    def __init__(self) -> None:
        self._store: dict[str, dict[str, dict[str, Any]]] = {}
        self._lock = threading.RLock()

    def collection(self, name: str) -> FakeCollectionReference:
        return FakeCollectionReference(self, name)

    def transaction(self, max_attempts: int = 5, read_only: bool = False) -> FakeTransaction:
        txn = FakeTransaction(self)
        txn._max_attempts = max_attempts
        txn._read_only = read_only
        return txn
