import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scratch.snapshot_graph_search import SnapshotGraphSearch
from app.rag.evidence_selection import build_multihop_context
from app.rag.graph_traversal import (
    TraversalLimits,
    RequestBudget,
    is_valid_bridge_entity,
    check_heuristic_coverage,
)
from app.rag.citation_registry import CitationRegistry, stable_fact_key
from app.rag.retrieval_plan import RetrievalPlan, Requirement
from app.rag.graph_search import concepts, phrase, FOLDED_STOP

snapshot = SnapshotGraphSearch(Path("data/backups/neo4j_pre_production_20261026_040644.json"))
cases = json.loads(Path("data/graph_optimization/bfs_20261102_234500/cases_frozen.json").read_text(encoding="utf-8"))

def is_relevant_candidate_fact(fact, req):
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

    # Token overlap on meaningful words
    req_words = {w for w in q_folded.split() if w not in FOLDED_STOP and len(w) > 2}
    ev_words = set(ev_folded.split()) | set(nodes_folded.split())
    if req_words & ev_words:
        return True

    # Facet checks
    if any(w in q_folded for w in ("approve", "approver", "duyet", "approval", "signs off")):
        if any(w in ev_folded or w in rel_folded for w in ("approve", "approver", "signs off", "managed_by", "submits_to", "duyet")):
            return True

    if any(w in q_folded for w in ("limit", "amount", "budget", "han muc", "toi da", "bao nhieu", "how many", "how much", "rate", "phi")):
        if any(w in ev_folded or w in rel_folded for w in ("has_limit", "has_amount", "limit", "budget", "net salary", "allowance", "£", "$", "eur", "%")):
            return True

    if any(w in q_folded for w in ("duration", "how long", "notice", "bao lau", "bao truoc", "thoi gian", "ky han")):
        if any(w in ev_folded or w in rel_folded for w in ("has_duration", "notice", "days", "weeks", "months", "years", "hours")):
            return True

    if any(w in q_folded for w in ("condition", "probation", "dieu kien", "thu viec", "prerequisite", "eligible")):
        if any(w in ev_folded or w in rel_folded for w in ("has_condition", "requires", "probation", "completed", "eligible", "applies_to")):
            return True

    return False

def improved_traverse_requirement(
    requirement,
    seed_ids,
    initial_facts,
    expand_fn,
    request_budget,
    limits,
):
    if not seed_ids:
        return [], {"depth_reached": 0, "stop_reason": "no_seed", "paths": []}

    # Early exit if initial search already covers the requirement!
    if initial_facts and check_heuristic_coverage(initial_facts, requirement):
        return [], {"depth_reached": 0, "stop_reason": "heuristic_candidate_coverage", "paths": []}

    visited_entities = set()
    seen_facts = {stable_fact_key(f) for f in (initial_facts or [])}
    accepted_facts = []
    fact_paths = {}

    current_frontier = list(seed_ids[:limits.max_seed_entities])
    depth_reached = 0
    stop_reason = "frontier_exhausted"

    for depth in range(1, limits.max_business_depth + 1):
        if not current_frontier:
            stop_reason = "frontier_exhausted"
            break
        depth_reached = depth
        next_bridges = {}

        # Balanced call cap per depth
        remaining_depths = limits.max_business_depth - depth + 1
        remaining_calls = limits.max_adjacency_calls - request_budget.adjacency_calls
        layer_call_cap = max(1, remaining_calls // remaining_depths)
        frontier_batch = current_frontier[:layer_call_cap]

        for ent_id in frontier_batch:
            if ent_id in visited_entities:
                continue
            visited_entities.add(ent_id)

            if not request_budget.can_call_adjacency():
                if request_budget.clock() >= request_budget.deadline:
                    stop_reason = "deadline"
                elif request_budget.candidates_count >= request_budget.max_total_candidates:
                    stop_reason = "candidate_budget"
                else:
                    stop_reason = "query_budget"
                break

            time_rem = request_budget.deadline - request_budget.clock()
            if time_rem <= 0.010:
                stop_reason = "deadline"
                break

            q_start = request_budget.clock()
            edges, truncated = expand_fn(ent_id, limits.max_candidates_per_entity, "approved", "2026-11-02")
            q_el = (request_budget.clock() - q_start) * 1000.0
            request_budget.record_adjacency_call(ent_id, len(edges), q_el, truncated)

            for item in edges:
                fact = item["fact"]
                direction = item.get("direction", "forward")
                other_id = item.get("other_entity_id", "")
                other_name = item.get("other_entity_name", "")
                other_kind = item.get("other_entity_kind", "")
                k = stable_fact_key(fact)

                # Record path
                path_info = {
                    "depth": depth,
                    "from_entity": ent_id,
                    "direction": direction,
                    "relation": fact.relation,
                    "to_entity": other_id,
                    "fact_key": k[:16],
                }
                fact_paths.setdefault(k, []).append(path_info)

                # Relevance filtering to prevent noise pollution
                if is_relevant_candidate_fact(fact, requirement):
                    if k not in seen_facts:
                        seen_facts.add(k)
                        if request_budget.candidates_count < request_budget.max_total_candidates:
                            accepted_facts.append(fact)
                            request_budget.candidates_count += 1

                # Collect and score bridge entities
                if depth < limits.max_business_depth and other_id and other_id not in visited_entities:
                    if is_valid_bridge_entity(other_id, other_name, other_kind):
                        b_score = 1.0
                        req_p = phrase(requirement.query)
                        name_p = phrase(other_name)
                        if set(name_p.split()) & set(req_p.split()):
                            b_score += 3.0
                        if any(w in req_p for w in ("approve", "duyet")) and fact.relation.upper() in ("MANAGED_BY", "SUBMITS_TO", "REQUIRES"):
                            b_score += 4.0
                        if any(w in req_p for w in ("condition", "probation", "dieu kien")) and fact.relation.upper() in ("REQUIRES", "HAS_CONDITION"):
                            b_score += 3.0
                        if other_id not in next_bridges or b_score > next_bridges[other_id]["score"]:
                            next_bridges[other_id] = {"id": other_id, "score": b_score}

        # Check coverage
        all_current = (initial_facts or []) + accepted_facts
        if check_heuristic_coverage(all_current, requirement):
            stop_reason = "heuristic_candidate_coverage"
            break

        if depth >= limits.max_business_depth:
            stop_reason = "max_depth"
            break

        ranked = sorted(next_bridges.values(), key=lambda x: -x["score"])
        current_frontier = [b["id"] for b in ranked[:limits.max_frontier_entities]]
        if not current_frontier:
            stop_reason = "frontier_exhausted"
            break

    return accepted_facts, {
        "depth_reached": depth_reached,
        "stop_reason": stop_reason,
        "paths": [p for ps in fact_paths.values() for p in ps[:2]],
    }

print("Running simulation on 60 cases...")
base_recalls = []
cand_recalls = []
base_noises = []
cand_noises = []
base_chain_recalls = []
cand_chain_recalls = []
depth_2_count = 0
total_adj_calls = 0

limits = TraversalLimits(max_business_depth=2, max_adjacency_calls=4)

for idx, case in enumerate(cases, 1):
    q = case["question"]
    p_dict = case["frozen_plan"]
    exp_ev = case.get("expected_evidence_groups", [])
    ref_docs = set(case.get("reference_docs", []))
    reqs = [Requirement(r["id"], r["query"], r.get("depends_on", [])) for r in p_dict["requirements"]]

    # Baseline: initial search only
    base_facts_by_req = {}
    base_reg = CitationRegistry()
    for r in reqs:
        f = snapshot.search(r.query, limit=8)
        base_facts_by_req[r.id.casefold()] = f
        base_reg.register_all(f, requirement_id=r.id.casefold())

    b_ctx, _, b_final = build_multihop_context(base_facts_by_req, reqs, base_reg, max_chars=20000)
    b_matched = sum(1 for e in exp_ev if e in b_ctx)
    b_rec = (b_matched / len(exp_ev)) if exp_ev else 1.0
    base_recalls.append(b_rec)
    if case["category"] == "two_step_chain":
        base_chain_recalls.append(b_rec)
    b_rel = [f for f in b_final if f.source_doc in ref_docs]
    b_noise = 1.0 - (len(b_rel) / len(b_final)) if b_final else 0.0
    base_noises.append(b_noise)

    # Candidate: BFS with improvements
    cand_facts_by_req = {}
    cand_reg = CitationRegistry()
    cand_budget = RequestBudget(max_adjacency_calls=4)
    case_max_depth = 0

    for r in reqs:
        init_facts = snapshot.search(r.query, limit=8)
        cand_facts_by_req[r.id.casefold()] = list(init_facts)
        cand_reg.register_all(init_facts, requirement_id=r.id.casefold())
        seeds = snapshot.get_seed_entities(r.query, limit=limits.max_seed_entities)

        bfs_f, b_trace = improved_traverse_requirement(
            r,
            seeds,
            init_facts,
            snapshot.get_entity_adjacency,
            cand_budget,
            limits,
        )
        if b_trace["depth_reached"] > case_max_depth:
            case_max_depth = b_trace["depth_reached"]

        if bfs_f:
            seen_k = {stable_fact_key(f) for f in cand_facts_by_req[r.id.casefold()]}
            for bf in bfs_f:
                if stable_fact_key(bf) not in seen_k:
                    cand_facts_by_req[r.id.casefold()].append(bf)
                    seen_k.add(stable_fact_key(bf))
            cand_reg.register_all(bfs_f, requirement_id=r.id.casefold())

    total_adj_calls += cand_budget.adjacency_calls
    if case_max_depth >= 2:
        depth_2_count += 1

    c_ctx, _, c_final = build_multihop_context(cand_facts_by_req, reqs, cand_reg, max_chars=20000)
    c_matched = sum(1 for e in exp_ev if e in c_ctx)
    c_rec = (c_matched / len(exp_ev)) if exp_ev else 1.0
    cand_recalls.append(c_rec)
    if case["category"] == "two_step_chain":
        cand_chain_recalls.append(c_rec)
    c_rel = [f for f in c_final if f.source_doc in ref_docs]
    c_noise = 1.0 - (len(c_rel) / len(c_final)) if c_final else 0.0
    cand_noises.append(c_noise)

print("\n--- SIMULATION RESULTS ---")
print(f"Base Chain Recall: {statistics.mean(base_chain_recalls)*100:.1f}%")
print(f"Cand Chain Recall: {statistics.mean(cand_chain_recalls)*100:.1f}%")
print(f"Chain Recall Delta: +{(statistics.mean(cand_chain_recalls) - statistics.mean(base_chain_recalls))*100:.2f} pp")
print(f"Base Noise Rate: {statistics.mean(base_noises)*100:.2f}%")
print(f"Cand Noise Rate: {statistics.mean(cand_noises)*100:.2f}%")
print(f"Noise Rate Delta: +{(statistics.mean(cand_noises) - statistics.mean(base_noises))*100:.2f} pp")
print(f"Depth >= 2 cases: {depth_2_count}")
print(f"Total Adjacency Calls: {total_adj_calls}")
