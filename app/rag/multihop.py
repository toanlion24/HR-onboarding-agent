"""Multi-hop and multi-intent retrieval coordinator with strict budgeting and graph consistency."""
import time
import re
import inspect
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Optional

from .citation_registry import CitationRegistry, stable_fact_key
from .text import phrase
from .graph_traversal import RequestBudget, TraversalLimits, traverse_requirement
from .models import GraphFact
from .policy_support import supports_requirement, fact_matches_policy, candidate_coverage, answer_candidate
from .retrieval_plan import Requirement, RetrievalPlan


class GraphConsistencyError(Exception):
    """Raised when the underlying graph generation/revision changes during multi-hop retrieval."""
    pass


@dataclass
class MultiHopResult:
    plan: RetrievalPlan
    facts_by_requirement: dict[str, list[GraphFact]]
    all_facts: list[GraphFact]
    registry: CitationRegistry
    trace: dict


def is_approval_requirement(req: Requirement) -> bool:
    q_folded = phrase(f"{req.query} {req.purpose}")
    approval_tokens = (
        "phe duyet", "nguoi duyet", "ai duyet", "tham quyen",
        "approval", "approve", "approver", "approves", "sign off", "authoriz"
    )
    return any(tok in q_folded for tok in approval_tokens)


def is_approval_fact(fact: GraphFact) -> bool:
    # Extracted relations and role names alone do not establish authority.
    return bool(re.search(
        r'\b(?:approves?|approved|approver|approval|signs? off|signed off|'
        r'phe duyet|nguoi duyet|tham quyen)\b', phrase(fact.evidence)))


def requirement_topics(text: str) -> set[str]:
    tokens = set(phrase(text).split())
    stopwords = {
        "who", "what", "where", "when", "why", "how", "and", "or", "the", "a", "an",
        "in", "on", "at", "to", "for", "of", "with", "is", "are", "ai", "la", "gi",
        "o", "dau", "khi", "nao", "nhu", "the", "va", "hoac", "cho", "cua", "trong",
        "conditions", "dieu", "kien", "authority", "policy"
    }
    return tokens - stopwords


def verify_fact_supports_requirement(fact: GraphFact, req: Requirement) -> bool:
    """Conservative policy/facet candidate screening, not semantic entailment."""
    return supports_requirement(fact, req)


def update_final_coverage(result: MultiHopResult, final_facts: list[GraphFact]) -> None:
    """Reconcile trace with the actual evidence sent to generation/checks."""
    final_keys = {stable_fact_key(f) for f in final_facts}
    original = dict(result.trace.get('requirement_status', {}))
    statuses = {}
    for req in result.plan.requirements:
        identity = req.id.casefold()
        kept = [f for f in result.facts_by_requirement.get(identity, [])
                if stable_fact_key(f) in final_keys]
        if not kept:
            statuses[identity] = 'missing'
        elif not (candidate_coverage(kept, req) if result.trace.get('bfs_enabled')
                  else any(verify_fact_supports_requirement(f, req) for f in kept)):
            statuses[identity] = 'unverified'
        else:
            statuses[identity] = 'negative' if original.get(identity) == 'negative' else 'found'
        if req.depends_on and any(statuses.get(d.casefold()) not in {'found', 'negative'}
                                 for d in req.depends_on):
            statuses[identity] = 'blocked_missing_dependency'
    result.trace['retrieved_requirement_status'] = original
    result.trace['requirement_status'] = statuses
    result.trace['coverage_basis'] = 'final_context_topic_facet_candidates_not_entailment'
    result.trace['missing_requirements'] = [r.id for r in result.plan.requirements
        if statuses[r.id.casefold()] in {'missing', 'unverified', 'blocked_missing_dependency'}]


class MultiHopCoordinator:
    """Coordinates requirement-level retrieval, dependency resolution, and bounded expansion."""

    def __init__(
        self,
        search_fn: Callable[..., list[GraphFact]],
        *,
        state_fn: Optional[Callable[[], dict]] = None,
        as_of: Optional[str] = None,
        max_search_calls: int = 4,
        max_expansion_rounds: int = 1,
        per_query_limit: int = 8,
        deadline: Optional[float] = None,
        initial_search_calls: int = 0,
        initial_queries_executed: Optional[list[dict]] = None,
        bfs_enabled: Optional[bool] = None,
        adjacency_fn: Optional[Callable] = None,
        seed_fn: Optional[Callable] = None,
        traversal_limits: Optional[TraversalLimits] = None,
        budget: Optional[RequestBudget] = None,
        clock: Optional[Callable[[], float]] = None,
    ) -> None:
        self.search_fn = search_fn
        from ..config import settings
        self.scope = settings.neo4j_scope
        # Adapt legacy callables once. Catching TypeError around the actual
        # search would repeat a DB operation if its implementation raised it.
        try:
            inspect.signature(search_fn).bind('query', 1, status='approved', as_of='2000-01-01')
            self._accepts_as_of = True
        except (TypeError, ValueError):
            self._accepts_as_of = False
        self.state_fn = state_fn
        self.as_of = as_of or date.today().isoformat()
        self.max_search_calls = max_search_calls
        self.max_expansion_rounds = max_expansion_rounds
        self.per_query_limit = per_query_limit
        self.clock = clock or time.monotonic
        self.deadline = deadline or (self.clock() + 30.0)

        # BFS Traversal support
        if bfs_enabled is not None:
            self.bfs_enabled = bfs_enabled
        elif adjacency_fn is not None:
            self.bfs_enabled = True
        else:
            self.bfs_enabled = False

        self.traversal_limits = traversal_limits or TraversalLimits()
        self.adjacency_fn = adjacency_fn
        self.seed_fn = seed_fn
        if self.bfs_enabled and self.adjacency_fn is None:
            try:
                from .graph_search import GraphSearch
                self.adjacency_fn = GraphSearch.get_entity_adjacency
                self.seed_fn = GraphSearch.get_seed_entities
            except Exception:
                self.adjacency_fn = None
                self.seed_fn = None

        if budget is not None:
            self.budget = budget
        else:
            self.budget = RequestBudget(
                max_search_calls=max_search_calls,
                max_adjacency_calls=self.traversal_limits.max_adjacency_calls,
                max_total_candidates=self.traversal_limits.max_total_candidates,
                max_elapsed_ms=self.traversal_limits.max_elapsed_ms,
                deadline=self.deadline,
                clock=self.clock,
                initial_search_calls=initial_search_calls,
                initial_queries_executed=initial_queries_executed,
            )

        # Per-request search cache: (query_folded, limit, status) -> list[GraphFact]
        self._cache: dict[tuple[str, int, str], list[GraphFact]] = {}
        self._adjacency_cache: dict = {}
        self.search_calls = initial_search_calls
        self.queries_executed: list[dict] = list(initial_queries_executed or [])

    def _execute_search(self, query: str, limit: int, status: str = "approved") -> list[GraphFact]:
        folded = " ".join(query.strip().casefold().split())
        cache_key = (folded, limit, status)
        if cache_key in self._cache:
            return list(self._cache[cache_key])

        if self.search_calls >= self.max_search_calls:
            return []

        if self.clock() >= self.deadline:
            return []

        self.search_calls += 1
        self.budget.search_calls = self.search_calls
        start_t = self.clock()
        if self._accepts_as_of:
            results = self.search_fn(query, limit, status=status, as_of=self.as_of)
        else:
            results = self.search_fn(query, limit, status=status)
        elapsed_ms = round((self.clock() - start_t) * 1000, 2)

        self._cache[cache_key] = list(results)
        query_record = {
            "type": "search",
            "call_index": self.search_calls,
            "query": query,
            "results_count": len(results),
            "elapsed_ms": elapsed_ms,
        }
        self.queries_executed.append(query_record)
        self.budget.queries_executed.append(query_record)
        return list(results)

    def execute(self, plan: RetrievalPlan, status: str = "approved") -> MultiHopResult:
        start_time = time.monotonic()
        registry = CitationRegistry()

        # Check initial graph state for consistency tracking
        initial_state = self.state_fn() if self.state_fn else {}
        if self.state_fn and (not initial_state or not isinstance(initial_state, dict)):
            raise GraphConsistencyError("Initial graph state is unavailable or invalid")
        initial_gen = initial_state.get("generation")
        initial_rev = initial_state.get("revision")
        self.budget.generation = initial_gen
        self.budget.revision = initial_rev

        facts_by_req: dict[str, list[GraphFact]] = {r.id.casefold(): [] for r in plan.requirements}
        req_status: dict[str, str] = {}
        bfs_traces: dict[str, dict] = {}
        expansion_rounds = 0
        stop_reason = "all_requirements_covered"

        # Round 1: Execute initial queries in topological dependency order
        for req in plan.requirements:
            req_id_norm = req.id.casefold()
            if self.clock() >= self.deadline:
                stop_reason = "deadline_reached"
                break
            if self.search_calls >= self.max_search_calls:
                stop_reason = "max_search_calls_reached"
                break

            current_query = req.query
            if req.depends_on:
                dep_clues = []
                dependencies_ready = True
                for dep_id in req.depends_on:
                    dep_id_norm = dep_id.strip().casefold()
                    dependency = next((r for r in plan.requirements if r.id.casefold() == dep_id_norm), None)
                    dep_facts = [f for f in facts_by_req.get(dep_id_norm, [])
                        if dependency is not None and verify_fact_supports_requirement(f, dependency)]
                    if not dep_facts:
                        dependencies_ready = False
                        break
                    for fact in dep_facts:
                        if fact.target_node and fact.target_node not in ("Employee", "Made Tech"):
                            dep_clues.append(fact.target_node)
                        if fact.qualifiers and isinstance(fact.qualifiers, dict):
                            for v in fact.qualifiers.values():
                                if isinstance(v, str) and len(v) < 60 and not v.isdigit():
                                    dep_clues.append(v)
                if not dependencies_ready:
                    continue
                if dep_clues:
                    added = " ".join(dict.fromkeys(dep_clues))[:120]
                    current_query = f"{req.query} {added}".strip()

            facts = self._execute_search(current_query, self.per_query_limit, status=status)
            if self.bfs_enabled:
                facts = [f for f in facts if fact_matches_policy(f, req)]
            facts_by_req[req_id_norm] = list(facts)
            registry.register_all(facts, requirement_id=req_id_norm)

            if self.bfs_enabled and self.adjacency_fn is not None:
                seed_ids = []
                if self.seed_fn:
                    try:
                        s1 = self.seed_fn(req.query, limit=self.traversal_limits.max_seed_entities, as_of=self.as_of)
                        s2 = self.seed_fn(current_query, limit=self.traversal_limits.max_seed_entities, as_of=self.as_of) if current_query != req.query else []
                        seed_ids = list(dict.fromkeys(s1 + s2))[:self.traversal_limits.max_seed_entities]
                    except GraphConsistencyError:
                        raise
                if not seed_ids:
                    candidate_seeds = []
                    for f in facts:
                        if f.source_entity_id and f.source_node not in ("Employee", "Made Tech"):
                            candidate_seeds.append(f.source_entity_id)
                        if f.target_entity_id and f.target_node not in ("Employee", "Made Tech"):
                            candidate_seeds.append(f.target_entity_id)
                    seed_ids = list(dict.fromkeys(candidate_seeds))[:self.traversal_limits.max_seed_entities]

                if seed_ids:
                    bfs_facts, b_trace = traverse_requirement(
                        req,
                        seed_ids,
                        initial_facts=facts,
                        expand_fn=self.adjacency_fn,
                        request_budget=self.budget,
                        limits=self.traversal_limits,
                        as_of=self.as_of,
                        status=status,
                        generation=initial_gen,
                        state_fn=self.state_fn,
                        cache=self._adjacency_cache,
                        scope=self.scope,
                    )
                    bfs_traces[req_id_norm] = b_trace
                    seen_keys = {stable_fact_key(f) for f in facts_by_req[req_id_norm]}
                    for bf in bfs_facts:
                        if stable_fact_key(bf) not in seen_keys:
                            facts_by_req[req_id_norm].append(bf)
                            seen_keys.add(stable_fact_key(bf))
                    registry.register_all(bfs_facts, requirement_id=req_id_norm)
                else:
                    bfs_traces[req_id_norm] = {
                        "requirement_id": req.id,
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

        # Evaluate Round 1 requirement coverage based on verified evidence
        missing_reqs = [
            r.id for r in plan.requirements
            if not (candidate_coverage(facts_by_req.get(r.id.casefold(), []), r) if self.bfs_enabled
                    else any(verify_fact_supports_requirement(f, r) for f in facts_by_req.get(r.id.casefold(), [])))
        ]

        # Round 2: Expansion round (at most 1 expansion round)
        if missing_reqs and expansion_rounds < self.max_expansion_rounds and self.search_calls < self.max_search_calls and self.clock() < self.deadline:
            expansion_rounds += 1
            new_facts_discovered = False

            for req_id in list(missing_reqs):
                if self.search_calls >= self.max_search_calls or self.clock() >= self.deadline:
                    break

                target_req = next((r for r in plan.requirements if r.id.casefold() == req_id.casefold()), None)
                if not target_req:
                    continue
                if any(not any(verify_fact_supports_requirement(f, dep)
                        for f in facts_by_req.get(dep.id.casefold(), []))
                       for dep in plan.requirements if dep.id.casefold() in
                       {d.casefold() for d in target_req.depends_on}):
                    continue

                if self.bfs_enabled and self.adjacency_fn is not None and self.budget.can_call_adjacency():
                    bridge_seeds = []
                    for f in facts_by_req.get(target_req.id.casefold(), []):
                        if f.target_entity_id and f.target_node not in ("Employee", "Made Tech"):
                            bridge_seeds.append(f.target_entity_id)
                        if f.source_entity_id and f.source_node not in ("Employee", "Made Tech"):
                            bridge_seeds.append(f.source_entity_id)
                    bridge_seeds = list(dict.fromkeys(bridge_seeds))[:self.traversal_limits.max_seed_entities]
                    if bridge_seeds:
                        extra_bfs, b_trace2 = traverse_requirement(
                            target_req,
                            bridge_seeds,
                            initial_facts=facts_by_req.get(target_req.id.casefold(), []),
                            expand_fn=self.adjacency_fn,
                            request_budget=self.budget,
                            limits=self.traversal_limits,
                            as_of=self.as_of,
                            status=status,
                            generation=initial_gen,
                            state_fn=self.state_fn,
                            cache=self._adjacency_cache,
                            scope=self.scope,
                        )
                        if extra_bfs:
                            seen_keys = {stable_fact_key(f) for f in facts_by_req[target_req.id.casefold()]}
                            for ef in extra_bfs:
                                if stable_fact_key(ef) not in seen_keys:
                                    facts_by_req[target_req.id.casefold()].append(ef)
                                    seen_keys.add(stable_fact_key(ef))
                                    new_facts_discovered = True
                            registry.register_all(extra_bfs, requirement_id=target_req.id.casefold())
                else:
                    expanded_query = target_req.query

                    extra_facts = self._execute_search(expanded_query, self.per_query_limit, status=status)
                    if extra_facts:
                        if self.bfs_enabled:
                            extra_facts = [f for f in extra_facts if fact_matches_policy(f, target_req)]
                        facts_by_req[target_req.id.casefold()].extend(extra_facts)
                        registry.register_all(extra_facts, requirement_id=target_req.id.casefold())
                        new_facts_discovered = True

            if not new_facts_discovered:
                stop_reason = "no_new_evidence_in_expansion"
            else:
                stop_reason = "expansion_completed"
        elif missing_reqs:
            stop_reason = "budget_or_round_limit_with_missing_requirements"

        # Check graph consistency after retrieval
        if self.state_fn:
            current_state = self.state_fn()
            if not current_state or not isinstance(current_state, dict):
                raise GraphConsistencyError("Graph state became unavailable or invalid during retrieval")
            current_gen = current_state.get("generation")
            if initial_gen is not None and current_gen != initial_gen:
                raise GraphConsistencyError(
                    f"Graph generation changed during retrieval: {initial_gen} -> {current_gen}"
                )

        if self.bfs_enabled:
            # Rebuild from policy-matched sources. Same-policy conditions remain
            # context; service fallbacks screen direct answer facets separately.
            registry = CitationRegistry()
            for req in plan.requirements:
                identity = req.id.casefold()
                # Keep same-policy context (including conditions), even if the
                # lexical facet screen cannot certify it as a direct answer.
                facts_by_req[identity] = [f for f in facts_by_req[identity] if fact_matches_policy(f, req)]
                registry.register_all(facts_by_req[identity], requirement_id=identity)

        # Characterize requirements: found, unverified, missing, negative, blocked_missing_dependency
        for req in plan.requirements:
            norm_id = req.id.casefold()
            r_facts = facts_by_req.get(norm_id, [])
            verified_facts = [f for f in r_facts if verify_fact_supports_requirement(f, req)]

            if req.depends_on and any(
                req_status.get(d.strip().casefold()) in ("missing", "blocked_missing_dependency", "unverified")
                for d in req.depends_on
            ):
                req_status[norm_id] = "blocked_missing_dependency"
            elif not r_facts:
                req_status[norm_id] = "missing"
            elif not (candidate_coverage(r_facts, req) if self.bfs_enabled else verified_facts):
                req_status[norm_id] = "unverified"
            else:
                has_negative = any(
                    f.relation in ("PROHIBITS", "REQUIRES") and
                    any(neg in phrase(f.evidence) for neg in ("khong duoc", "cannot", "not eligible", "prohibited", "chua duoc"))
                    for f in verified_facts
                )
                if has_negative:
                    req_status[norm_id] = "negative"
                else:
                    req_status[norm_id] = "found"

        all_facts = registry.get_registered_facts()
        total_graph_ms = sum(q.get("elapsed_ms", 0.0) for q in self.budget.queries_executed)

        trace = {
            "plan_mode": plan.plan_mode,
            "coverage_basis": "topic_facet_candidates_not_entailment",
            "requirements": [r.to_dict() for r in plan.requirements],
            "requirement_status": req_status,
            "missing_requirements": [
                r.id for r in plan.requirements
                if req_status.get(r.id.casefold()) in ("missing", "unverified", "blocked_missing_dependency")
            ],
            "queries_executed": list(self.budget.queries_executed),
            "search_calls": self.search_calls,
            "adjacency_calls": self.budget.adjacency_calls,
            "expansion_rounds": expansion_rounds,
            "stop_reason": stop_reason,
            "generation": initial_gen,
            "revision": initial_rev,
            "graph_ms": round(total_graph_ms, 2),
            "coordinator_ms": round((self.clock() - start_time) * 1000, 2),
            "evidence_count_by_req": {r.id: len(facts_by_req.get(r.id.casefold(), [])) for r in plan.requirements},
            "bfs_enabled": self.bfs_enabled,
            "depth_definition": "1 business step = 2 physical graph edges (Entity-Fact-Entity)",
            "traversal_trace": bfs_traces,
            "cache_hits": self.budget.cache_hits,
            "cache_misses": self.budget.cache_misses,
        }

        return MultiHopResult(
            plan=plan,
            facts_by_requirement=facts_by_req,
            all_facts=all_facts,
            registry=registry,
            trace=trace,
        )
