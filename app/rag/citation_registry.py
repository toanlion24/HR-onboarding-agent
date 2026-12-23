"""Unified citation registry and stable fact deduplication."""
import json
from dataclasses import replace
from typing import Optional

from .graph_schema import stable_id
from .models import GraphFact


def stable_fact_key(fact: GraphFact) -> str:
    """Deterministic, composite identity for a GraphFact.

    Deduplication strictly preserves document and version boundaries.
    Never merges across different source documents, versions, or non-verbatim variants.
    """
    qualifiers_str = (
        json.dumps(fact.qualifiers, sort_keys=True, ensure_ascii=False)
        if isinstance(fact.qualifiers, dict)
        else str(fact.qualifiers or "")
    )
    return stable_id(
        fact.source_doc or "",
        fact.version or "",
        fact.chunk_id or "",
        fact.source_entity_id or fact.source_node or "",
        fact.relation or "",
        fact.target_entity_id or fact.target_node or "",
        fact.evidence or "",
        qualifiers_str,
    )


class CitationRegistry:
    """Manages fact identity across requirements and issues final unified citations."""

    def __init__(self) -> None:
        # key -> (GraphFact, set of requirement_ids)
        self._entries: dict[str, tuple[GraphFact, set[str]]] = {}
        self._final_facts: list[GraphFact] = []
        self._final_id_to_fact: dict[int, GraphFact] = {}
        self._final_id_to_key: dict[int, str] = {}

    def register(self, fact: GraphFact, requirement_id: str = "") -> str:
        key = stable_fact_key(fact)
        if key not in self._entries:
            self._entries[key] = (fact, set())
        if requirement_id:
            self._entries[key][1].add(requirement_id)
        return key

    def register_all(self, facts: list[GraphFact], requirement_id: str = "") -> list[str]:
        return [self.register(f, requirement_id) for f in facts]

    def requirements_for(self, fact: GraphFact) -> set[str]:
        key = stable_fact_key(fact)
        entry = self._entries.get(key)
        return set(entry[1]) if entry else set()

    def get_registered_facts(self) -> list[GraphFact]:
        return [entry[0] for entry in self._entries.values()]

    def finalize_citations(self, selected_facts: list[GraphFact]) -> list[GraphFact]:
        """Issue citations [1], [2], ... strictly for facts admitted into the final context.

        Omitted or unselected candidate facts do NOT receive citations.
        """
        self._final_facts = []
        self._final_id_to_fact = {}
        self._final_id_to_key = {}

        seen_keys = set()
        unique_selected = []
        for f in selected_facts:
            key = stable_fact_key(f)
            if key not in seen_keys:
                seen_keys.add(key)
                unique_selected.append(f)

        for index, fact in enumerate(unique_selected, 1):
            key = stable_fact_key(fact)
            citation_label = f"[{index}]"
            updated = replace(fact, citation=citation_label)
            self._final_facts.append(updated)
            self._final_id_to_fact[index] = updated
            self._final_id_to_key[index] = key

        return list(self._final_facts)

    @property
    def final_facts(self) -> list[GraphFact]:
        return list(self._final_facts)

    def is_valid_citation(self, citation_id: int) -> bool:
        return citation_id in self._final_id_to_fact

    def valid_citation_ids(self) -> set[int]:
        return set(self._final_id_to_fact.keys())

    def get_fact_by_citation(self, citation_id: int) -> Optional[GraphFact]:
        return self._final_id_to_fact.get(citation_id)

    def to_sources(self) -> list[dict]:
        """Generate response sources list reflecting finalized citations."""
        sources = []
        for f in self._final_facts:
            sources.append({
                "source": f.source_doc,
                "title": f.fact,
                "file_type": "graph",
                "citation": f.citation,
                "chunk_index": f.chunk_index,
                "language": f.language,
                "country": f.country,
                "policy_type": f.policy_type,
                "legal_review_status": f.legal_review_status,
                "rule_basis": f.rule_basis,
                "organization": f.organization,
                "evidence_kind": f.evidence_kind,
                "review_status": f.review_status,
                "document_id": f.document_id,
                "chunk_id": f.chunk_id,
                "department": f.department,
                "version": f.version,
                "status": f.status,
                "score": round(f.score, 4),
                "fact": f.fact,
                "evidence": f.evidence,
                "chunk_context": f.chunk_context,
                "qualifiers": f.qualifiers,
                "requirements": sorted(self.requirements_for(f)),
            })
        return sources

    def trace_info(self) -> dict:
        return {
            "registered_unique_facts": len(self._entries),
            "final_cited_facts": len(self._final_facts),
            "valid_citation_ids": sorted(self.valid_citation_ids()),
            "requirement_coverage": {
                req: sum(1 for _, reqs in self._entries.values() if req in reqs)
                for req in {r for _, reqs in self._entries.values() for r in reqs}
            },
        }
