"""Post-deployment verification and comparison script for production patches.

Performs:
1. Comparison between baseline.json and candidate.json -> comparison.json
2. App health & revision verification via HTTP API
3. Quarantined facts exclusion check: ensures quarantined facts are not retrieved
4. Repaired facts check: ensures repaired facts have new endpoints
5. Split condition check: ensures Season Ticket Loan probation condition is preserved
6. Writes deployment_checks.json
"""
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.rag.answer_checks import grounded_excerpt
from app.rag.graph_search import GraphSearch
from app.rag.neo4j_store import Neo4jStore
from app.rag.service import HRKnowledgeBase
from scripts.run_isolated_experiment import compare_benchmarks

ROOT = Path(__file__).resolve().parents[1]
DEPLOY_DIR = ROOT / "data/graph_optimization/production_deployment_20261026"
BASELINE_PATH = DEPLOY_DIR / "baseline.json"
CANDIDATE_PATH = DEPLOY_DIR / "candidate.json"
COMPARISON_PATH = DEPLOY_DIR / "comparison.json"
CHECKS_PATH = DEPLOY_DIR / "deployment_checks.json"


def check_app_health() -> dict:
    url = "http://127.0.0.1:8060/api/health"
    req = urllib.request.Request(url, headers={"User-Agent": "post-deployment-check/1.0"})
    with urllib.request.urlopen(req, timeout=5) as response:
        status_code = response.getcode()
        body = json.loads(response.read().decode("utf-8"))
    return {
        "status_code": status_code,
        "body": body,
        "is_healthy": body.get("status") == "healthy",
        "scope_matches": body.get("graph_scope") == "hr-onboarding-agent",
        "revision": body.get("graph_revision"),
        "revision_is_17": body.get("graph_revision") == 17
    }


def check_quarantined_facts_exclusion() -> dict:
    applied_log = json.loads((DEPLOY_DIR / "applied_patches_log.json").read_text(encoding="utf-8"))
    q_facts = [p for p in applied_log["patches"] if p["action"] == "quarantine"]
    q_ids = [p["fact_id"] for p in q_facts]

    # Verify directly in Neo4j that all 33 facts have review_status = 'quarantined'
    status_counts = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:'hr-onboarding-agent'})
        WHERE f.fact_id IN $ids
        RETURN f.review_status AS status, count(f) AS count''', ids=q_ids).data())

    # Check that none of the 33 quarantined facts can be retrieved via Cypher CANDIDATES query
    leaked_in_cypher = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:'hr-onboarding-agent'})
        WHERE f.fact_id IN $ids AND coalesce(f.review_status,'') <> 'quarantined'
        RETURN count(f) AS count''', ids=q_ids).single()["count"])

    # Search queries and ensure no hit ever has review_status == 'quarantined'
    GraphSearch.clear()
    queries_to_test = [
        "What are the responsibilities of a Mid Designer?",
        "Principal Product Manager duties",
        "Senior Content Designer responsibilities",
        "User Researcher roles",
    ]

    leaked = []
    for q in queries_to_test:
        hits = GraphSearch.search(q, limit=15)
        for h in hits:
            if getattr(h, "review_status", "") == "quarantined":
                leaked.append({"query": q, "reason": "returned fact with review_status=quarantined", "fact": h.fact})

    return {
        "total_quarantined_expected": len(q_ids),
        "neo4j_quarantine_status": status_counts,
        "all_33_quarantined_in_db": len(status_counts) == 1 and status_counts[0]["status"] == "quarantined" and status_counts[0]["count"] == 33,
        "leaked_in_cypher_count": leaked_in_cypher,
        "queries_tested": queries_to_test,
        "leaked_count": len(leaked),
        "quarantine_effective": len(leaked) == 0 and leaked_in_cypher == 0,
        "leaked_details": leaked
    }


def check_repaired_and_split_facts() -> dict:
    applied_log = json.loads((DEPLOY_DIR / "applied_patches_log.json").read_text(encoding="utf-8"))
    rep_facts = [p for p in applied_log["patches"] if p["action"] == "replace"]
    split_facts = [p for p in applied_log["patches"] if p["action"] == "split"]

    # Verify repaired facts in Neo4j
    rep_ids = [p["fact_id"] for p in rep_facts]
    repaired_rows = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:'hr-onboarding-agent'})
        WHERE f.fact_id IN $ids
        RETURN f.fact_id AS fid, f.relation AS rel, f.source_node AS src, f.target_node AS tgt, f.review_status AS status''',
        ids=rep_ids).data())

    all_repaired_ok = (len(repaired_rows) == 5 and all(r["status"] == "repaired" for r in repaired_rows))

    # Verify split fact in Neo4j
    split_id = split_facts[0]["fact_id"]
    split_rows = Neo4jStore.read(lambda tx: tx.run('''MATCH (f:HRGraphV2:Fact {scope:'hr-onboarding-agent'})
        WHERE f.fact_id = $fid OR f.review_status = 'split_condition'
        RETURN f.fact_id AS fid, f.relation AS rel, f.source_node AS src, f.target_node AS tgt, f.review_status AS status, f.qualifiers AS qualifiers''',
        fid=split_id).data())

    has_split_primary = any(r["status"] == "split_primary" for r in split_rows)
    has_split_condition = any(r["status"] == "split_condition" for r in split_rows)

    return {
        "repaired_facts_count": len(repaired_rows),
        "all_repaired_ok": all_repaired_ok,
        "repaired_details": repaired_rows,
        "split_facts_found": len(split_rows),
        "has_split_primary": has_split_primary,
        "has_split_condition": has_split_condition,
        "split_ok": has_split_primary and has_split_condition,
        "split_details": split_rows
    }


def check_season_ticket_loan_condition() -> dict:
    GraphSearch.clear()
    kb = HRKnowledgeBase()
    target_benefit_doc = "benefits/season_ticket_loan.md"
    target_condition_phrase = "completion of the probation period"

    queries = [
        {"id": "q1_vietnamese_generic_who", "question": "Ai được vay vé đi lại?", "target_benefit_specified": True, "is_ambiguous": False},
        {"id": "q2_vietnamese_specific_conditions", "question": "Điều kiện để được vay tiền mua vé mùa (Season Ticket Loan) là gì?", "target_benefit_specified": True, "is_ambiguous": False},
        {"id": "q3_english_who_eligible", "question": "Who is eligible for a Season Ticket Loan?", "target_benefit_specified": True, "is_ambiguous": False},
        {"id": "q4_english_probation_link", "question": "Can I get a season ticket loan during probation?", "target_benefit_specified": True, "is_ambiguous": False},
        {"id": "q5_vietnamese_ambiguous_loan", "question": "Công ty có cho nhân viên vay tiền không?", "target_benefit_specified": False, "is_ambiguous": True},
    ]

    results = []
    for item in queries:
        q = item["question"]
        facts = GraphSearch.search(q, limit=15)
        stl_facts = [f for f in facts if f.source_doc == target_benefit_doc]
        context = kb._graph_context(facts)
        excerpt = grounded_excerpt(facts, q)

        target_retrieved = len(stl_facts) > 0
        evidence_has_cond = any(target_condition_phrase in f.evidence.lower() for f in stl_facts)
        qualifiers_has_cond = any(target_condition_phrase in str(f.qualifiers).lower() for f in stl_facts)
        chunk_context_has_cond = any(f.chunk_context and target_condition_phrase in f.chunk_context.lower() for f in stl_facts)

        doc_blocks = [b for b in context.split("\n\n") if f"File: {target_benefit_doc}" in b]
        target_doc_context_has_cond = any(target_condition_phrase in b.lower() for b in doc_blocks)
        excerpt_has_cond = (target_condition_phrase in excerpt.lower())

        if item["is_ambiguous"]:
            cond_preserved = None
            status = "unverified_ambiguous_query"
        elif target_retrieved:
            cond_preserved = (
                (evidence_has_cond or qualifiers_has_cond or chunk_context_has_cond) and
                target_doc_context_has_cond
            )
            status = "condition_preserved" if cond_preserved else "condition_missing"
        else:
            cond_preserved = False
            status = "benefit_not_retrieved"

        results.append({
            "id": item["id"],
            "question": q,
            "target_benefit_specified": item["target_benefit_specified"],
            "is_ambiguous": item["is_ambiguous"],
            "season_ticket_in_top15": target_retrieved,
            "condition_preserved": cond_preserved,
            "condition_status": status,
            "provenance_condition_in_evidence": evidence_has_cond,
            "provenance_condition_in_qualifiers": qualifiers_has_cond,
            "provenance_condition_in_chunk_context": chunk_context_has_cond,
            "provenance_condition_in_graph_context": target_doc_context_has_cond,
            "condition_in_grounded_excerpt": excerpt_has_cond
        })

    all_specific_preserved = all(r["condition_preserved"] for r in results if not r["is_ambiguous"])
    return {
        "all_specific_conditions_preserved": all_specific_preserved,
        "query_results": results
    }


def main():
    print("Generating comparison.json...")
    base_data = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    cand_data = json.loads(CANDIDATE_PATH.read_text(encoding="utf-8"))
    comparison = compare_benchmarks(base_data, cand_data)
    COMPARISON_PATH.write_text(json.dumps(comparison, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Written comparison to {COMPARISON_PATH}")

    print("Running post-deployment verification checks...")
    health = check_app_health()
    quarantine = check_quarantined_facts_exclusion()
    stl_condition = check_season_ticket_loan_condition()
    repaired_split = check_repaired_and_split_facts()

    checks = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "graph_scope": "hr-onboarding-agent",
        "app_health": health,
        "quarantined_facts_check": quarantine,
        "repaired_and_split_check": repaired_split,
        "season_ticket_loan_condition_check": stl_condition,
        "all_checks_passed": (
            health["is_healthy"] and
            health["revision_is_17"] and
            quarantine["quarantine_effective"] and
            repaired_split["all_repaired_ok"] and
            repaired_split["split_ok"] and
            stl_condition["all_specific_conditions_preserved"]
        )
    }

    CHECKS_PATH.write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Written deployment checks to {CHECKS_PATH}")
    print(f"All checks passed: {checks['all_checks_passed']}")


if __name__ == "__main__":
    main()
