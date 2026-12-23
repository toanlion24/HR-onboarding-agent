import os
import sys
from pathlib import Path
import json

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.rag.models import GraphFact
from app.rag.answer_checks import _excerpt, passage_terms, terms, phrase

a = json.load(open("data/graph_optimization/acceptance_test_20261026/answers.json", encoding="utf-8"))[28]
print("Case:", a["case_id"])
print("Question:", a["question"])
facts = [GraphFact(**f) for f in a["retrieval"]["graph_facts"]]
q_terms = terms(a["question"])
print("Q Terms:", q_terms)

for i, f in enumerate(facts[:5], 1):
    for p in f.chunk_context.split("\n\n"):
        p = p.strip()
        if not p or p.startswith(("#", ">", "<a ")): continue
        tokens = passage_terms(p)
        overlap = q_terms & tokens
        score = len(overlap) + 2 * sum(t.startswith("@") for t in overlap)
        if "3 months" in p or "2 weeks" in p or "notice guidance" in p:
            print(f"[{i}] SCORE: {score} | OVERLAP: {overlap} | TEXT: {p[:80]}")
