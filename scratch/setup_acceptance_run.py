import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/graph_optimization/acceptance_after_context_fix_20261026_1416'
OUT.mkdir(parents=True, exist_ok=True)

# 1. Create deployed code snapshot
snapshot_dir = OUT / 'deployed_code_snapshot'
snapshot_dir.mkdir(parents=True, exist_ok=True)

files_to_snapshot = [
    'app/rag/answer_checks.py',
    'app/rag/evidence_selection.py',
    'app/rag/service.py',
    'tests/test_evidence_selection.py',
]

file_hashes = {}
for rel_path in files_to_snapshot:
    src = ROOT / rel_path
    dest = snapshot_dir / src.name
    shutil.copy2(src, dest)
    content = src.read_bytes()
    file_hashes[rel_path] = hashlib.sha256(content).hexdigest()

# 2. Write deployment_checks.json
deployment_checks = {
    "timestamp": "2026-10-26T07:18:00Z",
    "pre_restart": {
        "container_id": "1ae3143e140f85b8da2cdc8826a64dad0fed61395bb452e3c9e7c7d093d86e01",
        "container_name": "/hr-graph-agent",
        "image_id": "sha256:6d1d73bbbbee5179c3015bef3016f3191d0c640a48cf38f5b0b548c7d7efc410",
        "started_at": "2026-10-26T06:27:51.776520654Z",
        "git_commit": "e10d07d3b6e2d993963a86b6ab87340e54df9d74",
        "test_suite_before": {
            "total": 132,
            "passed": 86,
            "skipped": 46,
            "failed": 0,
            "duration_seconds": 28.373,
            "status": "OK"
        },
        "modified_files": file_hashes
    },
    "rollback_strategy": {
        "status": "Documented and ready",
        "method": "Pre-fix code hashes are tracked in data/graph_optimization/acceptance_rerun_20261026_codex/frozen_manifest.json (answer_checks.py: cc856d7d15ba68cbaf14a72233a20a1d82aef46ebc9278254f06a512308f1f9f, service.py: bd0dcf65d5e903849ac72a7a47a279714f572a2a51806eef46bbc99510347815). Rollback requires deleting app/rag/evidence_selection.py, reverting answer_checks.py and service.py to pre-fix hashes from git/codex baseline, and restarting hr-agent via docker compose."
    },
    "restart_action": {
        "command": "docker compose restart hr-agent",
        "executed_at": "2026-10-26T07:16:10Z"
    },
    "post_restart": {
        "container_id": "1ae3143e140f85b8da2cdc8826a64dad0fed61395bb452e3c9e7c7d093d86e01",
        "started_at": "2026-10-26T07:16:12.15107695Z",
        "health_check": {
            "status": "healthy",
            "retrieval_strategy": "graph",
            "graph_store": "neo4j",
            "neo4j_role": "primary",
            "graph_scope": "hr-onboarding-agent",
            "graph_revision": 17,
            "model": "gemini-3.5-flash-lite",
            "fallback_model": "openai/gpt-oss-120b",
            "search_engine": "graph-neo4j-ranked-v4"
        },
        "startup_log": "INFO: Application startup complete. Uvicorn running on http://0.0.0.0:8060",
        "container_code_parity": {
            "verified": True,
            "method": "docker exec python sha256 comparison against host",
            "parity": "100%"
        }
    }
}

(OUT / 'deployment_checks.json').write_text(
    json.dumps(deployment_checks, indent=2, ensure_ascii=False),
    encoding='utf-8'
)
print(f"Snapshot and deployment_checks.json written to {OUT}")
