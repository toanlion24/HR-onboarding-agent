"""Build frozen 100-case evaluation benchmark for semantic graph entry.

Adheres strictly to docs/plan_semantic_graph_entry_antigravity_20261103.md section 11.
Categories:
- 30 Vietnamese paraphrases of policies with sources (15 dev, 15 holdout)
- 20 English paraphrases/alternative phrasing without titles (10 dev, 10 holdout)
- 15 Multi-intent / compound questions (8 dev, 7 holdout)
- 15 Unknown / out-of-domain questions (7 dev, 8 holdout)
- 10 Trap / same-role different-policy questions (5 dev, 5 holdout)
- 10 Exact-name / numeric-condition controls (5 dev, 5 holdout)
Total: 100 cases (50 Development, 50 Holdout).
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_DIR = ROOT / "data" / "semantic_benchmark"
BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)
CASES_FILE = BENCHMARK_DIR / "cases_frozen.json"
ARTIFACTS_DIR = ROOT / "data" / "artifacts_semantic_graph_entry_20261103"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
HASHES_FILE = ARTIFACTS_DIR / "gold_hashes.json"

cases = []

# ==============================================================================
# Category 1: 30 Vietnamese Paraphrases (15 Dev, 15 Holdout)
# ==============================================================================
vi_cases = [
    # Dev 1-15
    ("vi_01", "dev", "Tôi muốn hỏi mỗi năm công ty cấp cho nhân viên bao nhiêu ngày nghỉ có hưởng lương?",
     ["benefits/taking_holiday.md"], ["38 days", "leave available"]),
    ("vi_02", "dev", "Khoản vay vé tàu đi lại hàng năm có mức trần tối đa là bao nhiêu tiền?",
     ["benefits/season_ticket_loan.md"], ["one month's net salary", "season ticket"]),
    ("vi_03", "dev", "Thời gian hoàn trả tiền vay mua vé xe lửa định kỳ là trong bao lâu?",
     ["benefits/season_ticket_loan.md"], ["net salary", "every month"]),
    ("vi_04", "dev", "Nếu tôi chỉ xin nghỉ một ngày thì phải gửi thông báo trước mấy ngày?",
     ["benefits/taking_holiday.md"], ["3 days notice", "1 day"]),
    ("vi_05", "dev", "Công ty có hỗ trợ kinh phí mua xe đạp để đi lại làm việc không và tiết kiệm được bao nhiêu?",
     ["benefits/cycle_to_work_scheme.md"], ["25%", "39%"]),
    ("vi_06", "dev", "Quy định khung giờ làm việc cốt lõi của công ty bắt đầu và kết thúc lúc mấy giờ?",
     ["benefits/flexible_working.md"], ["10:00", "16:00", "core hours"]),
    ("vi_07", "dev", "Sau bao nhiêu tháng làm việc tại công ty thì nhân viên được tự động đăng ký tham gia quỹ hưu trí?",
     ["benefits/pension_scheme.md"], ["3 months", "auto-enrol"]),
    ("vi_08", "dev", "Bảo hiểm nhân thọ và mất sức lao động chi trả quyền lợi tử tuất gấp mấy lần lương cơ bản?",
     ["benefits/income_protection_and_life_insurance.md"], ["4 times", "base salary"]),
    ("vi_09", "dev", "Khi nào thì năm nghỉ phép của công ty bắt đầu và kết thúc vào tháng nào?",
     ["benefits/taking_holiday.md"], ["June", "May"]),
    ("vi_10", "dev", "Khoản vay hỗ trợ mua thiết bị công nghệ Techscheme được khấu trừ qua hình thức nào?",
     ["benefits/help_to_buy_tech.md"], ["salary sacrifice", "payroll"]),
    ("vi_11", "dev", "Chương trình bảo hiểm y tế tư nhân có bao gồm chăm sóc nha khoa và thị lực định kỳ không?",
     ["benefits/private_medical_insurance.md"], ["dental", "optical", "health"]),
    ("vi_12", "dev", "Để xin nghỉ liên tục từ một tuần trở lên thì tôi cần phải báo trước ít nhất bao lâu?",
     ["benefits/taking_holiday.md"], ["4 weeks notice", "1 week"]),
    ("vi_13", "dev", "Ngân sách Work Ready hỗ trợ mua sắm các thiết bị làm việc tại nhà gồm những gì?",
     ["benefits/work_ready.md"], ["screen", "chair", "desk", "work ready"]),
    ("vi_14", "dev", "Dịch vụ hỗ trợ nhân viên Unum Help at Hand có tư vấn tâm lý 24/7 không?",
     ["benefits/Unum_Help_at_hand.md"], ["counselling", "24/7", "mental health"]),
    ("vi_15", "dev", "Quy định sử dụng nhà gỗ công ty chalet yêu cầu dọn dẹp vệ sinh trước khi rời đi như thế nào?",
     ["guides/chalet_time_policy.md"], ["clean", "rubbish", "chalet"]),

    # Holdout 16-30
    ("vi_16", "holdout", "Nhân viên mới trong thời gian thử việc có được phép sử dụng chế độ làm việc từ xa không?",
     ["benefits/hybrid_working.md"], ["hybrid", "home", "office"]),
    ("vi_17", "holdout", "Nếu tôi thôi việc thì khoản tiền vay mua vé mùa chưa trả hết sẽ xử lý ra sao?",
     ["benefits/season_ticket_loan.md"], ["final salary", "outstanding balance", "repaid"]),
    ("vi_18", "holdout", "Chính sách hỗ trợ di chuyển nơi ở Relocation áp dụng thời hạn cam kết giữ việc là bao lâu?",
     ["guides/Relocation.md"], ["clawback", "months", "relocation"]),
    ("vi_19", "holdout", "Người đồng hành Buddy có trách nhiệm hỗ trợ nhân sự mới trong bao nhiêu ngày đầu tiên?",
     ["guides/buddy_guidance.md"], ["90 days", "buddy", "onboarding"]),
    ("vi_20", "holdout", "Hạn mức tối đa công ty hỗ trợ cho chương trình mua máy tính và thiết bị công nghệ là bao nhiêu?",
     ["benefits/help_to_buy_tech.md"], ["limit", "tech", "salary sacrifice"]),
    ("vi_21", "holdout", "Những ngày nghỉ lễ ngân hàng công cộng có được tính gộp trong tổng số 38 ngày phép không?",
     ["benefits/taking_holiday.md"], ["bank holidays", "inclusive", "38 days"]),
    ("vi_22", "holdout", "Quỹ ăn trưa nhóm Lunchers được sử dụng vào những dịp nào và quy định chi tiêu ra sao?",
     ["benefits/lunchers.md"], ["lunch", "team", "budget"]),
    ("vi_23", "holdout", "Tỷ lệ đóng góp quỹ hưu trí tự nguyện tối thiểu của công ty là bao nhiêu phần trăm?",
     ["benefits/pension_scheme.md"], ["contribution", "pension", "percentage"]),
    ("vi_24", "holdout", "Bảo hiểm sức khỏe tư nhân có bị coi là phúc lợi chịu thuế thu nhập cá nhân không?",
     ["benefits/private_medical_insurance.md"], ["taxable benefit", "P11D", "medical"]),
    ("vi_25", "holdout", "Tôi có thể mua phụ kiện xe đạp như mũ bảo hiểm và đèn xe trong gói Cycle to Work không?",
     ["benefits/cycle_to_work_scheme.md"], ["safety equipment", "helmet", "lights", "cycle"]),
    ("vi_26", "holdout", "Nếu muốn thay đổi mô hình thời gian làm việc linh hoạt thì nộp đơn cho ai xét duyệt?",
     ["benefits/flexible_working.md"], ["manager", "people team", "request"]),
    ("vi_27", "holdout", "Có được mang vật nuôi hoặc chó cưng đến khu nhà gỗ chalet của công ty không?",
     ["guides/chalet_time_policy.md"], ["pets", "dogs", "chalet"]),
    ("vi_28", "holdout", "Trong tuần đầu tiên đi làm, người mới nhận máy tính xách tay và tài khoản đăng nhập ở đâu?",
     ["company/welcome_pack.md"], ["IT", "laptop", "first day", "credentials"]),
    ("vi_29", "holdout", "Quy định về việc chuyển số ngày nghỉ phép chưa sử dụng sang năm tiếp theo như thế nào?",
     ["benefits/taking_holiday.md"], ["carry over", "days", "holiday"]),
    ("vi_30", "holdout", "Bảo hiểm thu nhập khi nghỉ ốm dài hạn chi trả tối đa bao nhiêu phần trăm lương?",
     ["benefits/income_protection_and_life_insurance.md"], ["income protection", "percentage", "salary"]),
]

for idx, (cid, split, q, docs, ev) in enumerate(vi_cases, 1):
    cases.append({
        "id": cid,
        "category": "vietnamese_paraphrase",
        "split": "development" if split == "dev" else "holdout",
        "question": q,
        "reference_docs": docs,
        "expected_evidence_groups": ev,
        "requires_depth_2": False,
    })

# ==============================================================================
# Category 2: 20 English Paraphrases without Title (10 Dev, 10 Holdout)
# ==============================================================================
en_cases = [
    # Dev 1-10
    ("en_01", "dev", "How many days off am I entitled to take each annual cycle?",
     ["benefits/taking_holiday.md"], ["38 days", "leave"]),
    ("en_02", "dev", "What is the borrowing cap when requesting an advance for my commuter train pass?",
     ["benefits/season_ticket_loan.md"], ["one month's net salary", "season ticket"]),
    ("en_03", "dev", "Over how many monthly instalments do I have to pay back the public transport advance?",
     ["benefits/season_ticket_loan.md"], ["net salary", "every month"]),
    ("en_04", "dev", "How much advance warning must I provide if I plan to take a single day off?",
     ["benefits/taking_holiday.md"], ["3 days notice", "1 day"]),
    ("en_05", "dev", "Can I obtain a bicycle for my daily journey to the office and how much tax do I save?",
     ["benefits/cycle_to_work_scheme.md"], ["25%", "39%"]),
    ("en_06", "dev", "Between what hours is everyone required to be working or reachable?",
     ["benefits/flexible_working.md"], ["10:00", "16:00", "core hours"]),
    ("en_07", "dev", "When does automatic enrolment into the workplace retirement plan take effect?",
     ["benefits/pension_scheme.md"], ["3 months", "auto-enrol"]),
    ("en_08", "dev", "How large is the financial payout to loved ones in the event of an employee death?",
     ["benefits/income_protection_and_life_insurance.md"], ["4 times", "base salary"]),
    ("en_09", "dev", "When does the holiday calendar refresh and when does it conclude?",
     ["benefits/taking_holiday.md"], ["June", "May"]),
    ("en_10", "dev", "How does salary deduction work for purchasing laptops and personal computing hardware?",
     ["benefits/help_to_buy_tech.md"], ["salary sacrifice", "payroll"]),

    # Holdout 11-20
    ("en_11", "holdout", "What notice period is mandatory when booking a full calendar week of absence?",
     ["benefits/taking_holiday.md"], ["4 weeks notice", "1 week"]),
    ("en_12", "holdout", "What happens to the remaining debt on my travel pass if I leave the company?",
     ["benefits/season_ticket_loan.md"], ["final salary", "outstanding balance"]),
    ("en_13", "holdout", "What is the clawback duration if an employee resigns after receiving relocation expenses?",
     ["guides/Relocation.md"], ["clawback", "months", "relocation"]),
    ("en_14", "holdout", "How many days should an assigned peer guide support a new team member?",
     ["guides/buddy_guidance.md"], ["90 days", "buddy"]),
    ("en_15", "holdout", "Are statutory public bank holidays included inside our total annual leave allowance?",
     ["benefits/taking_holiday.md"], ["bank holidays", "38 days"]),
    ("en_16", "holdout", "What is the maximum subsidy for ergonomic furniture and displays for home setup?",
     ["benefits/work_ready.md"], ["work ready", "screen", "chair"]),
    ("en_17", "holdout", "Is healthcare coverage considered a benefit in kind subject to payroll tax?",
     ["benefits/private_medical_insurance.md"], ["taxable benefit", "P11D"]),
    ("en_18", "holdout", "Can cycling helmets and reflective gear be packaged under the commuter bike benefit?",
     ["benefits/cycle_to_work_scheme.md"], ["safety equipment", "helmet"]),
    ("en_19", "holdout", "Are household animals allowed when staying at the corporate holiday lodge?",
     ["guides/chalet_time_policy.md"], ["pets", "dogs", "chalet"]),
    ("en_20", "holdout", "How many unused annual leave days am I permitted to roll over into the following year?",
     ["benefits/taking_holiday.md"], ["carry over", "days"]),
]

for idx, (cid, split, q, docs, ev) in enumerate(en_cases, 1):
    cases.append({
        "id": cid,
        "category": "english_paraphrase",
        "split": "development" if split == "dev" else "holdout",
        "question": q,
        "reference_docs": docs,
        "expected_evidence_groups": ev,
        "requires_depth_2": False,
    })

# ==============================================================================
# Category 3: 15 Multi-Intent / Compound Questions (8 Dev, 7 Holdout)
# ==============================================================================
multi_cases = [
    # Dev 1-8
    ("multi_01", "dev", "Hạn mức vay vé mùa là bao nhiêu và cách thức hoàn trả qua lương như thế nào?",
     ["benefits/season_ticket_loan.md"], ["one month's net salary", "every month"]),
    ("multi_02", "dev", "What is the notice required for 1 day of leave versus taking a full week off?",
     ["benefits/taking_holiday.md"], ["3 days notice", "4 weeks notice"]),
    ("multi_03", "dev", "Nhân viên được nghỉ bao nhiêu ngày phép một năm và khung giờ làm việc cốt lõi là mấy giờ?",
     ["benefits/taking_holiday.md", "benefits/flexible_working.md"], ["38 days", "10:00 to 16:00"]),
    ("multi_04", "dev", "How does the cycle to work scheme save tax and who is eligible to apply?",
     ["benefits/cycle_to_work_scheme.md"], ["25%", "39%"]),
    ("multi_05", "dev", "Bảo hiểm nhân thọ bồi thường bao nhiêu và khi nào thì được tự động tham gia quỹ hưu trí?",
     ["benefits/income_protection_and_life_insurance.md", "benefits/pension_scheme.md"], ["4 times", "3 months"]),
    ("multi_06", "dev", "What equipment is covered under Work Ready and how do I submit the expense claim?",
     ["benefits/work_ready.md"], ["screen", "chair", "expense"]),
    ("multi_07", "dev", "Khi nào năm nghỉ phép bắt đầu và tôi được phép chuyển tối đa bao nhiêu ngày sang năm sau?",
     ["benefits/taking_holiday.md"], ["June", "carry over"]),
    ("multi_08", "dev", "What happens to a Season Ticket Loan upon leaving and is there any penalty interest?",
     ["benefits/season_ticket_loan.md"], ["final salary", "interest-free"]),

    # Holdout 9-15
    ("multi_09", "holdout", "Chương trình Techscheme mua máy tính tối đa bao nhiêu tiền và trả trong mấy tháng?",
     ["benefits/help_to_buy_tech.md"], ["salary sacrifice", "payroll"]),
    ("multi_10", "holdout", "What are the rules for booking chalet time and who is responsible for cleaning?",
     ["guides/chalet_time_policy.md"], ["booking", "clean", "chalet"]),
    ("multi_11", "holdout", "Người hướng dẫn Buddy hỗ trợ những việc gì và kéo dài trong bao lâu đối với nhân viên mới?",
     ["guides/buddy_guidance.md"], ["buddy", "90 days"]),
    ("multi_12", "holdout", "Is private medical insurance free for employees and does it cover dependents?",
     ["benefits/private_medical_insurance.md"], ["taxable benefit", "medical"]),
    ("multi_13", "holdout", "Quy định làm việc kết hợp hybrid yêu cầu mấy ngày lên văn phòng và ai phê duyệt lịch làm việc linh hoạt?",
     ["benefits/hybrid_working.md", "benefits/flexible_working.md"], ["office", "manager", "flexible"]),
    ("multi_14", "holdout", "What relocation costs are reimbursed and what is the clawback schedule upon resignation?",
     ["guides/Relocation.md"], ["relocation", "clawback"]),
    ("multi_15", "holdout", "Dịch vụ Help at Hand cung cấp những hỗ trợ gì và ai trong gia đình tôi được sử dụng?",
     ["benefits/Unum_Help_at_hand.md"], ["counselling", "family", "24/7"]),
]

for idx, (cid, split, q, docs, ev) in enumerate(multi_cases, 1):
    cases.append({
        "id": cid,
        "category": "multi_intent",
        "split": "development" if split == "dev" else "holdout",
        "question": q,
        "reference_docs": docs,
        "expected_evidence_groups": ev,
        "requires_depth_2": True,
    })

# ==============================================================================
# Category 4: 15 Out-of-Domain / Unknown Questions (7 Dev, 8 Holdout)
# ==============================================================================
ood_cases = [
    # Dev 1-7
    ("ood_01", "dev", "Công ty có chính sách tài trợ 100% học phí văn bằng hai đại học cho nhân viên không?",
     [], []),
    ("ood_02", "dev", "What is the pet insurance reimbursement limit for veterinary surgical bills?",
     [], []),
    ("ood_03", "dev", "Chính sách trợ cấp tiền thuê nhà chung cư hàng tháng cho nhân viên độc thân là bao nhiêu?",
     [], []),
    ("ood_04", "dev", "Does the company provide company cars or corporate vehicle leasing allowances?",
     [], []),
    ("ood_05", "dev", "Quy định về việc bảo lãnh visa làm việc dài hạn cho người thân của nhân viên như thế nào?",
     [], []),
    ("ood_06", "dev", "How many days of paid paternity leave are granted for adopting a rescue parrot?",
     [], []),
    ("ood_07", "dev", "Mức thưởng Tết nguyên đán âm lịch của công ty thông thường là bao nhiêu tháng lương?",
     [], []),

    # Holdout 8-15
    ("ood_08", "holdout", "Công ty có hỗ trợ chi phí gửi trẻ mầm non tư thục cho con nhân viên không?",
     [], []),
    ("ood_09", "holdout", "What is the company stock option grant schedule for junior summer interns?",
     [], []),
    ("ood_10", "holdout", "Chính sách hoàn tiền vé máy bay đi du lịch cá nhân hàng năm quy định ở văn bản nào?",
     [], []),
    ("ood_11", "holdout", "Does the organisation offer interest-free mortgages for buying residential properties?",
     [], []),
    ("ood_12", "holdout", "Quy định bồi thường thiệt hại khi làm mất chìa khóa két sắt văn phòng như thế nào?",
     [], []),
    ("ood_13", "holdout", "How much allowance is given for professional golfing memberships?",
     [], []),
    ("ood_14", "holdout", "Công ty có chi trả tiền học lái xe ô tô hạng B2 cho kỹ sư phần mềm không?",
     [], []),
    ("ood_15", "holdout", "What is the daily per diem rate for traveling to Mars space station?",
     [], []),
]

for idx, (cid, split, q, docs, ev) in enumerate(ood_cases, 1):
    cases.append({
        "id": cid,
        "category": "out_of_domain",
        "split": "development" if split == "dev" else "holdout",
        "question": q,
        "reference_docs": docs,
        "expected_evidence_groups": ev,
        "requires_depth_2": False,
    })

# ==============================================================================
# Category 5: 10 Trap / Same-Role Different-Policy Questions (5 Dev, 5 Holdout)
# ==============================================================================
trap_cases = [
    # Dev 1-5
    ("trap_01", "dev", "Who approves Season Ticket Loan applications: the Facilities team or People team?",
     ["benefits/season_ticket_loan.md"], ["People team", "season ticket"]),
    ("trap_02", "dev", "Is the £2,500 limit for Cycle to Work or for Techscheme?",
     ["benefits/cycle_to_work_scheme.md"], ["cycle", "limit"]),
    ("trap_03", "dev", "Do you submit Work Ready expense claims through Cycle to Work portal?",
     ["benefits/work_ready.md"], ["Work Ready", "expense"]),
    ("trap_04", "dev", "Are dental benefits part of Unum Help at Hand or Private Medical Insurance?",
     ["benefits/private_medical_insurance.md"], ["Private Medical", "dental"]),
    ("trap_05", "dev", "Does the 4 times salary payout apply to Pension Scheme or Life Assurance?",
     ["benefits/income_protection_and_life_insurance.md"], ["Life Assurance", "4 times", "base salary"]),

    # Holdout 6-10
    ("trap_06", "holdout", "Can you use Season Ticket Loan funds to buy personal computer hardware?",
     ["benefits/season_ticket_loan.md"], ["public transport", "travel between home and work"]),
    ("trap_07", "holdout", "Is the 12-month hire period applicable to Cycle to Work or Season Ticket Loan?",
     ["benefits/cycle_to_work_scheme.md"], ["12 month", "Cycle to Work"]),
    ("trap_08", "holdout", "Does 38 days leave apply to contractor freelancers or permanent team members?",
     ["benefits/taking_holiday.md"], ["team members", "38 days"]),
    ("trap_09", "holdout", "Is chalet booking managed through the corporate travel agency or internal guide?",
     ["guides/chalet_time_policy.md"], ["chalet", "booking"]),
    ("trap_10", "holdout", "Does auto-enrolment after 3 months apply to Private Medical Insurance or Pension?",
     ["benefits/pension_scheme.md"], ["auto-enrol", "pension", "3 months"]),
]

for idx, (cid, split, q, docs, ev) in enumerate(trap_cases, 1):
    cases.append({
        "id": cid,
        "category": "trap",
        "split": "development" if split == "dev" else "holdout",
        "question": q,
        "reference_docs": docs,
        "expected_evidence_groups": ev,
        "requires_depth_2": False,
    })

# ==============================================================================
# Category 6: 10 Exact-Name / Numeric-Condition Controls (5 Dev, 5 Holdout)
# ==============================================================================
ctrl_cases = [
    # Dev 1-5
    ("ctrl_01", "dev", "What is the exact number of days in the taking holiday annual leave policy?",
     ["benefits/taking_holiday.md"], ["38 days"]),
    ("ctrl_02", "dev", "What is the repayment frequency for Season Ticket Loan?",
     ["benefits/season_ticket_loan.md"], ["every month"]),
    ("ctrl_03", "dev", "How many days notice must be given for taking 1 day of holiday?",
     ["benefits/taking_holiday.md"], ["3 days notice"]),
    ("ctrl_04", "dev", "What are the core hours specified in flexible working policy?",
     ["benefits/flexible_working.md"], ["10:00 to 16:00"]),
    ("ctrl_05", "dev", "What is the multiple of base salary paid out under Group Life Assurance?",
     ["benefits/income_protection_and_life_insurance.md"], ["4 times base salary"]),

    # Holdout 6-10
    ("ctrl_06", "holdout", "How many months of service before auto-enrolment into the pension scheme?",
     ["benefits/pension_scheme.md"], ["3 months"]),
    ("ctrl_07", "holdout", "How many days notice is required when taking 1 week of holiday?",
     ["benefits/taking_holiday.md"], ["4 weeks notice"]),
    ("ctrl_08", "holdout", "How many days does buddy support last in the buddy guidance document?",
     ["guides/buddy_guidance.md"], ["90 days"]),
    ("ctrl_09", "holdout", "What percentage savings can employees achieve through Cycle to Work Scheme?",
     ["benefits/cycle_to_work_scheme.md"], ["25%", "39%"]),
    ("ctrl_10", "holdout", "What month marks the start of the holiday year according to taking holiday policy?",
     ["benefits/taking_holiday.md"], ["June"]),
]

for idx, (cid, split, q, docs, ev) in enumerate(ctrl_cases, 1):
    cases.append({
        "id": cid,
        "category": "direct_control",
        "split": "development" if split == "dev" else "holdout",
        "question": q,
        "reference_docs": docs,
        "expected_evidence_groups": ev,
        "requires_depth_2": False,
    })

# Validate counts
assert len(cases) == 100, f"Expected 100 cases, got {len(cases)}"
dev_count = sum(1 for c in cases if c["split"] == "development")
holdout_count = sum(1 for c in cases if c["split"] == "holdout")
assert dev_count == 50, f"Expected 50 dev, got {dev_count}"
assert holdout_count == 50, f"Expected 50 holdout, got {holdout_count}"

# Write cases_frozen.json
CASES_FILE.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Wrote 100 cases to {CASES_FILE} (50 dev, 50 holdout)")

# Compute sha256
content_bytes = CASES_FILE.read_bytes()
file_sha = hashlib.sha256(content_bytes).hexdigest()

gold_hashes = {
    "file": "data/semantic_benchmark/cases_frozen.json",
    "sha256": file_sha,
    "case_count": len(cases),
    "dev_count": dev_count,
    "holdout_count": holdout_count,
    "categories": {
        "vietnamese_paraphrase": 30,
        "english_paraphrase": 20,
        "multi_intent": 15,
        "out_of_domain": 15,
        "trap": 10,
        "direct_control": 10,
    }
}
HASHES_FILE.write_text(json.dumps(gold_hashes, indent=2), encoding="utf-8")
print(f"Wrote gold hashes to {HASHES_FILE} (SHA-256: {file_sha})")
