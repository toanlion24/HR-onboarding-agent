import json
import sys
sys.path.insert(0, ".")
from pathlib import Path
from scripts.evaluation_common import validate_gold

cases = [
    # PMI
    {
        "id": "pmi_grade_en",
        "topic": "pmi_grade",
        "language": "en",
        "kind": "supported",
        "question": "Which employee grades are eligible for BUPA Private Medical Insurance?",
        "document": "benefits/private_medical_insurance.md",
        "source_quote": "We have introduced BUPA Private Medical Insurance to employees who are Grade 11 (Lead/Principal) and above.",
        "evidence_terms": ["Grade 11", "Lead/Principal"],
        "expected_relations": ["APPLIES_TO"],
        "expected_answer": "Employees who are Grade 11 (Lead/Principal) and above."
    },
    {
        "id": "pmi_grade_vi",
        "topic": "pmi_grade",
        "language": "vi",
        "kind": "supported",
        "question": "Bảo hiểm y tế tư nhân BUPA áp dụng cho những cấp bậc nhân viên nào?",
        "document": "benefits/private_medical_insurance.md",
        "source_quote": "We have introduced BUPA Private Medical Insurance to employees who are Grade 11 (Lead/Principal) and above.",
        "evidence_terms": ["Grade 11", "Lead/Principal"],
        "expected_relations": ["APPLIES_TO"],
        "expected_answer": "Áp dụng cho nhân viên từ Cấp bậc 11 (Grade 11 - Lead/Principal) trở lên."
    },
    {
        "id": "pmi_tax_en",
        "topic": "pmi_tax",
        "language": "en",
        "kind": "supported",
        "question": "Is BUPA Private Medical Insurance considered a taxable benefit?",
        "document": "benefits/private_medical_insurance.md",
        "source_quote": "This is a taxable benefit and is declarable on a P11D.",
        "evidence_terms": ["taxable benefit", "P11D"],
        "expected_relations": ["HAS_LIMIT", "REQUIRES"],
        "expected_answer": "Yes, it is a taxable benefit declarable on a P11D."
    },
    {
        "id": "pmi_tax_vi",
        "topic": "pmi_tax",
        "language": "vi",
        "kind": "supported",
        "question": "Bảo hiểm y tế tư nhân BUPA có phải là phúc lợi chịu thuế không?",
        "document": "benefits/private_medical_insurance.md",
        "source_quote": "This is a taxable benefit and is declarable on a P11D.",
        "evidence_terms": ["taxable benefit", "P11D"],
        "expected_relations": ["HAS_LIMIT", "REQUIRES"],
        "expected_answer": "Có, đây là phúc lợi chịu thuế và phải kê khai trên biểu mẫu P11D."
    },

    # Income Protection & Life Insurance
    {
        "id": "income_percentage_en",
        "topic": "income_percentage",
        "language": "en",
        "kind": "supported",
        "question": "What percentage of salary does Income Protection pay if I cannot work due to serious illness?",
        "document": "benefits/income_protection_and_life_insurance.md",
        "source_quote": "this policy will pay you 75% of your salary for up to 2 years.",
        "evidence_terms": ["75%", "up to 2 years"],
        "expected_relations": ["PROVIDES", "HAS_DURATION"],
        "expected_answer": "75% of your salary for up to 2 years."
    },
    {
        "id": "income_percentage_vi",
        "topic": "income_percentage",
        "language": "vi",
        "kind": "supported",
        "question": "Bảo hiểm bảo vệ thu nhập chi trả bao nhiêu phần trăm lương nếu tôi nghỉ do ốm đau nặng?",
        "document": "benefits/income_protection_and_life_insurance.md",
        "source_quote": "this policy will pay you 75% of your salary for up to 2 years.",
        "evidence_terms": ["75%", "up to 2 years"],
        "expected_relations": ["PROVIDES", "HAS_DURATION"],
        "expected_answer": "Chi trả 75% mức lương trong thời gian tối đa 2 năm."
    },
    {
        "id": "income_deferral_en",
        "topic": "income_deferral",
        "language": "en",
        "kind": "supported",
        "question": "How long does the income protection scheme defer before benefits begin?",
        "document": "benefits/income_protection_and_life_insurance.md",
        "source_quote": "The income protection scheme defers for the first 13 weeks of a colleague's absence",
        "evidence_terms": ["defers", "13 weeks"],
        "expected_relations": ["HAS_DURATION"],
        "expected_answer": "It defers for the first 13 weeks of absence."
    },
    {
        "id": "income_deferral_vi",
        "topic": "income_deferral",
        "language": "vi",
        "kind": "supported",
        "question": "Chương trình bảo hiểm bảo vệ thu nhập hoãn chi trả trong bao lâu đầu tiên?",
        "document": "benefits/income_protection_and_life_insurance.md",
        "source_quote": "The income protection scheme defers for the first 13 weeks of a colleague's absence",
        "evidence_terms": ["defers", "13 weeks"],
        "expected_relations": ["HAS_DURATION"],
        "expected_answer": "Chương trình hoãn chi trả trong 13 tuần nghỉ việc đầu tiên."
    },
    {
        "id": "life_amount_en",
        "topic": "life_amount",
        "language": "en",
        "kind": "supported",
        "question": "What is the payout amount for Made Tech's Life Insurance policy?",
        "document": "benefits/income_protection_and_life_insurance.md",
        "source_quote": "This policy pays out 4x your annual salary.",
        "evidence_terms": ["4x", "annual salary"],
        "expected_relations": ["PROVIDES"],
        "expected_answer": "4 times your annual salary."
    },
    {
        "id": "life_amount_vi",
        "topic": "life_amount",
        "language": "vi",
        "kind": "supported",
        "question": "Mức chi trả của chính sách bảo hiểm nhân thọ Made Tech là bao nhiêu?",
        "document": "benefits/income_protection_and_life_insurance.md",
        "source_quote": "This policy pays out 4x your annual salary.",
        "evidence_terms": ["4x", "annual salary"],
        "expected_relations": ["PROVIDES"],
        "expected_answer": "Chi trả gấp 4 lần mức lương hàng năm của bạn (4x annual salary)."
    },

    # Parental Leave
    {
        "id": "maternity_duration_en",
        "topic": "maternity_duration",
        "language": "en",
        "kind": "supported",
        "question": "How many weeks of maternity leave are provided at full pay?",
        "document": "guides/welfare/parental_leave.md",
        "source_quote": "We provide 16 weeks maternity/adoption leave at full pay.",
        "evidence_terms": ["16 weeks", "full pay"],
        "expected_relations": ["HAS_DURATION"],
        "expected_answer": "16 weeks of maternity/adoption leave at full pay."
    },
    {
        "id": "maternity_duration_vi",
        "topic": "maternity_duration",
        "language": "vi",
        "kind": "supported",
        "question": "Nghỉ thai sản (maternity leave) được hưởng bao nhiêu tuần nguyên lương?",
        "document": "guides/welfare/parental_leave.md",
        "source_quote": "We provide 16 weeks maternity/adoption leave at full pay.",
        "evidence_terms": ["16 weeks", "full pay"],
        "expected_relations": ["HAS_DURATION"],
        "expected_answer": "Hưởng 16 tuần nguyên lương (16 weeks at full pay)."
    },
    {
        "id": "paternity_duration_en",
        "topic": "paternity_duration",
        "language": "en",
        "kind": "supported",
        "question": "How many weeks of paternity leave are provided at full pay?",
        "document": "guides/welfare/parental_leave.md",
        "source_quote": "We provide 10 weeks paternity leave at full pay and the option of shared parental leave.",
        "evidence_terms": ["10 weeks", "full pay"],
        "expected_relations": ["HAS_DURATION"],
        "expected_answer": "10 weeks paternity leave at full pay."
    },
    {
        "id": "paternity_duration_vi",
        "topic": "paternity_duration",
        "language": "vi",
        "kind": "supported",
        "question": "Chế độ nghỉ thai sản cho người cha (paternity leave) được bao nhiêu tuần nguyên lương?",
        "document": "guides/welfare/parental_leave.md",
        "source_quote": "We provide 10 weeks paternity leave at full pay and the option of shared parental leave.",
        "evidence_terms": ["10 weeks", "full pay"],
        "expected_relations": ["HAS_DURATION"],
        "expected_answer": "Được 10 tuần nghỉ hưởng nguyên lương (10 weeks at full pay)."
    },
    {
        "id": "parental_qualifying_en",
        "topic": "parental_qualifying",
        "language": "en",
        "kind": "supported",
        "question": "How long must I work at Made Tech to be eligible for enhanced parental leave benefits?",
        "document": "guides/welfare/parental_leave.md",
        "source_quote": "You will have to have worked at Made Tech for at least 26 weeks at the point of the child/children's birth to be eligible for these benefits.",
        "evidence_terms": ["at least 26 weeks", "birth"],
        "expected_relations": ["REQUIRES"],
        "expected_answer": "At least 26 weeks at the point of the child's birth."
    },
    {
        "id": "parental_qualifying_vi",
        "topic": "parental_qualifying",
        "language": "vi",
        "kind": "supported",
        "question": "Cần làm việc tại Made Tech bao lâu để đủ điều kiện hưởng chế độ nghỉ thai sản nâng cao?",
        "document": "guides/welfare/parental_leave.md",
        "source_quote": "You will have to have worked at Made Tech for at least 26 weeks at the point of the child/children's birth to be eligible for these benefits.",
        "evidence_terms": ["at least 26 weeks", "birth"],
        "expected_relations": ["REQUIRES"],
        "expected_answer": "Tối thiểu 26 tuần tại thời điểm sinh con hoặc nhận con nuôi."
    },
    {
        "id": "maternity_return_en",
        "topic": "maternity_return",
        "language": "en",
        "kind": "supported",
        "question": "What is the phased return schedule when returning to work after maternity leave?",
        "document": "guides/welfare/parental_leave.md",
        "source_quote": "Return to work on reduced hours (80%) for 4 weeks on full pay to phase back into full-time work",
        "evidence_terms": ["reduced hours (80%)", "4 weeks on full pay"],
        "expected_relations": ["HAS_STEP"],
        "expected_answer": "Reduced hours (80%) for 4 weeks on full pay."
    },
    {
        "id": "maternity_return_vi",
        "topic": "maternity_return",
        "language": "vi",
        "kind": "supported",
        "question": "Lịch trình chuyển tiếp khi quay trở lại làm việc sau thời gian nghỉ thai sản là gì?",
        "document": "guides/welfare/parental_leave.md",
        "source_quote": "Return to work on reduced hours (80%) for 4 weeks on full pay to phase back into full-time work",
        "evidence_terms": ["reduced hours (80%)", "4 weeks on full pay"],
        "expected_relations": ["HAS_STEP"],
        "expected_answer": "Làm việc với thời gian giảm còn 80% trong 4 tuần đầu nhưng vẫn được hưởng nguyên 100% lương."
    },

    # Probation
    {
        "id": "probation_duration_en",
        "topic": "probation_duration",
        "language": "en",
        "kind": "supported",
        "question": "How long is the standard probation period for new joiners at Made Tech?",
        "document": "guides/line-management/probation.md",
        "source_quote": "When someone joins Made Tech, they're \"on probation\" for three months.",
        "evidence_terms": ["on probation", "three months"],
        "expected_relations": ["HAS_DURATION"],
        "expected_answer": "Three months."
    },
    {
        "id": "probation_duration_vi",
        "topic": "probation_duration",
        "language": "vi",
        "kind": "supported",
        "question": "Thời gian thử việc tiêu chuẩn đối với nhân viên mới tại Made Tech là bao lâu?",
        "document": "guides/line-management/probation.md",
        "source_quote": "When someone joins Made Tech, they're \"on probation\" for three months.",
        "evidence_terms": ["on probation", "three months"],
        "expected_relations": ["HAS_DURATION"],
        "expected_answer": "3 tháng (three months)."
    },
    {
        "id": "probation_notice_en",
        "topic": "probation_notice",
        "language": "en",
        "kind": "supported",
        "question": "What is the notice period during the probation period at Made Tech?",
        "document": "guides/line-management/probation.md",
        "source_quote": "This means their notice period is shorter - usually one week.",
        "evidence_terms": ["notice period", "one week"],
        "expected_relations": ["HAS_DURATION"],
        "expected_answer": "Usually one week."
    },
    {
        "id": "probation_notice_vi",
        "topic": "probation_notice",
        "language": "vi",
        "kind": "supported",
        "question": "Thời hạn báo trước khi nghỉ việc trong thời gian thử việc tại Made Tech là bao lâu?",
        "document": "guides/line-management/probation.md",
        "source_quote": "This means their notice period is shorter - usually one week.",
        "evidence_terms": ["notice period", "one week"],
        "expected_relations": ["HAS_DURATION"],
        "expected_answer": "Thông thường là 1 tuần (one week)."
    },
    {
        "id": "probation_review_en",
        "topic": "probation_review",
        "language": "en",
        "kind": "supported",
        "question": "When should the halfway review take place during a team member's probation?",
        "document": "guides/line-management/probation.md",
        "source_quote": "This is a great time for a half way review.",
        "evidence_terms": ["half way review"],
        "expected_relations": ["HAS_STEP"],
        "expected_answer": "Week 6."
    },
    {
        "id": "probation_review_vi",
        "topic": "probation_review",
        "language": "vi",
        "kind": "supported",
        "question": "Đánh giá giữa kỳ (halfway review) trong thời gian thử việc diễn ra vào thời điểm nào?",
        "document": "guides/line-management/probation.md",
        "source_quote": "This is a great time for a half way review.",
        "evidence_terms": ["half way review"],
        "expected_relations": ["HAS_STEP"],
        "expected_answer": "Vào Tuần thứ 6 (Week 6)."
    },

    # BYOD
    {
        "id": "byod_jailbreak_en",
        "topic": "byod_jailbreak",
        "language": "en",
        "kind": "supported",
        "question": "Under the BYOD policy, can I use a jailbroken device for Made Tech work?",
        "document": "guides/security/bring_your_own_device.md",
        "source_quote": "You must not use a jailbroken device for any Made Tech work or to handle any company proprietary data",
        "evidence_terms": ["jailbroken device", "Made Tech work"],
        "expected_relations": ["REQUIRES"],
        "expected_answer": "No, you must not use a jailbroken device for Made Tech work."
    },
    {
        "id": "byod_jailbreak_vi",
        "topic": "byod_jailbreak",
        "language": "vi",
        "kind": "supported",
        "question": "Theo chính sách BYOD, tôi có được dùng thiết bị đã bẻ khóa (jailbreak) để làm việc không?",
        "document": "guides/security/bring_your_own_device.md",
        "source_quote": "You must not use a jailbroken device for any Made Tech work or to handle any company proprietary data",
        "evidence_terms": ["jailbroken device", "Made Tech work"],
        "expected_relations": ["REQUIRES"],
        "expected_answer": "Tuyệt đối không được sử dụng thiết bị đã jailbreak cho bất kỳ công việc nào của Made Tech."
    },
    {
        "id": "byod_update_en",
        "topic": "byod_update",
        "language": "en",
        "kind": "supported",
        "question": "Within how many days must software be updated on personal devices used for work?",
        "document": "guides/security/bring_your_own_device.md",
        "source_quote": "You must update your software within 14 days of a new verison being released.",
        "evidence_terms": ["update your software", "within 14 days"],
        "expected_relations": ["REQUIRES"],
        "expected_answer": "Within 14 days of a new version being released."
    },
    {
        "id": "byod_update_vi",
        "topic": "byod_update",
        "language": "vi",
        "kind": "supported",
        "question": "Theo chính sách BYOD, phần mềm trên thiết bị cá nhân phải được cập nhật trong vòng bao nhiêu ngày kể từ khi có bản phát hành mới?",
        "document": "guides/security/bring_your_own_device.md",
        "source_quote": "You must update your software within 14 days of a new verison being released.",
        "evidence_terms": ["update your software", "within 14 days"],
        "expected_relations": ["REQUIRES"],
        "expected_answer": "Phải cập nhật phần mềm trong vòng 14 ngày kể từ khi bản phát hành mới ra mắt."
    },
    {
        "id": "byod_lock_en",
        "topic": "byod_lock",
        "language": "en",
        "kind": "supported",
        "question": "What is the maximum allowed idle time before screen lock on a BYOD device?",
        "document": "guides/security/bring_your_own_device.md",
        "source_quote": "Your device will lock the screen (or start the screensaver) after no more than 2 minutes of the device being idle.",
        "evidence_terms": ["lock the screen", "no more than 2 minutes"],
        "expected_relations": ["REQUIRES"],
        "expected_answer": "No more than 2 minutes of being idle."
    },
    {
        "id": "byod_lock_vi",
        "topic": "byod_lock",
        "language": "vi",
        "kind": "supported",
        "question": "Thời gian không hoạt động tối đa trước khi tự động khóa màn hình trên thiết bị BYOD là bao lâu?",
        "document": "guides/security/bring_your_own_device.md",
        "source_quote": "Your device will lock the screen (or start the screensaver) after no more than 2 minutes of the device being idle.",
        "evidence_terms": ["lock the screen", "no more than 2 minutes"],
        "expected_relations": ["REQUIRES"],
        "expected_answer": "Không quá 2 phút không hoạt động (no more than 2 minutes)."
    },

    # Counselling & Welfare
    {
        "id": "counselling_budget_en",
        "topic": "counselling_budget",
        "language": "en",
        "kind": "supported",
        "question": "Can I choose my own therapist or counsellor under Paid Counselling?",
        "document": "guides/welfare/paid_counselling.md",
        "source_quote": "You are also welcome to pick your own therapist/counsellor.",
        "evidence_terms": ["pick your own therapist/counsellor"],
        "expected_relations": ["PROVIDES"],
        "expected_answer": "Yes, you can pick your own therapist and Made Tech contributes towards the sessions."
    },
    {
        "id": "counselling_budget_vi",
        "topic": "counselling_budget",
        "language": "vi",
        "kind": "supported",
        "question": "Tôi có được tự chọn chuyên gia tâm lý/trị liệu riêng trong chính sách tư vấn trả phí không?",
        "document": "guides/welfare/paid_counselling.md",
        "source_quote": "You are also welcome to pick your own therapist/counsellor.",
        "evidence_terms": ["pick your own therapist/counsellor"],
        "expected_relations": ["PROVIDES"],
        "expected_answer": "Có, bạn hoàn toàn có thể tự chọn chuyên gia tâm lý riêng và Made Tech sẽ hỗ trợ kinh phí cho các buổi này."
    },

    # Laptops Abroad
    {
        "id": "laptops_abroad_contact_en",
        "topic": "laptops_abroad_contact",
        "language": "en",
        "kind": "supported",
        "question": "Who must I speak to first before planning to take my Made Tech laptop abroad to work?",
        "document": "guides/security/taking-mt-laptops-abroad.md",
        "source_quote": "Talk to your DM and the People Team first, to ensure you have permission to work outside of the UK",
        "evidence_terms": ["Talk to your DM", "People Team"],
        "expected_relations": ["SUBMITS_TO"],
        "expected_answer": "Your Delivery Manager (DM) and the People Team."
    },
    {
        "id": "laptops_abroad_contact_vi",
        "topic": "laptops_abroad_contact",
        "language": "vi",
        "kind": "supported",
        "question": "Trước khi mang laptop Made Tech ra nước ngoài làm việc, tôi cần trao đổi trước với ai?",
        "document": "guides/security/taking-mt-laptops-abroad.md",
        "source_quote": "Talk to your DM and the People Team first, to ensure you have permission to work outside of the UK",
        "evidence_terms": ["Talk to your DM", "People Team"],
        "expected_relations": ["SUBMITS_TO"],
        "expected_answer": "Cần trao đổi trước với Delivery Manager (DM) và People Team."
    },
    {
        "id": "laptops_abroad_slack_en",
        "topic": "laptops_abroad_slack",
        "language": "en",
        "kind": "supported",
        "question": "Which Slack channel should I contact to notify Operations before taking my laptop abroad?",
        "document": "guides/security/taking-mt-laptops-abroad.md",
        "source_quote": "Contact Operations via slack #ops-it-support or email [operations@madetech.com](mailto:operations@madetech.com) to let them know.",
        "evidence_terms": ["slack #ops-it-support", "Operations"],
        "expected_relations": ["USES"],
        "expected_answer": "Contact Operations via Slack channel #ops-it-support."
    },
    {
        "id": "laptops_abroad_slack_vi",
        "topic": "laptops_abroad_slack",
        "language": "vi",
        "kind": "supported",
        "question": "Kênh Slack nào được dùng để thông báo cho Operations trước khi mang laptop đi nước ngoài?",
        "document": "guides/security/taking-mt-laptops-abroad.md",
        "source_quote": "Contact Operations via slack #ops-it-support or email [operations@madetech.com](mailto:operations@madetech.com) to let them know.",
        "evidence_terms": ["slack #ops-it-support", "Operations"],
        "expected_relations": ["USES"],
        "expected_answer": "Liên hệ với Operations qua kênh Slack #ops-it-support."
    },

    # Dress Code
    {
        "id": "dress_tracksuit_en",
        "topic": "dress_tracksuit",
        "language": "en",
        "kind": "supported",
        "question": "Are tracksuit bottoms or sweatpants acceptable attire in the Made Tech office?",
        "document": "guides/office/dress_code.md",
        "source_quote": "Tracksuit bottoms / sweatpants",
        "evidence_terms": ["Tracksuit bottoms", "sweatpants"],
        "expected_relations": ["APPLIES_TO"],
        "expected_answer": "No, tracksuit bottoms / sweatpants are generally not OK for the office."
    },
    {
        "id": "dress_tracksuit_vi",
        "topic": "dress_tracksuit",
        "language": "vi",
        "kind": "supported",
        "question": "Mặc quần nỉ thể thao (tracksuit bottoms / sweatpants) đến văn phòng Made Tech có được chấp nhận không?",
        "document": "guides/office/dress_code.md",
        "source_quote": "Tracksuit bottoms / sweatpants",
        "evidence_terms": ["Tracksuit bottoms", "sweatpants"],
        "expected_relations": ["APPLIES_TO"],
        "expected_answer": "Không được chấp nhận; quần nỉ thể thao/sweatpants thuộc danh mục không phù hợp tại văn phòng."
    },

    # Unsupported / Edge cases
    {
        "id": "unsupported_car_en",
        "topic": "unsupported_car",
        "language": "en",
        "kind": "unsupported",
        "question": "Can I apply for an interest-free company loan to purchase a personal passenger car?",
        "expected_answer": "Tài liệu không hỗ trợ vay mua ô tô cá nhân."
    },
    {
        "id": "unsupported_car_vi",
        "topic": "unsupported_car",
        "language": "vi",
        "kind": "unsupported",
        "question": "Made Tech có chính sách cho nhân viên vay tiền không lãi suất để mua xe ô tô cá nhân không?",
        "expected_answer": "Tài liệu không hỗ trợ vay mua ô tô cá nhân."
    },
    {
        "id": "unsupported_housing_en",
        "topic": "unsupported_housing",
        "language": "en",
        "kind": "unsupported",
        "question": "Does Made Tech offer a monthly housing allowance or rent subsidy for London employees?",
        "expected_answer": "Tài liệu không có quy định về phụ cấp nhà ở."
    },
    {
        "id": "unsupported_housing_vi",
        "topic": "unsupported_housing",
        "language": "vi",
        "kind": "unsupported",
        "question": "Made Tech có cung cấp phụ cấp tiền thuê nhà hàng tháng cho nhân viên ở London không?",
        "expected_answer": "Tài liệu không có quy định về phụ cấp nhà ở."
    },
    {
        "id": "unsupported_vn_maternity_vi",
        "topic": "unsupported_vn_maternity",
        "language": "vi",
        "kind": "unsupported",
        "question": "Người lao động làm việc tại Việt Nam có được nghỉ thai sản 6 tháng theo Luật Bảo hiểm Xã hội Việt Nam không?",
        "expected_answer": "Handbook là tài liệu lịch sử Made Tech tại Anh; luật BHXH Việt Nam ngoài phạm vi."
    }
]

print(f"Total new cases: {len(cases)}")
validate_gold(cases, Path("data/documents"))
print("validate_gold PASSED successfully!")

out_file = Path("tests/fixtures/extended_benchmark.json")
out_file.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Written to {out_file}")
