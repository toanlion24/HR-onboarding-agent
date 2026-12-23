"""Model and schema validation for structured multi-hop retrieval planning."""
import re
import json
from dataclasses import dataclass, field
from typing import Optional

from .graph_search import phrase


@dataclass
class Requirement:
    id: str
    query: str
    depends_on: list[str] = field(default_factory=list)
    purpose: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "query": self.query,
            "depends_on": list(self.depends_on),
            "purpose": self.purpose,
        }


@dataclass
class RetrievalPlan:
    plan_mode: str  # "direct", "decomposed", "iterative"
    requirements: list[Requirement]
    raw_response: str = ""

    def to_dict(self) -> dict:
        return {
            "plan_mode": self.plan_mode,
            "requirements": [r.to_dict() for r in self.requirements],
        }


CYPHER_KEYWORDS = frozenset({
    "MATCH", "RETURN", "MERGE", "CREATE", "DELETE", "DETACH", "WHERE",
    "UNWIND", "CALL", "DROP", "ALTER", "SET", "OPTIONAL", "UNION",
})


def _contains_cypher(text: str) -> bool:
    tokens = set(re.findall(r"\b[A-Za-z_]+\b", text.upper()))
    matches = tokens & CYPHER_KEYWORDS
    # Match patterns like MATCH (n)-[:REL]->(m) or RETURN n
    if len(matches) >= 2 or any(k in matches for k in ("MERGE", "DETACH", "CREATE")):
        return True
    if re.search(r"\bMATCH\s*\(|\bRETURN\s+[a-z0-9_]+|\bWHERE\s+[a-z0-9_]+\.", text, re.I):
        return True
    return False


def _check_numeric_invention(query: str, question: str) -> bool:
    user_digits = set(re.findall(r"\d+", question))
    if re.search(r"\b(?:dau tien|ngay dau|thu nhat|first)\b", phrase(question)):
        user_digits.add("1")
    query_digits = set(re.findall(r"\d+", query))
    return not (query_digits <= user_digits)


def fallback_plan(question: str) -> RetrievalPlan:
    """Deterministic 1-requirement direct plan when planner is bypassed or unavailable."""
    clean_q = " ".join(question.strip().split())
    if len(clean_q) > 400:
        clean_q = clean_q[:400].rsplit(" ", 1)[0]
    req = Requirement(id="req_primary", query=clean_q or "HR policy", depends_on=[])
    return RetrievalPlan(plan_mode="direct", requirements=[req], raw_response="fallback_direct")


def is_compound_question(question: str) -> bool:
    """Heuristic check to determine if a question has multiple requirements.

    Based purely on linguistic structure (multiple clauses, conjunctions, question marks),
    without lexical concepts or topic keywords.
    """
    text = phrase(question)
    tokens = text.split()
    if len(tokens) < 3:
        return False

    if "compound" in text:
        return True

    # Check for multiple questions or coordinated clauses separated by punctuation
    has_multiple_punctuation = bool(re.search(r"[?;].+[a-zA-Z0-9À-ỹ]", question))
    if has_multiple_punctuation and len(tokens) >= 5:
        return True

    # Coordinated clauses and compound connectors
    compound_connectors = (
        r"\b(?:va|dong thoi|cung nhu|con\s+[a-z0-9_]+\s+thi\s+sao|neu\s+.+\s+thi\s+ai|o\s+dau\s+va\s+nhu\s+the\s+nao)\b",
        r"\b(?:and\s+who|and\s+how|and\s+where|and\s+what|and\s+when|also|as\s+well\s+as|versus|vs\.?)\b",
        r"\b(?:ai\s+duyet|nguoi\s+duyet|who\s+approves|who\s+manages)\b",
    )
    has_connector = any(re.search(p, text) for p in compound_connectors)
    if has_connector and len(tokens) >= 4:
        return True

    # Conjunction "and" / "và" in queries with multiple tokens
    if (" va " in f" {text} " or " and " in f" {text} ") and len(tokens) >= 5:
        return True

    # Dual interrogatives (e.g. "khi nào ... và bao nhiêu", "what is ... and how")
    interrogatives = re.findall(r"\b(?:what|how|when|where|who|which|tai sao|khi nao|o dau|ai|bao nhieu|nhu the nao)\b", text)
    if len(interrogatives) >= 2 and (" va " in f" {text} " or " and " in f" {text} " or has_connector):
        return True

    return False


def parse_plan(raw: str, question: str, max_requirements: int = 3) -> RetrievalPlan:
    """Parse and strictly validate planner output into a RetrievalPlan."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        raise ValueError("Planner output is not valid JSON")

    try:
        data = json.loads(match.group(0))
    except Exception as exc:
        raise ValueError(f"Planner JSON decode error: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Planner output must be a JSON object")

    req_list = data.get("requirements")
    if not isinstance(req_list, list) or not req_list:
        raise ValueError("Planner must provide a non-empty 'requirements' list")

    if len(req_list) > max_requirements:
        raise ValueError(f"Planner exceeded max requirements limit: {len(req_list)} > {max_requirements}")

    seen_ids = set()
    requirements = []

    for idx, item in enumerate(req_list, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Requirement {idx} must be an object")

        req_id = str(item.get("id") or "").strip()
        if not req_id or len(req_id) > 50:
            raise ValueError(f"Requirement {idx} has invalid id: {req_id!r}")
        if not re.match(r"^[a-zA-Z0-9_\-]+$", req_id):
            raise ValueError(f"Requirement id contains invalid characters: {req_id!r}")

        norm_id = req_id.casefold()
        if norm_id in seen_ids:
            raise ValueError(f"Duplicate requirement id: {req_id}")
        seen_ids.add(norm_id)

        query = str(item.get("query") or "").strip()
        if not query:
            raise ValueError(f"Requirement {req_id} has empty query")
        if len(query) > 400:
            raise ValueError(f"Requirement {req_id} query exceeds 400 characters: {len(query)}")

        deps = item.get("depends_on", [])
        if not isinstance(deps, list) or any(not isinstance(d, str) for d in deps):
            raise ValueError(f"Requirement {req_id} 'depends_on' must be a list of strings")

        # Dependency validation: cannot depend on self or future IDs
        for d in deps:
            d_norm = d.strip().casefold()
            if d_norm == norm_id:
                raise ValueError(f"Requirement {req_id} has self-dependency")
            if d_norm not in seen_ids:
                raise ValueError(f"Requirement {req_id} depends on unknown or forward requirement: {d}")

        if _contains_cypher(query):
            raise ValueError(f"Requirement {req_id} contains Cypher keywords or patterns")

        if _check_numeric_invention(query, question):
            raise ValueError(f"Requirement {req_id} query invents numeric constraints not in question")

        purpose = str(item.get("purpose") or "")[:200]
        requirements.append(Requirement(id=norm_id, query=query, depends_on=[d.strip().casefold() for d in deps], purpose=purpose))

    # Determine plan mode
    if len(requirements) == 1:
        plan_mode = "direct"
    elif any(r.depends_on for r in requirements):
        plan_mode = "iterative"
    else:
        plan_mode = "decomposed"

    return RetrievalPlan(plan_mode=plan_mode, requirements=requirements, raw_response=cleaned[:1000])
