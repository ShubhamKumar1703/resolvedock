"""Domain exceptions for ResolveDock policy engine, approvals, and ledger."""


class ResolveDockError(Exception):
    """Base application exception."""

    status_code: int = 400
    error_code: str = "RESOLVEDOCK_ERROR"

    def __init__(self, message: str, *, error_code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        if error_code is not None:
            self.error_code = error_code
        if status_code is not None:
            self.status_code = status_code


class PolicyValidationError(ResolveDockError):
    status_code = 422
    error_code = "POLICY_VALIDATION_ERROR"


class ResourceNotFoundError(ResolveDockError):
    status_code = 404
    error_code = "RESOURCE_NOT_FOUND"


class AuthenticationError(ResolveDockError):
    status_code = 401
    error_code = "UNAUTHENTICATED"


class AuthorizationError(ResolveDockError):
    status_code = 403
    error_code = "FORBIDDEN"


class CaseVersionMismatchError(ResolveDockError):
    status_code = 409
    error_code = "CASE_VERSION_MISMATCH"


class StaleApprovalError(ResolveDockError):
    status_code = 409
    error_code = "STALE_APPROVAL"


class InvalidApprovalError(ResolveDockError):
    status_code = 400
    error_code = "INVALID_APPROVAL"


class CaseAlreadyCommittedError(ResolveDockError):
    status_code = 409
    error_code = "CASE_ALREADY_COMMITTED"


class IdempotencyConflictError(ResolveDockError):
    status_code = 409
    error_code = "IDEMPOTENCY_CONFLICT"


class CaseStateError(ResolveDockError):
    status_code = 409
    error_code = "INVALID_CASE_STATE"
