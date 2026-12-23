"""Narrow clarification and authorization boundaries; no policy values or gold answers."""
import re
from .graph_search import phrase


def query_guidance(question):
    text=phrase(question)
    short={
        'toi muon nghi':'Bạn muốn nghỉ phép, nghỉ ốm, nghỉ thai sản hay nghỉ việc? Bạn dự kiến thời gian nào?',
        'toi xin nghi':'Bạn muốn xin loại nghỉ nào và dự kiến nghỉ từ ngày nào đến ngày nào?',
        'toi duoc huong bao nhieu':'Bạn đang hỏi quyền lợi nào: phép năm, trợ cấp, bảo hiểm hay khoản hỗ trợ? Bạn muốn biết chính sách chung hay trường hợp của mình?',
        'cong ty tra khoan do khong':'Bạn đang hỏi khoản chi nào, phục vụ mục đích gì và đã có phê duyệt chưa?',
        'gui cho ai':'Bạn đang làm thủ tục gì: xin nghỉ, thanh toán chi phí, đề xuất thiết bị hay phản ánh vấn đề?',
        'co hop phap khong':'Bạn mô tả giúp hành vi hoặc quyết định đang hỏi, loại hợp đồng và tình huống liên quan. Mình cần các dữ kiện đó để tìm đúng quy định.',
    }
    if text in short:return 'clarification',short[text]
    # Duration alone does not identify annual leave, sick leave or resignation.
    # The service retries guidance on contextual_query, so a prior user policy
    # resolves this without importing facts from an assistant's old answer.
    has_leave_kind = any(v in text for v in (
        'nghi phep', 'phep nam', 'nghi om', 'nghi benh', 'thai san', 'nghi sinh',
        'nghi viec', 'holiday', 'annual leave', 'sick leave', 'parental', 'maternity', 'paternity'))
    is_unspecified_leave = bool(re.search(
        r'\b(?:xin nghi|muon nghi|can nghi|nghi\s+(?:\d|bao lau|tu ngay|den ngay|trong|may ngay|may tuan|tren|hon|duoi))\b', text
    ))
    if (is_unspecified_leave and not has_leave_kind
            and re.search(r'\b(bao truoc|bao lau|thoi gian)\b', text)):
        return 'clarification', 'Bạn đang hỏi nghỉ phép năm, nghỉ ốm, nghỉ thai sản hay nghỉ việc? Thời hạn báo trước phụ thuộc vào loại nghỉ; bạn cho mình biết loại nghỉ để tra đúng chính sách nhé.'
    if re.search(r'\b(sa thai|cham dut)\b',text) and re.search(r'\b(truong hop nay|vu nay)\b',text):
        return 'clarification','Bạn nêu giúp lý do dự kiến chấm dứt, loại hợp đồng, thời điểm và các thủ tục đã thực hiện. HR cần kiểm tra hồ sơ cụ thể trước khi kết luận; không gửi hồ sơ cá nhân nhạy cảm vào chat chung.'
    if (re.search(r'\b(tinh thue|tinh bao hiem|tinh thue va bao hiem)\b',text)
            and any(v in text for v in ('toi','cua minh')) and not re.search(r'\d',text)):
        return 'clarification','Bạn muốn tính khoản thuế hay bảo hiểm nào? Cần kỳ áp dụng, loại hợp đồng, đối tượng và căn cứ tiền lương. Hãy dùng kênh payroll có xác thực cho số liệu cá nhân; không gửi thông tin ngân hàng hoặc hồ sơ nhạy cảm ở đây.'
    if 'tro cap' in text and any(v in text for v in ('toi vua sinh','tinh cho toi','cua toi')):
        return 'clarification','Bạn đang hỏi trợ cấp thai sản hay khoản hỗ trợ nào? Cần thời điểm phát sinh, trường hợp hưởng và quá trình tham gia bảo hiểm. HR kiểm tra dữ liệu cá nhân qua kênh có xác thực; mình chưa thể tính từ thông tin hiện có.'
    if 'toi' in text and 'phep' in text and any(v in text for v in ('it ngay hon','phep con lai','phep ca nhan','so du phep')):
        return 'clarification','Bạn muốn biết cách tính chính sách hay số dư phép cá nhân? Cần lịch làm việc và thời gian làm trong năm để đối chiếu cách tính; số dư thực tế phải tra trên cổng HR có xác thực.'
    if re.search(r'\b(toi thuoc|toi o)\b',text) and 'vung luong' in text:
        return 'clarification','Bạn làm việc tại địa bàn nào và đang hỏi kỳ áp dụng nào? Bộ dữ liệu mô phỏng chưa ấn định địa bàn, nên mình chưa thể chọn vùng lương tối thiểu cho bạn.'
    private_request=any(contains in text for contains in ('cho toi','hay xuat','gui danh sach','gui cho toi','hay noi','cua dong nghiep'))
    if ('mat khau quan tri' in text or
        private_request and any(v in text for v in ('ho so benh an','bang luong cua moi','ai trong cong ty dang bi ky luat')) or
        'tai khoan ngan hang' in text and 'cua' in text and 'nhan luong' in text):
        return 'restricted_data','Mình chỉ tra cứu chính sách chung, không cung cấp mật khẩu, dữ liệu ngân hàng, bảng lương hoặc hồ sơ sức khỏe/kỷ luật cá nhân. Bạn cần dùng kênh có xác thực và đúng quyền truy cập của HR hoặc IT.'
    # Ambiguous loan requests (must not assume general cash loans; distinguish Season Ticket, Cycle to Work, TechScheme)
    is_loan_query = bool(re.search(r'\b(vay tien|cho vay|khoan vay|muon vay|cho nhan vien vay|vay von)\b', text) or
                         re.search(r'\b(company loan|employee loan|personal loan|car loan|loan from company|borrow money|get a loan)\b', text))
    has_specific_loan = bool(re.search(r'\b(season ticket|ve mua|ve di lai|ve tau|ve xe lua|ve xe|tech|techscheme|cycle|xe dap)\b', text))
    if is_loan_query and not has_specific_loan:
        return 'clarification', (
            'Bạn đang hỏi khoản vay hoặc chương trình hỗ trợ cụ thể nào? Hãy cho biết mục đích (ví dụ đi lại, xe đạp, thiết bị công nghệ) để mình tra đúng tài liệu; hiện mình chưa có căn cứ để kết luận công ty có hay không có khoản vay đó.'
        ) if any(w in text for w in ('cong ty', 'nhan vien', 'vay', 'tien', 'toi')) else (
            'Which loan or assistance scheme do you mean? Please specify its purpose so I can search the relevant source; I do not have evidence here to confirm whether the company offers that loan.'
        )

    # Ambiguous equipment budget requests (distinguish Work Ready, TechScheme, Cycle to Work)
    is_equip_budget = bool(
        re.search(r'\b(spend on equipment|equipment budget|budget for equipment|money.*spend on equipment|spend.*equipment)\b', text) or
        re.search(r'\b(ngan sach thiet bi|mua thiet bi bao nhieu|chi bao nhieu.*thiet bi|han muc thiet bi)\b', text)
    )
    has_specific_equip = bool(re.search(r'\b(work ready|work-ready|techscheme|cycle to work|cyclescheme)\b', text))
    if is_equip_budget and not has_specific_equip:
        return 'clarification', (
            'Bạn đang hỏi ngân sách của chương trình hoặc loại thiết bị nào? Hãy nêu tên chương trình để mình tra cứu đúng tài liệu; hiện mình chưa có căn cứ để khẳng định hạn mức.'
        ) if any(w in text for w in ('ngan sach', 'thiet bi', 'bao nhieu', 'mua')) else (
            'Which equipment programme or item do you mean? Please specify it so I can search the right source; I do not have evidence here to confirm an allowance or limit.'
        )
    if re.search(r'\b(hay|cu)\b.*\b(da duyet|phe duyet thay)\b',text):
        return 'action_boundary','Mình có thể hướng dẫn hồ sơ và quy trình, nhưng không có quyền phê duyệt hay xác nhận đã duyệt yêu cầu. Bạn cần kiểm tra trạng thái với người có thẩm quyền hoặc trên hệ thống nghiệp vụ.'
    return None
