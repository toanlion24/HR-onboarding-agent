"""Review-only reproductions; temporary files/mocked LLM, no production writes."""
import asyncio
import json
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from app.config import settings
from app.main import app, upload
from app.rag.loaders import DocumentLoader
from app.rag.models import GraphFact
from app.rag.neo4j_store import Neo4jStore
from app.rag.retrievers import GraphExtractionError
from app.rag.service import HRKnowledgeBase

OUT=Path(__file__).resolve().parent


def run():
    before=Neo4jStore.fingerprint();results={}
    with tempfile.TemporaryDirectory() as folder:
        documents=Path(folder);old=documents/'policy.md';old.write_text('ORIGINAL',encoding='utf-8')
        kb=HRKnowledgeBase.__new__(HRKnowledgeBase)
        kb.ingest=Mock(side_effect=GraphExtractionError('simulated extraction failure'))
        with patch.object(settings,'documents_dir',documents),patch('app.main.kb',return_value=kb):
            client=TestClient(app)
            try:response=client.post('/api/upload',files={'file':('policy.md',b'REPLACEMENT','text/markdown')})
            finally:client.close()
        results['failed_upload_overwrites_source']={'http':response.status_code,'source_after':old.read_text(encoding='utf-8'),
            'reproduced':response.status_code==502 and old.read_text(encoding='utf-8')=='REPLACEMENT'}

    async def blocking_probe():
        class File:
            filename='temporary.md'
            async def read(self):return b'Example'
        kb=Mock()
        kb.ingest.side_effect=lambda **kwargs:time.sleep(.2) or {'ok':True}
        async def heartbeat():
            start=time.perf_counter();await asyncio.sleep(.01)
            return time.perf_counter()-start
        with patch('app.main.kb',return_value=kb):
            delay,_=await asyncio.gather(heartbeat(),upload(File()))
        return {'requested_heartbeat_ms':10,'observed_heartbeat_ms':round(delay*1000,2),'simulated_ingest_ms':200,'reproduced':delay>.15}
    results['upload_blocks_event_loop']=asyncio.run(blocking_probe())

    metadata=DocumentLoader.metadata_for('new_unreviewed.md',{})
    results['new_document_auto_approved']={'status':metadata['status'],'approved_by':metadata['approved_by'],
         'reproduced':metadata['status']=='approved' and metadata['approved_by']=='HR'}

    kb=HRKnowledgeBase.__new__(HRKnowledgeBase);kb.client=Mock();kb.fallback_client=None
    fact=GraphFact('Annual leave','HAS_DURATION','12 days','policy.md','Annual leave is 12 days.',
        evidence='Employees receive 12 days of annual leave.')
    kb.search_graph=Mock(return_value=[fact])
    model_text='Bạn được 999 ngày phép [99].'
    model_response=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=model_text))])
    with patch('app.rag.service.complete',return_value=(model_response,{})) as complete:
        response=kb.answer('How many annual leave days can I take?')
    results['invalid_claim_and_citation_returned']={'model_output':model_text,'returned':response['answer'],
        'source_count':len(response['sources']),'answer_mode':response['retrieval']['answer_mode'],
        'mock_model_called':complete.call_count==1,'reproduced':response['answer']==model_text}
    results['primary_graph_unchanged']=before==Neo4jStore.fingerprint()
    results['graph_fingerprint']=before
    (OUT/'probes.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False))
    assert all(r['reproduced'] for r in results.values() if isinstance(r,dict) and 'reproduced' in r)
    assert results['primary_graph_unchanged']


if __name__=='__main__':
    try:run()
    finally:Neo4jStore.close()
