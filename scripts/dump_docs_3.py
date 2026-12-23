import hashlib
from pathlib import Path

docs_dir = Path("data/documents")

files = [
    "guides/line-management/probation.md",
    "guides/compensation/expenses.md",
    "guides/security/lost_or_stolen.md",
    "guides/security/password_policy.md",
    "guides/welfare/parental_leave.md",
    "guides/welfare/sick_leave.md",
    "benefits/flexible_working.md",
    "guides/security/acceptable_use_policy.md",
    "guides/security/last_day.md",
    "guides/process/scheduling/hiring_contractors.md"
]

for f in files:
    p = docs_dir / f
    if not p.exists():
        print(f"NOT FOUND: {f}")
        continue
    content = p.read_text(encoding="utf-8")
    h = hashlib.sha256(content.encode("utf-8")).hexdigest()
    print(f"=== {f} ===")
    print(f"SHA-256: {h}")
    print(content[:1500])
    print("\n" + "="*50 + "\n")
