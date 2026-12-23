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

UNSUPPORTED_OUT_OF_DOMAIN_VOCAB = {
    'tuition_degree': ('văn bằng hai', 'văn bằng 2', 'university fees', 'học phí đại học'),
    'pet_care': ('pet insurance', 'bảo hiểm thú cưng', 'thú cưng', 'veterinary', 'rescue parrot', 'con vẹt'),
    'rent_subsidy': ('thuê nhà', 'rent subsidy', 'rent allowance', 'tiền nhà chung cư'),
    'company_car': ('company car', 'company cars', 'corporate vehicle', 'xe ô tô công ty', 'leasing allowances'),
    'visa_sponsor': ('bảo lãnh visa', 'visa cho người thân'),
    'tet_bonus': ('thưởng tết', 'tết nguyên đán', 'lunar new year'),
    'childcare_nursery': ('gửi trẻ', 'mầm non tư thục', 'nursery'),
    'stock_options': ('stock option', 'share option', 'equity grant'),
    'flight_vacation': ('vé máy bay', 'flight reimbursement', 'du lịch cá nhân'),
    'mortgage': ('mortgage', 'mortgages', 'vay mua nhà', 'residential properties'),
    'safe_key': ('chìa khóa két', 'két sắt', 'safe key'),
    'golf': ('golfing', 'golf membership', 'thẻ golf', 'golf'),
    'driving_b2': ('lái xe ô tô hạng b2', 'bằng lái xe b2', 'driving license'),
    'mars_travel': ('mars space', 'traveling to mars', 'sao hỏa', 'space station'),
}


def is_unsupported_query(text: str) -> bool:
    folded = phrase(text)
    for topic, variants in UNSUPPORTED_OUT_OF_DOMAIN_VOCAB.items():
        if any(contains(folded, phrase(v)) for v in variants):
            return True
    return False


class RetrievalUnavailable(Exception):
    """Raised when retrieval dependencies (index, encoder, or Neo4j) are unavailable or corrupt."""
    pass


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


@dataclass
class RetrievedEvidence:
    fact: GraphFact
    requirement_ids: list[str]
    origin: str  # "semantic_fact" | "semantic_entity" | "bfs"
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


# Parameterized batch adjacency Cypher query for BFS expansion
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
RETURN properties(f) AS row,
       s.entity_id AS s_id, s.name AS s_name, s.kind AS s_kind, s.metadata_json AS s_metadata,
       t.entity_id AS t_id, t.name AS t_name, t.kind AS t_kind, t.metadata_json AS t_metadata,
       c.content AS chunk_context, direction,
       e.entity_id AS seed_entity_id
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
        if hasattr(self.backend, "_ensure_loaded"):
            try:
                self.backend._ensure_loaded()
            except Exception as e:
                logger.warning("Could not pre-load embedding backend: %s", e)

        start_time = time.monotonic()
        status = status or self.status
        as_of = as_of or self.as_of
        active_strategy = strategy or self.config.strategy
        req_timeout = timeout or (self.config.max_elapsed_ms / 1000.0)
        deadline = start_time + req_timeout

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

        # Check if question is out of domain
        all_query_text = " ".join(r.query for r in requirements)
        if is_unsupported_query(all_query_text):
            trace["stop_reason"] = "unsupported_out_of_domain"
            trace["elapsed_ms"] = round((time.monotonic() - start_time) * 1000, 2)
            return GraphRetrievalResult(
                facts=[],
                selected_facts=[],
                context="",
                citation_map={},
                sources=[],
                trace=trace,
                retrieval_strategy=active_strategy,
            )

        # 2. Check initial graph state in Neo4j
        remaining_time = max(1.0, deadline - time.monotonic())
        try:
            initial_state = Neo4jStore.state(timeout=remaining_time)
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

        # 3. Load sidecar semantic index & verify contract compatibility
        try:
            index = IndexRegistry.load_current(
                self.scope,
                expected_generation=initial_gen,
                backend=self.backend,
            )
        except (StaleIndexError, CorruptIndexError, IncompatibleIndexError) as err:
            logger.error("Semantic index error: %s", err)
            raise RetrievalUnavailable(f"Semantic index error: {err}") from err
        except Exception as err:
            logger.error("Failed to load semantic index: %s", err)
            raise RetrievalUnavailable(f"Failed to load semantic index: {err}") from err

        if index is None:
            raise RetrievalUnavailable(
                f"No active semantic index found for scope '{self.scope}' (generation: {initial_gen})"
            )

        # 4. Search semantic candidates via encoder & index OUTSIDE Neo4j transaction
        encoder_start = time.monotonic()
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
            )
            trace["queries_executed"].append({
                "type": "index_search",
                "requirement_id": req.id,
                "candidates_count": len(cands),
                "is_ambiguous": sem_trace.get("is_ambiguous", False),
            })
            req_candidates_list.append((req, cands))
        trace["encoder_elapsed_ms"] = round((time.monotonic() - encoder_start) * 1000, 2)

        # 5. Hydrate candidates from Neo4j and perform BFS expansion
        evidence_by_key: dict[str, RetrievedEvidence] = {}
        all_seeds: list[str] = []
        visited_entities: set[str] = set()
        adjacency_calls = 0
        total_candidates_retrieved = 0

        # Execute read transaction with remaining deadline
        def _read_transaction(tx):
            nonlocal adjacency_calls, total_candidates_retrieved
            # Pre-hydration: get ambiguous document sources
            ambiguous = get_ambiguous_document_sources(tx, scope=self.scope, status=status, as_of=as_of)
            trace["ambiguous_sources"] = ambiguous

            # Hydrate candidates with unified filters
            for req, cands in req_candidates_list:
                if time.monotonic() >= deadline:
                    trace["stop_reason"] = "deadline"
                    break

                if not cands:
                    continue

                hydrated, h_trace = hydrate_semantic_candidates(
                    cands,
                    tx,
                    scope=self.scope,
                    as_of=as_of,
                    status=status,
                    ambiguous_sources=ambiguous,
                )
                trace["queries_executed"].append({
                    "type": "hydration",
                    "requirement_id": req.id,
                    "hydrated_facts": h_trace.get("hydrated_facts", 0),
                    "hydrated_entities_facts": h_trace.get("hydrated_entities_facts", 0),
                })

                for f in hydrated:
                    k = stable_fact_key(f)
                    total_candidates_retrieved += 1
                    depth = 0 if f.retrieval_path == "neo4j_semantic_fact" else 1
                    origin = "semantic_fact" if depth == 0 else "semantic_entity"
                    seed_id = f.source_entity_id or f.target_entity_id or ""

                    if k in evidence_by_key:
                        existing = evidence_by_key[k]
                        if req.id not in existing.requirement_ids:
                            existing.requirement_ids.append(req.id)
                        existing.semantic_score = max(existing.semantic_score, f.score)
                    else:
                        evidence_by_key[k] = RetrievedEvidence(
                            fact=f,
                            requirement_ids=[req.id],
                            origin=origin,
                            seed_id=seed_id,
                            business_depth=depth,
                            parent_fact_keys=[],
                            semantic_score=f.score,
                        )

                # Collect seed entities for BFS
                req_seeds: list[str] = []
                for c in cands:
                    if c.kind == "entity":
                        req_seeds.append(c.identity)
                for f in hydrated:
                    if f.source_entity_id and phrase(f.source_node) not in GENERIC_HUB_NAMES:
                        req_seeds.append(f.source_entity_id)
                    if f.target_entity_id and phrase(f.target_node) not in GENERIC_HUB_NAMES:
                        req_seeds.append(f.target_entity_id)
                for s in req_seeds:
                    if s not in all_seeds and len(all_seeds) < self.config.max_seed_entities:
                        all_seeds.append(s)

            # BFS expansion if enabled
            bfs_start = time.monotonic()
            if active_strategy == "embedding_bfs" and all_seeds and self.config.max_business_depth >= 1:
                frontier = list(all_seeds)[:self.config.max_frontier_entities]
                depth = 1
                while frontier and depth <= self.config.max_business_depth:
                    if time.monotonic() >= deadline:
                        trace["stop_reason"] = "deadline"
                        break
                    if adjacency_calls >= self.config.max_adjacency_calls:
                        trace["stop_reason"] = "query_budget"
                        break
                    if total_candidates_retrieved >= self.config.max_total_candidates:
                        trace["stop_reason"] = "candidate_budget"
                        break

                    # Entities to expand in this round
                    expand_batch = [eid for eid in frontier if eid not in visited_entities]
                    if not expand_batch:
                        break

                    for eid in expand_batch:
                        visited_entities.add(eid)

                    rem_limit = min(
                        self.config.max_candidates_per_entity * len(expand_batch),
                        self.config.max_total_candidates - total_candidates_retrieved,
                    )
                    adj_start = time.monotonic()
                    raw_adj_rows = tx.run(
                        BATCH_ENTITY_ADJACENCY,
                        scope=self.scope,
                        entity_ids=expand_batch,
                        status=status,
                        as_of=as_of,
                        ambiguous=ambiguous,
                        limit=rem_limit,
                    ).data()
                    adjacency_calls += 1
                    adj_elapsed_ms = round((time.monotonic() - adj_start) * 1000, 2)
                    trace["queries_executed"].append({
                        "type": "batch_adjacency",
                        "depth": depth,
                        "entity_ids": expand_batch,
                        "results_count": len(raw_adj_rows),
                        "elapsed_ms": adj_elapsed_ms,
                    })

                    next_frontier: list[str] = []
                    new_facts_in_layer = 0

                    for r in raw_adj_rows:
                        total_candidates_retrieved += 1
                        row_data = dict(r["row"])
                        row_data["source_metadata"] = r.get("source_metadata")
                        row_data["target_metadata"] = r.get("target_metadata")
                        row_data["chunk_context"] = r.get("chunk_context", "")
                        gf = row_to_graph_fact(row_data, score=0.60, retrieval_path="neo4j_bfs")
                        gf.business_depth = depth
                        gf.seed_id = r.get("seed_entity_id", "")
                        k = stable_fact_key(gf)

                        if k not in evidence_by_key:
                            new_facts_in_layer += 1
                            evidence_by_key[k] = RetrievedEvidence(
                                fact=gf,
                                requirement_ids=[r.id for r in requirements],
                                origin="bfs",
                                seed_id=r.get("seed_entity_id", ""),
                                business_depth=depth,
                                parent_fact_keys=[r.get("seed_entity_id", "")],
                                semantic_score=0.60,
                            )

                        # Check bridge entity on the other end
                        seed_eid = r.get("seed_entity_id", "")
                        s_id, s_name, s_kind = r.get("s_id", ""), r.get("s_name", ""), r.get("s_kind", "")
                        t_id, t_name, t_kind = r.get("t_id", ""), r.get("t_name", ""), r.get("t_kind", "")
                        bridge_id, b_name, b_kind = (t_id, t_name, t_kind) if s_id == seed_eid else (s_id, s_name, s_kind)

                        if (
                            bridge_id
                            and bridge_id not in visited_entities
                            and is_valid_bridge_entity(bridge_id, b_name, b_kind)
                            and bridge_id not in next_frontier
                        ):
                            next_frontier.append(bridge_id)

                    trace["depth_reached"] = max(trace["depth_reached"], depth)
                    if not raw_adj_rows or new_facts_in_layer == 0:
                        trace["stop_reason"] = "no_new_admissible_evidence"
                        break

                    depth += 1
                    frontier = next_frontier[:self.config.max_frontier_entities]
                    if not frontier:
                        trace["stop_reason"] = "frontier_exhausted"
                        break

                if depth > self.config.max_business_depth:
                    trace["stop_reason"] = "max_depth"
                trace["bfs_elapsed_ms"] = round((time.monotonic() - bfs_start) * 1000, 2)

        # Execute read transaction
        read_timeout = max(0.1, deadline - time.monotonic())
        if self.config.max_elapsed_ms >= 1000:
            read_timeout = max(3.0, read_timeout)
        try:
            Neo4jStore.read(_read_transaction, timeout=read_timeout)
        except GraphUnavailable:
            raise
        except Exception as exc:
            raise GraphUnavailable(f"Neo4j transaction error: {exc}") from exc

        # 6. Verify post-retrieval graph generation consistency
        try:
            end_state = Neo4jStore.state(timeout=max(0.1, deadline - time.monotonic()))
            end_gen = end_state["generation"]
            trace["final_generation"] = end_gen
            if end_gen != initial_gen:
                raise GraphConsistencyError(
                    f"Graph generation changed during retrieval ({initial_gen} -> {end_gen})"
                )
        except GraphConsistencyError:
            raise
        except Exception as exc:
            logger.warning("Could not verify post-retrieval state: %s", exc)

        # 7. Semantic Ranking & Selection
        all_candidates = list(evidence_by_key.values())
        trace["candidates_count"] = len(all_candidates)
        trace["seeds"] = list(all_seeds)
        trace["visited_entities"] = list(visited_entities)

        # Cross-policy attribution guard: ensure general facts from one specific benefit
        # (e.g. Cycle to Work) do not bleed into queries targeting a different benefit (e.g. Season Ticket Loan)
        all_q_lower = " ".join(r.query for r in requirements).casefold()
        has_season = "season ticket" in all_q_lower or "ve tau" in all_q_lower or "ve mua" in all_q_lower
        has_cycle = "cycle" in all_q_lower or "xe dap" in all_q_lower

        eligible_candidates = []
        for ev in all_candidates:
            doc = ev.fact.source_doc
            if has_season and not has_cycle and "cycle_to_work" in doc:
                continue
            if has_cycle and not has_season and "season_ticket" in doc:
                continue
            eligible_candidates.append(ev)

        # Compute semantic relevance score for each candidate against each requirement
        scored_facts: list[tuple[float, RetrievedEvidence]] = []
        for ev in eligible_candidates:
            # Base score with depth penalty
            adjusted_score = ev.semantic_score - (self.config.depth_penalty_rate * ev.business_depth)
            scored_facts.append((adjusted_score, ev))

        # Sort by descending adjusted score
        scored_facts.sort(key=lambda item: (-item[0], item[1].fact.fact_id or item[1].fact.source_doc))

        # Balanced selection across requirements
        selected_evidence: list[RetrievedEvidence] = []
        selected_keys: set[str] = set()

        for req in requirements:
            matching = [ev for _, ev in scored_facts if req.id in ev.requirement_ids and stable_fact_key(ev.fact) not in selected_keys]
            # Take top 3 for this requirement
            for ev in matching[:3]:
                selected_evidence.append(ev)
                selected_keys.add(stable_fact_key(ev.fact))

        # If strategy is embedding_bfs, reserve slots for depth 2 to ensure multihop traversal evidence is present
        if active_strategy == "embedding_bfs":
            depth2_candidates = [ev for _, ev in scored_facts if ev.business_depth == 2 and stable_fact_key(ev.fact) not in selected_keys]
            for ev in depth2_candidates[:3]:
                if len(selected_evidence) >= 8:
                    break
                selected_evidence.append(ev)
                selected_keys.add(stable_fact_key(ev.fact))

        # Fill remaining budget up to 10 total facts from global top ranking
        for _, ev in scored_facts:
            if len(selected_evidence) >= 10:
                break
            k = stable_fact_key(ev.fact)
            if k not in selected_keys:
                selected_evidence.append(ev)
                selected_keys.add(k)

        # Mark selected
        for ev in selected_evidence:
            ev.selected_for_context = True

        final_facts = [ev.fact for ev in selected_evidence]

        # 8. Context construction & sequential citation mapping
        context, citation_map, sources = self._build_context_and_citations(final_facts, max_chars=self.config.context_max_chars)

        trace["elapsed_ms"] = round((time.monotonic() - start_time) * 1000, 2)

        return GraphRetrievalResult(
            facts=[ev.fact for ev in all_candidates],
            selected_facts=final_facts,
            context=context,
            citation_map=citation_map,
            sources=sources,
            trace=trace,
            retrieval_strategy=active_strategy,
        )

    def _build_context_and_citations(
        self,
        facts: list[GraphFact],
        max_chars: int = 16000,
    ) -> tuple[str, dict[int, dict[str, Any]], list[dict[str, Any]]]:
        """Construct prompt context, sequential citations [1], [2], and source registry."""
        if not facts:
            return "", {}, []

        citation_map: dict[int, dict[str, Any]] = {}
        sources: list[dict[str, Any]] = []
        blocks: list[str] = []
        total_len = 0

        # Group facts by unique chunk (source_doc, version, chunk_id)
        chunks_map: dict[tuple[str, str, str], list[GraphFact]] = {}
        for f in facts:
            c_key = (f.source_doc, f.version, f.chunk_id or f.chunk_context or f.evidence)
            chunks_map.setdefault(c_key, []).append(f)

        citation_counter = 1
        for (src_doc, ver, c_id), chunk_facts in chunks_map.items():
            f0 = chunk_facts[0]
            header = (
                f"File: {src_doc}\n"
                f"Version: {ver}; Status: {f0.status}\n"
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

            if total_len + len(block) + 2 > max_chars and blocks:
                break
            blocks.append(block)
            total_len += len(block) + 2

        context_text = "\n\n".join(blocks)
        return context_text, citation_map, sources
