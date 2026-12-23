"""Script to freeze manifest for final acceptance test."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.rag.neo4j_store import Neo4jStore

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data/graph_optimization/acceptance_test_20261026"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def compute_dir_hash(dir_path: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(dir_path.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(dir_path)).encode("utf-8"))
            h.update(file_sha256(p).encode("utf-8"))
    return h.hexdigest()


def main():
    state = Neo4jStore.state()
    fp = Neo4jStore.fingerprint()

    code_files = [
        "app/main.py",
        "app/config.py",
        "app/rag/service.py",
        "app/rag/graph_search.py",
        "app/rag/neo4j_store.py",
        "app/rag/llm_gateway.py",
        "app/rag/answer_checks.py",
        "app/rag/prompts.py",
        "app/rag/ontology.py",
    ]

    code_hashes = {f: file_sha256(ROOT / f) for f in code_files if (ROOT / f).exists()}

    q_path = OUT_DIR / "questions.json"
    g_path = OUT_DIR / "gold.json"

    manifest = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "purpose": "Final Answer Acceptance Testing (Freeze Manifest)",
        "graph_state": {
            "scope": state.get("scope"),
            "revision": state.get("revision"),
            "generation": state.get("generation"),
            "fingerprint": fp,
            "ready": state.get("ready"),
            "updated_at": state.get("updated_at")
        },
        "model_and_runtime_config": {
            "model": settings.llm_model,
            "fallback_model": settings.llm_fallback_model,
            "base_url": settings.llm_base_url,
            "llm_request_timeout": settings.llm_request_timeout,
            "llm_total_timeout": settings.llm_total_timeout,
            "llm_queue_timeout": settings.llm_queue_timeout,
            "llm_max_retries": settings.llm_max_retries,
            "llm_max_concurrency": settings.llm_max_concurrency,
            "search_engine": "graph-neo4j-ranked-v4",
            "has_api_key": bool(settings.api_key)
        },
        "dataset_hashes": {
            "questions_file": "questions.json",
            "questions_sha256": file_sha256(q_path),
            "questions_count": 50,
            "gold_file": "gold.json",
            "gold_sha256": file_sha256(g_path),
            "gold_cases_count": 50,
            "source_documents_tree_sha256": compute_dir_hash(ROOT / "data/documents")
        },
        "code_hashes": code_hashes,
        "acceptance_criteria_pinned": {
            "total_cases": 50,
            "min_pass_threshold": 45,
            "min_pass_pct": 90.0,
            "min_special_cases_correct": 9,  # out of 10 unsupported + underspecified
            "max_unresolved_critical_errors": 0,
            "allow_auto_pass": False,
            "allow_partial_as_pass": False
        }
    }

    manifest_path = OUT_DIR / "frozen_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Written frozen manifest to {manifest_path}")


if __name__ == "__main__":
    main()
