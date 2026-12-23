# Sổ Tay Vận Hành Pilot Nội Bộ (Pilot Runbook)
Dự án: **HR Onboarding Agent**
Phiên bản: **Pilot Readiness v1.0**
Ngày: **10/11/2026**

---

## 1. Cấu hình Chuẩn bị cho Pilot

Trong môi trường Pilot nội bộ, retrieval dùng embedding để tìm ứng viên rồi BFS mở rộng graph trong ngân sách cấu hình:

| Biến môi trường | Giá trị khuyến nghị | Mục đích |
|---|---|---|
| `GRAPH_BFS_ENABLED` | `true` | Bật mở rộng BFS duyệt thực thể đa tầng |
| `SEMANTIC_GRAPH_ENTRY_ENABLED` | `true` | Bật tìm kiếm ngữ nghĩa đối với Entity và Fact |
| `GRAPH_SEMANTIC_SCORE_THRESHOLD` | `0.80` | Ngưỡng tương đồng ngữ nghĩa để chọn seed/fact chính xác |
| `GRAPH_SEMANTIC_AMBIGUITY_MARGIN` | `0.03` | Lọc các tài liệu gây nhiễu lệch chính sách |
| `AUTO_RECOVER_INDEX` | `true` | Tự động phát hiện và build lại semantic index khi lệch generation |
| `GRAPH_BFS_MAX_DEPTH` | `2` | Độ sâu nghiệp vụ tối đa của BFS |
| `GRAPH_BFS_MAX_SEEDS` | `8` | Số seed tối đa cho mỗi requirement |
| `GRAPH_BFS_MAX_CANDIDATES_PER_ENTITY` | `20` | Số lượng fact kề tối đa lấy cho mỗi entity mỗi trang |
| `GRAPH_BFS_MAX_TOTAL_CANDIDATES` | `120` | Trần ngân sách ứng viên tối đa trong một lượt tìm kiếm |

---

## 2. Kiểm tra Trạng thái Sẵn sàng (Readiness Check)

Trước khi đưa dịch vụ vào phục vụ, thực hiện các bước kiểm tra sau:

### 2.1. Kiểm tra API Health
Gửi request tới endpoint `/api/health`:
```bash
curl -s http://localhost:8060/api/health | jq .
```
Kết quả mong đợi:
```json
{
  "status": "ok",
  "graph_store": "neo4j",
  "neo4j_role": "primary",
  "graph_ready": true,
  "semantic_index_ready": true,
  "graph_generation": "...",
  "index_generation": "..."
}
```
> [!IMPORTANT]
> Giá trị `graph_generation` và `index_generation` **bắt buộc phải khớp nhau**. Nếu index thiếu, hỏng hoặc lệch generation, API trả về HTTP 503 cho `/api/chat` và `/api/graph/search`.

### 2.2. Kiểm tra tính đồng bộ đồ thị & index
Chạy lệnh kiểm tra trực tiếp qua CLI Python:
```powershell
$env:NEO4J_URI="bolt://127.0.0.1:7687"
python -c "from app.rag.service import HRKnowledgeBase; kb = HRKnowledgeBase(); print(kb.health())"
```

---

## 3. Quy trình Đồng bộ Tự động khi Cập nhật Tài liệu

### 3.1. Luồng cập nhật tài liệu
1. Người dùng tải lên tài liệu mới (qua API `/api/documents/upload` hoặc lưu vào `data/documents/`).
2. Tài liệu ở trạng thái `awaiting_approval`.
3. Khi người quản trị duyệt tài liệu (`approve_upload` hoặc `kb.ingest()`):
   - Neo4j được cập nhật các node Document, Chunk, Entity, Fact mới.
   - Neo4j phát hành generation mới (`GraphState.generation`).
   - Hệ thống tự động kích hoạt `build_semantic_index` cho generation mới.
   - Atomic pointer `current.json` được hoán đổi sang thư mục build mới.
   - Job chỉ báo thành công khi index mới đã được kiểm tra tính toàn vẹn (checksum, finite, non-null) và khớp thế hệ.
   - Trong trường hợp ingest không có tài liệu thay đổi (`changed_documents == 0`), hệ thống tự động bỏ qua bước build lại index để tiết kiệm tài nguyên.

---

## 4. Xử lý Sự cố & Khôi phục Index (Disaster Recovery)

Nếu xảy ra sự cố restart đột ngột, lỗi ổ đĩa hoặc Neo4j bị khôi phục từ snapshot cũ dẫn đến lệch generation:

### 4.1. Cơ chế tự động khôi phục (Auto-Recovery)
Khi `AUTO_RECOVER_INDEX=true` (mặc định):
- Khi endpoint `/api/chat` hoặc `/api/graph/search` phát hiện semantic index bị thiếu hoặc lệch generation với Neo4j, hệ thống sẽ tự động gọi luồng rebuild index trong nền cho generation hiện tại của Neo4j và hoàn thành câu trả lời mà không làm gián đoạn người dùng.
- Hàm `recover_uploads()` được gọi trong vòng đời startup của ứng dụng FastAPI (`lifespan`) để đồng bộ lại index cho các tài liệu đã duyệt.

### 4.2. Khôi phục thủ công khi cần thiết
Nếu cần tái thiết lập index thủ công cho một scope cụ thể:
```powershell
$env:NEO4J_URI="bolt://127.0.0.1:7687"
python -m scripts.build_semantic_graph_index --scope hr-onboarding-agent --force
```

Hoặc khôi phục toàn bộ đồ thị và index từ documents:
```powershell
$env:NEO4J_URI="bolt://127.0.0.1:7687"
python -m scripts.reindex_graph
```

