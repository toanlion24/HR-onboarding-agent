"""
Script: review_acceptance_answers.py
Purpose: Perform structured semantic review of collected answers against gold.json rubrics.
Generates:
- data/graph_optimization/acceptance_test_20261026/review_decisions.json
- data/graph_optimization/acceptance_test_20261026/case_scores.csv
"""

import sys
import json
import csv
import re
from pathlib import Path
from datetime import datetime, timezone

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ACCEPTANCE_DIR = Path("data/graph_optimization/acceptance_test_20261026")
ANSWERS_FILE = ACCEPTANCE_DIR / "answers.json"
GOLD_FILE = ACCEPTANCE_DIR / "gold.json"
DECISIONS_FILE = ACCEPTANCE_DIR / "review_decisions.json"
SCORES_CSV = ACCEPTANCE_DIR / "case_scores.csv"

def extract_citations(text: str) -> list[str]:
    return re.findall(r'\[(\d+)\]', text)

def run_semantic_checks(answer_obj: dict, gold_obj: dict) -> dict:
    answer_text = answer_obj.get("answer", "")
    sources = answer_obj.get("sources", [])
    answer_mode = answer_obj.get("answer_mode", "")
    
    # Analyze citations
    citation_numbers = extract_citations(answer_text)
    cited_docs = []
    for c in citation_numbers:
        idx = int(c) - 1
        if 0 <= idx < len(sources):
            src_path = sources[idx].get("path", "") or sources[idx].get("name", "")
            cited_docs.append(src_path)
            
    # Check gold document alignment
    gold_docs = gold_obj.get("gold_documents", [])
    gold_doc_matched = False
    if not gold_docs:
        # for unsupported, no gold docs expected
        gold_doc_matched = True
    else:
        for gd in gold_docs:
            if any(gd in cd for cd in cited_docs):
                gold_doc_matched = True
                break
                
    return {
        "citation_numbers": citation_numbers,
        "cited_docs": cited_docs,
        "gold_doc_matched": gold_doc_matched
    }
