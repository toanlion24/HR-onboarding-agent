import csv
import io
import json
from datetime import date, datetime
from pathlib import Path

import xlrd
from openpyxl import load_workbook
from pypdf import PdfReader

from ..config import settings
from .models import DocumentContent, LoadedChunk
from .prompts import DEFAULT_METADATA


class DocumentLoader:
    """Xử lý nạp và đọc cấu trúc các định dạng tài liệu (PDF, Excel, CSV, Text/Markdown)."""

    @classmethod
    def load_entity_metadata_manifest(cls):
        from .node_metadata import validate_manifest
        path = settings.documents_dir / "entity_metadata.json"
        if not path.exists():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid entity metadata manifest: {path}") from exc
        return validate_manifest(raw)

    @classmethod
    def load_document(
        cls, path: Path, metadata_manifest: dict[str, dict[str, str]], relative_source=None
    ) -> DocumentContent:
        suffix = path.suffix.lower()
        relative_source = relative_source or str(path.relative_to(settings.documents_dir)).replace("\\", "/")
        metadata = cls.metadata_for(relative_source, metadata_manifest)

        if suffix in {".md", ".markdown", ".txt"}:
            text = cls.read_text_file(path)
            title = cls.title_for(path, text)
            chunks = cls.chunks_from_text(text, default_citation="document")
        elif suffix == ".pdf":
            title, chunks = cls.read_pdf_chunks(path)
        elif suffix == ".csv":
            title, chunks = cls.read_csv_chunks(path)
        elif suffix == ".xlsx":
            title, chunks = cls.read_xlsx_chunks(path)
        elif suffix == ".xls":
            title, chunks = cls.read_xls_chunks(path)
        else:
            raise ValueError(f"Unsupported file type: {suffix}")

        return DocumentContent(
            title=title,
            file_type=suffix.lstrip("."),
            metadata=metadata,
            chunks=chunks,
        )

    @classmethod
    def load_metadata_manifest(cls) -> dict[str, dict[str, str]]:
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

    @classmethod
    def metadata_for(
        cls, relative_source: str, metadata_manifest: dict[str, dict[str, str]]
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
        metadata["status"] = metadata["status"].lower() or "draft"
        if metadata['status'] not in {'approved','draft','pending','retired'}:
            raise ValueError('Unsupported document status')
        if metadata['status']=='approved' and not metadata['approved_by']:
            raise ValueError('Approved documents require an explicit reviewer')
        if metadata.get('effective_from'):
            try:date.fromisoformat(metadata['effective_from'])
            except ValueError:raise ValueError('effective_from must be an ISO calendar date') from None
        return metadata

    @classmethod
    def read_text_file(cls, path: Path) -> str:
        for encoding in ("utf-8-sig", "utf-8", "cp1258", "cp1252"):
            try:
                return path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue
        return path.read_text(encoding="utf-8", errors="replace")

    @classmethod
    def read_pdf_chunks(cls, path: Path) -> tuple[str, list[LoadedChunk]]:
        title = path.stem.replace("_", " ").replace("-", " ").title()
        reader = PdfReader(str(path))
        chunks = []
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                content = f"# {title}\n\n## Page {page_number}\n{page_text.strip()}"
                chunks.extend(
                    LoadedChunk(content=chunk, citation=f"page {page_number}")
                    for chunk in cls.chunk_text(content)
                )
        return title, chunks

    @classmethod
    def read_csv_chunks(cls, path: Path) -> tuple[str, list[LoadedChunk]]:
        title = path.stem.replace("_", " ").replace("-", " ").title()
        raw = cls.read_text_file(path)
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
                rendered = cls.render_key_values(row.items())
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

    @classmethod
    def read_xlsx_chunks(cls, path: Path) -> tuple[str, list[LoadedChunk]]:
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            return cls.workbook_chunks(
                workbook.worksheets,
                lambda sheet: sheet.title,
                lambda sheet: sheet.iter_rows(values_only=True),
                path,
            )
        finally:
            workbook.close()

    @classmethod
    def read_xls_chunks(cls, path: Path) -> tuple[str, list[LoadedChunk]]:
        workbook = xlrd.open_workbook(str(path))
        sheets = [workbook.sheet_by_index(index) for index in range(workbook.nsheets)]
        return cls.workbook_chunks(
            sheets,
            lambda sheet: sheet.name,
            lambda sheet: (
                sheet.row_values(row_index) for row_index in range(sheet.nrows)
            ),
            path,
        )

    @classmethod
    def workbook_chunks(cls, sheets, title_for_sheet, rows_for_sheet, path: Path):
        title = path.stem.replace("_", " ").replace("-", " ").title()
        chunks = []
        for sheet in sheets:
            sheet_title = title_for_sheet(sheet)
            rows = rows_for_sheet(sheet)
            header = None
            for row_number, row in enumerate(rows, start=1):
                values = [cls.format_cell(value) for value in row]
                if not any(values):
                    continue
                if header is None:
                    header = [
                        value if value else f"Column {index}"
                        for index, value in enumerate(values, start=1)
                    ]
                    continue
                rendered = cls.render_key_values(zip(header, values))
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

    @classmethod
    def chunks_from_text(cls, text: str, default_citation: str) -> list[LoadedChunk]:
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
                for chunk in cls.chunk_text(section_text)
            )
        return chunks

    @classmethod
    def render_key_values(cls, items) -> str:
        pairs = []
        for key, value in items:
            key_text = str(key).strip()
            value_text = cls.format_cell(value)
            if key_text and value_text:
                pairs.append(f"{key_text}: {value_text}")
        return "; ".join(pairs)

    @classmethod
    def format_cell(cls, value) -> str:
        if value is None:
            return ""
        if isinstance(value, datetime):
            return value.isoformat(sep=" ", timespec="minutes")
        if isinstance(value, date):
            return value.isoformat()
        return str(value).strip()

    @classmethod
    def title_for(cls, path: Path, text: str) -> str:
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                return stripped.lstrip("#").strip()
        return path.stem.replace("_", " ").replace("-", " ").title()

    @classmethod
    def chunk_text(cls, text: str, max_chars: int = 1200, overlap: int = 160) -> list[str]:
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
