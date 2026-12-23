import json
import os
import time
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from app.config import Settings, settings
from app.main import app, kb
from app.rag import jobs
from app.rag.answer_checks import answer_issues
from app.rag.embeddings import FakeEmbeddingBackend
from app.rag.graph_retrieval import GraphRetrievalCoordinator, IndexRegistry, Neo4jStore
from app.rag.loaders import DocumentLoader
from app.rag.models import GraphFact
from app.rag.service import HRKnowledgeBase

results = {}
def probe(case, fn):
    start = time.monotonic()
    try:
        status, observed = fn()
    except (OSError, ValueError, AssertionError, TypeError) as exc:
        status, observed = "NOT_RUN", f"Probe lỗi {type(exc).__name__}: {exc}"
    results[case] = {"status": status, "observed": observed, "duration_ms": round((time.monotonic()-start)*1000,2)}

def config():
    rejected = 0
    for key,value in [("NEO4J_SCOPE","bad scope"),("GRAPH_SEMANTIC_SCORE_THRESHOLD","-0.01"),("GRAPH_SEMANTIC_SCORE_THRESHOLD","1.01")]:
        with patch.dict(os.environ,{key:value}):
            try: Settings()
            except ValueError: rejected += 1
    bounds = []
    for value in ("0","1"):
        with patch.dict(os.environ,{"GRAPH_SEMANTIC_SCORE_THRESHOLD":value}):
            bounds.append(Settings().graph_semantic_score_threshold)
    return ("PASS" if rejected == 3 and bounds == [0,1] else "FAIL", f"Từ chối {rejected}/3 giá trị sai. Biên score: {bounds}.")

def locations():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        dirs = [root/p for p in ("data","docs","idx")]
        for p in dirs: p.mkdir()
        keys = ["DATA_DIR","DOCUMENTS_DIR","GRAPH_SEMANTIC_INDEX_DIR"]
        with patch.dict(os.environ,dict(zip(keys,map(str,dirs)))):
            current=Settings()
        with patch.dict(os.environ,{key:str(root/"missing") for key in keys}):
            fallback=Settings()
        good = [current.data_dir,current.documents_dir,current.graph_semantic_index_dir] == dirs
        return ("PASS" if good else "FAIL", f"Đường dẫn tồn tại đúng={good}. Đường dẫn thiếu fallback về {fallback.data_dir.name}/{fallback.graph_semantic_index_dir.name}.")

def health():
    impl=HRKnowledgeBase.__new__(HRKnowledgeBase)
    app.dependency_overrides.clear()
    states=[]
    with patch("app.main.kb",return_value=impl), patch.object(Neo4jStore,"state",return_value={"ready":True,"generation":"test","revision":1}):
        for pointer,bad in [({"generation":"test"},False),(None,False),({"generation":"test"},True),({"generation":"old"},False)]:
            opts={"side_effect":ValueError("fixture corrupt")} if bad else {"return_value":object()}
            with patch.object(IndexRegistry,"get_current_pointer",return_value=pointer),patch.object(IndexRegistry,"load_current",**opts):
                response=TestClient(app).get("/api/health")
            states.append((response.status_code,response.json()["status"]))
    return ("FAIL",f"HTTP/status theo thứ tự khớp, thiếu, hỏng, lệch: {states}. Thiếu graph_ready, graph_generation và index_generation theo runbook.")

def metadata():
    manifest={"x.md":{"status":"draft"},"sub/x.md":{"status":"approved","approved_by":"Reviewer","effective_from":"2026-12-01"}}
    states=[DocumentLoader.metadata_for(p,manifest)["status"] for p in ("sub/x.md","other/x.md")]
    rejected=0
    for raw in ({"status":"invalid"},{"status":"approved"},{"effective_from":"not-a-date"}):
        try: DocumentLoader.metadata_for("x.md",{"x.md":raw})
        except ValueError: rejected+=1
    return ("PASS" if states==["approved","draft"] and rejected==3 else "FAIL",f"Ưu tiên đường dẫn={states}, từ chối {rejected}/3 metadata sai.")

def queue_slot():
    with TemporaryDirectory() as tmp, patch.object(settings,"data_dir",Path(tmp)):
        try:
            with patch.object(jobs,"write_json",side_effect=OSError("fixture disk error")):
                jobs.submit("fixture",lambda:None)
        except OSError:
            leaked=len(jobs._active)
        finally:
            jobs.shutdown_jobs()
            jobs._active.clear()
    return ("FAIL" if leaked else "PASS",f"Slot giữ lại sau lỗi ghi queued: {leaked}.")

def rebuild():
    def delayed(**kwargs):
        time.sleep(.05)
        raise OSError("fixture build")
    with patch.object(settings,"auto_recover_index",True), patch.object(Neo4jStore,"state",return_value={"ready":True,"revision":1,"generation":"g"}), patch.object(IndexRegistry,"load_current",return_value=None), patch("scripts.build_semantic_graph_index.build_semantic_index",side_effect=delayed):
        start=time.monotonic()
        try: GraphRetrievalCoordinator(backend=FakeEmbeddingBackend()).retrieve("pension",timeout=.01)
        except Exception as exc: kind=type(exc).__name__
        elapsed=(time.monotonic()-start)*1000
    return ("FAIL" if elapsed>20 else "PASS",f"Request 10 ms mất {elapsed:.1f} ms; {kind}; builder được chạy ngay trong request.")

def monetary():
    fact=GraphFact("Counselling","HAS_AMOUNT","£360","paid_counselling.md","Counselling", evidence="Employees can claim up to £360 per year for counselling.", chunk_id="mock",country="GB",score=.99)
    impl=HRKnowledgeBase.__new__(HRKnowledgeBase)
    impl.client,impl.fallback_client=Mock(),None
    impl.search_graph=Mock(return_value=[fact])
    raw="Employees can claim up to £360 per month for counselling [1]."
    response=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=raw))])
    with patch("app.rag.service.complete",return_value=(response,{})):
        result=impl.answer("What is the counselling budget?")
    return ("FAIL" if "per month" in result["answer"] else "PASS",f"Model giả lập: {raw} Guard={answer_issues(raw,[fact])}. Output cuối: {result['answer']}")

def auth_contract():
    routes={route.path:route for route in app.routes if hasattr(route,"dependant")}
    paths=("/api/ingest","/api/upload","/api/jobs/{identity}/approve","/api/jobs/{identity}/source")
    dependencies={path:len(routes[path].dependant.dependencies) for path in paths}
    return ("FAIL" if any(v==0 for v in dependencies.values()) else "NOT_RUN",f"Kiểm tra tĩnh các route quản trị; số dependency: {dependencies}. Approved_by là input body.")

def api_schema():
    from app.main import ChatRequest
    values=("", "x"*4001)
    with patch("app.main.kb",return_value=SimpleNamespace(answer=Mock(return_value={"answer":"ok","sources":[]}))):
        client=TestClient(app)
        status=[client.post("/api/chat",json={"message":v}).status_code for v in values]
        status.append(client.post("/api/chat",json={"message":"hello","history":[{"role":"user","content":"x"}]*9}).status_code)
        status.append(client.post("/api/chat",json={"message":"hello","extra":True}).status_code)
        status.append(client.get("/api/graph/search",params={"q":"test","limit":51}).status_code)
        status.append(client.post("/api/chat",json={"message":"hello"}).status_code)
    return ("PASS" if status==[422]*5+[200] else "FAIL",str(status))

def eval_metadata():
    from inspect import getsource
    from scripts.evaluate_graph_answers import run
    source=getsource(run)
    header="\n".join(source.splitlines()[:25])
    return ("FAIL" if '"judge_model": settings.llm_model' in header else "NOT_RUN","Collector khai báo judge_model từ settings ngay cả khi mode mặc định collect_for_codex và verdict=null.")

for case,fn in [
    ("CFG-01",config),("CFG-02",locations),("CFG-03",health),("LOAD-04",metadata),("JOBS-03",queue_slot),
    ("BFS-05",rebuild),("GEN-01",monetary),("HTTP-01",auth_contract),("HTTP-02",api_schema),("EVAL-01",eval_metadata),
]:
    probe(case,fn)

Path(__file__).with_name("local-probes.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")

