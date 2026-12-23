"""Build and publish reproducible sidecar semantic vector index from read-only Neo4j graph.

Guarantees:
- Read-only export from Neo4j; NEVER issues CREATE/MERGE/SET/DELETE queries.
- Graph generation verified before export and before publish; aborts if graph changes.
- Windowing for long evidence passages preserving full condition offsets.
- Embedding cache based on sha256(model_revision + settings + builder_version + exact_text).
- Atomic publish into data/search_indexes/<scope>/<build_id> with current.json pointer.
"""
import argparse
import hashlib
import json
import logging
import os
import shutil
import sys
import tempfile
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings
from app.rag.embeddings import EmbeddingBackend, LocalSentenceTransformerBackend, get_embedding_backend
from app.rag.graph_schema import normalized
from app.rag.neo4j_store import Neo4jStore, GraphUnavailable
from app.rag.semantic_index import (
    INDEX_FORMAT_VERSION,
    TEXT_BUILDER_VERSION,
    IndexManifest,
    IndexRecord,
    IndexRegistry,
    compute_cache_key,
    compute_file_sha256,
    compute_text_content_hash,
    validate_index_path,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("build_semantic_index")


def serialize_entity_passage(node: dict, doc_titles: Optional[list[str]] = None) -> str:
    """Format entity into semantic passage text."""
    parts = []
    name = (node.get("name") or "").strip()
    kind = (node.get("kind") or "").strip()
    parts.append(f"{name} ({kind})")

    meta = {}
    if node.get("metadata_json"):
        try:
            meta = json.loads(node["metadata_json"])
        except Exception:
            pass

    for key in ("display_name_vi", "display_name_en", "description"):
        val = node.get(key) or meta.get(key)
        if val and isinstance(val, str) and val.strip() and val.strip() != name:
            parts.append(val.strip())

    aliases = [
        a.strip()
        for a in node.get("aliases") or []
        if a.strip() and a.strip().casefold() != name.casefold()
    ]
    if aliases:
        seen = set()
        unique_aliases = [a for a in aliases if not (a.casefold() in seen or seen.add(a.casefold()))]
        parts.append("Aliases: " + ", ".join(unique_aliases[:8]))

    if doc_titles:
        parts.append("Policy context: " + ", ".join(doc_titles[:2]))

    return " | ".join(parts)


def serialize_fact_passage(
    fact: dict,
    doc_title: str = "",
    window_text: Optional[str] = None,
) -> str:
    """Format fact triple and evidence into semantic passage text."""
    sub = (fact.get("source_node") or "").strip()
    rel = (fact.get("relation") or "").strip()
    obj = (fact.get("target_node") or "").strip()
    triple = f"{sub} {rel} {obj}".strip()
    evidence = window_text if window_text is not None else (fact.get("evidence") or "").strip()

    parts = []
    if doc_title:
        parts.append(f"Policy: {doc_title}")
    if triple:
        parts.append(triple)
    if evidence:
        parts.append(f"Evidence: {evidence}")

    qualifiers = fact.get("qualifiers")
    if isinstance(qualifiers, str) and qualifiers.strip():
        try:
            qualifiers = json.loads(qualifiers)
        except Exception:
            qualifiers = {}
    if isinstance(qualifiers, dict) and qualifiers:
        q_str = ", ".join(f"{k}={v}" for k, v in sorted(qualifiers.items()))
        parts.append(f"Conditions: {q_str}")

    return "\n".join(parts)


def serialize_chunk_passage(chunk: dict, window_text: Optional[str] = None) -> str:
    """Format source text with provenance labels for direct passage retrieval."""
    parts = []
    title = (chunk.get("title") or "").strip()
    source = (chunk.get("source") or "").strip()
    content = (window_text if window_text is not None else chunk.get("content", "")).strip()
    if title:
        parts.append(f"Policy: {title}")
    if source:
        parts.append(f"Source: {source}")
    if content:
        parts.append(f"Source passage:\n{content}")
    return "\n".join(parts)


def chunk_long_evidence(text: str, max_chars: int = 1200, overlap: int = 200) -> list[tuple[int, int, str]]:
    """Slice long evidence into sliding character windows with offsets."""
    text = text.strip()
    if len(text) <= max_chars:
        return [(0, len(text), text)]

    windows = []
    start = 0
    text_len = len(text)
    while start < text_len:
        end = min(start + max_chars, text_len)
        slice_text = text[start:end].strip()
        windows.append((start, end, slice_text))
        if end >= text_len:
            break
        start += max_chars - overlap
    return windows


def export_graph_records(
    scope: str,
    as_of: str,
    status: str = "approved",
) -> dict[str, Any]:
    """Perform read-only queries against Neo4j for approved Entities, Facts, and Chunks."""
    state = Neo4jStore.query(
        "MATCH (s:HRGraphV2:GraphState {scope:$scope}) RETURN s.generation AS generation, s.revision AS revision, s.ready AS ready",
        scope=scope,
    )
    if not state or not state[0]["ready"]:
        raise GraphUnavailable(f"Primary Neo4j graph for scope '{scope}' is unavailable or not ready.")
    generation = state[0]["generation"]
    revision = state[0]["revision"]

    # 1. Fetch approved documents for title mapping
    doc_rows = Neo4jStore.query(
        """
        MATCH (d:HRGraphV2:Document {scope:$scope})
        WHERE d.status = $status AND coalesce(d.effective_from, '') <= $as_of
        RETURN d.source AS source, d.title AS title, d.version AS version
        """,
        scope=scope,
        status=status,
        as_of=as_of,
    )
    doc_titles = {r["source"]: r["title"] for r in doc_rows}

    # 1b. Fetch each approved source chunk once. Chunks are independently
    # indexed so prose not captured well by fact extraction remains searchable.
    chunk_rows = Neo4jStore.query(
        """
        MATCH (d:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->
              (c:HRGraphV2:Chunk {scope:$scope})
        WHERE d.status=$status AND c.status=$status
          AND coalesce(d.effective_from,'') <= $as_of
          AND coalesce(c.effective_from,'') <= $as_of
          AND d.version=c.version AND d.source=c.source
          AND coalesce(c.content,'') <> ''
        RETURN c.chunk_id AS chunk_id, c.source AS source, c.version AS version,
               c.document_id AS document_id, c.chunk_index AS chunk_index,
               c.content AS content, d.title AS title
        ORDER BY c.source, c.version, c.chunk_index, c.chunk_id
        """,
        scope=scope,
        status=status,
        as_of=as_of,
    )

    # 2. Fetch approved entities directly (fast scan)
    entity_rows = Neo4jStore.query(
        """
        MATCH (e:HRGraphV2:Entity {scope:$scope})
        WHERE e.kind <> 'Value'
        RETURN e.entity_id AS id, e.name AS name, e.kind AS kind, e.aliases AS aliases,
               e.metadata_json AS metadata_json, e.display_name_vi AS display_name_vi,
               e.display_name_en AS display_name_en, e.description AS description
        """,
        scope=scope,
    )

    # 3. Fetch approved facts directly (fast scan)
    fact_rows = Neo4jStore.query(
        """
        MATCH (f:HRGraphV2:Fact {scope:$scope})
        WHERE f.status = $status
          AND coalesce(f.review_status, '') <> 'quarantined'
          AND coalesce(f.evidence, '') <> ''
        RETURN properties(f) AS f_props
        ORDER BY f_props.id
        """,
        scope=scope,
        status=status,
    )

    # Map supporting document titles to entities using facts in memory
    entity_doc_titles: dict[str, list[str]] = {}
    for r in fact_rows:
        props = r["f_props"]
        s_doc = props.get("source_doc")
        if not s_doc or s_doc not in doc_titles:
            continue
        title = doc_titles[s_doc]
        for eid in (props.get("source_entity_id"), props.get("target_entity_id")):
            if eid:
                titles = entity_doc_titles.setdefault(eid, [])
                if title not in titles and len(titles) < 2:
                    titles.append(title)

    for e in entity_rows:
        e["doc_titles"] = entity_doc_titles.get(e["id"], [])

    return {
        "generation": generation,
        "revision": revision,
        "doc_titles": doc_titles,
        "doc_rows": doc_rows,
        "chunks": chunk_rows,
        "entities": entity_rows,
        "facts": fact_rows,
    }


def build_semantic_index(
    scope: str,
    as_of: Optional[str] = None,
    backend: Optional[EmbeddingBackend] = None,
    batch_size: int = 32,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute index build pipeline with disk cache and atomic staging."""
    as_of = as_of or date.today().isoformat()
    start_time = time.monotonic()
    backend = backend or get_embedding_backend()

    logger.info("Starting semantic graph index export for scope '%s' (as_of: %s)...", scope, as_of)
    data = export_graph_records(scope, as_of)
    generation = data["generation"]
    revision = data["revision"]
    raw_entities = data["entities"]
    raw_facts = data["facts"]
    raw_chunks = data.get("chunks", [])
    doc_titles = data["doc_titles"]

    logger.info(
        "Exported %d entities and %d facts from Neo4j (generation: %s, rev: %d)",
        len(raw_entities),
        len(raw_facts),
        generation,
        revision,
    )

    # 1. Prepare entity index records and texts
    entity_records: list[IndexRecord] = []
    entity_texts: list[str] = []
    for idx, e in enumerate(raw_entities):
        p_text = serialize_entity_passage(e, e.get("doc_titles"))
        content_hash = compute_text_content_hash(p_text)
        rec = IndexRecord(
            row_index=idx,
            kind="entity",
            identity=str(e["id"]),
            scope=scope,
            generation=generation,
            content_sha256=content_hash,
            text=p_text,
            metadata={
                "name": e.get("name", ""),
                "kind": e.get("kind", ""),
                "display_name_vi": e.get("display_name_vi"),
                "display_name_en": e.get("display_name_en"),
                "supporting_doc": (e.get("doc_titles") or [""])[0],
            },
        )
        entity_records.append(rec)
        entity_texts.append(p_text)

    # 2. Prepare fact index records and texts (with windowing for long evidence)
    fact_records: list[IndexRecord] = []
    fact_texts: list[str] = []
    fact_row_idx = 0
    dropped_facts = 0

    for item in raw_facts:
        f = item["f_props"]
        doc_title = item.get("doc_title") or doc_titles.get(f.get("source_doc", ""), "")
        evidence = f.get("evidence", "")
        windows = chunk_long_evidence(evidence, max_chars=1200, overlap=200)

        for win_idx, (start_off, end_off, win_text) in enumerate(windows):
            p_text = serialize_fact_passage(f, doc_title, win_text)
            content_hash = compute_text_content_hash(p_text)
            rec = IndexRecord(
                row_index=fact_row_idx,
                kind="fact",
                identity=str(f["id"]),
                scope=scope,
                generation=generation,
                content_sha256=content_hash,
                text=p_text,
                metadata={
                    "source_doc": f.get("source_doc", ""),
                    "chunk_id": f.get("chunk_id", ""),
                    "document_id": f.get("document_id", ""),
                    "version": f.get("version", ""),
                    "relation": f.get("relation", ""),
                    "source_node": f.get("source_node", ""),
                    "target_node": f.get("target_node", ""),
                    "window_index": win_idx,
                    "window_count": len(windows),
                    "offset_start": start_off,
                    "offset_end": end_off,
                },
            )
            fact_records.append(rec)
            fact_texts.append(p_text)
            fact_row_idx += 1

    # 3. Prepare chunk windows. The identity points back to the complete
    # authoritative Neo4j chunk; windows only prevent encoder truncation.
    chunk_records: list[IndexRecord] = []
    chunk_texts: list[str] = []
    chunk_row_idx = 0
    for chunk in raw_chunks:
        source = str(chunk.get("source") or "")
        version = str(chunk.get("version") or "")
        chunk_id = str(chunk.get("chunk_id") or "")
        if not source or not version or not chunk_id:
            continue
        identity = f"{source}\x1f{version}\x1f{chunk_id}"
        windows = chunk_long_evidence(chunk.get("content") or "", max_chars=1200, overlap=200)
        for win_idx, (start_off, end_off, win_text) in enumerate(windows):
            p_text = serialize_chunk_passage(chunk, win_text)
            if not p_text.strip():
                continue
            chunk_records.append(IndexRecord(
                row_index=chunk_row_idx,
                kind="chunk",
                identity=identity,
                scope=scope,
                generation=generation,
                content_sha256=compute_text_content_hash(p_text),
                text=p_text,
                metadata={
                    "source_doc": source,
                    "version": version,
                    "chunk_id": chunk_id,
                    "document_id": str(chunk.get("document_id") or ""),
                    "chunk_index": chunk.get("chunk_index"),
                    "window_index": win_idx,
                    "window_count": len(windows),
                    "offset_start": start_off,
                    "offset_end": end_off,
                },
            ))
            chunk_texts.append(p_text)
            chunk_row_idx += 1

    logger.info(
        "Prepared %d entity records, %d fact windows, and %d chunk windows for encoding.",
        len(entity_records),
        len(fact_records),
        len(chunk_records),
    )

    if dry_run:
        logger.info("Dry-run requested: skipping embedding generation and publishing.")
        return {
            "status": "dry_run_success",
            "scope": scope,
            "generation": generation,
            "revision": revision,
            "entities_count": len(entity_records),
            "facts_count": len(fact_records),
            "chunks_count": len(chunk_records),
            "sample_entity": entity_records[0].to_dict() if entity_records else None,
            "sample_fact": fact_records[0].to_dict() if fact_records else None,
        }

    # 3. Disk-based embedding cache
    cache_dir = IndexRegistry.get_cache_dir()
    encoder_settings = f"mean_l2_norm_dim{backend.dimension}"

    def encode_with_cache(texts: list[str], label: str) -> np.ndarray:
        if not texts:
            return np.empty((0, backend.dimension), dtype=np.float32)
        vectors = np.zeros((len(texts), backend.dimension), dtype=np.float32)
        missing_indices = []
        missing_texts = []

        for i, text in enumerate(texts):
            key = compute_cache_key(backend.revision, encoder_settings, TEXT_BUILDER_VERSION, text)
            cache_file = cache_dir / f"{key}.npy"
            if cache_file.is_file():
                try:
                    vec = np.load(cache_file, allow_pickle=False)
                    if vec.shape == (backend.dimension,) and np.all(np.isfinite(vec)):
                        vectors[i] = vec
                        continue
                except Exception:
                    pass
            missing_indices.append(i)
            missing_texts.append(text)

        hit_count = len(texts) - len(missing_indices)
        logger.info("%s embedding cache: %d hits, %d misses", label, hit_count, len(missing_indices))

        if missing_texts:
            logger.info("Encoding %d %s passages with model %s...", len(missing_texts), label, backend.model_name)
            encoded = backend.encode_passages(missing_texts, batch_size=batch_size)
            for orig_idx, enc_idx in zip(missing_indices, range(len(missing_texts))):
                vec = encoded[enc_idx]
                vectors[orig_idx] = vec
                key = compute_cache_key(
                    backend.revision, encoder_settings, TEXT_BUILDER_VERSION, missing_texts[enc_idx]
                )
                cache_file = cache_dir / f"{key}.npy"
                try:
                    np.save(cache_file, vec)
                except Exception as err:
                    logger.warning("Failed to save embedding cache: %s", err)

        return vectors

    logger.info("Encoding entity vectors...")
    entity_vectors = encode_with_cache(entity_texts, "entity")
    logger.info("Encoding fact vectors...")
    fact_vectors = encode_with_cache(fact_texts, "fact")
    logger.info("Encoding chunk vectors...")
    chunk_vectors = encode_with_cache(chunk_texts, "chunk")

    # Verify vector integrity: finite, shape
    if not np.all(np.isfinite(entity_vectors)):
        raise ValueError("Entity vectors contain NaN or Inf values!")
    if not np.all(np.isfinite(fact_vectors)):
        raise ValueError("Fact vectors contain NaN or Inf values!")
    if not np.all(np.isfinite(chunk_vectors)):
        raise ValueError("Chunk vectors contain NaN or Inf values!")

    # 4. Verify graph generation has not changed during build
    verify_state = Neo4jStore.query(
        "MATCH (s:HRGraphV2:GraphState {scope:$scope}) RETURN s.generation AS generation, s.revision AS revision",
        scope=scope,
    )
    if not verify_state or verify_state[0]["generation"] != generation:
        raise ValueError("Graph generation changed during index build! Aborting publish.")

    # 5. Write to staging directory
    build_id = f"build_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:8]}"
    staging_dir = Path(tempfile.mkdtemp(prefix=f"semantic_index_staging_{build_id}_"))

    try:
        entity_vec_file = staging_dir / "entity_vectors.npy"
        fact_vec_file = staging_dir / "fact_vectors.npy"
        chunk_vec_file = staging_dir / "chunk_vectors.npy"
        records_file = staging_dir / "records.json"
        manifest_file = staging_dir / "manifest.json"

        np.save(entity_vec_file, entity_vectors)
        np.save(fact_vec_file, fact_vectors)
        np.save(chunk_vec_file, chunk_vectors)

        records_data = {
            "entities": [r.to_dict() for r in entity_records],
            "facts": [r.to_dict() for r in fact_records],
            "chunks": [r.to_dict() for r in chunk_records],
        }
        records_file.write_text(json.dumps(records_data, ensure_ascii=False, indent=2), encoding="utf-8")

        # Compute checksums
        file_hashes = {
            "entity_vectors.npy": compute_file_sha256(entity_vec_file),
            "fact_vectors.npy": compute_file_sha256(fact_vec_file),
            "chunk_vectors.npy": compute_file_sha256(chunk_vec_file),
            "records.json": compute_file_sha256(records_file),
        }

        # Snapshot digest from actual indexed source payload (docs, entities, facts & chunks)
        raw_doc_rows = data.get("doc_rows", [])
        payload_items = [
            f"doc:{d.get('source', '')}:{d.get('version', '')}"
            for d in sorted(raw_doc_rows, key=lambda x: (x.get("source", ""), x.get("version", "")))
        ] + [
            f"ent:{r.identity}:{r.content_sha256}" for r in entity_records
        ] + [
            f"fact:{r.identity}:{r.content_sha256}" for r in fact_records
        ] + [
            f"chunk:{r.identity}:{r.content_sha256}" for r in chunk_records
        ]
        source_snapshot_digest = hashlib.sha256(
            "\n".join(payload_items).encode("utf-8")
        ).hexdigest()

        manifest = IndexManifest(
            schema_version=3,
            index_format_version=INDEX_FORMAT_VERSION,
            build_id=build_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            scope=scope,
            generation=generation,
            revision=revision,
            source_snapshot_digest=source_snapshot_digest,
            model_name=backend.model_name,
            model_revision=backend.revision,
            dimension=backend.dimension,
            dtype="float32",
            pooling="mean",
            normalization="l2",
            prefix_query="query: ",
            prefix_passage="passage: ",
            max_tokens=backend.max_tokens,
            text_builder_version=TEXT_BUILDER_VERSION,
            counts={
                "entity_records": len(entity_records),
                "fact_records": len(fact_records),
                "entity_vectors": len(entity_vectors),
                "fact_vectors": len(fact_vectors),
                "chunk_records": len(chunk_records),
                "chunk_vectors": len(chunk_vectors),
                "dropped_records": dropped_facts,
                "error_windows": 0,
            },
            file_hashes=file_hashes,
            eligibility_filters={
                "status": "approved",
                "exclude_quarantined": True,
                "as_of": as_of,
            },
        )
        manifest_file.write_text(json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

        # 6. Verify graph generation hasn't changed before publishing
        latest_state = Neo4jStore.state(scope=scope)
        if latest_state and (latest_state.get("generation") != generation or latest_state.get("revision") != revision):
            logger.warning(
                "Graph state changed during build for scope '%s' (expected gen=%s, rev=%s; current gen=%s, rev=%s). Aborting publish.",
                scope, generation, revision, latest_state.get("generation"), latest_state.get("revision")
            )
            from app.rag.semantic_index import StaleIndexError
            raise StaleIndexError(
                f"Graph generation changed during index build for scope '{scope}'"
            )

        # 7. Publish staging build atomically
        published_index = IndexRegistry.publish_build(
            staging_dir=staging_dir,
            scope=scope,
            build_id=build_id,
            generation=generation,
            revision=revision,
        )

        elapsed_sec = round(time.monotonic() - start_time, 2)
        logger.info(
            "Semantic index successfully built and published in %.2fs (build_id: %s)",
            elapsed_sec,
            build_id,
        )

        return {
            "status": "published",
            "build_id": build_id,
            "scope": scope,
            "generation": generation,
            "revision": revision,
            "entity_count": len(entity_records),
            "fact_count": len(fact_records),
            "chunk_count": len(chunk_records),
            "dimension": backend.dimension,
            "elapsed_seconds": elapsed_sec,
            "manifest": manifest.to_dict(),
        }
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)


def inspect_index(scope: str) -> None:
    """Print information about the current index for the given scope."""
    pointer = IndexRegistry.get_current_pointer(scope)
    if not pointer:
        print(f"No active semantic index found for scope '{scope}'.")
        return
    print("=== Current Semantic Index ===")
    print(json.dumps(pointer, indent=2))
    index = IndexRegistry.load_current(scope)
    if index:
        print("=== Manifest ===")
        print(json.dumps(index.manifest.to_dict(), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", default=settings.neo4j_scope, help="Neo4j graph scope")
    parser.add_argument("--neo4j-uri", default=None, help="Neo4j Bolt URI override")
    parser.add_argument("--as-of", default=None, help="As-of effective date (YYYY-MM-DD)")
    parser.add_argument("--batch-size", type=int, default=32, help="Encoding batch size")
    parser.add_argument("--dry-run", action="store_true", help="Export and format text without embedding or publishing")
    parser.add_argument("--inspect", action="store_true", help="Inspect current active index")
    args = parser.parse_args()

    # Allow explicit override or default to host port 7688 if uri cannot be resolved or is docker name
    if args.neo4j_uri:
        settings.neo4j_uri = args.neo4j_uri
    elif "neo4j:" in settings.neo4j_uri or "127.0.0.1" in settings.neo4j_uri:
        settings.neo4j_uri = "bolt://127.0.0.1:7688"

    if args.inspect:
        inspect_index(args.scope)
        return

    result = build_semantic_index(
        scope=args.scope,
        as_of=args.as_of,
        batch_size=args.batch_size,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
