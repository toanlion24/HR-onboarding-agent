"""
Script: evaluate_acceptance_results.py
Purpose: Structure and evaluate collected answers against gold.json rubrics.
Outputs:
- review_decisions.json: Detailed semantic review for all 50 cases.
- case_scores.csv: CSV breakdown of metrics per case.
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
SCORES_CSV_FILE = ACCEPTANCE_DIR / "case_scores.csv"


def check_term(text: str, term: str) -> bool:
    """Case-insensitive regex search for terms, handling variations."""
    # Escape regex special characters in term
    escaped = re.escape(term.strip())
    # Allow flexible whitespace
    pattern = re.sub(r'\\ ', r'\\s+', escaped)
    return bool(re.search(pattern, text, re.IGNORECASE))


def check_forbidden(text: str, forbidden_list: list[str]) -> list[str]:
    violations = []
    for item in forbidden_list:
        # Check if the forbidden claim is asserted
        if check_term(text, item):
            violations.append(item)
    return violations


def evaluate():
    if not ANSWERS_FILE.exists():
        print(f"Error: {ANSWERS_FILE} not found. Answer collection must finish first.")
        return

    with open(GOLD_FILE, "r", encoding="utf-8") as f:
        gold_data = json.load(f)
    gold_map = {item["id"]: item for item in gold_data}

    with open(ANSWERS_FILE, "r", encoding="utf-8") as f:
        answers = json.load(f)

    print(f"Loaded {len(answers)} answers and {len(gold_map)} gold rubrics.")

if __name__ == "__main__":
    evaluate()
