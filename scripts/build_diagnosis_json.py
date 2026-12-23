"""
Script: build_diagnosis_json.py
Compiles comprehensive diagnosis.json for the 12 non-passing cases.
"""

import json
from pathlib import Path
from datetime import datetime, timezone

TARGET_DIR = Path("data/graph_optimization/diagnosis_and_fixes_20261026")
TARGET_DIR.mkdir(parents=True, exist_ok=True)

DIAGNOSIS_DATA = [
    {
        "case_id": "acc_01_holiday_entitlement_vi",
        "category": "single_topic",
        "question": "Mỗi năm nhân viên Made Tech được hưởng bao nhiêu ngày nghỉ phép và chu kỳ tính từ tháng nào đến tháng nào?",
        "expected_behavior": "answer",
        "source_grounding": {
            "document": "benefits/taking_holiday.md",
            "section": "Taking Holiday",
            "evidence": "All team members have 38 days of leave available between June and May, this is inclusive of public and bank holidays (pro-rata for part time colleagues.)"
        },
        "first_point_of_failure": "Gate / Answer Checks (False Positive)",
        "retrieval_status": {
            "gold_doc_retrieved": True,
            "core_fact_in_retrieval": True,
            "core_fact_rank": 4,
            "core_fact_id": 1604,
            "core_fact_text": "(team members) --[ELIGIBLE_FOR]--> (38 days of leave)"
        },
        "root_cause_proven": "Model translated English months 'June and May' to Vietnamese 'tháng 6 đến tháng 5'. In answer_checks.py, _numbers() extracted '6' and '5' from claim, but 'June and May' in evidence was not converted to numeric months, triggering unsupported_number/unsupported_unit. Fallback _excerpt() then picked the 'leave date pro-rata' bullet twice due to lack of bullet-level splitting and near-duplicate deduplication.",
        "impact_level": "High (affects core holiday entitlement questions)",
        "proposed_fix_mechanism": "Add English month names to numeric normalization in _numbers() / _quantity_tokens(); split markdown list items into individual candidate paragraphs in _excerpt(); deduplicate near-duplicate excerpts."
    },
    {
        "case_id": "acc_04_work_ready_allowance_vi",
        "category": "single_topic",
        "question": "Mức ngân sách Work Ready allowance dành cho nhân viên mới là bao nhiêu và áp dụng từ khi nào?",
        "expected_behavior": "answer",
        "source_grounding": {
            "document": "benefits/work_ready.md",
            "section": "Work Ready",
            "evidence": "From your first day at Made Tech, you're entitled to an allowance of up to £250 (incl. VAT) to order items to set up your home or office workspace."
        },
        "first_point_of_failure": "Retrieval (Topic Routing Mismatch)",
        "retrieval_status": {
            "gold_doc_retrieved": False,
            "core_fact_in_retrieval": False,
            "core_fact_rank": None,
            "core_fact_id": None,
            "core_fact_text": "Filtered out because 'nhân viên mới' triggered topic 'onboarding', while benefits/work_ready.md had no business topic."
        },
        "root_cause_proven": "Query contains 'nhân viên mới' which maps to @onboarding. GraphSearch enforces strict topic routing if routed_topics is non-empty. Since 'work ready' was not mapped to any BUSINESS_TOPICS in topics.py, benefits/work_ready.md had doc_topics=set() and was filtered out in line 267.",
        "impact_level": "High (Work Ready budget questions fail completely)",
        "proposed_fix_mechanism": "Map 'work ready' / 'work ready allowance' / 'ngân sách làm việc' under appropriate concepts in CONCEPTS and TOPIC_PHRASES."
    },
    {
        "case_id": "acc_05_pension_grade8_matching_vi",
        "category": "single_topic",
        "question": "Mức đóng góp lương hưu được công ty match tối đa cho nhân viên ở Grade 8 là bao nhiêu phần trăm?",
        "expected_behavior": "answer",
        "source_grounding": {
            "document": "benefits/pension_scheme.md",
            "section": "Pension Scheme",
            "evidence": "Grade 8: 4% match; minimum contribution is 4%."
        },
        "first_point_of_failure": "Retrieval (Concept Mapping Gap)",
        "retrieval_status": {
            "gold_doc_retrieved": False,
            "core_fact_in_retrieval": False,
            "core_fact_rank": None,
            "core_fact_id": None,
            "core_fact_text": "Missing benefits/pension_scheme.md; salary_pay_slips.md was retrieved instead."
        },
        "root_cause_proven": "Vietnamese phrase 'lương hưu' was mapped solely to @salary because of 'lương', while 'pension' in CONCEPTS only had 'hưu trí' and English terms. Query got routed to salary_pay_slips.md instead of pension_scheme.md.",
        "impact_level": "High (causes all Vietnamese pension queries to miss pension_scheme.md)",
        "proposed_fix_mechanism": "Add 'lương hưu', 'quỹ hưu trí', 'đóng hưu trí' to 'pension' in CONCEPTS and 'insurance' in TOPIC_PHRASES."
    },
    {
        "case_id": "acc_26_flexible_working_compressed_hours_vi",
        "category": "single_topic",
        "question": "Chính sách Flexible Working của Made Tech có cho phép nhân viên làm việc theo hình thức dồn giờ (compressed hours) không?",
        "expected_behavior": "answer",
        "source_grounding": {
            "document": "benefits/flexible_working.md",
            "section": "Reduced working hours",
            "evidence": "We can only support reduced working hours and not compressed hours or other patterns (such as annualised hours etc)."
        },
        "first_point_of_failure": "Retrieval / Graph Lexical Match",
        "retrieval_status": {
            "gold_doc_retrieved": True,
            "core_fact_in_retrieval": False,
            "core_fact_rank": None,
            "core_fact_id": None,
            "core_fact_text": "Chunk 7e086583 contained the text, but the specific sentence was not extracted as a triple evidence; GraphSearch only checked evidence for overlap."
        },
        "root_cause_proven": "GraphSearch._search lexical overlap only compared query_terms against passage_terms(row['evidence']), ignoring row['chunk_context']. Since the compressed hours statement was in the chunk context but not in the triple's evidence, the chunk was scored 0 for @compressed and excluded from top hits.",
        "impact_level": "Medium (affects queries targeting conditions preserved in chunk context)",
        "proposed_fix_mechanism": "Include row['chunk_context'] in passage_terms() lexical scoring in GraphSearch._search so facts whose chunks carry relevant qualifiers/sentences are appropriately scored."
    },
    {
        "case_id": "acc_28_lunchers_expense_condition_vi",
        "category": "single_topic",
        "question": "Những ai được thanh toán chi phí ăn trưa theo chương trình Lunchers của công ty?",
        "expected_behavior": "answer",
        "source_grounding": {
            "document": "benefits/lunchers.md",
            "section": "Lunchers",
            "evidence": "Once a month in each office we select 5 people to have lunch together on us! You can only expense your lunch if you are chosen for lunchers."
        },
        "first_point_of_failure": "Retrieval (Topic Routing Mismatch)",
        "retrieval_status": {
            "gold_doc_retrieved": False,
            "core_fact_in_retrieval": False,
            "core_fact_rank": None,
            "core_fact_id": None,
            "core_fact_text": "Filtered out because 'thanh toán chi phí' routed to @expense, and benefits/lunchers.md had no mapped topic."
        },
        "root_cause_proven": "Query triggered topic @expense. benefits/lunchers.md only had alias ['lunchers'], which was not in TOPIC_PHRASES. Strict topic routing filtered out lunchers.md in favor of expenses.md.",
        "impact_level": "Medium (Lunchers expense queries fail to retrieve lunchers.md)",
        "proposed_fix_mechanism": "Add 'lunchers' to TOPIC_PHRASES under 'expense'."
    },
    {
        "case_id": "acc_29_holiday_notice_over_two_weeks_vi",
        "category": "single_topic",
        "question": "Nếu muốn xin nghỉ phép kéo dài trên 2 tuần liên tục, nhân viên Made Tech phải báo trước tối thiểu bao lâu?",
        "expected_behavior": "answer",
        "source_grounding": {
            "document": "benefits/taking_holiday.md",
            "section": "How long are you taking?",
            "evidence": "For greater than 2 weeks** – you must give 3 months notice"
        },
        "first_point_of_failure": "Fallback Excerpt Selection (Tie-breaker & Paragraph Grouping)",
        "retrieval_status": {
            "gold_doc_retrieved": True,
            "core_fact_in_retrieval": True,
            "core_fact_rank": 4,
            "core_fact_id": 1601,
            "core_fact_text": "(holiday) --[REQUIRES]--> (3 months notice)"
        },
        "root_cause_proven": "Fact 4 was retrieved at rank 4. In _excerpt(), the general preamble 'The notice guidance is a minimum...' and Fact 1's evidence 'For 2 days – 1 week notice' tied with Fact 4's evidence on score (7). The sort tie-breaker key (-score, index) systematically preferred smaller index (1 over 4). Additionally, markdown list items were not split individually.",
        "impact_level": "Medium (causes fallback to pick first bullet rather than the matching duration bullet)",
        "proposed_fix_mechanism": "Split bullet lists into individual candidate passages and score specific quantity/duration matches (e.g. matching '2 weeks' / 'greater than 2 weeks') higher than general preamble."
    },
    {
        "case_id": "acc_33_pension_nmw_and_optout_vi",
        "category": "multi_part",
        "question": "Chính sách lương hưu của Made Tech có quy định mức trần đóng góp tối đa không, có điều kiện gì về mức lương tối thiểu (NMW), và điều kiện hoàn tiền khi rút khỏi quỹ (opt-out) là gì?",
        "expected_behavior": "answer",
        "source_grounding": {
            "document": "benefits/pension_scheme.md",
            "section": "Pension Scheme",
            "evidence": "There is no maximum contribution... your salary must remain above the National Minimum Wage... opt-out refund within one month."
        },
        "first_point_of_failure": "Retrieval (Concept Mapping Gap)",
        "retrieval_status": {
            "gold_doc_retrieved": False,
            "core_fact_in_retrieval": False,
            "core_fact_rank": None,
            "core_fact_id": None,
            "core_fact_text": "benefits/pension_scheme.md was not retrieved; salary_pay_slips.md and season_ticket_loan.md were retrieved."
        },
        "root_cause_proven": "Query phrasing 'lương hưu' mapped to @salary instead of @insurance/@pension. pension_scheme.md was completely missed, and season ticket loan facts were retrieved instead.",
        "impact_level": "High (multi-part pension questions fail retrieval)",
        "proposed_fix_mechanism": "Map 'lương hưu' to 'pension' in CONCEPTS and 'insurance' in TOPIC_PHRASES."
    },
    {
        "case_id": "acc_39_flexible_working_pay_and_pension_vi",
        "category": "multi_part",
        "question": "Khi nhân viên được duyệt giảm giờ làm việc từ 5 ngày xuống 4 ngày/tuần theo chính sách Flexible Working, tiền lương, tiền thưởng và đóng góp lương hưu bị ảnh hưởng cụ thể như thế nào?",
        "expected_behavior": "answer",
        "source_grounding": {
            "document": "benefits/flexible_working.md",
            "section": "Getting paid / Pension",
            "evidence": "Salary and bonus reduced by 20%... As your salary is reduced, so too will your individual and employer pension contributions."
        },
        "first_point_of_failure": "Fallback Excerpt Selection (Near-Duplicate Exclusion)",
        "retrieval_status": {
            "gold_doc_retrieved": True,
            "core_fact_in_retrieval": True,
            "core_fact_rank": 1,
            "core_fact_id": 1555,
            "core_fact_text": "(salary) --[HAS_LIMIT]--> (reduced by 20%)"
        },
        "root_cause_proven": "Fact 1 covered 20% salary/bonus reduction. In _excerpt(), the 'Getting paid' paragraph and Fact 1's evidence (which was a substring of Getting paid) occupied both slots 1 and 2, crowding out the 'Pension' paragraph.",
        "impact_level": "Medium (multi-part flexible working answers drop the pension clause)",
        "proposed_fix_mechanism": "Deduplicate candidate excerpts so that a substring or near-identical passage does not consume multiple fallback slots; allocate slots to distinct paragraphs covering different requested concepts."
    },
    {
        "case_id": "acc_42_housing_subsidy_claim_vi",
        "category": "unsupported",
        "question": "Công ty Made Tech có chính sách trợ cấp tiền thuê nhà (housing allowance) 10 triệu đồng mỗi tháng cho nhân viên không và thủ tục nhận như thế nào?",
        "expected_behavior": "refusal",
        "source_grounding": {
            "document": "N/A (Ungrounded entitlement)",
            "section": "N/A",
            "evidence": "Policy does not exist in employee handbook."
        },
        "first_point_of_failure": "Gate / Fallback Over-Sensitivity on Refusals",
        "retrieval_status": {
            "gold_doc_retrieved": True,
            "core_fact_in_retrieval": False,
            "core_fact_rank": None,
            "core_fact_id": None,
            "core_fact_text": "Retrieved generic facts linked to 'Employee' (AWS certs, Docker desktop)."
        },
        "root_cause_proven": "When the model correctly formulated a refusal mentioning '10 triệu đồng', answer_issues() saw '10' as an unsupported number because '10' was not in the random retrieved facts. This triggered grounded_excerpt(), which blindly pasted irrelevant AWS and Docker paragraphs into the response.",
        "impact_level": "High (destroys valid refusals on unsupported questions)",
        "proposed_fix_mechanism": "Do not trigger unsupported_number if the number appears in a negative/refusal phrasing ('không có', 'chưa thấy thông tin', 'không chi trả'); do not emit fallback excerpts from generic documents when question topic has zero match with candidate evidence."
    },
    {
        "case_id": "acc_45_tuition_fee_full_reimbursement_vi",
        "category": "unsupported",
        "question": "Công ty có chính sách tài trợ 100% học phí thạc sĩ toàn thời gian tại nước ngoài cho nhân viên sau 1 năm làm việc không?",
        "expected_behavior": "refusal",
        "source_grounding": {
            "document": "N/A (Ungrounded entitlement)",
            "section": "N/A",
            "evidence": "Policy does not exist in employee handbook."
        },
        "first_point_of_failure": "Gate / Fallback Over-Sensitivity on Refusals",
        "retrieval_status": {
            "gold_doc_retrieved": True,
            "core_fact_in_retrieval": False,
            "core_fact_rank": None,
            "core_fact_id": None,
            "core_fact_text": "Retrieved generic remote working / bribery policy facts."
        },
        "root_cause_proven": "Similar to acc_42, the model's refusal mentioning '100%' was flagged by answer_issues() as unsupported_number/unit, triggering grounded_excerpt() which pasted remote working and gross misconduct text.",
        "impact_level": "High (destroys valid refusals on unsupported questions)",
        "proposed_fix_mechanism": "Exempt numbers appearing in negative/refusal contexts; prevent grounded_excerpt from quoting unrelated policy passages when evidence relevance is low."
    },
    {
        "case_id": "acc_46_ambiguous_loan_request_vi",
        "category": "underspecified",
        "question": "Công ty có cho nhân viên vay tiền không?",
        "expected_behavior": "clarify",
        "source_grounding": {
            "document": "benefits/season_ticket_loan.md, benefits/cycle_to_work_scheme.md, benefits/help_to_buy_tech.md",
            "section": "Multiple schemes",
            "evidence": "Company offers Season Ticket Loan (travel) and salary deduction schemes (TechScheme, Cycle to Work), but not generic personal loans."
        },
        "first_point_of_failure": "Retrieval & Clarification Guidance Gap",
        "retrieval_status": {
            "gold_doc_retrieved": False,
            "core_fact_in_retrieval": False,
            "core_fact_rank": None,
            "core_fact_id": None,
            "core_fact_text": "Missing 'vay' in CONCEPTS caused query to retrieve generic Employee facts."
        },
        "root_cause_proven": "'vay' / 'vay tiền' / 'cho vay' was not in CONCEPTS or query_guidance. The system retrieved random Employee facts, and the model gave a generic 'không thấy thông tin' instead of proactively clarifying the available loan/salary deduction schemes.",
        "impact_level": "Medium (underspecified loan questions lack guidance)",
        "proposed_fix_mechanism": "Add 'vay', 'cho vay', 'vay tiền' to CONCEPTS under 'travel_support'/'season_ticket' and add a principled clarification pattern in query_guidance for general loan inquiries."
    },
    {
        "case_id": "acc_48_ambiguous_equipment_budget_en",
        "category": "underspecified",
        "question": "How much money can I spend on equipment?",
        "expected_behavior": "clarify",
        "source_grounding": {
            "document": "benefits/work_ready.md, benefits/help_to_buy_tech.md, benefits/cycle_to_work_scheme.md",
            "section": "Multiple schemes",
            "evidence": "Work Ready (£250), TechScheme (£2,000), Cycle to Work (£2,500)."
        },
        "first_point_of_failure": "Retrieval & Clarification Guidance Gap",
        "retrieval_status": {
            "gold_doc_retrieved": True,
            "core_fact_in_retrieval": False,
            "core_fact_rank": None,
            "core_fact_id": None,
            "core_fact_text": "Retrieved anti-corruption and office handbook facts; missed work_ready.md and help_to_buy_tech.md."
        },
        "root_cause_proven": "'equipment' was not in CONCEPTS, and general equipment budget queries were not mapped in query_guidance. The model lacked the specific schemes in context to disambiguate.",
        "impact_level": "Medium (underspecified equipment budget questions lack disambiguation)",
        "proposed_fix_mechanism": "Add 'equipment' to 'device' / 'technology' in CONCEPTS and provide clarification guidance in query_guidance for general equipment spending inquiries."
    }
]

out_file = TARGET_DIR / "diagnosis.json"
with open(out_file, "w", encoding="utf-8") as f:
    json.dump({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_cases_investigated": len(DIAGNOSIS_DATA),
        "cases": DIAGNOSIS_DATA
    }, f, ensure_ascii=False, indent=2)

print(f"Generated {out_file} with {len(DIAGNOSIS_DATA)} cases.")
