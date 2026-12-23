from pathlib import Path
import json
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent.parent
RUN = ROOT / 'data/rag_comparison'
history = json.loads((RUN/'retrieval_113_calibrated_20261215/summary.json').read_text(encoding='utf-8'))
new = json.loads((RUN/'new_24_answers_paced_20261215/summary.json').read_text(encoding='utf-8'))
for name, count in [('retrieval_113_calibrated_20261215',339),('new_24_answers_paced_20261215',48)]:
    status=json.loads((RUN/name/'status.json').read_text(encoding='utf-8'))
    assert status['valid'] and status['records']==status['expected']==count
assert round(history['rag']['all']['exact_evidence_recall']*100,2)==93.88
assert round(history['graphrag']['all']['exact_evidence_recall']*100,2)==88.78

doc=Document()
sec=doc.sections[0]
sec.page_width=Inches(8.5); sec.page_height=Inches(11)
sec.top_margin=sec.bottom_margin=Inches(1)
sec.left_margin=sec.right_margin=Inches(1)
sec.header_distance=sec.footer_distance=Inches(.45)
for name in ['Normal','Title','Subtitle','Heading 1','Heading 2','Caption','Header','Footer','List Bullet','List Number']:
    style=doc.styles[name]
    style.font.name='Times New Roman'; style.font.color.rgb=RGBColor(0,0,0)
    style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Times New Roman')
    for theme in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):
        style.element.get_or_add_rPr().rFonts.attrib.pop(qn('w:'+theme),None)
    style.paragraph_format.space_after=Pt(6)
    style.paragraph_format.line_spacing=1.1
doc.styles['Normal'].font.size=Pt(12)
doc.styles['Title'].font.size=Pt(18)
doc.styles['Title'].font.bold=True
doc.styles['Heading 1'].font.size=Pt(15)
doc.styles['Heading 1'].font.bold=True
doc.styles['Heading 1'].paragraph_format.space_before=Pt(10)
doc.styles['Heading 2'].font.size=Pt(12)
doc.styles['Heading 2'].font.bold=True
doc.styles['Heading 2'].paragraph_format.space_before=Pt(8)
for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
    border.set(qn('w:val'),'nil')
for name in ('Header','Footer','Caption'):
    doc.styles[name].font.size=Pt(9)
head=sec.header.paragraphs[0]
head.text='HR ONBOARDING AGENT — BÁO CÁO THỰC NGHIỆM'
head.alignment=WD_ALIGN_PARAGRAPH.RIGHT
foot=sec.footer.paragraphs[0]; foot.alignment=WD_ALIGN_PARAGRAPH.CENTER
foot.add_run('Trang ')
field=OxmlElement('w:fldSimple'); field.set(qn('w:instr'),'PAGE'); foot._p.append(field)
foot.add_run(' / 7')
settings=doc.settings.element
update=OxmlElement('w:updateFields');update.set(qn('w:val'),'true');settings.append(update)
doc.core_properties.title='Báo cáo so sánh RAG thuần và GraphRAG'
doc.core_properties.subject='Đánh giá truy xuất bằng chứng cho HR Onboarding Agent'
doc.core_properties.author='Dự án HR Onboarding Agent'

def p(text, style=None):
    x=doc.add_paragraph(text,style)
    x.paragraph_format.widow_control=True
    return x
def h(text, level=1): return doc.add_heading(text,level)
def note(text):
    x=p(text,'Caption');x.paragraph_format.keep_with_next=False
    return x
def page(): doc.add_page_break()
def table(headers, rows, widths):
    t=doc.add_table(rows=1, cols=len(headers));t.autofit=False
    for i,w in enumerate(widths):t.columns[i].width=Inches(w)
    for i,s in enumerate(headers): t.rows[0].cells[i].text=s
    repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        for cell,text in zip(t.add_row().cells,row): cell.text=str(text)
    for ridx,row in enumerate(t.rows):
        cant=OxmlElement('w:cantSplit');row._tr.get_or_add_trPr().append(cant)
        for idx,c in enumerate(row.cells):
            c.width=Inches(widths[idx]);pr=c._tc.get_or_add_tcPr()
            borders=OxmlElement('w:tcBorders')
            for edge in ('top','left','bottom','right'):
                b=OxmlElement('w:'+edge);b.set(qn('w:val'),'single');b.set(qn('w:sz'),'4');b.set(qn('w:color'),'D9D9D9');borders.append(b)
            pr.append(borders)
            margins=OxmlElement('w:tcMar')
            for edge,val in [('top','65'),('bottom','65'),('left','75'),('right','75')]:
                e=OxmlElement('w:'+edge);e.set(qn('w:w'),val);e.set(qn('w:type'),'dxa');margins.append(e)
            pr.append(margins)
            if ridx==0:
                shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E9EEF2');pr.append(shade)
            for para in c.paragraphs:
                para.paragraph_format.space_after=Pt(2);para.paragraph_format.line_spacing=1.05
                if ridx==0:para.paragraph_format.keep_with_next=True
                for run in para.runs:
                    run.font.name='Times New Roman';run.font.size=Pt(11)
                    if ridx==0:run.bold=True
    p('').paragraph_format.space_after=Pt(0)
    return t

# PAGE 1
p('BÁO CÁO SO SÁNH\nRAG THUẦN VÀ GRAPHRAG','Title')
p('Dự án HR Onboarding Agent','Subtitle')
note('Ngày lập: 16/12/2026. Dữ liệu thực nghiệm: các lượt chạy ngày 15/12/2026.')
h('1. Mục tiêu và kết quả chính')
p('Báo cáo so sánh hai cách truy xuất tài liệu nhân sự: tìm trực tiếp các đoạn văn bằng embedding (RAG thuần) và tìm bằng chứng kết hợp entity, fact, chunk cùng mở rộng đồ thị BFS (GraphRAG). Mục tiêu là xác định mức bao phủ bằng chứng, vai trò của BFS và các đánh đổi trong cấu hình hiện tại.')
p('Trên 98 câu có đáp án thuộc bộ 113 câu lịch sử, RAG thuần đưa đủ bằng chứng gold vào context ở 92 câu (93,88%); GraphRAG có BFS đạt 87 câu (88,78%); graph tắt BFS đạt 81 câu (82,65%). Đây là điểm truy xuất bằng chứng, chưa phải độ chính xác của câu trả lời cuối. [1]')
h('1.1. Kiến trúc triển khai',2)
table(['Thành phần','RAG thuần','GraphRAG hiện tại'],[
('Đầu vào','Tài liệu gốc đã duyệt','Cùng tập tài liệu gốc đã duyệt'),
('Biểu diễn','Chunk và vector embedding','Entity, fact, chunk và các quan hệ'),
('Truy xuất','Cosine search trên chunk','Embedding tìm seed, xác thực bằng chứng, BFS và xếp hạng'),
('Context benchmark','Đoạn văn nguồn có citation','Các đoạn nguồn liên quan đến fact đã chọn'),
('Lưu trữ','Index NumPy và metadata riêng','Neo4j và semantic index')],[1.15,2.45,2.9])
p('Baseline RAG hoạt động độc lập với Neo4j ở bước truy xuất. Graph tắt BFS vẫn sử dụng dữ liệu entity/fact/chunk của graph và được dùng để đo riêng đóng góp của mở rộng đồ thị. [6]')

# PAGE 2
page();h('2. Dữ liệu và phương pháp đánh giá')
table(['Thông số','Cấu hình thực nghiệm'],[
('Corpus','173 tài liệu tiếng Anh đã duyệt; tập nguồn và hash được đối chiếu giữa hai nhánh'),
('Index RAG','1.602 đoạn, vector 768 chiều; cửa sổ tối đa 1.200 ký tự, overlap 160 ký tự'),
('Embedding','intfloat/multilingual-e5-base; cùng model và revision ở hai nhánh'),
('Ngưỡng cosine','RAG: 0.78, chọn trên development; graph: 0.80, cấu hình hiện có'),
('Số kết quả','Top-k RAG: 8 chunk; result limit graph: 8 fact'),
('Giới hạn context','16.000 ký tự; là trần chung, không phải số token hay lượng context thực tế bằng nhau'),
('Sinh câu trả lời','Gemini gemini-3.5-flash-lite; cùng prompt; tối đa 1.024 token đầu ra; tắt fallback')],[1.35,5.15])
h('2.1. Các tập câu hỏi',2)
p('Bộ lịch sử gồm 113 câu: 98 câu supported (có đáp án trong corpus) và 15 câu unsupported (ngoài phạm vi). Trong đó, 30 câu development gồm 26 supported được dùng để chọn ngưỡng RAG. Kết quả cũng được tách riêng trên 83 câu còn lại: 72 supported và 11 unsupported. Các fixture lịch sử đã tồn tại trong quá trình phát triển. [1, 2]')
p('Bộ mới gồm 24 câu: 12 tiếng Anh và 12 tiếng Việt; có 8 câu một nguồn, 8 câu hai nguồn và 8 câu ngoài phạm vi. Bộ này được soạn trước khi đọc kết quả benchmark và không dùng để chọn ngưỡng; cần người review độc lập xác nhận chất lượng. Các cặp EN/VI cùng chủ đề có tương quan. [3, 4]')
h('2.2. Ý nghĩa chỉ số',2)
p('Exact evidence recall là tỷ lệ câu supported mà context thực tế chứa đủ trích đoạn gold, đúng tài liệu nguồn. Với câu hai nguồn, phải có đủ bằng chứng của cả hai. Source hit đo việc có đủ tài liệu gold; Source MRR đo thứ hạng của nguồn gold. Context cho câu unsupported chỉ đo retrieval, không đồng nghĩa với câu trả lời bịa hoặc từ chối sai.')
p('Runner warm-up model và graph query, đảo thứ tự chế độ theo seed, lưu cấu hình và fingerprint, đồng thời kiểm tra dữ liệu không đổi sau chạy. Benchmark gọi retrieval coordinator trực tiếp, không dùng planner và bước sửa câu trả lời riêng của production GraphRAG. [6]')

# PAGE 3
page();h('3. Kết quả trên bộ câu hỏi lịch sử')
p('Lượt chính thức hoàn thành đủ 339 record (113 câu × 3 chế độ), không lỗi hệ thống. Các tỷ lệ tìm đủ bằng chứng dưới đây có mẫu số là 98 câu supported; 15 câu ngoài phạm vi được báo riêng. [1]')
table(['Chế độ','Gold hit','Recall','Source hit','MRR'],[
('RAG thuần','92/98','93,88%','96,94%','0,8624'),
('GraphRAG + BFS','87/98','88,78%','95,92%','0,9388'),
('Graph tắt BFS','81/98','82,65%','87,76%','0,8605')],[2.0,1.05,1.1,1.2,1.15])
note('Nguồn [1], summary.json, mục all. Recall và Source hit tính trên các câu supported.')
p('RAG tìm đủ đoạn gold nhiều hơn trong cấu hình đang đo. GraphRAG có Source MRR cao hơn, cho thấy tài liệu gold có xu hướng xuất hiện sớm hơn trong context. So sánh từng câu: cả hai cùng đạt 83 câu, chỉ RAG đạt 9 câu, chỉ GraphRAG đạt 4 câu, và cả hai đều thiếu gold ở 2 câu. Chênh lệch ròng là 5 câu. [5]')
h('3.1. Tách các câu dùng chọn ngưỡng',2)
table(['Chế độ','Gold hit trên 72 câu','Recall'],[
('RAG thuần','68/72','94,44%'),('GraphRAG + BFS','62/72','86,11%'),('Graph tắt BFS','61/72','84,72%')],[2.65,2.25,1.6])
p('Bảng trên lấy 83 câu lịch sử ngoài tập development, trong đó 72 câu có đáp án. Tập này vẫn là dữ liệu lịch sử của dự án, nên chưa đại diện cho một đánh giá hoàn toàn độc lập. [2]')
h('3.2. Thời gian và câu ngoài phạm vi',2)
p('p50/p95 retrieval lần lượt là 270,57/496,14 ms cho RAG, 349,61/603,73 ms cho GraphRAG+BFS và 238,74/414,26 ms khi tắt BFS. Đây là số đo local; có benchmark khác chạy đồng thời nên cần đo lại riêng biệt trước khi kết luận về hiệu năng.')
p('Trong 15 câu unsupported, RAG đưa context vào 11 câu, GraphRAG+BFS 10 câu và graph tắt BFS 8 câu. Những số này chưa xác định câu trả lời cuối có đúng hoặc từ chối đúng hay không. [1]')

# PAGE 4
page();h('4. Kết quả trên 24 câu mới và tài nguyên')
p('Lượt sinh câu trả lời hoàn thành đủ 48/48 record (24 câu × 2 nhánh), không lỗi và không fallback model. Có 16 câu supported và 8 câu unsupported. Sau khi lượt đầu gặp quota 429, lượt chính thức được chạy lại với khoảng nghỉ tối thiểu 6 giây giữa các lần gọi LLM. [3]')
table(['Chế độ','Gold hit / 16','Recall','Một nguồn','Hai nguồn'],[
('RAG thuần','9/16','56,25%','7/8','2/8'),('GraphRAG + BFS','3/16','18,75%','3/8','0/8')],[1.8,1.25,1.15,1.15,1.15])
p('Cả hai nhánh đều giảm điểm trên câu hỏi mới, đặc biệt ở nhóm cần hai nguồn. Với câu hai nguồn, thiếu một phần bằng chứng cũng được tính là chưa đạt. Một câu ghép hai yêu cầu chưa tự động chứng minh cần suy luận multi-hop qua quan hệ graph.')
h('4.1. Lần gọi model và token',2)
table(['Chế độ','Lần gọi LLM','Input token','Output token'],[
('RAG thuần','21','56.110','1.437'),('GraphRAG + BFS','20','31.981','1.840')],[2.0,1.5,1.5,1.5])
p('Các câu không có context được từ chối mà không gọi model. Tổng input token gồm cả prompt và context. RAG sử dụng nhiều input token hơn trong lượt này; chưa quy đổi sang tiền vì chưa đối chiếu bảng giá tài khoản. Có 48 phiếu review ẩn tên hệ thống và file mapping riêng. Chưa có điểm answer correctness độc lập từ người review. [3]')
h('4.2. Xây index và kiểm tra triển khai',2)
p('Lượt tạo index RAG đầu tiên mất 562,12 giây trên CPU, gồm cold start; không gọi LLM để trích entity/fact. Mỗi build có khoảng 4,92 MB vector và 2,13 MB nội dung/metadata, chưa tính model embedding trong cache. Chưa đo lại chi phí xây graph nên chưa kết luận tỷ lệ tiết kiệm ingest. [7]')
p('Kết quả kiểm thử triển khai: 376 Python tests gồm 324 đạt và 52 bỏ qua theo cấu hình; 3 frontend tests đạt. API RAG đã trả câu trả lời thực có citation và health báo đủ 173 tài liệu, 1.602 đoạn tại thời điểm kiểm tra ngày 15/12/2026. [5, 7]')

# PAGE 5
page();h('5. Phân tích nguyên nhân chênh lệch')
h('5.1. Ngưỡng retrieval ảnh hưởng lớn',2)
table(['Ngưỡng cosine RAG / graph','RAG','GraphRAG'],[
('0.80 / 0.80','81/98 (82,65%)','87/98 (88,78%)'),
('0.78 / 0.80','92/98 (93,88%)','87/98 (88,78%)')],[2.6,1.95,1.95])
p('11 câu RAG cải thiện sau khi hạ ngưỡng đều là tiếng Việt. Graph giữ cấu hình 0.80 hiện có, chưa được hiệu chỉnh lại theo cùng quy trình và ngân sách thử tham số trong thí nghiệm này. Vì vậy một phần lợi thế gắn với cấu hình. Cùng một con số cosine cũng chưa bảo đảm công bằng giữa các biểu diễn chunk và fact/entity. [5]')
h('5.2. Nhiều fact có thể chỉ bao phủ một đoạn',2)
p('Trên 98 câu supported, RAG đưa trung bình 7,04 đoạn và 6.086 ký tự vào context; graph chọn 7,58 fact nhưng chỉ bao phủ 2,16 đoạn và 1.876 ký tự. Cùng top-k 8 đang đếm chunk ở RAG và fact ở graph. Trần context bằng nhau chưa tạo ra cùng lượng bằng chứng thực tế. [5]')
p('Trong 9 câu chỉ RAG tìm đủ gold, graph có đúng tài liệu nhưng thiếu đúng đoạn ở 7 câu; 1 câu không có context và 1 câu chọn tài liệu khác. Quan sát này chỉ ra hạn chế ở độ bao phủ/chọn đoạn cuối; cần trace thêm để xác định chính xác tầng đã loại bằng chứng.')
table(['Ví dụ','RAG chọn được','GraphRAG chọn'],[
('Mất laptop công ty','Đoạn Made Tech laptop','Đoạn client laptop'),
('Tự chọn chuyên gia trị liệu','Đoạn Other options','Đoạn Unum Employee Assistance')],[2.0,2.25,2.25])
h('5.3. BFS có lợi và có đánh đổi',2)
p('BFS giúp 9 câu từ thiếu thành đủ gold, đồng thời 3 câu từ đủ thành thiếu; ròng tăng 6 câu (81 lên 87). Candidate mới có thể thay đổi thứ hạng và lựa chọn context. Graph vẫn thắng RAG ở 4 câu, gồm các chủ đề hưu trí, khoản xe đạp khi nghỉ việc và quay lại sau thai sản. [5]')

# PAGE 6
page();h('6. Giới hạn và hướng thực nghiệm tiếp theo')
p('Các số liệu xác nhận mức độ truy xuất bằng chứng của cấu hình hiện tại. Chưa có đánh giá độc lập chứng minh chất lượng câu trả lời cuối hoặc ưu thế tổng quát của một kiến trúc. Các giới hạn sau cần được giữ khi trình bày kết quả.')
for text in [
    'Phạm vi pipeline: benchmark bỏ planner chia yêu cầu và các bước sửa câu trả lời riêng của production. Context graph được chuyển về đoạn nguồn; lợi ích của triple/path trong prompt chưa được đánh giá trực tiếp.',
    'Tối ưu tham số: chỉ nhánh RAG được hiệu chỉnh ngưỡng mới trên development trong lượt so sánh; graph giữ ngưỡng hiện có. Cần cùng quy trình và ngân sách hiệu chỉnh cho cả hai.',
    'Đơn vị và lượng context: 8 chunk khác 8 fact; số đoạn và token thực tế chưa bằng nhau. Cần kiểm soát độ đa dạng bằng chứng và báo cả lượng context.',
    'Chỉ số gold cố định: đoạn tương đương ở tài liệu khác có thể giúp trả lời đúng nhưng bị tính thiếu gold. Exact evidence recall chưa phản ánh đầy đủ hỗ trợ ngữ nghĩa của câu trả lời.',
    'Dữ liệu và thống kê: bộ lịch sử đã tham gia phát triển; bộ mới nhỏ và do người triển khai soạn. Cặp EN/VI có tương quan; chưa có kiểm định để khẳng định chênh lệch tổng quát.',
    'Thời gian: số đo local có tải đồng thời; cần lượt đo cô lập cho kết luận hiệu năng.'
]: p(text,'List Bullet')
h('6.1. Thứ tự cải thiện đề xuất',2)
for text in [
    'Hiệu chỉnh hai nhánh trên cùng development rồi khóa cấu hình trước khi mở tập kiểm định mới.',
    'Thử chọn graph theo chunk khác nhau trước khi hết quota fact; kiểm tra tác động của giới hạn khác tài liệu và ambiguity margin.',
    'Ghi gold coverage trước/sau seed, hydration, BFS, ranking và context packing để tìm tầng gây thiếu bằng chứng.',
    'Đánh giá pipeline production đầy đủ và chấm mù 48 câu trả lời theo độ đúng, điều kiện/ngoại lệ, citation support và từ chối đúng.'
]: p(text,'List Number')
h('6.2. Kết luận',2)
p('RAG thuần đạt recall gold cao hơn trong cấu hình hiện tại nhờ truy xuất trực tiếp và bao phủ nhiều đoạn nguồn hơn. GraphRAG có MRR cao hơn và BFS bổ sung được bằng chứng hữu ích. Kết quả tạo cơ sở để tối ưu bước chọn bằng chứng và thiết kế phép so sánh cân bằng hơn trước khi kết luận về ưu thế kiến trúc.')

# PAGE 7
page();h('Phụ lục. Nguồn dữ liệu và khả năng đối chiếu')
p('Báo cáo sử dụng artifact nội bộ của dự án, không chạy lại thí nghiệm ngày 16/12/2026. Các locator bên dưới được tính từ thư mục gốc hr-onboarding-agent. Khi gửi báo cáo riêng cho giảng viên, nên gửi kèm artifact hoặc trích xuất tương ứng để có thể đối chiếu.')
sources=[
('[1] Bộ lịch sử đã hiệu chỉnh','data/rag_comparison/retrieval_113_calibrated_20261215/','summary.json, records.jsonl, config.json, cases.json và status.json. Kết quả 339/339 record hợp lệ.'),
('[2] Kết quả bỏ development','Cùng thư mục [1]','summary_historical_83_excluding_development.json. 83 câu, gồm 72 supported.'),
('[3] Lượt 24 câu có sinh trả lời','data/rag_comparison/new_24_answers_paced_20261215/','summary.json, records.jsonl, config.json, blind_review.json, review_mapping.json, status.json. 48/48 record hợp lệ.'),
('[4] Câu hỏi và bằng chứng mới','tests/fixtures/rag_comparison_holdout_20261215.json','24 câu có ngôn ngữ, loại câu hỏi, đáp án mong đợi và gold evidence.'),
('[5] Báo cáo và phân tích đối chiếu','docs/','rag-comparison-results-20261215.md; rag-comparison-cause-analysis-20261215.md. Phân tích từng câu và tổng hợp kiểm thử.'),
('[6] Mã nguồn phương pháp','scripts/ và app/rag/','compare_rag_graphrag.py; calibrate_vector_retrieval.py; graph_retrieval.py; semantic_linking.py; vector_index.py; vector_retrieval.py; rag_service.py.'),
('[7] Index và log xây dựng','data/vector_indexes/ và data/','Manifest của build hiện hành; rag_index_build.json; rag_index_build_final.json; rag_regression_verified.log.'),
('[8] Lượt RAG ở ngưỡng 0.80','data/rag_comparison/retrieval_113_20261215/','config.json và records.jsonl; dùng đối chiếu mức nhạy với ngưỡng, không thay thế lượt chính thức [1].')
]
for title,locator,detail in sources:
    x=p(title);x.runs[0].bold=True;x.paragraph_format.keep_with_next=True
    for text in [locator,detail]:
        x=p(text);x.paragraph_format.space_after=Pt(4)
        for r in x.runs:r.font.size=Pt(10)
h('Thông tin nhận diện thực nghiệm',2)
note('Embedding revision: d128750597153bb5987e10b1c3493a34e5a4502a. Graph revision: 17. Graph generation: 0444f6d3edca4be4bc65704191c023bb. Vector build đối chiếu: 7f8d6cb844304c6bbd579a5420f703e9.')
note('Các mẫu số 98, 72 và 16 là số câu supported của từng bảng. Việc từ chối model khi không có context không được tính tự động là một câu trả lời đúng.')

path=OUT/'Bao_cao_so_sanh_RAG_va_GraphRAG.docx'
# Remove theme overrides from linked character styles as well as paragraph styles.
for style in doc.styles:
    if style.type in (1,2):
        style.font.name='Times New Roman';style.font.color.rgb=RGBColor(0,0,0)
        rp=style.element.get_or_add_rPr()
        rf=rp.rFonts
        if rf is not None:
            for key in list(rf.attrib):
                if 'Theme' in key or 'theme' in key:del rf.attrib[key]
        color=rp.find(qn('w:color'))
        if color is not None:
            for key in list(color.attrib):
                if 'theme' in key.lower():del color.attrib[key]
for para in doc.paragraphs:
    for run in para.runs:
        run.font.name='Times New Roman';run.font.color.rgb=RGBColor(0,0,0)
        if para.style.name=='Title':run.font.size=Pt(18)
        elif para.style.name=='Heading 1':run.font.size=Pt(15)
        elif para.style.name=='Heading 2':run.font.size=Pt(12)
        elif para.style.name=='Subtitle':run.font.size=Pt(12)
doc.save(path)
print(path)
