from __future__ import annotations


class FrostError(RuntimeError):
    """Raised when Frost returns an error or a response cannot be processed."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        details: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.details = details
