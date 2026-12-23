# Báo Cáo Thử Nghiệm Tối Ưu Hóa Cạnh Graph & Benchmark Retrieval (Isolated Experiment v2)

**Thời điểm thực hiện:** 2026-10-26  
**Thư mục lưu trữ artifact:** `data/graph_optimization/isolated_experiment_20261026_v2/`  
**Git Commit:** `e10d07d3b6e2d993963a86b6ab87340e54df9d74`  
**Primary Graph Fingerprint:** `b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32`  
- Generation: `a78d332efd4f46abbf79a4994e8a230a`  
- Revision: `16`  
- Node count: `15,366`

---

## 1. Tổng Quan Hoàn Thiện 3 Điểm Trọng Yếu

Trong phiên làm việc này, toàn bộ 3 điểm còn thiếu của thử nghiệm tối ưu cạnh graph đã được hoàn thiện, kiểm chứng bằng code thực tế và vượt qua 100% các bộ kiểm thử đơn vị:

```mermaid
flowchart LR
    subgraph P1["Điểm 1: Ràng Buộc Snapshot & Binding Hash"]
        A["So khớp row_hash chuẩn queue"] --> B["Kiểm tra fingerprint, gen, rev"]
        B --> C["Chặn ghi vào scope chính (ScopeSafetyError)"]
        C --> D["Kiểm tra toàn vẹn nội dung & quan hệ clone"]
    end
    subgraph P2["Điểm 2: Bộ Test Precondition Thực Nghiệm"]
        E["8 test cases độc lập"] --> F["Kiểm tra rollback transaction"]
        F --> G["Phát hiện sửa evidence/endpoint"]
    end
    subgraph P3["Điểm 3: Bảo Toàn Điều Kiện Season Ticket Loan"]
        H["4 truy vấn song ngữ"] --> I["Xác nhận qua qualifiers, evidence, chunk_context"]
        I --> J["Không suy diễn sai cho nhân viên đang thử việc"]
    end
```

---

## 2. Chi Tiết Thực Thi Điểm 1: Kiểm Tra Snapshot & Hash Trước Khi Ghi

1. **Phương pháp Hash chuẩn hóa (`row_hash`):**
   - Áp dụng trực tiếp hàm `row_hash(row)` từ [`scripts/review_approved_facts.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/scripts/review_approved_facts.py) dựa trên chuỗi JSON canonical (`ensure_ascii=False, sort_keys=True`).
   - Trước khi so khớp với `binding_sha256` trong queue/proposals, thuộc tính `fact.scope` được chuẩn hóa về canonical scope (`hr-onboarding-agent`), bảo đảm kiểm tra đúng thực thể nguồn, kiểu thực thể, quan hệ, evidence và ngữ cảnh chunk gốc mà không bị lệch do scope thử nghiệm.
2. **Kiểm tra Snapshot 3 yếu tố:**
   - Đối chiếu đồng thời: `graph_fingerprint`, `generation` và `revision`. Nếu có bất kỳ sự sai lệch nào (dù chỉ tăng revision), hàm `validate_preconditions` lập tức trả về `valid: False` và dừng thực thi.
3. **Cơ chế Dừng An Toàn (`--apply` abort on failure):**
   - Trong [`scripts/run_isolated_experiment.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/scripts/run_isolated_experiment.py), cờ `--apply` luôn bắt buộc chạy `dry_run_patches` trước. Nếu dry-run phát hiện bất kỳ lỗi nào, script ném lỗi và kết thúc với mã lỗi 1, không tạo scope và không ghi vào database.
4. **Kiểm tra Precondition trực tiếp trên bản sao:**
   - Ngay sau khi nhân bản dữ liệu sang `hr-test-experiment-*`, script chạy lại `validate_preconditions` trên chính scope thử nghiệm trước khi áp dụng patch.
5. **Chốt chặn an toàn phạm vi ghi (`ScopeSafetyError`):**
   - Hàm `apply_patches_in_test_scope` từ chối dứt khoát nếu được truyền `scope="hr-onboarding-agent"`, `"production"`, `""` hoặc bất kỳ scope nào không bắt đầu bằng tiền tố `hr-test-`.
6. **Kiểm tra toàn vẹn bản sao trước khi sửa:**
   - Không chỉ so sánh số lượng node tổng quát, script đối chiếu:
     - Số lượng node theo từng label (`Document`, `Chunk`, `Entity`, `Fact`, `GraphState`).
     - Số lượng quan hệ theo từng loại (`CONTAINS`, `SUPPORTS`, `SUBJECT_OF`, `OBJECT`).
     - Checksum nội dung thực thể (`name`, `entity_id`) và fact (`evidence`, `relation`).
7. **Thực thi giao dịch nguyên tử (Transactional Atomicity):**
   - Mọi thay đổi (quarantine, replace, split) được gom trong một transaction duy nhất qua `Neo4jStore.write`. Nếu có bất kỳ lỗi nào xảy ra giữa chừng, toàn bộ giao dịch tự động rollback và không để lại trạng thái sửa đổi dở dang.

---

## 3. Chi Tiết Thực Thi Điểm 2: Bộ Test Precondition Thực Nghiệm

Đã tái cấu trúc toàn bộ [`tests/test_isolated_experiment.py`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/tests/test_isolated_experiment.py) để gọi trực tiếp các hàm cốt lõi (`validate_preconditions`, `apply_patches_in_test_scope`, `dry_run_patches`) thay vì viết lại logic giả lập:

| Test Case | Kịch bản kiểm thử | Kết quả thực tế |
| :--- | :--- | :---: |
| `test_valid_snapshot_and_hash_passes` | Chạy trên graph chính với snapshot và hash chuẩn từ `edge_patch_proposals.json` | **PASS** (39/39 verified) |
| `test_mismatched_snapshot_fingerprint_generation_revision_rejects` | Giả lập sai lệch fingerprint, generation hoặc revision | **PASS** (Phát hiện và từ chối) |
| `test_modified_record_hash_mismatch_rejects` | Sửa evidence/endpoint trong scope thử | **PASS** (Phát hiện hash sai) |
| `test_missing_fact_or_conflicting_proposals_rejects` | Fact không tồn tại hoặc proposal trùng lặp mâu thuẫn action | **PASS** (Báo lỗi cấu trúc) |
| `test_refuse_primary_scope_or_non_test_scope` | Gọi trực tiếp `apply_patches_in_test_scope("hr-onboarding-agent")` | **PASS** (`ScopeSafetyError`) |
| `test_scope_isolation_prevents_main_graph_contamination` | Ghi node vào scope thử nghiệm và kiểm tra graph chính | **PASS** (Graph chính bất biến) |
| `test_transactional_rollback_leaves_no_partial_edits` | Gây lỗi giữa chừng trong giao dịch ghi | **PASS** (Rollback hoàn toàn 0 edit) |
| `test_main_graph_remains_strictly_unchanged` | Kiểm tra node count (15,366), fingerprint, revision sau toàn bộ test | **PASS** (Chính xác 100%) |

---

## 4. Chi Tiết Thực Thi Điểm 3: Bảo Toàn Điều Kiện Retrieval Season Ticket Loan

Văn bản gốc tại [`benefits/season_ticket_loan.md`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/documents/benefits/season_ticket_loan.md) quy định:
> *"On completion of the probation period, we offer a season ticket loan up to the value of one month's net salary."*

### 4.1. Đánh giá cơ chế biểu diễn và truyền tải điều kiện
1. **Quan hệ đơn lẻ (Isolated Triple):**
   - Triple `(season ticket loan) -[APPLIES_TO]-> (Employee)` tự thân nó không mang điều kiện "sau thử việc".
   - Fact điều kiện tách rời `(season ticket loan) -[REQUIRES]-> (successful probation completion)` không đảm bảo luôn luôn xuất hiện đồng thời trong top-k khi truy vấn tập trung vào quyền hưởng ("Ai được vay?").
2. **Cơ chế bảo toàn thực tế:**
   - **Qualifiers:** Fact quyền hưởng được bổ sung thuộc tính qualifier `{"condition": "On completion of the probation period"}`.
   - **Verbatim Evidence:** Trường `evidence` của fact chứa nguyên văn: `"On completion of the probation period, we offer a season ticket loan"`.
   - **Chunk Context:** Thuộc tính `chunk_context` mang toàn bộ chunk gốc sang tầng synthesis.
   - **Service Context:** Hàm `HRKnowledgeBase._graph_context` kết hợp cả ba yếu tố trên đưa vào prompt hoặc câu trích dẫn `grounded_excerpt`.

### 4.2. Kết quả kiểm tra đối chiếu ngữ cảnh thực tế trên 4 câu hỏi

Kết quả trích xuất chi tiết được lưu tại [`condition_retrieval_checks.json`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)/hr-onboarding-agent/data/graph_optimization/isolated_experiment_20261026_v2/condition_retrieval_checks.json):

1. **"Ai được vay vé đi lại?"**
   - *Top-15 Hits:* Lấy được `(season ticket loan) -[HAS_LIMIT]-> (one month's net salary)` và `(season ticket loan) -[APPLIES_TO]-> (Employee)`.
   - *Context đưa tới synthesis:* Chứa đầy đủ điều kiện hoàn thành thử việc qua `qualifiers`, `evidence` và `chunk_context`.
   - *Grounded Excerpt:* `> On completion of the probation period, we offer a season ticket loan [2]`.
2. **"Tôi đang thử việc, có được vay không?"**
   - *Top-15 Hits:* Không lấy nhầm fact season ticket loan (do câu hỏi tập trung vào quy chế thử việc từ `probation.md`).
   - *Đánh giá an toàn ngữ nghĩa:* Hệ thống **không** suy diễn "đang thử việc" thành "được vay". Không xảy ra hiện tượng cấp quyền lợi sai cho nhân viên chưa qua thử việc.
3. **"Tôi đã hoàn thành thử việc, có thể đăng ký không?"**
   - *Top-15 Hits:* Lấy trúng `(season ticket loan) -[APPLIES_TO]-> (Employee)`.
   - *Context đưa tới synthesis:* Chứa đầy đủ ngữ cảnh `benefits/season_ticket_loan.md` và điều kiện hoàn thành thử việc.
4. **"What are the eligibility conditions for the season ticket loan?"**
   - *Top-15 Hits:* Lấy đủ 4 facts liên quan trực tiếp đến Season Ticket Loan (limit, applies_to, receipt requirement, PAYE repayment).
   - *Context đưa tới synthesis:* Chứa đầy đủ mọi điều kiện luật định và quy định nội bộ từ văn bản nguồn.

> [!IMPORTANT]
> **Giới hạn cần ghi rõ:** Điều kiện "sau thử việc" được bảo toàn chủ yếu thông qua **`chunk_context`**, **`evidence`** và **`qualifiers`** đi kèm fact, **không phải** do mọi triple đơn lẻ tự thân biểu diễn đầy đủ. Tầng tạo câu trả lời phụ thuộc vào việc đọc các trường ngữ cảnh này.

---

## 5. Kết Quả Benchmark Đối Chiếu Trên Scope Thử Nghiệm

Benchmark được thực hiện bằng cùng một cấu hình và cùng 4 bộ fixtures tiêu chuẩn (113 câu hỏi: 98 câu supported, 15 câu unsupported) giữa Baseline và Candidate đã áp dụng 39 đề xuất sửa cạnh:

### 5.1. Bảng số liệu tổng hợp

| Metric | Baseline (Scope Thử Nghiệm Trước Sửa) | Candidate (Scope Thử Nghiệm Sau Sửa) | Chênh lệch (Diff) | Đánh giá |
| :--- | :---: | :---: | :---: | :--- |
| **Document Hit@15 (Tỷ lệ)** | **98/98** (100.0%) | **98/98** (100.0%) | 0 | Giữ vững 100% tìm đúng tài liệu |
| **Evidence Hit@15 (Tỷ lệ)** | **89/98** (90.82%) | **89/98** (90.82%) | 0 | Đúng 89 trên tổng số 98 câu supported |
| **Evidence MRR (tuned_new_holdout)** | 0.3500 | **0.3583** | **+0.0083** | Cải thiện thứ hạng do dọn dẹp cạnh rác |
| **Số câu bị mất Hit (Missed Hits)** | — | **0 câu** | 0 | Không có câu nào bị mất hit |
| **Số câu bị tụt Rank (Rank Drops)** | — | **0 câu** | 0 | **Không tụt dù chỉ 1 bậc** trên toàn bộ 98 câu |
| **Số câu tăng Rank (Rank Improvements)** | — | **1 câu** | +1 | Câu `probation_duration_vi` tăng thứ hạng |
| **Số câu giữ nguyên Rank** | — | **97 câu** | — | Ổn định tuyệt đối |

---

## 6. Thống Kê Kiểm Thử Thực Tế (Test Execution)

Toàn bộ quá trình chạy kiểm thử không gọi LLM được ghi nhận chi tiết tại [`tests.log`](file:///c:/Users/Admin/OneDrive/Documents/AIE(KS)\hr-onboarding-agent\data\graph_optimization\isolated_experiment_20261026_v2\tests.log):
- **Tổng số test cases thực tế đã chạy:** **38 tests**
- **Passed:** **38 tests** (100%)
- **Failed:** **0 tests**
- **Skipped:** **0 tests**
- **Thời gian chạy test:** 8.24s

Danh sách các suite đã chạy thành công:
1. `tests/test_isolated_experiment.py`: 8 tests (Preconditions, Scope Safety, Hash Mismatch, Isolation, Rollback, Main Graph Verification).
2. `tests/test_review_fixes.py`: 9 tests (Date Filters, Fallback & Units, Review Protocol).
3. `tests/test_answer_checks.py`: 4 tests (Deterministic Citation, Unsupported Additions).
4. `tests/test_evaluation_citations.py`: 1 test (Unicode vs Standard Citations).
5. `tests/test_chat_navigation.py`: 5 tests (Navigation & Search Failure Handling).
6. `tests/test_english_restoration.py`: 3 tests (Snapshot Integrity & Provenance).
7. `tests/test_query_guidance.py`: 5 tests (Intent Parsing & Query Guidance).

---

## 7. Đánh Giá Khả Năng Áp Dụng 39 Đề Xuất & Trạng Thái Cuối Cùng

### 7.1. Đánh giá 39 thay đổi
- **33 đề xuất Quarantine:** Đủ điều kiện phê duyệt áp dụng. Loại bỏ triệt để 6 lỗi đảo ngược phủ định nghiêm trọng (ngân sách học tập) và các cạnh gây ô nhiễm index ứng tuyển mà không làm suy giảm thứ hạng của bất kỳ câu hỏi nào.
- **5 đề xuất Replace:** Đủ điều kiện phê duyệt áp dụng. Sửa đúng predicate và endpoint ontology cho CycleScheme, Work Ready và Equal Opportunities Policy.
- **1 đề xuất Split:** Đủ điều kiện phê duyệt áp dụng. Tách quan hệ áp dụng Season Ticket Loan kèm qualifier điều kiện và fact hoàn thành thử việc.
- **Tổng cộng:** **39/39 đề xuất đã được kiểm chứng đầy đủ điều kiện kỹ thuật.**

### 7.2. Giới hạn còn lại
- **662 cạnh pending:** Vẫn giữ nguyên trạng thái `pending`. Cần tiếp tục các đợt rà soát bán tự động tiếp theo trước khi xem xét áp dụng toàn diện.
- **Biểu diễn phủ định trong ontology:** Cần xem xét bổ sung chính thức quan hệ `PROHIBITS` hoặc thuộc tính phủ định có cấu trúc thay vì chỉ dựa vào `chunk_context`.

### 7.3. Trạng thái hệ thống
- **Graph chính (`hr-onboarding-agent`):** Nguyên vẹn 100% (Node count: 15,366; Fingerprint: `b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32`).
- **Dữ liệu nguồn (`data/documents/`):** Nguyên vẹn 100%.
- **Quyết định:** Dừng lại ở trạng thái **“SẴN SÀNG DUYỆT ÁP DỤNG” (Ready for Approval)**, tuyệt đối không tự ý áp dụng lên graph chính.
