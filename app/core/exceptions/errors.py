class AppError(Exception):
    """Base exception for all application domain errors."""


class NotFoundError(AppError):
    """Raised when a requested resource does not exist."""

    def __init__(self, resource: str, key: str) -> None:
        super().__init__(f"'{resource}' not found with key '{key}'")


class ConflictError(AppError):
    """Raised when a resource violates uniqueness or state constraints."""

    def __init__(self, resource: str, key: str) -> None:
        super().__init__(f"Conflict with '{resource}' and key '{key}'")


class BadRequestError(AppError):
    """Raised when a domain rule rejects the request payload."""


class UnauthorizedError(AppError):
    """Raised when the caller is not authenticated or the token is invalid."""


class ForbiddenError(AppError):
    """Raised when the authenticated caller lacks permission for the action."""


class LLMUnavailableError(AppError):
    """Raised when the upstream LLM provider fails or is unreachable."""
