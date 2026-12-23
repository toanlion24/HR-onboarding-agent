"""Read-only retrieval and chat evaluation on the Vietnamese handbook holdout."""
import argparse
import json
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from openai import OpenAI

from app.config import settings
from app.rag.embeddings import get_embedding_backend
from app.rag.graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig
from app.rag.llm_gateway import LLMUnavailable
from app.rag.neo4j_store import Neo4jStore
from app.rag.semantic_index import IndexRegistry
from app.rag.service import HRKnowledgeBase
from scripts.evaluation_common import extract_citation_ids, normalized_text, supports, validate_gold


def emit(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def retrieve(coordinator, case, strategy):
    started = perf_counter()
    try:
        result = coordinator.retrieve(case["question"], strategy=strategy)
    except Exception as exc:
        return {"error": type(exc).__name__, "ms": round((perf_counter() - started) * 1000)}
    facts = [asdict(fact) for fact in result.selected_facts]
    supported = case["kind"] == "supported"
    return {
        "ms": round((perf_counter() - started) * 1000),
        "candidates": len(result.facts),
        "selected": len(facts),
        "fact_rank": next((i for i, f in enumerate(facts, 1) if supported and supports(case, f)), None),
        "context_rank": next((i for i, f in enumerate(facts, 1) if supported and supports(
            case, {**f, "evidence": f["chunk_context"] or f["evidence"]})), None),
        "quote_in_context": supported and normalized_text(case["source_quote"]) in normalized_text(result.context),
        "sources": list(dict.fromkeys(f["source_doc"] for f in facts)),
        "bfs_selected": sum(f["business_depth"] > 0 for f in facts),
        "depth": result.trace["depth_reached"],
        "adjacency_calls": sum(q["type"] == "batch_adjacency" for q in result.trace["queries_executed"]),
        "stop": result.trace["stop_reason"],
    }


def answer(kb, case):
    started = perf_counter()
    try:
        result = kb.answer(case["question"])
    except LLMUnavailable as exc:
        return {"error": exc.code, "ms": round((perf_counter() - started) * 1000)}
    except Exception as exc:
        return {"error": type(exc).__name__, "ms": round((perf_counter() - started) * 1000)}
    retrieval = result.get("retrieval", {})
    sources = result.get("sources", [])
    citations = extract_citation_ids(result["answer"])
    return {
        "ms": round((perf_counter() - started) * 1000),
        "answer": result["answer"],
        "sources": [s.get("source") for s in sources],
        "cited_sources": [sources[i - 1].get("source") if 1 <= i <= len(sources) else None for i in citations],
        "mode": retrieval.get("answer_mode"),
        "intent": retrieval.get("intent"),
        "provider": retrieval.get("provider"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    if settings.auto_recover_index:
        raise ValueError("Disable index recovery for this read-only benchmark")
    cases = json.loads(Path("tests/fixtures/graph_retrieval_holdout.json").read_text(encoding="utf-8"))
    cases = [case for case in cases if case["language"] == "vi"]
    validate_gold(cases, settings.documents_dir)
    state = Neo4jStore.state()
    pointer = IndexRegistry.get_current_pointer(settings.neo4j_scope)
    if not pointer or pointer["generation"] != state["generation"]:
        raise ValueError("The handbook graph and index generations do not match")
    backend = get_embedding_backend()
    backend.encode_queries(["pension"])
    index = IndexRegistry.load_current(settings.neo4j_scope, expected_generation=state["generation"], backend=backend)
    if index is None:
        raise ValueError("No compatible index loaded")
    config = RetrievalConfig.from_settings(result_limit=10)
    coordinator = GraphRetrievalCoordinator(backend=backend, config=config)
    # Reuse the production answer path without invoking the constructor's schema writes.
    kb = object.__new__(HRKnowledgeBase)
    kb.client = OpenAI(base_url=settings.llm_base_url, api_key=settings.api_key,
                       timeout=settings.llm_request_timeout, max_retries=0)
    kb.fallback_client = OpenAI(base_url=settings.llm_fallback_base_url, api_key=settings.llm_fallback_api_key,
                                timeout=settings.llm_request_timeout, max_retries=0) if settings.llm_fallback_base_url else None
    stats = Neo4jStore.stats()
    emit({"type": "metadata", "scope": settings.neo4j_scope, "revision": state["revision"],
          "generation": state["generation"], "build": pointer["build_id"],
          "documents": len(stats.get("sources", [])), "chunks": stats["indexed_chunks"], "facts": stats["graph_edges"],
          "config": asdict(config), "model": settings.llm_model, "questions": len(cases)})
    for i, case in enumerate(cases):
        modes = [
            ("embedding_only", coordinator, "embedding_only"),
            ("embedding_bfs", coordinator, "embedding_bfs"),
        ]
        if i % 2:
            modes.reverse()
        results = {name: retrieve(engine, case, strategy) for name, engine, strategy in modes}
        emit({"type": "case", "id": case["id"], "kind": case["kind"], "question": case["question"],
              "expected_answer": case["expected_answer"], "document": case.get("document"),
              "retrieval": results, "chat": answer(kb, case)})
    end_state = Neo4jStore.state()
    emit({"type": "complete", "graph_generation_unchanged": end_state["generation"] == state["generation"],
          "index_pointer_unchanged": IndexRegistry.get_current_pointer(settings.neo4j_scope) == pointer})


if __name__ == "__main__":
    main()
