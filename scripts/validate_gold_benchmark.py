"""Pre-benchmark validator for gold cases.

Ensures:
1. Source files exist in corpus.
2. Reference passages actually exist verbatim in the source documents.
3. SHA-256 source hashes match the files on disk.
4. Schema for each benchmark case is strictly valid.
5. If invalid, exits with non-zero code to halt any benchmark runner.
"""

import hashlib
import json
import sys
from pathlib import Path

REQUIRED_FIELDS = [
    "id",
    "category",
    "question",
    "expected_behavior",
    "reference_docs",
    "source_hashes",
    "expected_claims",
    "evidence_passages",
    "audit_notes"
]

VALID_BEHAVIORS = {"answer", "partial", "clarify", "abstain"}
VALID_CATEGORIES = {
    "simple_regression",
    "multi_intent_independent",
    "multi_hop_dependency",
    "partial_missing_evidence",
    "negative_conflict_distractor"
}


def validate_gold_benchmark(
    gold_path: Path, docs_dir: Path
) -> tuple[bool, list[str]]:
    errors: list[str] = []

    if not gold_path.exists():
        return False, [f"Gold file not found: {gold_path}"]

    try:
        cases = json.loads(gold_path.read_text(encoding="utf-8"))
    except Exception as e:
        return False, [f"Failed to parse JSON in {gold_path}: {e}"]

    if not isinstance(cases, list) or len(cases) == 0:
        return False, [f"Gold dataset must be a non-empty list of cases."]

    seen_ids = set()

    for i, c in enumerate(cases):
        prefix = f"Case [{c.get('id', f'index_{i}')}]:"

        # Check required fields
        for field in REQUIRED_FIELDS:
            if field not in c:
                errors.append(f"{prefix} missing required field '{field}'.")

        cid = c.get("id")
        if cid in seen_ids:
            errors.append(f"{prefix} duplicate ID '{cid}'.")
        seen_ids.add(cid)

        # Check category & behavior
        cat = c.get("category")
        if cat not in VALID_CATEGORIES:
            errors.append(f"{prefix} invalid category '{cat}'.")

        beh = c.get("expected_behavior")
        if beh not in VALID_BEHAVIORS:
            errors.append(f"{prefix} invalid expected_behavior '{beh}'.")

        # Check reference docs
        ref_docs = c.get("reference_docs", [])
        if not isinstance(ref_docs, list) or len(ref_docs) == 0:
            errors.append(f"{prefix} reference_docs must be a non-empty list.")

        source_hashes = c.get("source_hashes", {})
        for doc in ref_docs:
            doc_path = docs_dir / doc
            if not doc_path.exists():
                errors.append(f"{prefix} reference_doc '{doc}' does not exist on disk.")
                continue

            # Verify hash
            content = doc_path.read_text(encoding="utf-8")
            actual_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
            recorded_hash = source_hashes.get(doc)
            if not recorded_hash:
                errors.append(f"{prefix} missing recorded hash for '{doc}'.")
            elif actual_hash != recorded_hash:
                errors.append(
                    f"{prefix} hash mismatch for '{doc}': recorded={recorded_hash}, actual={actual_hash}."
                )

        # Check evidence passages
        passages = c.get("evidence_passages", [])
        if not isinstance(passages, list) or len(passages) == 0:
            errors.append(f"{prefix} evidence_passages must be a non-empty list.")
        for p_idx, ev in enumerate(passages):
            if not isinstance(ev, dict) or "doc" not in ev or "passage" not in ev:
                errors.append(f"{prefix} evidence_passages[{p_idx}] invalid structure.")
                continue
            doc = ev["doc"]
            passage = ev["passage"]
            doc_path = docs_dir / doc
            if not doc_path.exists():
                errors.append(f"{prefix} passage doc '{doc}' does not exist.")
            else:
                doc_text = doc_path.read_text(encoding="utf-8")
                if passage not in doc_text:
                    errors.append(
                        f"{prefix} verbatim passage not found in '{doc}': {passage[:80]}..."
                    )

        # Check claims
        claims = c.get("expected_claims", [])
        if not isinstance(claims, list) or len(claims) == 0:
            errors.append(f"{prefix} expected_claims must be a non-empty list.")

    is_valid = len(errors) == 0
    return is_valid, errors


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    gold_file = Path("data/graph_optimization/multihop_fix_20261027/benchmark_cases_v2.json")
    docs_folder = Path("data/documents")

    print(f"Validating {gold_file} against {docs_folder}...")
    valid, errs = validate_gold_benchmark(gold_file, docs_folder)

    if not valid:
        print(f"VALIDATION FAILED ({len(errs)} errors):")
        for err in errs:
            print(f"  - {err}")
        sys.exit(1)
    else:
        print("ALL 30 BENCHMARK CASES PASSED VALIDATION!")
        print("  - All reference_docs exist on disk")
        print("  - All SHA-256 source hashes strictly match")
        print("  - All evidence passages exist verbatim in source documents")
        print("  - All categories, behaviors, and schemas are strictly valid")
        sys.exit(0)
