import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.main import app, lifespan
from app.rag.graph_retrieval import Neo4jStore
from app.rag.models import GraphFact
from app.rag.neo4j_store import GraphUnavailable
from app.rag.service import HRKnowledgeBase
from app.rag.retrieval_plan import is_compound_question

rows={}
def emit(k,success,info):
    rows[k]={"status":"PASS" if success else "FAIL","observed":info,"layer":"contract"}

class FakeKB:
    def __init__(self): self.client = Mock(); self.fallback_client=None

async def startup_observe():
    reached=False
    try:
        async with lifespan(app):
            reached=True
        return reached,None
    except Exception as exc:
        return reached,type(exc).__name__

with patch("app.main.kb",side_effect=GraphUnavailable("offline schema")):
    db=asyncio.run(startup_observe())
fake=Mock()
fake._ensure_loaded.side_effect=RuntimeError("offline embedding")
with (patch("app.main.kb",return_value=FakeKB()), patch.object(Neo4jStore,"state",return_value={}), patch.object(Neo4jStore,"close"),
      patch("app.rag.ingestion.recover_uploads"), patch("app.rag.jobs.interrupt_old_jobs"), patch("app.rag.embeddings.get_embedding_backend",return_value=fake)):
    emb=asyncio.run(startup_observe())
emit("CFG-04",db==(False,"GraphUnavailable") and emb==(False,"RuntimeError"),
    f"Lỗi Neo4j trước create KB: reached_ready, exception={db}; lỗi encoder={emb}.")

inputs=["How much is the pension contribution?","How much is the pension contribution, and how much annual leave do employees get?"]
classified=[is_compound_question(q) for q in inputs]
if classified != [False,True]:
    emit("PLAN-01",False,f"Classifier nhận câu đơn và câu ghép pension + leave lần lượt là {classified}, chưa lập requirements cho câu ghép.")

def generated(text,evidence,question,source="paid_counselling.md"):
    fact=GraphFact("Counselling","ELIGIBILITY","Probationary staff",source,"Counselling",evidence=evidence,chunk_id="mock",country="GB",score=.99)
    instance=HRKnowledgeBase.__new__(HRKnowledgeBase)
    instance.client=Mock()
    instance.fallback_client=None
    instance.search_graph=Mock(return_value=[fact])
    answer=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])
    with patch("app.rag.service.complete",return_value=(answer,{})):
        return instance.answer(question)
wrong="Probationary staff are eligible for counselling [1]."
result=generated(wrong,"Probationary staff are not eligible for counselling.","Are probationary staff eligible for counselling?")
if result["answer"]==wrong:
    emit("GEN-02",False,f"Khẳng định đảo ý phủ định lọt qua service: {result['answer']}")
else:
    rows["GEN-02"]={"status":"NOT_RUN","layer":"contract","observed":"Biến thể phủ định được chặn, chưa chạy biến thể thiếu điều kiện đủ."}

Path(__file__).with_name("behavior-probes.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")

