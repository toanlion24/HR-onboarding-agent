from pathlib import Path
from functools import lru_cache
from contextlib import asynccontextmanager
from dataclasses import asdict
from time import perf_counter
import logging
from uuid import uuid4
from typing import Literal
from hashlib import sha256

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .rag import HRKnowledgeBase
from .config import settings
from .rag.llm_gateway import LLMUnavailable
from .rag.neo4j_store import Neo4jStore, GraphUnavailable, GraphConflict
from .rag.graph_retrieval import (RetrievalUnavailable, GraphConsistencyError,
                                 GraphRetrievalCoordinator, RetrievalConfig)
from .rag.retrievers import GraphExtractionError
from .rag.jobs import MaintenanceBusy
from .rag.vector_index import VectorIndexUnavailable

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app):
    instance = None
    try:
        instance = kb()
    except GraphUnavailable:
        logger.warning('Neo4j unavailable; plain RAG remains available independently.')
    from .rag.graph_search import GraphSearch
    try:
        state = None
        try:
            state = Neo4jStore.state()
        except GraphUnavailable:
            logger.warning('Neo4j unavailable at startup; continuing with startup...')
        if instance is not None:
            from .rag.ingestion import recover_uploads
            from .rag.jobs import interrupt_old_jobs
            recover_uploads()
            interrupt_old_jobs()
        # Initialization is separate from the bounded per-request retrieval
        # budget; cold model loading must not masquerade as a warm query.
        from .rag.embeddings import get_embedding_backend
        backend = get_embedding_backend()
        backend._ensure_loaded()
        backend.encode_queries(['pension'])
        from .rag.semantic_index import IndexRegistry
        if state and state.get('generation'):
            try:
                idx = IndexRegistry.load_current(settings.neo4j_scope,
                    expected_generation=state['generation'], backend=backend)
                if idx is None:
                    raise ValueError("No active index for current generation")
            except Exception as exc:
                logger.warning('Semantic index out of sync or missing at startup: %s. Rebuilding...', exc)
                try:
                    from scripts.build_semantic_graph_index import build_semantic_index
                    build_semantic_index(scope=settings.neo4j_scope)
                except Exception as b_exc:
                    logger.error('Startup index build failed: %s', b_exc)
        # Compile actual graph query plans under an initialization budget,
        # never the 1.5s user request deadline. No generation/provider call.
        try:
            GraphRetrievalCoordinator(backend=backend,
                config=RetrievalConfig.from_settings(max_elapsed_ms=15000, result_limit=1)).retrieve('pension')
        except (RetrievalUnavailable, GraphUnavailable, GraphConsistencyError):
            logger.warning('Retrieval plan warm-up incomplete; request deadlines remain enforced.')
        yield
    finally:
        from starlette.concurrency import run_in_threadpool
        from .rag.jobs import shutdown_jobs
        await run_in_threadpool(shutdown_jobs)
        if instance is not None:
            instance.client.close()
            if instance.fallback_client:instance.fallback_client.close()
        if rag_service.cache_info().currsize:
            rag_service().close()
        rag_service.cache_clear()
        GraphSearch.clear()
        Neo4jStore.close()
        kb.cache_clear()


app = FastAPI(title="HR Graph Assistant", version="0.4.0", lifespan=lifespan)
class RevalidatedStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers['Cache-Control'] = 'no-cache, must-revalidate'
        return response


app.mount("/static", RevalidatedStaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.exception_handler(VectorIndexUnavailable)
async def rag_unavailable(request, exc):
    return JSONResponse(status_code=503, content={'detail': str(exc), 'code': 'rag_index_unavailable'})


@app.exception_handler(MaintenanceBusy)
async def maintenance_busy(request, exc):
    return JSONResponse(status_code=503,content={'detail':'Maintenance queue is full','code':'maintenance_busy'},headers={'Retry-After':'3'})


@app.exception_handler(GraphUnavailable)
@app.exception_handler(RetrievalUnavailable)
@app.exception_handler(GraphConsistencyError)
async def graph_unavailable(request, exc):
    return JSONResponse(status_code=503,content={'detail':str(exc),'code':'graph_unavailable'},headers={'Retry-After':'3'})


@app.exception_handler(GraphConflict)
async def graph_conflict(request, exc):
    return JSONResponse(status_code=409,content={'detail':str(exc),'code':'graph_conflict'})


@app.exception_handler(GraphExtractionError)
async def extraction_failed(request, exc):
    return JSONResponse(status_code=502,content={'detail':'Trích xuất facts thất bại. Graph hiện tại được giữ nguyên.','code':'extraction_failed'})


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal['user', 'assistant']
    content: str = Field(..., min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=1, max_length=4000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=8)
    mode: Literal['rag', 'graphrag'] = 'graphrag'


class ApprovalRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    approved_by: str=Field(...,min_length=3,max_length=200)
    organization: str=Field('',max_length=200)
    country: str=Field('',max_length=2,pattern=r'^(?:[A-Za-z]{2})?$')
    language: str=Field('',max_length=10)


class IngestRequest(BaseModel):
    reset: bool = True


@lru_cache(maxsize=1)
def kb() -> HRKnowledgeBase:
    return HRKnowledgeBase()


@lru_cache(maxsize=1)
def rag_service():
    from .rag.rag_service import RAGService
    return RAGService()


@app.get("/")
async def index():
    static = Path(__file__).parent / 'static'
    version = sha256((static / 'app.js').read_bytes()).hexdigest()[:12]
    html = (static / 'index.html').read_text(encoding='utf-8').replace(
        '/static/app.js', '/static/app.js?v=' + version)
    return HTMLResponse(html, headers={'Cache-Control': 'no-store'})


@app.get("/api/health")
def health():
    return kb().health()


@app.get("/api/stats")
def stats():
    return kb().stats()


@app.post("/api/ingest")
def ingest(request: IngestRequest):
    from .rag.jobs import submit
    try:
        instance=kb()
        return JSONResponse(status_code=202,content=submit('ingest',lambda:instance.ingest(reset=request.reset)))
    except (GraphUnavailable,GraphConflict,GraphExtractionError,MaintenanceBusy):
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/graph/nodes")
def graph_nodes(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                label: str | None = None, tag: str | None = None):
    return kb().list_nodes(limit=limit, offset=offset, label=label, tag=tag)


@app.post("/api/chat")
def chat(request: ChatRequest):
    try:
        if request.mode == 'rag':
            return rag_service().answer(request.message, history=[turn.model_dump() for turn in request.history])
        if request.history:
            return kb().answer(request.message, history=[turn.model_dump() for turn in request.history])
        return kb().answer(request.message)
    except (GraphUnavailable, GraphConflict, RetrievalUnavailable, GraphConsistencyError, VectorIndexUnavailable):
        raise
    except LLMUnavailable as exc:
        return JSONResponse(status_code=exc.status, content={
            "detail": str(exc), "code": exc.code, "request_id": exc.request_id,
            "attempts": exc.attempts, "provider_status": exc.provider_status,
            "provider_errors": exc.provider_errors,
        }, headers={"Retry-After": str(exc.retry_after)} if exc.status == 503 else None)
    except Exception as exc:
        request_id = uuid4().hex
        logger.error("chat_internal_error request_id=%s error_type=%s", request_id, type(exc).__name__)
        return JSONResponse(status_code=500, content={"detail": "Không xử lý được yêu cầu. Vui lòng liên hệ quản trị viên.",
                                                     "code": "internal_error", "request_id": request_id})


@app.get("/api/graph/search")
def graph_search(q: str = Query(..., min_length=1, max_length=4000), limit: int = Query(15, ge=1, le=50)):
    started = perf_counter()
    facts = kb().search_graph(q, limit=limit)
    return {"strategy": "graph", "facts": [asdict(f) for f in facts],
            "execution_ms": round((perf_counter() - started) * 1000, 2)}


@app.get('/api/rag/health')
def rag_health():
    from .rag.embeddings import get_embedding_backend
    from .rag.vector_index import VectorIndex
    index = VectorIndex.load(get_embedding_backend())
    manifest = index.manifest
    return dict(status='healthy', retrieval_strategy='rag', graph_store='none',
        document_files=manifest['document_count'], indexed_chunks=manifest['chunk_count'],
        llm_model=settings.llm_model, index_build=manifest['build_id'],
        corpus_sha256=manifest['corpus']['sha256'])


@app.post('/api/rag/reindex')
def rag_reindex():
    from .rag.jobs import submit
    from .rag.embeddings import get_embedding_backend
    from .rag.vector_index import VectorIndex

    def build():
        index = VectorIndex.build(get_embedding_backend())
        return dict(documents=index.manifest['document_count'], chunks=index.manifest['chunk_count'],
                    index_build=index.manifest['build_id'])

    return JSONResponse(status_code=202, content=submit('rag_index', build))


@app.get('/api/rag/search')
def rag_search(q: str = Query(..., min_length=1, max_length=4000),
               limit: int = Query(8, ge=1, le=100)):
    from .rag.vector_retrieval import VectorRetriever
    return VectorRetriever().retrieve(q, top_k=limit)


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    from .rag.jobs import submit
    from .rag.ingestion import stage_upload
    try:
        content = await file.read(20*1024*1024+1)
        if len(content)>20*1024*1024:raise ValueError('File exceeds 20 MB')
        name=file.filename
        return JSONResponse(status_code=202,content=submit('upload',lambda:stage_upload(name,content)))
    except (GraphUnavailable,GraphConflict,GraphExtractionError,MaintenanceBusy):
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get('/api/jobs/{identity}')
def job_status(identity: str):
    from .rag.jobs import get_job
    try:return get_job(identity)
    except KeyError:raise HTTPException(status_code=404,detail='Unknown job')


@app.post('/api/jobs/{identity}/approve')
def approve_job(identity: str, request: ApprovalRequest):
    from .rag.jobs import get_job,submit
    from .rag.ingestion import approve_upload
    try:
        job=get_job(identity)
        if job['status']!='awaiting_approval':raise HTTPException(status_code=409,detail='Upload is not awaiting approval')
        instance=kb();package=job['result']['package']
        # A separate queued job performs extraction/publication. The reviewer is
        # declared by the local operator, not an authenticated corporate identity.
        def commit():
            from .rag.ingestion import write_json
            from .config import settings
            current=get_job(identity)
            if current['status']!='awaiting_approval':raise ValueError('Already approved')
            result=approve_upload(instance,package,request.approved_by,request.organization,request.country,request.language)
            write_json(settings.data_dir/'jobs'/(identity+'.json'),{**current,'status':'succeeded','result':result})
            return result
        return JSONResponse(status_code=202,content=submit('approve_upload',commit))
    except KeyError:raise HTTPException(status_code=404,detail='Unknown job')


@app.get('/api/jobs/{identity}/source')
def staged_source(identity: str):
    import json
    from .rag.jobs import get_job
    from .config import settings
    try:
        job=get_job(identity)
        if job['status']!='awaiting_approval':raise HTTPException(status_code=409,detail='No pending source')
        package=Path(job['result']['package']).resolve()
        if not package.is_relative_to((settings.data_dir/'pending_uploads').resolve()):raise HTTPException(status_code=400,detail='Invalid package')
        value=json.loads(package.read_text(encoding='utf-8'));source=Path(value['path']).resolve()
        if source.parent!=package.parent:raise HTTPException(status_code=400,detail='Invalid source')
        return FileResponse(source,filename=value['source'])
    except KeyError:raise HTTPException(status_code=404,detail='Unknown job')
