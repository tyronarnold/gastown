"""Service-layer errors (PLAN.md §8 conventions).

Each error carries the HTTP status the routes answer with; the app registers
one exception handler that turns any ``ServiceError`` into
``{"detail": message}``. The LLM chat flow catches the same errors and reports
``str(error)`` as the failed action's ``error``.
"""


class ServiceError(Exception):
    """A request the services refused. ``str(error)`` is the human-readable detail."""

    status_code = 400

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class InvalidInputError(ServiceError):
    """400: bad ticker format, quantity <= 0, unknown side, insufficient cash/shares."""

    status_code = 400


class NotFoundError(ServiceError):
    """404: e.g. removing a ticker that is not on the watchlist."""

    status_code = 404


class PriceUnavailableError(ServiceError):
    """409: the price cache has no price for the ticker yet."""

    status_code = 409
