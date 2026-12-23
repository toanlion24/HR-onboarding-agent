from app.rag.graph_search import GraphSearch
import json

test_questions = [
    ("cycle_duration_vi", "Khoản khấu trừ lương mua xe đạp đi làm kéo dài bao lâu?", "benefits/cycle_to_work_scheme.md", "12 month"),
    ("cycle_personal_vi", "Tôi có thể dùng chương trình xe đạp đi làm mua xe cho người thân không?", "benefits/cycle_to_work_scheme.md", "must be for yourself"),
    ("tech_repay_vi", "Mua đồ công nghệ qua TechScheme trả góp bằng lương trong bao nhiêu tháng?", "benefits/help_to_buy_tech.md", "12 months"),
    ("tech_exit_vi", "Nghỉ việc khi chưa trả hết khoản mua đồ công nghệ thì khoản nợ được thu thế nào?", "benefits/help_to_buy_tech.md", "outstanding amount"),
    ("lost_client_vi", "Mất máy tính khách hàng cấp thì báo ai để vô hiệu hóa thiết bị?", "guides/security/lost_or_stolen.md", "Delivery Manager"),
    ("new_screen_lock", "Theo Clear Desk/Clear Screen, rời chỗ làm thì cần làm gì với màn hình?", "guides/office/clear_desk_clear_screen.md", "screen is locked"),
    ("new_paper_disposal", "Theo Clear Desk/Clear Screen, tài liệu nhạy cảm không cần nữa phải xử lý thế nào?", "guides/office/clear_desk_clear_screen.md", "office shredder"),
    ("new_personal_email", "Sharing documents outside Made Tech có cho thêm email cá nhân của tôi vào file công ty không?", "guides/security/document_sharing.md", "business email"),
    ("new_guest_edit", "Trong Sharing documents outside Made Tech, khách ngoài công ty có mặc định được quyền sửa không?", "guides/security/document_sharing.md", "edit access"),
    ("new_external_expiry", "Theo Sharing documents outside Made Tech, cần làm gì với quyền truy cập bên ngoài khi không còn cần?", "guides/security/document_sharing.md", "Remove external access"),
    ("new_one_to_one_minimum", "Theo 121 Meetings, quản lý cần dành tối thiểu bao nhiêu thời gian mỗi tháng cho từng nhân viên trực tiếp?", "guides/line-management/121s.md", "1 hour per month"),
    ("new_one_to_one_tool", "Theo 121 Meetings, ghi lịch và ghi chú cuộc họp ở đâu và các ghi chú dùng làm gì?", "guides/line-management/121s.md", "121s section on bob"),
    ("new_travel_loan_limit", "Season Ticket Loan có hạn mức bao nhiêu và cần hoàn thành điều kiện gì trước?", "benefits/season_ticket_loan.md", "one month's net salary"),
    ("new_travel_loan_receipt", "Theo Season Ticket Loan, tôi có cần nộp chứng từ vé không?", "benefits/season_ticket_loan.md", "receipt"),
    ("new_travel_loan_exit", "Theo handbook gốc Season Ticket Loan, dư nợ được xử lý thế nào nếu nghỉ việc trước khi trả hết?", "benefits/season_ticket_loan.md", "outstanding balance"),
]

passed = 0
for qid, q, expected_doc, expected_term in test_questions:
    facts = GraphSearch.search(q, limit=10)
    docs = [f.source_doc for f in facts]
    terms_found = any(expected_term.lower() in f.evidence.lower() for f in facts)
    doc_match = expected_doc in docs[:5]
    rank = docs.index(expected_doc) + 1 if expected_doc in docs else -1
    ok = doc_match and terms_found
    if ok:
        passed += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {qid}: doc_rank={rank}, term_found={terms_found}")
    if not ok:
        print(f"   Query: {q}")
        print(f"   Top 3 docs: {docs[:3]}")
        if facts:
            print(f"   Top 1 evidence: {facts[0].evidence[:100]}")

print(f"\nTotal: {passed}/{len(test_questions)} passed!")
