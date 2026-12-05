"""shared job error text. no imports so the queue and the handlers can both use it"""

READ_ERROR = "We couldn't read this PDF. Try uploading it again."


def error_text(exc: BaseException) -> str:
    return str(exc) or type(exc).__name__


class JobStopped(Exception):
    # handler stopped early because the worker is shutting down
    pass
