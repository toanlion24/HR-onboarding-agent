"""Build the Vietnamese project report from the reviewed Markdown source."""
import re
import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'docs/bao_cao_du_an_20261027.md'
OUTPUT = ROOT / 'docs/bao_cao_du_an_hr_graph_20261027.docx'
ASSETS = ROOT / 'docs/assets'


def diagram(name, boxes, edges, size):
    image = Image.new('RGB', size, 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 30)
    label_font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 24)
    for start, end, label in edges:
        draw.line([start, end], fill='#3d5264', width=4)
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = max(1, (dx * dx + dy * dy) ** .5)
        ux, uy = dx / length, dy / length
        p1 = (end[0]-18*ux+8*uy, end[1]-18*uy-8*ux)
        p2 = (end[0]-18*ux-8*uy, end[1]-18*uy+8*ux)
        draw.polygon([end, p1, p2], fill='#3d5264')
        if label:
            x, y = (start[0]+end[0])/2, (start[1]+end[1])/2
            bounds = draw.textbbox((0, 0), label, font=label_font)
            w = bounds[2] - bounds[0]
            draw.rectangle((x-w/2-8, y-34, x+w/2+8, y-2), fill='white')
            draw.text((x-w/2, y-34), label, font=label_font, fill='#263746')
    for rect, text in boxes:
        draw.rounded_rectangle(rect, radius=12, fill='#f3f6f8', outline='#526879', width=3)
        bounds = draw.multiline_textbbox((0,0), text, font=font, spacing=8, align='center')
        w, h = bounds[2]-bounds[0], bounds[3]-bounds[1]
        draw.multiline_text(((rect[0]+rect[2]-w)/2,(rect[1]+rect[3]-h)/2-4), text,
                            font=font, spacing=8, align='center', fill='#18252f')
    image.save(ASSETS / name)


def make_diagrams():
    ASSETS.mkdir(parents=True, exist_ok=True)
    diagram('architecture.png', [
        ((30,45,310,165),'Tài liệu\nvà metadata'),
        ((390,45,720,165),'Loader và chunk\nTrích xuất và kiểm tra'),
        ((810,45,1090,165),'Neo4j\nNguồn và Fact'),
        ((30,280,310,410),'Người dùng\nHistory trong tab'),
        ((390,280,720,410),'FastAPI\nHiểu câu hỏi'),
        ((810,280,1090,410),'GraphSearch\nCypher và ranking'),
        ((1210,280,1530,410),'Context có nguồn\nLLM trả lời'),
        ((1210,500,1530,630),'Kiểm tra và fallback\nFinal answer + citation'),
    ], [((310,105),(390,105),''),((720,105),(810,105),''),
        ((310,345),(390,345),''),((720,345),(810,345),''),
        ((950,165),(950,280),''),((1090,345),(1210,345),''),
        ((1370,410),(1370,500),'')], (1570,680))
    diagram('graph_model.png', [
        ((40,60,340,180),'Document\nsource và version'),
        ((570,60,910,180),'Chunk\ncontent nguyên văn'),
        ((570,330,910,470),'Fact\nrelation và evidence\nqualifiers'),
        ((35,330,340,470),'Entity subject\nTên và kiểu'),
        ((1150,330,1470,470),'Entity object\nTên và kiểu'),
    ], [((340,120),(570,120),'CONTAINS'),((740,180),(740,330),'SUPPORTS'),
        ((340,400),(570,400),'SUBJECT_OF'),((910,400),(1150,400),'OBJECT')], (1510,535))


def field(paragraph, instruction, fallback=''):
    run = paragraph.add_run()
    begin = OxmlElement('w:fldChar'); begin.set(qn('w:fldCharType'), 'begin')
    code = OxmlElement('w:instrText'); code.set(qn('xml:space'), 'preserve'); code.text = instruction
    sep = OxmlElement('w:fldChar'); sep.set(qn('w:fldCharType'), 'separate')
    text = OxmlElement('w:t'); text.text = fallback
    end = OxmlElement('w:fldChar'); end.set(qn('w:fldCharType'), 'end')
    for item in (begin, code, sep, text, end): run._r.append(item)


def inline(paragraph, text):
    for i, part in enumerate(re.split(r'(\*\*.*?\*\*|`[^`]+`)', text)):
        if part.startswith('**') and part.endswith('**'):
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith('`') and part.endswith('`'):
            run = paragraph.add_run(part[1:-1]); run.font.name='Consolas'; run.font.size=Pt(10)
        else:
            paragraph.add_run(part)


def format_table(doc, rows):
    table = doc.add_table(rows=1, cols=len(rows[0]))
    table.style = 'Table Grid'
    table.autofit = False
    count = len(rows[0])
    ratios = {2:[.30,.70],3:[.28,.27,.45],4:[.40,.20,.20,.20]}.get(count,[1/count]*count)
    if count==3 and any('Hit@' in cell for cell in rows[0]): ratios=[.42,.29,.29]
    if count==4 and any('Hit@' in cell for cell in rows[0]): ratios=[.34,.22,.22,.22]
    if rows[0][0]=='Mã': ratios=[.08,.58,.34]
    for index, cells in enumerate(rows):
        row = table.rows[0] if index==0 else table.add_row()
        prop = row._tr.get_or_add_trPr()
        no_split = OxmlElement('w:cantSplit'); prop.append(no_split)
        if index==0:
            repeat = OxmlElement('w:tblHeader'); prop.append(repeat)
        for j, text in enumerate(cells):
            cell = row.cells[j]; cell.width=Inches(6.5*ratios[j])
            p=cell.paragraphs[0]; p.paragraph_format.space_after=Pt(4)
            p.paragraph_format.space_before=Pt(4); p.paragraph_format.line_spacing=1.05
            text=re.sub(r'([/_])',lambda match: match.group(1)+'\u200b',text)
            inline(p,text)
            for run in p.runs: run.font.size=Pt(10.5); run.bold = index==0
            if index==0:
                shading=OxmlElement('w:shd');shading.set(qn('w:fill'),'EEF2F5');cell._tc.get_or_add_tcPr().append(shading)
    doc.add_paragraph().paragraph_format.space_after=Pt(0)


def main():
    make_diagrams()
    doc=Document(); sec=doc.sections[0]
    sec.page_width=Inches(8.5);sec.page_height=Inches(11)
    sec.top_margin=Inches(.85);sec.bottom_margin=Inches(.85)
    sec.left_margin=sec.right_margin=Inches(1)
    sec.different_first_page_header_footer=True
    normal=doc.styles['Normal'];normal.font.name='Times New Roman';normal.font.size=Pt(12)
    normal.paragraph_format.line_spacing=1.10;normal.paragraph_format.space_after=Pt(5)
    for name,size in [('Title',24),('Heading 1',16),('Heading 2',13),('TOC Heading',16)]:
        style=doc.styles[name];style.font.name='Times New Roman';style.font.size=Pt(size)
        style.font.color.rgb=RGBColor(0,0,0);style.font.bold=True
        style.paragraph_format.space_before=Pt(10);style.paragraph_format.space_after=Pt(7)
    doc.styles['Heading 1'].paragraph_format.keep_with_next=True
    doc.styles['Heading 2'].paragraph_format.keep_with_next=True
    doc.styles['Caption'].font.name='Times New Roman';doc.styles['Caption'].font.size=Pt(10.5)
    doc.styles['Caption'].font.color.rgb=RGBColor(0,0,0)
    for border in doc.styles.element.xpath('.//w:pBdr'):
        border.getparent().remove(border)
    header=sec.header.paragraphs[0];header.text='HR Graph Assistant     Báo cáo đồ án'
    for run in header.runs:run.font.name='Times New Roman';run.font.size=Pt(9)
    footer=sec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run('Trang ');field(footer,' PAGE ')
    p=doc.add_paragraph('BÁO CÁO ĐỒ ÁN');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before=Pt(50);p.paragraph_format.space_after=Pt(26)
    p=doc.add_paragraph('Xây dựng chatbot hỗ trợ nhân sự và hành chính dựa trên đồ thị tri thức','Title')
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_after=Pt(20)
    p=doc.add_paragraph('HR Graph Assistant');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after=Pt(36)
    for text in ['Đơn vị đào tạo   [Bổ sung tên trường và khoa]',
                 'Sinh viên thực hiện   [Bổ sung họ tên và mã sinh viên]',
                 'Giảng viên hướng dẫn   [Bổ sung họ tên]',
                 'Mã dự án   hr-onboarding-agent',
                 'Ngày lập báo cáo   27 tháng 10 năm 2026']:
        p=doc.add_paragraph(text);p.paragraph_format.space_after=Pt(14)
    p=doc.add_paragraph('Số liệu theo các hồ sơ kiểm chứng ngày 26 tháng 10 năm 2026')
    p.paragraph_format.space_before=Pt(32)
    doc.add_page_break()
    source=SOURCE.read_text(encoding='utf-8').splitlines()
    start=next(i for i,line in enumerate(source) if line=='## Tóm tắt')
    lines=source[start:];i=0;toc_added=False
    while i<len(lines):
        line=lines[i].strip()
        if not line:i+=1;continue
        if line.startswith('#'):
            level=len(line)-len(line.lstrip('#'));text=line.lstrip('#').strip()
            if text=='Danh mục từ viết tắt' and not toc_added:
                doc.add_page_break();doc.add_paragraph('Mục lục','TOC Heading')
                toc_map_path = ROOT / 'data/report_build_20261027/qa/toc_pages.json'
                toc_map = json.loads(toc_map_path.read_text(encoding='utf-8')) if toc_map_path.exists() else {}
                for title in ['Tóm tắt', 'Danh mục từ viết tắt'] + [s[2:] for s in source if s.startswith('# Chương') or s.startswith('# Phụ lục')]:
                    toc_p=doc.add_paragraph(title)
                    if title in toc_map:
                        toc_p.paragraph_format.tab_stops.add_tab_stop(Inches(6.3),WD_TAB_ALIGNMENT.RIGHT,WD_TAB_LEADER.DOTS)
                        toc_p.add_run('\t'+str(toc_map[title]))
                doc.add_page_break();toc_added=True
            if level==1:
                p=doc.add_paragraph(re.sub(r'(?<=\w)\.(?=\d)',' ',text),'Heading 1')
                p.paragraph_format.page_break_before=True
            else:
                style='Heading 2' if re.match(r'^(?:\d+\.\d+|[A-C]\.\d+) ',text) else 'Heading 1'
                p=doc.add_paragraph(re.sub(r'(?<=\w)\.(?=\d)',' ',text),style)
            i+=1;continue
        image=re.fullmatch(r'!\[(.*?)\]\((.*?)\)',line)
        if image:
            p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next=True
            p.add_run().add_picture(str(SOURCE.parent/image.group(2)),width=Inches(6.35))
            i+=1;continue
        if line.startswith('|'):
            rows=[]
            while i<len(lines) and lines[i].strip().startswith('|'):
                cells=[cell.strip() for cell in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-+:?',c) for c in cells):rows.append(cells)
                i+=1
            format_table(doc,rows);continue
        if line.startswith('```'):
            i+=1;code=[]
            while i<len(lines) and not lines[i].strip().startswith('```'):code.append(lines[i]);i+=1
            for text in code:
                p=doc.add_paragraph();p.paragraph_format.space_after=Pt(1);p.paragraph_format.line_spacing=1.05
                run=p.add_run(text);run.font.name='Consolas';run.font.size=Pt(9)
            doc.add_paragraph();i+=1;continue
        paragraph=[line];i+=1
        while i<len(lines) and lines[i].strip() and not lines[i].lstrip().startswith(('#','|','```','![')):
            paragraph.append(lines[i].strip());i+=1
        text=' '.join(paragraph)
        p=doc.add_paragraph(style='Caption' if text.startswith('Hình ') else 'Normal')
        if text.startswith('Hình '):p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        else:p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
        inline(p,text)
    doc.core_properties.title='Báo cáo dự án HR Graph Assistant'
    doc.core_properties.subject='Chatbot hỗ trợ nhân sự và hành chính dựa trên đồ thị tri thức'
    doc.core_properties.author=''
    settings=doc.settings.element
    update=OxmlElement('w:updateFields');update.set(qn('w:val'),'false');settings.append(update)
    for border in doc.element.xpath('.//w:pBdr'):
        border.getparent().remove(border)
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__=='__main__':main()
