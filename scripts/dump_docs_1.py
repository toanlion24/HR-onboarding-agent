import hashlib
from pathlib import Path

docs_dir = Path("data/documents")

def dump_file(rel_path):
    p = docs_dir / rel_path
    if not p.exists():
        print(f"NOT FOUND: {rel_path}")
        return
    content = p.read_text(encoding="utf-8")
    h = hashlib.sha256(content.encode("utf-8")).hexdigest()
    print(f"=== {rel_path} ===")
    print(f"SHA-256: {h}")
    print(content)
    print("\n" + "="*50 + "\n")

dump_file("benefits/taking_holiday.md")
dump_file("benefits/work_ready.md")
dump_file("benefits/season_ticket_loan.md")
dump_file("benefits/cycle_to_work_scheme.md")
dump_file("benefits/help_to_buy_tech.md")
dump_file("benefits/pension_scheme.md")
