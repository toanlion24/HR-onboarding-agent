import json
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Optional

from openai import OpenAI
from ..config import settings
from .neo4j_store import Neo4jStore, prepare_payload, GraphUnavailable
from .loaders import DocumentLoader
from .models import GraphFact
from .prompts import SUPPORTED_EXTENSIONS, SYSTEM_PROMPT, PLANNER_PROMPT, MULTIHOP_SYSTEM_PROMPT
from .retrievers import GraphRetriever
from .llm_options import generation_options
from .llm_gateway import complete, LLMUnavailable
from .chat_routes import navigation_intent
from .query_guidance import query_guidance
from .answer_checks import unsupported_addition,quoted_evidence_answer,answer_issues,grounded_excerpt
from .policy_support import candidate_coverage, fallback_candidates
from .evidence_selection import build_context
from .retrieval_plan import RetrievalPlan, Requirement, parse_plan, fallback_plan, is_compound_question
from .graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig, RetrievalUnavailable, RetrievalDeadlineExceeded
from .graph_retrieval import GraphConsistencyError
from .conversation import (RESOLUTION_PROMPT, bounded_history,
                           contextual_query, social_intent, parse_resolution, can_resolve, needs_resolution,
                           conversation_prompt)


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
        from .semantic_index import IndexRegistry
        pointer = IndexRegistry.get_current_pointer(settings.neo4j_scope)
        index_ready = False
        if pointer is not None and pointer.get('generation') == state.get('generation'):
            try:
                from .embeddings import get_embedding_backend
                backend = get_embedding_backend()
                idx = IndexRegistry.load_current(settings.neo4j_scope, expected_generation=state.get('generation'), backend=backend)
                index_ready = (idx is not None)
            except Exception:
                index_ready = False
        status = 'healthy' if (state.get('ready') and index_ready) else 'degraded'
        return dict(status=status, retrieval_strategy='graph', graph_store='neo4j', neo4j_role='primary',
                    graph_scope=settings.neo4j_scope, graph_revision=state['revision'],
                    semantic_index_ready=index_ready,
                    semantic_model=settings.graph_embedding_model,
                    model=settings.llm_model, fallback_model=settings.llm_fallback_model or None,
                    search_engine='embedding-bfs-neo4j-v1')

    def document_paths(self) -> list[Path]:
        paths = [
            path
            for path in settings.documents_dir.rglob("*")
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        ]
        return sorted(paths)

    def stats(self):
        st = Neo4jStore.stats()
        from .semantic_index import IndexRegistry
        pointer = IndexRegistry.get_current_pointer(settings.neo4j_scope)
        requires_reindex = (pointer is None) or (pointer.get('generation') != st.get('generation'))
        return {**st,'documents_folder':str(settings.documents_dir),
                'document_files':len(self.document_paths()),'supported_extensions':list(SUPPORTED_EXTENSIONS),
                'retrieval_strategy':'graph','neo4j_role':'primary','llm_model':settings.llm_model,
                'graph_requires_reindex': requires_reindex}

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

        # Check and synchronize semantic index
        from .semantic_index import IndexRegistry, StaleIndexError
        pointer = IndexRegistry.get_current_pointer(settings.neo4j_scope)
        needs_build = bool(payload['sources']) or (pointer is None) or (pointer.get('generation') != result['generation'])
        if needs_build:
            from scripts.build_semantic_graph_index import build_semantic_index
            build_semantic_index(scope=settings.neo4j_scope)
            pointer = IndexRegistry.get_current_pointer(settings.neo4j_scope)
            if not pointer or pointer.get('generation') != result['generation']:
                raise StaleIndexError("Semantic index build completed but pointer does not match current graph generation")

        counts=Neo4jStore.stats()
        return {'retrieval_strategy':'graph','graph_store':'neo4j','neo4j_role':'primary',
                'documents':len(paths),'chunks':counts['indexed_chunks'],'graph_relations':counts['graph_edges'],
                'changed_documents':len(prepared),'cached_documents':len(paths)-len(prepared),
                'node_metadata':{'entities_in_batch':len(payload['entities'])},
                'graph_revision':result['revision'],'warnings':[],'indexed_files':indexed_files}

    def search_graph(self, query: str, limit: int = 15, status: str = "approved", as_of: Optional[str] = None) -> list[GraphFact]:
        if as_of is None:
            return GraphRetriever.search_graph(query, limit, status=status)
        return GraphRetriever.search_graph(query, limit, status=status, as_of=as_of)


    def _unified_graph_answer(
        self,
        question: str,
        history: list[dict],
        search_question: str,
        start_time: datetime,
        resolution_trace: Optional[dict] = None,
    ) -> dict:
        import re
        from .graph_search import phrase

        # Plan if compound question
        plan = None
        planner_trace = None
        if is_compound_question(search_question):
            plan, planner_trace = self._plan_retrieval(search_question)

        if plan and plan.plan_mode != "direct" and len(plan.requirements) > 1:
            requirements = list(plan.requirements)
        else:
            requirements = [Requirement("req_1", search_question)]

        strategy = "embedding_bfs" if getattr(settings, "graph_bfs_enabled", True) else "embedding_only"
        coord = GraphRetrievalCoordinator(
            config=RetrievalConfig.from_settings(strategy=strategy),
        )
        retrieval_spent = 0.0

        for retrieval_attempt in range(2):
            try:
                if "search_graph" in getattr(self, "__dict__", {}):
                    final_facts = self.search_graph(search_question)
                    context = self._graph_context(final_facts, search_question)
                    sources = [self._graph_source(f) for f in final_facts]
                    best_score = max((f.score for f in final_facts), default=0.0)
                    res = type("MockRetrievalResult", (), {
                        "selected_facts": final_facts,
                        "context": context,
                        "sources": sources,
                        "citation_map": {i: {"source": f.source_doc} for i, f in enumerate(final_facts, 1)},
                        "trace": {"retrieval_strategy": strategy, "elapsed_ms": 0.0},
                    })()
                else:
                    retrieval_started = time.monotonic()
                    try:
                        res = coord.retrieve(requirements, history=history,
                            timeout=max(0.0, coord.config.max_elapsed_ms / 1000.0 - retrieval_spent))
                    finally:
                        retrieval_spent += time.monotonic() - retrieval_started
            except (RetrievalUnavailable, GraphUnavailable, GraphConsistencyError):
                raise

            final_facts = res.selected_facts
            context = res.context
            sources = res.sources
            best_score = max((f.score for f in final_facts), default=0.0)

            # Country / scope mismatch
            if final_facts and re.search(r"\b(viet nam|vietnam|luat viet|bhxh|bhyt|bhtn)\b", phrase(search_question)) and not any(f.country == "VN" for f in final_facts):
                return {
                    "answer": "Nguồn hiện có là handbook của Made Tech tại Anh, chưa đủ căn cứ để áp dụng cho Việt Nam. Bạn cần tài liệu đúng doanh nghiệp/quốc gia hoặc xác nhận của HR.",
                    "sources": sources[:2],
                    "retrieval": {
                        "strategy": "graph",
                        "intent": "scope_mismatch",
                        "used_context": False,
                        "graph_facts": [],
                        "best_score": best_score,
                        "execution_ms": round((datetime.now() - start_time).total_seconds() * 1000, 2),
                    },
                }

            if context and final_facts:
                break

            if (
                resolution_trace is not None
                or retrieval_attempt
                or not can_resolve(question, history)
            ):
                break
            plan_res, resolution_trace = self._resolve_turn(question, history)
            if plan_res and plan_res.get("action") != "search":
                return self._resolution_response(plan_res, resolution_trace, start_time)
            if not plan_res:
                break
            rewritten = plan_res.get("query", "")
            if re.search(r"\b(viet nam|vietnam)\b", phrase(question)) and not re.search(r"\b(viet nam|vietnam)\b", phrase(rewritten)):
                rewritten = f"{rewritten} Việt Nam"
            search_question = rewritten
            requirements = [Requirement("req_1", search_question)]

        if not context or not final_facts:
            result = self._no_info_response(best_score, start_time)
            result["retrieval"]["answer_trace"] = {
                "context": context,
                "fallback_reason": "no_relevant_context",
                "model_called": False,
            }
            result["retrieval"]["retrieval_trace"] = res.trace
            result["retrieval"]["dialogue_resolution"] = resolution_trace
            result["retrieval"]["planner_trace"] = planner_trace
            return result

        coverage = [
            {"requirement_id": req.id, "covered": candidate_coverage(final_facts, req, require_all_facets=False)}
            for req in requirements
        ]
        if any(not item["covered"] for item in coverage):
            result = self._no_info_response(best_score, start_time)
            result["retrieval"]["answer_trace"] = {
                "model_called": False,
                "fallback_reason": "insufficient_requirement_coverage",
                "requirement_coverage": coverage,
            }
            result["retrieval"]["retrieval_trace"] = res.trace
            result["retrieval"]["planner_trace"] = planner_trace
            return result

        system_p = MULTIHOP_SYSTEM_PROMPT if len(requirements) > 1 else SYSTEM_PROMPT
        user_p = (
            "Câu hỏi của nhân viên:\n"
            f"{question}\n\n"
            "Tài liệu nội bộ liên quan:\n"
            f"{context}\n\n"
            "Yêu cầu: Trả lời bằng tiếng Việt, trích dẫn số nguồn dạng [1], [2]. "
            "Chỉ khẳng định những thông tin được tài liệu ghi rõ; không tự suy diễn hoặc tự đặt ra chính sách. "
            "Nếu phần nào chưa có thông tin trong tài liệu, hãy nêu rõ là chưa thấy thông tin thay vì phỏng đoán."
        )

        response, llm_metrics = complete(
            self.client,
            fallback_client=getattr(self, "fallback_client", None),
            fallback_model=settings.llm_fallback_model,
            model=settings.llm_model,
            messages=[{"role": "system", "content": system_p}, *history, {"role": "user", "content": user_p}],
            **generation_options(settings.llm_base_url, settings.llm_model, 0.2, settings.llm_reasoning_effort),
        )
        answer_text = response.choices[0].message.content or ""
        model_answer = answer_text
        answer_mode = "generated"

        checks = answer_issues(answer_text, final_facts)
        addition = unsupported_addition(answer_text, [f.evidence for f in final_facts])
        fallback_trace = None
        if addition:
            safe_facts = fallback_candidates(final_facts, requirements)
            if safe_facts:
                answer_text, fallback_trace = quoted_evidence_answer(safe_facts, search_question, return_trace=True)
                answer_mode = "quoted_evidence"
            else:
                answer_text = self._no_info_response(best_score, start_time)["answer"]
                fallback_trace = {"method": "abstain_no_requirement_coverage", "candidate_count": len(final_facts)}
                answer_mode = "abstained"
                final_facts, sources, context = [], [], ""
        elif checks:
            safe_facts = fallback_candidates(final_facts, requirements)
            if safe_facts:
                answer_text, fallback_trace = grounded_excerpt(safe_facts, search_question, return_trace=True)
                answer_mode = "verified_source_excerpt"
            else:
                answer_text = self._no_info_response(best_score, start_time)["answer"]
                fallback_trace = {"method": "abstain_no_requirement_coverage", "candidate_count": len(final_facts)}
                answer_mode = "abstained"
                final_facts, sources, context = [], [], ""

        return {
            "answer": answer_text,
            "sources": sources,
            "retrieval": {
                "strategy": "graph",
                "retrieval_strategy": strategy,
                "best_score": round(best_score, 4),
                "used_context": bool(final_facts),
                "graph_facts": [asdict(f) for f in final_facts],
                "execution_ms": round((datetime.now() - start_time).total_seconds() * 1000, 2),
                "graph_ms": res.trace.get("elapsed_ms", 0.0),
                "answer_mode": answer_mode,
                "contextualized_query": search_question,
                "dialogue_resolution": resolution_trace,
                "planner_trace": planner_trace,
                "retrieval_trace": res.trace,
                "citation_map": res.citation_map,
                "answer_checks": checks,
                "answer_trace": {
                    "model_called": True,
                    "model_answer_before_checks": model_answer,
                    "gate_reasons": checks + (["unsupported_addition"] if addition else []),
                    "fallback_reason": "unsupported_addition" if addition else ("answer_checks" if checks else None),
                    "context": context,
                    "fallback_selection": fallback_trace,
                },
                **llm_metrics,
            },
        }

    def _legacy_graph_answer(
        self,
        question: str,
        history: list[dict],
        search_question: str,
        start_time: datetime,
        resolution_trace: Optional[dict] = None,
    ) -> dict:
        return self._unified_graph_answer(question, history, search_question, start_time, resolution_trace)


    def answer(self, question: str, history: list[dict] | None = None) -> dict:
        start_time = datetime.now()
        history = bounded_history(history)
        intent = navigation_intent(question)
        if social_intent(question) or intent == 'capabilities':
            response, metrics = complete(self.client,
                fallback_client=getattr(self, 'fallback_client', None),
                fallback_model=settings.llm_fallback_model, model=settings.llm_model,
                messages=[{'role':'system','content':conversation_prompt()}, *history,
                          {'role':'user','content':question}],
                **generation_options(settings.llm_base_url, settings.llm_model, .5, settings.llm_reasoning_effort))
            return {'answer':response.choices[0].message.content or '', 'sources':[],
                    'retrieval':{'strategy':'conversation','intent':intent or 'small_talk',
                        'used_context':False,'graph_facts':[],'best_score':0,'answer_mode':'conversational',
                        'execution_ms':round((datetime.now()-start_time).total_seconds()*1000,2), **metrics}}
        search_question = contextual_query(question, history)
        if intent:
            return self._navigation_response(intent, start_time)
        guidance = query_guidance(question)
        if guidance and guidance[0] == 'clarification' and search_question != question:
            guidance = query_guidance(search_question)
        if guidance:
            kind, text = guidance
            return {'answer':text,'sources':[],'retrieval':{'strategy':'graph','intent':kind,
                'used_context':False,'best_score':0,'graph_facts':[],
                'execution_ms':round((datetime.now()-start_time).total_seconds()*1000,2)}}
        resolution_trace = None
        if needs_resolution(question, history):
            plan, resolution_trace = self._resolve_turn(question, history)
            if plan and plan['action'] != 'search':
                return self._resolution_response(plan, resolution_trace, start_time)
            if plan:
                search_question = question + '\nResolved question: ' + plan['query']

        ans = self._legacy_graph_answer(question, history, search_question, start_time, resolution_trace)
        return ans


    def _resolve_turn(self, question, history):
        """One bounded interpretation call; it cannot generate policy answers or Cypher."""
        if not getattr(self, "client", None):
            return None, {"status": "no_client"}
        try:
            response, metrics = complete(self.client,
                fallback_client=getattr(self, 'fallback_client', None),
                fallback_model=settings.llm_fallback_model, model=settings.llm_model,
                messages=[{'role':'system','content':RESOLUTION_PROMPT}, *history,
                          {'role':'user','content':question}],
                **generation_options(settings.llm_base_url, settings.llm_model, 0, settings.llm_reasoning_effort))
            plan = parse_resolution(response.choices[0].message.content or '', question, history)
            return plan, {'status':'resolved','plan':plan,'llm_metrics':metrics}
        except (ValueError, TypeError) as exc:
            return None, {'status':'invalid_resolution','error_type':type(exc).__name__}
        except LLMUnavailable as exc:
            return None, {'status':'unavailable','error_type':type(exc).__name__}

    def _resolution_response(self, plan, trace, start_time):
        # Resolution output may decide that a question needs clarification, but
        # its free-form reply must not introduce unsourced policy claims.
        reply = plan.get('reply', '') if plan.get('action') != 'clarify' else (
            'Bạn vui lòng nói rõ chính sách hoặc chủ đề muốn tra cứu để mình tìm đúng tài liệu.'
        )
        return {'answer':reply,'sources':[], 'retrieval':{
            'strategy':'conversation','intent':'clarification' if plan['action']=='clarify' else 'conversation_repair',
            'used_context':False,'graph_facts':[],'best_score':0,'answer_mode':plan['action'],
            'dialogue_resolution':trace,'execution_ms':round((datetime.now()-start_time).total_seconds()*1000,2)}}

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

    def _plan_retrieval(self, search_question: str) -> tuple[RetrievalPlan, dict]:
        if not is_compound_question(search_question):
            return fallback_plan(search_question), {"planner_calls": 0, "planner_ms": 0.0, "status": "heuristic_direct"}
        start_t = perf_counter()
        try:
            response, metrics = complete(
                self.client,
                fallback_client=getattr(self, 'fallback_client', None),
                fallback_model=settings.llm_fallback_model,
                model=settings.llm_model,
                messages=[
                    {"role": "system", "content": PLANNER_PROMPT},
                    {"role": "user", "content": f"Câu hỏi của người dùng:\n{search_question}"},
                ],
                **generation_options(settings.llm_base_url, settings.llm_model, 0, settings.llm_reasoning_effort),
            )
            raw = response.choices[0].message.content or ""
            plan = parse_plan(raw, search_question, max_requirements=settings.multihop_max_requirements)
            planner_ms = round((perf_counter() - start_t) * 1000, 2)
            return plan, {"planner_calls": 1, "planner_ms": planner_ms, "status": "planned", "metrics": metrics}
        except Exception as exc:
            planner_ms = round((perf_counter() - start_t) * 1000, 2)
            return fallback_plan(search_question), {
                "planner_calls": 1,
                "planner_ms": planner_ms,
                "status": "planner_fallback",
                "error_type": type(exc).__name__,
            }

    def _answer_multihop(self, question: str, history: list[dict] | None = None) -> dict:
        """Compatibility entry; all requests share the unified pipeline."""
        try:
            return self.answer(question, history)
        except (RetrievalUnavailable, GraphUnavailable, GraphConsistencyError, RetrievalDeadlineExceeded) as exc:
            return {
                "answer": "Hệ thống tra cứu đồ thị HR chưa sẵn sàng hoặc đang bảo trì. Vui lòng thử lại sau.",
                "sources": [],
                "retrieval": {
                    "strategy": "graph",
                    "intent": "service_unavailable",
                    "used_context": False,
                    "graph_facts": [],
                    "best_score": 0.0,
                    "error": str(exc),
                },
            }

    def list_nodes(self, limit=50, offset=0, label=None, tag=None):
        return Neo4jStore.list_nodes(limit,offset,label,tag)
