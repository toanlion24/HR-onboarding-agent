"""Semantic candidate retrieval, ambiguity detection, and safe Neo4j hydration.

Follows the contract:
- Semantic candidates are only indices into the authoritative graph.
- Neo4j Cypher parameters verify scope, status='approved', review_status<>'quarantined',
  effective_from<=as_of, document/chunk/version consistency.
- No answers or evidence are served from sidecar cache if graph hydration fails.
- Hard guards against wrong-policy attribution are preserved.
"""
import json
import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

from .embeddings import EmbeddingBackend
from .graph_schema import normalized
from .graph_search import row_to_graph_fact
from .text import phrase
from .models import GraphFact
from .semantic_index import IndexRecord, SemanticIndex

logger = logging.getLogger(__name__)

GENERIC_HUB_NAMES = frozenset({
    "employee", "employees", "team members", "nhan vien",
    "made tech", "company", "cong ty", "policy", "procedure",
    "application", "scheme", "document", "tai lieu",
})

NON_BRIDGE_KINDS = frozenset({
    "Value", "Document", "Chunk", "DocumentPassage", "Provenance",
})

# Cypher query to validate candidate Entity IDs against authoritative graph without expanding facts
VALIDATE_ENTITIES = """
UNWIND $entity_ids AS eid
MATCH (e:HRGraphV2:Entity {scope:$scope, entity_id:eid})
RETURN DISTINCT e.entity_id AS entity_id, e.name AS name, e.kind AS kind
"""

# Cypher query to hydrate candidate Fact IDs directly with chunk and document provenance
HYDRATE_FACTS = """
MATCH (f:HRGraphV2:Fact {scope:$scope})
WHERE f.id IN $fact_ids
MATCH (d:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f)
MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
WHERE f.status=$status AND c.status=$status AND d.status=$status
  AND coalesce(f.review_status,'')<>'quarantined'
  AND coalesce(d.effective_from,'')<=$as_of AND coalesce(c.effective_from,'')<=$as_of
  AND coalesce(f.evidence,'')<>'' AND coalesce(f.chunk_id,'')<>''
  AND f.chunk_id=c.chunk_id AND f.source_doc=c.source AND f.version=c.version
  AND f.document_id=d.document_id AND f.version=d.version AND NOT f.source_doc IN $ambiguous
RETURN DISTINCT properties(f) AS row,
       s.metadata_json AS source_metadata,
       t.metadata_json AS target_metadata,
       s.entity_id AS s_id, s.name AS s_name, s.kind AS s_kind,
       t.entity_id AS t_id, t.name AS t_name, t.kind AS t_kind,
       c.content AS chunk_context
ORDER BY row.id
"""

# Cypher query to hydrate facts for candidate source chunks.
HYDRATE_CHUNKS = """
UNWIND $chunks AS candidate
MATCH (d:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->
      (c:HRGraphV2:Chunk {scope:$scope})
WHERE c.chunk_id=candidate.chunk_id AND c.source=candidate.source_doc
  AND c.version=candidate.version AND d.source=c.source AND d.version=c.version
  AND d.status=$status AND c.status=$status
  AND coalesce(d.effective_from,'') <= $as_of
  AND coalesce(c.effective_from,'') <= $as_of
  AND NOT c.source IN $ambiguous
MATCH (c)-[:SUPPORTS]->(f:HRGraphV2:Fact {scope:$scope})
MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
WHERE f.status=$status AND coalesce(f.review_status,'')<>'quarantined'
  AND coalesce(f.evidence,'')<>'' AND f.chunk_id=c.chunk_id
  AND f.source_doc=c.source AND f.version=c.version AND f.document_id=d.document_id
RETURN DISTINCT properties(f) AS row,
       s.metadata_json AS source_metadata,
       t.metadata_json AS target_metadata,
       s.entity_id AS s_id, s.name AS s_name, s.kind AS s_kind,
       t.entity_id AS t_id, t.name AS t_name, t.kind AS t_kind,
       c.content AS chunk_context
ORDER BY row.id
"""

# Cypher query to hydrate facts adjacent to candidate Entity IDs
HYDRATE_ENTITIES = """
UNWIND $entity_ids AS eid
MATCH (e:HRGraphV2:Entity {scope:$scope, entity_id:eid})
CALL (e) {
  MATCH (e)-[:SUBJECT_OF]->(f:HRGraphV2:Fact {scope:$scope})
  RETURN f, 'forward' AS direction
  UNION
  MATCH (e)<-[:OBJECT]-(f:HRGraphV2:Fact {scope:$scope})
  RETURN f, 'reverse' AS direction
}
WITH DISTINCT f, e, direction
MATCH (d:HRGraphV2:Document {scope:$scope})-[:CONTAINS]->(c:HRGraphV2:Chunk {scope:$scope})-[:SUPPORTS]->(f)
MATCH (s:HRGraphV2:Entity {scope:$scope})-[:SUBJECT_OF]->(f)-[:OBJECT]->(t:HRGraphV2:Entity {scope:$scope})
WHERE f.status=$status AND c.status=$status AND d.status=$status
  AND coalesce(f.review_status,'')<>'quarantined'
  AND coalesce(d.effective_from,'')<=$as_of AND coalesce(c.effective_from,'')<=$as_of
  AND coalesce(f.evidence,'')<>'' AND coalesce(f.chunk_id,'')<>''
  AND f.chunk_id=c.chunk_id AND f.source_doc=c.source AND f.version=c.version
  AND f.document_id=d.document_id AND f.version=d.version AND NOT f.source_doc IN $ambiguous
RETURN DISTINCT properties(f) AS row,
       s.metadata_json AS source_metadata,
       t.metadata_json AS target_metadata,
       s.entity_id AS s_id, s.name AS s_name, s.kind AS s_kind,
       t.entity_id AS t_id, t.name AS t_name, t.kind AS t_kind,
       c.content AS chunk_context,
       e.entity_id AS seed_entity_id
ORDER BY row.id
LIMIT $limit
"""


@dataclass(frozen=True)
class SemanticCandidate:
    kind: str  # "entity" | "fact" | "chunk"
    identity: str  # entity_id, fact id, or stable chunk identity
    score: float
    scope: str
    generation: str
    content_sha256: str
    metadata: dict[str, Any] = field(default_factory=dict)


def get_semantic_candidates(
    query: str,
    index: SemanticIndex,
    backend: EmbeddingBackend,
    *,
    limit: int = 20,
    mode: str = "entity_fact",
    score_threshold: float = 0.70,
    ambiguity_margin: float = 0.03,
    query_vector=None,
) -> tuple[list[SemanticCandidate], dict[str, Any]]:
    """Retrieve top semantic candidates from the index and perform ambiguity detection."""
    trace: dict[str, Any] = {
        "query": query,
        "mode": mode,
        "limit": limit,
        "threshold": score_threshold,
        "ambiguity_margin": ambiguity_margin,
        "is_ambiguous": False,
        "ambiguity_reason": None,
        "candidates_count": 0,
        "rejected_count": 0,
        "rejection_reasons": {},
    }

    if not query.strip() or limit <= 0:
        return [], trace

    # Encode query with query prefix
    query_vec = query_vector if query_vector is not None else backend.encode_queries([query])[0]

    raw_candidates: list[SemanticCandidate] = []

    # 1. Entity candidates
    if mode in ("entity", "entity_only", "entity_fact", "entity_and_fact"):
        entity_matches = index.search_entities(query_vec, top_k=limit * 2)
        for score, rec in entity_matches:
            # Check threshold
            if score < score_threshold:
                trace["rejected_count"] += 1
                trace["rejection_reasons"]["below_threshold"] = (
                    trace["rejection_reasons"].get("below_threshold", 0) + 1
                )
                continue
            # Filter Value kinds and generic hubs from business seeds
            entity_kind = rec.metadata.get("kind", "")
            if entity_kind == "Value":
                trace["rejected_count"] += 1
                trace["rejection_reasons"]["value_entity_filtered"] = (
                    trace["rejection_reasons"].get("value_entity_filtered", 0) + 1
                )
                continue
            entity_name = (rec.metadata.get("name") or "").strip().casefold()
            if entity_name in GENERIC_HUB_NAMES:
                trace["rejected_count"] += 1
                trace["rejection_reasons"]["hub_entity_filtered"] = (
                    trace["rejection_reasons"].get("hub_entity_filtered", 0) + 1
                )
                continue
            raw_candidates.append(
                SemanticCandidate(
                    kind="entity",
                    identity=rec.identity,
                    score=score,
                    scope=rec.scope,
                    generation=rec.generation,
                    content_sha256=rec.content_sha256,
                    metadata=rec.metadata,
                )
            )

    # 2. Fact candidates
    if mode in ("fact", "fact_only", "entity_fact", "entity_and_fact"):
        fact_matches = index.search_facts(query_vec, top_k=limit * 2)
        seen_fact_ids: set[str] = set()
        for score, rec in fact_matches:
            if score < score_threshold:
                trace["rejected_count"] += 1
                trace["rejection_reasons"]["below_threshold"] = (
                    trace["rejection_reasons"].get("below_threshold", 0) + 1
                )
                continue
            fact_id = str(rec.identity)
            # Deduplicate windowed slices pointing to the same fact
            if fact_id in seen_fact_ids:
                continue
            seen_fact_ids.add(fact_id)
            raw_candidates.append(
                SemanticCandidate(
                    kind="fact",
                    identity=fact_id,
                    score=score,
                    scope=rec.scope,
                    generation=rec.generation,
                    content_sha256=rec.content_sha256,
                    metadata=rec.metadata,
                )
            )

    # Index source chunks independently from extracted facts. This recovers
    # policy prose that is present in Neo4j but represented weakly as triples.
    if mode in ("chunk", "chunk_only", "entity_fact_chunk", "entity_and_fact", "all"):
        chunk_matches = index.search_chunks(query_vec, top_k=limit * 2)
        seen_chunk_ids: set[str] = set()
        for score, rec in chunk_matches:
            if score < score_threshold:
                trace["rejected_count"] += 1
                trace["rejection_reasons"]["below_threshold"] = (
                    trace["rejection_reasons"].get("below_threshold", 0) + 1
                )
                continue
            if rec.identity in seen_chunk_ids:
                continue
            seen_chunk_ids.add(rec.identity)
            raw_candidates.append(SemanticCandidate(
                kind="chunk",
                identity=rec.identity,
                score=score,
                scope=rec.scope,
                generation=rec.generation,
                content_sha256=rec.content_sha256,
                metadata=rec.metadata,
            ))

    # Sort candidates by descending score
    raw_candidates.sort(key=lambda c: (-c.score, c.identity))

    # Ambiguity detection: check if top 2 candidates point to different policy documents with score margin < ambiguity_margin
    if len(raw_candidates) >= 2:
        top1, top2 = raw_candidates[0], raw_candidates[1]
        doc1 = top1.metadata.get("source_doc") or top1.metadata.get("supporting_doc") or ""
        doc2 = top2.metadata.get("source_doc") or top2.metadata.get("supporting_doc") or ""
        if doc1 and doc2 and doc1 != doc2 and (top1.score - top2.score) < ambiguity_margin:
            trace["is_ambiguous"] = True
            trace["ambiguity_reason"] = (
                f"Close score margin between distinct policy documents: "
                f"{doc1} ({top1.score:.4f}) vs {doc2} ({top2.score:.4f})"
            )

    selected = raw_candidates[:limit]
    trace["candidates_count"] = len(selected)
    return selected, trace


def get_ambiguous_document_sources(tx, scope: str, status: str = "approved", as_of: Optional[str] = None) -> list[str]:
    """Identify documents that have multiple approved versions as of the query date.
    
    Any document with multiple active versions must be rejected from both direct
    fact hydration and entity adjacency hydration.
    """
    as_of = as_of or date.today().isoformat()
    rows = tx.run("""
        MATCH (d:HRGraphV2:Document {scope:$scope})
        WHERE d.status = $status AND coalesce(d.effective_from, '') <= $as_of
        WITH d.source AS source, collect(DISTINCT d.version) AS versions
        WHERE size(versions) > 1
        RETURN source
    """, scope=scope, status=status, as_of=as_of).data()
    return [r["source"] for r in rows if isinstance(r, dict) and "source" in r]


def hydrated_fact_row(record):
    """Use the same physical endpoint bindings for every retrieval channel."""
    row = dict(record['row'])
    for field, alias in (('source_entity_id', 's_id'), ('target_entity_id', 't_id')):
        row[field] = record.get(alias) or record.get(field) or row.get(field, '')
    for field, alias in (('source_node', 's_name'), ('target_node', 't_name')):
        row[field] = row.get(field) or record.get(alias, '')
    row['source_metadata'] = record.get('source_metadata') or record.get('s_metadata') or row.get('source_metadata')
    row['target_metadata'] = record.get('target_metadata') or record.get('t_metadata') or row.get('target_metadata')
    row['chunk_context'] = record.get('chunk_context', row.get('chunk_context', ''))
    return row


def validate_semantic_entities(
    candidates: list[SemanticCandidate],
    tx,
    *,
    scope: str,
    as_of: Optional[str] = None,
    status: str = "approved",
    ambiguous_sources: Optional[list[str]] = None,
) -> tuple[list[str], dict[str, Any]]:
    """Validate entity candidates against authoritative Neo4j graph without expanding facts.
    
    Verifies that the entity exists in the authoritative graph within scope, is not
    a generic hub or non-bridge kind. Returns a list of valid entity_ids.
    """
    as_of = as_of or date.today().isoformat()
    if ambiguous_sources is None:
        ambiguous_sources = get_ambiguous_document_sources(tx, scope=scope, status=status, as_of=as_of)

    entity_ids = [c.identity for c in candidates if c.kind == "entity" and c.identity]
    if not entity_ids:
        return [], {"requested_entities": 0, "valid_entities": 0, "invalid_or_missing_ids": []}

    rows = []
    if hasattr(tx, "run"):
        try:
            rows = tx.run(
                VALIDATE_ENTITIES,
                scope=scope,
                entity_ids=entity_ids,
                status=status,
                as_of=as_of,
                ambiguous=ambiguous_sources,
            ).data()
        except Exception as exc:
            logger.debug("VALIDATE_ENTITIES query error: %s", exc)
            rows = []



    valid_ids: list[str] = []
    found_ids: set[str] = set()
    for r in rows:
        eid = r.get("entity_id")
        name = r.get("name", "")
        kind = r.get("kind", "")
        if eid:
            found_ids.add(eid)
            # Filter generic hubs and non-bridge kinds
            if phrase(name) in GENERIC_HUB_NAMES or kind in NON_BRIDGE_KINDS:
                continue
            if eid not in valid_ids:
                valid_ids.append(eid)

    missing_eids = set(entity_ids) - found_ids
    trace: dict[str, Any] = {
        "requested_entities": len(entity_ids),
        "valid_entities": len(valid_ids),
        "invalid_or_missing_ids": [f"entity:{eid}" for eid in sorted(missing_eids)],
    }
    return valid_ids, trace


def hydrate_semantic_candidates(
    candidates: list[SemanticCandidate],
    tx,
    *,
    scope: str,
    as_of: Optional[str] = None,
    status: str = "approved",
    ambiguous_sources: Optional[list[str]] = None,
) -> tuple[list[GraphFact], dict[str, Any]]:
    """Hydrate candidates against authoritative Neo4j graph with full guardrails."""
    as_of = as_of or date.today().isoformat()
    if ambiguous_sources is None:
        ambiguous_sources = get_ambiguous_document_sources(tx, scope=scope, status=status, as_of=as_of)

    fact_ids_to_hydrate: list[int] = []
    entity_ids_to_hydrate: list[str] = []
    candidate_score_by_fact_id: dict[int, float] = {}
    candidate_score_by_entity_id: dict[str, float] = {}
    chunk_candidates: list[SemanticCandidate] = []

    for c in candidates:
        if c.kind == "fact":
            try:
                fid = int(c.identity)
                fact_ids_to_hydrate.append(fid)
                candidate_score_by_fact_id[fid] = max(candidate_score_by_fact_id.get(fid, 0.0), c.score)
            except ValueError:
                pass
        elif c.kind == "entity":
            entity_ids_to_hydrate.append(c.identity)
            candidate_score_by_entity_id[c.identity] = max(
                candidate_score_by_entity_id.get(c.identity, 0.0), c.score
            )
        elif c.kind == "chunk":
            if c.metadata.get("chunk_id") and c.metadata.get("source_doc") and c.metadata.get("version"):
                chunk_candidates.append(c)

    hydrated_facts: list[GraphFact] = []
    trace: dict[str, Any] = {
        "requested_facts": len(fact_ids_to_hydrate),
        "requested_entities": len(entity_ids_to_hydrate),
        "requested_chunks": len(chunk_candidates),
        "hydrated_facts": 0,
        "hydrated_entities_facts": 0,
        "hydrated_chunk_facts": 0,
        "invalid_or_missing_ids": [],
    }

    # 1. Hydrate direct Fact hits
    if fact_ids_to_hydrate:
        fact_rows = tx.run(
            HYDRATE_FACTS,
            scope=scope,
            fact_ids=fact_ids_to_hydrate,
            status=status,
            as_of=as_of,
            ambiguous=ambiguous_sources,
        ).data()

        found_fids = set()
        for r in fact_rows:
            row_data = hydrated_fact_row(r)
            fid = row_data.get("id")
            found_fids.add(fid)
            sc = candidate_score_by_fact_id.get(fid, 1.0)
            gf = row_to_graph_fact(row_data, score=sc, retrieval_path="neo4j_semantic_fact")
            gf.seed_id = str(fid)
            gf.business_depth = 0
            hydrated_facts.append(gf)

        trace["hydrated_facts"] = len(hydrated_facts)
        missing_fids = set(fact_ids_to_hydrate) - found_fids
        if missing_fids:
            trace["invalid_or_missing_ids"].extend([f"fact:{fid}" for fid in sorted(missing_fids)])

    # Sidecar chunk hits are only pointers. Re-read matching facts and complete
    # source context from Neo4j with scope/status/version/provenance guards.
    if chunk_candidates:
        requested_chunks = [
            {"chunk_id": c.metadata["chunk_id"], "source_doc": c.metadata["source_doc"],
             "version": c.metadata["version"]}
            for c in chunk_candidates
        ]
        chunk_score_by_key = {
            (c.metadata["source_doc"], c.metadata["version"], c.metadata["chunk_id"]): c.score
            for c in chunk_candidates
        }
        chunk_rows = tx.run(
            HYDRATE_CHUNKS,
            scope=scope,
            chunks=requested_chunks,
            status=status,
            as_of=as_of,
            ambiguous=ambiguous_sources,
        ).data()
        seen_chunk_facts: set[tuple[str, str]] = set()
        for r in chunk_rows:
            row_data = hydrated_fact_row(r)
            fid = str(row_data.get("id") or "")
            source = row_data.get("source_doc") or ""
            version = row_data.get("version") or ""
            chunk_id = row_data.get("chunk_id") or ""
            key = (fid, chunk_id)
            if not fid or key in seen_chunk_facts:
                continue
            seen_chunk_facts.add(key)
            score = chunk_score_by_key.get((source, version, chunk_id), 0.0)
            gf = row_to_graph_fact(row_data, score=score, retrieval_path="neo4j_semantic_chunk")
            gf.seed_id = f"chunk:{source}:{version}:{chunk_id}"
            gf.business_depth = 0
            hydrated_facts.append(gf)
        trace["hydrated_chunk_facts"] = len(seen_chunk_facts)

    # 2. Validate Entity candidates for BFS seeding (WITHOUT expanding adjacent facts)
    if entity_ids_to_hydrate:
        valid_seeds, v_trace = validate_semantic_entities(
            [c for c in candidates if c.kind == "entity"],
            tx,
            scope=scope,
            as_of=as_of,
            status=status,
            ambiguous_sources=ambiguous_sources,
        )
        trace["valid_entity_seeds"] = valid_seeds
        trace["invalid_or_missing_ids"].extend(v_trace.get("invalid_or_missing_ids", []))

    return hydrated_facts, trace
