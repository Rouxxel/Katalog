"""Shared exception types raised by extractors and external service clients."""


class ExtractionError(Exception):
    """Raised when source content cannot be read or extracted."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class UpstreamError(Exception):
    """Raised when an external service (LLM, search, speech) fails."""

    def __init__(self, service: str, message: str):
        super().__init__(f"{service}: {message}")
        self.service = service
        self.message = message
