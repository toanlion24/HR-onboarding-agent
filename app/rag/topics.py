"""Reviewed HR vocabulary: topic names and synonyms only, never policy answers."""
TOPIC_PHRASES = {
 'holiday':('holiday','annual leave','taking holiday','nghỉ phép','phép năm','quỹ phép','ngày phép','nghỉ hàng năm'),
 'parental':('parental leave','maternity','paternity','thai sản','sinh con','sau sinh','trước sinh','vợ sinh','nhận con nuôi','nhận nuôi trẻ','nghỉ sinh'),
 'sick':('sick leave','sickness','nghỉ ốm','nghỉ bệnh','bị bệnh','nghỉ chăm con ốm'),
 'insurance':('pension scheme','insurance','BHXH','BHYT','BHTN','bảo hiểm bắt buộc','đóng bảo hiểm','hưu trí','lương hưu','luong huu','quỹ hưu trí','đóng hưu trí','chế độ hưu trí'),
 'probation':('probation','thử việc','lương thử việc'),
 'flexible':('flexible working','làm việc linh hoạt','lịch làm việc','lịch chuẩn','giờ làm','bán thời gian','làm bốn','làm 4','giảm thưởng','overtime','làm thêm','nghỉ bù','làm việc 4 ngày','4 ngày/tuần','4 ngày một tuần','4 ngày','4-day week','fewer than 5 days','dồn giờ','nén giờ','compressed hours','4 days','4 days per week','4 out of 5 days'),
 'hybrid':('hybrid working','làm việc kết hợp','làm từ xa','làm remote','làm việc từ nước ngoài','làm ở nước ngoài','đi lại mỗi ngày','nhà đến văn phòng','nhà đến địa điểm làm việc'),
 'expense':('expenses','công tác','công tác phí','hoàn ứng','thanh toán chi phí','hồ sơ thanh toán','Xero','lunchers','ăn trưa','bữa trưa'),
 'meeting_room':('office handbook','phòng họp','đặt phòng','đăng ký phòng','đăng ký chỗ ngồi','buổi họp','tổ chức họp','đổi lịch họp'),
 'office_supplies':('văn phòng phẩm','giấy bút','mua giấy','cấp phát','stationery'),
 'office_access':('khách đến','quyền ra vào','vào văn phòng','office access'),
 'technology':('help to buy tech','TechScheme','mua thiết bị','cấp thiết bị','thiết bị làm việc','máy công ty cấp','thiết bị được cấp','nợ thiết bị','mua đồ công nghệ','khoản mua đồ công nghệ','trả góp thiết bị','work ready','work-ready','work ready allowance','ngân sách thiết bị'),
 'cycle':('cycle to work','CycleScheme','xe đạp','tiền xe'),
 'income':('income protection','bảo vệ thu nhập','bảo hiểm thu nhập','phúc lợi thu nhập','thời gian chờ'),
 'life':('life insurance','bảo hiểm nhân thọ','quyền lợi tử vong','lương năm'),
 'privacy':('data protection','dữ liệu cá nhân','dữ liệu nhạy cảm','nhân sự nhạy cảm','bệnh án','hồ sơ nhân sự','lưu vĩnh viễn','xóa dữ liệu','giám sát','ghi âm','thông tin cá nhân','dữ liệu ứng viên'),
 'it_security':('acceptable use policy','mật khẩu','password','MFA','xác thực','lộ tài khoản','mất thiết bị','sự cố dữ liệu'),
 'salary':('salary pay slips','payroll','payslip','phiếu lương','bảng lương','giữ lương','lương tối thiểu','trả lương','thu lương'),
 'grievance':('raising an issue','khiếu nại','quấy rối','đối chất','phản ánh','trả đũa'),
 'performance':('capability procedure','performance management','hiệu suất','đánh giá kém','cảnh báo','sa thải','chấm dứt HĐLĐ','không hoàn thành công việc','hạ bậc','cắt lương'),
 'whistle':('whistleblowing','báo sai phạm','báo cáo sai phạm','ẩn danh','giữ kín danh tính','người tiếp nhận báo cáo','báo cáo thiện chí'),
 'referral':('referral policy','giới thiệu ứng viên','giới thiệu bạn','thưởng tuyển dụng'),
 'travel_support':('season ticket loan','vé đi lại','vay vé','đi lại dài hạn','vay tiền','cho vay','khoản vay','loan','loans'),
 'eyes':('eye tests','eyetest','khám mắt','kiểm tra thị lực','khám thị lực'),
 'counselling':('paid counselling','counselling','tư vấn tâm lý','tư vấn sức khỏe tinh thần','dịch vụ tư vấn','tinh thần','tư vấn trả phí','tâm lý','trị liệu','chuyên gia tâm lý','therapist','counsellor'),
 'onboarding':('onboarding','onboard','welcome pack','nhân viên mới','hội nhập',
               'vào làm','nhận việc','bắt đầu làm việc','bắt đầu công việc','ngày đầu đi làm',
               'new starter','after joining','starting work'),
 'security_clean':('clear desk clear screen','clear desk/clear screen','clear desk','clear screen','khóa màn hình','máy hủy giấy','máy hủy tài liệu','tài liệu nhạy cảm','rời chỗ làm'),
 'doc_sharing':('sharing documents outside made tech','sharing documents','document sharing','chia sẻ tài liệu','quyền truy cập bên ngoài','email cá nhân','quyền sửa','khách ngoài','thêm email cá nhân'),
 'one_to_one':('121 meetings','one to one meetings','121s','1-1','cuộc họp 1-1','họp 1-1','ghi chú cuộc họp','mục 121s trên bob','ghi lịch và ghi chú'),
 'lost_device':('lost stolen devices','lost or stolen devices','lost or stolen','mất thiết bị','mất máy tính','mất laptop','bị mất hoặc bị trộm','mất hoặc bị trộm','máy tính bị mất','máy tính bị trộm','bị đánh cắp','laptop khách hàng','mất máy tính khách hàng cấp','mất laptop khách hàng','delivery manager'),
 'pmi':('private medical insurance','bupa','bảo hiểm y tế tư nhân','bảo hiểm sức khỏe','bupa private medical insurance','p11d','lead','principal','grade 11','chịu thuế'),
 'byod':('bring your own device','byod','thiết bị cá nhân','jailbreak','bẻ khóa','cập nhật phần mềm','khóa màn hình 2 phút','mã hóa đĩa'),
 'dress_code':('dress code','trang phục','quần áo','quần nỉ thể thao','sweatpants','tracksuit bottoms','quần đùi thể thao'),
 'laptops_abroad':('taking made tech laptops abroad','laptops abroad','mang laptop ra nước ngoài','làm việc ở nước ngoài','ops-it-support','laptop ra nước ngoài','laptop abroad','take my laptop abroad','outside of the uk','abroad to work'),
}
# Common shorter formulations used outside formal policy titles.
for _topic,_phrases in {
 'holiday':('lấy phép','theo dõi phép','tính phép','nghỉ lễ','lịch nghỉ lễ'),
 'parental':('người cha','của cha','maternity leave','paternity leave','16 tuần','10 tuần','26 tuần'),
 'sick':('ốm',),
 'insurance':('bảo hiểm',),
 'salary':('lương','salary'),
 'flexible':('tuần làm việc','đổi lịch làm','đổi giờ','địa điểm làm'),
 'hybrid':('gặp trực tiếp','đi lại nhà văn phòng'),
 'technology':('laptop mới','giá máy','mua máy'),
 'privacy':('chatbot chung','kho chatbot'),
 'probation':('thời gian thử việc','3 tháng','ba tháng','1 tuần','tuần 6','đánh giá giữa kỳ','halfway review','half-way review'),
 'income':('75% lương','2 năm','13 tuần'),
 'life':('4 lần lương năm','4x'),
}.items():TOPIC_PHRASES[_topic]+= _phrases

# Equivalent document titles, not file paths or evaluation-question strings.
DOCUMENT_TOPICS = (
 (('taking holiday','nghỉ phép năm và ngày lễ'),('holiday',)),
 (('thai sản, nhận nuôi con và hỗ trợ cha mẹ','maternity, paternity, adoption and shared parental leave'),('parental',)),
 (('nghỉ ốm và hỗ trợ sức khỏe','sick leave'),('sick',)),
 (('bảo hiểm bắt buộc và hưu trí bổ sung','pension scheme'),('insurance',)),
 (('thử việc tại việt nam','probation at made tech'),('probation',)),
 (('làm việc linh hoạt','flexible working'),('flexible',)),
 (('làm việc kết hợp tại văn phòng và từ xa','hybrid working'),('hybrid',)),
 (('công tác và thanh toán chi phí','expenses'),('expense',)),
 (('sổ tay văn phòng và hành chính','office handbook'),('meeting_room','office_supplies','office_access')),
 (('hỗ trợ mua thiết bị công nghệ','help to buy tech with techscheme'),('technology',)),
 (('hỗ trợ xe đạp đi làm','cycle to work'),('cycle',)),
 (('bảo vệ thu nhập và bảo hiểm nhân thọ bổ sung','income protection and life insurance'),('income','life')),
 (('bảo vệ dữ liệu cá nhân tại việt nam','data protection'),('privacy',)),
 (('sử dụng hệ thống, tài sản và dữ liệu cá nhân','acceptable use policy'),('it_security','privacy')),
 (('tiền lương và phiếu lương','salary & pay slips'),('salary',)),
 (('phản ánh, khiếu nại và xử lý vấn đề tại nơi làm việc','raising an issue'),('grievance',)),
 (('hỗ trợ và đánh giá hiệu quả công việc','quản lý và hỗ trợ hiệu suất','capability procedure','performance management'),('performance',)),
 (('phản ánh sai phạm và bảo vệ người báo cáo','whistleblowing policy'),('whistle',)),
 (('giới thiệu ứng viên','employee referral policy'),('referral',)),
 (('hỗ trợ chi phí đi lại','season ticket loan'),('travel_support',)),
 (('hỗ trợ kiểm tra thị lực','eye tests'),('eyes',)),
 (('tư vấn sức khỏe tinh thần và hỗ trợ nhân viên','paid counselling'),('counselling',)),
 (('clear desk/clear screen', 'clear desk clear screen'), ('security_clean',)),
 (('sharing documents outside made tech',), ('doc_sharing',)),
 (('121 meetings', 'one to one meetings'), ('one_to_one',)),
 (('lost stolen devices', 'lost or stolen devices', 'lost or stolen'), ('lost_device',)),
 (('private medical insurance', 'bupa private medical insurance'), ('pmi',)),
 (('bring your own device', 'bring your own device policy', 'byod'), ('byod',)),
 (('dress code', 'trang phục'), ('dress_code',)),
 (('taking made tech laptops abroad', 'taking mt laptops abroad'), ('laptops_abroad',)),
 (('work ready', 'work-ready', 'work ready allowance'), ('technology', 'onboarding')),
 (('lunchers',), ('expense',)),
)


def document_aliases_for(title):
    from .graph_schema import normalized
    result=set()
    for names,topics in DOCUMENT_TOPICS:
        if normalized(title) in {normalized(n) for n in names}:
            for topic in topics:result.update(TOPIC_PHRASES[topic])
    return result
