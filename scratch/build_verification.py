import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN_DIR = ROOT / 'data/graph_optimization/acceptance_after_context_fix_20261026_1416'

def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

artifacts = {}
for p in sorted(RUN_DIR.rglob('*')):
    if p.is_file() and p.name != 'verification.json':
        rel = str(p.relative_to(RUN_DIR)).replace('\\', '/')
        artifacts[rel] = sha256_file(p)

verification = {
    "run_directory": "data/graph_optimization/acceptance_after_context_fix_20261026_1416",
    "timestamp": "2026-10-26T14:27:00Z",
    "artifacts_count": len(artifacts),
    "artifacts_sha256": artifacts
}

(RUN_DIR / 'verification.json').write_text(
    json.dumps(verification, indent=2, ensure_ascii=False), encoding='utf-8'
)
print(f"Generated verification.json with {len(artifacts)} files")
