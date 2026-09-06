from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .rag import HRKnowledgeBase


app = FastAPI(title="HR Vector RAG Assistant", version="0.2.0")
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)


class IngestRequest(BaseModel):
    reset: bool = True


def kb() -> HRKnowledgeBase:
    return HRKnowledgeBase()


@app.get("/")
async def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/api/health")
async def health():
    return kb().health()


@app.get("/api/stats")
async def stats():
    return kb().stats()


@app.post("/api/ingest")
async def ingest(request: IngestRequest):
    try:
        return kb().ingest(reset=request.reset)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/chat")
async def chat(request: ChatRequest):
    try:
        return kb().answer(request.message)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    try:
        content = await file.read()
        path = kb().save_upload(file.filename, content)
        result = kb().ingest(reset=True)
        return {"saved": str(path), "ingest": result}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
