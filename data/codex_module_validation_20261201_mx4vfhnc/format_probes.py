import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import Workbook
from reportlab.pdfgen.canvas import Canvas
from xlwt import Workbook as OldWorkbook
from app.config import settings
from app.main import app
from app.rag.loaders import DocumentLoader
from app.rag.jobs import shutdown_jobs

results={}
def emit(i,ok,detail):
    results[i]={"status":"PASS" if ok else "FAIL","layer":"contract","observed":detail}
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    pdf=root/"two.pdf"
    canvas=Canvas(str(pdf))
    for notion in ("Page one synthetic", "Page two synthetic"):
        canvas.drawString(72,700,notion)
        canvas.showPage()
    canvas.save()
    csv=root/"cells.csv"
    csv.write_text('Name,Description\nRow,"Annual, paid"\n',encoding="utf8")
    modern=Workbook();modern.active.title="Alpha";modern.create_sheet("Beta")
    for sheet in modern:
        sheet.append(["Policy","Limit"]);sheet.append([f"Fixture {sheet.title}",3])
    modern.save(root/"sheet.xlsx")
    old=OldWorkbook()
    for name in ("Alpha","Beta"):
        sheet=old.add_sheet(name)
        sheet.write(0,0,"Policy");sheet.write(1,0,f"Fixture {name}")
    old.save(str(root/"sheet.xls"))
    with patch.multiple(settings, data_dir=root,documents_dir=root):
        chunks={p.suffix:DocumentLoader.load_document(p,{}).chunks for p in root.iterdir()}
        resume=all(len(chunks[k])==2 and all(any(word in c.citation for c in chunks[k]) for word in ("Alpha","Beta")) for k in (".xls",".xlsx"))
        resume=resume and [c.citation for c in chunks[".pdf"]]==["page 1","page 2"] and "Page two synthetic" in chunks[".pdf"][1].content
        resume=resume and chunks[".csv"][0].citation=="row 1" and "Annual, paid" in chunks[".csv"][0].content
        emit("LOAD-02",resume,str({k:[c.citation for c in v] for k,v in chunks.items()}))

        api=TestClient(app)
        # Test the normal single-operator workflow using a synthetic document.
        try:
            response=api.post("/api/upload",files={"file":("fixture.txt",b"Training reference for uploader.","text/plain")})
            jid=response.json()["id"]
            stop=time.monotonic()+5
            while time.monotonic()<stop:
                j=api.get(f"/api/jobs/{jid}").json()
                if j["status"]=="awaiting_approval":
                    break
                time.sleep(.02)
            source=api.get(f"/api/jobs/{jid}/source")
            route=next(x for x in app.routes if getattr(x,"path",None)=="/api/jobs/{identity}/source")
            has_identity=bool(route.dependant.dependencies)
            correct=source.content==b"Training reference for uploader." and j["result"]["preview"]=="Training reference for uploader."
            emit("HTTP-04",response.status_code==202 and j["status"]=="awaiting_approval" and source.status_code==200 and correct and has_identity,
                 f"Workflow test upload={response.status_code}, trạng thái={j['status']}, download={source.status_code}, preview/file khớp={correct}; route tải draft thiếu dependency xác thực.")
        finally:
            shutdown_jobs()
Path(__file__).with_name("formats-probes.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")

