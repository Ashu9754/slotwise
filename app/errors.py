"""Errors the domain can raise. Routes never build HTTP errors by hand."""


# region: errors
class DomainError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFound(DomainError):
    status, code = 404, "not_found"


class Forbidden(DomainError):
    status, code = 403, "forbidden"


class Unauthenticated(DomainError):
    status, code = 401, "unauthenticated"


class Conflict(DomainError):
    status, code = 409, "conflict"


class SlotFull(Conflict):
    code = "slot_full"


class Invalid(DomainError):
    status, code = 422, "invalid"
# endregion
