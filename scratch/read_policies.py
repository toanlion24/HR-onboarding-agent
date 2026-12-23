import json
from pathlib import Path

ROOT = Path(".")
DOCS_DIR = ROOT / "data/documents"

def read(rel):
    p = DOCS_DIR / rel
    if not p.is_file():
        return f"[FILE NOT FOUND: {rel}]"
    return p.read_text(encoding="utf-8", errors="replace")

files = [
    "benefits/taking_holiday.md",
    "guides/line-management/probation.md",
    "guides/office/officehandbook.md",
    "guides/welfare/sick_leave.md",
    "benefits/pension_scheme.md",
    "benefits/help_to_buy_tech.md",
    "guides/welfare/parental_leave.md",
    "benefits/flexible_working.md",
    "guides/compensation/expenses.md",
    "guides/security/lost_or_stolen.md",
    "guides/security/password_policy.md",
    "guides/security/acceptable_use_policy.md",
    "guides/learning/README.md",
    "guides/office/clear_desk_clear_screen.md",
    "benefits/work_ready.md",
    "benefits/cycle_to_work_scheme.md",
    "benefits/season_ticket_loan.md",
]

lines = []
for f in files:
    content = read(f)
    lines.append(f"=== {f} ===")
    lines.append(content)
    lines.append("\n" + "="*50 + "\n")

(ROOT / "scratch/read_policies.txt").write_text("\n".join(lines), encoding="utf-8")
print("Done writing scratch/read_policies.txt")
