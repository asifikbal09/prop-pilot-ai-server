class AppError(Exception):
    """Base for all application errors. Each subclass carries its HTTP status."""

    status_code: int = 500
    message: str = "Something went wrong"
    headers: dict[str, str] | None = None

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)


class BadRequestError(AppError):
    """Raised when the request is valid in shape but breaks a business rule."""

    status_code = 400
    message = "Bad request"


class UnauthorizedError(AppError):
    """Raised when the caller is not logged in, or the token is bad."""

    status_code = 401
    message = "Not authenticated"
    headers = {"WWW-Authenticate": "Bearer"}


class ForbiddenError(AppError):
    """Raised when the caller is logged in but not allowed to do this."""

    status_code = 403
    message = "Not allowed"


class NotFoundError(AppError):
    """Raised when a resource is not found."""

    status_code = 404

    def __init__(self, resource: str, key: str) -> None:
        super().__init__(f"{resource} not found with key '{key}'")


class ConflictError(AppError):
    """Raised when a resource already exists."""

    status_code = 409

    def __init__(self, resource: str, key: str) -> None:
        super().__init__(f"{resource} already exists with key '{key}'")


class LLMUnavailableError(AppError):
    """Raised when the LLM provider fails."""

    status_code = 503
    message = "The assistant is unavailable. Try again later."
