# Báo Cáo Thử Nghiệm Tối Ưu Hóa Cạnh Graph & Benchmark Retrieval (Isolated Experiment)

**Thời điểm thực hiện:** 2026-10-26  
**Thư mục kết quả:** `data/graph_optimization/isolated_experiment_20261026/`  
**Git Commit:** `e10d07d3b6e2d993963a86b6ab87340e54df9d74`  
**Primary Graph Fingerprint:** `b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32` (Generation: `a78d332efd4f46abbf79a4994e8a230a`, Revision: `16`)

---

## 1. Tóm Tắt Kết Quả & Giới Hạn Nghiêm Ngặt

Thử nghiệm được thực hiện nhằm hoàn thiện các đề xuất sửa cạnh từ đợt rà soát trước đó và kiểm chứng tác động thực tế của việc sửa cạnh lên chất lượng retrieval trên một **scope biệt lập** trong Neo4j (`hr-test-experiment-*`), hoàn toàn không can thiệp vào graph chính, dữ liệu nguồn hay môi trường production.

### Tuân thủ tuyệt đối các nguyên tắc an toàn:
- **Graph chính bất biến:** Đảm bảo node count (15,366), generation (`a78d332efd4f46abbf79a4994e8a230a`), revision (`16`), và fingerprint của graph chính hoàn toàn không thay đổi trước và sau toàn bộ quá trình thử nghiệm.
- **Không gọi LLM:** 100% đo lường chỉ chạy tầng GraphSearch/Retrieval cục bộ, 0 lệnh gọi API bên ngoài (Gemini/Groq/OpenAI), 0 cuộc gọi endpoint chat.
- **Không sửa dữ liệu nguồn:** Toàn bộ 183 tài liệu gốc trong `data/documents/` được giữ nguyên vẹn.
- **Không công bố độ chính xác toàn graph (accuracy) quá mức:** Chỉ đánh giá các cạnh đã rà; 662 cạnh chưa đủ căn cứ tiếp tục được phân loại rõ ràng là `pending`.

```mermaid
flowchart TD
    A["Primary Graph<br/>(Scope: hr-onboarding-agent)<br/>15,366 nodes"] -->|Clone toàn bộ nodes & rels| B["Isolated Test Scope<br/>(Scope: hr-test-experiment-*)"]
    B --> C["Chạy Baseline Retrieval Benchmark<br/>(113 questions, 0 LLM calls)"]
    C --> D["Áp dụng 39 đề xuất sửa cạnh<br/>(33 quarantine, 5 replace, 1 split)"]
    D --> E["Chạy Candidate Retrieval Benchmark<br/>(113 questions, cùng fixtures & config)"]
    E --> F["Đối chiếu Baseline vs Candidate<br/>(Phát hiện 0 regressions)"]
    F --> G["DETACH DELETE toàn bộ test scope<br/>Khôi phục settings & verify main graph"]
    G --> H["Graph chính nguyên vẹn 100%<br/>Fingerprint không đổi"]
```

---

## 2. Rà Soát Chi Tiết Cạnh & Bản Sửa Cụ Thể (Edge Patch Proposals)

Đã rà soát lại toàn bộ 25 cạnh `fail` và 108 cạnh `partial` từ các quyết định cũ đối chiếu trực tiếp văn bản nguồn:

### 2.1. Phân loại quyết định
- **Quarantine (33 cạnh):** Loại bỏ khỏi chỉ mục retrieval do sai lệch nghiêm trọng hoặc gây nhiễu entity.
  - **Phát hiện quan trọng (Negation Inversion):** 6 cạnh trong `guides/learning/README.md` (`1e4be1a5...`, `8ebbc70c...`, `91f7b6e0...`, `a8be0ebc...`, `ca5818e0...`, `d965fb53...`) trước đây bị phân loại nhầm là `partial`. Trong văn bản gốc, mục "What the learning budget can't be used for" quy định **không được** chi tiêu cho game cá nhân, phần mềm văn phòng thông thường, chi phí đi lại. Graph trước đây lại trích xuất quan hệ khẳng định `(Learning Budget) -[REQUIRES]-> (Games/Software)`. Đây là lỗi đảo ngược phủ định cực kỳ nghiêm trọng, đã được nâng cấp lên `fail` và cách ly hoàn toàn (`quarantine`).
  - **Nhiễu ứng tuyển chung (2 cạnh):** `(you) -[APPLIES_TO]-> (this role)` trong các mô tả tuyển dụng (`principal_product_manager.md`, `senior_content_designer.md`) gây ô nhiễm kết quả tìm kiếm cho các từ khóa chung.
  - **25 cạnh fail khác:** Sai lệch quan hệ và chủ thể đã được xác nhận từ báo cáo ngày 25/10.
- **Replace (5 cạnh):** Sửa lại predicate và target node cho đúng nghĩa văn bản:
  1. `3f0f33d5...` (`benefits/cyclescheme.md`): Sửa quan hệ từ `APPLIES_TO` thành `HAS_LIMIT` với thực thể target `one agreement at a time` (bảo toàn điều kiện chỉ tham gia 1 hợp đồng tại một thời điểm).
  2. `5c9a32c5...` (`benefits/cyclescheme.md`): Sửa thành `HAS_CONDITION` với target `deducted from net pay on leaving within 12 months` (bảo toàn điều kiện khấu trừ khi nghỉ việc).
  3. `43bed9d5...` (`benefits/cyclescheme.md`): Sửa thành `HAS_LIMIT` với target `National Minimum Wage statutory limit` (ràng buộc luật định không được giảm lương dưới mức tối thiểu).
  4. `0423bbfe...` (`benefits/work_ready.md`): Sửa quan hệ thành `PROVIDES` với target `essential equipment and desk setup`.
  5. `7d720349...` (`company/equal_opportunities_policy.md`): Sửa thành `MANAGED_BY` với target `Made Tech`.
- **Split (1 cạnh):**
  - `8fea2d88...` (`benefits/season_ticket_loan.md`): Cạnh gốc gộp chung việc áp dụng quyền lợi và điều kiện hoàn thành thử việc. Được tách thành 2 fact riêng biệt cùng gắn vào chunk: Fact 1 giữ quyền lợi ứng tuyển; Fact 2 mang quan hệ `REQUIRES` với target `successful probation completion`.
- **Retain (35 cạnh):** Các cạnh đã được kiểm chứng ngữ nghĩa chính xác với tài liệu nguồn, giữ nguyên trạng thái `pass`.
- **Pending (662 cạnh):** Tiếp tục bảo lưu trạng thái `pending` để tiếp tục rà soát theo đợt, tuyệt đối không tự động đánh dấu approved khi chưa kiểm chứng thủ công.

---

## 3. Kết Quả Benchmark Retrieval Tái Tạo (Reproducible Benchmark)

Quá trình benchmark được chạy trên 4 bộ fixtures tiêu chuẩn (tổng cộng 113 câu hỏi: 98 câu supported, 15 câu unsupported):
1. `regression` (26 câu)
2. `holdout` (24 câu)
3. `tuned_new_holdout` (15 câu: 10 supported, 5 unsupported)
4. `extended` (48 câu: 38 supported, 10 unsupported)

### 3.1. Bảng so sánh Baseline vs Candidate (Sau khi áp dụng bản sửa)

| Dataset | Supported Cases | Document Hit@15 (Trước / Sau) | Evidence Hit@15 (Trước / Sau) | Evidence MRR (Trước / Sau) | Latency p50 (ms) | Regressions |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **regression** | 26 | 26 / 26 (100%) | 24 / 24 (92.31%) | 0.8846 / 0.8846 | 75.8ms / 66.3ms | **0** |
| **holdout** | 24 | 24 / 24 (100%) | 24 / 24 (100%) | 0.7774 / 0.7774 | 68.3ms / 70.8ms | **0** |
| **tuned_new_holdout** | 10 | 10 / 10 (100%) | 9 / 9 (90.0%) | **0.3500 / 0.3583 (+0.0083)** | 90.6ms / 99.2ms | **0** |
| **extended** | 38 | 38 / 38 (100%) | 32 / 32 (84.21%) | 0.5287 / 0.5287 | 98.5ms / 126.2ms | **0** |
| **TỔNG CỘNG** | **98** | **98 / 98 (100%)** | **89 / 89 (90.82%)** | — | — | **0 regressions** |

> [!NOTE]
> - **Net Improvement:** Tỷ lệ tìm thấy tài liệu nguồn (Document Hit@15) đạt 100% trên toàn bộ 98 câu hỏi supported. Tỷ lệ tìm thấy fact chứng minh (Evidence Hit@15) đạt 90.82% và không ghi nhận bất kỳ một regression nào (`regression_count = 0`).
> - **MRR tăng nhẹ:** Trên bộ `tuned_new_holdout`, Evidence MRR tăng từ 0.3500 lên 0.3583 do việc cách ly các fact rác giúp các fact liên quan trồi lên thứ hạng cao hơn.

### 3.2. Vai trò cứu nguy của `chunk_context` (Context Rescues)
Trong 7 trường hợp mà cấu trúc triple của fact đơn lẻ chưa thể hiện trọn vẹn mọi điều kiện chi tiết hoặc số liệu (ví dụ: các điều kiện phân tầng của chính sách hoàn trả chi phí đào tạo hoặc thời hạn thông báo nghỉ phép), thuộc tính `chunk_context` đính kèm theo fact đã chuyển giao đầy đủ toàn văn đoạn trích gốc cho pipeline downstream, đảm bảo câu trả lời cuối cùng không bị mất ngữ cảnh.

### 3.3. Khảo sát Ngưỡng Điểm Phê Duyệt / Từ Chối (Score Gate Survey)
Khảo sát phân bổ điểm tối đa trên 98 câu supported và 15 câu unsupported:

| Ngưỡng (Score Threshold) | % Unsupported bị chặn (Đúng) | % Supported bị chặn nhầm (False Refusal) | Đánh giá |
| :---: | :---: | :---: | :--- |
| **6.0** | 40.0% | **0.0%** | Quá lỏng, để lọt 60% câu hỏi ngoài phạm vi |
| **7.0** | 46.7% | 3.06% | Bắt đầu chặn nhầm một số câu hỏi ngắn |
| **8.0** | 53.3% | 5.10% | Đánh đổi chặn câu unsupported với 5 câu hợp lệ |
| **8.5 (Đề xuất cũ)** | **53.3%** | **7.14%** | **Chặn nhầm 7.14% câu hợp lệ! Không an toàn cho production** |
| **10.0** | 66.7% | 13.27% | Chặn nhầm hơn 13% câu hỏi hợp lệ |
| **12.0** | 86.7% | 25.51% | Phá vỡ 1/4 số câu hỏi của hệ thống |

> [!WARNING]
> Không được mặc định lấy ngưỡng cố định 8.5 làm cơ chế từ chối (refusal gate) trên production. Điểm số retrieval thuần túy phụ thuộc vào độ dài câu và tần suất từ khóa, không phản ánh chính xác khả năng "không có thông tin". Cần kết hợp thẩm định ngữ nghĩa hoặc bộ phân loại intent chuyên biệt.

---

## 4. Kiểm Thử Cách Ly & Tính Toàn Vẹn Hệ Thống

Đã thiết lập bộ test chuyên biệt `tests/test_isolated_experiment.py` và chạy cùng các test suite liên quan:
1. `test_scope_isolation_prevents_main_graph_contamination`: Kiểm chứng mọi thao tác ghi trên scope thử nghiệm không thể rò rỉ hay thay đổi dù chỉ 1 node trong graph chính.
2. `test_precondition_detects_hash_or_fingerprint_mismatch`: Kiểm chứng cơ chế pre-check tự động từ chối bản patch nếu hash của record trong graph không khớp với bản đề xuất.
3. `test_quarantined_facts_are_excluded_from_graph_search`: Kiểm chứng cơ chế `review_status = 'quarantined'` loại trừ triệt để fact sai khỏi kết quả GraphSearch.
4. `test_repaired_fact_updates_endpoints_and_relation`: Kiểm chứng fact sau sửa được truy vấn chính xác theo quan hệ và entity mới.

**Kết quả chạy test:** 34/34 test cases passed (100%), thực thi trong 3.23s.

---

## 5. Hướng Dẫn Tái Tạo Thử Nghiệm

Mọi kết quả có thể được tái tạo độc lập bằng các câu lệnh PowerShell sau:

```powershell
# 1. Cấu hình môi trường kết nối Neo4j local (không gọi LLM)
$env:NEO4J_URI="bolt://127.0.0.1:7688"
$env:DATA_DIR="data"
$env:DOCUMENTS_DIR="data/documents"
$env:PYTHONPATH="."

# 2. Chạy dry-run kiểm tra tính khớp của các đề xuất sửa cạnh
python scripts/run_isolated_experiment.py --dry-run

# 3. Chạy toàn bộ thử nghiệm cách ly (clone scope -> baseline -> apply -> candidate -> compare -> teardown)
python scripts/run_isolated_experiment.py --apply

# 4. Chạy bộ kiểm thử cách ly và tính toàn vẹn
$env:RUN_NEO4J_TESTS="1"
python -m unittest tests/test_isolated_experiment.py
```

---

## 6. Lộ Trình Khuyến Nghị Cho Các Bước Kế Tiếp

1. **Giữ nguyên Graph Chính:** Tuyệt đối chưa áp dụng tự động các bản sửa vào graph chính cho đến khi hoàn thành rà soát các cạnh pending còn lại và có sự phê duyệt từ hội đồng chuyên môn.
2. **Ưu tiên rà soát 662 cạnh pending:** Tập trung theo thứ tự:
   - Các cạnh chứa số liệu tài chính, định mức ngày phép và thời hạn báo trước.
   - Các cạnh liên quan đến chính sách phúc lợi có điều kiện ràng buộc (`Season Ticket Loan`, `Learning Budget`, `Eyecare`).
   - Rà soát triệt để các câu mang ý phủ định để tránh lặp lại lỗi đảo ngược phủ định (negation inversion).
3. **Mở rộng Ontology biểu diễn phủ định:** Cân nhắc bổ sung quan hệ `PROHIBITS` hoặc thuộc tính qualifier `is_prohibited: true` để biểu diễn chuẩn xác các điều khoản cấm/không chi trả mà không cần gượng ép vào quan hệ `REQUIRES` hay ghi chú dạng văn bản tự do.
