import hashlib
import json
from pathlib import Path

ROOT = Path(".")
DOCS_DIR = ROOT / "data/documents"

def file_hash(rel_path):
    p = DOCS_DIR / rel_path
    if not p.is_file():
        return None
    return hashlib.sha256(p.read_bytes()).hexdigest()

files_to_check = [
    "benefits/taking_holiday.md",
    "guides/line-management/probation.md",
    "guides/office/officehandbook.md",
    "guides/welfare/sick_leave.md",
    "guides/office/clear_desk_clear_screen.md",
    "benefits/work_ready.md",
    "benefits/pension_scheme.md",
    "benefits/cycle_to_work_scheme.md",
    "benefits/season_ticket_loan.md",
    "benefits/help_to_buy_tech.md",
    "guides/compensation/expenses.md",
    "guides/welfare/parental_leave.md",
    "benefits/flexible_working.md",
    "guides/security/lost_or_stolen.md",
    "guides/security/password_policy.md",
    "guides/security/acceptable_use_policy.md",
    "guides/policy/anti_corruption_and_bribery_policy.md",
    "guides/learning/README.md",
]

info = {}
for f in files_to_check:
    h = file_hash(f)
    p = DOCS_DIR / f
    content = p.read_text(encoding="utf-8") if p.is_file() else ""
    info[f] = {
        "exists": h is not None,
        "sha256": h,
        "length": len(content),
        "preview": content[:400]
    }

print(json.dumps({f: {"exists": v["exists"], "sha256": v["sha256"]} for f, v in info.items()}, indent=2))
