import logging
from functools import lru_cache
from time import perf_counter

from fastembed import TextEmbedding

from .config import settings

logger = logging.getLogger(__name__)
MAX_EMBED_CHARS = 3500


@lru_cache(maxsize=1)
def get_model() -> TextEmbedding:
    started = perf_counter()
    logger.info("Loading local embedding model %s", settings.embedding_model)
    model = TextEmbedding(model_name=settings.embedding_model)
    logger.info("Embedding model ready in %.1f seconds", perf_counter() - started)
    return model


def embed_many(texts: list[str]) -> list[list[float]]:
    cleaned = [" ".join(text.split())[:MAX_EMBED_CHARS] or " " for text in texts]
    if not cleaned:
        return []
    started = perf_counter()
    vectors = [vector.tolist() for vector in get_model().embed(cleaned)]
    logger.info("Embedded %d text(s) in %.2f seconds", len(cleaned), perf_counter() - started)
    return vectors


def embed(text: str) -> list[float]:
    return embed_many([text])[0]
