import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scratch.snapshot_graph_search import SnapshotGraphSearch
from app.rag.retrieval_plan import RetrievalPlan, Requirement
from app.rag.models import GraphFact
from app.rag.graph_traversal import (
    TraversalLimits,
    RequestBudget,
    is_valid_bridge_entity,
    check_heuristic_coverage,
)
from app.rag.citation_registry import stable_fact_key
from app.rag.graph_search import concepts, phrase, FOLDED_STOP

snapshot = SnapshotGraphSearch(Path("data/backups/neo4j_pre_production_20261026_040644.json"))
cases = json.loads(Path("data/graph_optimization/bfs_20261102_234500/cases_frozen.json").read_text(encoding="utf-8"))
chain_cases = [c for c in cases if c["category"] == "two_step_chain"]

def is_relevant_candidate_fact(fact: GraphFact, req: Requirement) -> bool:
    if not fact.evidence or not fact.evidence.strip():
        return False
    q_folded = phrase(req.query)
    ev_folded = phrase(fact.evidence)
    rel_folded = phrase(fact.relation)
    nodes_folded = phrase(f"{fact.source_node} {fact.target_node}")

    # Concept overlap
    req_c = concepts(req.query)
    fact_c = concepts(f"{fact.evidence} {fact.source_node} {fact.target_node}")
    common = {c for c in (req_c & fact_c) if c not in FOLDED_STOP and len(c) > 2}
    if common:
        return True

    # Token overlap
    req_words = {w for w in q_folded.split() if w not in FOLDED_STOP and len(w) > 2}
    ev_words = set(ev_folded.split()) | set(nodes_folded.split())
    if req_words & ev_words:
        return True

    # Facet: approval
    if any(w in q_folded for w in ("approve", "approver", "duyet")):
        if any(w in ev_folded or w in rel_folded for w in ("approve", "approver", "signs off", "managed_by", "submits_to", "duyet")):
            return True

    # Facet: limit/amount
    if any(w in q_folded for w in ("limit", "amount", "budget", "han muc", "toi da", "bao nhieu")):
        if any(w in ev_folded or w in rel_folded for w in ("has_limit", "has_amount", "limit", "budget", "net salary", "£", "$")):
            return True

    # Facet: duration/notice
    if any(w in q_folded for w in ("duration", "how long", "notice", "bao lau", "bao truoc")):
        if any(w in ev_folded or w in rel_folded for w in ("has_duration", "notice", "days", "weeks", "months", "years")):
            return True

    # Facet: condition/probation
    if any(w in q_folded for w in ("condition", "probation", "dieu kien", "thu viec")):
        if any(w in ev_folded or w in rel_folded for w in ("has_condition", "requires", "probation", "completed")):
            return True

    return False


def test_traverse(req, seed_ids, expand_fn, budget, limits):
    visited_entities = set()
    seen_facts = set()
    accepted_facts = []
    current_frontier = list(seed_ids[:limits.max_seed_entities])
    depth_reached = 0
    stop_reason = "frontier_exhausted"

    for depth in range(1, limits.max_business_depth + 1):
        if not current_frontier:
            stop_reason = "frontier_exhausted"
            break
        depth_reached = depth
        next_bridges = {}

        # Budget per layer: allocate remaining calls evenly across remaining depths
        remaining_depths = limits.max_business_depth - depth + 1
        remaining_calls = limits.max_adjacency_calls - budget.adjacency_calls
        layer_call_cap = max(1, remaining_calls // remaining_depths)
        frontier_batch = current_frontier[:layer_call_cap]

        for ent_id in frontier_batch:
            if ent_id in visited_entities:
                continue
            visited_entities.add(ent_id)
            if not budget.can_call_adjacency():
                stop_reason = "query_budget"
                break

            edges, truncated = expand_fn(ent_id, limits.max_candidates_per_entity, "approved", "2026-11-02")
            budget.record_adjacency_call(ent_id, len(edges), 1.0, truncated)

            for item in edges:
                fact = item["fact"]
                other_id = item.get("other_entity_id", "")
                other_name = item.get("other_entity_name", "")
                other_kind = item.get("other_entity_kind", "")
                key = stable_fact_key(fact)

                # Filter candidate facts for relevance to suppress noise
                if is_relevant_candidate_fact(fact, req):
                    if key not in seen_facts:
                        seen_facts.add(key)
                        accepted_facts.append(fact)
                        budget.candidates_count += 1

                # Collect bridge entities for next depth
                if depth < limits.max_business_depth and other_id and other_id not in visited_entities:
                    if is_valid_bridge_entity(other_id, other_name, other_kind):
                        # Score bridge relevance
                        b_score = 1.0
                        req_p = phrase(req.query)
                        name_p = phrase(other_name)
                        if set(name_p.split()) & set(req_p.split()):
                            b_score += 3.0
                        if any(w in req_p for w in ("approve", "duyet")) and fact.relation.upper() in ("MANAGED_BY", "SUBMITS_TO", "REQUIRES"):
                            b_score += 4.0
                        if any(w in req_p for w in ("condition", "probation", "dieu kien")) and fact.relation.upper() in ("REQUIRES", "HAS_CONDITION"):
                            b_score += 3.0
                        if other_id not in next_bridges or b_score > next_bridges[other_id]["score"]:
                            next_bridges[other_id] = {"id": other_id, "score": b_score}

        # Check early heuristic coverage
        if check_heuristic_coverage(accepted_facts, req):
            stop_reason = "heuristic_candidate_coverage"
            break

        if depth >= limits.max_business_depth:
            stop_reason = "max_depth"
            break

        # Prepare frontier for next depth
        ranked = sorted(next_bridges.values(), key=lambda x: -x["score"])
        current_frontier = [b["id"] for b in ranked[:limits.max_frontier_entities]]
        if not current_frontier:
            stop_reason = "frontier_exhausted"
            break

    return accepted_facts, depth_reached, stop_reason, budget.adjacency_calls


for c in chain_cases:
    req = Requirement(c["frozen_plan"]["requirements"][0]["id"], c["frozen_plan"]["requirements"][0]["query"])
    seeds = snapshot.get_seed_entities(req.query, limit=8)
    b = RequestBudget(max_adjacency_calls=4)
    lim = TraversalLimits(max_business_depth=2, max_adjacency_calls=4)
    facts, d_reached, s_reason, adj_calls = test_traverse(req, seeds, snapshot.get_entity_adjacency, b, lim)
    print(f"Case {c['id']}: depth={d_reached}, stop={s_reason}, facts={len(facts)}, adj={adj_calls}")
