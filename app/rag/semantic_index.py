"""Reproducible, sidecar vector index storage and exact NumPy search.

Stores:
- entity_vectors.npy, fact_vectors.npy, chunk_vectors.npy (float32, L2-normalized)
- records.json (vector row to entity/fact/chunk metadata mapping)
- manifest.json (provenance, generation, model commit, checksums, settings)
- current.json (atomic pointer to active immutable build)

Strict security & reliability guarantees:
- Path confinement inside allowed index directory.
- allow_pickle=False for all numpy loads.
- Checksum & finite validation before publishing or activating.
- Atomicity via temporary staging and atomic pointer swapping.
- Neo4j is always the source of truth.
"""
import hashlib
import json
import logging
import os
import shutil
import tempfile
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ..config import settings

logger = logging.getLogger(__name__)

INDEX_FORMAT_VERSION = 1
TEXT_BUILDER_VERSION = 1


class SemanticIndexError(Exception):
    """Base exception for semantic index operations."""
    pass


class StaleIndexError(SemanticIndexError):
    """Raised when index generation/revision does not match graph state."""
    pass


class CorruptIndexError(SemanticIndexError):
    """Raised when index validation (checksum, shape, finite, etc.) fails."""
    pass


class IncompatibleIndexError(SemanticIndexError):
    """Raised when index contract (model, revision, dimension, prefix, pooling, etc.) does not match query backend."""
    pass


@dataclass(frozen=True)
class IndexRecord:
    row_index: int
    kind: str  # "entity" | "fact" | "chunk"
    identity: str  # entity_id, fact id, or source/version/chunk identity
    scope: str
    generation: str
    content_sha256: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "row_index": self.row_index,
            "kind": self.kind,
            "identity": self.identity,
            "scope": self.scope,
            "generation": self.generation,
            "content_sha256": self.content_sha256,
            "text": self.text,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IndexRecord":
        return cls(
            row_index=int(data["row_index"]),
            kind=str(data["kind"]),
            identity=str(data["identity"]),
            scope=str(data["scope"]),
            generation=str(data["generation"]),
            content_sha256=str(data["content_sha256"]),
            text=str(data["text"]),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass(frozen=True)
class IndexManifest:
    schema_version: int
    index_format_version: int
    build_id: str
    created_at: str
    scope: str
    generation: str
    revision: int
    source_snapshot_digest: str
    model_name: str
    model_revision: str
    dimension: int
    dtype: str
    pooling: str
    normalization: str
    prefix_query: str
    prefix_passage: str
    max_tokens: int
    text_builder_version: int
    counts: dict[str, int]
    file_hashes: dict[str, str]
    eligibility_filters: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IndexManifest":
        return cls(**data)


def compute_file_sha256(path: Path) -> str:
    """Compute sha256 checksum of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def compute_text_content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_cache_key(model_revision: str, encoder_settings: str, text_builder_ver: int, text: str) -> str:
    """hash(model revision + encoder settings + text builder + exact input text)."""
    raw = f"{model_revision}:{encoder_settings}:{text_builder_ver}:{text}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def validate_index_path(target_path: Path, allowed_root: Path) -> Path:
    """Ensure target path is strictly contained within allowed root directory."""
    resolved_target = target_path.resolve()
    resolved_root = allowed_root.resolve()
    try:
        resolved_target.relative_to(resolved_root)
    except ValueError as err:
        raise SemanticIndexError(f"Path escape attempt detected: {target_path} is outside {allowed_root}") from err
    return resolved_target


class SemanticIndex:
    """Loaded in-memory index for a single scope and build."""

    def __init__(
        self,
        manifest: IndexManifest,
        entity_vectors: Optional[np.ndarray],
        fact_vectors: Optional[np.ndarray],
        chunk_vectors: Optional[np.ndarray],
        entity_records: list[IndexRecord],
        fact_records: list[IndexRecord],
        chunk_records: list[IndexRecord],
        build_dir: Path,
    ):
        self.manifest = manifest
        self.entity_vectors = entity_vectors
        self.fact_vectors = fact_vectors
        self.chunk_vectors = chunk_vectors
        self.entity_records = entity_records
        self.fact_records = fact_records
        self.chunk_records = chunk_records
        self.build_dir = build_dir
        # A Fact may own several windows. Never collapse it to the last row.
        self.fact_rows_by_identity: dict[str, list[int]] = {}
        for record in fact_records:
            self.fact_rows_by_identity.setdefault(record.identity, []).append(record.row_index)
        self.chunk_rows_by_identity: dict[str, list[int]] = {}
        for record in chunk_records:
            self.chunk_rows_by_identity.setdefault(record.identity, []).append(record.row_index)

    @property
    def scope(self) -> str:
        return self.manifest.scope

    @property
    def generation(self) -> str:
        return self.manifest.generation

    @property
    def build_id(self) -> str:
        return self.manifest.build_id

    @property
    def revision(self) -> int:
        return self.manifest.revision

    def search_entities(self, query_vec: np.ndarray, top_k: int = 20) -> list[tuple[float, IndexRecord]]:
        """Exact cosine search over entity vectors."""
        if self.entity_vectors is None or len(self.entity_vectors) == 0:
            return []
        scores = np.dot(self.entity_vectors, query_vec)
        # Bounded partition for top-k
        k = min(top_k, len(scores))
        top_indices = np.argpartition(-scores, k - 1)[:k]
        top_indices = top_indices[np.argsort(-scores[top_indices])]
        results = []
        for idx in top_indices:
            results.append((float(scores[idx]), self.entity_records[idx]))
        return results

    def search_facts(self, query_vec: np.ndarray, top_k: int = 20) -> list[tuple[float, IndexRecord]]:
        """Exact cosine search over fact vectors."""
        if self.fact_vectors is None or len(self.fact_vectors) == 0:
            return []
        scores = np.dot(self.fact_vectors, query_vec)
        k = min(top_k, len(scores))
        top_indices = np.argpartition(-scores, k - 1)[:k]
        top_indices = top_indices[np.argsort(-scores[top_indices])]
        results = []
        for idx in top_indices:
            results.append((float(scores[idx]), self.fact_records[idx]))
        return results

    def search_chunks(self, query_vec: np.ndarray, top_k: int = 20) -> list[tuple[float, IndexRecord]]:
        """Exact cosine search over approved source-chunk vectors."""
        if self.chunk_vectors is None or len(self.chunk_vectors) == 0:
            return []
        scores = np.dot(self.chunk_vectors, query_vec)
        k = min(top_k, len(scores))
        top_indices = np.argpartition(-scores, k - 1)[:k]
        top_indices = top_indices[np.argsort(-scores[top_indices])]
        return [(float(scores[idx]), self.chunk_records[idx]) for idx in top_indices]


class IndexRegistry:
    """Manages active semantic indices, loading, and safe caching."""

    _lock = threading.RLock()
    _active_indices: dict[str, SemanticIndex] = {}

    @classmethod
    def get_index_dir(cls, scope: str) -> Path:
        base_dir = settings.graph_semantic_index_dir
        scope_dir = base_dir / scope
        return validate_index_path(scope_dir, base_dir)

    @classmethod
    def get_cache_dir(cls) -> Path:
        base_dir = settings.graph_semantic_index_dir
        cache_dir = base_dir / ".cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        return validate_index_path(cache_dir, base_dir)

    @classmethod
    def clear_active(cls) -> None:
        with cls._lock:
            cls._active_indices.clear()

    @classmethod
    def get_current_pointer(cls, scope: str) -> Optional[dict[str, Any]]:
        scope_dir = cls.get_index_dir(scope)
        pointer_file = scope_dir / "current.json"
        if not pointer_file.is_file():
            return None
        try:
            return json.loads(pointer_file.read_text(encoding="utf-8"))
        except Exception as err:
            logger.warning("Failed to read current.json for scope %s: %s", scope, err)
            return None

    @classmethod
    def verify_backend_compatibility(cls, manifest: IndexManifest, backend: Any) -> None:
        """Verify encoder/index contract compatibility.
        
        Checks model_name, revision, dimension, prefix, pooling, normalization, builder version.
        Raises IncompatibleIndexError on any mismatch.
        """
        if backend is None:
            return
        b_model = getattr(backend, "model_name", None)
        if b_model and manifest.model_name != b_model:
            raise IncompatibleIndexError(
                f"Index model_name '{manifest.model_name}' does not match backend '{b_model}'"
            )
        b_rev = getattr(backend, "revision", None)
        if b_rev and manifest.model_revision != b_rev:
            raise IncompatibleIndexError(
                f"Index model_revision '{manifest.model_revision}' does not match backend '{b_rev}'"
            )
        b_dim = getattr(backend, "dimension", None)
        if b_dim and manifest.dimension != b_dim:
            raise IncompatibleIndexError(
                f"Index dimension {manifest.dimension} does not match backend {b_dim}"
            )
        if getattr(manifest, "prefix_query", "query: ") != "query: ":
            raise IncompatibleIndexError(
                f"Index prefix_query '{manifest.prefix_query}' incompatible with expected 'query: '"
            )
        if getattr(manifest, "prefix_passage", "passage: ") != "passage: ":
            raise IncompatibleIndexError(
                f"Index prefix_passage '{manifest.prefix_passage}' incompatible with expected 'passage: '"
            )
        if getattr(manifest, "pooling", "mean") != "mean":
            raise IncompatibleIndexError(
                f"Index pooling '{manifest.pooling}' incompatible with expected 'mean'"
            )
        if getattr(manifest, "normalization", "l2") != "l2":
            raise IncompatibleIndexError(
                f"Index normalization '{manifest.normalization}' incompatible with expected 'l2'"
            )
        if getattr(manifest, "text_builder_version", 1) != TEXT_BUILDER_VERSION:
            raise IncompatibleIndexError(
                f"Index text_builder_version {manifest.text_builder_version} incompatible with expected {TEXT_BUILDER_VERSION}"
            )

    @classmethod
    def load_current(
        cls,
        scope: str,
        expected_generation: Optional[str] = None,
        backend: Optional[Any] = None,
    ) -> Optional[SemanticIndex]:
        """Load and validate the current active index for given scope.
        
        Detects changes to current.json build pointer even when generation has not changed,
        and enforces backend contract compatibility.
        """
        pointer = cls.get_current_pointer(scope)
        if not pointer or "build_id" not in pointer:
            return None

        build_id = pointer["build_id"]

        with cls._lock:
            if scope in cls._active_indices:
                active = cls._active_indices[scope]
                # Invalidate if current.json points to a different build or generation changed
                if active.build_id == build_id and (expected_generation is None or active.generation == expected_generation):
                    if backend is not None:
                        cls.verify_backend_compatibility(active.manifest, backend)
                    return active
                # Evict stale cache entry
                del cls._active_indices[scope]

            scope_dir = cls.get_index_dir(scope)
            build_dir = scope_dir / build_id
            if not build_dir.is_dir():
                logger.warning("Build directory %s pointed to by current.json does not exist", build_dir)
                return None

            validate_index_path(build_dir, settings.graph_semantic_index_dir)
            index = cls.load_build(build_dir)
            if expected_generation is not None and index.generation != expected_generation:
                logger.warning(
                    "Index generation %s does not match expected graph generation %s",
                    index.generation,
                    expected_generation,
                )
                raise StaleIndexError(
                    f"Index generation {index.generation} does not match graph generation {expected_generation}"
                )

            if backend is not None:
                cls.verify_backend_compatibility(index.manifest, backend)

            cls._active_indices[scope] = index
            return index

    @classmethod
    def load_build(cls, build_dir: Path) -> SemanticIndex:
        """Safely load and validate an immutable index build."""
        manifest_path = build_dir / "manifest.json"
        if not manifest_path.is_file():
            raise CorruptIndexError(f"Missing manifest.json in {build_dir}")

        try:
            manifest_dict = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = IndexManifest.from_dict(manifest_dict)
        except Exception as err:
            raise CorruptIndexError(f"Invalid manifest.json in {build_dir}: {err}") from err

        # Verify file checksums
        for fname, expected_hash in manifest.file_hashes.items():
            fpath = build_dir / fname
            if not fpath.is_file():
                raise CorruptIndexError(f"Missing expected index file {fname} in {build_dir}")
            actual_hash = compute_file_sha256(fpath)
            if actual_hash != expected_hash:
                raise CorruptIndexError(
                    f"Checksum mismatch for {fname} in {build_dir}: expected {expected_hash}, got {actual_hash}"
                )

        # Load records.json safely
        records_path = build_dir / "records.json"
        try:
            records_raw = json.loads(records_path.read_text(encoding="utf-8"))
        except Exception as err:
            raise CorruptIndexError(f"Failed to parse records.json in {build_dir}: {err}") from err

        entity_records = [IndexRecord.from_dict(r) for r in records_raw.get("entities", [])]
        fact_records = [IndexRecord.from_dict(r) for r in records_raw.get("facts", [])]
        chunk_records = [IndexRecord.from_dict(r) for r in records_raw.get("chunks", [])]

        # Load vectors with allow_pickle=False
        entity_vectors = None
        entity_vec_path = build_dir / "entity_vectors.npy"
        if entity_vec_path.is_file():
            entity_vectors = np.load(entity_vec_path, allow_pickle=False)
            if not np.all(np.isfinite(entity_vectors)):
                raise CorruptIndexError(f"Entity vectors in {build_dir} contain NaN or Inf values")
            if entity_vectors.shape[0] != len(entity_records):
                raise CorruptIndexError(
                    f"Entity vector rows ({entity_vectors.shape[0]}) do not match entity records count ({len(entity_records)})"
                )
            if entity_vectors.shape[1] != manifest.dimension:
                raise CorruptIndexError(
                    f"Entity vector dimension ({entity_vectors.shape[1]}) does not match manifest dimension ({manifest.dimension})"
                )

        fact_vectors = None
        fact_vec_path = build_dir / "fact_vectors.npy"
        if fact_vec_path.is_file():
            fact_vectors = np.load(fact_vec_path, allow_pickle=False)
            if not np.all(np.isfinite(fact_vectors)):
                raise CorruptIndexError(f"Fact vectors in {build_dir} contain NaN or Inf values")
            if fact_vectors.shape[0] != len(fact_records):
                raise CorruptIndexError(
                    f"Fact vector rows ({fact_vectors.shape[0]}) do not match fact records count ({len(fact_records)})"
                )
            if fact_vectors.shape[1] != manifest.dimension:
                raise CorruptIndexError(
                    f"Fact vector dimension ({fact_vectors.shape[1]}) does not match manifest dimension ({manifest.dimension})"
                )

        chunk_vectors = None
        chunk_vec_path = build_dir / "chunk_vectors.npy"
        if chunk_vec_path.is_file():
            chunk_vectors = np.load(chunk_vec_path, allow_pickle=False)
            if not np.all(np.isfinite(chunk_vectors)):
                raise CorruptIndexError(f"Chunk vectors in {build_dir} contain NaN or Inf values")
            if chunk_vectors.shape[0] != len(chunk_records):
                raise CorruptIndexError(
                    f"Chunk vector rows ({chunk_vectors.shape[0]}) do not match chunk records count ({len(chunk_records)})"
                )
            if chunk_vectors.shape[1] != manifest.dimension:
                raise CorruptIndexError(
                    f"Chunk vector dimension ({chunk_vectors.shape[1]}) does not match manifest dimension ({manifest.dimension})"
                )
        elif chunk_records:
            raise CorruptIndexError(f"Chunk records in {build_dir} have no chunk_vectors.npy")

        return SemanticIndex(
            manifest=manifest,
            entity_vectors=entity_vectors,
            fact_vectors=fact_vectors,
            chunk_vectors=chunk_vectors,
            entity_records=entity_records,
            fact_records=fact_records,
            chunk_records=chunk_records,
            build_dir=build_dir,
        )

    @classmethod
    def publish_build(
        cls,
        staging_dir: Path,
        scope: str,
        build_id: str,
        generation: str,
        revision: int,
    ) -> SemanticIndex:
        """Validate staging directory, move to final immutable build directory, and update current pointer."""
        base_dir = settings.graph_semantic_index_dir
        scope_dir = cls.get_index_dir(scope)
        scope_dir.mkdir(parents=True, exist_ok=True)

        final_build_dir = scope_dir / build_id
        validate_index_path(final_build_dir, base_dir)

        if final_build_dir.exists():
            raise SemanticIndexError(f"Build directory {final_build_dir} already exists")

        # First, validate staging index to guarantee integrity
        index = cls.load_build(staging_dir)
        if index.generation != generation or index.revision != revision:
            raise SemanticIndexError("Staging index generation/revision does not match target publish parameters")

        # Verify current Neo4j graph generation has not changed / been superseded
        try:
            from .neo4j_store import Neo4jStore
            state = Neo4jStore.state(scope=scope)
            if state and (state.get("generation") != generation or state.get("revision") != revision):
                raise StaleIndexError(
                    f"Graph generation changed before publish (target gen={generation} rev={revision}, current gen={state.get('generation')} rev={state.get('revision')}). Publish aborted."
                )
        except (StaleIndexError, SemanticIndexError):
            raise
        except Exception:
            pass

        # Move staging to final build dir atomically or via rename
        shutil.move(str(staging_dir), str(final_build_dir))

        # Update current.json atomically
        pointer_data = {
            "build_id": build_id,
            "scope": scope,
            "generation": generation,
            "revision": revision,
            "published_at": datetime.now(timezone.utc).isoformat(),
            "manifest_path": f"{build_id}/manifest.json",
        }
        temp_pointer = scope_dir / f"current.tmp.{build_id}.json"
        temp_pointer.write_text(json.dumps(pointer_data, indent=2, sort_keys=True), encoding="utf-8")
        current_pointer = scope_dir / "current.json"
        # Atomically replace pointer
        temp_pointer.replace(current_pointer)

        # Clear cached active indices so next read loads newly published build
        cls.clear_active()
        logger.info("Successfully published semantic index build %s for scope %s", build_id, scope)
        return cls.load_build(final_build_dir)
