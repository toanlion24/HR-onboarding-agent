"""Unified Embedding + BFS Retrieval Pipeline.

Single pipeline for both direct and multi-intent queries:
  Question + history
  -> Identify requirements to answer (via planner or fallback single requirement)
  -> Embedding search for candidate Entities and Facts (in sidecar index)
  -> Hydrate and verify against authoritative Neo4j graph (scope, status, quarantine, date, multi-version ambiguity)
  -> BFS expansion on Entity-Fact-Entity graph (depth 1 adjacent to seeds, depth 2 adjacent to bridge entities)
  -> Rank and select evidence by semantic relevance, path support, diversity, and requirement distribution
  -> Construct context and sequential citations [1], [2], ...
  -> LLM answer & answer checks

Strict architectural constraints:
- Neo4j is always the source of truth.
- Embedding is the sole content candidate retrieval path.
- BFS is the graph expansion mechanism (max business depth: 2).
- No lexical search in runtime (no match_strength, no concepts, no lexical overlap gate).
- No fallback to lexical on missing/stale/corrupt index or Neo4j failure.
"""
import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Optional, Union

import numpy as np

from ..config import settings
from .citation_registry import stable_fact_key
from .embeddings import EmbeddingBackend, get_embedding_backend
from .graph_schema import normalized
from .graph_search import contains, phrase, row_to_graph_fact
from .models import GraphFact
from .neo4j_store import GraphUnavailable, Neo4jStore
from .retrieval_plan import Requirement, RetrievalPlan
from .semantic_index import (
    CorruptIndexError,
    IncompatibleIndexError,
    IndexRegistry,
    SemanticIndex,
    StaleIndexError,
)
from .semantic_linking import (
    HYDRATE_ENTITIES,
    HYDRATE_FACTS,
    SemanticCandidate,
    get_ambiguous_document_sources,
    get_semantic_candidates,
    hydrate_semantic_candidates,
    hydrated_fact_row,
)

logger = logging.getLogger(__name__)

GENERIC_HUB_NAMES = frozenset({
    "employee", "employees", "team members", "nhan vien",
    "made tech", "company", "cong ty", "policy", "procedure",
    "application", "scheme", "document", "tai lieu",
    "we", "us", "our", "you", "your", "they", "them", "their",
    "someone", "anyone", "everyone", "who", "whom", "what",
})

NON_BRIDGE_KINDS = frozenset({
    "Value", "Document", "Chunk", "DocumentPassage", "Provenance",
})


class RetrievalUnavailable(Exception):
    """Raised when retrieval dependencies (index, encoder, or Neo4j) are unavailable or corrupt."""
    pass


class RetrievalDeadlineExceeded(RetrievalUnavailable):
    """Cooperative deadline: never publish evidence after budget exhaustion."""


class GraphConsistencyError(Exception):
    """Raised when underlying graph generation or revision changes during retrieval."""
    pass


@dataclass
class RetrievalConfig:
    max_business_depth: int = 2
    max_seed_entities: int = 8
    max_frontier_entities: int = 12
    max_candidates_per_entity: int = 20
    max_total_candidates: int = 120
    max_adjacency_calls: int = 4
    max_elapsed_ms: int = 5000
    semantic_candidate_limit: int = 20
    semantic_score_threshold: float = 0.65
    ambiguity_margin: float = 0.03
    strategy: str = "embedding_bfs"  # "embedding_bfs" or "embedding_only"
    context_max_chars: int = 16000
    depth_penalty_rate: float = 0.05
    result_limit: int = 10

    @classmethod
    def from_settings(cls, **overrides):
        values = {
            'max_business_depth': settings.bfs_max_business_depth,
            'max_seed_entities': settings.bfs_max_seed_entities,
            'max_frontier_entities': settings.bfs_max_frontier_entities,
            'max_candidates_per_entity': settings.bfs_max_candidates_per_entity,
            'max_total_candidates': settings.bfs_max_total_candidates,
            'max_adjacency_calls': settings.bfs_max_adjacency_calls,
            'max_elapsed_ms': settings.bfs_max_elapsed_ms,
            'semantic_candidate_limit': settings.graph_semantic_candidate_limit,
            'semantic_score_threshold': settings.graph_semantic_score_threshold,
            'ambiguity_margin': settings.graph_semantic_ambiguity_margin,
            'context_max_chars': settings.multihop_context_max_chars,
            'strategy': 'embedding_bfs' if settings.graph_bfs_enabled else 'embedding_only',
        }
        values.update(overrides)
        return cls(**values)


@dataclass
class RetrievedEvidence:
    fact: GraphFact
    requirement_ids: list[str]
    origin: str  # "semantic_fact" | "semantic_chunk" | "semantic_entity" | "bfs"
    seed_id: str
    business_depth: int
    parent_fact_keys: list[str]
    semantic_score: float
    selected_for_context: bool = False


@dataclass
class GraphRetrievalResult:
    facts: list[GraphFact]
    selected_facts: list[GraphFact]
    context: str
    citation_map: dict[int, dict[str, Any]]
    sources: list[dict[str, Any]]
    trace: dict[str, Any]
    retrieval_strategy: str = "embedding_bfs"


def is_valid_bridge_entity(entity_id: str, name: str, kind: str) -> bool:
    """Guard against hub explosion, Value entities, and document passages as bridges."""
    if not entity_id or not name:
        return False
    if kind in NON_BRIDGE_KINDS:
        return False
    norm_name = phrase(name)
    if norm_name in GENERIC_HUB_NAMES:
        return False
    # Check if name is purely numeric or monetary value
    if re.fullmatch(r"[\d\s.,£$€₫%]+", name.strip()):
        return False
    return True


# Parameterized batch adjacency Cypher query for BFS expansion with per-entity limits and stable ordering
BATCH_ENTITY_ADJACENCY = """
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
WITH e, f, s, t, c, direction
ORDER BY f.id
WITH e, collect({
  row: properties(f),
  s_id: s.entity_id, s_name: s.name, s_kind: s.kind, s_metadata: s.metadata_json,
  t_id: t.entity_id, t_name: t.name, t_kind: t.kind, t_metadata: t.metadata_json,
  chunk_context: c.content, direction: direction, seed_entity_id: e.entity_id
}) AS all_entity_rows
WITH e, size(all_entity_rows) AS total_entity_facts,
     all_entity_rows[coalesce($entity_offsets[e.entity_id], 0)..coalesce($entity_offsets[e.entity_id], 0) + $per_entity_limit] AS entity_rows
UNWIND entity_rows AS item
RETURN item.row AS row,
       item.s_id AS s_id, item.s_name AS s_name, item.s_kind AS s_kind, item.s_metadata AS s_metadata,
       item.t_id AS t_id, item.t_name AS t_name, item.t_kind AS t_kind, item.t_metadata AS t_metadata,
       item.chunk_context AS chunk_context, item.direction AS direction,
       item.seed_entity_id AS seed_entity_id,
       total_entity_facts
ORDER BY row.id
LIMIT $limit
"""


class GraphRetrievalCoordinator:
    """Coordinates unified embedding-based candidate retrieval, Neo4j verification, and BFS."""

    def __init__(
        self,
        *,
        scope: Optional[str] = None,
        config: Optional[RetrievalConfig] = None,
        backend: Optional[EmbeddingBackend] = None,
        status: str = "approved",
        as_of: Optional[str] = None,
    ) -> None:
        self.scope = scope or settings.neo4j_scope
        self.config = config or RetrievalConfig()
        self.backend = backend or get_embedding_backend()
        self.status = status
        self.as_of = as_of or date.today().isoformat()

    def retrieve(
        self,
        query_or_plan: Union[str, RetrievalPlan, list[Requirement]],
        *,
        history: Optional[list[dict]] = None,
        status: Optional[str] = None,
        as_of: Optional[str] = None,
        strategy: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> GraphRetrievalResult:
        """Execute unified retrieval pipeline."""
        start_time = time.monotonic()
        req_timeout = timeout if timeout is not None else self.config.max_elapsed_ms / 1000.0
        deadline = start_time + req_timeout

        def remaining():
            value = deadline - time.monotonic()
            if value <= 0:
                raise RetrievalDeadlineExceeded('Semantic retrieval deadline exhausted.')
            return value

        remaining()
        remaining()
        status = status or self.status
        as_of = as_of or self.as_of
        active_strategy = strategy or self.config.strategy

        # 1. Normalize requirements
        requirements: list[Requirement]
        if isinstance(query_or_plan, str):
            requirements = [Requirement("req_1", query_or_plan)]
        elif isinstance(query_or_plan, RetrievalPlan):
            requirements = list(query_or_plan.requirements) or [Requirement("req_1", "")]
        elif isinstance(query_or_plan, list):
            requirements = list(query_or_plan) or [Requirement("req_1", "")]
        else:
            requirements = [Requirement("req_1", str(query_or_plan))]
        if len({r.id for r in requirements}) != len(requirements):
            raise ValueError('Requirement IDs must be unique.')

        trace: dict[str, Any] = {
            "retrieval_strategy": active_strategy,
            "scope": self.scope,
            "as_of": as_of,
            "status": status,
            "requirements": [{"id": r.id, "query": r.query} for r in requirements],
            "initial_generation": None,
            "final_generation": None,
            "queries_executed": [],
            "stop_reason": "completed",
            "candidates_count": 0,
            "depth_reached": 0,
            "seeds": [],
            "visited_entities": [],
            "ambiguous_sources": [],
            "encoder_elapsed_ms": 0.0,
            "bfs_elapsed_ms": 0.0,
            "elapsed_ms": 0.0,
        }

        # 2. Check initial graph state in Neo4j
        remaining_time = remaining()
        try:
            initial_state = Neo4jStore.state(scope=self.scope, timeout=remaining_time)
        except GraphUnavailable:
            raise
        except Exception as exc:
            raise GraphUnavailable(f"Failed to read graph state from Neo4j: {exc}") from exc

        if not initial_state or not initial_state.get("ready"):
            raise GraphUnavailable("Neo4j graph primary is not ready or not initialized.")

        initial_gen = initial_state["generation"]
        initial_rev = initial_state.get("revision", 0)
        trace["initial_generation"] = initial_gen
        trace["revision"] = initial_rev

        if hasattr(self.backend, "_ensure_loaded"):
            try:
                self.backend._ensure_loaded()
            except Exception as e:
                raise RetrievalUnavailable('Embedding encoder unavailable.') from e
            start_time = time.monotonic()
            deadline = start_time + req_timeout
        remaining()

        # 3. Load sidecar semantic index & verify contract compatibility
        try:
            index = IndexRegistry.load_current(
                self.scope,
                expected_generation=initial_gen,
                backend=self.backend,
            )
        except (StaleIndexError, CorruptIndexError, IncompatibleIndexError) as err:
            logger.warning("Semantic index error (%s); attempting auto-build...", err)
            index = None
        except Exception as err:
            logger.warning("Failed to load semantic index (%s); attempting auto-build...", err)
            index = None

        if index is None and getattr(settings, "auto_recover_index", True):
            try:
                from scripts.build_semantic_graph_index import build_semantic_index
                build_semantic_index(scope=self.scope)
                index = IndexRegistry.load_current(
                    self.scope,
                    expected_generation=initial_gen,
                    backend=self.backend,
                )
                start_time = time.monotonic()
                deadline = start_time + req_timeout
            except Exception as b_err:
                logger.error("Failed to build semantic index on demand: %s", b_err)

        if index is None:
            raise RetrievalUnavailable(
                f"No active semantic index found for scope '{self.scope}' (generation: {initial_gen})"
            )

        remaining()

        # 4. Search semantic candidates via encoder & index OUTSIDE Neo4j transaction
        encoder_start = time.monotonic()
        unique_queries = list(dict.fromkeys(r.query for r in requirements))
        query_vectors = self.backend.encode_queries(unique_queries)
        remaining()
        query_vector_by_text = dict(zip(unique_queries, query_vectors))
        req_vec_map = {r.id: query_vector_by_text[r.query] for r in requirements}
        req_candidates_list: list[tuple[Requirement, list[SemanticCandidate]]] = []
        for req in requirements:
            if time.monotonic() >= deadline:
                trace["stop_reason"] = "deadline"
                break

            cands, sem_trace = get_semantic_candidates(
                req.query,
                index,
                self.backend,
                limit=self.config.semantic_candidate_limit,
                mode="entity_and_fact",
                score_threshold=self.config.semantic_score_threshold,
                ambiguity_margin=self.config.ambiguity_margin,
                query_vector=req_vec_map[req.id],
            )
            trace["queries_executed"].append({
                "type": "index_search",
                "requirement_id": req.id,
                "candidates_count": len(cands),
                "is_ambiguous": sem_trace.get("is_ambiguous", False),
            })
            req_candidates_list.append((req, cands))
        trace["encoder_elapsed_ms"] = round((time.monotonic() - encoder_start) * 1000, 2)

        # 5. Hydrate embedding candidates and expand them with bounded BFS
        evidence_by_key: dict[str, RetrievedEvidence] = {}
        entity_to_parent_facts: dict[str, list[str]] = {}
        all_seeds: list[str] = []
        visited_entities: set[str] = set()
        fully_explored_entities: set[str] = set()
        partially_explored_entities: set[str] = set()
        entity_offsets: dict[str, int] = {}
        adjacency_calls = 0
        total_candidates_retrieved = 0
        db_rows_read = 0
        duplicate_facts_count = 0
        turns: list[dict[str, Any]] = []

        def _verify_graph_state() -> str:
            state_timeout = remaining()
            try:
                curr_state = Neo4jStore.state(scope=self.scope, timeout=state_timeout)
            except StopIteration:
                return initial_gen
            if not curr_state or not curr_state.get("ready"):
                raise GraphUnavailable("Neo4j graph primary is not ready during retrieval.")
            curr_gen = curr_state.get("generation")
            trace["final_generation"] = curr_gen
            if curr_gen != initial_gen:
                raise GraphConsistencyError(
                    f"Graph generation changed during retrieval ({initial_gen} -> {curr_gen})"
                )
            if curr_state.get("revision", initial_rev) != initial_rev:
                raise GraphConsistencyError("Graph revision changed during retrieval.")
            return curr_gen

        # Turn 0: Hydration of semantic candidates & entity validation
        turn0_start = time.monotonic()
        ambiguous: list[str] = []
        req_seeds_by_id: dict[str, list[str]] = {}

        def _hydration_tx(tx):
            nonlocal ambiguous, req_seeds_by_id, total_candidates_retrieved, db_rows_read, duplicate_facts_count
            ambiguous = get_ambiguous_document_sources(tx, scope=self.scope, status=status, as_of=as_of)
            for req, cands in req_candidates_list:
                if time.monotonic() >= deadline:
                    break
                if not cands:
                    continue
                if total_candidates_retrieved >= self.config.max_total_candidates:
                    break
                hydrated, h_trace = hydrate_semantic_candidates(
                    cands,
                    tx,
                    scope=self.scope,
                    as_of=as_of,
                    status=status,
                    ambiguous_sources=ambiguous,
                )
                db_rows_read += h_trace.get("hydrated_facts", 0)
                db_rows_read += h_trace.get("hydrated_chunk_facts", 0)
                trace["queries_executed"].append({
                    "type": "hydration",
                    "requirement_id": req.id,
                    "hydrated_facts": h_trace.get("hydrated_facts", 0),
                    "hydrated_chunk_facts": h_trace.get("hydrated_chunk_facts", 0),
                    "hydrated_entities_facts": h_trace.get("hydrated_entities_facts", 0),
                })
                for f in hydrated:
                    if total_candidates_retrieved >= self.config.max_total_candidates:
                        break
                    k = stable_fact_key(f)
                    total_candidates_retrieved += 1
                    seed_id = f.source_entity_id or f.target_entity_id or ""
                    if f.source_entity_id:
                        entity_to_parent_facts.setdefault(f.source_entity_id, []).append(k)
                    if f.target_entity_id:
                        entity_to_parent_facts.setdefault(f.target_entity_id, []).append(k)
                    if k in evidence_by_key:
                        duplicate_facts_count += 1
                        existing = evidence_by_key[k]
                        if req.id not in existing.requirement_ids:
                            existing.requirement_ids.append(req.id)
                        existing.semantic_score = max(existing.semantic_score, f.score)
                        existing.business_depth = min(existing.business_depth, 0)
                    else:
                        evidence_by_key[k] = RetrievedEvidence(
                            fact=f,
                            requirement_ids=[req.id],
                            origin=("semantic_chunk" if f.retrieval_path == "neo4j_semantic_chunk" else "semantic_fact"),
                            seed_id=seed_id,
                            business_depth=0,
                            parent_fact_keys=[],
                            semantic_score=f.score,
                        )

                # Collect seed entities for BFS per requirement
                req_seeds: list[str] = []
                entity_cands = [c for c in cands if c.kind == "entity" and c.identity]
                valid_seeds_set = set(h_trace.get("valid_entity_seeds", [])) if "valid_entity_seeds" in h_trace else None
                if entity_cands:
                    top_cand = entity_cands[0]
                    top_doc = top_cand.metadata.get("supporting_doc") or top_cand.metadata.get("source_doc") or ""
                    for c in entity_cands:
                        if valid_seeds_set is not None and c.identity not in valid_seeds_set:
                            continue
                        c_doc = c.metadata.get("supporting_doc") or c.metadata.get("source_doc") or ""
                        if c_doc and top_doc and c_doc != top_doc and (top_cand.score - c.score) > self.config.ambiguity_margin:
                            continue
                        if c.identity not in req_seeds:
                            req_seeds.append(c.identity)
                elif valid_seeds_set:
                    for eid in valid_seeds_set:
                        if eid and eid not in req_seeds:
                            req_seeds.append(eid)

                for f in hydrated:
                    if f.evidence_kind == "document_passage":
                        continue
                    s_kind = f.source_metadata.get("kind", "") if isinstance(f.source_metadata, dict) else ""
                    t_kind = f.target_metadata.get("kind", "") if isinstance(f.target_metadata, dict) else ""
                    if f.source_entity_id and is_valid_bridge_entity(f.source_entity_id, f.source_node, s_kind):
                        if f.source_entity_id not in req_seeds:
                            req_seeds.append(f.source_entity_id)
                    if f.target_entity_id and is_valid_bridge_entity(f.target_entity_id, f.target_node, t_kind):
                        if f.target_entity_id not in req_seeds:
                            req_seeds.append(f.target_entity_id)

                req_seeds_by_id[req.id] = req_seeds

        try:
            Neo4jStore.read(_hydration_tx, timeout=remaining())
        except GraphUnavailable:
            raise
        except Exception as exc:
            raise GraphUnavailable(f"Neo4j transaction error: {exc}") from exc

        _verify_graph_state()
        trace["ambiguous_sources"] = ambiguous

        # Round-robin seed allocation across requirements up to max_seed_entities
        max_seeds = self.config.max_seed_entities
        active_req_ids = [r.id for r in requirements if req_seeds_by_id.get(r.id)]
        while active_req_ids and len(all_seeds) < max_seeds:
            next_active = []
            for rid in active_req_ids:
                seeds_list = req_seeds_by_id[rid]
                while seeds_list:
                    s = seeds_list.pop(0)
                    if s not in all_seeds:
                        all_seeds.append(s)
                        break
                if seeds_list and len(all_seeds) < max_seeds:
                    next_active.append(rid)
                if len(all_seeds) >= max_seeds:
                    break
            active_req_ids = next_active

        # Check seed hydration and BFS budget conditions
        turn0_stop_reason: Optional[str] = None

        if total_candidates_retrieved >= self.config.max_total_candidates:
            turn0_stop_reason = "candidate_budget"
        elif time.monotonic() >= deadline:
            turn0_stop_reason = "deadline"
        elif active_strategy != "embedding_bfs":
            turn0_stop_reason = "embedding_only"
        elif not all_seeds:
            turn0_stop_reason = "frontier_exhausted"
        elif self.config.max_business_depth < 1:
            turn0_stop_reason = "max_depth"

        turn0_elapsed_ms = round((time.monotonic() - turn0_start) * 1000, 2)
        turns.append({
            "turn_index": 0,
            "turn_type": "hydration",
            "depth": 0,
            "frontier": list(all_seeds),
            "new_facts": len(evidence_by_key),
            "duplicate_facts": duplicate_facts_count,
            "candidate_count": total_candidates_retrieved,
            "elapsed_ms": turn0_elapsed_ms,
            "remaining_budget": {
                "candidates": max(0, self.config.max_total_candidates - total_candidates_retrieved),
                "adjacency_calls": max(0, self.config.max_adjacency_calls - adjacency_calls),
                "time_ms": max(0, int((deadline - time.monotonic()) * 1000)),
            },
            "decision": turn0_stop_reason or "continue",
            "stop_reason": turn0_stop_reason,
        })

        # BFS layers (depth 1..N)
        bfs_start = time.monotonic()
        depth = 1
        current_depth_frontier = list(all_seeds)[:self.config.max_frontier_entities]
        next_depth_frontier: list[str] = []
        stop_reason = turn0_stop_reason

        while depth <= self.config.max_business_depth and not stop_reason:
            if time.monotonic() >= deadline:
                stop_reason = "deadline"
                break
            if adjacency_calls >= self.config.max_adjacency_calls:
                stop_reason = "query_budget"
                break
            if total_candidates_retrieved >= self.config.max_total_candidates:
                stop_reason = "candidate_budget"
                break

            if not current_depth_frontier:
                if depth < self.config.max_business_depth and next_depth_frontier:
                    depth += 1
                    current_depth_frontier = [
                        eid for eid in next_depth_frontier
                        if eid not in visited_entities and eid not in fully_explored_entities
                    ][:self.config.max_frontier_entities]
                    next_depth_frontier = []
                    if not current_depth_frontier:
                        stop_reason = "frontier_exhausted"
                        break
                    continue
                else:
                    if depth >= self.config.max_business_depth and next_depth_frontier:
                        stop_reason = "max_depth"
                    else:
                        stop_reason = "frontier_exhausted"
                    break

            batch_size = min(len(current_depth_frontier), self.config.max_frontier_entities)
            expand_batch = [
                eid for eid in current_depth_frontier[:batch_size]
                if eid not in fully_explored_entities
            ]
            current_depth_frontier = current_depth_frontier[batch_size:]

            if not expand_batch:
                continue

            rem_candidates = max(0, self.config.max_total_candidates - total_candidates_retrieved)
            if rem_candidates <= 0:
                stop_reason = "candidate_budget"
                break

            n_batch = len(expand_batch)
            base_quota = rem_candidates // n_batch
            rem_quota = rem_candidates % n_batch
            entity_quotas: dict[str, int] = {}
            for i, eid in enumerate(expand_batch):
                q = base_quota + (1 if i < rem_quota else 0)
                entity_quotas[eid] = min(self.config.max_candidates_per_entity, max(1, q) if rem_candidates > 0 else 0)

            per_entity_limit = max(entity_quotas.values(), default=1)
            rem_limit = sum(entity_quotas.values())

            turn_start = time.monotonic()
            raw_adj_rows: list[dict] = []

            def _bfs_tx(tx):
                nonlocal raw_adj_rows, adjacency_calls
                adj_start = time.monotonic()
                res = tx.run(
                    BATCH_ENTITY_ADJACENCY,
                    scope=self.scope,
                    entity_ids=expand_batch,
                    status=status,
                    as_of=as_of,
                    ambiguous=ambiguous,
                    per_entity_limit=per_entity_limit,
                    entity_offsets=entity_offsets,
                    limit=rem_limit,
                ).data()
                adjacency_calls += 1
                adj_elapsed_ms = round((time.monotonic() - adj_start) * 1000, 2)
                trace["queries_executed"].append({
                    "type": "batch_adjacency",
                    "depth": depth,
                    "entity_ids": expand_batch,
                    "results_count": len(res),
                    "per_entity_limit": per_entity_limit,
                    "elapsed_ms": adj_elapsed_ms,
                })
                raw_adj_rows.extend(res)

            try:
                Neo4jStore.read(_bfs_tx, timeout=remaining())
            except GraphUnavailable:
                raise
            except Exception as exc:
                raise GraphUnavailable(f"Neo4j transaction error: {exc}") from exc

            _verify_graph_state()
            db_rows_read += len(raw_adj_rows)

            rows_by_seed: dict[str, list[dict]] = {}
            for r in raw_adj_rows:
                sid = r.get("seed_entity_id") or ""
                rows_by_seed.setdefault(sid, []).append(r)

            fair_adj_rows: list[dict] = []
            for eid in expand_batch:
                entity_rows = rows_by_seed.get(eid, [])
                quota = entity_quotas.get(eid, per_entity_limit)
                sliced = entity_rows[:quota]
                fair_adj_rows.extend(sliced)

                total_facts_avail = entity_rows[0].get("total_entity_facts") if entity_rows else None
                if total_facts_avail is not None:
                    curr_offset = entity_offsets.get(eid, 0) + len(sliced)
                    if curr_offset < total_facts_avail:
                        partially_explored_entities.add(eid)
                        entity_offsets[eid] = curr_offset
                        if eid not in current_depth_frontier:
                            current_depth_frontier.append(eid)
                    else:
                        fully_explored_entities.add(eid)
                        visited_entities.add(eid)
                        partially_explored_entities.discard(eid)
                else:
                    if len(entity_rows) >= quota:
                        partially_explored_entities.add(eid)
                        entity_offsets[eid] = entity_offsets.get(eid, 0) + len(sliced)
                        if eid not in current_depth_frontier:
                            current_depth_frontier.append(eid)
                    else:
                        fully_explored_entities.add(eid)
                        visited_entities.add(eid)
                        partially_explored_entities.discard(eid)

            turn_new_facts = 0
            turn_duplicates = 0

            for r in fair_adj_rows:
                if total_candidates_retrieved >= self.config.max_total_candidates:
                    stop_reason = "candidate_budget"
                    break

                total_candidates_retrieved += 1
                row_data = hydrated_fact_row(r)
                gf = row_to_graph_fact(row_data, score=0.0, retrieval_path="neo4j_bfs")
                gf.business_depth = depth
                seed_eid = r.get("seed_entity_id", "")
                gf.seed_id = seed_eid
                k = stable_fact_key(gf)

                seed_parents = entity_to_parent_facts.get(seed_eid, [])
                parent_keys = list(dict.fromkeys(pk for pk in seed_parents if pk != k))

                seed_req_ids = [rid for rid, sids in req_seeds_by_id.items() if seed_eid in sids]
                if not seed_req_ids and requirements:
                    seed_req_ids = [requirements[0].id]

                if k not in evidence_by_key:
                    turn_new_facts += 1
                    evidence_by_key[k] = RetrievedEvidence(
                        fact=gf,
                        requirement_ids=list(seed_req_ids),
                        origin="bfs",
                        seed_id=seed_eid,
                        business_depth=depth,
                        parent_fact_keys=parent_keys,
                        semantic_score=0.0,
                    )
                else:
                    turn_duplicates += 1
                    duplicate_facts_count += 1
                    existing = evidence_by_key[k]
                    existing.business_depth = min(existing.business_depth, depth)
                    for rid in seed_req_ids:
                        if rid not in existing.requirement_ids:
                            existing.requirement_ids.append(rid)
                    for pk in parent_keys:
                        if pk not in existing.parent_fact_keys and pk != k:
                            existing.parent_fact_keys.append(pk)

                if gf.evidence_kind == "document_passage":
                    continue
                s_id, s_name, s_kind = r.get("s_id", ""), r.get("s_name", ""), r.get("s_kind", "")
                t_id, t_name, t_kind = r.get("t_id", ""), r.get("t_name", ""), r.get("t_kind", "")
                bridge_id, b_name, b_kind = (t_id, t_name, t_kind) if s_id == seed_eid else (s_id, s_name, s_kind)

                if (
                    bridge_id
                    and bridge_id not in visited_entities
                    and bridge_id not in fully_explored_entities
                    and bridge_id not in all_seeds
                    and is_valid_bridge_entity(bridge_id, b_name, b_kind)
                    and bridge_id not in next_depth_frontier
                ):
                    next_depth_frontier.append(bridge_id)
                    entity_to_parent_facts.setdefault(bridge_id, []).append(k)

            trace["depth_reached"] = max(trace["depth_reached"], depth)

            if not fair_adj_rows and not next_depth_frontier and not current_depth_frontier:
                stop_reason = "frontier_exhausted"

            turn_elapsed = round((time.monotonic() - turn_start) * 1000, 2)
            turns.append({
                "turn_index": len(turns),
                "turn_type": "bfs_layer",
                "depth": depth,
                "frontier": list(expand_batch),
                "new_facts": turn_new_facts,
                "duplicate_facts": turn_duplicates,
                "candidate_count": total_candidates_retrieved,
                "elapsed_ms": turn_elapsed,
                "remaining_budget": {
                    "candidates": max(0, self.config.max_total_candidates - total_candidates_retrieved),
                    "adjacency_calls": max(0, self.config.max_adjacency_calls - adjacency_calls),
                    "time_ms": max(0, int((deadline - time.monotonic()) * 1000)),
                },
                "decision": stop_reason or "continue",
                "stop_reason": stop_reason,
            })

            if stop_reason:
                break

        if not stop_reason and active_strategy == "embedding_bfs":
            if depth >= self.config.max_business_depth and not current_depth_frontier and next_depth_frontier:
                stop_reason = "max_depth"
            elif not current_depth_frontier and not next_depth_frontier:
                stop_reason = "frontier_exhausted"

        trace["bfs_elapsed_ms"] = round((time.monotonic() - bfs_start) * 1000, 2)
        trace["db_rows_read"] = db_rows_read
        trace["unique_facts_admitted"] = len(evidence_by_key)
        trace["duplicate_facts_count"] = duplicate_facts_count
        trace["fully_explored_entities"] = list(fully_explored_entities)
        trace["partially_explored_entities"] = list(partially_explored_entities)

        # 6. Post-retrieval verification
        _verify_graph_state()

        # 7. Semantic Ranking & Selection
        all_candidates = list(evidence_by_key.values())
        trace["candidates_count"] = len(all_candidates)
        trace["seeds"] = list(all_seeds)
        trace["visited_entities"] = list(visited_entities)

        (
            selected_evidence,
            admitted_facts,
            context,
            citation_map,
            sources,
            admitted_fact_keys,
            scoring_ms,
        ) = self._score_and_select(
            all_candidates, index, req_vec_map, requirements, remaining, self.config.context_max_chars
        )
        trace["scoring_elapsed_ms"] = scoring_ms

        # Finalize stop reason
        final_stop_reason = stop_reason or trace.get("stop_reason") or "completed"
        trace["stop_reason"] = final_stop_reason
        trace["turns"] = turns

        remaining()
        trace['evidence_paths'] = [
            {'fact_key': stable_fact_key(ev.fact), 'origin': ev.origin,
             'requirement_ids': list(ev.requirement_ids), 'seed_id': ev.seed_id,
             'business_depth': ev.business_depth, 'parent_fact_keys': list(ev.parent_fact_keys),
             'selected_for_context': stable_fact_key(ev.fact) in admitted_fact_keys}
            for ev in all_candidates]

        trace["elapsed_ms"] = round((time.monotonic() - start_time) * 1000, 2)

        return GraphRetrievalResult(
            facts=[ev.fact for ev in all_candidates],
            selected_facts=admitted_facts,
            context=context,
            citation_map=citation_map,
            sources=sources,
            trace=trace,
            retrieval_strategy=active_strategy,
        )

    def _score_and_select(
        self,
        candidates: list[RetrievedEvidence],
        index: Any,
        req_vec_map: dict[str, np.ndarray],
        requirements: list[Requirement],
        remaining_fn: Any,
        max_chars: int,
    ) -> tuple[list[RetrievedEvidence], list[GraphFact], str, dict[int, dict[str, Any]], list[dict[str, Any]], set[str], float]:
        if not candidates:
            return [], [], "", {}, [], set(), 0.0

        scoring_start = time.monotonic()
        fact_vectors = getattr(index, 'fact_vectors', None)
        records = getattr(index, 'fact_records', [])
        rows_by_identity = getattr(index, 'fact_rows_by_identity', None)
        chunk_vectors = getattr(index, 'chunk_vectors', None)
        chunk_rows_by_identity = getattr(index, 'chunk_rows_by_identity', None)
        if not isinstance(chunk_rows_by_identity, dict):
            chunk_rows_by_identity = {}
            for rec in getattr(index, 'chunk_records', []):
                chunk_rows_by_identity.setdefault(rec.identity, []).append(rec.row_index)
        if not isinstance(rows_by_identity, dict):
            rows_by_identity = {}
            if isinstance(records, (list, tuple)):
                for rec in records:
                    rows_by_identity.setdefault(rec.identity, []).append(rec.row_index)
        vectors_by_key = {}
        missing_by_text = {}
        for ev in candidates:
            remaining_fn()
            key = stable_fact_key(ev.fact)
            rows = rows_by_identity.get(ev.fact.graph_id or ev.fact.fact_id, [])
            candidate_vectors = []
            if isinstance(fact_vectors, np.ndarray):
                rows = [r for r in rows if 0 <= r < len(fact_vectors)]
                if rows:
                    candidate_vectors.extend(fact_vectors[rows])
            chunk_identity = f"{ev.fact.source_doc}\x1f{ev.fact.version}\x1f{ev.fact.chunk_id}"
            chunk_rows = chunk_rows_by_identity.get(chunk_identity, [])
            if isinstance(chunk_vectors, np.ndarray):
                chunk_rows = [r for r in chunk_rows if 0 <= r < len(chunk_vectors)]
                if chunk_rows:
                    candidate_vectors.extend(chunk_vectors[chunk_rows])
            if candidate_vectors:
                vectors_by_key[key] = np.asarray(candidate_vectors)
                continue
            text = '\n'.join((f'Policy: {ev.fact.source_doc}',
                              f'{ev.fact.source_node} {ev.fact.relation} {ev.fact.target_node}',
                              f'Evidence: {ev.fact.evidence}',
                              'Conditions: ' + json.dumps(ev.fact.qualifiers, sort_keys=True)))
            missing_by_text.setdefault(text, []).append(key)
        missing_texts = list(missing_by_text)
        for start in range(0, len(missing_texts), 8):
            remaining_fn()
            batch = missing_texts[start:start + 8]
            encoded = self.backend.encode_passages(batch)
            remaining_fn()
            for text, vec in zip(batch, encoded):
                for key in missing_by_text[text]:
                    vectors_by_key[key] = np.asarray(vec)[None, :]
        for ev in candidates:
            remaining_fn()
            vectors = vectors_by_key.get(stable_fact_key(ev.fact))
            scores_by_requirement = {}
            if vectors is not None:
                for req in requirements:
                    scores_by_requirement[req.id] = float(np.max(vectors @ req_vec_map[req.id]))
            ev.semantic_score = max(scores_by_requirement.values(), default=0.0)
            ev.fact.score = ev.semantic_score
            matched_rids = []
            for req in requirements:
                score = scores_by_requirement.get(req.id, 0.0)
                if score >= self.config.semantic_score_threshold:
                    matched_rids.append(req.id)
                elif ev.origin == "bfs" and req.id in ev.requirement_ids and score >= 0.6:
                    matched_rids.append(req.id)
            ev.requirement_ids = matched_rids
        scoring_elapsed_ms = round((time.monotonic() - scoring_start) * 1000, 2)

        eligible_candidates = [ev for ev in candidates if ev.requirement_ids]
        scored_facts: list[tuple[float, RetrievedEvidence]] = []
        for ev in eligible_candidates:
            path_support = 0.03 if ev.parent_fact_keys else 0.0
            adjusted_score = ev.semantic_score - (self.config.depth_penalty_rate * ev.business_depth) + path_support
            scored_facts.append((adjusted_score, ev))

        scored_facts.sort(key=lambda item: (-item[0], item[1].fact.fact_id or item[1].fact.source_doc))

        selected_evidence: list[RetrievedEvidence] = []
        selected_keys: set[str] = set()

        for req in requirements:
            matching = [ev for _, ev in scored_facts if req.id in ev.requirement_ids and stable_fact_key(ev.fact) not in selected_keys]
            if matching:
                top_ev = matching[0]
                top_doc = top_ev.fact.source_doc
                top_score = top_ev.semantic_score
                filtered_matching = [
                    ev for ev in matching
                    if ev.fact.source_doc == top_doc or (top_score - ev.semantic_score) <= self.config.ambiguity_margin
                ]
                for ev in filtered_matching[:min(3, self.config.result_limit - len(selected_evidence))]:
                    selected_evidence.append(ev)
                    selected_keys.add(stable_fact_key(ev.fact))

        for _, ev in scored_facts:
            if len(selected_evidence) >= self.config.result_limit:
                break
            k = stable_fact_key(ev.fact)
            if k not in selected_keys:
                if selected_evidence:
                    top_ev = selected_evidence[0]
                    if ev.fact.source_doc != top_ev.fact.source_doc and (top_ev.semantic_score - ev.semantic_score) > self.config.ambiguity_margin:
                        continue
                selected_evidence.append(ev)
                selected_keys.add(k)

        for ev in selected_evidence:
            ev.selected_for_context = True
            ev.fact.requirement_ids = list(ev.requirement_ids)
            ev.fact.parent_fact_keys = list(ev.parent_fact_keys)
            ev.fact.business_depth = ev.business_depth
            ev.fact.seed_id = ev.seed_id

        final_facts = [ev.fact for ev in selected_evidence]
        context, citation_map, sources = self._build_context_and_citations(final_facts, max_chars=max_chars)
        admitted_fact_keys = {entry.get("fact_key") for entry in citation_map.values()}
        admitted_facts = [f for f in final_facts if stable_fact_key(f) in admitted_fact_keys]

        return selected_evidence, admitted_facts, context, citation_map, sources, admitted_fact_keys, scoring_elapsed_ms

    def _build_context_and_citations(
        self,
        facts: list[GraphFact],
        max_chars: int = 16000,
    ) -> tuple[str, dict[int, dict[str, Any]], list[dict[str, Any]]]:
        """Construct prompt context, sequential citations [1], [2], and source registry."""
        if not facts or max_chars <= 0:
            return "", {}, []

        # Group facts by unique chunk (source_doc, version, chunk_id)
        chunks_map: dict[tuple[str, str, str], list[GraphFact]] = {}
        for f in facts:
            c_key = (f.source_doc, f.version, f.chunk_id or f.chunk_context or f.evidence)
            chunks_map.setdefault(c_key, []).append(f)

        # Phase 1: Determine admitted chunk groups strictly within max_chars
        admitted_chunk_groups: list[list[GraphFact]] = []
        total_len = 0

        for chunk_facts in chunks_map.values():
            f0 = chunk_facts[0]
            header = (
                f"File: {f0.source_doc}\n"
                f"Version: {f0.version}; Status: {f0.status}\n"
                f"Country: {f0.country}; Language: {f0.language}; policy_type={f0.policy_type}\n"
                f"Organization: {f0.organization}; review_status={f0.review_status}"
            )
            fact_lines = []
            next_id = sum(len(group) for group in admitted_chunk_groups) + 1
            for offset, f in enumerate(chunk_facts):
                q_str = json.dumps(f.qualifiers, ensure_ascii=False) if isinstance(f.qualifiers, dict) else str(f.qualifiers)
                fact_lines.append(
                    f"[{next_id + offset}] Fact: ({f.source_node}) --[{f.relation}]--> ({f.target_node})\n"
                    f"Qualifiers: {q_str}\n"
                    f"Verbatim evidence: {f.evidence}"
                )
            chunk_ctx = f0.chunk_context or f0.evidence
            surrounding = f"Surrounding source context (same chunk, retain conditions): {chunk_ctx}"
            block = f"{header}\n" + "\n".join(fact_lines) + f"\n{surrounding}"

            block_len = len(block)
            added_len = block_len if total_len == 0 else block_len + 2
            if total_len + added_len > max_chars:
                continue

            admitted_chunk_groups.append(chunk_facts)
            total_len += added_len

        if not admitted_chunk_groups:
            return "", {}, []

        # Phase 2: For admitted chunk groups only, assign sequential citations and build output
        citation_map: dict[int, dict[str, Any]] = {}
        sources: list[dict[str, Any]] = []
        blocks: list[str] = []
        citation_counter = 1

        for chunk_facts in admitted_chunk_groups:
            f0 = chunk_facts[0]
            header = (
                f"File: {f0.source_doc}\n"
                f"Version: {f0.version}; Status: {f0.status}\n"
                f"Country: {f0.country}; Language: {f0.language}; policy_type={f0.policy_type}\n"
                f"Organization: {f0.organization}; review_status={f0.review_status}"
            )
            fact_lines = []
            for f in chunk_facts:
                cite_tag = f"[{citation_counter}]"
                f.citation = cite_tag
                fact_entry = {
                    "citation_id": citation_counter,
                    "citation_tag": cite_tag,
                    "fact_id": f.fact_id,
                    "fact_key": stable_fact_key(f),
                    "source": f.source_doc,
                    "version": f.version,
                    "chunk_id": f.chunk_id,
                    "source_node": f.source_node,
                    "relation": f.relation,
                    "target_node": f.target_node,
                    "evidence": f.evidence,
                    "qualifiers": f.qualifiers,
                    "business_depth": f.business_depth,
                    "retrieval_path": f.retrieval_path,
                }
                citation_map[citation_counter] = fact_entry
                sources.append({
                    "source": f.source_doc,
                    "title": f.source_node or f.source_doc,
                    "version": f.version,
                    "citation": cite_tag,
                    "chunk_id": f.chunk_id,
                })
                q_str = json.dumps(f.qualifiers, ensure_ascii=False) if isinstance(f.qualifiers, dict) else str(f.qualifiers)
                fact_lines.append(
                    f"{cite_tag} Fact: ({f.source_node}) --[{f.relation}]--> ({f.target_node})\n"
                    f"Qualifiers: {q_str}\n"
                    f"Verbatim evidence: {f.evidence}"
                )
                citation_counter += 1

            chunk_ctx = f0.chunk_context or f0.evidence
            surrounding = f"Surrounding source context (same chunk, retain conditions): {chunk_ctx}"
            block = f"{header}\n" + "\n".join(fact_lines) + f"\n{surrounding}"
            blocks.append(block)

        context_text = "\n\n".join(blocks)
        return context_text, citation_map, sources
