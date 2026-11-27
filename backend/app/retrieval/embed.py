import logging
from collections.abc import Callable

import numpy as np

logger = logging.getLogger(__name__)

MODEL_NAME = "BAAI/bge-small-en-v1.5"

_embedder: Callable[[list[str]], list] | None = None
_model = None


def set_embedder(fn: Callable[[list[str]], list] | None) -> None:
    global _embedder
    _embedder = fn


def _fastembed(texts: list[str]) -> list:
    global _model
    if _model is None:
        from fastembed import TextEmbedding  # lazy: the first use downloads the model

        _model = TextEmbedding(MODEL_NAME)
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
