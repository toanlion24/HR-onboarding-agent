import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

from openai import OpenAI

from ..config import settings
from .models import GraphFact
from .prompts import EXTRACTION_PROMPT
from .graph_schema import ENTITY_TYPES, RELATIONS, entity, relation, normalized, stable_id
from .evidence import source_span
from .ontology import semantic_errors


class GraphExtractionError(ValueError):
    """Extraction failed; preserve the published graph."""


class GraphRetriever:
    @staticmethod
    def extract(llm_client, chunks, source_doc, metadata, chunk_offset=0, validation_feedback=""):
        facts = []
        document_id = stable_id(source_doc)
        for index, chunk in enumerate(chunks, start=1 + chunk_offset):
            chunk_id = stable_id(document_id, metadata["version"], str(index), chunk.content)
            lines = [line.strip() for line in chunk.content.splitlines()
                     if line.strip() and not line.lstrip().startswith("#")]
            if not lines or all(re.fullmatch(r"[-*+]\s+\[[^\]]+\]\([^)]+\)", line) for line in lines):
                continue
            raw = ""
            try:
                from .llm_options import generation_options
                options = generation_options(settings.llm_base_url,settings.llm_model,0,settings.llm_reasoning_effort)
                source_lines = chunk.content.splitlines(keepends=True)
                system_prompt = EXTRACTION_PROMPT
                content = f"Document: {source_doc}; chunk {index}\n{chunk.content}"
                if (urlsplit(settings.llm_base_url).hostname == "generativelanguage.googleapis.com"
                        and settings.llm_model.startswith("gemini-2.5-flash")):
                    options["reasoning_effort"] = "none"
                    options["response_format"] = {"type": "json_schema", "json_schema": {
                        "name": "hr_facts", "schema": {"type": "array", "items": {
                            "type": "object", "properties": {
                                "source": {"type": "string"},
                                "source_label": {"type": "string", "enum": sorted(ENTITY_TYPES)},
                                "target": {"type": "string"},
                                "target_label": {"type": "string", "enum": sorted(ENTITY_TYPES)},
                                "relation": {"type": "string", "enum": sorted(RELATIONS)},
                                "evidence_start_line": {"type": "integer", "minimum": 1, "maximum": len(source_lines)},
                                "evidence_end_line": {"type": "integer", "minimum": 1, "maximum": len(source_lines)},
                                "qualifiers": {"type": "object", "additionalProperties": {"type": "string"}}},
                            "required": ["source", "source_label", "target", "target_label", "relation",
                                         "evidence_start_line", "evidence_end_line", "qualifiers"]}}}}
                    system_prompt += "\nReturn inclusive evidence_start_line/evidence_end_line instead of retyping evidence."
                    content = f"Document: {source_doc}; chunk {index}\n" + "".join(
                        f"{i}: {line}" for i, line in enumerate(source_lines, 1))
                if validation_feedback:
                    system_prompt += "\nCorrect the previous validation error:\n" + validation_feedback
                response = llm_client.chat.completions.create(
                    model=settings.llm_model,
                    messages=[{"role": "system", "content": system_prompt},
                              {"role": "user", "content": content}],
                    **options)
                raw = response.choices[0].message.content or ""
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
                triples = json.loads(cleaned)
                if not isinstance(triples, list):
                    raise ValueError("Expected a JSON array")
                seen = set()
                for triple in triples:
                    if not isinstance(triple, dict):
                        raise ValueError("Each fact must be an object")
                    if "evidence_start_line" in triple or "evidence_end_line" in triple:
                        start, end = triple.get("evidence_start_line"), triple.get("evidence_end_line")
                        if (type(start) is not int or type(end) is not int
                                or not 1 <= start <= end <= len(source_lines)):
                            raise ValueError(f"Evidence line range {start!r}..{end!r} is invalid; allowed range is 1..{len(source_lines)} inclusive")
                        triple["evidence"] = "".join(source_lines[start - 1:end]).strip()
                    for key in ("source", "source_label", "target", "target_label", "relation", "evidence"):
                        if not isinstance(triple.get(key), str) or not triple[key].strip():
                            raise ValueError(f"Fact requires a nonempty string: {key}")
                    src = entity(triple["source"], triple["source_label"], scope=chunk_id)
                    tgt = entity(triple["target"], triple["target_label"], scope=chunk_id)
                    rel = relation(triple["relation"])
                    evidence = source_span(chunk.content, triple["evidence"].strip())
                    errors = semantic_errors(src, rel, tgt, evidence)
                    if errors:
                        raise ValueError('Ontology violation: ' + ', '.join(errors))
                    qualifiers = triple.get("qualifiers", {})
                    if not isinstance(qualifiers, dict) or any(
                            not isinstance(k, str) or not isinstance(v, str) for k, v in qualifiers.items()):
                        raise ValueError("qualifiers must map strings to strings")
                    invalid = {k: v for k, v in qualifiers.items()
                               if " ".join(v.split()) not in " ".join(evidence.split())}
                    if invalid:
                        logging.getLogger(__name__).warning(
                            "Nonverbatim qualifiers removed; source passage retained: document=%s chunk=%s keys=%s",
                            source_doc, index, sorted(invalid))
                        qualifiers = {k: v for k, v in qualifiers.items() if k not in invalid}
                        qualifiers["source_passage"] = evidence
                    key = (src["id"], rel, tgt["id"], evidence, json.dumps(qualifiers, sort_keys=True))
                    if key in seen:
                        continue
                    seen.add(key)
                    facts.append(dict(source=src, target=tgt, relation=rel, source_doc=source_doc,
                                      document_id=document_id, chunk_id=chunk_id, chunk_index=index,
                                      citation=chunk.citation, evidence=evidence, qualifiers=qualifiers, metadata=metadata))
            except Exception as exc:
                logging.getLogger(__name__).exception("Graph extraction failed: document=%s chunk=%s", source_doc, index)
                error = GraphExtractionError(f"Graph extraction failed for {source_doc}, chunk {index}: {exc}")
                error.raw_response = raw
                raise error from exc
        return facts

    @staticmethod
    def search_graph(query: str, limit: int = 15, status: str = "approved", as_of: str | None = None) -> list[GraphFact]:
        from .graph_search import GraphSearch
        if as_of is not None:
            return GraphSearch.search(query, limit, status, as_of=as_of)
        return GraphSearch.search(query, limit, status)

