import json
import hashlib
from pathlib import Path

ROOT = Path(".")
CASES_PATH = ROOT / "data/graph_optimization/multihop_20261027/benchmark_cases.json"
DOCS_DIR = ROOT / "data/documents"

cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))

output_lines = [f"Loaded {len(cases)} cases."]

for c in cases:
    cid = c["id"]
    q = c["question"]
    cat = c.get("category")
    beh = c.get("expected_behavior")
    refs = c.get("reference_docs", [])
    claims = c.get("expected_claims", [])
    
    missing_refs = [r for r in refs if not (DOCS_DIR / r).is_file()]
    output_lines.append(f"\n[{cid}] category={cat} behavior={beh}")
    output_lines.append(f"  Q: {q}")
    output_lines.append(f"  Refs: {refs} (missing: {missing_refs})")
    output_lines.append(f"  Claims: {claims}")

(ROOT / "scratch/audit_output.txt").write_text("\n".join(output_lines), encoding="utf-8")
print("Done.")
