"""Embedding backend protocols and lazy-loaded local encoder for semantic graph entry.

Adheres strictly to the intfloat/multilingual-e5 specification:
- Prefix 'query: ' for queries.
- Prefix 'passage: ' for passages.
- Mean pooling, L2 normalization, float32 embeddings.
- Lazy imports so app startup does not import torch/sentence-transformers when semantic search is disabled.
"""
import hashlib
import logging
import threading
from typing import Optional, Protocol, runtime_checkable

import numpy as np

from ..config import settings

logger = logging.getLogger(__name__)


@runtime_checkable
class EmbeddingBackend(Protocol):
    """Protocol for embedding encoders."""

    def encode_queries(self, texts: list[str], *, batch_size: int = 32) -> np.ndarray:
        """Encode queries with query prefix and L2 normalization."""
        ...

    def encode_passages(self, texts: list[str], *, batch_size: int = 32) -> np.ndarray:
        """Encode passages with passage prefix and L2 normalization."""
        ...

    @property
    def dimension(self) -> int:
        """Embedding dimension."""
        ...

    @property
    def max_tokens(self) -> int:
        """Maximum context length supported by encoder."""
        ...

    @property
    def model_name(self) -> str:
        """Model identifier."""
        ...

    @property
    def revision(self) -> str:
        """Model commit/revision SHA."""
        ...


class LocalSentenceTransformerBackend:
    """Local SentenceTransformer encoder with lazy initialization, lock protection, and strict prefix handling."""

    _instance: Optional["LocalSentenceTransformerBackend"] = None
    _lock = threading.Lock()

    def __init__(self, model_name: Optional[str] = None, revision: Optional[str] = None):
        self._model_name = model_name or settings.graph_embedding_model
        self._revision = revision or settings.graph_embedding_revision
        self._model = None
        self._dimension: Optional[int] = None
        self._max_tokens: Optional[int] = None
        self._init_lock = threading.Lock()

    @classmethod
    def get_instance(cls, model_name: Optional[str] = None, revision: Optional[str] = None) -> "LocalSentenceTransformerBackend":
        with cls._lock:
            if (
                cls._instance is None
                or cls._instance._model_name != (model_name or settings.graph_embedding_model)
                or cls._instance._revision != (revision or settings.graph_embedding_revision)
            ):
                cls._instance = cls(model_name, revision)
            return cls._instance

    @classmethod
    def reset(cls) -> None:
        with cls._lock:
            cls._instance = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        with self._init_lock:
            if self._model is not None:
                return
            logger.info("Loading local embedding model %s (revision: %s)", self._model_name, self._revision)
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as err:
                raise ImportError(
                    "sentence-transformers is required for semantic graph entry. "
                    "Install optional dependencies from requirements-semantic.txt"
                ) from err

            model = SentenceTransformer(self._model_name, revision=self._revision)
            get_dim = getattr(model, "get_embedding_dimension", None) or getattr(model, "get_sentence_embedding_dimension")
            self._dimension = int(get_dim())
            self._max_tokens = int(getattr(model, "max_seq_length", 512))
            self._model = model
            logger.info(
                "Embedding model %s loaded successfully (dimension: %d, max_seq_length: %d)",
                self._model_name,
                self._dimension,
                self._max_tokens,
            )

    @property
    def dimension(self) -> int:
        self._ensure_loaded()
        return self._dimension  # type: ignore

    @property
    def max_tokens(self) -> int:
        self._ensure_loaded()
        return self._max_tokens  # type: ignore

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def revision(self) -> str:
        return self._revision

    def _prefix_texts(self, texts: list[str], prefix: str) -> list[str]:
        prefixed = []
        for t in texts:
            clean = " ".join(t.split())
            if not clean.startswith(prefix):
                clean = prefix + clean
            prefixed.append(clean)
        return prefixed

    def _l2_normalize(self, vectors: np.ndarray) -> np.ndarray:
        vectors = vectors.astype(np.float32)
        norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
        # Avoid division by zero
        norms = np.maximum(norms, 1e-12)
        return vectors / norms

    def encode_queries(self, texts: list[str], *, batch_size: int = 32) -> np.ndarray:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        self._ensure_loaded()
        prefixed = self._prefix_texts(texts, "query: ")
        with self._init_lock:
            embeddings = self._model.encode(  # type: ignore
                prefixed,
                batch_size=batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        embeddings = np.asarray(embeddings, dtype=np.float32)
        return self._l2_normalize(embeddings)

    def passage_token_count(self, text: str) -> int:
        """Count the exact prefixed input without the encoder's silent truncation."""
        self._ensure_loaded()
        value = self._prefix_texts([text], 'passage: ')[0]
        return len(self._model.tokenizer(value, truncation=False, add_special_tokens=True)['input_ids'])

    def encode_passages(self, texts: list[str], *, batch_size: int = 32) -> np.ndarray:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        self._ensure_loaded()
        prefixed = self._prefix_texts(texts, "passage: ")
        with self._init_lock:
            embeddings = self._model.encode(  # type: ignore
                prefixed,
                batch_size=batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        embeddings = np.asarray(embeddings, dtype=np.float32)
        return self._l2_normalize(embeddings)


class FakeEmbeddingBackend:
    """Deterministic, lightweight embedding backend for testing mechanisms and contracts."""

    def __init__(
        self,
        dimension: int = 64,
        max_tokens: int = 512,
        model_name: str = "mock-e5-base",
        revision: str = "test-revision-1",
    ):
        self._dimension = dimension
        self._max_tokens = max_tokens
        self._model_name = model_name
        self._revision = revision

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def revision(self) -> str:
        return self._revision

    def _hash_vector(self, text: str) -> np.ndarray:
        # Generate pseudo-deterministic float32 vector using sha256
        vec = np.zeros(self._dimension, dtype=np.float32)
        h = hashlib.sha256(text.encode("utf-8")).digest()
        # Seed pseudo-random with digest
        seed = int.from_bytes(h[:4], "big")
        rng = np.random.RandomState(seed)
        vec = rng.randn(self._dimension).astype(np.float32)
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec /= norm
        return vec

    def encode_queries(self, texts: list[str], *, batch_size: int = 32) -> np.ndarray:
        if not texts:
            return np.empty((0, self._dimension), dtype=np.float32)
        res = [self._hash_vector(f"query: {t.strip()}") for t in texts]
        return np.vstack(res)

    def encode_passages(self, texts: list[str], *, batch_size: int = 32) -> np.ndarray:
        if not texts:
            return np.empty((0, self._dimension), dtype=np.float32)
        res = [self._hash_vector(f"passage: {t.strip()}") for t in texts]
        return np.vstack(res)


def get_embedding_backend() -> EmbeddingBackend:
    """Return configured embedding backend."""
    return LocalSentenceTransformerBackend.get_instance()
