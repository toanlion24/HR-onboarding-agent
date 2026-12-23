"""Read-only review probes: mocked graph and temporary index; no model/API calls."""
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import settings
from app.rag.graph_search import GraphSearch
from app.rag.semantic_linking import SemanticCandidate, HYDRATE_FACTS
from scripts.benchmark_semantic_graph_entry import check_evidence_coverage
from scripts.build_semantic_graph_index import export_graph_records


def probe_candidate(kind, *, ambiguous=False):
    tx = MagicMock()
    tx.run.return_value.single.return_value = {"generation": "g", "ready": True}
    row = dict(id=100, source_node="Commuter benefit", relation="HAS_LIMIT",
               target_node="one month", source_entity_id="e1", target_entity_id="e2",
               source_doc="benefits/commuter.md", evidence="Commuter benefit covers transport.",
               chunk_id="c1", chunk_context="", status="approved")
    wrapper = {"row": row, "source_metadata": "{}", "target_metadata": "{}", "chunk_context": ""}
    tx.run.return_value.__iter__.side_effect = lambda: iter([wrapper])
    tx.run.return_value.data.return_value = [wrapper]
    doc = dict(source=row["source_doc"], aliases=[], title="Commuter", version="1", status="approved", effective_from="")
    # Two approved versions must make this source ambiguous.
    docs = [doc, dict(doc, version="2")] if kind == "fact" else [doc]
    cand = SemanticCandidate(kind, "e1" if kind == "entity" else "100", .9,
                             settings.neo4j_scope, "g", "hash", {})
    with patch.object(settings, "semantic_entry_enabled", True), \
         patch.object(GraphSearch, "_get_catalog", return_value=([], docs)), \
         patch("app.rag.semantic_index.IndexRegistry.load_current", return_value=object()), \
         patch("app.rag.embeddings.get_embedding_backend", return_value=object()), \
         patch("app.rag.semantic_linking.get_semantic_candidates", return_value=([cand], {"is_ambiguous": ambiguous})):
        result = GraphSearch._search(tx, "zxqv unsharedquery", 5, "approved")
    hydration = [c.kwargs for c in tx.run.call_args_list if c.args and c.args[0] == HYDRATE_FACTS]
    return {"returned_count": len(result), "hydration_ambiguous": [c["ambiguous"] for c in hydration]}


def main():
    out = {}
    out["entity_semantic_hit_zero_lexical_overlap"] = probe_candidate("entity")
    out["fact_version_and_ambiguity_guards"] = probe_candidate("fact", ambiguous=True)
    # Model name/revision differences are not consulted by candidate lookup.
    from app.rag.semantic_linking import get_semantic_candidates
    index = MagicMock()
    index.manifest.model_name = "OLD_MODEL"
    index.manifest.model_revision = "OLD_REVISION"
    index.search_entities.return_value = []
    index.search_facts.return_value = []
    backend = MagicMock()
    backend.model_name = "NEW_MODEL"
    backend.revision = "NEW_REVISION"
    backend.encode_queries.return_value = [[1.0, 0.0]]
    get_semantic_candidates("question", index, backend)
    out["incompatible_encoder_not_rejected"] = backend.encode_queries.called and index.search_facts.called
    # Evidence checker accepts unrelated source words scattered across facts.
    facts = [MagicMock(evidence="A chair is blue.", chunk_context=""),
             MagicMock(evidence="A desk is red.", chunk_context="")]
    out["scattered_words_evidence_credit"] = check_evidence_coverage(facts, ["blue desk"])[0]
    # Export accepts an arbitrary scope but does not pass it to the query wrapper.
    replies = [[{"ready": True, "generation": "g", "revision": 17}], [], [], []]
    with patch("scripts.build_semantic_graph_index.Neo4jStore.query", side_effect=replies) as query:
        export_graph_records("DIFFERENT_SCOPE", "2026-11-03")
        out["explicit_scope_forwarded_to_export_queries"] = any("scope" in c.kwargs for c in query.call_args_list)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
