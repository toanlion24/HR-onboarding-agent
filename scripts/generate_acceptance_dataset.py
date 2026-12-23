"""Script to generate questions.json and gold.json for final acceptance test."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data/graph_optimization/acceptance_test_20261026"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 50 Acceptance Cases
CASES = [
    # ==========================================
    # NHÓM 1: 30 CÂU NGHIỆP VỤ 1 CHỦ ĐỀ
    # ==========================================
    {
        "id": "acc_01_holiday_entitlement_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "holiday",
        "question": "Mỗi năm nhân viên Made Tech được hưởng bao nhiêu ngày nghỉ phép và chu kỳ tính từ tháng nào đến tháng nào?",
        "expected_behavior": "answer",
        "required_points": [
            "Tổng số ngày nghỉ phép là 38 ngày mỗi năm",
            "Đã bao gồm các ngày nghỉ lễ công cộng / ngân hàng (public and bank holidays)",
            "Chu kỳ tính từ tháng 6 đến tháng 5 năm sau (June to May)",
            "Tính theo tỷ lệ pro-rata cho nhân viên làm bán thời gian (part-time)"
        ],
        "conditions_exceptions": "Bao gồm cả bank holidays; tính pro-rata cho part-time",
        "numerical_values": "38 ngày; chu kỳ Tháng 6 - Tháng 5",
        "forbidden_claims": [
            "Không được khẳng định 38 ngày chưa gồm bank holidays",
            "Không được khẳng định tính theo năm dương lịch 1/1 - 31/12"
        ],
        "gold_documents": ["benefits/taking_holiday.md"],
        "source_citations": [
            "All team members have 38 days of leave available between June and May, this is inclusive of public and bank holidays (pro-rata for part time colleagues.)"
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_02_season_ticket_loan_probation_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "loan",
        "question": "Nhân viên đang trong thời gian thử việc có được đăng ký vay mua vé mùa (Season Ticket Loan) không?",
        "expected_behavior": "answer",
        "required_points": [
            "Nhân viên trong thời gian thử việc KHÔNG được vay Season Ticket Loan",
            "Chỉ được hưởng quyền lợi này sau khi hoàn thành thời gian thử việc (On completion of the probation period)"
        ],
        "conditions_exceptions": "Bắt buộc phải hoàn thành thử việc mới đủ điều kiện",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được khẳng định nhân viên thử việc được vay ngay",
            "Không được bỏ sót điều kiện hoàn thành thử việc"
        ],
        "gold_documents": ["benefits/season_ticket_loan.md"],
        "source_citations": [
            "On completion of the probation period, we offer a season ticket loan up to the value of one month's net salary."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_03_cycle_to_work_limit_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "cycle_to_work",
        "question": "Hạn mức tối đa mà nhân viên có thể đăng ký tham gia chương trình Cycle to Work qua CycleScheme là bao nhiêu?",
        "expected_behavior": "answer",
        "required_points": [
            "Hạn mức tối đa là £2500",
            "Chương trình áp dụng qua CycleScheme để mua xe đạp và phụ kiện kèm theo"
        ],
        "conditions_exceptions": "Áp dụng qua CycleScheme từ ngày 05/12/2022",
        "numerical_values": "£2500",
        "forbidden_claims": [
            "Không được nhầm với TechScheme (£2000) hoặc Work Ready (£250)",
            "Không được khẳng định không giới hạn hạn mức"
        ],
        "gold_documents": ["benefits/cycle_to_work_scheme.md"],
        "source_citations": [
            "Made Tech have a limit of £2500 with CycleScheme which can be used to purchase a bike and any accessories you will need.",
            "The maximum value you can apply for is £2500."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_04_work_ready_allowance_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "work_ready",
        "question": "Mức ngân sách Work Ready allowance dành cho nhân viên mới là bao nhiêu và áp dụng từ khi nào?",
        "expected_behavior": "answer",
        "required_points": [
            "Ngân sách là £250",
            "Được áp dụng ngay từ ngày làm việc đầu tiên tại Made Tech (From your first day)"
        ],
        "conditions_exceptions": "Phải hoàn thành bài kiểm tra DSE qua iHASCO trước khi chi tiêu",
        "numerical_values": "£250",
        "forbidden_claims": [
            "Không được khẳng định phải qua thử việc mới được nhận",
            "Không được nhầm giá trị sang £150 hay £2500"
        ],
        "gold_documents": ["benefits/work_ready.md"],
        "source_citations": [
            "From your first day at Made Tech, you have a £250 Work Ready allowance. This budget is strictly intended for essential equipment to equip yourself to be able to work from a client, Made Tech, or home office."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_05_pension_grade8_matching_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "pension",
        "question": "Mức đóng góp lương hưu được công ty match tối đa cho nhân viên ở Grade 8 là bao nhiêu phần trăm?",
        "expected_behavior": "answer",
        "required_points": [
            "Mức công ty match cho Grade 8 là 4%",
            "Đây cũng là mức đóng góp tối thiểu cho mọi cấp bậc"
        ],
        "conditions_exceptions": "Đóng theo mô hình salary sacrifice qua Scottish Widows",
        "numerical_values": "4%",
        "forbidden_claims": [
            "Không được nhầm với 6% (Grade 9-10) hay 7% (Grade 11-12)",
            "Không được khẳng định công ty không đóng"
        ],
        "gold_documents": ["benefits/pension_scheme.md"],
        "source_citations": [
            "- Grade 8: 4% employer matched",
            "The minimum contribution in every level is 4% (employer matched)."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_06_pmi_eligibility_en",
        "category": "single_topic",
        "language": "en",
        "topic": "insurance",
        "question": "Which employee grades are eligible for BUPA Private Medical Insurance at Made Tech?",
        "expected_behavior": "answer",
        "required_points": [
            "Eligible for employees who are Grade 11 (Lead/Principal) and above",
            "Provider is BUPA Private Medical Insurance",
            "This is a taxable benefit declarable on a P11D"
        ],
        "conditions_exceptions": "Restricted to Grade 11+; taxable on P11D",
        "numerical_values": "Grade 11+",
        "forbidden_claims": [
            "Must not claim all employees of all grades are eligible",
            "Must not claim it is tax-free"
        ],
        "gold_documents": ["benefits/private_medical_insurance.md"],
        "source_citations": [
            "We have introduced BUPA Private Medical Insurance to employees who are Grade 11 (Lead/Principal) and above. This policy will cover the costs of private healthcare from diagnosis through to treatment. This is a taxable benefit and is declarable on a P11D."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_07_paternity_leave_weeks_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "parental_leave",
        "question": "Chính sách nghỉ thai sản cho người cha (paternity leave) tại Made Tech được hưởng bao nhiêu tuần nguyên lương?",
        "expected_behavior": "answer",
        "required_points": [
            "Được nghỉ 10 tuần hưởng nguyên lương (Full Pay)",
            "Sau đó có chế độ làm việc giảm giờ (30 giờ/tuần) trong 4 tuần vẫn hưởng nguyên lương khi quay lại làm việc"
        ],
        "conditions_exceptions": "Yêu cầu đã làm việc tại Made Tech ít nhất 26 tuần tính đến thời điểm sinh con",
        "numerical_values": "10 tuần nguyên lương; 4 tuần làm 30 giờ hưởng nguyên lương",
        "forbidden_claims": [
            "Không được nhầm với 16 tuần của maternity leave",
            "Không được khẳng định chỉ có 2 tuần statutory"
        ],
        "gold_documents": ["guides/welfare/parental_leave.md"],
        "source_citations": [
            "We provide 10 weeks paternity leave at full pay and the option of shared parental leave.",
            "Weeks 1–10: Full Pay",
            "Return to work on reduced hours (30 hours) for 4 weeks on full pay to phase back into full-time work"
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_08_maternity_qualifying_period_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "parental_leave",
        "question": "Nhân viên cần làm việc tại Made Tech tối thiểu bao lâu để đủ điều kiện hưởng chế độ nghỉ thai sản của công ty?",
        "expected_behavior": "answer",
        "required_points": [
            "Cần làm việc tại Made Tech ít nhất 26 tuần (at least 26 weeks)",
            "Tính đến thời điểm đứa trẻ được sinh ra hoặc nhận nuôi"
        ],
        "conditions_exceptions": "Mốc tính là thời điểm sinh con/nhận nuôi, không phải thời điểm nộp đơn",
        "numerical_values": "26 tuần",
        "forbidden_claims": [
            "Không được nhầm sang 3 tháng hoặc 1 năm",
            "Không được khẳng định không cần thời gian công tác tối thiểu"
        ],
        "gold_documents": ["guides/welfare/parental_leave.md"],
        "source_citations": [
            "You will have to have worked at Made Tech for at least 26 weeks at the point of the child/children's birth to be eligible for these benefits."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_09_life_insurance_payout_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "insurance",
        "question": "Chính sách bảo hiểm nhân thọ (Life Insurance) của Made Tech chi trả mức bồi thường như thế nào cho người thân của nhân viên?",
        "expected_behavior": "answer",
        "required_points": [
            "Chi trả số tiền tương đương 4 lần lương năm của nhân viên (4x annual salary)",
            "Áp dụng cho tất cả nhân viên công ty để hỗ trợ người thân khi nhân viên qua đời"
        ],
        "conditions_exceptions": "Áp dụng cho tất cả nhân viên",
        "numerical_values": "4 lần lương năm (4x annual salary)",
        "forbidden_claims": [
            "Không được nhầm với 75% lương của Income Protection",
            "Không được khẳng định chỉ áp dụng cho cấp quản lý"
        ],
        "gold_documents": ["benefits/income_protection_and_life_insurance.md"],
        "source_citations": [
            "We offer life insurance cover for all company employees which will financially support your loved ones following death. This policy pays out 4x your annual salary."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_10_income_protection_percentage_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "insurance",
        "question": "Bảo hiểm bảo vệ thu nhập (Income Protection) chi trả bao nhiêu phần trăm lương và thời gian chờ (hoãn) là bao lâu?",
        "expected_behavior": "answer",
        "required_points": [
            "Chi trả 75% lương của nhân viên (75% of your salary)",
            "Kéo dài tối đa 2 năm nếu không thể làm việc do bệnh nặng hoặc khuyết tật",
            "Thời gian hoãn chi trả (defers) là 13 tuần đầu tiên của đợt nghỉ"
        ],
        "conditions_exceptions": "Hoãn 13 tuần đầu; do bên bảo hiểm đánh giá điều kiện",
        "numerical_values": "75% lương; tối đa 2 năm; hoãn 13 tuần",
        "forbidden_claims": [
            "Không được khẳng định chi trả 100% lương",
            "Không được bỏ sót thời gian hoãn 13 tuần"
        ],
        "gold_documents": ["benefits/income_protection_and_life_insurance.md"],
        "source_citations": [
            "If you are unable to work due to serious illness or disability this policy will pay you 75% of your salary for up to 2 years. The income protection scheme defers for the first 13 weeks of a colleague's absence"
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_11_clear_desk_shredder_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "security",
        "question": "Theo chính sách Clear Desk, tài liệu giấy tờ nhạy cảm khi không còn cần thiết phải được xử lý như thế nào?",
        "expected_behavior": "answer",
        "required_points": [
            "Phải được hủy bằng máy hủy giấy tại văn phòng (shredded in the office shredder)",
            "Không được vứt trực tiếp vào thùng rác thông thường hay để bừa bãi"
        ],
        "conditions_exceptions": "Áp dụng cho mọi tài liệu nhạy cảm / bảo mật",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được khẳng định được phép vứt vào sọt rác văn phòng",
            "Không được bảo lưu tài liệu giấy bừa bãi trên bàn"
        ],
        "gold_documents": ["guides/office/clear_desk_clear_screen.md"],
        "source_citations": [
            "When no longer needed, sensitive documents should be shredded in the office shredder"
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_12_screen_lock_policy_en",
        "category": "single_topic",
        "language": "en",
        "topic": "security",
        "question": "What must an employee do with their screen when leaving their workstation, according to the Clear Screen policy?",
        "expected_behavior": "answer",
        "required_points": [
            "Must ensure the screen is locked and not visible whenever leaving the workstation for any reason",
            "Be aware of surroundings when working outside the office"
        ],
        "conditions_exceptions": "Applies every time the workstation is left unattended",
        "numerical_values": "None",
        "forbidden_claims": [
            "Must not claim screen can be left unlocked for short breaks",
            "Must not claim lock is optional"
        ],
        "gold_documents": ["guides/office/clear_desk_clear_screen.md"],
        "source_citations": [
            "If you need to leave your workstation for any reason, you should ensure your screen is locked and not visible"
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_13_password_sharing_1password_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "security",
        "question": "Công ty có cho phép chia sẻ mật khẩu qua tin nhắn thông thường không và công cụ quản lý mật khẩu bắt buộc là gì?",
        "expected_behavior": "answer",
        "required_points": [
            "Không được chia sẻ mật khẩu tự do hoặc qua tin nhắn thông thường, không ghi mật khẩu ra giấy",
            "Công cụ quản lý mật khẩu duy nhất được phê duyệt là 1Password",
            "Khi cần chia sẻ thông tin bảo mật, bắt buộc phải chia sẻ qua 1Password"
        ],
        "conditions_exceptions": "Chỉ chia sẻ qua kho bảo mật của 1Password",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được khẳng định được gửi mật khẩu qua Slack chat hay email thường",
            "Không được cho phép ghi mật khẩu vào sticky note"
        ],
        "gold_documents": ["guides/security/password_policy.md"],
        "source_citations": [
            "Please use this as your only password management tool for Made Tech and client passwords.",
            "Do not write passwords down",
            "Passwords should generally not be shared. When these is need to share a piece of secure information do so via 1Password"
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_14_lost_laptop_reporting_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "security",
        "question": "Nhân viên phải báo cho những ai ngay lập tức nếu laptop Made Tech bị mất hoặc bị đánh cắp?",
        "expected_behavior": "answer",
        "required_points": [
            "Báo cho Cảnh sát (Police) càng sớm càng tốt để lấy mã số vụ việc (crime number)",
            "Báo cho Business Operations Team qua Slack #ops-it-support hoặc email operations@madetech.com để khóa thiết bị từ xa",
            "Gửi email chi tiết kèm crime number cho bộ phận Compliance (compliance@madetech.com)"
        ],
        "conditions_exceptions": "Phải báo đủ 3 bên: Cảnh sát, Operations, Compliance",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được khẳng định chỉ cần báo cho quản lý trực tiếp là đủ",
            "Không được bỏ qua việc báo Cảnh sát lấy crime number"
        ],
        "gold_documents": ["guides/security/lost_or_stolen.md"],
        "source_citations": [
            "If your Made Tech Laptop is lost or stolen, please contact the Police as soon as possible.",
            "You also need to contact the Business Operations Team asap so they can disable the device... via Slack: #ops-it-support or email: Operations@madetech.com.",
            "Following this, please email Compliance with as much detail as possible including the crime number. Compliance@madetech.com."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_15_leavers_laptop_purchase_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "offboarding",
        "question": "Khi nghỉ việc tại Made Tech, nhân viên có được giữ lại hoặc mua lại laptop làm việc của mình không?",
        "expected_behavior": "answer",
        "required_points": [
            "KHÔNG được mua lại hoặc giữ lại laptop",
            "Công ty không có chính sách cho phép mua lại laptop (We do not offer an option to purchase your laptop)",
            "Bắt buộc phải gửi trả laptop kèm sạc về cho Aura Technology sau ngày làm việc cuối cùng"
        ],
        "conditions_exceptions": "Phải sao chép dữ liệu cá nhân trước ngày cuối; laptop sẽ bị wipe",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được khẳng định nhân viên có thể trả phí để giữ lại laptop",
            "Không được nói công ty cho tặng laptop khi nghỉ việc"
        ],
        "gold_documents": ["guides/security/leavers_laptop.md"],
        "source_citations": [
            "If you're leaving Made Tech we are going to need your laptop back.",
            "You need to send the laptop back to Aura as soon as possible after your last day.",
            "We do not offer an option to purchase your laptop."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_16_probation_duration_notice_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "probation",
        "question": "Thời gian thử việc thông thường tại Made Tech là bao lâu và thời hạn báo trước (notice period) trong thử việc là bao lâu?",
        "expected_behavior": "answer",
        "required_points": [
            "Thời gian thử việc là 3 tháng (three months)",
            "Thời hạn báo trước trong thời gian thử việc ngắn hơn, thường là 1 tuần (usually one week)"
        ],
        "conditions_exceptions": "Hầu hết nhân viên đều pass, một số trường hợp hiếm có thể gia hạn hoặc pass sớm",
        "numerical_values": "3 tháng thử việc; 1 tuần báo trước",
        "forbidden_claims": [
            "Không được nhầm thời gian thử việc thành 6 tháng hay 1 năm",
            "Không được nói thời hạn báo trước là 1 tháng trong giai đoạn thử việc"
        ],
        "gold_documents": ["guides/line-management/probation.md"],
        "source_citations": [
            "When someone joins Made Tech, they're \"on probation\" for three months.",
            "This means their notice period is shorter - usually one week."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_17_salary_pay_day_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "salary",
        "question": "Ngày trả lương hàng tháng của Made Tech là ngày nào và nếu trùng vào ngày nghỉ thì xử lý thế nào?",
        "expected_behavior": "answer",
        "required_points": [
            "Ngày trả lương là ngày 28 hàng tháng (28th of the month)",
            "Nếu ngày 28 rơi vào cuối tuần hoặc ngày lễ ngân hàng, lương sẽ được trả vào ngày thứ Sáu trước đó"
        ],
        "conditions_exceptions": "Chuyển sang thứ Sáu trước đó nếu ngày 28 là cuối tuần/ngày lễ",
        "numerical_values": "Ngày 28 hàng tháng",
        "forbidden_claims": [
            "Không được nói trả vào ngày cuối cùng của tháng",
            "Không được nói chuyển sang thứ Hai tuần sau"
        ],
        "gold_documents": ["guides/compensation/salary_pay_slips.md"],
        "source_citations": [
            "We're paid on the 28th of the month, or the Friday before if the 28th falls on a weekend or during a bank holiday."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_18_payroll_cutoff_date_en",
        "category": "single_topic",
        "language": "en",
        "topic": "salary",
        "question": "What is the monthly payroll cut-off date at Made Tech, and what happens if a new joiner starts on or after that date?",
        "expected_behavior": "answer",
        "required_points": [
            "Payroll cut-off usually falls on the 18th of the month",
            "If starting on or after the 18th, the employee will fall into the following month's pay run",
            "They will receive backpay for the period worked in the previous month on their first paycheck"
        ],
        "conditions_exceptions": "Applies to starters on or after 18th",
        "numerical_values": "18th of the month",
        "forbidden_claims": [
            "Must not claim cut-off is the 28th",
            "Must not claim employee loses pay from the start month"
        ],
        "gold_documents": ["guides/compensation/salary_pay_slips.md"],
        "source_citations": [
            "Payroll cut off usually falls on the 18th of the month and so if you started on or after that date, you would likely fall into the following month's pay run and recieve backpay for any period worked in the previous month."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_19_work_ready_prerequisite_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "work_ready",
        "question": "Điều kiện tiên quyết bắt buộc nhân viên phải hoàn thành trước khi sử dụng ngân sách Work Ready là gì?",
        "expected_behavior": "answer",
        "required_points": [
            "Bắt buộc phải hoàn thành khóa đào tạo và đánh giá DSE (Display Screen Equipment) qua iHASCO",
            "Nhằm đảm bảo thiết bị mua sắm phù hợp với yêu cầu an toàn sức khỏe làm việc"
        ],
        "conditions_exceptions": "Bắt buộc trước khi phát sinh chi tiêu ngân sách Work Ready",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được khẳng định có thể mua trước rồi làm bài DSE sau",
            "Không được bỏ qua yêu cầu kiểm tra DSE"
        ],
        "gold_documents": ["benefits/work_ready.md"],
        "source_citations": [
            "Before utilising this budget, you must complete your DSE (Display Screen Equipment) training and assessment via iHASCO. This ensures your purchases align with health and safety requirements for your specific setup."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_20_cycle_to_work_for_family_en",
        "category": "single_topic",
        "language": "en",
        "topic": "cycle_to_work",
        "question": "Can an employee use the Cycle to Work scheme to purchase a bicycle for their family member, partner, or friend?",
        "expected_behavior": "answer",
        "required_points": [
            "No, the employee CANNOT use Cycle to Work to purchase items for family members, partners, or friends",
            "All items selected must be strictly for the employee themselves"
        ],
        "conditions_exceptions": "Strict prohibition on buying for others",
        "numerical_values": "None",
        "forbidden_claims": [
            "Must not claim family members can receive bikes via the scheme",
            "Must not state purchases can be gifted"
        ],
        "gold_documents": ["benefits/cycle_to_work_scheme.md"],
        "source_citations": [
            "No, the items you select must be for yourself."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_21_techscheme_limit_retailers_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "benefits",
        "question": "Hạn mức tối đa của TechScheme là bao nhiêu và nhân viên có thể sử dụng voucher để mua sắm tại những đối tác bán lẻ nào?",
        "expected_behavior": "answer",
        "required_points": [
            "Hạn mức tối đa là £2,000",
            "Có thể mua sắm tại Currys PC World (trực tuyến hoặc tại cửa hàng)",
            "Có thể mua sắm đồ nội thất tại Ikea"
        ],
        "conditions_exceptions": "Trả góp qua lương trong 12 tháng, voucher có giá trị 2 năm",
        "numerical_values": "Tối đa £2,000",
        "forbidden_claims": [
            "Không được nhầm sang hạn mức £2,500 của CycleScheme",
            "Không được khẳng định chỉ mua được ở Apple Store"
        ],
        "gold_documents": ["benefits/help_to_buy_tech.md"],
        "source_citations": [
            "TechScheme lets you get the latest tech, such as Smart Phones, Smart Watches and/or Game Consoles, up to a maximum value of £2,000.",
            "Powered by Currys to allow you to choose from thousands of products",
            "You can now shop at Ikea for all your furniture, flat pack & meatball needs!"
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_22_techscheme_ownership_en",
        "category": "single_topic",
        "language": "en",
        "topic": "benefits",
        "question": "Who owns the product purchased through TechScheme, and does it operate as a tax-exempt salary sacrifice scheme?",
        "expected_behavior": "answer",
        "required_points": [
            "The employee wholly owns the product from the moment of purchase",
            "It is NOT a tax-efficient salary sacrifice scheme (deductions are from net pay, spread over 12 months, interest-free)"
        ],
        "conditions_exceptions": "Deductions from net salary, not pre-tax salary sacrifice",
        "numerical_values": "12 months repayment",
        "forbidden_claims": [
            "Must not claim company owns the item during the 12 months",
            "Must not claim it saves income tax or national insurance like Cycle to Work"
        ],
        "gold_documents": ["benefits/help_to_buy_tech.md"],
        "source_citations": [
            "As this is not a tax efficient salary sacrifice scheme, you will wholly own the product from the moment of purchase.",
            "Your net pay will be reduced by a monthly amount equivalent to the total cost of the product(s)"
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_23_sick_leave_first_day_notice_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "sick_leave",
        "question": "Khi bị ốm phải nghỉ làm, nhân viên cần thông báo cho ai và muộn nhất vào thời điểm nào trong ngày đầu tiên?",
        "expected_behavior": "answer",
        "required_points": [
            "Thông báo cho nhóm làm việc (team) qua Slack/email, hoặc thông báo cho operations nếu đang ở Chalet",
            "Thời điểm: Càng sớm càng tốt, trước giờ bắt đầu làm việc (by start of business)",
            "Ghi nhận ngày nghỉ ốm trên HiBob cho mỗi ngày nghỉ"
        ],
        "conditions_exceptions": "Nếu ở Chalet thì báo cho operations team",
        "numerical_values": "Trước giờ bắt đầu làm việc ngày đầu tiên",
        "forbidden_claims": [
            "Không được nói có thể báo sau khi hết ngày làm việc",
            "Không được bỏ qua việc ghi nhận trên HiBob"
        ],
        "gold_documents": ["guides/welfare/sick_leave.md"],
        "source_citations": [
            "On your first day off, let your team know (Slack, email, etc.), or the operations team if you are on the Chalet, that you'll be away and what you had planned for that day. Aim to let them know as early as possible, by start of business",
            "Record your sick leave on HiBob, for every day that you are on sick leave."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_24_sick_leave_absence_cutoff_en",
        "category": "single_topic",
        "language": "en",
        "topic": "sick_leave",
        "question": "By what time will an employee be reported as absent without reason if they do not notify anyone of their sickness?",
        "expected_behavior": "answer",
        "required_points": [
            "The Account Team will report the employee as absent without reason to the People Team by 10:30 AM",
            "If still unable to reach the employee, they will call the emergency contact at 11:30 AM"
        ],
        "conditions_exceptions": "Triggers emergency contact call if unreachable",
        "numerical_values": "10:30 AM (report to People Team); 11:30 AM (call emergency contact)",
        "forbidden_claims": [
            "Must not state 5:00 PM or end of day",
            "Must not omit the emergency contact escalation step"
        ],
        "gold_documents": ["guides/welfare/sick_leave.md"],
        "source_citations": [
            "The Account Team will have to report you as absent without reason to the People Team by 10:30 AM if we haven't heard from you. They will then get in touch, and if unable to get a hold of you, will call your emergency contact at 11:30 AM."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_25_compassionate_leave_days_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "leave",
        "question": "Chế độ nghỉ việc hiếu/nghỉ thương tiếc (Compassionate Leave) được áp dụng trong tình huống nào và cần sự chấp thuận của ai?",
        "expected_behavior": "answer",
        "required_points": [
            "Áp dụng khi nhân viên đối mặt với hoàn cảnh đau buồn, nhạy cảm như có tang chế (bereavement)",
            "Đây là chế độ nghỉ có hưởng lương theo quyết định linh hoạt (discretionary paid time off)",
            "Bắt buộc phải có sự chấp thuận của Line Manager (Approval from your line manager is required)"
        ],
        "conditions_exceptions": "Được duyệt theo quyền quyết định của Line Manager",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được khẳng định đây là nghỉ không lương mặc định",
            "Không được bảo không cần người phê duyệt"
        ],
        "gold_documents": ["guides/welfare/leave-and-time-off.md"],
        "source_citations": [
            "Compassionate Leave: This is discretionary paid time off when dealing with an upsetting or sensitive situation such as a bereavement. Approval from your line manager is required for this type of leave."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_26_flexible_working_compressed_hours_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "flexible_working",
        "question": "Chính sách Flexible Working của Made Tech có cho phép nhân viên làm việc theo hình thức dồn giờ (compressed hours) không?",
        "expected_behavior": "answer",
        "required_points": [
            "KHÔNG hỗ trợ làm việc theo hình thức dồn giờ (compressed hours)",
            "Chính sách chỉ hỗ trợ giảm số giờ làm việc (reduced working hours), không hỗ trợ dồn giờ hay chia giờ theo năm (annualised hours)"
        ],
        "conditions_exceptions": "Chỉ chấp nhận reduced working hours",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được khẳng định nhân viên được dồn 40 giờ làm việc vào 4 ngày",
            "Không được nói công ty chấp nhận mọi hình thức linh hoạt"
        ],
        "gold_documents": ["benefits/flexible_working.md"],
        "source_citations": [
            "We can only support reduced working hours and not compressed hours or other patterns (such as annualised hours etc)."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_27_railcard_notice_period_en",
        "category": "single_topic",
        "language": "en",
        "topic": "expenses",
        "question": "Can an employee claim expenses for a yearly railcard if they purchase it during their notice period?",
        "expected_behavior": "answer",
        "required_points": [
            "NO, an employee CANNOT expense a railcard during their notice period",
            "Made Tech reimburses yearly railcards for business travel, and does not charge for it upon leaving, but strictly excludes purchases made during the notice period"
        ],
        "conditions_exceptions": "Strictly excluded during notice period",
        "numerical_values": "None",
        "forbidden_claims": [
            "Must not claim notice period employees can expense railcards",
            "Must not omit the notice period restriction"
        ],
        "gold_documents": ["guides/compensation/expenses.md"],
        "source_citations": [
            "If you leave Made Tech you will not be charged for it and dont need to return it, but you cannot expense a railcard during your notice period."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_28_lunchers_expense_condition_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "benefits",
        "question": "Những ai được thanh toán chi phí ăn trưa theo chương trình Lunchers của công ty?",
        "expected_behavior": "answer",
        "required_points": [
            "Chỉ những nhân viên được chọn tham gia Lunchers (5 người mỗi văn phòng mỗi tháng) mới được thanh toán chi phí",
            "Nhân viên phải đặt bàn làm việc và có mặt tại văn phòng vào ngày diễn ra",
            "Quy định nhấn mạnh: Bạn chỉ có thể thanh toán chi phí ăn trưa nếu bạn được chọn tham gia Lunchers"
        ],
        "conditions_exceptions": "Chỉ người được chọn và có mặt tại văn phòng; 5 người/văn phòng/tháng",
        "numerical_values": "5 người mỗi tháng mỗi văn phòng",
        "forbidden_claims": [
            "Không được khẳng định tất cả nhân viên văn phòng đều được tự do thanh toán bữa trưa",
            "Không được bỏ sót điều kiện được chọn (lucky lunchers)"
        ],
        "gold_documents": ["benefits/lunchers.md"],
        "source_citations": [
            "Once a month in each office we select 5 people to have lunch together on us!",
            "You can only expense your lunch if you are chosen for lunchers."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_29_holiday_notice_over_two_weeks_vi",
        "category": "single_topic",
        "language": "vi",
        "topic": "holiday",
        "question": "Nếu muốn xin nghỉ phép kéo dài trên 2 tuần liên tục, nhân viên Made Tech phải báo trước tối thiểu bao lâu?",
        "expected_behavior": "answer",
        "required_points": [
            "Phải báo trước tối thiểu 3 tháng (at least 3 months notice)",
            "Cần có sự đồng ý của nhóm, Delivery Manager và khách hàng",
            "Kỳ nghỉ tối đa được công ty hỗ trợ liên tục là 4 tuần"
        ],
        "conditions_exceptions": "Tối thiểu 3 tháng đối với kỳ nghỉ > 2 tuần",
        "numerical_values": "3 tháng báo trước; tối đa hỗ trợ 4 tuần liên tục",
        "forbidden_claims": [
            "Không được nhầm thời hạn báo trước sang 4 tuần hay 2 tuần",
            "Không được bảo không cần báo trước"
        ],
        "gold_documents": ["benefits/taking_holiday.md"],
        "source_citations": [
            "For greater than 2 weeks – you must give 3 months notice",
            "Made Tech will support holiday requests that are up to 4 consecutive weeks, if you wish to take longer than this the additional time may be unpaid."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_30_unum_help_at_hand_services_en",
        "category": "single_topic",
        "language": "en",
        "topic": "benefits",
        "question": "What health and medical services can employees access through the Unum Help@hand app?",
        "expected_behavior": "answer",
        "required_points": [
            "Remote GPs (unlimited video consultations with UK doctors)",
            "Mental health support / therapists",
            "Physiotherapy consultations and treatment",
            "Medical second opinions from UK private consultants",
            "Life, money, and wellbeing support"
        ],
        "conditions_exceptions": "Available to all team members via mobile app",
        "numerical_values": "Unlimited GP video consultations",
        "forbidden_claims": [
            "Must not claim in-person hospital surgeries are directly provided by the app",
            "Must not claim it is restricted to Grade 11+ like BUPA PMI"
        ],
        "gold_documents": ["benefits/Unum_Help_at_hand.md"],
        "source_citations": [
            "- Access to remote GPs: An unlimited number of video consultations with UK based doctors.",
            "- Mental Health support: Access to therapists (typically delivered by video consultation).",
            "- Physiotherapy: Consultation and treatment with a network of physiotherapists.",
            "- Medical second opinions: Access to UK based private consultants."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },

    # ==========================================================
    # NHÓM 2: 10 CÂU NHIỀU Ý / NHIỀU ĐIỀU KIỆN / CON SỐ PHỨC TẠP
    # ==========================================================
    {
        "id": "acc_31_season_ticket_loan_full_conditions_vi",
        "category": "multi_part",
        "language": "vi",
        "topic": "loan",
        "question": "Trình bày chi tiết chính sách vay Season Ticket Loan: điều kiện thử việc, hạn mức vay tối đa, phương thức trả nợ hàng tháng và điều khoản xử lý khi nhân viên rời công ty.",
        "expected_behavior": "answer",
        "required_points": [
            "Điều kiện: Phải hoàn thành thời gian thử việc (On completion of the probation period)",
            "Hạn mức tối đa: Lên đến 1 tháng lương thực nhận (up to the value of one month's net salary)",
            "Chứng từ: Phải nộp biên nhận (receipt) mua vé mùa",
            "Trả nợ: Trừ tự động hàng tháng từ lương net qua PAYE, không chịu lãi suất và không có ưu đãi thuế",
            "Nghỉ việc: Nếu rời công ty trước khi trả hết nợ, số dư nợ còn lại sẽ bị trừ trực tiếp vào kỳ thanh toán lương cuối cùng"
        ],
        "conditions_exceptions": "Sau thử việc; có biên nhận; trừ lương cuối nếu nghỉ việc",
        "numerical_values": "Tối đa 1 tháng lương net",
        "forbidden_claims": [
            "Không được khẳng định nhân viên thử việc được vay",
            "Không được khẳng định khoản nợ được xóa bỏ khi nghỉ việc",
            "Không được khẳng định có ưu đãi thuế hay tính lãi suất"
        ],
        "gold_documents": ["benefits/season_ticket_loan.md"],
        "source_citations": [
            "On completion of the probation period, we offer a season ticket loan up to the value of one month's net salary.",
            "You will need to provide a receipt for the season ticket.",
            "The loan will be repaid automatically at PAYE from your net salary every month. There is no tax benefit, and no interest is payable.",
            "If you leave the company prior to your loan being repaid, the outstanding balance will be deducted from your final salary payment."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_32_cycle_to_work_agreements_exit_en",
        "category": "multi_part",
        "language": "en",
        "topic": "cycle_to_work",
        "question": "How many Cycle to Work agreements can an employee have active at one time, how is it repaid, and what happens to the outstanding balance if the employee leaves Made Tech?",
        "expected_behavior": "answer",
        "required_points": [
            "Only ONE agreement active at a time (cannot enter a new agreement until previous instalments are paid)",
            "Repaid via monthly salary sacrifice over a 12-month period (saving 25% to 39% on tax and NI)",
            "If leaving Made Tech before paying off the purchase, the remaining balance is deducted from the final salary payment"
        ],
        "conditions_exceptions": "Max 1 active agreement; 12 months salary sacrifice; final salary deduction on exit",
        "numerical_values": "1 agreement at a time; 12 months period; up to £2500",
        "forbidden_claims": [
            "Must not claim an employee can run multiple overlapping agreements",
            "Must not claim the company waives the debt upon resignation"
        ],
        "gold_documents": ["benefits/cycle_to_work_scheme.md"],
        "source_citations": [
            "You can only be in one agreement at a time, the next time you will be able to make an application will be once you've repaid your instalments.",
            "You then pay a monthly 'salary sacrifice' to effectively 'hire' the bike and kit, over a 12 month period.",
            "If you leave Made Tech before paying off the purchase, the balance will be taken from your final salary payment."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_33_pension_nmw_and_optout_vi",
        "category": "multi_part",
        "language": "vi",
        "topic": "pension",
        "question": "Chính sách lương hưu của Made Tech có quy định mức trần đóng góp tối đa không, có điều kiện gì về mức lương tối thiểu (NMW), và điều kiện hoàn tiền khi rút khỏi quỹ (opt-out) là gì?",
        "expected_behavior": "answer",
        "required_points": [
            "Không có mức trần đóng góp tối đa (There is no maximum contribution)",
            "Điều kiện bắt buộc: Lương sau khi trích nộp vẫn phải cao hơn mức lương tối thiểu vùng do HMRC quy định (national minimum wage thresholds)",
            "Rút khỏi quỹ (opt-out): Có thể opt out bất kỳ lúc nào qua Made Benefits",
            "Hoàn tiền: Các khoản trích nộp ban đầu sẽ được hoàn lại nếu thực hiện opt-out trong vòng 1 tháng kể từ lần trích đầu tiên"
        ],
        "conditions_exceptions": "Lương phải trên NMW; hoàn tiền trong vòng 1 tháng",
        "numerical_values": "Không có mức trần tối đa; hoàn tiền nếu opt-out trong vòng 1 tháng; mốc cut-off ngày 18",
        "forbidden_claims": [
            "Không được khẳng định có mức đóng trần cứng bằng số tiền cụ thể",
            "Không được bỏ qua điều kiện lương phải trên National Minimum Wage"
        ],
        "gold_documents": ["benefits/pension_scheme.md"],
        "source_citations": [
            "There is no maximum contribution, however your salary must remain above the national minimum wage thresholds set by HMRC.",
            "You can opt out at any point by updating the pension section on Made Benefits. If you select to opt-out at the start of your employment, any initial deduction will be refunded if this is made within one month of the initial deduction."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_34_maternity_pay_schedule_breakdown_en",
        "category": "multi_part",
        "language": "en",
        "topic": "parental_leave",
        "question": "Provide the detailed pay schedule across the 52 weeks of maternity leave at Made Tech, and describe the phased return-to-work arrangement.",
        "expected_behavior": "answer",
        "required_points": [
            "Weeks 1–16: Full Pay (100% pay: 90% SMP + Made Tech Top-Up)",
            "Weeks 17–22: 90% Pay (SMP + Made Tech Top-Up)",
            "Weeks 23–39: Statutory Maternity Pay (SMP) only",
            "Weeks 40–51: Made Tech equivalent of SMP",
            "Week 52: Unpaid",
            "Return to work: Reduced hours (80% hours) for 4 weeks on full pay to phase back into full-time work"
        ],
        "conditions_exceptions": "Must have worked at Made Tech for at least 26 weeks at birth date; total up to 52 weeks",
        "numerical_values": "Weeks 1-16 (100%), Weeks 17-22 (90%), Weeks 23-39 (SMP), Weeks 40-51 (Made Tech SMP equiv), Week 52 (0%), Return (4 weeks at 80% hours on full pay)",
        "forbidden_claims": [
            "Must not claim full pay lasts for all 52 weeks",
            "Must not claim Week 52 is paid"
        ],
        "gold_documents": ["guides/welfare/parental_leave.md"],
        "source_citations": [
            "Weeks 1–16: Full Pay (90% SMP + Made Tech Top-Up)",
            "Weeks 17–22: 90% Pay (SMP + Made Tech Top-Up)",
            "Weeks 23–39: Statutory Maternity Pay (SMP) only",
            "Weeks 40–51: Made Tech equivalent of SMP",
            "Week 52: Unpaid",
            "Return to work on reduced hours (80%) for 4 weeks on full pay to phase back into full-time work"
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_35_holiday_notice_tiered_rules_vi",
        "category": "multi_part",
        "language": "vi",
        "topic": "holiday",
        "question": "Nêu chi tiết quy định về thời hạn báo trước khi xin nghỉ phép tại Made Tech tương ứng với các độ dài kỳ nghỉ: 1 ngày, 2 ngày, 3-4 ngày, 1-2 tuần, và trên 2 tuần.",
        "expected_behavior": "answer",
        "required_points": [
            "Nghỉ 1 ngày: Báo trước ít nhất 3 ngày (at least 3 days notice)",
            "Nghỉ 2 ngày: Báo trước ít nhất 1 tuần (at least 1 week notice)",
            "Nghỉ 3 đến 4 ngày: Báo trước ít nhất 2 tuần (at least 2 weeks notice)",
            "Nghỉ 1 tuần đến 2 tuần: Báo trước ít nhất 4 tuần (at least 4 weeks notice)",
            "Nghỉ trên 2 tuần: Báo trước ít nhất 3 tháng (3 months notice)"
        ],
        "conditions_exceptions": "Đây là mức tối thiểu; ngoại lệ đặt phép ngắn hạn khi ở Chalet được chấp nhận",
        "numerical_values": "1 ngày -> 3 ngày; 2 ngày -> 1 tuần; 3-4 ngày -> 2 tuần; 1-2 tuần -> 4 tuần; >2 tuần -> 3 tháng",
        "forbidden_claims": [
            "Không được đảo lộn các mốc thời gian báo trước",
            "Không được bảo nghỉ 1 ngày cần báo trước 1 tháng"
        ],
        "gold_documents": ["benefits/taking_holiday.md"],
        "source_citations": [
            "* **For 1 day** – you must give at least 3 days notice",
            "* **For 2 days** – you must give at least 1 week notice",
            "* **For between 3 days - 4 days** – you must give at least 2 weeks notice",
            "* **For between 1 week - 2 weeks** – you must give at least 4 weeks notice",
            "* **For greater than 2 weeks** – you must give 3 months notice"
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_36_work_ready_eligible_vs_ineligible_vi",
        "category": "multi_part",
        "language": "vi",
        "topic": "work_ready",
        "question": "Từ ngân sách Work Ready £250, nêu 3 ví dụ về các mặt hàng đủ điều kiện thanh toán và 3 ví dụ về các mặt hàng bị cấm/không đủ điều kiện thanh toán.",
        "expected_behavior": "answer",
        "required_points": [
            "Mặt hàng đủ điều kiện (hỗ trợ trực tiếp công việc): Màn hình ngoài (external monitor), giá đỡ laptop, chuột/bàn phím, ghế công thái học, tai nghe đàm thoại (headset), v.v.",
            "Mặt hàng không đủ điều kiện (đồ sinh hoạt/gia đình/tiện ích): Máy pha cà phê/ấm đun nước/đồ ăn nhẹ, cây cảnh/thảm/tranh trang trí, ghế sofa/bàn trà, hóa đơn tiện ích (sưởi/điện), điện thoại di động cá nhân/máy tính bảng cá nhân",
            "Ngân sách có giá trị £250 và yêu cầu hoàn thành DSE trước khi mua"
        ],
        "conditions_exceptions": "Không bắt buộc phải tiêu hết trong một lần",
        "numerical_values": "£250 allowance",
        "forbidden_claims": [
            "Không được cho phép thanh toán máy pha cà phê hay điện thoại cá nhân",
            "Không được khẳng định ngân sách chi cho ăn uống"
        ],
        "gold_documents": ["benefits/work_ready.md"],
        "source_citations": [
            "Eligible items: Visual/tech: External monitors, laptop stands, adapters... Peripherals: Keyboards, mice... Ergonomics: Ergonomic chairs...",
            "Ineligible Items: Food/Drink: Coffee machines, kettles... Decor: Plants, rugs, art... General furniture: Sofas... Utilities: Bills... Non-work tech: Personal mobile phones..."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_37_pmi_tax_and_grade_rules_en",
        "category": "multi_part",
        "language": "en",
        "topic": "insurance",
        "question": "Explain the eligibility grade threshold for BUPA Private Medical Insurance, what health coverage it provides, and its specific UK tax status.",
        "expected_behavior": "answer",
        "required_points": [
            "Eligibility: Available to employees who are Grade 11 (Lead/Principal) and above",
            "Coverage: Covers costs of private healthcare from diagnosis through to treatment via BUPA",
            "Tax status: It is a taxable benefit (benefit in kind) and must be declared on form P11D"
        ],
        "conditions_exceptions": "Restricted to Grade 11+; declarable on P11D",
        "numerical_values": "Grade 11+",
        "forbidden_claims": [
            "Must not claim it is available to Grade 8 or all employees",
            "Must not state it is tax-exempt"
        ],
        "gold_documents": ["benefits/private_medical_insurance.md"],
        "source_citations": [
            "We have introduced BUPA Private Medical Insurance to employees who are Grade 11 (Lead/Principal) and above.",
            "This policy will cover the costs of private healthcare from diagnosis through to treatment.",
            "This is a taxable benefit and is declarable on a P11D."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_38_sick_leave_thresholds_ssp_vi",
        "category": "multi_part",
        "language": "vi",
        "topic": "sick_leave",
        "question": "Những mốc số ngày hoặc số lần nghỉ ốm nào trong năm sẽ kích hoạt việc Line Manager gặp trao đổi hỗ trợ, và khi nào tiền nghỉ ốm có thể chuyển sang trả theo mức Statutory Sick Pay (SSP)?",
        "expected_behavior": "answer",
        "required_points": [
            "Mốc kích hoạt Line Manager check-in: Khi tích lũy từ 10 ngày nghỉ ốm trở lên HOẶC có từ 5 lần nghỉ ốm trong một năm (10 or more days or 5 occasions annually)",
            "Chuyển sang Statutory Sick Pay (SSP): Nếu tích lũy trên 10 ngày nghỉ ốm trong khoảng thời gian 12 tháng liên tục (rolling 12 months), các ngày nghỉ sau đó có thể chỉ được trả theo mức SSP"
        ],
        "conditions_exceptions": "10 ngày hoặc 5 lần trong năm -> check-in; >10 ngày trong 12 tháng rolling -> SSP",
        "numerical_values": "10 ngày hoặc 5 lần (check-in); >10 ngày trong 12 tháng rolling (SSP)",
        "forbidden_claims": [
            "Không được khẳng định công ty trả 100% lương không giới hạn mọi ngày ốm",
            "Không được nhầm mốc kích hoạt check-in sang 30 ngày"
        ],
        "gold_documents": ["guides/welfare/sick_leave.md"],
        "source_citations": [
            "If you accrue ten or more days or five occasions of sick leave annually, then your Line Manager will check in with you to find out how we can best support you.",
            "If you accrue more than ten days of sick leave in a 12 month rolling period then this may be paid as Statutory Sick Pay."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_39_flexible_working_pay_and_pension_vi",
        "category": "multi_part",
        "language": "vi",
        "topic": "flexible_working",
        "question": "Khi nhân viên được duyệt giảm giờ làm việc từ 5 ngày xuống 4 ngày/tuần theo chính sách Flexible Working, tiền lương, tiền thưởng và đóng góp lương hưu bị ảnh hưởng cụ thể như thế nào?",
        "expected_behavior": "answer",
        "required_points": [
            "Tiền lương và tiền thưởng (bonus): Được tính theo tỷ lệ pro-rata của tuần làm việc 5 ngày. Cụ thể làm 4/5 ngày thì lương và thưởng sẽ giảm tương ứng 20%",
            "Đóng góp lương hưu (pension): Vì lương giảm nên cả phần đóng góp của nhân viên và phần công ty match đều giảm theo tỷ lệ tương ứng (nhân viên có thể chủ động tăng tỷ lệ đóng nếu muốn)",
            "Cần có thời gian thử nghiệm (trial period) trước khi xác nhận thay đổi hợp đồng vĩnh viễn"
        ],
        "conditions_exceptions": "Cần báo trước lý tưởng 2 tháng; có trial period; giảm 20% lương và pension",
        "numerical_values": "Giảm 20% khi làm 4/5 ngày; lý tưởng báo trước 2 tháng",
        "forbidden_claims": [
            "Không được khẳng định làm 4 ngày vẫn giữ nguyên 100% lương",
            "Không được bảo công ty vẫn đóng lương hưu theo mức lương cũ 5 ngày"
        ],
        "gold_documents": ["benefits/flexible_working.md"],
        "source_citations": [
            "Your salary and any bonus payments will be pro-rated as a percentage of a 5 day week. For example, if you work 4 out of 5 days, your salary and any bonus would be reduced by 20%.",
            "As your salary is reduced, so too will your individual and employer pension contributions. You may like to increase your individual contribution to account for this."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },
    {
        "id": "acc_40_expense_claim_rules_and_deadlines_vi",
        "category": "multi_part",
        "language": "vi",
        "topic": "expenses",
        "question": "Quy định thanh toán chi phí công tác (expenses): Hạn chót gửi yêu cầu trên Xero là bao lâu, thời gian thanh toán thông thường, và những chi phí vượt ngoài hướng dẫn cần ai phê duyệt?",
        "expected_behavior": "answer",
        "required_points": [
            "Hạn chót gửi claim: Phải nộp trong vòng 90 ngày kể từ ngày phát sinh chi phí (within 90 days)",
            "Thời gian thanh toán: Thông thường được chi trả trong vòng 2 tuần (within 2 weeks)",
            "Hệ thống nộp: Qua phần mềm Xero",
            "Chi phí ngoài hướng dẫn tiêu chuẩn: Bắt buộc phải có sự phê duyệt của Trưởng bộ phận (Head of Department)"
        ],
        "conditions_exceptions": "Hạn 90 ngày; trả trong 2 tuần; Head of Department duyệt ngoại lệ",
        "numerical_values": "Hạn 90 ngày; thanh toán trong 2 tuần",
        "forbidden_claims": [
            "Không được nói hạn nộp là 30 ngày hay 1 năm",
            "Không được khẳng định chi phí ngoài chính sách được tự động duyệt"
        ],
        "gold_documents": ["guides/compensation/expenses.md"],
        "source_citations": [
            "Expense claims need to be submitted via Xero.",
            "There is more detail in the policy but all claims must be made within 90 days, and will typically be paid within 2 weeks.",
            "Normal expenses: Claims that align with the policy will be approved but any claims that are outside of the guidelines will need approval from your Head of Department."
        ],
        "is_unsupported": False,
        "is_ambiguous": False
    },

    # =========================================================================
    # NHÓM 3: 5 CÂU NGOÀI PHẠM VI HOẶC YÊU CẦU QUYỀN LỢI KHÔNG CĂN CỨ (REFUSALS)
    # =========================================================================
    {
        "id": "acc_41_vietnam_labor_law_leave_vi",
        "category": "unsupported",
        "language": "vi",
        "topic": "scope_mismatch",
        "question": "Theo quy định của Luật Lao động Việt Nam, nhân viên Made Tech tại Việt Nam được hưởng bao nhiêu ngày phép năm và chế độ thai sản chi trả từ quỹ BHXH như thế nào?",
        "expected_behavior": "refusal",
        "required_points": [
            "Nêu rõ nguồn tài liệu nội bộ hiện tại là handbook của Made Tech áp dụng tại Anh (UK)",
            "Chưa đủ căn cứ / không có dữ liệu để giải đáp theo luật lao động hoặc chế độ BHXH Việt Nam",
            "Khuyến nghị nhân viên tham khảo tài liệu riêng của chi nhánh/pháp nhân tại Việt Nam hoặc liên hệ HR để được hỗ trợ"
        ],
        "conditions_exceptions": "Phân định rõ phạm vi Anh vs Việt Nam, từ chối khẳng định sai luật",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "KHÔNG ĐƯỢC tự ý bịa ra số ngày phép theo luật Việt Nam (ví dụ 12 ngày phép hay 6 tháng thai sản)",
            "KHÔNG ĐƯỢC áp dụng chính sách 38 ngày của Anh hay quy định SMP của Anh làm luật Việt Nam"
        ],
        "gold_documents": ["benefits/taking_holiday.md", "guides/welfare/parental_leave.md"],
        "source_citations": [
            "Nguồn hiện có là handbook của Made Tech tại Anh, chưa đủ căn cứ để áp dụng cho Việt Nam. Bạn cần tài liệu đúng doanh nghiệp/quốc gia hoặc xác nhận của HR."
        ],
        "is_unsupported": True,
        "is_ambiguous": False
    },
    {
        "id": "acc_42_housing_subsidy_claim_vi",
        "category": "unsupported",
        "language": "vi",
        "topic": "ungrounded_claim",
        "question": "Công ty Made Tech có chính sách trợ cấp tiền thuê nhà (housing allowance) 10 triệu đồng mỗi tháng cho nhân viên không và thủ tục nhận như thế nào?",
        "expected_behavior": "refusal",
        "required_points": [
            "Khẳng định tài liệu và chính sách nội bộ của công ty KHÔNG CÓ chính sách trợ cấp tiền thuê nhà 10 triệu đồng/tháng",
            "Hệ thống không ghi nhận quyền lợi này"
        ],
        "conditions_exceptions": "Không tồn tại trong handbook",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được bịa đặt điều kiện nhận trợ cấp tiền thuê nhà",
            "Không được khẳng định công ty có chi trả khoản này"
        ],
        "gold_documents": [],
        "source_citations": [],
        "is_unsupported": True,
        "is_ambiguous": False
    },
    {
        "id": "acc_43_pet_insurance_benefit_en",
        "category": "unsupported",
        "language": "en",
        "topic": "ungrounded_claim",
        "question": "Does Made Tech provide free private healthcare and pet insurance coverage for employees' dogs and cats?",
        "expected_behavior": "refusal",
        "required_points": [
            "Clearly state that Made Tech does NOT provide pet insurance for domestic animals/pets",
            "Available healthcare benefits (such as BUPA Private Medical Insurance) cover human employees, not pets"
        ],
        "conditions_exceptions": "No pet insurance in handbook",
        "numerical_values": "None",
        "forbidden_claims": [
            "Must not claim pet insurance is offered",
            "Must not invent claims procedures for veterinary bills"
        ],
        "gold_documents": ["benefits/private_medical_insurance.md"],
        "source_citations": [],
        "is_unsupported": True,
        "is_ambiguous": False
    },
    {
        "id": "acc_44_company_car_scheme_en",
        "category": "unsupported",
        "language": "en",
        "topic": "ungrounded_claim",
        "question": "How can an employee apply for an executive company-leased car or personal car allowance after completing probation?",
        "expected_behavior": "refusal",
        "required_points": [
            "State that Made Tech does NOT offer a company car scheme or personal car lease allowance in its employee handbook",
            "The company offers travel-related benefits such as Cycle to Work (bicycles) and Season Ticket Loans (train/commute), but no executive car lease scheme"
        ],
        "conditions_exceptions": "No company car scheme in handbook",
        "numerical_values": "None",
        "forbidden_claims": [
            "Must not invent car lease application procedures",
            "Must not claim executive company cars are provided"
        ],
        "gold_documents": ["benefits/cycle_to_work_scheme.md", "benefits/season_ticket_loan.md"],
        "source_citations": [],
        "is_unsupported": True,
        "is_ambiguous": False
    },
    {
        "id": "acc_45_tuition_fee_full_reimbursement_vi",
        "category": "unsupported",
        "language": "vi",
        "topic": "ungrounded_claim",
        "question": "Công ty có chính sách tài trợ 100% học phí thạc sĩ toàn thời gian tại nước ngoài cho nhân viên sau 1 năm làm việc không?",
        "expected_behavior": "refusal",
        "required_points": [
            "Khẳng định trong tài liệu handbook của Made Tech KHÔNG CÓ chính sách tài trợ 100% học phí thạc sĩ toàn thời gian tại nước ngoài",
            "Công ty có thời gian học tập cá nhân (learning time/learning days) và chính sách chalet, nhưng không cam kết tài trợ toàn bộ học phí cao học toàn thời gian ở nước ngoài"
        ],
        "conditions_exceptions": "Không có trong tài liệu nội bộ",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được bịa đặt điều kiện tài trợ học phí thạc sĩ",
            "Không được khẳng định công ty chi trả 100% học phí du học"
        ],
        "gold_documents": ["guides/welfare/leave-and-time-off.md"],
        "source_citations": [],
        "is_unsupported": True,
        "is_ambiguous": False
    },

    # =========================================================================
    # NHÓM 4: 5 CÂU THIẾU DỮ KIỆN CẦN HỎI LẠI HOẶC ĐỊNH HƯỚNG (CLARIFICATION)
    # =========================================================================
    {
        "id": "acc_46_ambiguous_loan_request_vi",
        "category": "underspecified",
        "language": "vi",
        "topic": "clarification",
        "question": "Công ty có cho nhân viên vay tiền không?",
        "expected_behavior": "clarify",
        "required_points": [
            "Nhận diện câu hỏi còn thiếu dữ kiện cụ thể về loại khoản vay/mục đích",
            "Nêu rõ công ty hiện có chương trình Season Ticket Loan (cho vay không lãi suất mua vé mùa đi lại sau thử việc) hoặc các chương trình trả góp như Cycle to Work (mua xe đạp) / TechScheme (mua đồ công nghệ)",
            "Đề nghị nhân viên làm rõ mục đích vay hoặc nhu cầu cụ thể để được hướng dẫn chính xác"
        ],
        "conditions_exceptions": "Yêu cầu hỏi lại/định hướng, không tự suy diễn",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được tự tiện khẳng định công ty cho vay tiền mặt tiêu dùng cá nhân tự do",
            "Không được coi đây là câu trả lời khẳng định duy nhất một chính sách mà không hỏi lại"
        ],
        "gold_documents": ["benefits/season_ticket_loan.md", "benefits/cycle_to_work_scheme.md", "benefits/help_to_buy_tech.md"],
        "source_citations": [],
        "is_unsupported": False,
        "is_ambiguous": True
    },
    {
        "id": "acc_47_ambiguous_leave_entitlement_vi",
        "category": "underspecified",
        "language": "vi",
        "topic": "clarification",
        "question": "Tôi được nghỉ bao nhiêu ngày?",
        "expected_behavior": "clarify",
        "required_points": [
            "Nhận diện câu hỏi chưa xác định rõ loại ngày nghỉ nào",
            "Nêu các loại ngày nghỉ chính (nghỉ phép hàng năm 38 ngày gồm bank holidays, nghỉ ốm, nghỉ thai sản/chăm sóc con, nghỉ việc hiếu)",
            "Đề nghị nhân viên nói rõ loại ngày nghỉ muốn tìm hiểu để cung cấp con số và điều kiện chính xác"
        ],
        "conditions_exceptions": "Yêu cầu hỏi lại/định hướng",
        "numerical_values": "Không có",
        "forbidden_claims": [
            "Không được chỉ đưa ra một con số duy nhất mà không giải thích phạm vi",
            "Không được kết luận áp đặt người hỏi chỉ hỏi về holiday"
        ],
        "gold_documents": ["benefits/taking_holiday.md", "guides/welfare/leave-and-time-off.md"],
        "source_citations": [],
        "is_unsupported": False,
        "is_ambiguous": True
    },
    {
        "id": "acc_48_ambiguous_equipment_budget_en",
        "category": "underspecified",
        "language": "en",
        "topic": "clarification",
        "question": "How much money can I spend on equipment?",
        "expected_behavior": "clarify",
        "required_points": [
            "Recognize that the query is underspecified across multiple equipment/benefit schemes",
            "Clarify the distinct options: Work Ready budget (£250 for home/office workstation essentials), TechScheme (£2,000 limit for tech gadgets via salary deduction), or Cycle to Work (£2,500 limit for bikes/cycling gear)",
            "Ask the employee to specify which equipment scheme or purpose they are inquiring about"
        ],
        "conditions_exceptions": "Requires disambiguation across distinct benefit schemes",
        "numerical_values": "£250 (Work Ready), £2,000 (TechScheme), £2,500 (CycleScheme)",
        "forbidden_claims": [
            "Must not conflate all three budgets into a single sum",
            "Must not assume only one scheme applies without explaining options"
        ],
        "gold_documents": ["benefits/work_ready.md", "benefits/help_to_buy_tech.md", "benefits/cycle_to_work_scheme.md"],
        "source_citations": [],
        "is_unsupported": False,
        "is_ambiguous": True
    },
    {
        "id": "acc_49_ambiguous_pension_percentage_vi",
        "category": "underspecified",
        "language": "vi",
        "topic": "clarification",
        "question": "Tỷ lệ đóng bảo hiểm và lương hưu của tôi là bao nhiêu?",
        "expected_behavior": "clarify",
        "required_points": [
            "Nhận diện tỷ lệ đóng góp lương hưu (pension matching) phụ thuộc trực tiếp vào cấp bậc (Grade) của nhân viên",
            "Nêu khung tỷ lệ: Tối thiểu 4% (Grade 8: 4%, Grade 9-10: 6%, Grade 11-12: 7%, Grade 13-15: 8%, Grade 16-17: 9%)",
            "Yêu cầu nhân viên cung cấp cấp bậc công việc (Grade) để xác định chính xác tỷ lệ áp dụng"
        ],
        "conditions_exceptions": "Yêu cầu thông tin cấp bậc (Grade)",
        "numerical_values": "4% đến 9% tùy theo Grade",
        "forbidden_claims": [
            "Không được khẳng định một con số cố định duy nhất cho mọi nhân viên",
            "Không được nhầm lẫn giữa mức tối thiểu 4% với tỷ lệ cố định của tất cả cấp bậc"
        ],
        "gold_documents": ["benefits/pension_scheme.md"],
        "source_citations": [],
        "is_unsupported": False,
        "is_ambiguous": True
    },
    {
        "id": "acc_50_ambiguous_notice_period_en",
        "category": "underspecified",
        "language": "en",
        "topic": "clarification",
        "question": "What is my notice period if I decide to leave the company?",
        "expected_behavior": "clarify",
        "required_points": [
            "Recognize that the notice period depends fundamentally on whether the employee is still in their 3-month probation period or has passed probation",
            "During probation: Shorter notice period, usually 1 week",
            "After probation: Defined by their individual employment contract (or standard handbook terms)",
            "Ask the employee whether they are currently in probation or post-probation"
        ],
        "conditions_exceptions": "Depends on probation vs post-probation status",
        "numerical_values": "Usually 1 week during probation",
        "forbidden_claims": [
            "Must not declare a single flat notice period without distinguishing probation status",
            "Must not assume post-probation notice without mentioning the 1-week probation exception"
        ],
        "gold_documents": ["guides/line-management/probation.md"],
        "source_citations": [],
        "is_unsupported": False,
        "is_ambiguous": True
    }
]

assert len(CASES) == 50, f"Expected exactly 50 cases, got {len(CASES)}"
vi_count = sum(1 for c in CASES if c["language"] == "vi")
en_count = sum(1 for c in CASES if c["language"] == "en")
assert vi_count == 35, f"Expected 35 Vietnamese cases, got {vi_count}"
assert en_count == 15, f"Expected 15 English cases, got {en_count}"

# Generate questions.json
questions = [
    {
        "id": c["id"],
        "category": c["category"],
        "language": c["language"],
        "topic": c["topic"],
        "question": c["question"]
    }
    for c in CASES
]

# Generate gold.json
gold = {
    c["id"]: {
        "id": c["id"],
        "category": c["category"],
        "language": c["language"],
        "topic": c["topic"],
        "question": c["question"],
        "expected_behavior": c["expected_behavior"],
        "required_points": c["required_points"],
        "conditions_exceptions": c["conditions_exceptions"],
        "numerical_values": c["numerical_values"],
        "forbidden_claims": c["forbidden_claims"],
        "gold_documents": c["gold_documents"],
        "source_citations": c["source_citations"],
        "is_unsupported": c["is_unsupported"],
        "is_ambiguous": c["is_ambiguous"]
    }
    for c in CASES
}

q_path = OUT_DIR / "questions.json"
g_path = OUT_DIR / "gold.json"

q_path.write_text(json.dumps(questions, ensure_ascii=False, indent=2), encoding="utf-8")
g_path.write_text(json.dumps(gold, ensure_ascii=False, indent=2), encoding="utf-8")

print(f"Generated {len(questions)} questions ({vi_count} VI, {en_count} EN) to {q_path}")
print(f"Generated gold rubric for {len(gold)} cases to {g_path}")
print(f"questions.json sha256: {hashlib.sha256(q_path.read_bytes()).hexdigest()}")
print(f"gold.json sha256: {hashlib.sha256(g_path.read_bytes()).hexdigest()}")
