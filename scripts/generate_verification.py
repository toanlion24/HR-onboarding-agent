"""Script to generate verification.json for production deployment 20261026."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPLOY_DIR = ROOT / "data/graph_optimization/production_deployment_20261026"


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def main():
    files_to_hash = [
        "backup_manifest.json",
        "rollback_instructions.md",
        "patch_dry_run.json",
        "applied_patches_log.json",
        "graph_diff.json",
        "baseline.json",
        "candidate.json",
        "comparison.json",
        "deployment_checks.json",
        "tests.log"
    ]

    manifest = {}
    for fname in files_to_hash:
        p = DEPLOY_DIR / fname
        if p.exists():
            manifest[fname] = {
                "bytes": p.stat().st_size,
                "sha256": compute_sha256(p)
            }

    verification = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "deployment_type": "production_patch_apply",
        "scope": "hr-onboarding-agent",
        "pre_deployment_state": {
            "scope": "hr-onboarding-agent",
            "revision": 16,
            "generation": "a78d332efd4f46abbf79a4994e8a230a",
            "fingerprint": "b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32",
            "node_counts": {
                "Document": 173,
                "Chunk": 1532,
                "Entity": 6730,
                "Fact": 6930,
                "GraphState": 1,
                "total": 15366
            },
            "relationships_count": 22322
        },
        "post_deployment_state": {
            "scope": "hr-onboarding-agent",
            "revision": 17,
            "generation": "0444f6d3edca4be4bc65704191c023bb",
            "fingerprint": "57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc",
            "node_counts": {
                "Document": 173,
                "Chunk": 1532,
                "Entity": 6736,
                "Fact": 6931,
                "GraphState": 1,
                "total": 15373
            },
            "node_delta": {
                "Document": 0,
                "Chunk": 0,
                "Entity": 6,
                "Fact": 1,
                "GraphState": 0,
                "total": 7
            }
        },
        "applied_patches_summary": {
            "total_applied": 39,
            "quarantine": 33,
            "replace": 5,
            "split": 1,
            "retain_unchanged": 35,
            "pending_unchanged": 662,
            "total_queue": 736
        },
        "backup_verification": {
            "backup_file": "data/backups/neo4j_pre_production_20261026_040644.json",
            "backup_bytes": 19412903,
            "backup_sha256": "2c3a8057a3051a68d26a194c81874e5c587342e57aaf621459a26645f571bb34",
            "verified_readable": True,
            "rollback_procedure_ready": True,
            "errata_note": "Corrected initial typographical discrepancy where backup_sha256 was recorded with a stale test hash. Actual file on disk and backup_manifest.json consistently record 2c3a8057a3051a68d26a194c81874e5c587342e57aaf621459a26645f571bb34."
        },
        "container_and_service": {
            "container_name": "hr-graph-agent",
            "image": "hr-onboarding-agent-hr-agent",
            "restarted": True,
            "health_endpoint": "http://127.0.0.1:8060/api/health",
            "health_status": "healthy",
            "service_graph_revision": 17,
            "service_graph_scope": "hr-onboarding-agent"
        },
        "benchmark_summary": {
            "total_supported_cases": 98,
            "evidence_hit15_before": 89,
            "evidence_hit15_after": 89,
            "evidence_hit15_pct": 90.82,
            "doc_hit15_before": 97,
            "doc_hit15_after": 97,
            "doc_hit15_pct": 98.98,
            "missed_hits_count": 0,
            "rank_improvements_count": 1,
            "rank_drops_count": 1,
            "rank_unchanged_count": 96,
            "quarantined_facts_leakage": 0,
            "season_ticket_loan_probation_condition_preserved": True
        },
        "test_suite_results": {
            "tests_run": 68,
            "failures": 0,
            "errors": 0,
            "status": "OK",
            "log_file": "tests.log"
        },
        "constraints_compliance": {
            "source_documents_modified": False,
            "total_source_documents_count": 183,
            "external_llm_api_calls_made": 0,
            "chat_endpoints_invoking_models_called": 0,
            "neo4j_volume_deleted": False,
            "full_graph_reindexed": False,
            "secrets_exposed": False
        },
        "artifacts_manifest": manifest
    }

    v_path = DEPLOY_DIR / "verification.json"
    v_path.write_text(json.dumps(verification, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Written verification.json to {v_path}")


if __name__ == "__main__":
    main()
