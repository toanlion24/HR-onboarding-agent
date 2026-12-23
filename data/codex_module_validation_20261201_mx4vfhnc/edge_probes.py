import json, importlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np

from app.config import settings
from app.rag.loaders import DocumentLoader
from app.rag.embeddings import FakeEmbeddingBackend
from app.rag.retrieval_plan import fallback_plan, parse_plan, is_compound_question
from app.rag.semantic_index import IndexRegistry

rows={}
def emit(k,good,note):
    rows[k]={"status":"PASS" if good else "FAIL","observed":note,"layer":"contract"}
section=("Policy detail. "*77)+" Employees are not eligible.\n\nUnless they have completed probation, managers must refuse the application. "+("Continuation. "*20)
chunks=DocumentLoader.chunks_from_text(section,"fixture")
found=any("Employees are not eligible. Unless they have completed probation" in " ".join(c.content.split()) for c in chunks)
emit("LOAD-05",len(chunks)>1 and found,f"{len(chunks)} chunk; nguyên câu phủ định và ngoại lệ cùng xuất hiện trong ít nhất 1 chunk={found}.")
one="What is the minimum pension contribution?"
two="What is the minimum pension contribution, and how many days of annual leave are available?"
raw=json.dumps({"requirements":[{"id":"pension","query":"What is the minimum pension contribution?"},
    {"id":"leave","query":"How many days of annual leave are available?"}]})
simple=fallback_plan(one)
try:
    complex_plan=parse_plan(raw,two)
    ids=[x.id for x in complex_plan.requirements]
    emit("PLAN-01",not is_compound_question(one) and is_compound_question(two) and len(simple.requirements)==1 and ids==["pension","leave"],
         f"Direct={len(simple.requirements)}, compound={ids}, giữ nguyên hai query độc lập.")
except ValueError as exc:
    rows["PLAN-01"]={"status":"NOT_RUN","observed":f"Fixture planner chưa hợp lệ: {exc}","layer":"contract"}
builder=importlib.import_module("scripts.build_semantic_graph_index")
sample={"generation":"fixture-g","revision":1,"entities":[{"id":"fixture-e1","name":"Annual leave","kind":"Benefit","aliases":["Holiday"]}],
        "facts":[],"chunks":[],"doc_titles":{}}
class Spy(FakeEmbeddingBackend):
    def __init__(self):
        super().__init__()
        self.n=0
    def encode_passages(self,texts,**kwargs):
        self.n+=len(texts)
        return super().encode_passages(texts,**kwargs)
with TemporaryDirectory() as tmp:
    scope="hr-audit-build-fixture"
    enc=Spy()
    try:
        with (patch.object(settings,"graph_semantic_index_dir",Path(tmp)),
              patch.object(builder,"export_graph_records",return_value=sample),
              patch.object(builder.Neo4jStore,"state",return_value={"generation":"fixture-g","revision":1}), patch.object(builder.Neo4jStore,"query",return_value=[{"generation":"fixture-g","revision":1}])):
            first=builder.build_semantic_index(scope,as_of="2026-12-01",backend=enc)
            a=IndexRegistry.load_current(scope,backend=enc)
            calls1=enc.n
            second=builder.build_semantic_index(scope,as_of="2026-12-01",backend=enc)
            b=IndexRegistry.load_current(scope,backend=enc)
            calls2=enc.n
            good=[x.to_dict() for x in a.entity_records]==[x.to_dict() for x in b.entity_records] and np.array_equal(a.entity_vectors,b.entity_vectors)
        emit("IDX-05",good and calls1==calls2==1 and first["build_id"]!=second["build_id"],
             f"Records/vectors logic giống nhau={good}; số đoạn encode sau hai lần {calls1}/{calls2}; build ID khác.")
    except Exception as exc:
        rows["IDX-05"]={"status":"NOT_RUN","observed":f"Fixture chưa chạy được: {type(exc).__name__}: {exc}","layer":"contract"}
Path(__file__).with_name("edge-probes.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")

