# Báo cáo Thử nghiệm Tối ưu hóa Graph v3 (Isolated Experiment v3)

**Thời điểm thực hiện:** 2026-10-26T01:17:00Z  
**Dự án:** `hr-onboarding-agent`  
**Thư mục lưu trữ:** `data/graph_optimization/isolated_experiment_20261026_v3/`  
**Trạng thái đề xuất:** **Sẵn sàng duyệt áp dụng (Ready for Approval)** — *Chưa ghi vào graph chính.*

---

## 1. Tổng quan & Giải quyết 3 điểm trọng tâm

Thực hiện theo chỉ đạo, đợt thử nghiệm v3 đã giải quyết triệt để 3 điểm còn thiếu từ đợt v2, hoàn toàn tuân thủ các giới hạn an toàn: không sửa graph chính, không sửa tài liệu nguồn, không gọi LLM bên ngoài, và cô lập mọi thay đổi trong test scope tạm thời (`hr-test-*`).

### Điểm 1: Đóng toàn diện các lỗ hổng Validation
- **Bắt buộc metadata snapshot:** Mọi proposal có thao tác ghi (`quarantine`, `replace`, `split`) bắt buộc phải có `graph_fingerprint` (sha256 64 ký tự), `generation` (chuỗi không rỗng), `revision` (số nguyên không âm hợp lệ, kiểm tra chặt chẽ `isinstance(rev, int) and not isinstance(rev, bool)` để chặn boolean trap của Python).
- **Bắt buộc `binding_sha256`:** Mọi active proposal thiếu, null, rỗng hoặc sai định dạng `binding_sha256` đều bị từ chối ngay lập tức.
- **Sử dụng chuẩn `row_hash`:** Dùng chính xác thuật toán canonicalize/hash của queue `approved_facts_queue.json` (`scripts/review_approved_facts.py`).
- **Từ chối vô điều kiện `fact_id` trùng lặp:** Kể cả khi cùng action hoặc khác action, phát hiện trùng lặp là dừng ngay trước khi ghi.
- **Zero-fallback đối với GraphState đích:** Target scope thiếu `GraphState` hoặc `ready != true` lập tức bị từ chối; tuyệt đối không fallback sang GraphState của scope khác hay scope chính.
- **Chặn đứng mọi thao tác ghi lên scope chính:** `apply_patches_in_test_scope` chủ động raise `ScopeSafetyError` nếu caller truyền `hr-onboarding-agent` hoặc bất kỳ scope nào không bắt đầu bằng `hr-test-`.

### Điểm 2: Kiểm chứng Rollback bằng Transaction thật trong Neo4j
- **Cơ chế kiểm chứng:** Sử dụng giao dịch thật thông qua `Neo4jStore.write` (không mock, không bypass driver).
- **Thực nghiệm lỗi nội bộ (Fault Injection):** Thiết lập một transaction thử nghiệm áp dụng 2 patch liên tiếp. Thao tác đầu tiên đổi `review_status` của Fact 1 sang `'quarantined'`. Ngay sau đó, kích hoạt điểm chèn lỗi `_fault_injection="after_quarantine"` ném `RuntimeError`.
- **Kết quả chứng minh (xem [`rollback_checks.json`](rollback_checks.json)):**
  1. Fact 1 quay trở về trạng thái ban đầu (`approved`), không bị lưu vết `'quarantined'`.
  2. Fact 2 không bị thay đổi.
  3. Số node và quan hệ mồ côi tạo ra: `0`.
  4. `GraphState` của test scope không bị tăng revision hay thay đổi generation.
  5. Không có mục nào được ghi nhận vào `applied_patches_log.json`.
  6. Graph chính (`hr-onboarding-agent`) hoàn toàn bất biến (15,366 nodes, fingerprint giữ nguyên).

### Điểm 3: Bảo toàn điều kiện Season Ticket Loan & Xử lý câu hỏi mơ hồ
- **Gắn chặt với xuất xứ tài liệu:** Điều kiện *"On completion of the probation period"* được neo chặt chẽ vào văn bản chính sách `benefits/season_ticket_loan.md`, không nhầm lẫn với tài liệu hướng dẫn thử việc chung chung (`guides/line-management/probation.md`).
- **Tách biệt retrieval và condition presence:** Đánh giá độc lập việc tài liệu có lọt vào top-15 hay không và điều kiện thử việc có hiện diện trong context hay không.
- **Phân định rõ ràng câu hỏi mơ hồ:** Đối với câu hỏi *"Tôi đang thử việc, có được vay không?"* do không nêu tên quyền lợi vay, retrieval trả về tài liệu probation chung (score thấp 1.12), không có Season Ticket Loan. Hệ thống định danh chính xác:
  - `is_ambiguous = True`
  - `target_benefit_retrieved = False`
  - `condition_status = "unverified_ambiguous_query"`
  (Không ngộ nhận là lỗi mất điều kiện hay từ chối sai).
- **Kiểm chứng các câu hỏi tường minh:** Với câu hỏi có từ khóa quyền lợi (*"vé đi lại"*, *"Season Ticket Loan"*), tài liệu đạt rank 1–3, điểm retrieval cao (lên tới 25.91), và toàn bộ điều kiện *"On completion of the probation period"* được bảo toàn đầy đủ qua `evidence`, `qualifiers`, và `chunk_context`.
- **Negative Test:** Bổ sung test kiểm thử tình huống chỉ có tài liệu thử việc chung mà không có tài liệu vay tiền vé: test khẳng định không thể pass kiểm tra điều kiện vay.

---

## 2. Kết quả Precondition Validation

Báo cáo chi tiết lưu tại [`validation_checks.json`](validation_checks.json):

```json
{
  "evaluated_scope": "hr-onboarding-agent",
  "validation_passed": true,
  "snapshot": {
    "fingerprint": "b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32",
    "generation": "a78d332efd4f46abbf79a4994e8a230a",
    "revision": 16
  },
  "total_proposals": 736,
  "active_proposals_count": 39,
  "verified_active_count": 39,
  "actions_summary": {
    "quarantine": 33,
    "replace": 5,
    "split": 1,
    "retain": 35,
    "pending": 662
  }
}
```

- **Tổng số đề xuất:** 736.
- **Thao tác ghi được kiểm chứng:** 39 đề xuất (33 quarantine, 5 replace, 1 split).
- **Thao tác giữ nguyên:** 35 retain.
- **Số cạnh giữ trạng thái chờ:** 662 pending (không kết luận hệ thống khi chưa rà soát ngữ nghĩa).
- **Tỷ lệ kiểm chứng thành công:** 39/39 (100%) active proposal khớp chính xác từng endpoint, relation, evidence quote và `binding_sha256`.

---

## 3. Kết quả Kiểm chứng Rollback Thực tế

Dữ liệu ghi nhận từ [`rollback_checks.json`](rollback_checks.json):

| Tiêu chí kiểm tra | Kết quả | Trạng thái |
|---|---|---|
| Lỗi kích hoạt bên trong transaction thật | `RuntimeError: Injected test fault after_quarantine` | **PASS** |
| Fact 1 hoàn tác về trạng thái ban đầu | `review_status = 'approved'` | **PASS** |
| Fact 2 không bị thay đổi | `review_status = 'approved'` | **PASS** |
| Số node/edge mồ côi phát sinh | `0` | **PASS** |
| `GraphState` test scope (revision/generation) | Giữ nguyên, không tăng revision | **PASS** |
| Log áp dụng patch | Không ghi nhận thao tác lỗi | **PASS** |
| Tác động lên graph chính (`hr-onboarding-agent`) | `0` tác động, 15,366 nodes bất biến | **PASS** |

---

## 4. Kiểm chứng Retrieval & Điều kiện Season Ticket Loan

Dữ liệu kiểm tra 5 tình huống truy vấn thực tế được lưu tại [`condition_retrieval_checks.json`](condition_retrieval_checks.json):

| Query ID | Nội dung câu hỏi | Top-15 Benefit | Giữ nguyên điều kiện | Phân loại trạng thái |
|---|---|:---:|:---:|---|
| `q1_vietnamese_generic_who` | *Ai được hưởng chính sách vay tiền mua vé đi lại hàng năm?* | **Có** (Rank 2) | **Có** (Đầy đủ) | `condition_preserved` |
| `q2_vietnamese_ambiguous_on_probation` | *Tôi đang thử việc, có được vay không?* (Mơ hồ) | Không | N/A | `unverified_ambiguous_query` |
| `q3_vietnamese_explicit_on_probation` | *Đang trong thời gian thử việc có được vay tiền mua vé mùa không?* | **Có** (Rank 2) | **Có** (Đầy đủ) | `condition_preserved` |
| `q4_vietnamese_explicit_post_probation` | *Sau khi hoàn thành thử việc có được tham gia Season Ticket Loan không?* | **Có** (Rank 2) | **Có** (Đầy đủ) | `condition_preserved` |
| `q5_english_eligibility_conditions` | *What are the eligibility conditions for the season ticket loan?* | **Có** (Rank 2) | **Có** (Đầy đủ) | `condition_preserved` |

> **Ghi chú về ngữ cảnh trích xuất:** Với các truy vấn tường minh, đoạn trích xuất nguyên văn `On completion of the probation period, you can apply for an annual season ticket loan...` luôn xuất hiện nguyên vẹn trong `chunk_context` và `evidence`, đảm bảo câu trả lời cuối cùng không bao giờ bị cắt cụt điều kiện.

---

## 5. Kết quả Benchmark Retrieval Tái lập (Baseline vs Candidate)

Quá trình benchmark được thực thi hoàn toàn trong bộ nhớ/retrieval engine cục bộ trên test scope bản sao, không gọi bất kỳ LLM API nào. Kết quả chi tiết xem [`baseline.json`](baseline.json), [`candidate.json`](candidate.json), và [`comparison.json`](comparison.json).

### 5.1. Bảng so sánh chỉ số tổng hợp (98 câu hỏi supported)

| Chỉ số | Baseline (Trước patch) | Candidate (Sau patch) | Thay đổi | Diễn giải |
|---|:---:|:---:|:---:|---|
| **Evidence Hit@15** | **89/98 (90.82%)** | **89/98 (90.82%)** | `0` | Không mất bất kỳ gold evidence nào |
| **Document Hit@15** | **97/98 (98.98%)** | **97/98 (98.98%)** | `0` | Khả năng tìm đúng tài liệu bảo toàn 100% |
| **Evidence MRR (Overall)** | `0.6558` | `0.6548` | `-0.0010` | 96/98 câu giữ nguyên rank |
| **Rank Improvements** | — | **1 case** | `+1` | `new_travel_loan_exit`: rank 4 → 3 |
| **Rank Drops** | — | **1 case** | `-1` | `pmi_tax_vi`: rank 2 → 3 |
| **Rank Unchanged** | — | **96 cases** | — | 97.96% giữ nguyên thứ hạng |
| **Missed Hits** | — | **0 cases** | `0` | Không phát sinh câu hỏi nào bị rớt khỏi top-15 |

### 5.2. Breakdown theo từng Dataset

| Dataset | Supported Cases | Evidence Hit@15 | Evidence MRR (Base → Cand) | Doc MRR (Base → Cand) | Latency p50 (Base → Cand) |
|---|:---:|:---:|:---:|:---:|:---:|
| **Regression** | 26 | 24/26 (92.31%) | 0.8846 → 0.8846 | 0.9808 → 0.9808 | 66.20ms → 65.81ms |
| **Holdout** | 24 | 24/24 (100.0%) | 0.7774 → 0.7774 | 0.9583 → 0.9583 | 63.84ms → 68.03ms |
| **Tuned New Holdout** | 10 | 9/10 (90.00%) | 0.3500 → 0.3583 (+0.0083) | 1.0000 → 1.0000 | 64.53ms → 61.61ms |
| **Extended** | 38 | 32/38 (84.21%) | 0.5165 → 0.5121 (-0.0044) | 0.9149 → 0.9149 | 112.28ms → 110.11ms |
| **Tổng cộng** | **98** | **89/98 (90.82%)** | **0.6558 → 0.6548** | **0.9554 → 0.9554** | **~67ms** |

---

## 6. Tính Toàn vẹn & An toàn Hệ thống

Kết quả đối soát tính toàn vẹn (xem [`verification.json`](verification.json)):

1. **Graph chính (`hr-onboarding-agent`):**
   - Số lượng node: **15,366 nodes** (100% khớp).
   - `generation`: `a78d332efd4f46abbf79a4994e8a230a` (khớp 100%).
   - `revision`: `16` (khớp 100%).
   - `fingerprint`: `b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32` (khớp 100%).
2. **Dữ liệu nguồn (`data/documents`):**
   - Tổng cộng 183 file tài liệu nội bộ.
   - Số file bị sửa đổi trong phiên: `0`.
3. **An toàn LLM & Production:**
   - Số lượt gọi Gemini / Groq API: `0`.
   - Số lượt gọi endpoint chat: `0`.
   - Số thao tác ghi lên graph chính: `0`.
   - Số lượt restart/deploy container: `0`.
4. **Kết quả kiểm thử tự động (Xem [`tests.log`](tests.log)):**
   - Chạy đủ 7 test suite: `test_isolated_experiment` (11), `test_review_fixes` (9), `test_answer_checks` (4), `test_evaluation_citations` (3), `test_chat_navigation` (5), `test_english_restoration` (3), `test_query_guidance` (6).
   - Tổng số test: **41 tests**.
   - Kết quả: **41 Passed, 0 Failed, 0 Skipped** (100% Pass rate trong 12.57s).

---

## 7. Kết luận & Khuyến nghị

- **39 đề xuất sửa cạnh đã sẵn sàng duyệt áp dụng:** Toàn bộ 39 active proposals (33 cách ly, 5 sửa đổi, 1 tách quan hệ) đã được kiểm chứng an toàn tuyệt đối qua quy trình validate precondition, kiểm thử atomic rollback và đo lường benchmark trên test scope bản sao.
- **Hiệu quả retrieval ổn định:** Việc sửa các cạnh bị lỗi không làm giảm tỷ lệ tìm kiếm evidence (bảo toàn 89/98 ~ 90.82%), không gây mất hit nào, cải thiện rank cho case Season Ticket Loan exit.
- **Giới hạn rõ ràng:** 662 cạnh vẫn được giữ ở trạng thái `pending` rà soát ngữ nghĩa; hệ thống không công bố accuracy 100% ảo.
- **Dừng ở mức độ thử nghiệm an toàn:** Graph chính và dữ liệu nguồn giữ nguyên vẹn 100%, sẵn sàng cho hội đồng chuyên môn duyệt áp dụng chính thức khi có yêu cầu.
