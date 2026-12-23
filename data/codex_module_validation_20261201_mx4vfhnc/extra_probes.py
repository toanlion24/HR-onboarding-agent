import json
from pathlib import Path
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from app.config import settings
from app.rag.embeddings import LocalSentenceTransformerBackend
from app.rag.semantic_index import IndexRegistry

out = Path(__file__).parent
rows = {}
def emit(cid, good, observation, layer):
    rows[cid]={"status":"PASS" if good else "FAIL","observed":observation,"layer":layer}
class Encoder:
    loads=[]
    def __init__(self, *args, **kwargs):
        self.loads.append((args,kwargs))
        self.max_seq_length=512
        self.inputs=[]
    def get_sentence_embedding_dimension(self): return 2
    def encode(self, texts, **kwargs):
        self.inputs.extend(texts)
        return np.array([[3,4] if i==0 else [0,2] for i,_ in enumerate(texts)],dtype=np.float64)

import sys
with patch.dict(sys.modules,{"sentence_transformers":SimpleNamespace(SentenceTransformer=Encoder)}):
    backend=LocalSentenceTransformerBackend("fixture-model","v1")
    q=backend.encode_queries(["   Điều kiện ", "query: Chi tiết"])
    p=backend.encode_passages([" Ngày bắt đầu ", "passage: Ngày kết thúc"])
    empty=backend.encode_passages([])
    want=["query: Điều kiện","query: Chi tiết","passage: Ngày bắt đầu","passage: Ngày kết thúc"]
    emit("EMB-01", backend._model.inputs==want and q.shape==p.shape==(2,2) and empty.shape==(0,2),
         f"Input encoder={backend._model.inputs}, query={q.shape}, passage={p.shape}, empty={empty.shape}","unit")
    good = all(a.dtype==np.float32 and np.isfinite(a).all() and np.allclose(np.linalg.norm(a,axis=1),1) for a in (q,p)) and np.allclose(q,[[.6,.8],[0,1]])
    emit("EMB-02",good,f"Vector queries={q.tolist()}, dtype={q.dtype}, norm={np.linalg.norm(q,axis=1).tolist()}","unit")
    gate=Barrier(2)
    start=len(Encoder.loads)
    def run():
        b=LocalSentenceTransformerBackend.get_instance("fixture-concurrency","v1")
        gate.wait(5)
        return b,b.encode_queries(["holiday"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:run(), range(2)))
    new=LocalSentenceTransformerBackend.get_instance("fixture-concurrency","v2")
    new.encode_queries(["holiday"])
    emit("EMB-04",len(Encoder.loads)-start==2 and results[0][0] is results[1][0] and new is not results[0][0],
         f"Hai worker dùng cùng encoder v1; tổng lượt load cả v1/v2={len(Encoder.loads)-start}.","unit")
LocalSentenceTransformerBackend.reset()
try:
    b=LocalSentenceTransformerBackend.get_instance()
    idx=IndexRegistry.load_current(settings.neo4j_scope,backend=b)
    fx=json.loads(Path("tests/fixtures/graph_retrieval_gold.json").read_text(encoding="utf-8-sig"))
    q=[r for r in fx if r["id"] in ("holiday_entitlement_en","holiday_entitlement_vi")]
    vecs=b.encode_queries([r["question"] for r in q])
    got={}
    for case,vector in zip(q,vecs):
        hits=sorted(idx.search_chunks(vector,top_k=10)+idx.search_facts(vector,top_k=10),key=lambda h:h[0],reverse=True)[:10]
        found=next(((i,round(score,4)) for i,(score,rec) in enumerate(hits,1) if (rec.metadata.get("source") or rec.metadata.get("source_doc"))==case["document"]),None)
        got[case["id"]]=found
    emit("EMB-03",all(got.values()),f"Nguồn gold top-10 qua encoder thật và chỉ mục đóng băng, (rank, score)={got}.","integration")
except Exception as exc:
    rows["EMB-03"]={"status":"BLOCKED","layer":"integration","observed":f"Không đo được encoder thật: {type(exc).__name__}: {exc}"}
(out/"extra-probes.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")

