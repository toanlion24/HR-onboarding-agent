import hashlib
import json
import time
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.config import settings
from app.rag import ingestion
from app.rag.loaders import DocumentLoader
from app.rag.models import GraphFact
from app.rag.neo4j_store import GraphUnavailable, prepare_payload

out=Path(__file__).parent
rows={}
def emit(cid,good,observed):
    rows[cid]={"status":"PASS" if good else "FAIL","observed":observed,"layer":"contract"}
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    docs=root/"docs";docs.mkdir()
    file=docs/"test.md"
    file.write_text("# Synthetic policy\n\nEmployees may apply for leave. Leave is not available without manager approval.",encoding="utf-8")
    with patch.multiple(settings,data_dir=root,documents_dir=docs):
        meta={file.name:{"status":"approved","approved_by":"Fixture Reviewer"}}
        doc=DocumentLoader.load_document(file,meta)
        fact=Mock(name="placeholder extracted fact")
        payload=prepare_payload([(file.name,doc,[])],{})
        records=payload["facts"]
        have_passage=any("not available without manager approval" in f.get("evidence","") for f in records)
        emit("EXT-04",have_passage,f"Payload từ 0 extracted facts chứa {len(records)} passage fact; điều kiện được giữ={have_passage}.")
        err=ingestion.GraphExtractionError("Fixture")
        err.__cause__=ValueError("Unsupported relation: synthethic_test")
        with patch.object(ingestion.GraphRetriever,"extract",side_effect=[err,[]]) as fn:
            first=ingestion.extract_cached(None,doc,"fresh-one.md")
            feedback=fn.call_args_list[-1].kwargs.get("validation_feedback")
            n=fn.call_count
        with patch.object(ingestion.GraphRetriever,"extract",side_effect=[err,err]) as fn:
            second=ingestion.extract_cached(None,doc,"fresh-two.md")
            retry_count=fn.call_count
        emit("EXT-03",n==2 and retry_count==2 and bool(feedback) and second==[] and have_passage,
             f"Lỗi ontology: gọi {n} lần, feedback={bool(feedback)}; lỗi hai lần: {retry_count} lần và chuẩn bị passage.")
        with patch.object(ingestion.GraphRetriever,"extract",return_value=[]) as fn:
            counts=[]
            for candidate in (doc,doc,replace(doc,metadata={**doc.metadata,"status":"draft"}),replace(doc,chunks=[replace(doc.chunks[0],content="New text")])):
                ingestion.extract_cached(None,candidate,"cache.md");counts.append(fn.call_count)
            with patch.object(settings,"llm_model","audit-model-rev"):
                ingestion.extract_cached(None,doc,"cache.md");counts.append(fn.call_count)
            read=Path.read_text
            def changed(self,*args,**kwargs):
                value=read(self,*args,**kwargs)
                return value+"\n# audit synthetic schema change" if self.name=="graph_schema.py" else value
            with patch.object(Path,"read_text",changed):
                ingestion.extract_cached(None,doc,"cache.md");counts.append(fn.call_count)
        emit("EXT-05",counts==[1,1,2,3,4,5],f"Số lần extraction theo source, lặp, đổi metadata, đổi content, model, schema: {counts}.")

        data=file.read_bytes()
        stale=hashlib.sha256(data+b"prior content").hexdigest()
        ingestion.write_json(docs/"metadata.json",{file.name:{"status":"approved","approved_by":"Fixture Reviewer","approval_sha256":stale}})
        from app.rag.service import HRKnowledgeBase
        kb=HRKnowledgeBase.__new__(HRKnowledgeBase); kb.client=Mock()
        with (patch.object(ingestion.Neo4jStore,"query",side_effect=[[{"generation":"g0"}],[]]),
              patch("app.rag.ingestion.extract_cached",return_value=[]),
              patch.object(ingestion.Neo4jStore,"publish",return_value={"generation":"g1","revision":1}) as publish,
              patch.object(ingestion.Neo4jStore,"stats",return_value={"indexed_chunks":1,"graph_edges":1}),
              patch("app.rag.semantic_index.IndexRegistry.get_current_pointer",return_value={"generation":"g1"}),
              patch("scripts.build_semantic_graph_index.build_semantic_index")):
            kb._ingest_changed(reset=False)
        row=publish.call_args.args[0]["documents"][0]
        emit("ING-03",row["status"]=="draft" and row["approved_by"]=="",f"File khác hash: status={row['status']}; approved_by trống={not row['approved_by']}.")

        def setup_journal():
            package=root/"pending_uploads"/"fake";package.mkdir(parents=True,exist_ok=True)
            p=package/"journal.json"
            backup=package/"old.bin";backup.write_text("old",encoding="utf-8")
            file.write_text("new",encoding="utf-8")
            ingestion.write_json(p,{"phase":"installing","source":file.name,"version":"v1","sha256":"sample",
                "metadata_fingerprint":"sample-meta","target":str(file),"backup":str(backup),"had_file":True,
                "manifest":str(docs/"metadata.json"),"old_manifest":{}})
            return p
        phases=[]
        for db in ([],[{"digest":"sample","fingerprint":"sample-meta"}],GraphUnavailable("offline simulated")):
            p=setup_journal()
            with patch.object(ingestion.Neo4jStore,"query",**({"side_effect":db} if isinstance(db,Exception) else {"return_value":db})),patch.object(ingestion.Neo4jStore,"state",return_value={}):
                try: ingestion.recover_uploads()
                except GraphUnavailable: pass
            phases.append((ingestion.read_json(p)["phase"],file.read_text(encoding="utf-8")))
        emit("CFG-05",phases==[("rolled_back","old"),("committed","new"),("installing","new")],f"Chưa commit/đã commit/Neo4j offline: {phases}.")
(out/"pipeline-probes.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")

