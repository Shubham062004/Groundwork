from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Protocol

from app.core.config import Settings, get_settings


class Embedder(Protocol):
    """Protocol for normalized dense text embedding models."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed document passages into normalized float vectors."""
        ...

    def embed_query(self, query: str) -> list[float]:
        """Embed a search query into a normalized float vector."""
        ...


class SentenceTransformerEmbedder:
    """Local sentence-transformers embedder (default BAAI/bge-small-en-v1.5, 384-dim)."""

    def __init__(
        self,
        *,
        model_name: str,
        dimension: int = 384,
        batch_size: int = 32,
    ) -> None:
        self._model_name = model_name
        self._dimension = dimension
        self._batch_size = batch_size
        self._model: object | None = None

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def _get_model(self) -> object:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self._model_name)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        vectors = model.encode(  # type: ignore[attr-defined]
            texts,
            batch_size=self._batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [row.tolist() for row in vectors]

    def embed_query(self, query: str) -> list[float]:
        formatted = query.strip()
        if "bge-" in self._model_name.lower() and formatted:
            formatted = f"Represent this sentence for searching relevant passages: {formatted}"
        vectors = self.embed_texts([formatted])
        return vectors[0] if vectors else [0.0] * self._dimension


@lru_cache(maxsize=2)
def _cached_embedder(model_name: str, dimension: int, batch_size: int) -> SentenceTransformerEmbedder:
    return SentenceTransformerEmbedder(
        model_name=model_name,
        dimension=dimension,
        batch_size=batch_size,
    )


def get_embedder(settings: Settings | None = None) -> Embedder:
    """Return a cached Embedder configured from application settings."""
    resolved = settings or get_settings()
    return _cached_embedder(
        resolved.embedding_model_name,
        resolved.embedding_dim,
        resolved.embedding_batch_size,
    )


async def embed_texts_async(embedder: Embedder, texts: list[str]) -> list[list[float]]:
    """Run batch passage embedding in a worker thread without blocking the event loop."""
    return await asyncio.to_thread(embedder.embed_texts, texts)


async def embed_query_async(embedder: Embedder, query: str) -> list[float]:
    """Run query embedding in a worker thread without blocking the event loop."""
    return await asyncio.to_thread(embedder.embed_query, query)
