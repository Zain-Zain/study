"""Shared failure text for jobs; kept import-free so both the queue and handlers can use it."""

READ_ERROR = "We couldn't read this PDF. Try uploading it again."


def error_text(exc: BaseException) -> str:
    return str(exc) or type(exc).__name__


class JobStopped(Exception):
    """Raised by a handler that stopped early because the worker is shutting down."""
