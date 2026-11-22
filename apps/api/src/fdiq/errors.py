class DomainError(Exception):
    status_code = 400
    title = "Request Failed"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class Forbidden(DomainError):
    status_code = 403
    title = "Forbidden"


class NotFound(DomainError):
    status_code = 404
    title = "Not Found"


class Conflict(DomainError):
    status_code = 409
    title = "Conflict"


class InvalidOperation(DomainError):
    status_code = 422
    title = "Unprocessable Content"


class RateLimited(DomainError):
    status_code = 429
    title = "Too Many Requests"
