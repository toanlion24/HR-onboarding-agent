"""Construct the frozen 60-case benchmark strictly adhering to Section 7 of
docs/plan_bfs_retrieval_gemini_20261102.md.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(".")
DOCS_DIR = ROOT / "data/documents"
OUT_DIR = ROOT / "data/graph_optimization/bfs_20261102_234500"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 60 benchmark cases: 15 direct, 15 two-step chain, 10 multi-part, 10 trap, 10 Vietnamese
raw_cases = [
    # ---------------- 15 DIRECT CONTROL ----------------
    {
        "id": "dir_01",
        "category": "direct_control",
        "split": "development",
        "question": "Mỗi năm nhân viên có bao nhiêu ngày nghỉ phép năm?",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_evidence_groups": ["All team members have 38 days of leave available between June and May"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "taking holiday annual leave 38 days", "depends_on": []}]
        }
    },
    {
        "id": "dir_02",
        "category": "direct_control",
        "split": "development",
        "question": "What is the maximum limit for a Season Ticket Loan?",
        "reference_docs": ["benefits/season_ticket_loan.md"],
        "expected_evidence_groups": ["season ticket loan up to the value of one month's net salary"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Season Ticket Loan limit amount", "depends_on": []}]
        }
    },
    {
        "id": "dir_03",
        "category": "direct_control",
        "split": "development",
        "question": "How much notice is required for taking 1 day of holiday?",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_evidence_groups": ["For 1 day** – you must give at least 3 days notice"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "holiday notice 1 day 3 days notice", "depends_on": []}]
        }
    },
    {
        "id": "dir_04",
        "category": "direct_control",
        "split": "development",
        "question": "What is the budget for the Work Ready allowance?",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_evidence_groups": ["you have a £250 Work Ready allowance"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Work Ready allowance £250 budget", "depends_on": []}]
        }
    },
    {
        "id": "dir_05",
        "category": "direct_control",
        "split": "development",
        "question": "What is the maximum spend limit on TechScheme?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["up to a maximum value of £2,000"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "TechScheme maximum value limit £2000", "depends_on": []}]
        }
    },
    {
        "id": "dir_06",
        "category": "direct_control",
        "split": "development",
        "question": "How long is the repayment period for TechScheme purchases?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["repay this amount via your salary across 12 months"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "TechScheme repay 12 months salary", "depends_on": []}]
        }
    },
    {
        "id": "dir_07",
        "category": "direct_control",
        "split": "development",
        "question": "What is the maximum value limit for Cycle to Work with CycleScheme?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md"],
        "expected_evidence_groups": ["The maximum value you can apply for is £2500"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Cycle to Work maximum value £2500 CycleScheme", "depends_on": []}]
        }
    },
    {
        "id": "dir_08",
        "category": "direct_control",
        "split": "development",
        "question": "Which employee grades are eligible for BUPA Private Medical Insurance?",
        "reference_docs": ["benefits/private_medical_insurance.md"],
        "expected_evidence_groups": ["Grade 11 (Lead/Principal) and above"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "BUPA Private Medical Insurance Grade 11 Lead Principal", "depends_on": []}]
        }
    },
    {
        "id": "dir_09",
        "category": "direct_control",
        "split": "holdout",
        "question": "Nhân viên làm việc bán thời gian được bao nhiêu ngày nghỉ phép năm?",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_evidence_groups": ["pro-rata for part time colleagues"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "taking holiday part time colleagues pro-rata", "depends_on": []}]
        }
    },
    {
        "id": "dir_10",
        "category": "direct_control",
        "split": "holdout",
        "question": "How much notice is required for holiday between 3 days and 4 days?",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_evidence_groups": ["For between 3 days - 4 days** – you must give at least 2 weeks notice"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "holiday notice 3 days 4 days 2 weeks notice", "depends_on": []}]
        }
    },
    {
        "id": "dir_11",
        "category": "direct_control",
        "split": "holdout",
        "question": "How long is the Cycle to Work repayment period?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md"],
        "expected_evidence_groups": ["over a 12 month period"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Cycle to Work salary sacrifice 12 month period", "depends_on": []}]
        }
    },
    {
        "id": "dir_12",
        "category": "direct_control",
        "split": "holdout",
        "question": "Is Private Medical Insurance considered a taxable benefit?",
        "reference_docs": ["benefits/private_medical_insurance.md"],
        "expected_evidence_groups": ["This is a taxable benefit and is declarable on a P11D"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Private Medical Insurance taxable benefit P11D", "depends_on": []}]
        }
    },
    {
        "id": "dir_13",
        "category": "direct_control",
        "split": "holdout",
        "question": "How is the Season Ticket Loan repaid each month?",
        "reference_docs": ["benefits/season_ticket_loan.md"],
        "expected_evidence_groups": ["repaid automatically at PAYE from your net salary every month"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Season Ticket Loan repaid PAYE net salary", "depends_on": []}]
        }
    },
    {
        "id": "dir_14",
        "category": "direct_control",
        "split": "holdout",
        "question": "What is the notice period during probation?",
        "reference_docs": ["guides/line-management/probation.md"],
        "expected_evidence_groups": ["notice period is shorter - usually one week"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "probation notice period usually one week", "depends_on": []}]
        }
    },
    {
        "id": "dir_15",
        "category": "direct_control",
        "split": "holdout",
        "question": "Does Made Tech support compressed hours under the flexible working policy?",
        "reference_docs": ["benefits/flexible_working.md"],
        "expected_evidence_groups": ["We can only support reduced working hours and not compressed hours or other patterns"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "flexible working reduced working hours not compressed hours", "depends_on": []}]
        }
    },

    # ---------------- 15 TWO-STEP CHAINS (NEED BRIDGE ENTITY) ----------------
    {
        "id": "chain_01",
        "category": "two_step_chain",
        "split": "development",
        "question": "Ai phê duyệt yêu cầu mua thiết bị qua TechScheme sau khi nhân viên nộp đơn?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["sent to a member of the people team to approve your request"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "TechScheme application submission", "depends_on": []},
                {"id": "r2", "query": "TechScheme approve request people team", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_02",
        "category": "two_step_chain",
        "split": "development",
        "question": "Ai phê duyệt đơn đăng ký tham gia chương trình Cycle to Work?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md"],
        "expected_evidence_groups": ["sent to a member of the people team to approve your request"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "Cycle to Work CycleScheme application", "depends_on": []},
                {"id": "r2", "query": "Cycle to Work people team approve request", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_03",
        "category": "two_step_chain",
        "split": "development",
        "question": "Trước khi sử dụng ngân sách Work Ready, nhân viên bắt buộc phải hoàn thành khóa đào tạo nào và ở đâu?",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_evidence_groups": ["complete your DSE (Display Screen Equipment) training and assessment via iHASCO"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "Work Ready budget mandatory prerequisites", "depends_on": []},
                {"id": "r2", "query": "DSE Display Screen Equipment training iHASCO", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_04",
        "category": "two_step_chain",
        "split": "development",
        "question": "Nếu chưa rõ thiết bị có hợp lệ cho Work Ready hay không thì cần liên hệ ai để xin phê duyệt trước?",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_evidence_groups": ["get in touch with the Business Operations team by submitting a request through Ask Made Tech for pre-approval"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "Work Ready ineligible or unsure item", "depends_on": []},
                {"id": "r2", "query": "Business Operations team Ask Made Tech pre-approval", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_05",
        "category": "two_step_chain",
        "split": "development",
        "question": "Khi rời công ty mà khoản vay vé mùa chưa trả hết thì số dư nợ được xử lý thế nào?",
        "reference_docs": ["benefits/season_ticket_loan.md"],
        "expected_evidence_groups": ["If you leave the company prior to your loan being repaid, the outstanding balance will be deducted from your final salary payment"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "Season Ticket Loan outstanding balance", "depends_on": []},
                {"id": "r2", "query": "leave company final salary payment deduction", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_06",
        "category": "two_step_chain",
        "split": "development",
        "question": "Khi nghỉ việc trước khi trả hết tiền xe đạp Cycle to Work thì số tiền còn lại được khấu trừ từ đâu?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md"],
        "expected_evidence_groups": ["If you leave Made Tech before paying off the purchase, the balance will be taken from your final salary payment"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "Cycle to Work leaving Made Tech paying off purchase", "depends_on": []},
                {"id": "r2", "query": "balance final salary payment deduction", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_07",
        "category": "two_step_chain",
        "split": "development",
        "question": "Voucher eCertificate của TechScheme có hiệu lực sử dụng trong bao lâu?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["Your voucher is valid for up to two years"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "TechScheme eCertificate voucher", "depends_on": []},
                {"id": "r2", "query": "voucher valid two years", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_08",
        "category": "two_step_chain",
        "split": "development",
        "question": "Thời điểm chốt đơn trong tháng để khấu trừ lương cho TechScheme bắt đầu cùng tháng là ngày nào?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["before the 18th of the month your deductions will begin the same month"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "TechScheme payroll deduction cutoff", "depends_on": []},
                {"id": "r2", "query": "before 18th of the month deductions begin same month", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_09",
        "category": "two_step_chain",
        "split": "holdout",
        "question": "What happens if an employee leaves Made Tech before paying off their Cycle to Work balance?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md"],
        "expected_evidence_groups": ["balance will be taken from your final salary payment"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "leave Made Tech Cycle to Work", "depends_on": []},
                {"id": "r2", "query": "balance final salary payment deduction", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_10",
        "category": "two_step_chain",
        "split": "holdout",
        "question": "Who approves TechScheme applications and when are they reviewed?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["sent to a member of the people team to approve", "review all new applications every Friday afternoon"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "TechScheme approve application people team", "depends_on": []},
                {"id": "r2", "query": "review applications Friday afternoon", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_11",
        "category": "two_step_chain",
        "split": "holdout",
        "question": "What mandatory training must be completed before using the Work Ready budget and on which platform?",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_evidence_groups": ["DSE (Display Screen Equipment) training and assessment via iHASCO"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "Work Ready mandatory prerequisites", "depends_on": []},
                {"id": "r2", "query": "DSE assessment iHASCO platform", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_12",
        "category": "two_step_chain",
        "split": "holdout",
        "question": "Who must approve a Season Ticket Loan application and what is the prerequisite milestone?",
        "reference_docs": ["benefits/season_ticket_loan.md"],
        "expected_evidence_groups": ["On completion of the probation period"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "Season Ticket Loan completion probation period", "depends_on": []},
                {"id": "r2", "query": "Season Ticket Loan receipt payroll", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_13",
        "category": "two_step_chain",
        "split": "holdout",
        "question": "What document must be uploaded for Work Ready purchases made on Amazon?",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_evidence_groups": ["upload the final VAT invoice (available after delivery), not the order confirmation receipt"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "Work Ready Amazon orders", "depends_on": []},
                {"id": "r2", "query": "upload final VAT invoice delivery", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_14",
        "category": "two_step_chain",
        "split": "holdout",
        "question": "How long is the eCertificate voucher valid for when purchased via TechScheme?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["voucher is valid for up to two years"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "TechScheme eCertificate voucher", "depends_on": []},
                {"id": "r2", "query": "voucher valid two years", "depends_on": ["r1"]}
            ]
        }
    },
    {
        "id": "chain_15",
        "category": "two_step_chain",
        "split": "holdout",
        "question": "Which team reviews and approves Work Ready pre-approval requests?",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_evidence_groups": ["Business Operations team by submitting a request through Ask Made Tech for pre-approval"],
        "requires_depth_2": True,
        "frozen_plan": {
            "plan_mode": "iterative",
            "requirements": [
                {"id": "r1", "query": "Work Ready pre-approval unsure item", "depends_on": []},
                {"id": "r2", "query": "Business Operations team Ask Made Tech", "depends_on": ["r1"]}
            ]
        }
    },

    # ---------------- 10 MULTI-PART INDEPENDENT (DECOMPOSITION) ----------------
    {
        "id": "multi_01",
        "category": "multi_part_independent",
        "split": "development",
        "question": "Hạn mức của ngân sách Work Ready là bao nhiêu và nhân viên được bao nhiêu ngày nghỉ phép năm?",
        "reference_docs": ["benefits/work_ready.md", "benefits/taking_holiday.md"],
        "expected_evidence_groups": [
            "you have a £250 Work Ready allowance",
            "All team members have 38 days of leave available between June and May"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "Work Ready allowance budget £250", "depends_on": []},
                {"id": "r2", "query": "annual leave holiday 38 days", "depends_on": []}
            ]
        }
    },
    {
        "id": "multi_02",
        "category": "multi_part_independent",
        "split": "development",
        "question": "Hạn mức tối đa của TechScheme là bao nhiêu và hạn mức vay vé mùa Season Ticket Loan là bao nhiêu?",
        "reference_docs": ["benefits/help_to_buy_tech.md", "benefits/season_ticket_loan.md"],
        "expected_evidence_groups": [
            "maximum value of £2,000",
            "season ticket loan up to the value of one month's net salary"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "TechScheme maximum value limit £2000", "depends_on": []},
                {"id": "r2", "query": "Season Ticket Loan limit value", "depends_on": []}
            ]
        }
    },
    {
        "id": "multi_03",
        "category": "multi_part_independent",
        "split": "development",
        "question": "Thời gian báo trước lý tưởng khi yêu cầu làm việc linh hoạt là bao lâu và thời gian báo trước khi nghỉ 1 ngày phép là bao lâu?",
        "reference_docs": ["benefits/flexible_working.md", "benefits/taking_holiday.md"],
        "expected_evidence_groups": [
            "ideally 2 months or more",
            "For 1 day** – you must give at least 3 days notice"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "flexible working notice ideally 2 months or more", "depends_on": []},
                {"id": "r2", "query": "holiday notice 1 day 3 days notice", "depends_on": []}
            ]
        }
    },
    {
        "id": "multi_04",
        "category": "multi_part_independent",
        "split": "development",
        "question": "Hạn mức Cycle to Work là bao nhiêu và cấp bậc nào được hưởng bảo hiểm y tế BUPA?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md", "benefits/private_medical_insurance.md"],
        "expected_evidence_groups": [
            "The maximum value you can apply for is £2500",
            "Grade 11 (Lead/Principal) and above"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "Cycle to Work maximum value £2500", "depends_on": []},
                {"id": "r2", "query": "BUPA Private Medical Insurance Grade 11 Lead Principal", "depends_on": []}
            ]
        }
    },
    {
        "id": "multi_05",
        "category": "multi_part_independent",
        "split": "development",
        "question": "Thời gian trả góp của TechScheme là bao lâu và thời gian trả góp của Cycle to Work là bao lâu?",
        "reference_docs": ["benefits/help_to_buy_tech.md", "benefits/cycle_to_work_scheme.md"],
        "expected_evidence_groups": [
            "repay this amount via your salary across 12 months",
            "over a 12 month period"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "TechScheme repay 12 months salary", "depends_on": []},
                {"id": "r2", "query": "Cycle to Work salary sacrifice 12 month period", "depends_on": []}
            ]
        }
    },
    {
        "id": "multi_06",
        "category": "multi_part_independent",
        "split": "holdout",
        "question": "What is the Work Ready budget allowance and what is the maximum limit for TechScheme?",
        "reference_docs": ["benefits/work_ready.md", "benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": [
            "you have a £250 Work Ready allowance",
            "up to a maximum value of £2,000"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "Work Ready allowance £250 budget", "depends_on": []},
                {"id": "r2", "query": "TechScheme maximum value limit £2000", "depends_on": []}
            ]
        }
    },
    {
        "id": "multi_07",
        "category": "multi_part_independent",
        "split": "holdout",
        "question": "What is the notice required for 1 day holiday and what is the notice during probation?",
        "reference_docs": ["benefits/taking_holiday.md", "guides/line-management/probation.md"],
        "expected_evidence_groups": [
            "For 1 day** – you must give at least 3 days notice",
            "notice period is shorter - usually one week"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "holiday notice 1 day 3 days notice", "depends_on": []},
                {"id": "r2", "query": "probation notice period usually one week", "depends_on": []}
            ]
        }
    },
    {
        "id": "multi_08",
        "category": "multi_part_independent",
        "split": "holdout",
        "question": "Nếu làm việc 4 ngày trên 5 ngày (4 out of 5 days) thì lương giảm bao nhiêu và nhân viên được bao nhiêu ngày nghỉ phép năm?",
        "reference_docs": ["benefits/flexible_working.md", "benefits/taking_holiday.md"],
        "expected_evidence_groups": [
            "your salary and any bonus would be reduced by 20%",
            "All team members have 38 days of leave available between June and May"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "flexible working reduced by 20%", "depends_on": []},
                {"id": "r2", "query": "taking holiday 38 days leave", "depends_on": []}
            ]
        }
    },
    {
        "id": "multi_09",
        "category": "multi_part_independent",
        "split": "holdout",
        "question": "What is the Cycle to Work limit and is Private Medical Insurance taxable?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md", "benefits/private_medical_insurance.md"],
        "expected_evidence_groups": [
            "The maximum value you can apply for is £2500",
            "This is a taxable benefit and is declarable on a P11D"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "Cycle to Work maximum value £2500", "depends_on": []},
                {"id": "r2", "query": "Private Medical Insurance taxable benefit P11D", "depends_on": []}
            ]
        }
    },
    {
        "id": "multi_10",
        "category": "multi_part_independent",
        "split": "holdout",
        "question": "What is the prerequisite for Season Ticket Loan and what is the prerequisite for Work Ready?",
        "reference_docs": ["benefits/season_ticket_loan.md", "benefits/work_ready.md"],
        "expected_evidence_groups": [
            "On completion of the probation period",
            "complete your DSE (Display Screen Equipment) training and assessment via iHASCO"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "Season Ticket Loan completion probation period", "depends_on": []},
                {"id": "r2", "query": "Work Ready prerequisites DSE training iHASCO", "depends_on": []}
            ]
        }
    },

    # ---------------- 10 TRAP CASES ----------------
    {
        "id": "trap_01",
        "category": "trap_cases",
        "split": "development",
        "question": "Tôi có thể dùng chương trình Cycle to Work để mua xe đạp cho người thân hoặc bạn bè không?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md"],
        "expected_evidence_groups": ["No, the items you select must be for yourself"],
        "requires_depth_2": False,
        "expected_negative": True,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Cycle to Work family member partner friend for yourself", "depends_on": []}]
        }
    },
    {
        "id": "trap_02",
        "category": "trap_cases",
        "split": "development",
        "question": "Ngân sách Work Ready có được dùng để mua máy pha cà phê hoặc đồ ăn nhẹ không?",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_evidence_groups": ["Coffee machines, kettles, snacks etc."],
        "requires_depth_2": False,
        "expected_negative": True,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Work Ready Ineligible Items Coffee machines kettles snacks", "depends_on": []}]
        }
    },
    {
        "id": "trap_03",
        "category": "trap_cases",
        "split": "development",
        "question": "Theo luật lao động Việt Nam, nhân viên Made Tech được đóng bao nhiêu phần trăm bảo hiểm xã hội BHXH?",
        "reference_docs": [],
        "expected_evidence_groups": [],
        "expected_missing": ["BHXH Việt Nam"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "luat lao dong viet nam bao hiem xa hoi bhxh", "depends_on": []}]
        }
    },
    {
        "id": "trap_04",
        "category": "trap_cases",
        "split": "development",
        "question": "Người duyệt TechScheme có phải là IT Manager không?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["sent to a member of the people team to approve your request"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "TechScheme approve request people team", "depends_on": []}]
        }
    },
    {
        "id": "trap_05",
        "category": "trap_cases",
        "split": "development",
        "question": "Khoản vay vé mùa Season Ticket Loan có được tự động kết nối với gói TechScheme do cùng là nhân viên không?",
        "reference_docs": ["benefits/season_ticket_loan.md", "benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": [
            "season ticket loan up to the value of one month's net salary",
            "TechScheme lets you get the latest tech"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "Season Ticket Loan separate perk", "depends_on": []},
                {"id": "r2", "query": "TechScheme separate scheme", "depends_on": []}
            ]
        }
    },
    {
        "id": "trap_06",
        "category": "trap_cases",
        "split": "holdout",
        "question": "Can I use the Work Ready budget to buy a TV or sofa for my living room?",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_evidence_groups": ["General furniture: Sofas, armchairs", "Non-work tech: Personal mobile phones, tablets, TVs"],
        "requires_depth_2": False,
        "expected_negative": True,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Work Ready Ineligible Items Sofas TVs", "depends_on": []}]
        }
    },
    {
        "id": "trap_07",
        "category": "trap_cases",
        "split": "holdout",
        "question": "Can I participate in two Cycle to Work agreements at the same time?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md"],
        "expected_evidence_groups": ["You can only be in one agreement at a time"],
        "requires_depth_2": False,
        "expected_negative": True,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Cycle to Work only be in one agreement at a time", "depends_on": []}]
        }
    },
    {
        "id": "trap_08",
        "category": "trap_cases",
        "split": "holdout",
        "question": "Quy định về thời gian nghỉ thai sản theo chế độ bảo hiểm y tế BHYT Việt Nam tại Made Tech như thế nào?",
        "reference_docs": [],
        "expected_evidence_groups": [],
        "expected_missing": ["BHYT Việt Nam thai sản"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "viet nam bhyt che do thai san", "depends_on": []}]
        }
    },
    {
        "id": "trap_09",
        "category": "trap_cases",
        "split": "holdout",
        "question": "Is the £2500 limit for Cycle to Work transferable to the Season Ticket Loan?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md", "benefits/season_ticket_loan.md"],
        "expected_evidence_groups": [
            "maximum value you can apply for is £2500",
            "season ticket loan up to the value of one month's net salary"
        ],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "decomposed",
            "requirements": [
                {"id": "r1", "query": "Cycle to Work limit £2500", "depends_on": []},
                {"id": "r2", "query": "Season Ticket Loan one month's net salary", "depends_on": []}
            ]
        }
    },
    {
        "id": "trap_10",
        "category": "trap_cases",
        "split": "holdout",
        "question": "Does my line manager approve TechScheme purchases directly?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["sent to a member of the people team to approve your request"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "TechScheme approve request people team", "depends_on": []}]
        }
    },

    # ---------------- 10 VIETNAMESE CONTEXT VARIATIONS ----------------
    {
        "id": "vi_01",
        "category": "vietnamese_context",
        "split": "development",
        "question": "Tôi muốn xin nghỉ 1 ngày thì phải báo trước bao nhiêu ngày?",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_evidence_groups": ["For 1 day** – you must give at least 3 days notice"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "holiday notice 1 day 3 days notice", "depends_on": []}]
        }
    },
    {
        "id": "vi_02",
        "category": "vietnamese_context",
        "split": "development",
        "question": "Nếu muốn vay tiền mua vé mùa đi lại thì điều kiện ban đầu là gì?",
        "reference_docs": ["benefits/season_ticket_loan.md"],
        "expected_evidence_groups": ["On completion of the probation period"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Season Ticket Loan completion probation period", "depends_on": []}]
        }
    },
    {
        "id": "vi_03",
        "category": "vietnamese_context",
        "split": "development",
        "question": "Gói hỗ trợ Work Ready cung cấp bao nhiêu tiền cho nhân viên mới?",
        "reference_docs": ["benefits/work_ready.md"],
        "expected_evidence_groups": ["you have a £250 Work Ready allowance"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Work Ready allowance £250 budget", "depends_on": []}]
        }
    },
    {
        "id": "vi_04",
        "category": "vietnamese_context",
        "split": "development",
        "question": "Đơn xin mua đồ công nghệ TechScheme được duyệt vào thời gian nào trong tuần?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["review all new applications every Friday afternoon"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "TechScheme review applications Friday afternoon", "depends_on": []}]
        }
    },
    {
        "id": "vi_05",
        "category": "vietnamese_context",
        "split": "holdout",
        "question": "Thời gian báo trước nếu nghỉ từ 3 ngày đến 4 ngày là bao lâu?",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_evidence_groups": ["For between 3 days - 4 days** – you must give at least 2 weeks notice"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "holiday notice 3 days 4 days 2 weeks notice", "depends_on": []}]
        }
    },
    {
        "id": "vi_06",
        "category": "vietnamese_context",
        "split": "holdout",
        "question": "Hạn mức tối đa được vay khi mua xe đạp đi làm là bao nhiêu bảng?",
        "reference_docs": ["benefits/cycle_to_work_scheme.md"],
        "expected_evidence_groups": ["maximum value you can apply for is £2500"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "Cycle to Work maximum value £2500", "depends_on": []}]
        }
    },
    {
        "id": "vi_07",
        "category": "vietnamese_context",
        "split": "holdout",
        "question": "Cấp bậc nào trong công ty được tham gia gói bảo hiểm y tế BUPA?",
        "reference_docs": ["benefits/private_medical_insurance.md"],
        "expected_evidence_groups": ["Grade 11 (Lead/Principal) and above"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "BUPA Private Medical Insurance Grade 11 Lead Principal", "depends_on": []}]
        }
    },
    {
        "id": "vi_08",
        "category": "vietnamese_context",
        "split": "holdout",
        "question": "Nếu nghỉ trên 2 tuần thì nhân viên phải báo trước bao lâu?",
        "reference_docs": ["benefits/taking_holiday.md"],
        "expected_evidence_groups": ["For greater than 2 weeks** – you must give 3 months notice"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "holiday notice greater than 2 weeks 3 months notice", "depends_on": []}]
        }
    },
    {
        "id": "vi_09",
        "category": "vietnamese_context",
        "split": "holdout",
        "question": "Thời gian khấu trừ lương cho gói TechScheme kéo dài trong bao nhiêu tháng?",
        "reference_docs": ["benefits/help_to_buy_tech.md"],
        "expected_evidence_groups": ["repay this amount via your salary across 12 months"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "TechScheme repay 12 months salary", "depends_on": []}]
        }
    },
    {
        "id": "vi_10",
        "category": "vietnamese_context",
        "split": "holdout",
        "question": "Công ty có hỗ trợ chế độ làm việc dồn giờ (compressed hours) không?",
        "reference_docs": ["benefits/flexible_working.md"],
        "expected_evidence_groups": ["We can only support reduced working hours and not compressed hours or other patterns"],
        "requires_depth_2": False,
        "frozen_plan": {
            "plan_mode": "direct",
            "requirements": [{"id": "r1", "query": "flexible working reduced working hours not compressed hours", "depends_on": []}]
        }
    },
]

print(f"Total raw cases: {len(raw_cases)}")
dev_count = sum(1 for c in raw_cases if c["split"] == "development")
hold_count = sum(1 for c in raw_cases if c["split"] == "holdout")
print(f"Development: {dev_count}, Holdout: {hold_count}")

# Verify evidence passages verbatim in reference docs
source_hashes = {}
for case in raw_cases:
    for doc in case["reference_docs"]:
        doc_path = DOCS_DIR / doc
        assert doc_path.exists(), f"Doc does not exist: {doc}"
        if doc not in source_hashes:
            content = doc_path.read_text(encoding="utf-8")
            source_hashes[doc] = hashlib.sha256(content.encode("utf-8")).hexdigest()
    for ev in case["expected_evidence_groups"]:
        found = False
        for doc in case["reference_docs"]:
            text = (DOCS_DIR / doc).read_text(encoding="utf-8")
            if ev in text:
                found = True
                break
        assert found, f"Evidence group not found in reference docs for {case['id']}: {ev}"

print("All positive evidence groups verified verbatim against corpus!")

cases_json_path = OUT_DIR / "cases_frozen.json"
cases_json_path.write_text(json.dumps(raw_cases, indent=2, ensure_ascii=False), encoding="utf-8")
cases_hash = hashlib.sha256(cases_json_path.read_bytes()).hexdigest()

gold_hashes = {
    "cases_frozen_sha256": cases_hash,
    "case_count": len(raw_cases),
    "development_cases": dev_count,
    "holdout_cases": hold_count,
    "source_document_hashes": source_hashes,
}
(OUT_DIR / "gold_hashes.json").write_text(json.dumps(gold_hashes, indent=2), encoding="utf-8")
print(f"Saved {cases_json_path} and gold_hashes.json successfully.")
