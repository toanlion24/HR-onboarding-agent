"""Freeze ten new source-bound checks; do not tune ranking against their results."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CASES=[
 ('screen_lock','guides/office/clear_desk_clear_screen.md','Theo Clear Desk/Clear Screen, rời chỗ làm thì cần làm gì với màn hình?',
  'If you need to leave your workstation for any reason, you should ensure your screen is locked and not visible',
  ['screen is locked','not visible'],'Khóa màn hình và không để nội dung hiển thị cho người khác.'),
 ('paper_disposal','guides/office/clear_desk_clear_screen.md','Theo Clear Desk/Clear Screen, tài liệu nhạy cảm không cần nữa phải xử lý thế nào?',
  'When no longer needed, sensitive documents should be shredded in the office shredder',
  ['shredded','office shredder'],'Hủy bằng máy hủy giấy ở văn phòng.'),
 ('personal_email','guides/security/document_sharing.md','Sharing documents outside Made Tech có cho thêm email cá nhân của tôi vào file công ty không?',
  'We should only share drives and docs with business email addresses: don’t add personal accounts (including your own!) to any Made Tech owned file without clearing this with the Ops team.',
  ['business email addresses','Ops team'],'Chỉ dùng email công việc; tài khoản cá nhân cần được Ops chấp thuận trước.'),
 ('guest_edit','guides/security/document_sharing.md','Trong Sharing documents outside Made Tech, khách ngoài công ty có mặc định được quyền sửa không?',
  'Only grant edit access where you know this is needed: ‘View’ or ‘Comment’ access is usually fine for guests, so please use these by default.',
  ['edit access','View','Comment'],'Mặc định View hoặc Comment; chỉ cấp Edit khi biết thực sự cần.'),
 ('external_expiry','guides/security/document_sharing.md','Theo Sharing documents outside Made Tech, cần làm gì với quyền truy cập bên ngoài khi không còn cần?',
  'Remove external access to folders and files when it’s no longer needed.',
  ['Remove external access','no longer needed'],'Gỡ quyền truy cập bên ngoài khi không còn cần.'),
 ('one_to_one_minimum','guides/line-management/121s.md','Theo 121 Meetings, quản lý cần dành tối thiểu bao nhiêu thời gian mỗi tháng cho từng nhân viên trực tiếp?',
  'You should meet frequently with your direct reports for a minimum of 1 hour per month.',
  ['minimum of 1 hour per month'],'Tối thiểu 1 giờ mỗi tháng cho từng nhân viên trực tiếp.'),
 ('one_to_one_tool','guides/line-management/121s.md','Theo 121 Meetings, ghi lịch và ghi chú cuộc họp ở đâu và các ghi chú dùng làm gì?',
  "We use the 121s section on bob to schedule and take notes of all our 121's. These notes become data points that your direct reports can use to prepare for annual reviews and promotions.",
  ['121s section on bob','annual reviews and promotions'],'Dùng mục 121s trên bob; ghi chú phục vụ chuẩn bị đánh giá năm và thăng tiến.'),
 ('travel_loan_limit','benefits/season_ticket_loan.md','Season Ticket Loan có hạn mức bao nhiêu và cần hoàn thành điều kiện gì trước?',
  "On completion of the probation period, we offer a season ticket loan up to the value of one month's net salary.",
  ['completion of the probation period',"one month's net salary"],'Sau khi hoàn thành thử việc, tối đa một tháng lương thực nhận.'),
 ('travel_loan_receipt','benefits/season_ticket_loan.md','Theo Season Ticket Loan, tôi có cần nộp chứng từ vé không?',
  'You will need to provide a receipt for the season ticket.',
  ['provide a receipt'],'Cần cung cấp biên nhận vé.'),
 ('travel_loan_exit','benefits/season_ticket_loan.md','Theo handbook gốc Season Ticket Loan, dư nợ được xử lý thế nào nếu nghỉ việc trước khi trả hết?',
  'If you leave the company prior to your loan being repaid, the outstanding balance will be deducted from your final salary payment.',
  ['outstanding balance','final salary payment'],'Theo handbook gốc, dư nợ bị trừ vào kỳ lương cuối; không suy áp dụng cho quốc gia khác.'),
]


def main():
    cases=[]
    for identity,source,question,quote,terms,expected in CASES:
        text=(ROOT/'data/documents'/source).read_text(encoding='utf-8')
        if quote not in text:raise ValueError('Quote mismatch: '+identity)
        cases.append({'id':'new_'+identity,'language':'vi','kind':'supported','topic':identity,
                      'question':question,'document':source,'source_quote':quote,'evidence_terms':terms,
                      'expected_answer':expected,'source_sha256':hashlib.sha256(text.encode()).hexdigest()})
    path=ROOT/'tests/fixtures/graph_optimization_holdout.json'
    if path.exists():
        if json.loads(path.read_text(encoding='utf-8'))!=cases:raise ValueError('Frozen holdout already differs')
    else:path.write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Frozen holdout:',len(cases))


if __name__=='__main__':main()
