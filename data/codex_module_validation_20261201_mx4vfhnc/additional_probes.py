import csv
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch
from openpyxl import Workbook

from app.config import settings
from app.main import ApprovalRequest, approve_job
from app.rag import jobs
from app.rag.ingestion import Neo4jStore, stage_upload, write_json
from app.rag.loaders import DocumentLoader

rows = {}
def write(case, passed, note, layer="contract"):
    rows[case]={"status":"PASS" if passed else "FAIL","observed":note,"layer":layer}

def job_until(job_id, wanted):
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        result=jobs.get_job(job_id)
        if result["status"] in wanted: return result
        time.sleep(.006)
    raise RuntimeError("job timeout in probe")

with TemporaryDirectory() as tmp:
    root = Path(tmp)
    docs = root / "docs"
    docs.mkdir()
    with patch.multiple(settings,data_dir=root,documents_dir=docs):
        md=docs/"note.md"
        md.write_text("# Chính sách thử\n\n## Điều kiện\n\nNội dung tiếng Việt.\n\n## Ngoại lệ\n\nKhông áp dụng khi thử việc.",encoding="utf-8")
        txt=docs/"note.txt"
        txt.write_text("Nội dung UTF-8 BOM có dấu.",encoding="utf-8-sig")
        markdown=DocumentLoader.load_document(md,{})
        text=DocumentLoader.load_document(txt,{})
        mc="\n".join(c.content for c in markdown.chunks)
        write("LOAD-01","Nội dung tiếng Việt" in mc and "Không áp dụng" in mc and "Nội dung UTF-8 BOM có dấu" in text.chunks[0].content and all(c.citation for c in markdown.chunks+text.chunks),
             f"Markdown/TXT UTF-8 BOM đọc đúng, citation={[(c.citation) for c in markdown.chunks+text.chunks]}", "unit")
        empty=docs/"empty.txt"; empty.touch()
        bad=docs/"bad.xlsx"; bad.write_bytes(b"workbook damaged")
        outcomes=[]
        for file in (empty,bad):
            try: stage_upload(file.name,file.read_bytes())
            except Exception as exc: outcomes.append(type(exc).__name__)
        write("LOAD-03",len(outcomes)==2 and not list((root/"pending_uploads").glob("*/package.json")),f"File rỗng và workbook hỏng bị từ chối: {outcomes}, không có package chờ duyệt.")

        hold=Event(); started=Event()
        def cb():
            jobs.report_progress(completed=1,total=2)
            started.set()
            hold.wait(5)
            return {"example":True}
        try:
            submitted=jobs.submit("test",cb)
            assert started.wait(5)
            running=jobs.get_job(submitted["id"])
            waiting=[jobs.submit("test",lambda: {}) for _ in range(3)]
            second=jobs.get_job(waiting[0]["id"])
            saturated=False
            try: jobs.submit("test",lambda: {})
            except jobs.MaintenanceBusy: saturated=True
            hold.set()
            final=job_until(submitted["id"],{"succeeded","failed"})
        finally:
            hold.set()
            jobs.shutdown_jobs()
        write("JOBS-01",running.get("progress")=={"completed":1,"total":2} and second["status"]=="queued" and final["status"]=="succeeded",
              f"Transitions={second['status']}, {running['status']}, {final['status']} và progress={running.get('progress')}.")
        write("JOBS-02",saturated,"Một job running và ba job queued; job thứ năm ném MaintenanceBusy.")
        status_cases={"queued":"2"*32,"running":"3"*32,"succeeded":"4"*32}
        for status,job_id in status_cases.items():
            write_json(root/"jobs"/(job_id+".json"),{"id":job_id,"status":status})
        jobs.interrupt_old_jobs()
        after={s:jobs.get_job(i)["status"] for s,i in status_cases.items()}
        write("JOBS-04",after=={"queued":"interrupted","running":"interrupted","succeeded":"succeeded"},str(after))

        staged=stage_upload("audit-policy.md", b"# Policy\n\nSynthetic policy statement.")
        original="1"*32
        write_json(root/"jobs"/(original+".json"),{"id":original,"status":"awaiting_approval","result":staged})
        graph={"generation":"g0","revision":0}
        def publish(*args,**kwargs):
            graph["revision"]+=1
            graph["generation"]=f"g{graph['revision']}"
            return dict(graph)
        with (patch.object(Neo4jStore,"state",side_effect=lambda:dict(graph)),
              patch.object(Neo4jStore,"publish",side_effect=publish),
              patch("app.main.kb",return_value=SimpleNamespace(client=None)),
              patch("app.rag.ingestion.extract_cached",return_value=[]),
              patch("scripts.build_semantic_graph_index.build_semantic_index",side_effect=OSError("mock index error"))):
            states=[]
            try:
                for _ in range(2):
                    r=approve_job(original,ApprovalRequest(approved_by="Fixture Reviewer"))
                    job_id=json.loads(r.body)["id"]
                    result=job_until(job_id,{"succeeded","failed"})
                    states.append((result["status"],jobs.get_job(original)["status"],graph["revision"]))
            finally: jobs.shutdown_jobs()
        passed=graph["revision"]<=1
        write("ING-02",passed,f"Job, trạng thái draft, revision qua hai lượt: {states}.")
        write("ING-05",passed,f"Retry sau commit gọi publish lần thứ {graph['revision']}.")

Path(__file__).with_name("additional-probes.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")

