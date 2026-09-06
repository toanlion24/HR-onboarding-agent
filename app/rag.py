import csv
import io
import json
import math
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterable

import xlrd
from openai import OpenAI
from openpyxl import load_workbook
from pypdf import PdfReader

from .config import settings


SUPPORTED_EXTENSIONS = (".md", ".markdown", ".txt", ".pdf", ".csv", ".xlsx", ".xls")

DEFAULT_METADATA = {
    "department": "HR",
    "effective_from": "",
    "version": "1.0",
    "approved_by": "HR",
    "status": "approved",
}

SYSTEM_PROMPT = """Bạn là HR Onboarding Assistant của công ty.

Nhiệm vụ:
- Hỗ trợ nhân viên mới hiểu quy trình onboarding.
- Tra cứu nội quy, chính sách nhân sự, nghỉ phép, bảo hiểm, bảo mật, remote/hybrid.
- Trả lời bằng tiếng Việt, rõ ràng, thân thiện, có checklist hoặc các bước cụ thể khi hữu ích.

Quy tắc quan trọng:
- Chỉ trả lời dựa trên phần "Tài liệu nội bộ liên quan".
- Nếu tài liệu không có thông tin, nói rõ: "Mình chưa thấy thông tin này trong tài liệu HR hiện có" và gợi ý liên hệ HR.
- Không bịa chính sách, số ngày nghỉ, mức phạt, quyền lợi hoặc quy trình phê duyệt.
- Khi nêu nguồn, dùng mã nguồn dạng [1], [2] tương ứng với citation được cung cấp.
"""


@dataclass
class LoadedChunk:
    content: str
    citation: str


@dataclass
class DocumentContent:
    title: str
    file_type: str
    metadata: dict[str, str]
    chunks: list[LoadedChunk]


@dataclass
class SearchHit:
    source: str
    title: str
    content: str
    score: float
    file_type: str
    citation: str
    chunk_index: int
    department: str
    effective_from: str
    version: str
    approved_by: str
    status: str


class HRKnowledgeBase:
    def __init__(self) -> None:
        settings.validate()
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        settings.documents_dir.mkdir(parents=True, exist_ok=True)
        self.client = OpenAI(base_url=settings.llm_base_url, api_key=settings.api_key)
        self.embedding_client = OpenAI(
            base_url=settings.embedding_base_url, api_key=settings.api_key
        )
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(settings.index_db)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    title TEXT NOT NULL,
                    file_type TEXT NOT NULL DEFAULT 'text',
                    citation TEXT NOT NULL DEFAULT '',
                    chunk_index INTEGER NOT NULL DEFAULT 1,
                    content TEXT NOT NULL,
                    embedding TEXT NOT NULL,
                    department TEXT NOT NULL DEFAULT 'HR',
                    effective_from TEXT NOT NULL DEFAULT '',
                    version TEXT NOT NULL DEFAULT '1.0',
                    approved_by TEXT NOT NULL DEFAULT 'HR',
                    status TEXT NOT NULL DEFAULT 'approved',
                    updated_at TEXT NOT NULL
                )
                """
            )
            columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(chunks)").fetchall()
            }
            migrations = {
                "file_type": "ALTER TABLE chunks ADD COLUMN file_type TEXT NOT NULL DEFAULT 'text'",
                "citation": "ALTER TABLE chunks ADD COLUMN citation TEXT NOT NULL DEFAULT ''",
                "chunk_index": "ALTER TABLE chunks ADD COLUMN chunk_index INTEGER NOT NULL DEFAULT 1",
                "department": "ALTER TABLE chunks ADD COLUMN department TEXT NOT NULL DEFAULT 'HR'",
                "effective_from": "ALTER TABLE chunks ADD COLUMN effective_from TEXT NOT NULL DEFAULT ''",
                "version": "ALTER TABLE chunks ADD COLUMN version TEXT NOT NULL DEFAULT '1.0'",
                "approved_by": "ALTER TABLE chunks ADD COLUMN approved_by TEXT NOT NULL DEFAULT 'HR'",
                "status": "ALTER TABLE chunks ADD COLUMN status TEXT NOT NULL DEFAULT 'approved'",
            }
            for column, statement in migrations.items():
                if column not in columns:
                    conn.execute(statement)

            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_source ON chunks(source)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_type ON chunks(file_type)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_status ON chunks(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_department ON chunks(department)")

    def health(self) -> dict:
        return {
            "status": "healthy",
            "retrieval_strategy": "vector",
            "vector_store": "sqlite",
            "model": settings.llm_model,
            "embedding_model": settings.embedding_model,
        }

    def document_paths(self) -> list[Path]:
        paths = [
            path
            for path in settings.documents_dir.rglob("*")
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        ]
        return sorted(paths)

    def stats(self) -> dict:
        with self._connect() as conn:
            chunk_count = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            approved_count = conn.execute(
                "SELECT COUNT(*) FROM chunks WHERE status = 'approved'"
            ).fetchone()[0]
            sources = conn.execute(
                """
                SELECT
                    source,
                    title,
                    file_type,
                    department,
                    effective_from,
                    version,
                    approved_by,
                    status,
                    COUNT(*) AS chunks
                FROM chunks
                GROUP BY
                    source,
                    title,
                    file_type,
                    department,
                    effective_from,
                    version,
                    approved_by,
                    status
                ORDER BY title
                """
            ).fetchall()
        return {
            "documents_folder": str(settings.documents_dir),
            "document_files": len(self.document_paths()),
            "supported_extensions": list(SUPPORTED_EXTENSIONS),
            "indexed_chunks": chunk_count,
            "approved_chunks": approved_count,
            "sources": [dict(row) for row in sources],
            "retrieval_strategy": "vector",
            "vector_store": "sqlite",
            "top_k": settings.top_k,
            "min_relevance_score": settings.min_relevance_score,
            "llm_model": settings.llm_model,
            "embedding_model": settings.embedding_model,
        }

    def ingest(self, reset: bool = True) -> dict:
        paths = self.document_paths()
        metadata_manifest = self._load_metadata_manifest()
        if reset:
            with self._connect() as conn:
                conn.execute("DELETE FROM chunks")

        total_chunks = 0
        indexed_files = []

        for path in paths:
            relative_source = str(path.relative_to(settings.documents_dir)).replace("\\", "/")
            document = self._load_document(path, metadata_manifest)
            if not document.chunks:
                indexed_files.append(
                    {
                        "source": str(path),
                        "title": document.title,
                        "file_type": document.file_type,
                        "chunks": 0,
                        "metadata": document.metadata,
                        "warning": "No readable text found",
                    }
                )
                continue

            chunk_texts = [chunk.content for chunk in document.chunks]
            embeddings = self._embed(chunk_texts)
            now = datetime.now(timezone.utc).isoformat()
            rows = [
                (
                    relative_source,
                    document.title,
                    document.file_type,
                    chunk.citation,
                    index,
                    chunk.content,
                    json.dumps(embedding),
                    document.metadata["department"],
                    document.metadata["effective_from"],
                    document.metadata["version"],
                    document.metadata["approved_by"],
                    document.metadata["status"],
                    now,
                )
                for index, (chunk, embedding) in enumerate(
                    zip(document.chunks, embeddings), start=1
                )
            ]
            with self._connect() as conn:
                if not reset:
                    conn.execute("DELETE FROM chunks WHERE source = ?", (relative_source,))
                conn.executemany(
                    """
                    INSERT INTO chunks (
                        source,
                        title,
                        file_type,
                        citation,
                        chunk_index,
                        content,
                        embedding,
                        department,
                        effective_from,
                        version,
                        approved_by,
                        status,
                        updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )

            total_chunks += len(rows)
            indexed_files.append(
                {
                    "source": str(path),
                    "title": document.title,
                    "file_type": document.file_type,
                    "chunks": len(rows),
                    "metadata": document.metadata,
                }
            )

        return {
            "retrieval_strategy": "vector",
            "vector_store": "sqlite",
            "documents": len(paths),
            "chunks": total_chunks,
            "indexed_files": indexed_files,
        }

    def search(self, query: str, limit: int | None = None) -> list[SearchHit]:
        limit = limit or settings.top_k
        query_embedding = self._embed([query])[0]
        rows = self._approved_chunks()
        scored: list[SearchHit] = []
        for row in rows:
            embedding = json.loads(row["embedding"])
            scored.append(
                SearchHit(
                    source=row["source"],
                    title=row["title"],
                    file_type=row["file_type"],
                    citation=row["citation"],
                    chunk_index=row["chunk_index"],
                    content=row["content"],
                    department=row["department"],
                    effective_from=row["effective_from"],
                    version=row["version"],
                    approved_by=row["approved_by"],
                    status=row["status"],
                    score=self._cosine(query_embedding, embedding),
                )
            )
        scored.sort(key=lambda hit: hit.score, reverse=True)
        return scored[:limit]

    def answer(self, question: str) -> dict:
        hits = self.search(question)
        relevant_hits = [
            hit for hit in hits if hit.score >= settings.min_relevance_score
        ]
        best_score = hits[0].score if hits else 0.0
        if not relevant_hits:
            return {
                "answer": (
                    "Mình chưa thấy thông tin này trong tài liệu HR hiện có. "
                    "Bạn nên liên hệ HR để được xác nhận chính sách chính thức."
                ),
                "sources": [self._source_payload(hit) for hit in hits],
                "retrieval": {
                    "strategy": "vector",
                    "best_score": round(best_score, 4),
                    "min_relevance_score": settings.min_relevance_score,
                    "used_context": False,
                },
            }

        context = self._context(relevant_hits)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Câu hỏi của nhân viên:\n"
                    f"{question}\n\n"
                    "Tài liệu nội bộ liên quan:\n"
                    f"{context}"
                ),
            },
        ]
        response = self.client.chat.completions.create(
            model=settings.llm_model,
            messages=messages,
            temperature=0.2,
        )
        answer_text = response.choices[0].message.content or ""
        return {
            "answer": answer_text,
            "sources": [self._source_payload(hit) for hit in relevant_hits],
            "retrieval": {
                "strategy": "vector",
                "best_score": round(best_score, 4),
                "min_relevance_score": settings.min_relevance_score,
                "used_context": True,
            },
        }

    def save_upload(self, filename: str, content: bytes) -> Path:
        safe_name = Path(filename).name
        if Path(safe_name).suffix.lower() not in SUPPORTED_EXTENSIONS:
            supported = ", ".join(SUPPORTED_EXTENSIONS)
            raise ValueError(f"Only these files are supported: {supported}")
        path = settings.documents_dir / safe_name
        path.write_bytes(content)
        return path

    def _approved_chunks(self) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                """
                SELECT
                    source,
                    title,
                    file_type,
                    citation,
                    chunk_index,
                    content,
                    embedding,
                    department,
                    effective_from,
                    version,
                    approved_by,
                    status
                FROM chunks
                WHERE status = 'approved'
                """
            ).fetchall()

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        response = self.embedding_client.embeddings.create(
            model=settings.embedding_model,
            input=texts,
        )
        return [item.embedding for item in response.data]

    def _context(self, hits: Iterable[SearchHit]) -> str:
        blocks = []
        for index, hit in enumerate(hits, start=1):
            metadata = self._metadata_line(hit)
            blocks.append(
                f"[{index}] Source: {hit.title}\n"
                f"File: {hit.source}\n"
                f"Citation: {hit.citation or f'chunk {hit.chunk_index}'}\n"
                f"{metadata}\n"
                f"Relevance: {hit.score:.3f}\n"
                f"Content:\n{hit.content}"
            )
        return "\n\n---\n\n".join(blocks)

    def _source_payload(self, hit: SearchHit) -> dict:
        return {
            "source": hit.source,
            "title": hit.title,
            "file_type": hit.file_type,
            "citation": hit.citation,
            "chunk_index": hit.chunk_index,
            "department": hit.department,
            "effective_from": hit.effective_from,
            "version": hit.version,
            "approved_by": hit.approved_by,
            "status": hit.status,
            "score": round(hit.score, 4),
            "preview": hit.content[:360],
        }

    def _metadata_line(self, hit: SearchHit) -> str:
        parts = [
            f"Department: {hit.department}",
            f"Version: {hit.version}",
            f"Status: {hit.status}",
        ]
        if hit.effective_from:
            parts.append(f"Effective from: {hit.effective_from}")
        if hit.approved_by:
            parts.append(f"Approved by: {hit.approved_by}")
        return "Metadata: " + "; ".join(parts)

    def _load_document(
        self, path: Path, metadata_manifest: dict[str, dict[str, str]]
    ) -> DocumentContent:
        suffix = path.suffix.lower()
        relative_source = str(path.relative_to(settings.documents_dir)).replace("\\", "/")
        metadata = self._metadata_for(relative_source, metadata_manifest)

        if suffix in {".md", ".markdown", ".txt"}:
            text = self._read_text_file(path)
            title = self._title_for(path, text)
            chunks = self._chunks_from_text(text, default_citation="document")
        elif suffix == ".pdf":
            title, chunks = self._read_pdf_chunks(path)
        elif suffix == ".csv":
            title, chunks = self._read_csv_chunks(path)
        elif suffix == ".xlsx":
            title, chunks = self._read_xlsx_chunks(path)
        elif suffix == ".xls":
            title, chunks = self._read_xls_chunks(path)
        else:
            raise ValueError(f"Unsupported file type: {suffix}")

        return DocumentContent(
            title=title,
            file_type=suffix.lstrip("."),
            metadata=metadata,
            chunks=chunks,
        )

    def _load_metadata_manifest(self) -> dict[str, dict[str, str]]:
        path = settings.documents_dir / "metadata.json"
        if not path.exists():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid metadata manifest: {path}") from exc
        if not isinstance(raw, dict):
            raise ValueError(f"Metadata manifest must be an object: {path}")
        return {
            str(source): metadata
            for source, metadata in raw.items()
            if isinstance(metadata, dict)
        }

    def _metadata_for(
        self, relative_source: str, metadata_manifest: dict[str, dict[str, str]]
    ) -> dict[str, str]:
        raw = (
            metadata_manifest.get(relative_source)
            or metadata_manifest.get(Path(relative_source).name)
            or {}
        )
        metadata = DEFAULT_METADATA | {
            key: str(value).strip()
            for key, value in raw.items()
            if key in DEFAULT_METADATA and value is not None
        }
        metadata["status"] = metadata["status"].lower() or "approved"
        return metadata

    def _read_text_file(self, path: Path) -> str:
        for encoding in ("utf-8-sig", "utf-8", "cp1258", "cp1252"):
            try:
                return path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue
        return path.read_text(encoding="utf-8", errors="replace")

    def _read_pdf_chunks(self, path: Path) -> tuple[str, list[LoadedChunk]]:
        title = path.stem.replace("_", " ").replace("-", " ").title()
        reader = PdfReader(str(path))
        chunks = []
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                content = f"# {title}\n\n## Page {page_number}\n{page_text.strip()}"
                chunks.extend(
                    LoadedChunk(content=chunk, citation=f"page {page_number}")
                    for chunk in self._chunk_text(content)
                )
        return title, chunks

    def _read_csv_chunks(self, path: Path) -> tuple[str, list[LoadedChunk]]:
        title = path.stem.replace("_", " ").replace("-", " ").title()
        raw = self._read_text_file(path)
        sample = raw[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample)
        except csv.Error:
            dialect = csv.excel

        reader = csv.DictReader(io.StringIO(raw), dialect=dialect)
        chunks = []
        if reader.fieldnames:
            headers = [header.strip() for header in reader.fieldnames if header]
            for row_number, row in enumerate(reader, start=1):
                rendered = self._render_key_values(row.items())
                if rendered:
                    content = (
                        f"# {title}\n"
                        f"Columns: {', '.join(headers)}\n"
                        f"Row {row_number}: {rendered}"
                    )
                    chunks.append(LoadedChunk(content=content, citation=f"row {row_number}"))
        else:
            plain_reader = csv.reader(io.StringIO(raw), dialect=dialect)
            for row_number, row in enumerate(plain_reader, start=1):
                rendered = " | ".join(cell.strip() for cell in row if cell.strip())
                if rendered:
                    content = f"# {title}\nRow {row_number}: {rendered}"
                    chunks.append(LoadedChunk(content=content, citation=f"row {row_number}"))
        return title, chunks

    def _read_xlsx_chunks(self, path: Path) -> tuple[str, list[LoadedChunk]]:
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            return self._workbook_chunks(
                workbook.worksheets,
                lambda sheet: sheet.title,
                lambda sheet: sheet.iter_rows(values_only=True),
                path,
            )
        finally:
            workbook.close()

    def _read_xls_chunks(self, path: Path) -> tuple[str, list[LoadedChunk]]:
        workbook = xlrd.open_workbook(str(path))
        sheets = [workbook.sheet_by_index(index) for index in range(workbook.nsheets)]
        return self._workbook_chunks(
            sheets,
            lambda sheet: sheet.name,
            lambda sheet: (
                sheet.row_values(row_index) for row_index in range(sheet.nrows)
            ),
            path,
        )

    def _workbook_chunks(self, sheets, title_for_sheet, rows_for_sheet, path: Path):
        title = path.stem.replace("_", " ").replace("-", " ").title()
        chunks = []
        for sheet in sheets:
            sheet_title = title_for_sheet(sheet)
            rows = rows_for_sheet(sheet)
            header = None
            for row_number, row in enumerate(rows, start=1):
                values = [self._format_cell(value) for value in row]
                if not any(values):
                    continue
                if header is None:
                    header = [
                        value if value else f"Column {index}"
                        for index, value in enumerate(values, start=1)
                    ]
                    continue
                rendered = self._render_key_values(zip(header, values))
                if rendered:
                    content = (
                        f"# {title}\n"
                        f"## Sheet: {sheet_title}\n"
                        f"Columns: {', '.join(header)}\n"
                        f"Row {row_number}: {rendered}"
                    )
                    chunks.append(
                        LoadedChunk(
                            content=content,
                            citation=f"sheet {sheet_title}, row {row_number}",
                        )
                    )
        return title, chunks

    def _chunks_from_text(
        self, text: str, default_citation: str
    ) -> list[LoadedChunk]:
        sections: list[tuple[str, str]] = []
        current_heading = default_citation
        current_lines: list[str] = []

        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#") and current_lines:
                sections.append((current_heading, "\n".join(current_lines).strip()))
                current_heading = stripped.lstrip("#").strip() or default_citation
                current_lines = [line]
            else:
                if stripped.startswith("#"):
                    current_heading = stripped.lstrip("#").strip() or default_citation
                current_lines.append(line)

        if current_lines:
            sections.append((current_heading, "\n".join(current_lines).strip()))

        chunks = []
        for heading, section_text in sections:
            citation = f"section {heading}" if heading != default_citation else heading
            chunks.extend(
                LoadedChunk(content=chunk, citation=citation)
                for chunk in self._chunk_text(section_text)
            )
        return chunks

    def _render_key_values(self, items) -> str:
        pairs = []
        for key, value in items:
            key_text = str(key).strip()
            value_text = self._format_cell(value)
            if key_text and value_text:
                pairs.append(f"{key_text}: {value_text}")
        return "; ".join(pairs)

    def _format_cell(self, value) -> str:
        if value is None:
            return ""
        if isinstance(value, datetime):
            return value.isoformat(sep=" ", timespec="minutes")
        if isinstance(value, date):
            return value.isoformat()
        return str(value).strip()

    def _title_for(self, path: Path, text: str) -> str:
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                return stripped.lstrip("#").strip()
        return path.stem.replace("_", " ").replace("-", " ").title()

    def _chunk_text(self, text: str, max_chars: int = 1200, overlap: int = 160) -> list[str]:
        paragraphs = [part.strip() for part in text.split("\n\n") if part.strip()]
        chunks: list[str] = []
        current = ""
        for paragraph in paragraphs:
            if current and len(current) + len(paragraph) + 2 > max_chars:
                chunks.append(current.strip())
                current = current[-overlap:] + "\n\n" + paragraph
            else:
                current = f"{current}\n\n{paragraph}".strip()
        if current:
            chunks.append(current.strip())
        return chunks

    def _cosine(self, left: list[float], right: list[float]) -> float:
        dot = sum(a * b for a, b in zip(left, right))
        left_norm = math.sqrt(sum(a * a for a in left))
        right_norm = math.sqrt(sum(b * b for b in right))
        if not left_norm or not right_norm:
            return 0.0
        return dot / (left_norm * right_norm)
