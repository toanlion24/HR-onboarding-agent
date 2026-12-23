"""Dựng báo cáo khoa học so sánh RAG thuần và GraphRAG.

Mọi số liệu chính được đọc từ artifact trong data/rag_comparison và kiểm tra lại
bằng assert; không chạy lại thí nghiệm. Chạy:
    python reports/rag_vs_graphrag_20261216/_build/make_figures.py
    python reports/rag_vs_graphrag_20261216/_build/build_report.py
Bản PDF được xuất bằng LibreOffice (soffice) nếu có.
"""
from pathlib import Path
from math import comb, sqrt
import json
import shutil
import subprocess

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[3]
BUILD = Path(__file__).resolve().parent
OUT = BUILD.parent
RUN = ROOT / 'data/rag_comparison'
FIG = BUILD / 'figures'
H113 = 'retrieval_113_calibrated_20261215'
N24 = 'new_24_answers_paced_20261215'

# ---------------------------------------------------------------- số liệu
history = json.loads((RUN / H113 / 'summary.json').read_text(encoding='utf-8'))
new = json.loads((RUN / N24 / 'summary.json').read_text(encoding='utf-8'))
held = json.loads((RUN / H113 / 'summary_historical_83_excluding_development.json').read_text(encoding='utf-8'))
for name, count in [(H113, 339), (N24, 48)]:
    status = json.loads((RUN / name / 'status.json').read_text(encoding='utf-8'))
    assert status['valid'] and status['records'] == status['expected'] == count


def load_hits(run):
    out = {}
    for line in open(RUN / run / 'records.jsonl', encoding='utf-8'):
        x = json.loads(line)
        if x['kind'] == 'unsupported':
            continue
        out.setdefault(x['mode'], {})[x['id']] = (x['language'], bool(x['metrics']['exact_evidence_hit']))
    return out


def wilson(x, n, z=1.96):
    p = x / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def mcnemar_exact(b, c):
    n, k = b + c, min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def paired(h, a, b):
    ids = h[a].keys()
    only_a = sum(h[a][i][1] and not h[b][i][1] for i in ids)
    only_b = sum(h[b][i][1] and not h[a][i][1] for i in ids)
    both = sum(h[a][i][1] and h[b][i][1] for i in ids)
    neither = sum(not h[a][i][1] and not h[b][i][1] for i in ids)
    return both, only_a, only_b, neither, mcnemar_exact(only_a, only_b)


def count(h, mode, lang=None):
    vals = [v for (l, v) in h[mode].values() if lang is None or l == lang]
    return sum(vals), len(vals)


def vn(x, d=2):
    """Định dạng số kiểu Việt Nam: dấu phẩy thập phân."""
    return f'{x:,.{d}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def pct(x, n, d=2):
    return vn(100 * x / n, d) + '%'


def ci(x, n):
    a, b = wilson(x, n)
    return f'[{vn(100 * a, 1)}; {vn(100 * b, 1)}]'


def pval(p):
    return '< 0,001' if p < 0.001 else vn(p, 3)


h113 = load_hits(H113)
h24 = load_hits(N24)
hit = {m: count(h113, m) for m in h113}
assert hit['rag'] == (92, 98) and hit['graphrag'] == (87, 98) and hit['graph_no_bfs'] == (81, 98)
assert round(history['rag']['all']['exact_evidence_recall'] * 100, 2) == 93.88
assert round(history['graphrag']['all']['exact_evidence_recall'] * 100, 2) == 88.78
P_RG = paired(h113, 'rag', 'graphrag')
P_BFS = paired(h113, 'graphrag', 'graph_no_bfs')
P_RN = paired(h113, 'rag', 'graph_no_bfs')
P_24 = paired(h24, 'rag', 'graphrag')
assert P_RG[:4] == (83, 9, 4, 2) and P_BFS[1:3] == (9, 3)
lang = {(m, l): count(h113, m, l) for m in h113 for l in ('en', 'vi')}
hit24 = {m: count(h24, m) for m in h24}
assert hit24['rag'] == (9, 16) and hit24['graphrag'] == (3, 16)
bfs_gain = {l: lang[('graphrag', l)][0] - lang[('graph_no_bfs', l)][0] for l in ('en', 'vi')}

# ---------------------------------------------------------------- văn bản
doc = Document()
sec = doc.sections[0]
sec.page_width = Inches(8.27); sec.page_height = Inches(11.69)  # A4
sec.top_margin = sec.bottom_margin = Inches(1)
sec.left_margin = Inches(1.18); sec.right_margin = Inches(0.9)
sec.header_distance = sec.footer_distance = Inches(.45)
sec.different_first_page_header_footer = True
TEXT_W = 8.27 - 1.18 - 0.9

for name in ['Normal', 'Title', 'Subtitle', 'Heading 1', 'Heading 2', 'Heading 3', 'Caption', 'Header',
             'Footer', 'List Bullet', 'List Number']:
    style = doc.styles[name]
    style.font.name = 'Times New Roman'; style.font.color.rgb = RGBColor(0, 0, 0)
    rpr = style.element.get_or_add_rPr()
    rpr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
    for theme in ('asciiTheme', 'hAnsiTheme', 'eastAsiaTheme', 'cstheme'):
        rpr.rFonts.attrib.pop(qn('w:' + theme), None)
    style.paragraph_format.space_after = Pt(6)
    style.paragraph_format.line_spacing = 1.2
doc.styles['Normal'].font.size = Pt(12)
doc.styles['Normal'].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
for name, size in [('Title', 18), ('Heading 1', 14), ('Heading 2', 12.5), ('Heading 3', 12)]:
    doc.styles[name].font.size = Pt(size); doc.styles[name].font.bold = True
    doc.styles[name].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
doc.styles['Heading 3'].font.italic = True
doc.styles['Heading 1'].paragraph_format.space_before = Pt(12)
doc.styles['Heading 2'].paragraph_format.space_before = Pt(8)
doc.styles['Title'].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
doc.styles['Subtitle'].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
    border.set(qn('w:val'), 'nil')
for name in ('Header', 'Footer'):
    doc.styles[name].font.size = Pt(9)
doc.styles['Caption'].font.size = Pt(10)
doc.styles['Caption'].font.italic = True
doc.styles['Caption'].font.bold = False
doc.styles['Caption'].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER


def field(par, instr):
    f = OxmlElement('w:fldSimple'); f.set(qn('w:instr'), instr)
    r = OxmlElement('w:r'); t = OxmlElement('w:t'); t.text = '1'; r.append(t); f.append(r)
    par._p.append(f)


head = sec.header.paragraphs[0]
head.text = 'So sánh RAG thuần và GraphRAG cho trợ lý hội nhập nhân sự'
head.alignment = WD_ALIGN_PARAGRAPH.RIGHT
foot = sec.footer.paragraphs[0]; foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
foot.add_run('Trang '); field(foot, 'PAGE'); foot.add_run(' / '); field(foot, 'NUMPAGES')
upd = OxmlElement('w:updateFields'); upd.set(qn('w:val'), 'true'); doc.settings.element.append(upd)
doc.core_properties.title = 'So sánh RAG thuần và GraphRAG trong truy xuất bằng chứng cho trợ lý hội nhập nhân sự'
doc.core_properties.subject = 'Báo cáo khoa học — đánh giá truy xuất bằng chứng'
doc.core_properties.author = 'Nguyễn Đức Mạnh; Mai Thanh Toàn'
doc.core_properties.keywords = 'RAG; GraphRAG; BFS; truy xuất bằng chứng; embedding đa ngữ; HR onboarding'


def p(text='', style=None, bold_prefix=None):
    x = doc.add_paragraph(style=style)
    if bold_prefix:
        x.add_run(bold_prefix).bold = True
    x.add_run(text)
    x.paragraph_format.widow_control = True
    return x


def h(text, level=1):
    return doc.add_heading(text, level)


def caption(text):
    x = p(text, 'Caption'); return x


def figure(path, width, text):
    x = doc.add_paragraph(); x.alignment = WD_ALIGN_PARAGRAPH.CENTER
    x.paragraph_format.keep_with_next = True
    x.add_run().add_picture(str(path), width=Inches(width))
    caption(text)


def table(headers, rows, widths, title=None, note=None):
    if title:
        t = p(title, 'Caption'); t.paragraph_format.keep_with_next = True
        t.runs[0].italic = False; t.runs[0].bold = True
    scale = TEXT_W / sum(widths) if sum(widths) > TEXT_W else 1
    widths = [w * scale for w in widths]
    t = doc.add_table(rows=1, cols=len(headers)); t.autofit = False
    t.alignment = 1
    for i, w in enumerate(widths):
        t.columns[i].width = Inches(w)
    for i, s in enumerate(headers):
        t.rows[0].cells[i].text = s
    t.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
    for row in rows:
        for cell, text in zip(t.add_row().cells, row):
            cell.text = str(text)
    for ridx, row in enumerate(t.rows):
        row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        for idx, c in enumerate(row.cells):
            c.width = Inches(widths[idx]); pr = c._tc.get_or_add_tcPr()
            borders = OxmlElement('w:tcBorders')
            for edge in ('top', 'left', 'bottom', 'right'):
                b = OxmlElement('w:' + edge); b.set(qn('w:val'), 'single'); b.set(qn('w:sz'), '4')
                b.set(qn('w:color'), 'A6A6A6'); borders.append(b)
            pr.append(borders)
            if ridx == 0:
                shade = OxmlElement('w:shd'); shade.set(qn('w:fill'), 'E9EEF2'); pr.append(shade)
            for para in c.paragraphs:
                para.alignment = WD_ALIGN_PARAGRAPH.LEFT
                para.paragraph_format.space_after = Pt(2); para.paragraph_format.line_spacing = 1.05
                if ridx < len(t.rows) - 1:
                    para.paragraph_format.keep_with_next = True
                for run in para.runs:
                    run.font.name = 'Times New Roman'; run.font.size = Pt(10.5)
                    if ridx == 0:
                        run.bold = True
    if note:
        n = p(note, 'Caption'); n.alignment = WD_ALIGN_PARAGRAPH.LEFT
    else:
        p('').paragraph_format.space_after = Pt(0)
    return t


def bullets(items, style='List Bullet'):
    for it in items:
        if isinstance(it, tuple):
            p(it[1], style, bold_prefix=it[0])
        else:
            p(it, style)


def page():
    doc.add_page_break()


# ================================================================ BÌA
for _ in range(3):
    p('')
x = p('BÁO CÁO KHOA HỌC', 'Subtitle'); x.runs[0].bold = True
p('')
p('SO SÁNH RAG THUẦN VÀ GRAPHRAG TRONG TRUY XUẤT BẰNG CHỨNG CHO TRỢ LÝ HỘI NHẬP NHÂN SỰ SONG NGỮ ANH – VIỆT', 'Title')
p('')
p('Comparing plain RAG and GraphRAG for evidence retrieval in a bilingual English–Vietnamese HR onboarding assistant',
  'Subtitle').runs[0].italic = True
for _ in range(4):
    p('')
for label, names in [('Người thực hiện:', ['Nguyễn Đức Mạnh', 'Mai Thanh Toàn']),
                     ('Giảng viên hướng dẫn:', ['TS. Nguyễn Đình Quý'])]:
    x = p(label); x.alignment = WD_ALIGN_PARAGRAPH.CENTER
    x.runs[0].bold = True; x.paragraph_format.space_after = Pt(2)
    for name in names:
        x = p(name); x.alignment = WD_ALIGN_PARAGRAPH.CENTER; x.paragraph_format.space_after = Pt(2)
    p('')
for _ in range(4):
    p('')
x = p('Dữ liệu thực nghiệm: 15/12/2026 · Bản đầu: 16/12/2026 · Bản hoàn thiện: 23/12/2026')
x.alignment = WD_ALIGN_PARAGRAPH.CENTER
page()

# ================================================================ TÓM TẮT
h('Tóm tắt')
p(f'Các trợ lý hỏi đáp chính sách nhân sự cần trích dẫn đúng đoạn văn bản gốc, vì một câu trả lời thiếu điều kiện '
  f'hoặc ngoại lệ có thể dẫn nhân viên mới đến quyết định sai. Báo cáo này so sánh hai kiến trúc truy xuất trong '
  f'cùng một hệ thống HR Onboarding Agent: RAG thuần, truy xuất trực tiếp các đoạn văn bằng embedding, và GraphRAG, '
  f'tìm entity/fact trên đồ thị tri thức Neo4j rồi mở rộng bằng duyệt theo chiều rộng (BFS). Cả hai nhánh dùng chung '
  f'173 tài liệu chính sách tiếng Anh, cùng model embedding đa ngữ multilingual-e5-base và cùng trần context '
  f'16.000 ký tự. Trên 98 câu có đáp án của bộ 113 câu hỏi song ngữ, RAG thuần đưa đủ bằng chứng gold vào context '
  f'ở {hit["rag"][0]} câu ({pct(*hit["rag"])}), GraphRAG có BFS ở {hit["graphrag"][0]} câu ({pct(*hit["graphrag"])}) '
  f'và GraphRAG tắt BFS ở {hit["graph_no_bfs"][0]} câu ({pct(*hit["graph_no_bfs"])}). Chênh lệch giữa RAG thuần và '
  f'GraphRAG + BFS không có ý nghĩa thống kê theo kiểm định McNemar chính xác (p = {pval(P_RG[4])}); GraphRAG có '
  f'Source MRR cao hơn (0,9388 so với 0,8624). BFS đóng góp chủ yếu ở câu hỏi tiếng Việt (+{bfs_gain["vi"]} câu). '
  f'Trên 24 câu hỏi mới soạn, cả hai nhánh giảm mạnh, nhất là với câu cần hai nguồn. Phân tích nguyên nhân cho thấy '
  f'chênh lệch gắn với ngưỡng cosine chưa hiệu chỉnh đồng đều và việc nhiều fact chỉ bao phủ ít đoạn nguồn, hơn là '
  f'một ưu thế kiến trúc tổng quát.')
p('RAG; GraphRAG; đồ thị tri thức; BFS; truy xuất bằng chứng; embedding đa ngữ; trợ lý nhân sự.',
  bold_prefix='Từ khóa: ')
h('Abstract')
p(f'HR policy assistants must ground answers in the exact source passages. We compare two retrieval architectures '
  f'inside one HR onboarding assistant: plain dense-passage RAG and a GraphRAG pipeline that retrieves entities and '
  f'facts from a Neo4j knowledge graph and expands them by breadth-first search (BFS). Both share a corpus of 173 '
  f'English policy documents, the multilingual-e5-base encoder and a 16,000-character context ceiling. On 98 '
  f'answerable questions from a 113-question English/Vietnamese benchmark, exact gold-evidence recall is '
  f'{vn(100 * hit["rag"][0] / 98, 2).replace(",", ".")}% for plain RAG, '
  f'{vn(100 * hit["graphrag"][0] / 98, 2).replace(",", ".")}% for GraphRAG with BFS and '
  f'{vn(100 * hit["graph_no_bfs"][0] / 98, 2).replace(",", ".")}% without BFS. The RAG–GraphRAG difference is not '
  f'statistically significant (exact McNemar p = {P_RG[4]:.3f}), while GraphRAG ranks gold sources higher '
  f'(MRR 0.939 vs 0.862). BFS mainly helps Vietnamese questions. On 24 newly written questions both systems degrade, '
  f'especially on two-source questions. The gap is traced to unequal threshold calibration and to fact-level '
  f'selection covering few distinct passages rather than to an inherent architectural advantage.')
p('retrieval-augmented generation; GraphRAG; knowledge graph; BFS; evidence retrieval; multilingual embeddings.',
  bold_prefix='Keywords: ')
page()

# ================================================================ 1. GIỚI THIỆU
h('1. Giới thiệu')
h('1.1. Bối cảnh và động lực', 2)
p('Nhân viên mới thường phải đọc nhiều tài liệu chính sách rời rạc: nghỉ phép, phúc lợi, thiết bị, chi phí, quy trình '
  'thử việc. Mô hình ngôn ngữ lớn (LLM) có thể trả lời tự nhiên nhưng dễ "bịa" khi không có tài liệu nội bộ. '
  'Kỹ thuật sinh văn bản tăng cường truy xuất (Retrieval-Augmented Generation, RAG) khắc phục điều này bằng cách đưa '
  'các đoạn tài liệu liên quan vào prompt [1], [2]. Trong miền nhân sự, chất lượng câu trả lời phụ thuộc trước hết '
  'vào việc context có chứa đúng đoạn quy định, gồm cả điều kiện và ngoại lệ, hay không.')
p('GraphRAG bổ sung đồ thị tri thức: tài liệu được tách thành entity, fact và quan hệ để có thể đi theo liên kết '
  'giữa các khái niệm [5], [6], [9]. Kỳ vọng phổ biến là đồ thị giúp câu hỏi cần ghép nhiều nguồn. Tuy nhiên việc xây '
  'và duy trì đồ thị tốn chi phí, và lợi ích thực tế so với một baseline RAG được hiệu chỉnh tốt cần được đo trên '
  'dữ liệu của chính hệ thống. Dự án HR Onboarding Agent ban đầu dùng GraphRAG; nghiên cứu này bổ sung một nhánh RAG '
  'thuần độc lập để đối chứng.')
h('1.2. Câu hỏi nghiên cứu', 2)
bullets([
    ('RQ1. ', 'Với cùng corpus, model embedding và trần context, RAG thuần và GraphRAG khác nhau thế nào về khả năng '
              'đưa đủ bằng chứng gold vào context và về thứ hạng của nguồn đúng?'),
    ('RQ2. ', 'Bước mở rộng đồ thị BFS đóng góp bao nhiêu vào GraphRAG, và có đánh đổi gì?'),
    ('RQ3. ', 'Kết quả có giữ được trên câu hỏi mới, câu hỏi tiếng Việt và câu cần hai nguồn không; nguyên nhân nào '
              'giải thích chênh lệch?'),
])
h('1.3. Đóng góp', 2)
bullets([
    'Một baseline RAG thuần độc lập với Neo4j, có index bất biến, checksum và kiểm tra tính nhất quán với corpus của '
    'nhánh graph, cho phép so sánh cùng điều kiện.',
    'Một quy trình benchmark có warm-up, đảo thứ tự chạy theo seed, lưu fingerprint cấu hình/dữ liệu và kiểm tra dữ '
    'liệu không đổi sau chạy; 339/339 và 48/48 record hợp lệ.',
    'Thực nghiệm cắt bỏ (ablation) BFS, phân tích theo ngôn ngữ, kiểm định McNemar theo cặp câu và khoảng tin cậy '
    'Wilson cho mọi tỷ lệ chính.',
    'Phân tích nguyên nhân ở mức từng câu và danh sách giới hạn cần kiểm soát trong các thí nghiệm tiếp theo.',
])
h('1.4. Cấu trúc báo cáo', 2)
p('Mục 2 trình bày cơ sở lý thuyết và các nghiên cứu liên quan. Mục 3 mô tả kiến trúc, chỉ số và phương pháp thống '
  'kê. Mục 4 nêu thiết lập thực nghiệm. Mục 5 trình bày kết quả, Mục 6 thảo luận nguyên nhân, Mục 7 nêu các mối đe '
  'dọa tính hợp lệ và Mục 8 kết luận. Phụ lục liệt kê artifact để đối chiếu.')

# ================================================================ 2. CƠ SỞ LÝ THUYẾT
h('2. Cơ sở lý thuyết và nghiên cứu liên quan')
h('2.1. Sinh văn bản tăng cường truy xuất', 2)
p('Lewis và cộng sự [1] đề xuất RAG: một bộ truy xuất dày đặc chọn các đoạn văn từ kho tài liệu, sau đó bộ sinh '
  'điều kiện hóa câu trả lời trên các đoạn này. Khảo sát của Gao và cộng sự [2] phân loại các biến thể thành RAG '
  'cơ bản, RAG nâng cao (tiền/hậu xử lý truy vấn, xếp hạng lại) và RAG mô-đun. Nhánh RAG thuần trong nghiên cứu này '
  'thuộc nhóm cơ bản: chia đoạn, mã hóa vector, tìm theo cosine và đóng gói context có citation.')
h('2.2. Truy xuất dày đặc và embedding đa ngữ', 2)
p('Dense Passage Retrieval [3] cho thấy biểu diễn vector học từ dữ liệu có thể vượt BM25 trong hỏi đáp miền mở. '
  'Họ model E5 [4] được huấn luyện tương phản trên dữ liệu cặp quy mô lớn; phiên bản đa ngữ [12] cho phép truy vấn '
  'tiếng Việt khớp với tài liệu tiếng Anh trong cùng không gian vector. Đây là điều kiện quan trọng vì corpus của '
  'dự án là tiếng Anh trong khi một nửa câu hỏi là tiếng Việt. Ngưỡng cosine không phải xác suất đúng và phụ thuộc '
  'vào loại văn bản được mã hóa (đoạn dài hay fact ngắn), nên cần hiệu chỉnh riêng cho từng biểu diễn.')
h('2.3. GraphRAG và đồ thị tri thức', 2)
p('Pan và cộng sự [6] tổng hợp các hướng kết hợp LLM với đồ thị tri thức. Edge và cộng sự [5] đề xuất GraphRAG dùng '
  'LLM trích entity/quan hệ, gom cộng đồng và tóm tắt để trả lời câu hỏi mang tính tổng quát trên toàn corpus. '
  'HippoRAG [7] dùng đồ thị và Personalized PageRank để hỗ trợ truy xuất nhiều bước; LightRAG [8] kết hợp truy xuất '
  'mức thấp (entity) và mức cao (chủ đề). Khảo sát của Peng và cộng sự [9] phân chia GraphRAG thành các giai đoạn '
  'lập chỉ mục đồ thị, truy xuất có hướng dẫn bởi đồ thị và sinh có tăng cường đồ thị. GraphRAG của dự án thuộc nhóm '
  'truy xuất cục bộ: chọn entity/fact hạt giống bằng embedding rồi mở rộng bằng BFS có giới hạn độ sâu và ngân sách.')
h('2.4. Đánh giá hệ thống RAG', 2)
p('Đánh giá RAG thường tách thành chất lượng truy xuất và chất lượng sinh. RAGAS [10] đề xuất các chỉ số như '
  'faithfulness và context recall dựa trên LLM làm giám khảo. Mean Reciprocal Rank (MRR) [11] là chỉ số kinh điển '
  'cho thứ hạng của kết quả đúng đầu tiên. Bộ HotpotQA [13] phổ biến khái niệm câu hỏi nhiều bước cần ghép bằng '
  'chứng từ hai tài liệu; bộ câu hỏi hai nguồn trong nghiên cứu này theo tinh thần đó nhưng ở miền chính sách nhân '
  'sự. Nghiên cứu dùng chỉ số dựa trên đoạn gold được gán sẵn thay vì LLM giám khảo để kết quả có thể kiểm tra lại '
  'một cách xác định.')
h('2.5. Khoảng trống', 2)
p('Phần lớn đánh giá GraphRAG công bố dùng benchmark tiếng Anh miền mở hoặc câu hỏi tổng quát trên corpus lớn. '
  'Còn ít bằng chứng cho bài toán hỏi đáp chính sách doanh nghiệp quy mô nhỏ, song ngữ, nơi một baseline RAG đơn '
  'giản có thể đã đủ. Nghiên cứu này cung cấp một phép so sánh có kiểm soát cho trường hợp đó.')

# ================================================================ 3. PHƯƠNG PHÁP
h('3. Phương pháp')
h('3.1. Kiến trúc tổng thể', 2)
p('Hình 1 mô tả hai nhánh truy xuất. Cả hai nhận cùng câu hỏi, dùng cùng model embedding và trả về context dạng '
  'đoạn văn nguồn kèm citation, nhờ đó bộ sinh câu trả lời và cách chấm điểm là như nhau. Chế độ "Graph tắt BFS" '
  'giữ toàn bộ nhánh graph nhưng bỏ bước mở rộng đồ thị, dùng để đo riêng đóng góp của BFS.')
figure(FIG / 'pipeline.png', 6.0, 'Hình 1. Hai nhánh truy xuất được so sánh trong nghiên cứu.')
table(['Thành phần', 'RAG thuần', 'GraphRAG'], [
    ('Đầu vào', 'Tài liệu gốc đã duyệt', 'Cùng tập tài liệu gốc đã duyệt'),
    ('Biểu diễn', 'Chunk và vector embedding', 'Entity, fact, chunk và quan hệ trong Neo4j'),
    ('Truy xuất', 'Cosine search trên chunk', 'Embedding tìm seed, BFS, xác thực bằng chứng, xếp hạng'),
    ('Đơn vị top-k', '8 chunk', '8 fact'),
    ('Context', 'Đoạn văn nguồn có citation', 'Đoạn nguồn liên kết với fact đã chọn'),
    ('Lưu trữ', 'Index NumPy và metadata riêng', 'Neo4j và semantic index'),
], [1.3, 2.3, 2.6], title='Bảng 1. So sánh thành phần của hai kiến trúc.')
h('3.2. Nhánh RAG thuần', 2)
p('Tài liệu được nạp bằng loader chung của dự án rồi chia cửa sổ tối đa 1.200 ký tự, chồng lấn 160 ký tự; đoạn '
  'vượt giới hạn token của encoder được chia tiếp theo tokenizer để không mất phần cuối. Index gồm 1.602 đoạn, '
  'vector 768 chiều. Khi truy vấn, hệ thống lấy tối đa 8 đoạn có cosine ≥ 0,78 và đóng gói đến 16.000 ký tự. Ngưỡng '
  '0,78 được chọn trên 30 câu development bằng quy tắc: ưu tiên recall gold, sau đó giảm context cho câu ngoài phạm '
  'vi, cuối cùng chọn ngưỡng cao hơn. Mỗi lượt truy xuất kiểm tra hash tài liệu, trạng thái duyệt và model/revision; '
  'index cũ hoặc lệch bị từ chối. [A6]')
h('3.3. Nhánh GraphRAG', 2)
p('Câu hỏi được mã hóa và so khớp với semantic index của entity/fact (tối đa 20 ứng viên, ngưỡng 0,80, biên mơ hồ '
  '0,03) để chọn tối đa 8 entity hạt giống. BFS mở rộng tối đa 2 bước nghiệp vụ, frontier tối đa 12 entity, tối đa '
  '20 ứng viên mỗi entity và 120 ứng viên tổng, tối đa 4 lần gọi adjacency. Điểm ứng viên bị phạt 5% cho mỗi bước '
  'sâu thêm. Fact ứng viên được xác thực với bằng chứng nguyên văn, xếp hạng và giữ 8 fact; context là các đoạn nguồn '
  'chứa các fact này. Benchmark gọi trực tiếp retrieval coordinator, không dùng planner chia yêu cầu và các bước sửa '
  'câu trả lời của bản production. [A1], [A6]')
h('3.4. Chỉ số đánh giá', 2)
p('Mỗi câu supported có một hoặc nhiều trích đoạn gold gắn với tài liệu nguồn. Gọi G(q) là tập trích đoạn gold và '
  'C(q) là context thực tế.')
bullets([
    ('Exact evidence recall: ', 'tỷ lệ câu supported mà mọi g ∈ G(q) đều xuất hiện trong C(q), đúng tài liệu nguồn. '
                                'Câu hai nguồn chỉ đạt khi có đủ bằng chứng của cả hai.'),
    ('Source hit: ', 'tỷ lệ câu mà context chứa đủ các tài liệu gold (không yêu cầu đúng đoạn).'),
    ('Source MRR: ', 'trung bình của 1/rank, với rank là vị trí đầu tiên của nguồn gold trong context [11].'),
    ('Unsupported context rate: ', 'tỷ lệ câu ngoài phạm vi vẫn nhận context; chỉ đo truy xuất, không đồng nghĩa '
                                   'với trả lời sai.'),
    ('Độ trễ: ', 'p50/p95 thời gian truy xuất (ms), không gồm thời gian sinh câu trả lời.'),
])
h('3.5. Phân tích thống kê', 2)
p('Khoảng tin cậy 95% của tỷ lệ được tính bằng phương pháp Wilson [15], phù hợp với mẫu nhỏ và tỷ lệ gần 0 hoặc 1. '
  'Vì hai hệ thống trả lời cùng một tập câu, so sánh dùng kiểm định McNemar chính xác [14] trên các cặp bất đồng: b '
  'là số câu chỉ hệ thống A đạt, c là số câu chỉ hệ thống B đạt; p hai phía = 2·P(X ≤ min(b, c)), X ~ Binomial(b + c, '
  '0,5). Ba phép so sánh trên bộ lịch sử được đối chiếu thêm với hiệu chỉnh Bonferroni (α = 0,05/3 ≈ 0,017). Cặp câu '
  'EN/VI cùng chủ đề có tương quan nên giá trị p cần được hiểu là chỉ báo, không phải bằng chứng tổng quát.')

# ================================================================ 4. THIẾT LẬP
h('4. Thiết lập thực nghiệm')
table(['Thông số', 'Cấu hình'], [
    ('Corpus', '173 tài liệu chính sách tiếng Anh đã duyệt (hướng dẫn, mô tả vai trò, phúc lợi, công ty); hash nội '
               'dung được đối chiếu giữa hai nhánh'),
    ('Embedding', 'intfloat/multilingual-e5-base, cùng revision ở cả hai nhánh'),
    ('Ngưỡng cosine', 'RAG: 0,78 (chọn trên development); Graph: 0,80 (cấu hình hiện có)'),
    ('Số kết quả', 'RAG: 8 chunk; Graph: 8 fact'),
    ('Trần context', '16.000 ký tự (trần chung, không phải lượng token bằng nhau)'),
    ('BFS', 'Độ sâu ≤ 2; seed ≤ 8; frontier ≤ 12; ứng viên ≤ 120; phạt độ sâu 0,05'),
    ('Sinh câu trả lời', 'gemini-3.5-flash-lite, cùng prompt, nhiệt độ 0,2, tối đa 1.024 token, tắt fallback'),
    ('Seed thứ tự chạy', '42'),
], [1.5, 4.7], title='Bảng 2. Cấu hình thực nghiệm.')
h('4.1. Tập câu hỏi', 2)
p('Bộ lịch sử gồm 113 câu (51 tiếng Anh, 62 tiếng Việt): 98 câu supported và 15 câu unsupported. Trong đó 30 câu '
  'development (26 supported) được dùng để chọn ngưỡng RAG; 83 câu còn lại (72 supported, 11 unsupported) được báo '
  'cáo riêng. Các câu này đã tồn tại trong quá trình phát triển hệ thống nên không phải tập kiểm định độc lập. [A1], '
  '[A2]')
p('Bộ mới gồm 24 câu: 12 tiếng Anh và 12 tiếng Việt; 8 câu một nguồn, 8 câu hai nguồn và 8 câu ngoài phạm vi. Bộ '
  'này được soạn trước khi xem kết quả benchmark và không dùng để chỉnh tham số, nhưng do người triển khai soạn nên '
  'cần người review độc lập xác nhận. [A3], [A4]')
h('4.2. Quy trình chạy', 2)
p('Runner warm-up model và truy vấn graph, đảo thứ tự các chế độ theo seed, đóng băng fixture, cấu hình và hash mã '
  'nguồn, kiểm tra graph và vector index cùng tập tài liệu đã duyệt và kiểm tra dữ liệu không đổi sau chạy. Lượt '
  'chính thức trên bộ lịch sử có 339 record (113 câu × 3 chế độ), không lỗi. Lượt 24 câu có sinh câu trả lời có 48 '
  'record (24 câu × 2 nhánh); do lượt đầu gặp lỗi quota 429, lượt chính thức chạy lại với khoảng nghỉ tối thiểu 6 '
  'giây giữa các lần gọi LLM. [A1], [A3]')

# ================================================================ 5. KẾT QUẢ
h('5. Kết quả')
h('5.1. Bộ câu hỏi lịch sử (RQ1, RQ2)', 2)
S = history
rows = []
for m, label in [('rag', 'RAG thuần'), ('graphrag', 'GraphRAG + BFS'), ('graph_no_bfs', 'Graph tắt BFS')]:
    x, n = hit[m]; a = S[m]['all']
    rows.append((label, f'{x}/{n}', pct(x, n), ci(x, n), vn(100 * a['source_hit_rate'], 2) + '%',
                 vn(a['source_mrr'], 4)))
table(['Chế độ', 'Gold hit', 'Recall', 'KTC 95%', 'Source hit', 'MRR'], rows, [1.55, .8, .85, 1.25, .95, .8],
      title='Bảng 3. Kết quả truy xuất trên 98 câu supported của bộ lịch sử.',
      note='KTC 95%: khoảng tin cậy Wilson của recall (%). Nguồn: [A1], summary.json và records.jsonl.')
p(f'RAG thuần đưa đủ đoạn gold vào context nhiều nhất, trong khi GraphRAG + BFS xếp nguồn gold lên đầu tốt hơn '
  f'(MRR 0,9388 so với 0,8624). Khoảng tin cậy của RAG thuần và GraphRAG + BFS chồng lấn đáng kể. Hình 2 tách kết '
  f'quả theo ngôn ngữ: với câu tiếng Anh, cả ba chế độ đều đạt trên 95%; khác biệt tập trung ở câu tiếng Việt, nơi '
  f'graph tắt BFS chỉ đạt {pct(*lang[("graph_no_bfs", "vi")], 1)}.')
figure(FIG / 'recall_by_language.png', 5.6,
       'Hình 2. Exact evidence recall theo ngôn ngữ câu hỏi; thanh lỗi là KTC Wilson 95%. Trục tung bắt đầu từ 50%.')
h('5.2. So sánh theo cặp câu', 2)
rows = []
for (a, b, la, lb), r in [(('rag', 'graphrag', 'RAG', 'GraphRAG+BFS'), P_RG),
                          (('graphrag', 'graph_no_bfs', 'GraphRAG+BFS', 'Graph tắt BFS'), P_BFS),
                          (('rag', 'graph_no_bfs', 'RAG', 'Graph tắt BFS'), P_RN)]:
    rows.append((f'{la} vs {lb}', r[0], r[1], r[2], r[3], pval(r[4])))
table(['Cặp A vs B', 'Cả hai đạt', 'Chỉ A', 'Chỉ B', 'Cả hai trượt', 'p (McNemar)'], rows,
      [2.1, .85, .7, .7, .95, 1.0], title='Bảng 4. Kiểm định McNemar chính xác trên 98 câu supported.')
p(f'RAG thuần thắng GraphRAG + BFS ở {P_RG[1]} câu và thua ở {P_RG[2]} câu (p = {pval(P_RG[4])}); với cỡ mẫu này, '
  f'chưa đủ bằng chứng để khẳng định một nhánh tốt hơn. BFS giúp {P_BFS[1]} câu từ thiếu thành đủ gold nhưng làm '
  f'{P_BFS[2]} câu từ đủ thành thiếu (p = {pval(P_BFS[4])}). Chỉ chênh lệch giữa RAG thuần và graph tắt BFS là có '
  f'ý nghĩa thống kê (p = {pval(P_RN[4])}, vẫn dưới ngưỡng Bonferroni 0,017). Điều này gợi ý BFS là thành phần '
  f'giúp GraphRAG thu hẹp khoảng cách với RAG thuần.')
h('5.3. Tách các câu dùng chọn ngưỡng', 2)
rows = []
for m, label in [('rag', 'RAG thuần'), ('graphrag', 'GraphRAG + BFS'), ('graph_no_bfs', 'Graph tắt BFS')]:
    a = held[m]['all']; n = a['supported_scored']; x = round(a['exact_evidence_recall'] * n)
    rows.append((label, f'{x}/{n}', pct(x, n), ci(x, n)))
assert rows[0][1] == '68/72' and rows[1][1] == '62/72' and rows[2][1] == '61/72'
table(['Chế độ', 'Gold hit', 'Recall', 'KTC 95%'], rows, [2.2, 1.2, 1.2, 1.6],
      title='Bảng 5. Kết quả trên 72 câu supported ngoài tập development.', note='Nguồn: [A2].')
p('Thứ tự giữa các chế độ không đổi khi loại 30 câu development, nên lợi thế của RAG thuần không chỉ đến từ các câu '
  'đã dùng để chọn ngưỡng. Tuy vậy, đây vẫn là dữ liệu lịch sử của dự án.')
h('5.4. Thời gian và câu ngoài phạm vi', 2)
lat = {m: (S[m]['all']['retrieval_p50_ms'], S[m]['all']['retrieval_p95_ms']) for m in S}
unsup = {m: round(S[m]['kind:unsupported']['unsupported_context_rate'] * 15) for m in S}
p(f'Độ trễ truy xuất p50/p95 là {vn(lat["rag"][0])}/{vn(lat["rag"][1])} ms cho RAG thuần, '
  f'{vn(lat["graphrag"][0])}/{vn(lat["graphrag"][1])} ms cho GraphRAG + BFS và '
  f'{vn(lat["graph_no_bfs"][0])}/{vn(lat["graph_no_bfs"][1])} ms khi tắt BFS. Số đo là local và có benchmark khác '
  f'chạy đồng thời nên chỉ dùng để so sánh tương đối. Trong 15 câu ngoài phạm vi, RAG thuần đưa context vào '
  f'{unsup["rag"]} câu, GraphRAG + BFS {unsup["graphrag"]} câu và graph tắt BFS {unsup["graph_no_bfs"]} câu; các số '
  f'này chưa cho biết câu trả lời cuối có từ chối đúng hay không. [A1]')
h('5.5. Bộ 24 câu mới (RQ3)', 2)
rows = []
for m, label in [('rag', 'RAG thuần'), ('graphrag', 'GraphRAG + BFS')]:
    x, n = hit24[m]
    rows.append((label, f'{x}/{n}', pct(x, n), ci(x, n)))
rows[0] += ('7/8', '2/8'); rows[1] += ('3/8', '0/8')
table(['Chế độ', 'Gold hit', 'Recall', 'KTC 95%', 'Một nguồn', 'Hai nguồn'], rows,
      [1.5, .85, .85, 1.35, .9, .9], title='Bảng 6. Kết quả truy xuất trên 16 câu supported của bộ mới.',
      note='Nguồn: [A3].')
p(f'Cả hai nhánh giảm mạnh so với bộ lịch sử, đặc biệt ở câu hai nguồn. Trên bộ này RAG thuần thắng {P_24[1]} câu '
  f'và không thua câu nào (McNemar p = {pval(P_24[4])}); tuy nhiên chỉ có 16 câu và các cặp EN/VI có tương quan, '
  f'nên kết quả cần được kiểm chứng trên tập lớn hơn. Khoảng tin cậy rộng (Bảng 6) phản ánh rõ hạn chế cỡ mẫu.')
table(['Chế độ', 'Lần gọi LLM', 'Input token', 'Output token'], [
    ('RAG thuần', '21', '56.110', '1.437'), ('GraphRAG + BFS', '20', '31.981', '1.840')],
    [2.0, 1.4, 1.4, 1.4], title='Bảng 7. Lượng gọi model và token trong lượt 24 câu.', note='Nguồn: [A3].')
p('Câu không có context được từ chối mà không gọi model. RAG thuần dùng nhiều input token hơn vì đưa nhiều đoạn '
  'hơn vào context. Đã tạo 48 phiếu chấm mù (ẩn tên hệ thống) cùng file mapping riêng, nhưng chưa có điểm độ đúng '
  'câu trả lời từ người chấm độc lập; vì vậy báo cáo không kết luận về chất lượng câu trả lời cuối.')
h('5.6. Chi phí xây dựng index và kiểm thử', 2)
p('Lượt tạo index RAG đầu tiên mất 562,12 giây trên CPU (gồm khởi động nguội) và không cần gọi LLM để trích '
  'entity/fact. Mỗi build chiếm khoảng 4,92 MB vector và 2,13 MB nội dung/metadata. Chi phí xây graph chưa được đo '
  'lại trong cùng điều kiện nên chưa so sánh được chi phí ingest. Bộ kiểm thử gồm 376 Python test (324 đạt, 52 bỏ '
  'qua theo cấu hình) và 3 frontend test đạt; API RAG trả câu trả lời có citation với đủ 173 tài liệu và 1.602 đoạn '
  'tại thời điểm kiểm tra ngày 15/12/2026. [A5], [A7]')

# ================================================================ 6. THẢO LUẬN
h('6. Thảo luận')
h('6.1. Ngưỡng truy xuất ảnh hưởng lớn', 2)
table(['Ngưỡng cosine RAG / Graph', 'RAG thuần', 'GraphRAG + BFS'], [
    ('0,80 / 0,80', '81/98 (82,65%)', '87/98 (88,78%)'),
    ('0,78 / 0,80', '92/98 (93,88%)', '87/98 (88,78%)')], [2.4, 1.9, 1.9],
    title='Bảng 8. Độ nhạy của kết quả theo ngưỡng cosine của RAG.', note='Nguồn: [A1], [A8].')
p('Khi hai nhánh cùng ngưỡng 0,80, GraphRAG dẫn trước; hạ ngưỡng RAG xuống 0,78 đảo ngược thứ tự. Toàn bộ 11 câu '
  'RAG cải thiện nhờ hạ ngưỡng đều là tiếng Việt, phù hợp với việc truy vấn khác ngôn ngữ với tài liệu thường có '
  'cosine thấp hơn. Nhánh graph chưa được hiệu chỉnh lại theo cùng quy trình và ngân sách, và cùng một giá trị '
  'cosine không tương đương giữa chunk dài và fact ngắn. Do đó một phần lợi thế của RAG thuần đến từ cấu hình chứ '
  'chưa phải từ kiến trúc. [A5]')
h('6.2. Nhiều fact có thể chỉ bao phủ ít đoạn', 2)
p('Trên 98 câu supported, RAG thuần đưa trung bình 7,04 đoạn (6.086 ký tự) vào context, trong khi graph chọn 7,58 '
  'fact nhưng chỉ bao phủ 2,16 đoạn (1.876 ký tự). Cùng "top-k = 8" nhưng đơn vị đếm khác nhau, nên trần context '
  'bằng nhau không tạo ra lượng bằng chứng bằng nhau. Trong 9 câu chỉ RAG đạt, graph tìm đúng tài liệu nhưng thiếu '
  'đúng đoạn ở 7 câu, không có context ở 1 câu và chọn tài liệu khác ở 1 câu. Ví dụ, với câu hỏi về mất laptop công '
  'ty, RAG lấy được đoạn về laptop của công ty trong khi graph chọn đoạn về laptop của khách hàng. Hạn chế nằm ở độ '
  'bao phủ và bước chọn đoạn cuối, không phải ở việc tìm tài liệu. [A5]')
h('6.3. BFS và câu hỏi tiếng Việt', 2)
p(f'BFS tăng ròng {P_BFS[1] - P_BFS[2]} câu (từ 81 lên 87). Tách theo ngôn ngữ, BFS thêm {bfs_gain["vi"]} câu đạt '
  f'ở tiếng Việt ({pct(*lang[("graph_no_bfs", "vi")], 1)} → {pct(*lang[("graphrag", "vi")], 1)}) nhưng '
  f'{"giảm " + str(-bfs_gain["en"]) if bfs_gain["en"] < 0 else "thêm " + str(bfs_gain["en"])} câu ở tiếng Anh. '
  f'Cách giải thích hợp lý là khi seed khớp yếu do khác ngôn ngữ, việc đi theo quan hệ trong đồ thị giúp tiếp cận '
  f'entity đúng; khi seed đã tốt, ứng viên mới có thể đẩy fact đúng ra khỏi top-8. GraphRAG vẫn thắng RAG thuần ở 4 '
  f'câu (hưu trí, chương trình xe đạp Cycle to Work khi nghỉ việc, quay lại sau thai sản), cho thấy quan hệ đồ thị có giá trị ở một '
  f'số câu cần liên kết khái niệm.')
h('6.4. Hàm ý cho hệ thống', 2)
p('Với corpus khoảng 170 tài liệu và câu hỏi chủ yếu tra cứu một nguồn, một baseline RAG được hiệu chỉnh đạt mức '
  'bao phủ bằng chứng ngang hoặc cao hơn GraphRAG, với chi phí xây dựng thấp hơn. GraphRAG có thứ hạng nguồn tốt '
  'hơn và lợi thế ở câu tiếng Việt khi có BFS. Hướng hợp lý là giữ cả hai nhánh, cải thiện bước chọn đoạn của graph '
  '(ưu tiên các đoạn khác nhau) và cân nhắc kết hợp (hybrid) thay vì chọn một kiến trúc duy nhất.')

# ================================================================ 7. GIỚI HẠN
h('7. Các mối đe dọa tính hợp lệ')
bullets([
    ('Phạm vi pipeline. ', 'Benchmark bỏ planner và các bước sửa câu trả lời của production; context graph được '
                           'chuyển về đoạn nguồn, nên lợi ích của triple/path trong prompt chưa được đánh giá.'),
    ('Hiệu chỉnh không cân bằng. ', 'Chỉ nhánh RAG được hiệu chỉnh ngưỡng trên development trong lượt so sánh.'),
    ('Đơn vị context. ', '8 chunk khác 8 fact; số đoạn và token thực tế không bằng nhau.'),
    ('Chỉ số gold cố định. ', 'Một đoạn tương đương ở tài liệu khác có thể đủ để trả lời đúng nhưng vẫn bị tính '
                              'thiếu; exact evidence recall chưa phản ánh đầy đủ hỗ trợ ngữ nghĩa.'),
    ('Dữ liệu. ', 'Bộ lịch sử đã tham gia phát triển; bộ mới nhỏ (16 câu supported) và do người triển khai soạn; '
                  'cặp EN/VI có tương quan, làm giảm cỡ mẫu hiệu dụng của kiểm định.'),
    ('Chất lượng câu trả lời. ', 'Chưa có chấm mù độc lập cho 48 câu trả lời.'),
    ('Hiệu năng. ', 'Độ trễ đo local khi có tải đồng thời.'),
    ('Khả năng tổng quát. ', 'Corpus là sổ tay của một công ty, tiếng Anh; kết quả chưa chắc đúng với corpus khác '
                             'hoặc tài liệu gốc tiếng Việt.'),
])

# ================================================================ 8. KẾT LUẬN
h('8. Kết luận và hướng phát triển')
p(f'RQ1: Trong cấu hình hiện tại, RAG thuần đạt exact evidence recall cao hơn GraphRAG + BFS ({pct(*hit["rag"])} '
  f'so với {pct(*hit["graphrag"])}), nhưng chênh lệch không có ý nghĩa thống kê; GraphRAG xếp nguồn gold lên đầu tốt '
  f'hơn. RQ2: BFS là thành phần quan trọng của GraphRAG, tăng ròng {P_BFS[1] - P_BFS[2]} câu, chủ yếu ở câu tiếng '
  f'Việt, đổi lại khoảng 110 ms ở p50. RQ3: Cả hai nhánh giảm mạnh trên câu hỏi mới và câu hai nguồn; nguyên nhân '
  f'chính là ngưỡng chưa hiệu chỉnh đồng đều và cách chọn context theo fact. Kết quả chưa đủ để khẳng định ưu thế '
  f'tổng quát của kiến trúc nào, nhưng chỉ ra rõ các điểm cần sửa. Các bước tiếp theo theo thứ tự ưu tiên:')
bullets([
    'Hiệu chỉnh cả hai nhánh trên cùng tập development với cùng ngân sách, sau đó khóa cấu hình trước khi mở tập '
    'kiểm định mới.',
    'Cho nhánh graph chọn các đoạn khác nhau trước khi dùng hết quota fact; kiểm tra tác động của giới hạn số tài '
    'liệu và biên mơ hồ.',
    'Ghi lại mức bao phủ gold sau từng tầng (seed, hydration, BFS, xếp hạng, đóng gói context) để xác định tầng làm '
    'mất bằng chứng.',
    'Thử kết hợp RAG và GraphRAG (hợp nhất ứng viên rồi xếp hạng lại).',
    'Đánh giá pipeline production đầy đủ và chấm mù 48 câu trả lời theo độ đúng, điều kiện/ngoại lệ, citation và '
    'từ chối đúng; mở rộng bộ câu hỏi mới do người ngoài dự án soạn.',
], 'List Number')

# ================================================================ TÀI LIỆU THAM KHẢO
h('Tài liệu tham khảo')
refs = [
    'P. Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks," in Advances in Neural '
    'Information Processing Systems (NeurIPS), vol. 33, 2020, pp. 9459–9474.',
    'Y. Gao et al., "Retrieval-Augmented Generation for Large Language Models: A Survey," arXiv:2312.10997, 2023.',
    'V. Karpukhin et al., "Dense Passage Retrieval for Open-Domain Question Answering," in Proc. EMNLP, 2020, '
    'pp. 6769–6781.',
    'L. Wang et al., "Text Embeddings by Weakly-Supervised Contrastive Pre-training," arXiv:2212.03533, 2022.',
    'D. Edge et al., "From Local to Global: A Graph RAG Approach to Query-Focused Summarization," arXiv:2404.16130, '
    '2024.',
    'S. Pan, L. Luo, Y. Wang, C. Chen, J. Wang, and X. Wu, "Unifying Large Language Models and Knowledge Graphs: A '
    'Roadmap," IEEE Transactions on Knowledge and Data Engineering, vol. 36, no. 7, pp. 3580–3599, 2024.',
    'B. J. Gutiérrez, Y. Shu, Y. Gu, M. Yasunaga, and Y. Su, "HippoRAG: Neurobiologically Inspired Long-Term Memory '
    'for Large Language Models," in Advances in NeurIPS, 2024.',
    'Z. Guo, L. Xia, Y. Yu, T. Ao, and C. Huang, "LightRAG: Simple and Fast Retrieval-Augmented Generation," '
    'arXiv:2410.05779, 2024.',
    'B. Peng et al., "Graph Retrieval-Augmented Generation: A Survey," arXiv:2408.08921, 2024.',
    'S. Es, J. James, L. Espinosa-Anke, and S. Schockaert, "RAGAS: Automated Evaluation of Retrieval Augmented '
    'Generation," in Proc. EACL: System Demonstrations, 2024, pp. 150–158.',
    'E. M. Voorhees, "The TREC-8 Question Answering Track Report," in Proc. TREC-8, NIST, 1999, pp. 77–82.',
    'L. Wang et al., "Multilingual E5 Text Embeddings: A Technical Report," arXiv:2402.05672, 2024.',
    'Z. Yang et al., "HotpotQA: A Dataset for Diverse, Explainable Multi-hop Question Answering," in Proc. EMNLP, '
    '2018, pp. 2369–2380.',
    'Q. McNemar, "Note on the Sampling Error of the Difference Between Correlated Proportions or Percentages," '
    'Psychometrika, vol. 12, no. 2, pp. 153–157, 1947.',
    'E. B. Wilson, "Probable Inference, the Law of Succession, and Statistical Inference," Journal of the American '
    'Statistical Association, vol. 22, no. 158, pp. 209–212, 1927.',
]
for i, r in enumerate(refs, 1):
    x = p(f'[{i}] {r}'); x.alignment = WD_ALIGN_PARAGRAPH.LEFT
    x.paragraph_format.left_indent = Inches(.4); x.paragraph_format.first_line_indent = Inches(-.4)
    for run in x.runs:
        run.font.size = Pt(11)

# ================================================================ PHỤ LỤC
h('Phụ lục A. Artifact thực nghiệm')
p('Báo cáo dùng artifact nội bộ của dự án, không chạy lại thí nghiệm. Đường dẫn tính từ thư mục gốc '
  'hr-onboarding-agent. Khi nộp báo cáo riêng, nên gửi kèm các artifact này để có thể đối chiếu.')
sources = [
    ('[A1] Bộ lịch sử đã hiệu chỉnh', 'data/rag_comparison/retrieval_113_calibrated_20261215/',
     'summary.json, records.jsonl, config.json, cases.json, status.json; 339/339 record hợp lệ.'),
    ('[A2] Kết quả bỏ development', 'Cùng thư mục [A1]',
     'summary_historical_83_excluding_development.json; 83 câu, 72 supported.'),
    ('[A3] Lượt 24 câu có sinh câu trả lời', 'data/rag_comparison/new_24_answers_paced_20261215/',
     'summary.json, records.jsonl, config.json, blind_review.json, review_mapping.json, status.json; 48/48 record.'),
    ('[A4] Câu hỏi và bằng chứng mới', 'tests/fixtures/rag_comparison_holdout_20261215.json',
     '24 câu kèm ngôn ngữ, loại câu hỏi, đáp án mong đợi và gold evidence.'),
    ('[A5] Phân tích đối chiếu', 'docs/',
     'rag-comparison-results-20261215.md; rag-comparison-cause-analysis-20261215.md.'),
    ('[A6] Mã nguồn phương pháp', 'scripts/ và app/rag/',
     'compare_rag_graphrag.py; calibrate_vector_retrieval.py; graph_retrieval.py; semantic_linking.py; '
     'vector_index.py; vector_retrieval.py; rag_service.py.'),
    ('[A7] Index và log xây dựng', 'data/vector_indexes/ và data/',
     'Manifest build hiện hành; rag_index_build.json; rag_index_build_final.json; rag_regression_verified.log.'),
    ('[A8] Lượt RAG ở ngưỡng 0,80', 'data/rag_comparison/retrieval_113_20261215/',
     'config.json, records.jsonl; dùng phân tích độ nhạy theo ngưỡng.'),
    ('[A9] Mã dựng báo cáo này', 'reports/rag_vs_graphrag_20261216/_build/',
     'make_figures.py, build_report.py; tính lại mọi tỷ lệ, KTC và kiểm định từ records.jsonl.'),
]
for title, locator, detail in sources:
    x = p(title); x.runs[0].bold = True; x.paragraph_format.keep_with_next = True
    x.paragraph_format.space_after = Pt(1)
    for text in [locator, detail]:
        x = p(text); x.paragraph_format.space_after = Pt(3); x.alignment = WD_ALIGN_PARAGRAPH.LEFT
        x.paragraph_format.left_indent = Inches(.3)
        for r in x.runs:
            r.font.size = Pt(10.5)
h('Phụ lục B. Thông tin nhận diện thực nghiệm')
for t in ['Embedding revision: d128750597153bb5987e10b1c3493a34e5a4502a.', 'Graph revision: 17.',
          'Graph generation: 0444f6d3edca4be4bc65704191c023bb.',
          'Vector build đối chiếu: 7f8d6cb844304c6bbd579a5420f703e9.',
          'Mẫu số 98, 72 và 16 là số câu supported của từng bảng. Việc model từ chối khi không có context không '
          'được tự động tính là câu trả lời đúng.']:
    p(t, 'List Bullet')

# ---------------------------------------------------------------- lưu
for style in doc.styles:
    if style.type in (1, 2):
        style.font.name = 'Times New Roman'; style.font.color.rgb = RGBColor(0, 0, 0)
        rp = style.element.get_or_add_rPr(); rf = rp.rFonts
        if rf is not None:
            for key in list(rf.attrib):
                if 'theme' in key.lower():
                    del rf.attrib[key]
        color = rp.find(qn('w:color'))
        if color is not None:
            for key in list(color.attrib):
                if 'theme' in key.lower():
                    del color.attrib[key]
for para in doc.paragraphs:
    for run in para.runs:
        run.font.name = 'Times New Roman'; run.font.color.rgb = RGBColor(0, 0, 0)

path = OUT / 'Bao_cao_so_sanh_RAG_va_GraphRAG.docx'
doc.save(path)
print(path)
soffice = shutil.which('soffice') or shutil.which('libreoffice')
if soffice:
    subprocess.run([soffice, '--headless', '--convert-to', 'pdf', '--outdir', str(OUT), str(path)],
                   check=True, capture_output=True)
    print(OUT / 'Bao_cao_so_sanh_RAG_va_GraphRAG.pdf')
