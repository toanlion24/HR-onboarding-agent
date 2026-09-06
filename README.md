# HR Vector RAG Assistant

Demo này chọn hướng **Vector Retrieval** cho bài toán HR onboarding và tra cứu chính sách nội bộ.

Luồng chính:

```text
PDF / CSV / Excel / Markdown
-> extract text
-> chunk + citation
-> embedding
-> SQLite vector index
-> semantic search
-> LLM answer with sources
```

## Chức Năng

- Chat với HR assistant bằng tiếng Việt.
- Tra cứu tài liệu nội bộ bằng Vector RAG.
- Upload file `.md`, `.markdown`, `.txt`, `.pdf`, `.csv`, `.xlsx`, `.xls`.
- Re-index knowledge base khi tài liệu thay đổi.
- Lưu chunk, embedding, metadata và citation trong SQLite.
- Chỉ search trên tài liệu có `status = approved`.
- Trả nguồn rõ hơn theo file, section/page/row, version và score.
- Chạy gọn bằng Docker ở `http://127.0.0.1:8060`.

## Cấu Trúc

```text
app/
  main.py          FastAPI endpoints
  rag.py           Vector Retrieval: ingest, chunk, embed, search, answer
  static/          chat UI
data/
  documents/       tài liệu HR nguồn
  documents/metadata.json
                   metadata quản lý tài liệu
  hr_agent.sqlite3 SQLite vector index
```

## Data Và Metadata

Data chính vẫn là các file tài liệu:

```text
data/documents/hr_onboarding_sample.md
data/documents/hr_leave_policy_sample.csv
data/documents/hr_remote_policy_sample.pdf
data/documents/hr_training_matrix_sample.xlsx
```

`metadata.json` chỉ bổ sung thông tin quản trị:

```json
{
  "hr_onboarding_sample.md": {
    "department": "HR",
    "effective_from": "2026-08-01",
    "version": "1.0",
    "approved_by": "HR Manager",
    "status": "approved"
  }
}
```

## Citation

Khi ingest, hệ thống lưu citation theo từng loại file:

```text
Markdown/Text -> section heading
PDF           -> page number
CSV           -> row number
Excel         -> sheet name + row number
```

Ví dụ source trả về từ API:

```json
{
  "source": "hr_leave_policy_sample.csv",
  "title": "Hr Leave Policy Sample",
  "citation": "row 1",
  "version": "1.0",
  "score": 0.8421
}
```

## Chạy Local Bằng Docker

```powershell
copy .env.example .env
# điền GEMINI_API_KEY trong .env
docker compose up -d --build
```

Mở app:

```text
http://127.0.0.1:8060
```

## API Nhanh

```text
GET  /api/health
GET  /api/stats
POST /api/ingest
POST /api/upload
POST /api/chat
```

Ví dụ chat:

```powershell
$body = @{ message = "Nhân viên mới ngày đầu cần làm gì?" } | ConvertTo-Json
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8060/api/chat -Method POST -ContentType "application/json" -Body $body
```

## Cách Trình Bày Với Thầy

Project này không triển khai cả Graph Retrieval và Rule Engine. Demo chọn một hướng:

```text
Vector Retrieval
```

SQLite đang đóng vai trò vector store đơn giản cho demo: lưu embedding dạng JSON và tính cosine similarity khi search.
