import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
cases = json.loads((ROOT / 'scratch/review_input_50.json').read_text(encoding='utf-8'))
targets = [
    'acc_27_railcard_notice_period_en',
    'acc_36_work_ready_eligible_vs_ineligible_vi',
    'acc_39_flexible_working_pay_and_pension_vi',
    'acc_42_housing_subsidy_claim_vi',
    'acc_45_tuition_fee_full_reimbursement_vi'
]

out = []
for c in cases:
    if c['case_id'] in targets:
        out.append(f"=== {c['case_id']} (mode: {c['answer_mode']}) ===\n"
                   f"Q: {c['question']}\n"
                   f"A: {c['answer']}\n"
                   f"Gold: {json.dumps(c['gold_required_points'], ensure_ascii=False)}\n\n")

(ROOT / 'scratch/targets.txt').write_text("".join(out), encoding='utf-8')
print("Wrote scratch/targets.txt successfully")
