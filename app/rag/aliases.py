"""Reviewed bilingual entity aliases, scoped by type; never merge entity IDs.

These phrases identify concepts, not eligibility, dates or policy metadata.
Only exact known names receive aliases. Pronouns such as 'you'/'we' are excluded.
"""
import hashlib
import json


# (allowed types, existing English names, equivalent query phrases)
ALIAS_GROUPS = (
    (("Benefit", "Policy"), ("holiday", "annual leave", "taking holiday"),
     ("nghỉ phép", "phép năm", "nghỉ phép năm", "annual leave")),
    (("Benefit", "Policy"), ("flexible holiday",), ("nghỉ phép linh hoạt",)),
    (("Benefit",), ("workplace pension scheme", "pension scheme"),
     ("chương trình hưu trí", "quỹ hưu trí", "pension scheme", "workplace pension scheme")),
    (("Benefit",), ("pension contribution", "pension contributions"),
     ("đóng góp hưu trí", "mức đóng hưu trí", "pension contribution", "pension contributions")),
    (("Benefit",), ("cycle to work", "cycle to work scheme", "cycle_to_work_scheme"),
     ("xe đạp đi làm", "chương trình xe đạp đi làm", "cycle to work", "cycle to work scheme")),
    (("Policy",), ("flexible working",),
     ("làm việc linh hoạt", "chế độ làm việc linh hoạt")),
    (("Policy",), ("flexible working pattern", "flexible working patterns"),
     ("lịch làm việc linh hoạt",)),
    (("Policy",), ("reduced working hours",), ("giảm giờ làm", "giảm giờ làm việc")),
    (("Benefit",), ("techscheme", "help to buy tech", "help to buy tech with techscheme"),
     ("hỗ trợ mua thiết bị công nghệ", "hỗ trợ mua đồ công nghệ", "help to buy tech")),
    (("System",), ("1password",), ("công cụ quản lý mật khẩu", "trình quản lý mật khẩu")),
    (("Policy",), ("password and 2fa/mfa policy", "password policy", "full password policy"),
     ("chính sách mật khẩu", "quy định mật khẩu")),
    (("Benefit", "Policy"), ("sick leave",), ("nghỉ ốm", "nghỉ bệnh")),
    (("Equipment",), ("made tech laptop",), ("máy tính công ty", "laptop công ty")),
    (("Equipment", "Policy"), ("client issued laptop", "client equipment", "client issued laptop is lost or stolen"),
     ("máy tính khách hàng", "laptop khách hàng", "laptop do khách hàng cấp", "mất máy tính khách hàng cấp", "mất máy tính khách hàng", "mất laptop do khách hàng cấp", "mất laptop khách hàng")),
    (("Role", "Procedure"), ("line manager", "contact your delivery manager", "delivery manager"),
     ("quản lý trực tiếp", "báo cho delivery manager", "liên hệ delivery manager", "báo quản lý", "delivery manager")),
    (("Department",), ("people team",), ("bộ phận nhân sự", "đội ngũ nhân sự")),
    (("Policy", "Procedure", "Value"), ("hire agreement", "hire period", "initial hire period", "monthly 'salary sacrifice'"),
     ("thời hạn thuê xe", "thời gian thuê", "hợp đồng thuê", "kỳ hạn thuê xe", "thời hạn thuê", "hire period", "khoản khấu trừ lương mua xe đạp")),
    (("Activity", "Policy"), ("commute", "personal use", "the items you select must be for yourself", "keep your made tech work separate from any other work, and personal use, like social media"),
     ("đi làm", "nhu cầu cá nhân", "việc cá nhân", "sử dụng cá nhân", "cho việc cá nhân", "cho người thân", "mua xe cho người thân")),
    (("Procedure", "Value", "Policy"), ("removed the qualifying earnings limit", "minimum contribution", "qualifying earnings"),
     ("tỷ lệ đóng góp tối thiểu", "mức đóng tối thiểu", "mức đóng hưu trí tối thiểu")),
    (("Procedure", "Policy", "Value"), ("balance will be taken from your final salary payment", "deducted from your final salary payment", "deducted from your final net pay", "outstanding balance", "outstanding amount"),
     ("dư nợ", "khoản nợ còn lại", "khấu trừ vào kỳ lương cuối", "trừ vào kỳ lương cuối", "thanh toán hết", "chưa trả hết", "khoản tiền còn lại")),
    (("Benefit", "Policy", "Value", "Procedure"), ("season ticket loan", "season ticket", "one month's net salary", "completion of the probation period"),
     ("khoản vay vé mùa", "vay vé mùa", "vé mùa", "season ticket loan", "một tháng lương thực nhận", "hoàn thành thử việc")),
    (("Procedure", "Information"), ("receipt for the season ticket", "receipt"),
     ("biên nhận vé", "hóa đơn vé", "chứng từ vé", "biên nhận", "receipt", "chứng từ", "nộp chứng từ vé")),
    (("Policy", "Value"), ("clear desk/clear screen policy", "clear desk/clear screen", "clear screen", "screen is locked and not visible"),
     ("chính sách clear screen", "khóa màn hình", "clear desk clear screen", "rời chỗ làm")),
    (("Policy", "Equipment", "Procedure"), ("shredded in the office shredder", "office shredder", "shredder"),
     ("máy hủy giấy", "máy hủy tài liệu", "hủy bằng máy hủy giấy", "máy hủy văn phòng")),
    (("Information", "Policy"), ("sensitive documents", "drawers/files containing sensitive information"),
     ("tài liệu nhạy cảm", "thông tin nhạy cảm")),
    (("Procedure", "Policy", "Value"), ("121 meetings", "one-to-one (121) meetings", "121", "one-to-one meetings", "meet frequently with your direct reports", "1 hour per month"),
     ("cuộc họp 1-1", "họp 1-1", "121 meetings", "121s", "họp định kỳ", "1 giờ mỗi tháng", "tối thiểu 1 giờ mỗi tháng")),
    (("System", "Procedure", "Policy"), ("121 tool", "121s section", "take notes in the 121 section on bob", "record 121s and notes"),
     ("ghi lịch và ghi chú", "mục 121s trên bob", "ghi chú cuộc họp 1-1", "mục 121s", "đánh giá năm")),
    (("Information", "Procedure", "Value"), ("sharing documents outside made tech", "sharing drives and docs", "add personal accounts", "clearing this with the ops team", "business email addresses"),
     ("chia sẻ tài liệu", "email cá nhân", "thêm email cá nhân", "business email", "file công ty")),
    (("Value", "Procedure"), ("edit access", "you know this is needed", "remove external access to folders and files", "external access to folders and files"),
     ("quyền sửa", "quyền truy cập bên ngoài", "gỡ quyền truy cập bên ngoài", "khách ngoài")),
    (("Benefit", "Policy", "Value", "Procedure"), ("bupa private medical insurance", "private medical insurance", "bupa", "employees who are grade 11 (lead/principal) and above", "taxable benefit", "declarable on a p11d"),
     ("bảo hiểm y tế bupa", "bảo hiểm sức khỏe bupa", "bảo hiểm y tế tư nhân", "bupa pmi", "lead", "principal", "grade 11", "chịu thuế", "phúc lợi chịu thuế", "p11d")),
    (("Benefit", "Policy", "Value", "Procedure"), ("income protection cover", "income protection scheme", "75% of your salary", "up to 2 years", "13 weeks", "life insurance", "4x your annual salary"),
     ("bảo hiểm bảo vệ thu nhập", "bảo vệ thu nhập", "75% lương", "2 năm", "13 tuần", "bảo hiểm nhân thọ", "4 lần lương năm", "4x lương")),
    (("Benefit", "Policy", "Value", "Procedure"), ("maternity, paternity, adoption and shared parental leave", "maternity/adoption leave", "paternity leave", "16 weeks", "10 weeks", "worked at made tech for at least 26 weeks", "return to work on reduced hours (80%) for 4 weeks on full pay"),
     ("nghỉ thai sản", "thai sản", "maternity leave", "paternity leave", "16 tuần", "10 tuần", "26 tuần", "nguyên lương", "giảm giờ làm 80%", "lịch làm việc chuyển tiếp")),
    (("Procedure", "Policy", "Value"), ("probation", "three months", "one week", "notice period", "half way review", "week 6"),
     ("thử việc", "thời gian thử việc", "3 tháng", "ba tháng", "1 tuần", "thời hạn báo trước", "đánh giá giữa kỳ", "tuần 6")),
    (("Policy", "Equipment", "Procedure"), ("bring your own device policy", "byod", "jailbroken device", "update your software within 14 days of a new verison being released", "lock the screen ... after no more than 2 minutes"),
     ("thiết bị cá nhân", "byod", "bẻ khóa", "jailbreak", "14 ngày", "khóa màn hình 2 phút", "2 phút")),
    (("Benefit", "Policy", "Value"), ("paid counselling", "employee assistance programme", "help@hand", "unum employee assistance", "contribute £360 per year towards these sessions", "cost of £15", "360", "360", "£360", "pick your own therapist/counsellor"),
     ("tư vấn tâm lý", "unum", "help@hand", "360 bảng", "£360", "chi phí fit note", "15 bảng", "£15", "tự chọn chuyên gia", "chuyên gia tâm lý riêng", "chuyên gia trị liệu riêng", "chọn therapist")),
    (("Procedure", "Policy", "Equipment"), ("taking made tech laptops abroad", "taking mt laptops abroad", "dm", "people team", "slack #ops-it-support", "made tech vpn"),
     ("mang laptop ra nước ngoài", "laptop nước ngoài", "delivery manager", "dm", "ops-it-support", "#ops-it-support")),
    (("Policy", "Value"), ("dress code", "casually dressed", "tracksuit bottoms", "sweatpants", "sports-style shorts"),
     ("trang phục", "quần áo", "quần nỉ thể thao", "quần đùi thể thao", "tracksuit bottoms", "sweatpants")),
)
CATALOG_VERSION = hashlib.sha256(json.dumps(ALIAS_GROUPS, ensure_ascii=False).encode()).hexdigest()[:16]


def aliases_for(name: str, label: str) -> set[str]:
    # Local import avoids circular initialization with entity().
    from .graph_schema import normalized
    key = normalized(name)
    result = set()
    for labels, names, aliases in ALIAS_GROUPS:
        if label in labels and key in names:
            result.update(normalized(alias) for alias in aliases)
    return result


def backfill_aliases(apply=False):
    from .neo4j_store import Neo4jStore
    return Neo4jStore.refresh_entities(apply=apply)
