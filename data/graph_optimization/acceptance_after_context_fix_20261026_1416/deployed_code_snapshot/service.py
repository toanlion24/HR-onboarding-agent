import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from time import perf_counter

from openai import OpenAI
from ..config import settings
from .neo4j_store import Neo4jStore, prepare_payload
from .loaders import DocumentLoader
from .models import GraphFact
from .prompts import SUPPORTED_EXTENSIONS, SYSTEM_PROMPT
from .retrievers import GraphRetriever
from .llm_options import generation_options
from .llm_gateway import complete
from .chat_routes import navigation_intent
from .query_guidance import query_guidance
from .answer_checks import unsupported_addition,quoted_evidence_answer,answer_issues,grounded_excerpt
from .evidence_selection import adjacent_facts, build_context


class HRKnowledgeBase:
    def __init__(self):
        settings.data_dir.mkdir(parents=True,exist_ok=True)
        settings.documents_dir.mkdir(parents=True,exist_ok=True)
        Neo4jStore.ensure_schema()
        self.client = OpenAI(base_url=settings.llm_base_url,api_key=settings.api_key,timeout=settings.llm_request_timeout,max_retries=0)
        self.fallback_client = (OpenAI(base_url=settings.llm_fallback_base_url,
            api_key=settings.llm_fallback_api_key, timeout=settings.llm_request_timeout, max_retries=0)
            if settings.llm_fallback_base_url else None)

    def health(self):
        state = Neo4jStore.state()
        return dict(status='healthy',retrieval_strategy='graph',graph_store='neo4j',neo4j_role='primary',
                    graph_scope=settings.neo4j_scope,graph_revision=state['revision'],
                    model=settings.llm_model, fallback_model=settings.llm_fallback_model or None,
                    search_engine='graph-neo4j-ranked-v4')

    def document_paths(self) -> list[Path]:
        paths = [
            path
            for path in settings.documents_dir.rglob("*")
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        ]
        return sorted(paths)

    def stats(self):
        return {**Neo4jStore.stats(),'documents_folder':str(settings.documents_dir),
                'document_files':len(self.document_paths()),'supported_extensions':list(SUPPORTED_EXTENSIONS),
                'retrieval_strategy':'graph','neo4j_role':'primary','llm_model':settings.llm_model}

    def ingest(self, reset=True):
        from .ingestion import INGEST_LOCK,recover_uploads
        with INGEST_LOCK:
            recover_uploads()
            return self._ingest_changed(reset)

    def _ingest_changed(self, reset=True):
        # Extract every document before opening the publishing transaction.
        states = Neo4jStore.query('MATCH (s:GraphState {scope:$scope}) RETURN s.generation AS generation')
        generation = states[0]['generation'] if states else None
        paths = self.document_paths()
        if not paths:
            raise ValueError("No supported documents found; existing index preserved")
        manifest = DocumentLoader.load_metadata_manifest()
        entity_metadata = DocumentLoader.load_entity_metadata_manifest()
        prepared = []
        indexed_files = []
        import hashlib
        from .ingestion import extract_cached
        existing={r['source']:r for r in Neo4jStore.query('''MATCH (d:HRGraphV2:Document {scope:$scope})
            RETURN d.source AS source,d.source_sha256 AS digest,d.metadata_fingerprint AS metadata_fingerprint,
                   d.version AS version''')}
        for path in paths:
            source = path.relative_to(settings.documents_dir).as_posix()
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            metadata=DocumentLoader.metadata_for(source,manifest)
            if metadata.get('approval_sha256') and metadata['approval_sha256']!=digest:
                metadata.update(status='draft',approved_by='')
            old=existing.get(source,{})
            if old.get('digest') and old['digest']!=digest and old.get('version')==metadata['version']:
                metadata['version']='content-'+digest[:16]
            signature=hashlib.sha256(json.dumps(metadata,sort_keys=True).encode()).hexdigest()
            if old.get('digest')==digest and old.get('metadata_fingerprint')==signature:
                indexed_files.append({'source':source,'cached':True});continue
            document = DocumentLoader.load_document(path, {source:metadata})
            if not document.chunks:
                raise ValueError(f"No readable text in {source}; existing index preserved")
            facts = extract_cached(self.client, document, source)
            prepared.append((source, document, facts))
            from .jobs import report_progress
            report_progress(source=source,completed=len(indexed_files)+1,total=len(paths))
            indexed_files.append({"source": source, "title": document.title,
                                  "file_type": document.file_type, "chunks": len(document.chunks),
                                  "graph_relations": len(facts), "metadata": document.metadata,
                                  "warning": "No explicit graph facts extracted" if not facts else None})

        manifest_values = entity_metadata
        payload = prepare_payload(prepared,manifest_values)
        for d in payload['documents']:
            path=settings.documents_dir/d['source']
            d['source_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
            d['metadata_fingerprint']=hashlib.sha256(json.dumps(
                next(doc.metadata for source,doc,_ in prepared if source==d['source']),sort_keys=True).encode()).hexdigest()
        if reset:payload['sources']=sorted(set(payload['sources']) | (set(existing)-{p.relative_to(settings.documents_dir).as_posix() for p in paths}))
        result = (Neo4jStore.publish(payload,reset=False,expected_generation=generation)
                  if payload['sources'] else Neo4jStore.state())
        counts=Neo4jStore.stats()
        return {'retrieval_strategy':'graph','graph_store':'neo4j','neo4j_role':'primary',
                'documents':len(paths),'chunks':counts['indexed_chunks'],'graph_relations':counts['graph_edges'],
                'changed_documents':len(prepared),'cached_documents':len(paths)-len(prepared),
                'node_metadata':{'entities_in_batch':len(payload['entities'])},
                'graph_revision':result['revision'],'warnings':[],'indexed_files':indexed_files}

    def search_graph(self, query: str, limit: int = 15, status: str = "approved") -> list[GraphFact]:
        return GraphRetriever.search_graph(query, limit, status=status)

    def answer(self, question: str) -> dict:
        start_time = datetime.now()
        intent = navigation_intent(question)
        if intent:
            return self._navigation_response(intent, start_time)
        guidance=query_guidance(question)
        if guidance:
            kind,text=guidance
            return {'answer':text,'sources':[],'retrieval':{'strategy':'graph','intent':kind,
                'used_context':False,'best_score':0,'graph_facts':[],
                'execution_ms':round((datetime.now()-start_time).total_seconds()*1000,2)}}
        search_started = perf_counter()
        graph_facts = self.search_graph(question)
        graph_ms = round((perf_counter() - search_started) * 1000, 2)
        best_score = max((f.score for f in graph_facts), default=0.0)
        if not graph_facts:
            return self._no_info_response(best_score, start_time)
        import re
        from .graph_search import phrase
        if re.search(r'\b(viet nam|vietnam|luat viet|bhxh|bhyt|bhtn)\b',phrase(question)) and not any(f.country=='VN' for f in graph_facts):
            return {'answer':'Nguồn hiện có là handbook của Made Tech tại Anh, chưa đủ căn cứ để áp dụng cho Việt Nam. Bạn cần tài liệu đúng doanh nghiệp/quốc gia hoặc xác nhận của HR.',
                    'sources':[self._graph_source(f) for f in graph_facts[:2]],
                    'retrieval':{'strategy':'graph','intent':'scope_mismatch','used_context':False,'graph_facts':[],
                                 'graph_ms':graph_ms,'best_score':best_score}}
        graph_facts, neighbour_trace = adjacent_facts(graph_facts, question, query=Neo4jStore.query)
        context, context_trace = build_context(graph_facts, question)
        context_trace['neighbours'] = neighbour_trace
        if not context:
            result = self._no_info_response(best_score, start_time)
            result['retrieval']['answer_trace'] = {'context': context_trace,
                'fallback_reason': 'no_relevant_context', 'model_called': False}
            return result
        sources = [self._graph_source(f) for f in graph_facts]

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Câu hỏi của nhân viên:\n"
                    f"{question}\n\n"
                    "Tài liệu nội bộ liên quan:\n"
                    f"{context}\n\n"
                    "Yêu cầu định dạng câu trả lời: chỉ dùng tiếng Việt (trừ tên riêng), "
                    "trích nguồn bằng [1], [2]; mặc định tối đa 5 câu. "
                    "Nêu rõ phạm vi của con số khác nhau giữa các nguồn; "
                    "không tự khẳng định nguồn nào mới hơn hoặc đầy đủ hơn. "
                    "Không tự suy ra quan hệ bao gồm/loại trừ giữa các con số. "
                    "Nếu nguồn chưa nói rõ phạm vi, nêu rằng chưa đủ thông tin để đối chiếu "
                    "và cần HR xác nhận, thay vì tự giải thích sự chênh lệch."
                ),
            },
        ]
        response, llm_metrics = complete(self.client,
            fallback_client=getattr(self, 'fallback_client', None),
            fallback_model=settings.llm_fallback_model,
            model=settings.llm_model,
            messages=messages,
            **generation_options(settings.llm_base_url, settings.llm_model, .2, settings.llm_reasoning_effort),
        )
        answer_text = response.choices[0].message.content or ""
        model_answer = answer_text
        answer_mode='generated'
        checks=answer_issues(answer_text,graph_facts)
        addition = unsupported_addition(answer_text,[f.evidence for f in graph_facts])
        fallback_trace = None
        if addition:
            answer_text,fallback_trace=quoted_evidence_answer(graph_facts,question,return_trace=True)
            answer_mode='quoted_evidence'
        elif checks:
            answer_text,fallback_trace=grounded_excerpt(graph_facts,question,return_trace=True)
            answer_mode='verified_source_excerpt'

        return {
            "answer": answer_text,
            "sources": sources,
            "retrieval": {
                "strategy": "graph",
                "best_score": round(best_score, 4),
                "used_context": True,
                "graph_facts": [asdict(f) for f in graph_facts],
                "execution_ms": round((datetime.now() - start_time).total_seconds() * 1000, 2),
                "graph_ms": graph_ms,
                "answer_mode":answer_mode,
                "answer_checks":checks,
                "answer_trace": {
                    "model_called": True,
                    "model_answer_before_checks": model_answer,
                    "gate_reasons": checks + (['unsupported_addition'] if addition else []),
                    "fallback_reason": 'unsupported_addition' if addition else ('answer_checks' if checks else None),
                    "context": context_trace,
                    "fallback_selection": fallback_trace,
                },
                **llm_metrics,
            },
        }

    def _no_info_response(
        self,
        best_score: float,
        start_time: datetime,
    ) -> dict:
        return {
            "answer": (
                "Mình chưa tìm được bằng chứng phù hợp với câu hỏi này trong hệ thống. "
                "Bạn thử nêu rõ chủ đề hoặc tên chính sách, ví dụ: nghỉ phép, nghỉ ốm, "
                "Cycle to Work. Bạn cũng có thể hỏi ‘Trong tài liệu có những gì?’ "
                "để xem mục lục, hoặc liên hệ HR nếu cần xác nhận."
            ),
            "sources": [],
            "retrieval": {
                "strategy": "graph",
                "best_score": round(best_score, 4),
                "used_context": False,
                "graph_facts": [],
                "execution_ms": round((datetime.now() - start_time).total_seconds() * 1000, 2),
            },
        }

    def _navigation_response(self, intent, start_time):
        sources = []
        if intent == 'capabilities':
            text = (
                "Mình có thể tra cứu chính sách HR và onboarding từ tài liệu nội bộ, "
                "trả lời câu hỏi cụ thể kèm nguồn, và liệt kê tài liệu đang có.\n\n"
                "Mình không thực hiện đăng ký nghỉ, chỉnh sửa hồ sơ nhân sự hay phê duyệt yêu cầu; "
                "không tự đặt ra chính sách hoặc trả lời chắc chắn khi thiếu bằng chứng.\n\n"
                "Bạn có thể hỏi: ‘Xin nghỉ một ngày phải báo trước bao lâu?’ "
                "hoặc ‘Trong tài liệu có những gì?’"
            )
        else:
            documents = Neo4jStore.query('''MATCH (d:HRGraphV2:Document {scope:$scope,status:'approved'})
                WHERE EXISTS { MATCH (d)-[:CONTAINS]->(c:HRGraphV2:Chunk)
                    WHERE c.scope=$scope AND c.status='approved' AND c.version=d.version }
                WITH d.source AS source, collect(d) AS versions
                WHERE size(versions)=1
                WITH versions[0] AS d
                RETURN d.source AS source,d.title AS title,d.file_type AS file_type,d.version AS version
                ORDER BY source''')
            if intent == 'policy_catalog':
                documents = [d for d in documents if '/policy/' in d['source']]
            if not documents:
                text = "Hiện chưa có tài liệu đã duyệt phù hợp để liệt kê trong graph."
            else:
                sample = documents[:12]
                sources = [{**d, 'citation': 'Mục lục tài liệu', 'status': 'approved'} for d in sample]
                label = 'trong nhóm chính sách' if intent == 'policy_catalog' else 'trong hệ thống'
                text = f"Có {len(documents)} tài liệu đã duyệt {label}. Đây là mục lục, chưa phải bản tóm tắt các quy định:\n\n"
                text += '\n'.join(f"- {d['title']} [{i}]" for i,d in enumerate(sample, 1))
                if len(documents) > len(sample):
                    text += f"\n\nĐang hiển thị {len(sample)}/{len(documents)} tài liệu."
                text += "\n\nBạn muốn xem nội dung tài liệu hoặc hỏi về chính sách nào?"
        return {'answer': text, 'sources': sources, 'retrieval': {
            'strategy': 'graph', 'intent': intent, 'used_context': bool(sources),
            'graph_facts': [], 'best_score': 0,
            'execution_ms': round((datetime.now()-start_time).total_seconds()*1000,2)}}

    def _graph_context(self, facts: list[GraphFact], question: str = '') -> str:
        return build_context(facts, question)[0]

    def _graph_source(self, fact: GraphFact) -> dict:
        return {"source": fact.source_doc, "title": fact.fact, "file_type": "graph",
                "citation": fact.citation, "chunk_index": fact.chunk_index,
                "language": fact.language, "country": fact.country,
                "policy_type": fact.policy_type, "legal_review_status": fact.legal_review_status,
                "rule_basis": fact.rule_basis,
                "organization":fact.organization,"evidence_kind":fact.evidence_kind,"review_status":fact.review_status,
                "document_id": fact.document_id, "chunk_id": fact.chunk_id,
                "department": fact.department, "version": fact.version,
                "status": fact.status, "score": round(fact.score, 4),
                "entities": {
                    "source": {"id": fact.source_entity_id, "name": fact.source_node, "metadata": fact.source_metadata},
                    "target": {"id": fact.target_entity_id, "name": fact.target_node, "metadata": fact.target_metadata}},
                "evidence": fact.evidence, "chunk_context":fact.chunk_context,"qualifiers": fact.qualifiers}

    def list_nodes(self, limit=50, offset=0, label=None, tag=None):
        return Neo4jStore.list_nodes(limit,offset,label,tag)
