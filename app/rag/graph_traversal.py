"""Bounded, relevance-filtered BFS traversal for HR Knowledge Graph.

Definition of a business step:
  Entity --SUBJECT_OF--> Fact --OBJECT--> Entity (forward: 2 physical edges)
  Entity <--OBJECT-- Fact <--SUBJECT_OF-- Entity (reverse: 2 physical edges)
  depth=1: Facts adjacent to seed entities.
  depth=2: Facts adjacent to bridge entities discovered at depth 1.

Document and Chunk nodes are provenance and evidence verification, NOT business hops.
Generic hubs (Employee, Made Tech) and Value entities (numbers, amounts) are not bridges.
"""
import json
import re
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Optional

from .citation_registry import stable_fact_key
from .text import phrase
from .models import GraphFact
from .retrieval_plan import Requirement
from .policy_support import candidate_coverage, fact_matches_policy
import inspect


GENERIC_HUB_NAMES = frozenset({
    "employee", "employees", "team members", "nhan vien",
    "made tech", "company", "cong ty", "policy", "procedure",
    "application", "scheme", "document", "tai lieu",
})

NON_BRIDGE_KINDS = frozenset({
    "Value", "Document", "Chunk", "DocumentPassage", "Provenance",
})


@dataclass
class TraversalLimits:
    max_business_depth: int = 2
    max_seed_entities: int = 8
    max_frontier_entities: int = 12
    max_candidates_per_entity: int = 20
    max_total_candidates: int = 120
    max_adjacency_calls: int = 4
    max_elapsed_ms: int = 1500


class RequestBudget:
    """Shared budget tracking across all requirements, expansion rounds, retries, and fallback."""

    def __init__(
        self,
        max_search_calls: int = 4,
        max_adjacency_calls: int = 4,
        max_total_candidates: int = 120,
        max_elapsed_ms: int = 1500,
        deadline: Optional[float] = None,
        clock: Optional[Callable[[], float]] = None,
        initial_search_calls: int = 0,
        initial_adjacency_calls: int = 0,
        initial_queries_executed: Optional[list[dict]] = None,
        generation: Optional[str] = None,
        revision: Optional[int] = None,
    ) -> None:
        self.max_search_calls = max_search_calls
        self.max_adjacency_calls = max_adjacency_calls
        self.max_total_candidates = max_total_candidates
        self.max_elapsed_ms = max_elapsed_ms
        self.clock = clock or time.monotonic
        self.start_time = self.clock()
        local_deadline = self.start_time + max_elapsed_ms / 1000.0
        self.deadline = min(deadline, local_deadline) if deadline is not None else local_deadline
        self.search_calls = initial_search_calls
        self.adjacency_calls = initial_adjacency_calls
        self.candidates_count = 0
        self.state_reads = 0
        self.queries_executed: list[dict] = list(initial_queries_executed or [])
        self.generation = generation
        self.revision = revision
        self.cache_hits = 0
        self.cache_misses = 0

    def can_call_adjacency(self) -> bool:
        if self.adjacency_calls >= self.max_adjacency_calls:
            return False
        if self.candidates_count >= self.max_total_candidates:
            return False
        if self.clock() >= self.deadline:
            return False
        return True

    def record_adjacency_call(
        self,
        entity_id: str,
        results_count: int,
        elapsed_ms: float,
        truncated: bool = False,
    ) -> None:
        self.adjacency_calls += 1
        self.queries_executed.append({
            "type": "adjacency",
            "call_index": self.adjacency_calls,
            "entity_id": entity_id,
            "results_count": results_count,
            "elapsed_ms": round(elapsed_ms, 2),
            "truncated": truncated,
        })

    def remaining_time_ms(self) -> float:
        return max(0.0, (self.deadline - self.clock()) * 1000.0)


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


def check_heuristic_coverage(facts, req):
    """Policy-bound facet screening; never semantic verification."""
    return candidate_coverage(facts, req)


def is_relevant_candidate_fact(fact, req):
    return fact_matches_policy(fact, req)


def traverse_requirement(
    requirement: Requirement,
    seed_ids: list[str],
    *,
    initial_facts: Optional[list[GraphFact]] = None,
    expand_fn: Callable[[str, int, str, str], tuple[list[dict], bool]],
    request_budget: RequestBudget,
    limits: Optional[TraversalLimits] = None,
    as_of: Optional[str] = None,
    scope: str = "hr-onboarding-agent",
    status: str = "approved",
    generation: Optional[str] = None,
    state_fn: Optional[Callable[[], dict]] = None,
    cache: Optional[dict] = None,
) -> tuple[list[GraphFact], dict]:
    """Execute bounded BFS layer-by-layer for a single requirement.

    Returns:
        (facts, trace_dict)
    """
    limits = limits or TraversalLimits()
    as_of = as_of or date.today().isoformat()
    start_t = request_budget.clock()
    try:
        accepts_timeout = 'timeout' in inspect.signature(expand_fn).parameters
    except (TypeError, ValueError):
        accepts_timeout = False
    try:
        state_accepts_timeout = state_fn and 'timeout' in inspect.signature(state_fn).parameters
    except (TypeError, ValueError):
        state_accepts_timeout = False

    def read_state():
        request_budget.state_reads += 1
        kwargs = {'timeout': request_budget.remaining_time_ms() / 1000.0} if state_accepts_timeout else {}
        return state_fn(**kwargs)

    if not seed_ids:
        return [], {
            "requirement_id": requirement.id,
            "seed_ids": [],
            "depth_reached": 0,
            "depth_definition": "1 business step = 2 physical graph edges (Entity-Fact-Entity)",
            "visited_entities_count": 0,
            "candidates_retrieved": 0,
            "candidates_kept": 0,
            "candidates_discarded": 0,
            "truncated": False,
            "paths": [],
            "stop_reason": "no_seed",
            "elapsed_ms": 0.0,
        }

    # Early exit if initial facts already satisfy the requirement facets
    if initial_facts and check_heuristic_coverage(initial_facts, requirement):
        return [], {
            "requirement_id": requirement.id,
            "seed_ids": seed_ids,
            "depth_reached": 0,
            "depth_definition": "1 business step = 2 physical graph edges (Entity-Fact-Entity)",
            "visited_entities_count": 0,
            "candidates_retrieved": 0,
            "candidates_kept": 0,
            "candidates_discarded": 0,
            "truncated": False,
            "paths": [],
            "stop_reason": "heuristic_candidate_coverage",
            "elapsed_ms": 0.0,
        }

    visited_entities: set[str] = set()
    seen_facts: set[str] = {stable_fact_key(f) for f in (initial_facts or [])}
    accepted_facts: list[GraphFact] = []
    # Map stable_fact_key -> list of proof paths (capped to 3 per fact)
    fact_paths: dict[str, list[dict]] = {}

    current_frontier: list[str] = list(dict.fromkeys(seed_ids))[:limits.max_seed_entities]
    parent_paths = {identity: [] for identity in current_frontier}
    stop_reason = "frontier_exhausted"
    candidates_retrieved = 0
    candidates_discarded = 0
    any_truncated = False
    depth_reached = 0

    for depth in range(1, limits.max_business_depth + 1):
        if not current_frontier:
            stop_reason = "frontier_exhausted"
            break

        next_bridge_entities: dict[str, dict] = {}  # entity_id -> {name, kind, score}

        # Cap frontier entities dynamically across remaining layers to allow depth >= 2
        remaining_depths = limits.max_business_depth - depth + 1
        remaining_calls = request_budget.max_adjacency_calls - request_budget.adjacency_calls
        layer_call_cap = min(limits.max_frontier_entities, max(1, remaining_calls // remaining_depths))
        frontier_batch = current_frontier[:layer_call_cap]
        if len(frontier_batch) < len(current_frontier):
            any_truncated = True

        for ent_id in frontier_batch:
            if ent_id in visited_entities:
                continue
            fetch_limit = min(limits.max_candidates_per_entity,
                              request_budget.max_total_candidates - request_budget.candidates_count)
            cache_key = (scope, generation, as_of, status, ent_id, fetch_limit)
            cached = cache is not None and cache_key in cache
            if (request_budget.clock() >= request_budget.deadline or fetch_limit <= 0
                    or (not cached and request_budget.adjacency_calls >= request_budget.max_adjacency_calls)):
                if request_budget.clock() >= request_budget.deadline:
                    stop_reason = "deadline"
                elif request_budget.candidates_count >= request_budget.max_total_candidates:
                    stop_reason = "candidate_budget"
                else:
                    stop_reason = "query_budget"
                break

            time_rem = request_budget.deadline - request_budget.clock()
            if time_rem <= 0.005:
                stop_reason = "deadline"
                break

            # State consistency check before query
            if state_fn and generation:
                st = read_state()
                if not st or st.get("generation") != generation:
                    stop_reason = "generation_changed"
                    return [], {
                        "requirement_id": requirement.id,
                        "seed_ids": seed_ids,
                        "depth_reached": depth_reached,
                        "depth_definition": "1 business step = 2 physical graph edges (Entity-Fact-Entity)",
                        "visited_entities_count": len(visited_entities),
                        "candidates_retrieved": candidates_retrieved,
                        "candidates_kept": 0,
                        "candidates_discarded": candidates_discarded,
                        "truncated": any_truncated,
                        "paths": [p for ps in fact_paths.values() for p in ps[:2]],
                        "stop_reason": "generation_changed",
                        "elapsed_ms": round((request_budget.clock() - start_t) * 1000, 2),
                    }

            # Cache check
            visited_entities.add(ent_id)
            if cached:
                request_budget.cache_hits += 1
                edges, truncated = cache[cache_key]
            else:
                request_budget.cache_misses += 1
                q_start = request_budget.clock()
                remaining = request_budget.remaining_time_ms() / 1000.0
                if remaining <= 0:
                    stop_reason = 'deadline'
                    break
                kwargs = {'timeout': remaining} if accepts_timeout else {}
                edges, truncated = expand_fn(ent_id, fetch_limit, status, as_of, **kwargs)
                q_elapsed = (request_budget.clock() - q_start) * 1000.0
                request_budget.record_adjacency_call(ent_id, len(edges), q_elapsed, truncated)
                if cache is not None:
                    cache[cache_key] = (edges, truncated)

            if truncated:
                any_truncated = True

            available = max(0, request_budget.max_total_candidates - request_budget.candidates_count)
            if len(edges) > available:
                any_truncated = True
                edges = edges[:available]
            depth_reached = depth
            candidates_retrieved += len(edges)
            request_budget.candidates_count += len(edges)

            for item in edges:
                fact: GraphFact = item["fact"]
                direction = item.get("direction", "forward")
                other_id = item.get("other_entity_id", "")
                other_name = item.get("other_entity_name", "")
                other_kind = item.get("other_entity_kind", "")

                key = stable_fact_key(fact)

                # Record path
                path_info = {
                    "depth": depth,
                    "from_entity": ent_id,
                    "direction": direction,
                    "relation": fact.relation,
                    "to_entity": other_id,
                    "fact_key": key,
                }
                path_info['chain'] = parent_paths.get(ent_id, []) + [{
                    k: v for k, v in path_info.items() if k != 'chain'}]
                # Relevance filtering to suppress cross-policy noise
                relevant = is_relevant_candidate_fact(fact, requirement)
                if relevant:
                    fact_paths.setdefault(key, [])
                    if len(fact_paths[key]) < 3:
                        fact_paths[key].append(path_info)
                    if key not in seen_facts:
                        seen_facts.add(key)
                        if len(accepted_facts) < request_budget.max_total_candidates:
                            accepted_facts.append(fact)
                        else:
                            candidates_discarded += 1
                else:
                    candidates_discarded += 1

                # If at depth < max_business_depth, collect bridge candidates for next layer
                if (relevant and fact.evidence_kind != 'document_passage'
                        and depth < limits.max_business_depth and other_id and other_id not in visited_entities):
                    if is_valid_bridge_entity(other_id, other_name, other_kind):
                        # Score bridge relevance to requirement facets
                        bridge_score = 1.0
                        req_p = phrase(requirement.query)
                        name_p = phrase(other_name)
                        if set(name_p.split()) & set(req_p.split()):
                            bridge_score += 3.0
                        rel_up = fact.relation.upper()
                        if any(w in req_p for w in ("approve", "duyet", "approval", "signs off")) and rel_up in ("MANAGED_BY", "SUBMITS_TO", "REQUIRES"):
                            bridge_score += 4.0
                        if any(w in req_p for w in ("condition", "probation", "dieu kien", "thu viec")) and rel_up in ("REQUIRES", "HAS_CONDITION", "APPLIES_TO"):
                            bridge_score += 3.0
                        if any(w in req_p for w in ("limit", "amount", "budget", "han muc", "toi da")) and rel_up in ("HAS_LIMIT", "HAS_AMOUNT", "PROVIDES"):
                            bridge_score += 3.0
                        if any(w in req_p for w in ("duration", "notice", "bao lau", "bao truoc")) and rel_up in ("HAS_DURATION", "REQUIRES"):
                            bridge_score += 3.0

                        if other_id not in next_bridge_entities or bridge_score > next_bridge_entities[other_id]["score"]:
                            next_bridge_entities[other_id] = {
                                "id": other_id,
                                "name": other_name,
                                "kind": other_kind,
                                "score": bridge_score,
                            }
                            parent_paths[other_id] = path_info['chain']

        if stop_reason in ("deadline", "candidate_budget", "query_budget", "generation_changed"):
            break

        if (len(frontier_batch) < len(current_frontier)
                and request_budget.adjacency_calls >= request_budget.max_adjacency_calls):
            stop_reason = 'query_budget'
            break

        # Check heuristic coverage after completing the current layer
        combined_facts = (initial_facts or []) + accepted_facts
        if check_heuristic_coverage(combined_facts, requirement):
            stop_reason = "heuristic_candidate_coverage"
            break

        if depth >= limits.max_business_depth:
            stop_reason = "max_depth"
            break

        # Prepare frontier for next depth
        ranked_bridges = sorted(
            next_bridge_entities.values(),
            key=lambda x: (-x["score"], x["id"]),
        )
        current_frontier = [b["id"] for b in ranked_bridges[:limits.max_frontier_entities]]
        if not current_frontier:
            stop_reason = "frontier_exhausted"
            break

    elapsed_ms = round((request_budget.clock() - start_t) * 1000, 2)
    if state_fn and generation and depth_reached:
        final_state = read_state() if request_budget.remaining_time_ms() > 0 else None
        if not final_state or final_state.get('generation') != generation:
            accepted_facts = []
            stop_reason = 'generation_changed' if final_state else 'deadline'
    flat_paths = [p for ps in fact_paths.values() for p in ps[:2]]

    trace = {
        "requirement_id": requirement.id,
        "seed_ids": seed_ids,
        "depth_reached": depth_reached,
        "depth_definition": "1 business step = 2 physical graph edges (Entity-Fact-Entity)",
        "visited_entities_count": len(visited_entities),
        "candidates_retrieved": candidates_retrieved,
        "candidates_kept": len(accepted_facts),
        "candidates_discarded": candidates_discarded,
        "truncated": any_truncated,
        "paths": flat_paths,
        "stop_reason": stop_reason,
        "elapsed_ms": elapsed_ms,
    }

    return accepted_facts, trace
