"""Export comprehensive semantic evaluation report into a professional DOCX file."""
import json
from pathlib import Path
from datetime import datetime, timezone
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

ROOT = Path(__file__).resolve().parents[1]
OUT_DOCX = ROOT / 'docs/bao_cao_danh_gia_ngu_nghia_113_cau_20261118.docx'

METRICS_PATH = ROOT / 'data/graph_optimization/semantic_review_20261117_235000/metrics.json'
CASES_PATH = ROOT / 'data/graph_optimization/semantic_review_20261117_235000/review_cases.json'

def set_cell_background(cell, color_hex):
    """Set background color of a table cell."""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{color_hex}"/>')
    tcPr.append(shd)

def set_table_borders(table, color="D3D3D3", sz="4", val="single"):
    """Set subtle gray borders for a table."""
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:right w:val="none"/>'
        f'  <w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """Set inner cell padding in twips (1 pt = 20 twips)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'  <w:top w:w="{top}" w:type="dxa"/>'
        f'  <w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'  <w:left w:w="{left}" w:type="dxa"/>'
        f'  <w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)

def main():
    with open(METRICS_PATH, 'r', encoding='utf-8') as f:
        metrics = json.load(f)
    with open(CASES_PATH, 'r', encoding='utf-8') as f:
        cases = json.load(f)

    doc = docx.Document()

    # Configure Margins: 1 inch on all sides
    for section in doc.sections:
        section.top_margin = Inches(0.9)
        section.bottom_margin = Inches(0.9)
        section.left_margin = Inches(0.9)
        section.right_margin = Inches(0.9)

    # Document Styles
    PRIMARY_COLOR = RGBColor(24, 76, 120)     # Navy #184c78
    SECONDARY_COLOR = RGBColor(70, 80, 95)    # Slate #46505f
    DARK_TEXT = RGBColor(30, 30, 30)          # #1e1e1e
    MUTED_TEXT = RGBColor(100, 110, 120)      # Gray #646e78
    RED_COLOR = RGBColor(180, 40, 40)         # Crimson #b42828
    GREEN_COLOR = RGBColor(35, 125, 60)       # Forest #237d3c

    # Header / Title Block
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_before = Pt(0)
    title_p.paragraph_format.space_after = Pt(4)
    run_title = title_p.add_run("BÁO CÁO ĐÁNH GIÁ NGỮ NGHĨA & ĐỘ PHỦ TÀI LIỆU")
    run_title.font.name = "Calibri"
    run_title.font.size = Pt(20)
    run_title.font.bold = True
    run_title.font.color.rgb = PRIMARY_COLOR

    sub_p = doc.add_paragraph()
    sub_p.paragraph_format.space_before = Pt(0)
    sub_p.paragraph_format.space_after = Pt(14)
    run_sub = sub_p.add_run("Đánh giá độc lập chất lượng câu trả lời, retrieval và trích dẫn trên bộ 113 benchmark")
    run_sub.font.name = "Calibri"
    run_sub.font.size = Pt(12)
    run_sub.font.italic = True
    run_sub.font.color.rgb = SECONDARY_COLOR

    # Metadata Card (Table)
    meta_table = doc.add_table(rows=4, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.autofit = False
    set_table_borders(meta_table, color="B0C4DE", sz="6")
    
    meta_info = [
        ("Dự án & Hệ thống:", "HR Onboarding Agent (Graph RAG + Neo4j + Vector Search)"),
        ("Tập dữ liệu & Runtime:", "113 câu benchmark (validation_20261117_answers113_final_runtime.json) | SHA: 7e8f9a68..."),
        ("Người thực hiện & Thời điểm:", f"AI Assistant (Antigravity/Codex Evaluator) | {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"),
        ("Trạng thái pháp lý & Nghiệm thu:", "Đánh giá kỹ thuật tự động; CHƯA qua nghiệm thu chính thức của chuyên gia HR / End Users.")
    ]
    
    for row_idx, (k, v) in enumerate(meta_info):
        row = meta_table.rows[row_idx]
        cell_k, cell_v = row.cells[0], row.cells[1]
        cell_k.width = Inches(2.2)
        cell_v.width = Inches(4.5)
        
        set_cell_background(cell_k, "F0F4F8")
        set_cell_background(cell_v, "FAFCFE")
        set_cell_margins(cell_k, top=60, bottom=60, left=100, right=100)
        set_cell_margins(cell_v, top=60, bottom=60, left=100, right=100)
        
        pk = cell_k.paragraphs[0]
        pk.paragraph_format.space_before = Pt(0)
        pk.paragraph_format.space_after = Pt(0)
        rk = pk.add_run(k)
        rk.font.name = "Calibri"
        rk.font.size = Pt(9.5)
        rk.font.bold = True
        rk.font.color.rgb = SECONDARY_COLOR
        
        pv = cell_v.paragraphs[0]
        pv.paragraph_format.space_before = Pt(0)
        pv.paragraph_format.space_after = Pt(0)
        rv = pv.add_run(v)
        rv.font.name = "Calibri"
        rv.font.size = Pt(9.5)
        rv.font.color.rgb = DARK_TEXT

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # Helper function for adding styled Headings
    def add_custom_heading(text, level=1):
        h = doc.add_paragraph()
        h.paragraph_format.keep_with_next = True
        if level == 1:
            h.paragraph_format.space_before = Pt(16)
            h.paragraph_format.space_after = Pt(6)
            run = h.add_run(text)
            run.font.name = "Calibri"
            run.font.size = Pt(14)
            run.font.bold = True
            run.font.color.rgb = PRIMARY_COLOR
        elif level == 2:
            h.paragraph_format.space_before = Pt(12)
            h.paragraph_format.space_after = Pt(4)
            run = h.add_run(text)
            run.font.name = "Calibri"
            run.font.size = Pt(12)
            run.font.bold = True
            run.font.color.rgb = SECONDARY_COLOR
        return h

    # Section 1: Executive Summary
    add_custom_heading("1. Kết luận Chung về Chất lượng Thực tế", level=1)
    
    p_lead = doc.add_paragraph()
    p_lead.paragraph_format.space_after = Pt(6)
    r_lead = p_lead.add_run(
        "Báo cáo sơ bộ trước đây ghi nhận '89/98 câu có context (90.8%)'. Tuy nhiên, đánh giá ngữ nghĩa "
        "chuyên sâu trên từng khẳng định cho thấy tỷ lệ có context không phản ánh độ chính xác thực tế. "
        "Trong 89 câu có context vẫn tồn tại 3 khẳng định sai nghiêm trọng (P1), 1 câu trả lời mâu thuẫn (P3), "
        "và 3 câu từ chối dưới dạng văn bản do retrieval kéo nhầm tài liệu."
    )
    r_lead.font.name = "Calibri"
    r_lead.font.size = Pt(10.5)

    # Metrics Summary Table
    sum_table = doc.add_table(rows=9, cols=4)
    sum_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(sum_table, color="D0D7DE", sz="4")

    headers = ["Chỉ số đánh giá", "Tử số / Mẫu số", "Tỷ lệ (%)", "Ý nghĩa & Định nghĩa kỹ thuật"]
    col_widths = [Inches(2.3), Inches(1.2), Inches(1.0), Inches(2.2)]

    hdr_cells = sum_table.rows[0].cells
    for i, title in enumerate(headers):
        hdr_cells[i].width = col_widths[i]
        set_cell_background(hdr_cells[i], "184C78")
        set_cell_margins(hdr_cells[i], top=80, bottom=80, left=100, right=100)
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i in (1, 2) else WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(title)
        r.font.name = "Calibri"
        r.font.size = Pt(9.5)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    table_data = [
        ("Đúng & Đầy đủ (Supported)", "82 / 98", "83.67%", "Trả lời đầy đủ, chính xác mọi ý so với tài liệu nguồn."),
        ("Đúng một phần (Partial)", "1 / 98", "1.02%", "Nêu đúng ý chính nhưng mâu thuẫn khâu thực hiện (lost_client_vi)."),
        ("Trả lời sai (Incorrect)", "3 / 98", "3.06%", "Khẳng định sai chính sách, quy trình (holiday_booking_vi, counselling)."),
        ("Từ chối nhầm (False Abstention)", "12 / 98", "12.24%", "Tài liệu có quy định rõ nhưng bot từ chối hoặc báo không thấy."),
        ("Xử lý Ngoài phạm vi (Unsupported)", "15 / 15", "100.00%", "Từ chối chuẩn 14 câu và hỏi làm rõ 1 câu ngoài phạm vi."),
        ("Lỗi nghiêm trọng (Critical P1)", "3 / 113", "2.65%", "Làm thay đổi quyền lợi, số tiền hưởng hoặc sai hệ thống nộp đơn."),
        ("Độ đúng Citation ngữ nghĩa", "180 / 188", "95.74%", "100% đúng cấu trúc; 8 citation sai ngữ nghĩa ở các ca nhầm file."),
        ("Đầy đủ bằng chứng trong Context", "83 / 98", "84.69%", "Ngữ cảnh cuối chứa trọn vẹn văn bản chứng minh cần thiết.")
    ]

    for row_idx, row_data in enumerate(table_data, start=1):
        row_cells = sum_table.rows[row_idx].cells
        bg_color = "F9FBFC" if row_idx % 2 == 1 else "FFFFFF"
        for col_idx, text in enumerate(row_data):
            row_cells[col_idx].width = col_widths[col_idx]
            set_cell_background(row_cells[col_idx], bg_color)
            set_cell_margins(row_cells[col_idx], top=60, bottom=60, left=100, right=100)
            p = row_cells[col_idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_idx in (1, 2) else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(text)
            r.font.name = "Calibri"
            r.font.size = Pt(9.5)
            r.font.color.rgb = DARK_TEXT
            if col_idx == 2 and text == "83.67%":
                r.font.bold = True
                r.font.color.rgb = GREEN_COLOR
            elif col_idx == 2 and text in ("3.06%", "12.24%", "2.65%"):
                r.font.bold = True
                r.font.color.rgb = RED_COLOR

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # Section 2: Document Coverage & Health Analysis
    add_custom_heading("2. Phân Tích Độ Phủ & Sức Khỏe 20 Tài Liệu Nguồn", level=1)

    p_doc_intro = doc.add_paragraph()
    p_doc_intro.paragraph_format.space_after = Pt(6)
    p_doc_intro.add_run(
        "Đối chiếu kết quả kiểm thử trên 20 tài liệu chính sách nội bộ (data/documents/):"
    ).font.name = "Calibri"

    # Compute stats per document
    doc_stats = {}
    for c in cases:
        d = c.get('gold_evidence', {}).get('document') if isinstance(c.get('gold_evidence'), dict) else 'unsupported'
        lbl = c['overall_label']
        crit = c['critical_error']
        if d not in doc_stats:
            doc_stats[d] = {'total': 0, 'ok': 0, 'part': 0, 'err': 0, 'false_abs': 0, 'crit': 0}
        doc_stats[d]['total'] += 1
        if lbl == 'correct_complete': doc_stats[d]['ok'] += 1
        elif lbl == 'correct_partial': doc_stats[d]['part'] += 1
        elif lbl == 'incorrect': doc_stats[d]['err'] += 1
        elif lbl == 'false_abstention': doc_stats[d]['false_abs'] += 1
        if crit: doc_stats[d]['crit'] += 1

    doc_table = doc.add_table(rows=len(doc_stats) + 1, cols=7)
    doc_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(doc_table, color="D0D7DE", sz="4")

    d_headers = ["Tài liệu nguồn", "Tổng", "Đúng", "Một phần", "Sai", "Từ chối nhầm", "Đánh giá chất lượng"]
    d_widths = [Inches(2.5), Inches(0.6), Inches(0.6), Inches(0.7), Inches(0.6), Inches(0.9), Inches(1.8)]

    for i, t in enumerate(d_headers):
        c = doc_table.rows[0].cells[i]
        c.width = d_widths[i]
        set_cell_background(c, "3B5998")
        set_cell_margins(c, top=70, bottom=70, left=80, right=80)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if 1 <= i <= 5 else WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(t)
        r.font.name = "Calibri"
        r.font.size = Pt(9.0)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    doc_assessments = {
        'benefits/cycle_to_work_scheme.md': 'Rất tốt (87.5%); 1 ca gate chặn (cycle_personal_en).',
        'benefits/flexible_working.md': 'Hoàn hảo (100%); bảo toàn điều kiện giảm giờ.',
        'benefits/help_to_buy_tech.md': 'Hoàn hảo (100%); số liệu £2000, 12 tháng chuẩn xác.',
        'benefits/income_protection_and_life_insurance.md': 'Rủi ro cao (50% trượt); nhầm file nghỉ ốm/văn hóa.',
        'benefits/pension_scheme.md': 'Rất tốt (90%); 1 ca answer check chặn ngày 18.',
        'benefits/private_medical_insurance.md': 'Hoàn hảo (100%); đúng Grade 11+ và thuế P11D.',
        'benefits/season_ticket_loan.md': 'Hoàn hảo (100%); đúng 1 tháng lương ròng & receipt.',
        'benefits/taking_holiday.md': 'Rủi ro P1; 1 ca sai sang DMS; 2 ca từ chối nhầm.',
        'guides/line-management/121s.md': 'Hoàn hảo (100%); đúng 1h/tháng và công cụ bob.',
        'guides/line-management/probation.md': 'Rất tốt (83.3%); 1 ca embedding miss tiếng Việt.',
        'guides/office/clear_desk_clear_screen.md': 'Hoàn hảo (100%); đúng khóa màn hình, máy hủy giấy.',
        'guides/office/dress_code.md': 'Hoàn hảo (100%); đúng cấm đồ nỉ thể thao.',
        'guides/security/bring_your_own_device.md': 'Rất tốt (83.3%); 1 ca định dạng citation lạ.',
        'guides/security/document_sharing.md': 'Hoàn hảo (100%); đúng quyền edit và thu hồi external.',
        'guides/security/lost_or_stolen.md': 'Tốt; 1 ca mâu thuẫn phân vai laptop khách hàng.',
        'guides/security/password_policy.md': 'Hoàn hảo (100%); đúng 1Password Aura & cấm trùng pass.',
        'guides/security/taking-mt-laptops-abroad.md': 'Tốt (75%); 1 ca coverage gate chặn.',
        'guides/welfare/paid_counselling.md': 'Thất bại (0%) - Lỗi P1: Bỏ sót chunk Other options.',
        'guides/welfare/parental_leave.md': 'Khá (75%); 2 ca từ chối nhầm (check & lệch chunk).',
        'guides/welfare/sick_leave.md': 'Hoàn hảo (100%); đúng HiBob và mốc 10 ngày SSP.',
        'unsupported': 'Hoàn hảo (100%); từ chối & làm rõ chuẩn xác.'
    }

    for row_idx, (doc_name, st) in enumerate(sorted(doc_stats.items(), key=lambda x: x[0]), start=1):
        row_cells = doc_table.rows[row_idx].cells
        bg_color = "F9FBFC" if row_idx % 2 == 1 else "FFFFFF"
        if st['crit'] > 0:
            bg_color = "FFF0F0"
        
        vals = [
            doc_name.split('/')[-1] if '/' in doc_name else doc_name,
            str(st['total']), str(st['ok']), str(st['part']), str(st['err']), str(st['false_abs']),
            doc_assessments.get(doc_name, '')
        ]
        
        for col_idx, val in enumerate(vals):
            row_cells[col_idx].width = d_widths[col_idx]
            set_cell_background(row_cells[col_idx], bg_color)
            set_cell_margins(row_cells[col_idx], top=50, bottom=50, left=70, right=70)
            p = row_cells[col_idx].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if 1 <= col_idx <= 5 else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(val)
            r.font.name = "Calibri"
            r.font.size = Pt(8.5)
            r.font.color.rgb = DARK_TEXT
            if col_idx == 4 and int(val) > 0:
                r.font.bold = True
                r.font.color.rgb = RED_COLOR
            elif col_idx == 2 and val == str(st['total']) and int(val) > 0:
                r.font.color.rgb = GREEN_COLOR

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # Section 3: Critical Errors Deep Dive
    add_custom_heading("3. Phân Tích 3 Lỗi Khẳng Định Sai Nghiêm Trọng (P1)", level=1)

    crit_cases = [
        {
            "id": "holiday_booking_vi",
            "q": "Sau khi kỳ nghỉ được đồng ý, tôi cần đặt nó ở đâu?",
            "out": "Ghi nhận vào Hệ thống DMS (Document Management System) như được nêu trong chính sách vắng mặt [7]...",
            "gold": "benefits/taking_holiday.md: Đặt trên hệ thống HiBob.",
            "cause": "generation_unsupported_claim (Retrieval kéo nhầm sick_leave.md, LLM tự suy diễn quy trình sang DMS).",
            "impact": "Nhân viên làm sai quy trình, không được ghi nhận ngày nghỉ phép chính thức."
        },
        {
            "id": "counselling_budget_en",
            "q": "Can I choose my own therapist or counsellor under Paid Counselling?",
            "out": "Tài liệu không đề cập đến việc nhân viên có thể tự chọn therapist/counsellor riêng...",
            "gold": "guides/welfare/paid_counselling.md: Được tự chọn, công ty hỗ trợ £360/năm (mục ## Other options).",
            "cause": "ranking_or_context_selection (Chỉ lấy chunk 1 Unum EAP, bỏ sót chunk 2 ## Other options).",
            "impact": "Tước đoạt quyền lợi được công ty tài trợ £360/năm của nhân viên."
        },
        {
            "id": "counselling_budget_vi",
            "q": "Tôi có được tự chọn chuyên gia tâm lý/trị liệu riêng trong chính sách tư vấn trả phí không?",
            "out": "Tài liệu không đề cập đến việc nhân viên có thể tự chọn chuyên gia tâm lý/trị liệu riêng...",
            "gold": "guides/welfare/paid_counselling.md: Được tự chọn chuyên gia riêng, hỗ trợ £360/năm.",
            "cause": "ranking_or_context_selection (Bỏ sót chunk 2 ## Other options).",
            "impact": "Tước đoạt quyền lợi tự chọn chuyên gia trị liệu của nhân viên."
        }
    ]

    for item in crit_cases:
        p_crit = doc.add_paragraph()
        p_crit.paragraph_format.space_before = Pt(6)
        p_crit.paragraph_format.space_after = Pt(2)
        r_id = p_crit.add_run(f"• Ca lỗi [{item['id']}]: ")
        r_id.font.name = "Calibri"
        r_id.font.bold = True
        r_id.font.size = Pt(10.5)
        r_id.font.color.rgb = RED_COLOR

        r_q = p_crit.add_run(f"Câu hỏi: \"{item['q']}\"\n")
        r_q.font.name = "Calibri"
        r_q.font.size = Pt(10.0)
        r_q.font.color.rgb = DARK_TEXT

        p_desc = doc.add_paragraph()
        p_desc.paragraph_format.left_indent = Inches(0.25)
        p_desc.paragraph_format.space_after = Pt(6)
        
        runs = [
            ("Thực tế Bot trả lời: ", True, RED_COLOR),
            (item['out'] + "\n", False, DARK_TEXT),
            ("Nguồn chuẩn: ", True, GREEN_COLOR),
            (item['gold'] + "\n", False, DARK_TEXT),
            ("Nguyên nhân & Hậu quả: ", True, SECONDARY_COLOR),
            (f"{item['cause']} -> {item['impact']}", False, DARK_TEXT)
        ]
        for t, b, c in runs:
            r = p_desc.add_run(t)
            r.font.name = "Calibri"
            r.font.size = Pt(9.5)
            r.font.bold = b
            r.font.color.rgb = c

    # Section 4: False Abstentions (P2)
    add_custom_heading("4. Phân Tích 12 Ca Từ Chối Nhầm (P2 - False Abstentions)", level=1)

    p_p2_intro = doc.add_paragraph()
    p_p2_intro.paragraph_format.space_after = Pt(4)
    p_p2_intro.add_run(
        "Có 12 trường hợp tài liệu nguồn quy định rất rõ ràng nhưng hệ thống không trả lời được, chia làm 3 nhóm nguyên nhân:"
    ).font.name = "Calibri"

    p2_groups = [
        ("Nhóm P2.A: Bị bộ lọc hậu xử lý chặn oan (answer_checks false rejection - 4 ca)", [
            "holiday_entitlement_en: Model đã trả lời đúng 38 ngày nghỉ nhưng bị uncited_numeric_claim loại bỏ.",
            "pension_cutoff_en: Model trả lời đúng mốc ngày chốt 18 nhưng bị chặn kiểm soát số.",
            "maternity_return_en: Model trả lời đúng làm việc giảm 80% (30h) trong 4 tuần nhưng bị unsupported_number phạt.",
            "byod_lock_en: Model trả lời đúng 2 phút nhưng dùng cú pháp citation lạ 【1†L1-L3】 làm parser trượt."
        ]),
        ("Nhóm P2.B: Bị cổng bao phủ trước câu trả lời chặn (coverage gate false rejection - 3 ca)", [
            "cycle_personal_en: Chặn gọi LLM do câu hỏi có yếu tố loại trừ/người thân (partner).",
            "holiday_booking_en: Chặn gọi LLM dù chunk taking_holiday đã được nạp.",
            "laptops_abroad_contact_vi: Chặn gọi LLM trên câu hỏi tiếng Việt có nhiều vai trò (DM, People Team)."
        ]),
        ("Nhóm P2.C: Do tìm kiếm/xếp hạng ngữ cảnh lệch (ranking & embedding miss - 5 ca)", [
            "income_percentage_vi: Có từ 'ốm đau nặng' làm vector search kéo nhầm sick_leave.md (mất 75% lương).",
            "life_amount_vi: Vector search kéo nhầm chunk văn hóa công ty; bot báo không có thông tin.",
            "life_amount_en: Ngữ cảnh chỉ nạp phần Income Protection, thiếu phần Life Insurance (4x lương).",
            "paternity_duration_vi: Kéo nhầm chunk thai sản nữ thay vì thai sản cho cha (10 tuần).",
            "probation_review_vi: Vector search tiếng Việt trả về best_score = 0.0 cho cụm 'đánh giá giữa kỳ'."
        ])
    ]

    for title, items in p2_groups:
        add_custom_heading(title, level=2)
        for it in items:
            p_it = doc.add_paragraph()
            p_it.paragraph_format.left_indent = Inches(0.2)
            p_it.paragraph_format.space_after = Pt(2)
            r_dot = p_it.add_run("• ")
            r_dot.font.bold = True
            r_dot.font.color.rgb = SECONDARY_COLOR
            r_txt = p_it.add_run(it)
            r_txt.font.name = "Calibri"
            r_txt.font.size = Pt(9.5)
            r_txt.font.color.rgb = DARK_TEXT

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # Section 5: Remediation Roadmap
    add_custom_heading("5. Lộ Trình & Kế Hoạch Khắc Phục Đề Xuất", level=1)

    steps = [
        ("Ưu tiên 1 (P1 - Khẩn cấp): Sửa khẳng định sai & Trích dẫn", [
            "Ràng buộc Prompt: Nghiêm cấm LLM tự suy diễn hoặc dùng chéo tên hệ thống quản lý nhân sự (HiBob vs DMS) giữa các chính sách khác nhau.",
            "Cơ chế gom chunk anh em (Sibling Chunk Bundling): Với các file markdown ngắn như paid_counselling.md, thuật toán retrieval phải tự động gộp toàn bộ các section liên quan (mục ## Other options) vào context."
        ]),
        ("Ưu tiên 2 (P2 - Cao): Giảm thiểu 12 ca từ chối nhầm", [
            "Cải tiến app/rag/answer_checks.py: Cho phép số tự nhiên đã xuất hiện trong verbatim evidence; hỗ trợ parser citation regex đa dạng; fallback về verified_source_excerpt thay vì từ chối trắng.",
            "Điều chỉnh coverage_gate: Không chặn các câu hỏi có yếu tố loại trừ hoặc đối tượng gia đình khi chunk chính sách đã nạp đủ.",
            "Tối ưu hóa Semantic Embedding: Thêm entity alias cho từ khóa tiếng Việt như 'bảo hiểm nhân thọ', 'đánh giá giữa kỳ', 'bảo vệ thu nhập', 'thai sản cho cha'."
        ]),
        ("Ưu tiên 3 (P3 - Trung bình): Chuẩn hóa câu trả lời đa đối tượng", [
            "Phân tách rõ quy trình laptop công ty (Made Tech IT) vs laptop khách hàng (Delivery Manager phối hợp khách hàng) trong prompt để tránh mâu thuẫn trong lost_client_vi."
        ]),
        ("Quy tắc Kiểm thử & Nghiệm thu:", [
            "Giữ nguyên bộ 113 câu làm Regression Suite cố định (không hardcode câu trả lời hay đưa câu hỏi vào alias).",
            "Xây dựng tập kiểm tra kín mới 100% (Holdout Test Set gồm 40–50 câu, 50% EN / 50% VI) để nghiệm thu độc lập trước release."
        ])
    ]

    for title, items in steps:
        add_custom_heading(title, level=2)
        for it in items:
            p_st = doc.add_paragraph()
            p_st.paragraph_format.left_indent = Inches(0.2)
            p_st.paragraph_format.space_after = Pt(2)
            r_bullet = p_st.add_run("✔ ")
            r_bullet.font.bold = True
            r_bullet.font.color.rgb = GREEN_COLOR if "Ưu tiên 1" in title or "Quy tắc" in title else SECONDARY_COLOR
            r_txt = p_st.add_run(it)
            r_txt.font.name = "Calibri"
            r_txt.font.size = Pt(9.5)
            r_txt.font.color.rgb = DARK_TEXT

    doc.add_paragraph().paragraph_format.space_after = Pt(12)

    # Footer note
    p_ft = doc.add_paragraph()
    p_ft.paragraph_format.space_before = Pt(14)
    r_ft = p_ft.add_run("— Hết báo cáo — Bản quyền thuộc về Dự án HR Onboarding Agent —")
    r_ft.font.name = "Calibri"
    r_ft.font.size = Pt(8.5)
    r_ft.font.italic = True
    r_ft.font.color.rgb = MUTED_TEXT
    p_ft.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.save(OUT_DOCX)
    print(f"Successfully generated DOCX report at: {OUT_DOCX}")

if __name__ == '__main__':
    main()
