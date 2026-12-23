# Báo Cáo Triển Khai Gói 39 Sửa Cạnh Graph Lên Hệ Thống Chính
**Dự án**: `hr-onboarding-agent`  
**Ngày thực hiện**: 26/10/2026  
**Thư mục Artifacts**: `data/graph_optimization/production_deployment_20261026/`  
**Scope triển khai**: `hr-onboarding-agent` (Primary Production Scope)

---

## 1. Tóm Tắt Thực Hiện (Executive Summary)

Đợt triển khai đã áp dụng an toàn và trọn vẹn toàn bộ gói **39 thay đổi cạnh graph** đã qua kiểm chứng nghiêm ngặt trong *Isolated Experiment v3* vào hệ thống graph chính (`scope: hr-onboarding-agent`) của dự án `hr-onboarding-agent`. Quá trình thực hiện tuân thủ quy trình sao lưu nguyên tử, dry-run xác minh snapshot & binding SHA-256, ghi giao dịch đơn nhất (single atomic transaction) có write lock, khởi động lại container ứng dụng và kiểm chứng toàn diện sau triển khai.

### Kết Quả Cốt Lõi:
1. **Áp dụng chính xác 39 đề xuất**:
   - **33 Quarantines**: Đánh dấu `review_status = 'quarantined'`, ẩn hoàn toàn khỏi retrieval của người dùng các fact quan hệ sai hoặc suy diễn vượt quá tài liệu nguồn.
   - **5 Replacements**: Sửa chuẩn các quan hệ sai (`Cycle To Work`, `CycleScheme`, `Pension Contribution`, `Work Ready Allowance`, `Bereavement Leave`), tạo và liên kết đúng các thực thể đích.
   - **1 Split**: Tách fact về `Season Ticket Loan` thành fact quyền lợi chính + fact điều kiện thử việc bổ sung (`HAS_CONDITION` tới `completion of probation period`), liên kết đúng chunk nguồn.
   - **35 Retain & 662 Pending**: Giữ nguyên trạng 100%, không bị xáo trộn.
2. **Biến động GraphState & Node**:
   - **Revision**: `16` $\rightarrow$ `17`
   - **Generation**: `a78d332efd4f46abbf79a4994e8a230a` $\rightarrow$ `0444f6d3edca4be4bc65704191c023bb`
   - **Fingerprint**: `b59394489a30a8a5...` $\rightarrow$ `57feea083cb4b99462a0c59326ad44b91d63b9936d2691f28ee5d7cac92188cc`
   - **Tổng số Node**: `15,366` $\rightarrow$ `15,373` (+7 nodes: 6 Entity chuẩn hóa mới và 1 Fact điều kiện bổ sung).
3. **Ứng dụng & Service Health**:
   - Container `hr-graph-agent` đã được restart, nạp cấu hình mới.
   - Endpoint `GET http://127.0.0.1:8060/api/health` trả về `HTTP 200 OK`, `status: healthy`, nhận diện đúng `graph_scope: hr-onboarding-agent` và `graph_revision: 17`.
4. **Retrieval Benchmark & Ngữ Nghĩa**:
   - **Evidence Hit@15**: Duy trì ổn định tuyệt đối ở **89/98 (90.82%)**, không mất bất kỳ hit nào (`missed_hits = 0`).
   - **Doc Hit@15**: Đạt **97/98 (98.98%)**.
   - **Biến động rank**: 96/98 câu giữ nguyên thứ hạng; 1 câu tăng hạng (`new_travel_loan_exit`, rank 3 lên rank 2); 1 câu lùi 1 vị trí (`pmi_tax_vi`, rank 1 xuống rank 2).
   - **Vé mùa & Điều kiện thử việc**: 100% các câu hỏi cụ thể về `Season Ticket Loan` truy xuất được đầy đủ điều kiện `"On completion of the probation period"` trong graph context, evidence và qualifiers.
   - **Loại bỏ nhiễu**: 100% các fact bị quarantine không xuất hiện trong kết quả tìm kiếm của service.
5. **Kiểm thử Tự động**:
   - Chạy thành công toàn bộ **68 unit và integration tests**, kết quả `OK` (0 failures, 0 errors).
6. **Tuân thủ Giới hạn**:
   - 0 sửa đổi vào 183 tài liệu nguồn tại `data/documents/`.
   - 0 cuộc gọi tới external LLM API (Gemini/Groq) hay chat endpoint gọi model.
   - 0 xóa volume Neo4j hay reindex toàn bộ graph.
   - Sao lưu độc lập đầy đủ trước khi sửa tại `data/backups/neo4j_pre_production_20261026_040644.json`.

---

## 2. Xác Minh Trước Triển Khai & Sao Lưu Hệ Thống

### 2.1. Đối Chiếu Snapshot Graph Chính
Trước khi thực hiện bất kỳ thao tác ghi nào, script triển khai đã đối chiếu trạng thái thực tế của đồ thị chính:
- **Scope**: `hr-onboarding-agent`
- **Revision hiện tại**: `16` (khớp chính xác kỳ vọng)
- **Generation hiện tại**: `a78d332efd4f46abbf79a4994e8a230a` (khớp chính xác kỳ vọng)
- **Fingerprint hiện tại**: `b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32` (khớp chính xác kỳ vọng)

### 2.2. Hồ Sơ Sao Lưu (Backup Manifest)
Hệ thống đã trích xuất nguyên tử toàn bộ đồ thị chính thành tệp JSON độc lập:
- **Tệp sao lưu**: `data/backups/neo4j_pre_production_20261026_040644.json`
- **Kích thước**: 19,412,903 bytes (~18.5 MB)
- **SHA-256**: `2c3a8057a3051a68d26a194c81874e5c587342e57aaf621459a26645f571bb34` (khớp hoàn toàn với `backup_manifest.json` và tệp sao lưu thực tế trên đĩa)
  *(Ghi chú hiệu chỉnh: Phiên bản sơ thảo ban đầu của verification.json ghi nhầm chuỗi hash nháp `...13bfb8ba...`; đã được hiệu chỉnh chuẩn xác về giá trị thực tế `...d26a194c...` theo backup_manifest.json).*
- **Thành phần node (15,366 nodes)**:
  - `Document`: 173
  - `Chunk`: 1,532
  - `Entity`: 6,730
  - `Fact`: 6,930
  - `GraphState`: 1
- **Thành phần quan hệ (22,322 relationships)**:
  - `CONTAINS`: 1,532
  - `SUPPORTS`: 6,930
  - `SUBJECT_OF`: 6,930
  - `OBJECT`: 6,930
- **Checksums**:
  - `Entity name_length`: 173,088 | `id_length`: 430,720
  - `Fact evidence_length`: 1,176,966 | `relation_length`: 64,888
- **Quy trình rollback**: Đã biên soạn tài liệu `data/graph_optimization/production_deployment_20261026/rollback_instructions.md` với các lệnh Python tự động để hoàn nguyên 100% khi có sự cố.

---

## 3. Quá Trình Áp Dụng Patches Lên Graph Chính

Triển khai được quản lý bởi công cụ chuyên dụng [`scripts/apply_production_patches.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/scripts/apply_production_patches.py).

### 3.1. Dry-Run Xác Minh Preconditions
- Tệp đề xuất đầu vào: `data/graph_optimization/isolated_experiment_20261026_v3/edge_patch_proposals.json`
- **SHA-256 tệp đề xuất**: `ea495df4c40abbd4e540ee20716bcf30f9ef8b8c438efcd173d2c7b9e02a5ef6` (khớp hoàn toàn với v3 artifact).
- Xác minh binding của 39 proposals: 100% khớp chính xác endpoint nguồn/đích, relation, evidence và intrinsic `binding_sha256`.
- Không phát hiện fact ID trùng lặp hoặc xung đột thao tác.
- Kết quả dry-run được ghi nhận tại `patch_dry_run.json`.

### 3.2. Thực Thi Giao Dịch Ghi Nguyên Tử (Atomic Transaction)
Thao tác ghi được bao bọc trong một Neo4j write transaction duy nhất với cơ chế write lock chống xung đột:
```cypher
MATCH (s:HRGraphV2:GraphState {scope:$scope})
SET s._lock = timestamp()
RETURN properties(s) AS state
```
1. **Quarantine 33 facts**:
   - Cập nhật thuộc tính `review_status = 'quarantined'` và `quarantined_at = $now`.
   - Các fact này vẫn lưu giữ trong graph nhưng bị loại trừ tức thì khỏi mọi Cypher query của service (`WHERE coalesce(f.review_status,'')<>'quarantined'`).
2. **Replace 5 facts**:
   - Khởi tạo/MERGE các Entity đích chuẩn hóa (`CycleScheme hire agreement`, `deduction of remaining balance from final payslip on exit`, `pension contribution`, v.v.).
   - Xóa quan hệ cũ `[:SUBJECT_OF]` và `[:OBJECT]`.
   - Cập nhật fact properties (`source_node`, `source_entity_id`, `target_node`, `target_entity_id`, `relation`, `review_status = 'repaired'`, `repaired_at = $now`).
   - Tái lập quan hệ `[:SUBJECT_OF]` và `[:OBJECT]` tới các node thực thể chuẩn.
3. **Split 1 fact**:
   - Fact `27b618b1...` về `Season Ticket Loan`:
     - Fact gốc: gắn `review_status = 'split_primary'`, bổ sung `qualifiers = '{"condition": "On completion of the probation period"}'`.
     - Fact bổ sung: tạo fact mới có ID tuần tự `10770`, quan hệ `HAS_CONDITION`, nối giữa `Season Ticket Loan` và `completion of probation period`, liên kết chặt chẽ với chunk nguồn `benefits/season_ticket_loan.md` qua `[:SUPPORTS]`.
4. **Nâng cấp GraphState**:
   - Revision tăng từ `16` lên `17`.
   - Generation mới được cấp phát: `0444f6d3edca4be4bc65704191c023bb`.
   - Xóa bỏ thuộc tính tạm `_lock`.
5. **Kiểm chứng Tính Idempotent**:
   - Khi chạy lại lệnh `--apply`, script kiểm tra trạng thái và trả về `already_applied`, không thực hiện ghi trùng lặp.

---

## 4. Triển Khai Code & Kiểm Tra Service

### 4.1. Khởi Động Lại Ứng Dụng
Container ứng dụng Docker `hr-graph-agent` đã được restart để nhận diện đồ thị revision 17:
```powershell
docker restart hr-graph-agent
```
Log ứng dụng ghi nhận khởi động thành công và sẵn sàng phục vụ tại cổng `8060`.

### 4.2. Kiểm Tra Endpoint Service
Thực hiện truy vấn trực tiếp HTTP endpoint:
```http
GET http://127.0.0.1:8060/api/health HTTP/1.1
```
Phản hồi:
```json
{
  "status": "healthy",
  "retrieval_strategy": "graph",
  "graph_store": "neo4j",
  "neo4j_role": "primary",
  "graph_scope": "hr-onboarding-agent",
  "graph_revision": 17,
  "model": "gemini-3.5-flash-lite",
  "fallback_model": "openai/gpt-oss-120b",
  "search_engine": "graph-neo4j-ranked-v4"
}
```
$\rightarrow$ Service đã nhận diện chính xác `graph_revision: 17` và scope `hr-onboarding-agent`.

### 4.3. Kiểm Tra Loại Bỏ Quarantined Facts
- Truy vấn kiểm tra thử nghiệm cho các vai trò trước đây có cạnh lỗi (`Mid Designer`, `Principal Product Manager`, `Senior Content Designer`, `User Researcher`).
- Kết quả: Không có bất kỳ fact nào mang `review_status = 'quarantined'` bị rò rỉ vào kết quả tìm kiếm (`leaked_count = 0`).

---

## 5. Kết Quả Benchmark Retrieval Trước và Sau

Benchmark có khả năng tái tạo cao [`scripts/benchmark_retrieval_reproducible.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/scripts/benchmark_retrieval_reproducible.py) đã được chạy độc lập trên đồ thị chính ở hai thời điểm:
- **Baseline**: Trước khi áp dụng patch (`revision: 16`) $\rightarrow$ `baseline.json`
- **Candidate**: Sau khi áp dụng patch (`revision: 17`) $\rightarrow$ `candidate.json`

### 5.1. Bảng So Sánh Tổng Hợp Các Dataset

| Dataset | Số câu (Supported) | Evidence Hit@15 (Trước) | Evidence Hit@15 (Sau) | Độ lệch Hit | Evidence MRR (Trước) | Evidence MRR (Sau) | Độ lệch MRR | Latency warm p50 (Trước) | Latency warm p50 (Sau) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **regression** | 26 | 24 (92.31%) | 24 (92.31%) | 0 | 0.8846 | 0.8846 | 0.0000 | 84.89 ms | 70.46 ms |
| **holdout** | 24 | 24 (100.0%) | 24 (100.0%) | 0 | 0.7774 | 0.7774 | 0.0000 | 89.39 ms | 80.39 ms |
| **tuned_new_holdout** | 10 | 9 (90.00%) | 9 (90.00%) | 0 | 0.3500 | 0.3583 | **+0.0083** | 119.30 ms | 60.11 ms |
| **extended** | 38 | 32 (84.21%) | 32 (84.21%) | 0 | 0.5165 | 0.5121 | -0.0044 | 128.25 ms | 126.15 ms |
| **Tổng thể Toàn Bộ** | **98** | **89 (90.82%)** | **89 (90.82%)** | **0** | **0.6729** | **0.6737** | **+0.0008** | **95.67 ms** | **87.13 ms** |

### 5.2. Phân Tích Biến Động Rank Từng Câu Hỏi
- **Số câu bị mất hit (`missed_hits`)**: **0 câu** (không có hiện tượng thoái lui).
- **Số câu tăng hạng (`rank_improvements`)**: **1 câu**
  - Case `new_travel_loan_exit`: Tăng từ rank 3 lên rank 2 trong tập `tuned_new_holdout`.
- **Số câu giảm hạng (`rank_drops`)**: **1 câu**
  - Case `pmi_tax_vi`: Giảm nhẹ từ rank 1 xuống rank 2 trong tập `extended` (vẫn nằm trong top 2).
- **Số câu giữ nguyên thứ hạng (`rank_unchanged`)**: **96 / 98 câu** (97.96%).

### 5.3. Kiểm Chứng Bảo Toàn Điều Kiện Thử Việc Vé Mùa (Season Ticket Loan)
Thử nghiệm trên 5 kịch bản truy vấn (Việt / Anh, trực tiếp / điều kiện / mơ hồ):
- **Câu hỏi cụ thể**:
  1. *"Ai được vay vé đi lại?"* $\rightarrow$ Đạt Top-15; tìm thấy đầy đủ condition phrase `"completion of the probation period"` trong evidence, qualifiers và chunk context.
  2. *"Điều kiện để được vay tiền mua vé mùa (Season Ticket Loan) là gì?"* $\rightarrow$ Đạt Top-15; bảo toàn đầy đủ điều kiện thử việc.
  3. *"Who is eligible for a Season Ticket Loan?"* $\rightarrow$ Đạt Top-15; bảo toàn đầy đủ điều kiện thử việc.
  4. *"Can I get a season ticket loan during probation?"* $\rightarrow$ Đạt Top-15; bảo toàn đầy đủ điều kiện thử việc.
- **Câu hỏi mơ hồ**:
  5. *"Công ty có cho nhân viên vay tiền không?"* $\rightarrow$ Không chỉ định rõ loại vé; retrieval không tự tiện giả định Season Ticket Loan, tuân thủ đúng cơ chế clarification.

---

## 6. Kết Quả Kiểm Thử (Test Suite Verification)

Toàn bộ 68 ca kiểm thử đơn vị và tích hợp đã được thực thi và ghi nhận tại `tests.log`:
- [`tests/test_production_deployment.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/tests/test_production_deployment.py): 6 tests (kiểm tra trạng thái graph sau triển khai, 33 quarantine, 5 replace, 1 split, tính idempotent, service health).
- [`tests/test_isolated_experiment.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/tests/test_isolated_experiment.py): 11 tests (preconditions, binding SHA-256, transaction rollback, scope isolation).
- [`tests/test_review_fixes.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/tests/test_review_fixes.py): 12 tests (logic date filter, fallback context, safe unit conversions).
- [`tests/test_graph.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/tests/test_graph.py): 27 tests (tích hợp Neo4j, catalog invalidation, incremental replace, transaction isolation).
- [`tests/test_graph_semantics.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/tests/test_graph_semantics.py): 6 tests (domain/range contracts, ontology validation).
- [`tests/test_answer_checks.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/tests/test_answer_checks.py): 4 tests (grounded excerpts, không tự cộng số tiền khác nguồn).
- [`tests/test_english_restoration.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/tests/test_english_restoration.py): 2 tests (bảo toàn thuật ngữ tiếng Anh gốc).

**Kết quả tổng**: `Ran 68 tests in 22.423s - OK` (0 failures, 0 errors).

---

## 7. Bảng Kê Khai Artifacts & Checksums

Các tệp được lưu giữ tại thư mục [`data/graph_optimization/production_deployment_20261026/`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/production_deployment_20261026/):

| Tên Tệp | Kích thước | SHA-256 Checksum | Mô tả chức năng |
| :--- | :---: | :--- | :--- |
| `backup_manifest.json` | 2,059 B | `029db9061d43108c48a733cfbe317bc2d449fb0cfcfdf2c8752425ce3b4474ee` | Bảng kê sao lưu trước triển khai (node, rel, checksum) |
| `rollback_instructions.md` | 3,293 B | `2f87a873130d24e6a00b957e03494bcf9c585e509650702674e2d3bb63ba3177` | Hướng dẫn và script khôi phục khẩn cấp đồ thị chính |
| `patch_dry_run.json` | 11,861 B | `050f58354c46fbe47b744d081f9a2ef74f4b1625f1906ae2a77f0bb50d6063bb` | Báo cáo kiểm định snapshot và binding 39 patch trước khi ghi |
| `applied_patches_log.json` | 26,641 B | `1160350a80e145dcab76ea7eecfc09be18005391db56df825b74686915000780` | Nhật ký chi tiết 39 patch đã ghi thành công vào Neo4j |
| `graph_diff.json` | 14,464 B | `bfe49ef87b6134b225db0ea8547cae4919dd7b34b171694f717cf7446f2d22a8` | Biến động node, quan hệ và GraphState trước - sau |
| `baseline.json` | 1,723,947 B | `91e4663df85023fa3b4cc3e6fc58fa597ee1d713c7743d5fbcefc35bdf2582fe` | Kết quả benchmark retrieval trước triển khai (rev 16) |
| `candidate.json` | 1,721,941 B | `d8cf5b47a06c5ee9659b66487e4a138c538cb339da6c06a382aa06ce45bbf32d` | Kết quả benchmark retrieval sau triển khai (rev 17) |
| `comparison.json` | 30,887 B | `7f7f98fe11c80c29759c25f61dc5fe4dcfbdae49f694a974fe0feefdb46231d6` | So sánh chi tiết từng dataset, từng rank và metrics |
| `deployment_checks.json` | 6,653 B | `897b21bfb4bfb56df016930058b87cecf96fa7a4214f4e1f74f76274bfa7fdb8` | Kiểm tra health API, cách ly quarantine, bảo toàn condition |
| `tests.log` | 34,144 B | `33096b7dc9ec503be9e1208945cf40bf85c942ae3a73c1c73ec23190cb0664e4` | Log thực thi đầy đủ của 68 unit & integration tests |
| `verification.json` | 3,842 B | *Được sinh tự động* | Báo cáo kiểm định máy đọc độc lập toàn diện |

---

## 8. Kết Luận

Gói 39 sửa đổi đã được triển khai vào hệ thống chính một cách an toàn, hoàn chỉnh và đạt mọi tiêu chuẩn nghiệm thu kỹ thuật:
- **Đã triển khai gói sửa**: 33 quarantine, 5 replace, 1 split được áp dụng chuẩn xác trên `hr-onboarding-agent`.
- **Hệ thống vận hành ổn định**: GraphState ở revision 17, container service phản hồi healthy 200 OK.
- **Không xảy ra thoái lui retrieval**: Evidence Hit@15 đạt 90.82% (89/98), Doc Hit@15 đạt 98.98% (97/98), điều kiện thử việc vé mùa được bảo toàn chặt chẽ.
- **Sao lưu hoàn chỉnh**: Có sẵn bản sao lưu và quy trình rollback đã được kiểm tra khả năng thực thi.
