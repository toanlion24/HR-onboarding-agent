"""Windows QA adapter for the packaged DOCX renderer using Word PDF and PDFium.

The packaged LibreOffice conversion was attempted and unavailable on this host.
Word exported the actual DOCX to report_word.pdf; this adapter uses the packaged
rasterize orchestration with PDFium in place of absent Poppler executables.
"""
import importlib.util
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
SKILL = Path('C:/Users/Admin/.codex/plugins/cache/openai-primary-runtime/documents/26.1025.11240/skills/documents')
QA = Path(__file__).resolve().parent / 'qa'
PDF = QA / 'report_word.pdf'
spec = importlib.util.spec_from_file_location('packaged_docx_renderer', SKILL / 'render_docx.py')
renderer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(renderer)


def native_pdf(*args, **kwargs):
    if not PDF.exists():
        raise FileNotFoundError('Word native export must finish before rasterization')
    return str(PDF), 'Native Word COM PDF export, same DOCX; no LibreOffice on this host.'


def raster(pdf_path, *, dpi, output_folder, **kwargs):
    doc = pdfium.PdfDocument(pdf_path)
    paths = []
    for i in range(len(doc)):
        page = doc[i]
        bitmap = page.render(scale=dpi / 72)
        image = bitmap.to_pil()
        path = Path(output_folder) / f'native-{i+1:04d}.png'
        image.save(path)
        paths.append(str(path))
        bitmap.close(); page.close()
    doc.close()
    return paths


renderer.convert_to_pdf = native_pdf
renderer.convert_from_path = raster
pages = renderer.rasterize(str(ROOT / 'docs/bao_cao_du_an_hr_graph_20261027.docx'), str(QA), 120, True, False)
for offset in range(0, len(pages), 12):
    batch = pages[offset:offset+12]
    sheet = Image.new('RGB', (4*270, 3*375), '#e2e5e9')
    draw = ImageDraw.Draw(sheet)
    for i, path in enumerate(batch):
        image = Image.open(path).convert('RGB');image.thumbnail((255,340))
        x,y=(i%4)*270+7,(i//4)*375+23
        sheet.paste(image,(x,y));draw.text((x,y-18),str(offset+i+1),fill='black')
    sheet.save(QA / f'overview-{offset//12+1}.png')
print('Rendered page images:', len(pages))
