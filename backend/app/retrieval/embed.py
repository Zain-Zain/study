import logging
import threading
import time
from collections.abc import Callable

import numpy as np

logger = logging.getLogger(__name__)

MODEL_NAME = "BAAI/bge-small-en-v1.5"

_embedder: Callable[[list[str]], list] | None = None
_model = None
_model_lock = threading.Lock()
_failed_at: float | None = None
RETRY_AFTER_S = 600.0  # shortcut: a failed model load is not retried for 10 minutes; restart to force


def set_embedder(fn: Callable[[list[str]], list] | None) -> None:
    global _embedder
    _embedder = fn


def _fastembed(texts: list[str]) -> list:
    global _model, _failed_at
    with _model_lock:
        if _model is None:
            if _failed_at is not None and time.monotonic() - _failed_at < RETRY_AFTER_S:
                raise RuntimeError("embedding model failed to load recently")
            try:
                # lazy: the first use downloads the model
                from fastembed import TextEmbedding

                _model = TextEmbedding(MODEL_NAME)
            except Exception:
                _failed_at = time.monotonic()
                raise
    return list(_model.embed(texts))


def embed(texts: list[str]) -> list[bytes | None]:
    """float32 bytes per text; all None if embedding is unavailable (BM25 still works)."""
    if not texts:
        return []
    try:
        vectors = (_embedder or _fastembed)(texts)
        return [np.asarray(v, dtype=np.float32).tobytes() for v in vectors]
    except Exception:
        logger.warning("embedding failed; falling back to keyword search only", exc_info=True)
        return [None] * len(texts)
