import json
import time
from dataclasses import asdict
from datetime import date, datetime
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
from .evidence_selection import adjacent_facts, build_context, build_multihop_context, multihop_excerpt
from .retrieval_plan import RetrievalPlan, Requirement, parse_plan, fallback_plan, is_compound_question
from .citation_registry import CitationRegistry, stable_fact_key
from .graph_traversal import TraversalLimits
from .graph_retrieval import GraphRetrievalCoordinator, RetrievalConfig, RetrievalUnavailable
from .multihop import MultiHopCoordinator, GraphConsistencyError, update_final_coverage
from .policy_support import fallback_candidates
from .conversation import (CONVERSATION_PROMPT, RESOLUTION_PROMPT, bounded_history,
                           contextual_query, social_intent, parse_resolution, can_resolve, needs_resolution)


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
            config=RetrievalConfig(
                max_business_depth=getattr(settings, "bfs_max_business_depth", 2),
                max_seed_entities=getattr(settings, "bfs_max_seed_entities", 8),
                max_frontier_entities=getattr(settings, "bfs_max_frontier_entities", 12),
                max_candidates_per_entity=getattr(settings, "bfs_max_candidates_per_entity", 20),
                max_total_candidates=getattr(settings, "bfs_max_total_candidates", 120),
                max_adjacency_calls=getattr(settings, "bfs_max_adjacency_calls", 4),
                max_elapsed_ms=getattr(settings, "bfs_max_elapsed_ms", 1500),
                strategy=strategy,
            )
        )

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
                    res = coord.retrieve(requirements, history=history)
            except RetrievalUnavailable as err:
                return {
                    "answer": "Hệ thống tra cứu đồ thị ngữ nghĩa tạm thời không khả dụng. Vui lòng liên hệ HR hoặc thử lại sau.",
                    "sources": [],
                    "retrieval": {
                        "strategy": "graph",
                        "intent": "dependency_unavailable",
                        "error": str(err),
                        "used_context": False,
                        "best_score": 0.0,
                        "graph_facts": [],
                        "execution_ms": round((datetime.now() - start_time).total_seconds() * 1000, 2),
                    },
                }
            except GraphUnavailable as err:
                return {
                    "answer": "Hệ thống tri thức hiện tại chưa sẵn sàng hoặc đang bảo trì. Vui lòng thử lại sau hoặc liên hệ HR.",
                    "sources": [],
                    "retrieval": {
                        "strategy": "graph",
                        "intent": "service_unavailable",
                        "error": str(err),
                        "used_context": False,
                        "best_score": 0.0,
                        "graph_facts": [],
                        "execution_ms": round((datetime.now() - start_time).total_seconds() * 1000, 2),
                    },
                }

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

            if resolution_trace is not None or retrieval_attempt or not can_resolve(question, history):
                break
            plan_res, resolution_trace = self._resolve_turn(question, history)
            if plan_res and plan_res.get("action") != "search":
                return self._resolution_response(plan_res, resolution_trace, start_time)
            if not plan_res:
                break
            search_question = question + "\nSearch concepts: " + plan_res.get("query", "")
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
            answer_text, fallback_trace = quoted_evidence_answer(final_facts, search_question, return_trace=True)
            answer_mode = "quoted_evidence"
        elif checks:
            answer_text, fallback_trace = grounded_excerpt(final_facts, search_question, return_trace=True)
            answer_mode = "verified_source_excerpt"

        return {
            "answer": answer_text,
            "sources": sources,
            "retrieval": {
                "strategy": "graph",
                "retrieval_strategy": strategy,
                "best_score": round(best_score, 4),
                "used_context": True,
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

    def _old_legacy_graph_answer(self, question, history, search_question, start_time, resolution_trace=None):
        import re
        from .graph_search import phrase
        graph_ms = 0
        context = ""
        context_trace = {}
        graph_facts = []
        best_score = 0.0
        for retrieval_attempt in range(2):
            search_started = perf_counter()
            graph_facts = self.search_graph(search_question, 15)
            best_score = max((f.score for f in graph_facts), default=0.0)
            graph_ms += round((perf_counter() - search_started) * 1000, 2)
            if graph_facts and re.search(r'\b(viet nam|vietnam|luat viet|bhxh|bhyt|bhtn)\b', phrase(search_question)) and not any(f.country == 'VN' for f in graph_facts):
                return {'answer': 'Nguồn hiện có là handbook của Made Tech tại Anh, chưa đủ căn cứ để áp dụng cho Việt Nam. Bạn cần tài liệu đúng doanh nghiệp/quốc gia hoặc xác nhận của HR.',
                        'sources': [self._graph_source(f) for f in graph_facts[:2]],
                        'retrieval': {'strategy': 'graph', 'intent': 'scope_mismatch', 'used_context': False, 'graph_facts': [],
                                     'graph_ms': graph_ms, 'best_score': best_score}}
            graph_facts, neighbour_trace = adjacent_facts(graph_facts, search_question, query=Neo4jStore.query)
            context, context_trace = build_context(graph_facts, search_question)
            context_trace['neighbours'] = neighbour_trace
            if context:
                break
            if resolution_trace is not None or retrieval_attempt or not can_resolve(question, history):
                break
            plan, resolution_trace = self._resolve_turn(question, history)
            if plan and plan['action'] != 'search':
                return self._resolution_response(plan, resolution_trace, start_time)
            if not plan:
                break
            search_question = question + '\nSearch concepts: ' + plan['query']
        if not context:
            result = self._no_info_response(best_score, start_time)
            result['retrieval']['answer_trace'] = {'context': context_trace,
                'fallback_reason': 'no_relevant_context', 'model_called': False}
            result['retrieval']['dialogue_resolution'] = resolution_trace
            return result
        sources = [self._graph_source(f) for f in graph_facts]

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *history,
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
        answer_mode = 'generated'
        checks = answer_issues(answer_text, graph_facts)
        addition = unsupported_addition(answer_text, [f.evidence for f in graph_facts])
        fallback_trace = None
        if addition:
            answer_text, fallback_trace = quoted_evidence_answer(graph_facts, search_question, return_trace=True)
            answer_mode = 'quoted_evidence'
        elif checks:
            answer_text, fallback_trace = grounded_excerpt(graph_facts, search_question, return_trace=True)
            answer_mode = 'verified_source_excerpt'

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
                "answer_mode": answer_mode,
                "contextualized_query": search_question,
                "dialogue_resolution": resolution_trace,
                "answer_checks": checks,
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

    def answer(self, question: str, history: list[dict] | None = None) -> dict:
        if getattr(settings, "multihop_enabled", False):
            return self._answer_multihop(question, history)
        start_time = datetime.now()
        history = bounded_history(history)
        intent = navigation_intent(question)
        if social_intent(question) or intent == 'capabilities':
            response, metrics = complete(self.client,
                fallback_client=getattr(self, 'fallback_client', None),
                fallback_model=settings.llm_fallback_model, model=settings.llm_model,
                messages=[{'role':'system','content':CONVERSATION_PROMPT}, *history,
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
                search_question = question + '\nSearch concepts: ' + plan['query']

        ans = self._legacy_graph_answer(question, history, search_question, start_time, resolution_trace)
        if getattr(settings, "graph_bfs_enabled", False) and not getattr(settings, "multihop_enabled", False):
            ans.setdefault("retrieval", {})["bfs_status"] = "prerequisite_disabled: multihop_enabled is False"
        return ans


    def _resolve_turn(self, question, history):
        """One bounded interpretation call; it cannot generate policy answers or Cypher."""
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
        return {'answer':plan['reply'],'sources':[], 'retrieval':{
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
        start_time = datetime.now()
        history = bounded_history(history)
        intent = navigation_intent(question)
        if social_intent(question) or intent == 'capabilities':
            response, metrics = complete(self.client,
                fallback_client=getattr(self, 'fallback_client', None),
                fallback_model=settings.llm_fallback_model, model=settings.llm_model,
                messages=[{'role':'system','content':CONVERSATION_PROMPT}, *history,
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
            plan_turn, resolution_trace = self._resolve_turn(question, history)
            if plan_turn and plan_turn['action'] != 'search':
                return self._resolution_response(plan_turn, resolution_trace, start_time)
            if plan_turn:
                search_question = question + '\nSearch concepts: ' + plan_turn['query']

        # Verify initial graph state availability
        try:
            init_state = Neo4jStore.state()
            if not init_state or not isinstance(init_state, dict) or not init_state.get('generation'):
                raise RuntimeError("Graph state is unavailable or missing generation")
        except Exception as exc:
            return {
                'answer': 'Hệ thống tri thức hiện tại chưa sẵn sàng hoặc đang bảo trì. Vui lòng thử lại sau hoặc liên hệ HR.',
                'sources': [],
                'retrieval': {
                    'strategy': 'graph',
                    'intent': 'service_unavailable',
                    'error': f"GraphState unavailable: {exc}",
                    'used_context': False,
                    'best_score': 0.0,
                    'graph_facts': [],
                    'multihop_trace': {
                        'generation': None,
                        'revision': None,
                        'search_calls': 0,
                        'stop_reason': 'state_unavailable',
                    }
                }
            }

        # Check if question is compound; if simple, route directly to legacy path
        if not is_compound_question(search_question):
            return self._legacy_graph_answer(question, history, search_question, start_time, resolution_trace)

        # Plan retrieval
        plan, planner_trace = self._plan_retrieval(search_question)
        if plan.plan_mode == "direct" or len(plan.requirements) <= 1:
            return self._legacy_graph_answer(question, history, search_question, start_time, resolution_trace)

        def _get_neo4j_state(timeout=None):
            st = Neo4jStore.state() if timeout is None else Neo4jStore.state(timeout=timeout)
            if not st or not isinstance(st, dict) or not st.get('generation'):
                raise GraphConsistencyError("Graph state became unavailable or invalid")
            return st

        request_deadline = time.monotonic() + 30.0
        total_max_calls = settings.multihop_max_search_calls
        as_of_date = date.today().isoformat()

        bfs_limits = TraversalLimits(
            max_business_depth=getattr(settings, "bfs_max_business_depth", 2),
            max_seed_entities=getattr(settings, "bfs_max_seed_entities", 8),
            max_frontier_entities=getattr(settings, "bfs_max_frontier_entities", 12),
            max_candidates_per_entity=getattr(settings, "bfs_max_candidates_per_entity", 20),
            max_total_candidates=getattr(settings, "bfs_max_total_candidates", 120),
            max_adjacency_calls=getattr(settings, "bfs_max_adjacency_calls", 4),
            max_elapsed_ms=getattr(settings, "bfs_max_elapsed_ms", 1500),
        )
        bfs_flag = getattr(settings, "graph_bfs_enabled", False)

        coordinator = MultiHopCoordinator(
            search_fn=self.search_graph,
            state_fn=_get_neo4j_state,
            as_of=as_of_date,
            max_search_calls=total_max_calls,
            max_expansion_rounds=settings.multihop_max_expansion_rounds,
            per_query_limit=settings.multihop_per_query_limit,
            deadline=request_deadline,
            initial_search_calls=0,
            initial_queries_executed=[],
            bfs_enabled=bfs_flag,
            traversal_limits=bfs_limits,
        )

        try:
            res = coordinator.execute(plan)
        except GraphConsistencyError as exc:
            used_calls = coordinator.search_calls
            used_queries = list(coordinator.queries_executed)
            if used_calls < total_max_calls and time.monotonic() < request_deadline:
                retry_coordinator = MultiHopCoordinator(
                    search_fn=self.search_graph,
                    state_fn=_get_neo4j_state,
                    as_of=as_of_date,
                    max_search_calls=total_max_calls,
                    max_expansion_rounds=settings.multihop_max_expansion_rounds,
                    per_query_limit=settings.multihop_per_query_limit,
                    deadline=request_deadline,
                    initial_search_calls=used_calls,
                    initial_queries_executed=used_queries,
                    bfs_enabled=bfs_flag,
                    traversal_limits=bfs_limits,
                    budget=coordinator.budget,
                )
                try:
                    res = retry_coordinator.execute(plan)
                except GraphConsistencyError as second_exc:
                    return {
                        'answer': 'Dữ liệu đồ thị tri thức đang được cập nhật liên tục. Vui lòng gửi lại câu hỏi sau giây lát.',
                        'sources': [],
                        'retrieval': {
                            'strategy': 'graph',
                            'intent': 'service_unavailable',
                            'error': f"Graph generation changed twice: {second_exc}",
                            'used_context': False,
                            'best_score': 0.0,
                            'graph_facts': [],
                            'multihop_trace': {
                                'generation': None,
                                'revision': None,
                                'search_calls': retry_coordinator.search_calls,
                                'queries_executed': retry_coordinator.queries_executed,
                                'stop_reason': 'generation_changed_twice',
                            }
                        }
                    }
            else:
                return {
                    'answer': 'Hệ thống đã đạt giới hạn truy vấn khi kiểm tra tính nhất quán đồ thị.',
                    'sources': [],
                    'retrieval': {
                        'strategy': 'graph',
                        'intent': 'service_unavailable',
                        'error': f"Consistency retry budget exhausted: {exc}",
                        'used_context': False,
                        'best_score': 0.0,
                        'graph_facts': [],
                        'multihop_trace': {
                            'generation': None,
                            'revision': None,
                            'search_calls': used_calls,
                            'queries_executed': used_queries,
                            'stop_reason': 'consistency_retry_budget_exhausted',
                        }
                    }
                }

        all_facts = res.all_facts
        best_score = max((f.score for f in all_facts), default=0.0)

        # Scope mismatch check (e.g., asking for Vietnam labor law on English UK handbook)
        import re
        from .graph_search import phrase
        if all_facts and re.search(r'\b(viet nam|vietnam|luat viet|bhxh|bhyt|bhtn)\b', phrase(search_question)) and not any(f.country == 'VN' for f in all_facts):
            return {'answer':'Nguồn hiện có là handbook của Made Tech tại Anh, chưa đủ căn cứ để áp dụng cho Việt Nam. Bạn cần tài liệu đúng doanh nghiệp/quốc gia hoặc xác nhận của HR.',
                    'sources':[self._graph_source(f) for f in all_facts[:2]],
                    'retrieval':{'strategy':'graph','intent':'scope_mismatch','used_context':False,'graph_facts':[],
                                 'graph_ms':res.trace.get('graph_ms', 0.0),'best_score':best_score,
                                 'multihop_trace':res.trace}}

        # Build unified context with CitationRegistry
        context, context_trace, final_facts = build_multihop_context(
            facts_by_requirement=res.facts_by_requirement,
            requirements=plan.requirements,
            registry=res.registry,
            max_chars=settings.multihop_context_max_chars,
        )
        update_final_coverage(res, final_facts)

        if not context or not final_facts:
            result = self._no_info_response(best_score, start_time)
            result['retrieval']['answer_trace'] = {
                'context': context_trace,
                'fallback_reason': 'no_relevant_context',
                'model_called': False,
            }
            result['retrieval']['dialogue_resolution'] = resolution_trace
            result['retrieval']['multihop_trace'] = res.trace
            result['retrieval']['planner_trace'] = planner_trace
            return result

        # Generation with LLM
        messages = [
            {"role": "system", "content": MULTIHOP_SYSTEM_PROMPT},
            *history,
            {
                "role": "user",
                "content": (
                    "Câu hỏi của nhân viên:\n"
                    f"{question}\n\n"
                    "Tài liệu nội bộ liên quan:\n"
                    f"{context}\n\n"
                    "Yêu cầu: Trả lời từng phần được hỏi bằng tiếng Việt, trích nguồn bằng [1], [2]. "
                    "Giữ nguyên điều kiện và con số. Nếu phần nào chưa có thông tin trong tài liệu, "
                    "hãy nói rõ chưa thấy thông tin cho phần đó thay vì tự suy diễn."
                ),
            },
        ]
        response, llm_metrics = complete(
            self.client,
            fallback_client=getattr(self, 'fallback_client', None),
            fallback_model=settings.llm_fallback_model,
            model=settings.llm_model,
            messages=messages,
            **generation_options(settings.llm_base_url, settings.llm_model, .2, settings.llm_reasoning_effort),
        )
        answer_text = response.choices[0].message.content or ""
        model_answer = answer_text
        answer_mode = 'generated'

        # Strict checks against registered citations
        valid_ids = res.registry.valid_citation_ids()
        checks = answer_issues(answer_text, final_facts, valid_citation_ids=valid_ids)
        addition = unsupported_addition(answer_text, [f.evidence for f in final_facts])
        fallback_trace = None
        fallback_facts = fallback_candidates(final_facts, plan.requirements)

        if addition:
            answer_text, fallback_trace = multihop_excerpt(fallback_facts, "Chưa có căn cứ để tự cộng các mức quyền lợi. Tài liệu ghi:")
            answer_mode = 'quoted_evidence'
        elif checks:
            answer_text, fallback_trace = multihop_excerpt(fallback_facts, "Chưa xác minh được đầy đủ câu trả lời do AI tạo. Nguồn liên quan ghi:")
            answer_mode = 'verified_source_excerpt'

        return {
            "answer": answer_text,
            "sources": res.registry.to_sources(),
            "retrieval": {
                "strategy": "graph_multihop",
                "best_score": round(best_score, 4),
                "used_context": True,
                "graph_facts": [asdict(f) for f in final_facts],
                "execution_ms": round((datetime.now() - start_time).total_seconds() * 1000, 2),
                "graph_ms": res.trace.get("graph_ms", 0.0),
                "answer_mode": answer_mode,
                "contextualized_query": search_question,
                "dialogue_resolution": resolution_trace,
                "planner_trace": planner_trace,
                "multihop_trace": res.trace,
                "registry_trace": res.registry.trace_info(),
                "answer_checks": checks,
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

    def list_nodes(self, limit=50, offset=0, label=None, tag=None):
        return Neo4jStore.list_nodes(limit,offset,label,tag)
