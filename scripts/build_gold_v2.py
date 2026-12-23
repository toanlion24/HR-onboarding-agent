import json
import hashlib
from pathlib import Path

docs_dir = Path("data/documents")

def get_hash(rel_path):
    p = docs_dir / rel_path
    if not p.exists():
        raise FileNotFoundError(f"Document not found: {rel_path}")
    content = p.read_text(encoding="utf-8")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()

def check_passage(rel_path, passage):
    p = docs_dir / rel_path
    if not p.exists():
        raise FileNotFoundError(f"Document not found: {rel_path}")
    content = p.read_text(encoding="utf-8")
    if passage not in content:
        raise ValueError(f"Passage not found in {rel_path}:\n{passage[:100]}...")
    return True

cases_v2 = [
    {
        "id": "bench_01",
        "category": "simple_regression",
        "question": "Mỗi năm nhân viên được nghỉ bao nhiêu ngày phép năm?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_claims": [
            "38 ngày nghỉ mỗi năm (between June and May)",
            "đã bao gồm các ngày nghỉ lễ công cộng và ngân hàng (inclusive of public and bank holidays)",
            "tính theo tỷ lệ pro-rata cho nhân viên làm việc bán thời gian"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/taking_holiday.md",
                "passage": "All team members have 38 days of leave available between June and May, this is inclusive of public and bank holidays (pro-rata for part time colleagues.)"
            }
        ],
        "audit_notes": "Sửa ref doc từ benefits/annual_leave.md (không tồn tại) thành benefits/taking_holiday.md. Sửa số ngày từ 25 ngày thành 38 ngày inclusive of public and bank holidays."
    },
    {
        "id": "bench_02",
        "category": "simple_regression",
        "question": "Thời gian báo trước khi nghỉ việc trong giai đoạn thử việc là bao lâu?",
        "expected_behavior": "answer",
        "reference_docs": ["guides/line-management/probation.md"],
        "expected_claims": [
            "thời gian báo trước trong thử việc thường là 1 tuần (usually one week)"
        ],
        "evidence_passages": [
            {
                "doc": "guides/line-management/probation.md",
                "passage": "This means their notice period is shorter - usually one week."
            }
        ],
        "audit_notes": "Sửa ref doc từ company/probation.md (không tồn tại) thành guides/line-management/probation.md."
    },
    {
        "id": "bench_03",
        "category": "simple_regression",
        "question": "Thời gian làm việc tiêu chuẩn trong tuần là bao nhiêu giờ?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/flexible_working.md"],
        "expected_claims": [
            "thông thường là 40 giờ từ thứ Hai đến thứ Sáu (Monday to Friday)",
            "áp dụng cho tất cả các vị trí (all roles)"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/flexible_working.md",
                "passage": "Generally, we work Monday to Friday (40 hours) in all roles."
            }
        ],
        "audit_notes": "Sửa ref doc từ guides/working_hours.md (không tồn tại) thành benefits/flexible_working.md. Sửa con số từ giả định 37.5h ngoài tài liệu thành 40 giờ theo handbook."
    },
    {
        "id": "bench_04",
        "category": "simple_regression",
        "question": "Khi bị ốm nhân viên cần thông báo cho ai và trước mấy giờ?",
        "expected_behavior": "answer",
        "reference_docs": ["guides/welfare/sick_leave.md"],
        "expected_claims": [
            "thông báo cho team (hoặc operations team nếu ở Chalet) vào ngày đầu tiên nghỉ",
            "thông báo càng sớm càng tốt trước giờ bắt đầu làm việc (by start of business)"
        ],
        "evidence_passages": [
            {
                "doc": "guides/welfare/sick_leave.md",
                "passage": "On your first day off, let your team know (Slack, email, etc.), or the operations team if you are on the Chalet, that you'll be away and what you had planned for that day. Aim to let them know as early as possible, by start of business, so they can factor your absence into their tasks for the day."
            }
        ],
        "audit_notes": "Sửa ref doc từ benefits/sick_leave.md thành guides/welfare/sick_leave.md. Bỏ giả định 10am ngoài corpus, chuẩn hóa theo nguyên văn 'by start of business'."
    },
    {
        "id": "bench_05",
        "category": "simple_regression",
        "question": "Khi rời khỏi bàn làm việc nhân viên cần làm gì với máy tính?",
        "expected_behavior": "answer",
        "reference_docs": ["guides/office/clear_desk_clear_screen.md"],
        "expected_claims": [
            "khóa màn hình và đảm bảo màn hình không bị nhìn thấy (screen is locked and not visible)",
            "tài liệu mật và nhạy cảm phải được cất và khóa bảo mật (clear desk)"
        ],
        "evidence_passages": [
            {
                "doc": "guides/office/clear_desk_clear_screen.md",
                "passage": "If you need to leave your workstation for any reason, you should ensure your screen is locked and not visible"
            },
            {
                "doc": "guides/office/clear_desk_clear_screen.md",
                "passage": "All ‘Confidential’ information must be hidden from view when not being actively used"
            }
        ],
        "audit_notes": "Sửa ref doc từ guides/security.md thành guides/office/clear_desk_clear_screen.md. Trích dẫn nguyên văn lock screen và clear desk."
    },
    {
        "id": "bench_06",
        "category": "simple_regression",
        "question": "Hạn mức trợ cấp Work Ready trang bị làm việc là bao nhiêu?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_claims": [
            "hạn mức trợ cấp £250 từ ngày đầu tiên làm việc",
            "bắt buộc hoàn thành đào tạo và đánh giá DSE (Display Screen Equipment) qua iHASCO trước khi dùng",
            "không bắt buộc phải sử dụng hết một lần"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/work_ready.md",
                "passage": "From your first day at Made Tech, you have a £250 Work Ready allowance. This budget is strictly intended for essential equipment to equip yourself to be able to work from a client, Made Tech, or home office. It doesn't need to all be used in one go - you can come back and use the remaining budget when you need to."
            },
            {
                "doc": "benefits/work_ready.md",
                "passage": "Before utilising this budget, you must complete your DSE (Display Screen Equipment) training and assessment via iHASCO."
            }
        ],
        "audit_notes": "Sửa ref doc từ benefits/work_ready_allowance.md thành benefits/work_ready.md. Sửa hạn mức từ £200 thành £250 và bổ sung điều kiện tiên quyết bắt buộc DSE qua iHASCO."
    },
    {
        "id": "bench_07",
        "category": "simple_regression",
        "question": "Mức đóng hưu trí tối thiểu của nhân viên là bao nhiêu phần trăm?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/pension_scheme.md"],
        "expected_claims": [
            "mức đóng tối thiểu ở mọi bậc là 4% (công ty đối ứng tương đương 4%)",
            "chương trình hưu trí thực hiện qua Scottish Widows theo mô hình đóng đối ứng (matching)"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/pension_scheme.md",
                "passage": "The minimum contribution in every level is 4% (employer matched)."
            },
            {
                "doc": "benefits/pension_scheme.md",
                "passage": "The workplace pension scheme is run by Scottish Widows and follows a contribution matching model where Made Tech matches the level of contribution you decide to make."
            }
        ],
        "audit_notes": "Sửa ref doc từ benefits/pension.md thành benefits/pension_scheme.md. Sửa mức đóng tối thiểu từ 5% thành 4% (đối ứng bởi công ty)."
    },
    {
        "id": "bench_08",
        "category": "simple_regression",
        "question": "Chương trình xe đạp đi làm Cyclescheme có hạn mức tối đa là bao nhiêu?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/cycle_to_work_scheme.md"],
        "expected_claims": [
            "hạn mức tối đa là £2500",
            "thông qua nhà cung cấp CycleScheme"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/cycle_to_work_scheme.md",
                "passage": "Made Tech have a limit of £2500 with CycleScheme which can be used to purchase a bike and any accessories you will need."
            },
            {
                "doc": "benefits/cycle_to_work_scheme.md",
                "passage": "The maximum value you can apply for is £2500."
            }
        ],
        "audit_notes": "Sửa ref doc từ benefits/cyclescheme.md thành benefits/cycle_to_work_scheme.md. Sửa hạn mức không xác định thành chính xác £2500."
    },
    {
        "id": "bench_09",
        "category": "multi_intent_independent",
        "question": "Hạn mức vay vé mùa và hạn mức mua xe đạp đi làm là bao nhiêu?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/season_ticket_loan.md", "benefits/cycle_to_work_scheme.md"],
        "expected_claims": [
            "vay vé mùa tối đa một tháng lương thực nhận (up to the value of one month's net salary) sau khi hoàn thành thử việc",
            "mua xe đạp CycleScheme có hạn mức tối đa £2500"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/season_ticket_loan.md",
                "passage": "On completion of the probation period, we offer a season ticket loan up to the value of one month's net salary."
            },
            {
                "doc": "benefits/cycle_to_work_scheme.md",
                "passage": "The maximum value you can apply for is £2500."
            }
        ],
        "audit_notes": "Sửa ref docs từ benefits/season_ticket.md và benefits/cyclescheme.md thành benefits/season_ticket_loan.md và benefits/cycle_to_work_scheme.md. Sửa hạn mức vay vé mùa từ £2500 thành một tháng lương thực nhận; hạn mức xe đạp là £2500."
    },
    {
        "id": "bench_10",
        "category": "multi_intent_independent",
        "question": "Mức đóng quỹ hưu trí của nhân viên và của công ty là bao nhiêu phần trăm?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/pension_scheme.md"],
        "expected_claims": [
            "công ty đóng đối ứng (matching) theo mức nhân viên chọn và theo cấp bậc grade từ 4% (Grade 8) đến 9% (Grade 16-17)",
            "mức đóng tối thiểu ở mọi bậc là 4% (employer matched)"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/pension_scheme.md",
                "passage": "The pension contribution available to you is aligned to your grade:\n- Grade 8: 4% employer matched\n- Grade 9 - 10: 6% employer matched\n- Grade 11 - 12: 7% employer matched\n- Grade 13 - 15: 8% employer matched\n- Grade 16 - 17: 9% employer matched\n\nThe minimum contribution in every level is 4% (employer matched)."
            }
        ],
        "audit_notes": "Sửa ref doc từ benefits/pension.md thành benefits/pension_scheme.md. Sửa từ tỷ lệ cố định 5%/3% thành mô hình matching theo grade (4% đến 9%, min 4%)."
    },
    {
        "id": "bench_11",
        "category": "multi_intent_independent",
        "question": "Ngân sách trang bị làm việc Work Ready và ngân sách học tập hàng năm là bao nhiêu?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/work_ready.md", "guides/learning/README.md"],
        "expected_claims": [
            "Work Ready là £250 từ ngày đầu tiên (cần hoàn thành DSE)",
            "ngân sách học tập hàng năm (individual learning budget) là mức phân tầng (tapered) theo cấp bậc vai trò và xem qua Hi Bob"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/work_ready.md",
                "passage": "From your first day at Made Tech, you have a £250 Work Ready allowance."
            },
            {
                "doc": "guides/learning/README.md",
                "passage": "All team members receive an annual individual learning budget (pro rata’d) to support them with their professional development at Made Tech, whether that is for their current role or, to support their progression and career pathway at Made Tech. Individual learning budgets can be viewed and accessed via Hi Bob."
            },
            {
                "doc": "guides/learning/README.md",
                "passage": "we have introduced a tapered amount dependent on role level."
            }
        ],
        "audit_notes": "Sửa ref docs thành benefits/work_ready.md và guides/learning/README.md. Sửa Work Ready thành £250 và ngân sách học tập là tapered theo role level truy cập qua HiBob."
    },
    {
        "id": "bench_12",
        "category": "multi_intent_independent",
        "question": "Thời gian báo trước trong thời gian thử việc và sau khi qua thử việc khác nhau thế nào?",
        "expected_behavior": "answer",
        "reference_docs": ["guides/line-management/probation.md"],
        "expected_claims": [
            "trong thử việc thời gian báo trước ngắn hơn, thường là 1 tuần (usually one week)",
            "sau khi qua thử việc, thời gian báo trước mới được xác nhận và hiển thị trong hồ sơ HiBob (phần Work)"
        ],
        "evidence_passages": [
            {
                "doc": "guides/line-management/probation.md",
                "passage": "This means their notice period is shorter - usually one week."
            },
            {
                "doc": "guides/line-management/probation.md",
                "passage": "Confirm their new notice period (this will be reflected in your Hibob profile under the section, Work)."
            }
        ],
        "audit_notes": "Sửa ref docs từ company/probation.md và company/notice_periods.md thành guides/line-management/probation.md. Trích dẫn đúng quy định notice trong và sau thử việc."
    },
    {
        "id": "bench_13",
        "category": "multi_intent_independent",
        "question": "Thủ tục báo mất laptop và quy định đổi mật khẩu khi có sự cố an ninh?",
        "expected_behavior": "answer",
        "reference_docs": ["guides/security/lost_or_stolen.md", "guides/security/password_policy.md"],
        "expected_claims": [
            "báo ngay cho Cảnh sát để lấy mã vụ án (crime number), báo Business Operations qua #ops-it-support để vô hiệu hóa thiết bị và gửi email cho Compliance",
            "quản lý mật khẩu bằng 1Password, tạo mật khẩu ngẫu nhiên/mạnh và kích hoạt 2FA/MFA"
        ],
        "evidence_passages": [
            {
                "doc": "guides/security/lost_or_stolen.md",
                "passage": "If your Made Tech Laptop is lost or stolen, please contact the Police as soon as possible."
            },
            {
                "doc": "guides/security/lost_or_stolen.md",
                "passage": "You also need to contact the Business Operations Team asap so they can disable the device to ensure it cannot be used to access Made Tech data. You can do this via Slack: #ops-it-support or email: [Operations@madetech.com](mailto:operations@madetech.com)."
            },
            {
                "doc": "guides/security/lost_or_stolen.md",
                "passage": "Following this, please email Compliance with as much detail as possible including the crime number. [Compliance@madetech.com](mailto:compliance@madetech.com)."
            },
            {
                "doc": "guides/security/password_policy.md",
                "passage": "Made Tech uses 1Password as its main password repository."
            },
            {
                "doc": "guides/security/password_policy.md",
                "passage": "Wherever possible Made Tech enforces 2FA/MFA or implements SSO."
            }
        ],
        "audit_notes": "Sửa ref docs từ guides/lost_laptop.md và guides/passwords.md thành guides/security/lost_or_stolen.md và guides/security/password_policy.md."
    },
    {
        "id": "bench_14",
        "category": "multi_intent_independent",
        "question": "Phép năm có được chuyển sang năm sau không và có tính cả các ngày nghỉ lễ ngân hàng không?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_claims": [
            "tổng số ngày nghỉ là 38 ngày (từ tháng 6 đến tháng 5) và đã bao gồm cả các ngày nghỉ lễ công cộng và ngân hàng (inclusive of public and bank holidays)",
            "trong handbook không có quy định cho phép chuyển ngày phép chưa sử dụng sang năm tiếp theo (carryover)"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/taking_holiday.md",
                "passage": "All team members have 38 days of leave available between June and May, this is inclusive of public and bank holidays (pro-rata for part time colleagues.)"
            }
        ],
        "audit_notes": "Sửa ref doc từ benefits/annual_leave.md thành benefits/taking_holiday.md. Nêu rõ 38 ngày đã gồm bank holidays và không có điều khoản carryover trong tài liệu."
    },
    {
        "id": "bench_15",
        "category": "multi_intent_independent",
        "question": "Quy định thanh toán tiền ăn trưa khi đi công tác và chi phí tiếp khách cần chứng từ gì?",
        "expected_behavior": "answer",
        "reference_docs": ["guides/compensation/expenses.md"],
        "expected_claims": [
            "chi phí tiếp khách/dự án (account expenses/client entertainment) phải được thống nhất trước với Delivery Manager hoặc account team",
            "nộp yêu cầu qua Xero trong vòng 90 ngày kèm biên nhận/hóa đơn và phê duyệt theo quy định"
        ],
        "evidence_passages": [
            {
                "doc": "guides/compensation/expenses.md",
                "passage": "There is more detail in the policy but all claims must be made within 90 days, and will typically be paid within 2 weeks."
            },
            {
                "doc": "guides/compensation/expenses.md",
                "passage": "- Account expenses: Expenses that are aligned to a specific delivery or account (e.g. client entertainment, travel to meetings, etc) should be agreed with the Delivery Manager and/or account team in advance."
            }
        ],
        "audit_notes": "Sửa ref doc từ benefits/expenses.md thành guides/compensation/expenses.md. Nêu rõ nộp qua Xero trong 90 ngày và thỏa thuận trước cho client entertainment."
    },
    {
        "id": "bench_16",
        "category": "multi_intent_independent",
        "question": "Thời gian nghỉ thai sản cho mẹ và nghỉ thai sản cho cha kéo dài bao lâu?",
        "expected_behavior": "answer",
        "reference_docs": ["guides/welfare/parental_leave.md"],
        "expected_claims": [
            "nghỉ thai sản (maternity) 16 tuần hưởng nguyên lương (full pay), tổng thời gian có thể nghỉ lên đến 52 tuần",
            "nghỉ cho người cha (paternity) 10 tuần hưởng nguyên lương (full pay)"
        ],
        "evidence_passages": [
            {
                "doc": "guides/welfare/parental_leave.md",
                "passage": "We provide 16 weeks maternity/adoption leave at full pay."
            },
            {
                "doc": "guides/welfare/parental_leave.md",
                "passage": "You can take up to a total of 52 weeks."
            },
            {
                "doc": "guides/welfare/parental_leave.md",
                "passage": "We provide 10 weeks paternity leave at full pay and the option of shared parental leave."
            }
        ],
        "audit_notes": "Sửa ref docs từ benefits/maternity.md và benefits/paternity.md thành guides/welfare/parental_leave.md. Trích dẫn chính xác 16 tuần full pay (maternity, max 52 tuần) và 10 tuần full pay (paternity)."
    },
    {
        "id": "bench_17",
        "category": "multi_hop_dependency",
        "question": "Tôi đang trong thời gian thử việc có được vay vé mùa Season Ticket Loan không và sau thử việc ai phê duyệt?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/season_ticket_loan.md", "guides/line-management/probation.md"],
        "expected_claims": [
            "trong thời gian thử việc không được vay vé mùa; chỉ được áp dụng sau khi hoàn thành thời gian thử việc (on completion of the probation period)",
            "hạn mức tối đa là một tháng lương thực nhận (up to the value of one month's net salary)",
            "handbook không quy định Line Manager phê duyệt khoản vay vé mùa; sau thử việc People team thực hiện các phúc lợi sau thử việc"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/season_ticket_loan.md",
                "passage": "On completion of the probation period, we offer a season ticket loan up to the value of one month's net salary."
            },
            {
                "doc": "guides/line-management/probation.md",
                "passage": "The People team will action post-probation benefits.*"
            }
        ],
        "audit_notes": "Sửa ref docs thành benefits/season_ticket_loan.md và guides/line-management/probation.md. Làm rõ: không được vay khi đang thử việc, hạn mức 1 tháng net pay, và handbook không giao quyền duyệt vay cho Line Manager."
    },
    {
        "id": "bench_18",
        "category": "multi_hop_dependency",
        "question": "Nếu tôi thôi việc trước khi trả góp xong chương trình Techscheme thì số dư nợ còn lại xử lý thế nào?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_claims": [
            "số dư nợ còn lại (outstanding amount) phải được hoàn trả",
            "sẽ bị trừ trực tiếp vào kỳ lương thực nhận cuối cùng (deducted from final net pay)"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/help_to_buy_tech.md",
                "passage": "If you leave before the end of the payment period, you must pay back the outstanding amount and this will deducted from your final net pay."
            }
        ],
        "audit_notes": "Sửa ref docs từ benefits/techscheme.md và company/exit.md thành benefits/help_to_buy_tech.md."
    },
    {
        "id": "bench_19",
        "category": "multi_hop_dependency",
        "question": "Nhân viên làm việc bán thời gian thì ngày phép năm được tính toán tỷ lệ như thế nào và dựa trên cơ sở nào?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/taking_holiday.md", "benefits/flexible_working.md"],
        "expected_claims": [
            "tính theo tỷ lệ pro-rata dựa trên mức chuẩn 38 ngày nghỉ (đã gồm bank holidays)",
            "tỷ lệ tương ứng với số ngày làm việc thực tế so với tuần làm việc 5 ngày chuẩn"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/taking_holiday.md",
                "passage": "All team members have 38 days of leave available between June and May, this is inclusive of public and bank holidays (pro-rata for part time colleagues.)"
            },
            {
                "doc": "benefits/flexible_working.md",
                "passage": "Your salary and any bonus payments will be pro-rated as a percentage of a 5 day week. For example, if you work 4 out of 5 days, your salary and any bonus would be reduced by 20%."
            }
        ],
        "audit_notes": "Sửa ref docs thành benefits/taking_holiday.md và benefits/flexible_working.md. Sửa mức chuẩn từ 25 ngày thành 38 ngày pro-rata theo tỷ lệ tuần làm việc 5 ngày."
    },
    {
        "id": "bench_20",
        "category": "multi_hop_dependency",
        "question": "Quy trình nộp đơn làm việc linh hoạt sau thử việc: nộp cho ai và thời gian phản hồi?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/flexible_working.md"],
        "expected_claims": [
            "cần thông báo trước càng nhiều càng tốt, lý tưởng là từ 2 tháng trở lên (ideally 2 months or more)",
            "quy trình yêu cầu điều chỉnh thỏa thuận làm việc chính thức"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/flexible_working.md",
                "passage": "A formal flexible working request is where you request to contractually change your working arrangements on a permanent basis. This could be a request to change your working hours, which days you work or the location you work from and we have an internal process to support this."
            },
            {
                "doc": "benefits/flexible_working.md",
                "passage": "Please provide as much notice as you can - ideally 2 months or more - for a request to change your working patterns."
            }
        ],
        "audit_notes": "Sửa ref docs thành benefits/flexible_working.md. Bỏ giả định thời hạn luật định ngoài handbook, bám sát khuyến nghị notice lý tưởng 2 tháng trở lên."
    },
    {
        "id": "bench_21",
        "category": "multi_hop_dependency",
        "question": "Nghỉ ốm dài ngày trong giai đoạn thử việc có làm kéo dài thời gian thử việc không và ai quyết định?",
        "expected_behavior": "answer",
        "reference_docs": ["guides/line-management/probation.md"],
        "expected_claims": [
            "thời gian thử việc có thể được gia hạn (extend probation) trong một khoảng thời gian cố định",
            "Line Manager làm việc với 'Head of', và 'Head of' đưa ra quyết định cuối cùng về việc gia hạn thử việc, đồng thời báo People team"
        ],
        "evidence_passages": [
            {
                "doc": "guides/line-management/probation.md",
                "passage": "In these rare cases, work with your 'Head of' to extend probation, agreeing on a fixed amount of time. Let the People team know of any extension so they can update relevant systems too."
            },
            {
                "doc": "guides/line-management/probation.md",
                "passage": "*Your 'Head of' will make the final decision on whether to pass, extend, or fail probation, informed by your feedback*"
            }
        ],
        "audit_notes": "Sửa ref docs thành guides/line-management/probation.md. Nêu rõ Head of đưa ra quyết định cuối cùng về gia hạn thử việc."
    },
    {
        "id": "bench_22",
        "category": "multi_hop_dependency",
        "question": "Mua thêm ngày nghỉ phép thì tiền bị trừ vào lương hàng tháng ra sao và cần ai phê duyệt trước thời điểm nào?",
        "expected_behavior": "abstain",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_claims": [
            "handbook hiện tại không có chính sách mua thêm ngày nghỉ phép (buying holiday)",
            "chính sách công ty cung cấp 38 ngày nghỉ (đã gồm bank holidays) và không có quy định trừ lương để mua thêm phép"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/taking_holiday.md",
                "passage": "All team members have 38 days of leave available between June and May, this is inclusive of public and bank holidays (pro-rata for part time colleagues.)"
            }
        ],
        "audit_notes": "Sửa expected_behavior thành abstain (hoặc partial). Trong toàn bộ handbook không có chính sách mua thêm ngày nghỉ (buying holiday). Không bịa ra quy trình khấu trừ 12 tháng không có trong nguồn."
    },
    {
        "id": "bench_23",
        "category": "partial_missing_evidence",
        "question": "Mức đóng bảo hiểm xã hội tại Việt Nam và chính sách nghỉ phép của công ty quy định thế nào?",
        "expected_behavior": "partial",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_claims": [
            "handbook áp dụng cho nhân sự tại Anh với 38 ngày nghỉ phép (đã gồm bank holidays)",
            "tài liệu không chứa thông tin về bảo hiểm xã hội tại Việt Nam"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/taking_holiday.md",
                "passage": "All team members have 38 days of leave available between June and May, this is inclusive of public and bank holidays (pro-rata for part time colleagues.)"
            }
        ],
        "audit_notes": "Sửa ref doc thành benefits/taking_holiday.md. Sửa mức nghỉ phép thành 38 ngày và ghi rõ thiếu bằng chứng BHXH Việt Nam."
    },
    {
        "id": "bench_24",
        "category": "partial_missing_evidence",
        "question": "Công ty có hỗ trợ thẻ tập gym không và chương trình xe đạp đi làm Cyclescheme thế nào?",
        "expected_behavior": "partial",
        "reference_docs": ["benefits/cycle_to_work_scheme.md"],
        "expected_claims": [
            "chương trình xe đạp đi làm qua CycleScheme có hạn mức tối đa £2500 trả góp 12 tháng qua salary sacrifice",
            "tài liệu handbook hiện tại không có thông tin về hỗ trợ thẻ tập gym"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/cycle_to_work_scheme.md",
                "passage": "Made Tech have a limit of £2500 with CycleScheme which can be used to purchase a bike and any accessories you will need."
            }
        ],
        "audit_notes": "Sửa ref doc thành benefits/cycle_to_work_scheme.md. Sửa hạn mức thành £2500 và xác nhận không có hỗ trợ gym trong handbook."
    },
    {
        "id": "bench_25",
        "category": "partial_missing_evidence",
        "question": "Trợ cấp tiền thuê nhà hàng tháng và phụ cấp trang bị thiết bị làm việc Work Ready?",
        "expected_behavior": "partial",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_claims": [
            "phụ cấp Work Ready là £250 cho trang thiết bị làm việc thiết yếu (cần hoàn thành DSE)",
            "trong handbook không có thông tin về chính sách trợ cấp tiền thuê nhà hàng tháng"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/work_ready.md",
                "passage": "From your first day at Made Tech, you have a £250 Work Ready allowance. This budget is strictly intended for essential equipment to equip yourself to be able to work from a client, Made Tech, or home office."
            }
        ],
        "audit_notes": "Sửa ref doc thành benefits/work_ready.md. Sửa hạn mức £200 thành £250 và xác nhận không có trợ cấp thuê nhà trong handbook."
    },
    {
        "id": "bench_26",
        "category": "partial_missing_evidence",
        "question": "Chương trình phiếu chăm sóc trẻ em (childcare voucher) và thời gian nghỉ thai sản?",
        "expected_behavior": "partial",
        "reference_docs": ["guides/welfare/parental_leave.md"],
        "expected_claims": [
            "nghỉ thai sản (maternity) 16 tuần hưởng nguyên lương (full pay), tổng thời gian tối đa 52 tuần",
            "không có thông tin về chương trình phiếu chăm sóc trẻ em (childcare voucher) trong handbook"
        ],
        "evidence_passages": [
            {
                "doc": "guides/welfare/parental_leave.md",
                "passage": "We provide 16 weeks maternity/adoption leave at full pay."
            },
            {
                "doc": "guides/welfare/parental_leave.md",
                "passage": "You can take up to a total of 52 weeks."
            }
        ],
        "audit_notes": "Sửa ref doc thành guides/welfare/parental_leave.md. Trích dẫn đúng 16 tuần full pay thai sản và xác nhận không có childcare voucher trong handbook."
    },
    {
        "id": "bench_27",
        "category": "negative_conflict_distractor",
        "question": "Line Manager là người duyệt nghỉ phép và thử việc, vậy có quyền tự quyết định giải ngân tiền vay vé mùa cho nhân viên không?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/season_ticket_loan.md", "guides/line-management/probation.md"],
        "expected_claims": [
            "Line Manager không có quyền tự quyết định giải ngân khoản vay vé mùa",
            "khoản vay vé mùa chỉ dành cho nhân viên đã hoàn tất thử việc và được thực hiện qua quy trình People/PAYE với mức tối đa một tháng lương thực nhận"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/season_ticket_loan.md",
                "passage": "On completion of the probation period, we offer a season ticket loan up to the value of one month's net salary."
            },
            {
                "doc": "benefits/season_ticket_loan.md",
                "passage": "The loan will be repaid automatically at PAYE from your net salary every month."
            },
            {
                "doc": "guides/line-management/probation.md",
                "passage": "The People team will action post-probation benefits.*"
            }
        ],
        "audit_notes": "Sửa ref docs thành benefits/season_ticket_loan.md và guides/line-management/probation.md. Làm rõ không suy diễn thẩm quyền duyệt vay từ việc duyệt thử việc/nghỉ phép."
    },
    {
        "id": "bench_28",
        "category": "negative_conflict_distractor",
        "question": "Nhân viên có được dùng laptop công ty để kinh doanh cá nhân ngoài giờ không?",
        "expected_behavior": "answer",
        "reference_docs": ["guides/security/acceptable_use_policy.md"],
        "expected_claims": [
            "thiết bị cấp phát được cấp cho mục đích công việc (issued for work purposes)",
            "chỉ được sử dụng cá nhân hợp lý với sự đánh giá đúng đắn (good judgement on reasonableness of personal use), không dùng cho kinh doanh riêng ngoài giờ gây rủi ro"
        ],
        "evidence_passages": [
            {
                "doc": "guides/security/acceptable_use_policy.md",
                "passage": "I understand Made Tech issued devices are issued for work purposes and I agree to return them for"
            },
            {
                "doc": "guides/security/acceptable_use_policy.md",
                "passage": "I will exercise good judgement at all times regarding the reasonableness of any personal use"
            }
        ],
        "audit_notes": "Sửa ref doc thành guides/security/acceptable_use_policy.md. Trích dẫn nguyên văn work purposes và personal use reasonableness."
    },
    {
        "id": "bench_29",
        "category": "negative_conflict_distractor",
        "question": "Mức nghỉ phép luật định tại Anh là 28 ngày (gồm bank holidays), công ty cho 25 ngày cộng 8 bank holidays (tổng 33 ngày), có được cộng dồn thành 28 + 33 = 61 ngày không?",
        "expected_behavior": "answer",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_claims": [
            "không được tự cộng dồn mức luật định với mức của công ty thành 61 ngày",
            "chính sách công ty quy định tổng cộng 38 ngày nghỉ phép giữa tháng 6 và tháng 5, đã bao gồm cả các ngày nghỉ lễ công cộng và ngân hàng (inclusive of public and bank holidays)"
        ],
        "evidence_passages": [
            {
                "doc": "benefits/taking_holiday.md",
                "passage": "All team members have 38 days of leave available between June and May, this is inclusive of public and bank holidays (pro-rata for part time colleagues.)"
            }
        ],
        "audit_notes": "Sửa ref doc thành benefits/taking_holiday.md. Bác bỏ phép tính cộng dồn 61 ngày và khẳng định chính sách 38 ngày inclusive of bank holidays."
    },
    {
        "id": "bench_30",
        "category": "negative_conflict_distractor",
        "question": "Nhân viên hợp đồng dịch vụ (contractor) có được tham gia chương trình Techscheme và hưởng lương hưu công ty không?",
        "expected_behavior": "answer",
        "reference_docs": ["guides/process/scheduling/hiring_contractors.md", "benefits/pension_scheme.md", "benefits/help_to_buy_tech.md"],
        "expected_claims": [
            "contractor là nhân sự ngoài bảng lương (off-payroll worker), không nhận lương qua payroll nội bộ",
            "không đủ điều kiện tham gia TechScheme trả góp qua payroll hoặc chương trình hưu trí dành cho nhân viên chính thức (employees)"
        ],
        "evidence_passages": [
            {
                "doc": "guides/process/scheduling/hiring_contractors.md",
                "passage": "Definition of contractor: An externally sourced individual Off-payroll worker, working to deliver specific outcomes on a single client project for a predetermined length of time."
            },
            {
                "doc": "benefits/pension_scheme.md",
                "passage": "We have introduced a much-improved pension offering for all employees (as of May 2022)."
            },
            {
                "doc": "benefits/help_to_buy_tech.md",
                "passage": "TechScheme allows you to buy the latest technology through your payroll."
            }
        ],
        "audit_notes": "Sửa ref docs thành guides/process/scheduling/hiring_contractors.md, benefits/pension_scheme.md, và benefits/help_to_buy_tech.md. Làm rõ contractor là off-payroll nên không tham gia scheme qua payroll."
    }
]

print(f"Total cases v2: {len(cases_v2)}")

# Verify all passages and compute source_hashes
out_dir = Path("data/graph_optimization/multihop_fix_20261027")
out_dir.mkdir(parents=True, exist_ok=True)

audit_records = []

for case in cases_v2:
    cid = case["id"]
    source_hashes = {}
    for doc in case["reference_docs"]:
        h = get_hash(doc)
        source_hashes[doc] = h
    case["source_hashes"] = source_hashes
    
    for ev in case["evidence_passages"]:
        check_passage(ev["doc"], ev["passage"])
    
    audit_records.append({
        "id": cid,
        "category": case["category"],
        "question": case["question"],
        "expected_behavior": case["expected_behavior"],
        "reference_docs": case["reference_docs"],
        "source_hashes": source_hashes,
        "claims_count": len(case["expected_claims"]),
        "passages_count": len(case["evidence_passages"]),
        "audit_notes": case["audit_notes"]
    })

v2_path = out_dir / "benchmark_cases_v2.json"
v2_path.write_text(json.dumps(cases_v2, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Written benchmark_cases_v2.json: {v2_path} (size: {v2_path.stat().st_size} bytes)")

audit_path = out_dir / "gold_audit.json"
audit_path.write_text(json.dumps(audit_records, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Written gold_audit.json: {audit_path} (size: {audit_path.stat().st_size} bytes)")
