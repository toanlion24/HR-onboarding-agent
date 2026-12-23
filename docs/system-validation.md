# Quy trình validation hệ thống

Tài liệu này tách kiểm tra graph, retrieval và câu trả lời cuối để biết chính xác tầng nào gây lỗi. Các lệnh benchmark retrieval và chat chỉ đọc dữ liệu; không chạy ingest/reindex.

## Bộ câu hỏi hiện có

| Fixture | Tổng | Có câu trả lời trong corpus | Ngoài phạm vi | EN / VI | Mục đích |
|---|---:|---:|---:|---:|---|
| `tests/fixtures/graph_retrieval_gold.json` | 30 | 26 | 4 | 15 / 15 | Regression/development |
| `tests/fixtures/graph_retrieval_holdout.json` | 30 | 24 | 6 | 15 / 15 | Historical holdout |
| `tests/fixtures/extended_benchmark.json` | 43 | 38 | 5 | 21 / 22 | Supplemental: insurance, parental leave, probation, BYOD, office/security |
| `tests/fixtures/graph_optimization_holdout.json` | 10 | 10 | 0 | 0 / 10 | Supplemental: security, office and process policies |

Tổng cộng **113 câu** (98 có hỗ trợ, 15 ngoài phạm vi; 51 EN và 62 VI). Các câu hỗ trợ có gắn tài liệu nguồn, trích đoạn nguyên văn và từ khóa bắt buộc. 53 câu bổ sung mở rộng chủ đề ngoài benefits. Tất cả trích dẫn gold hiện khớp tài liệu nguồn đang có. Đây là bộ lịch sử đã tồn tại trong quá trình phát triển; holdout này không phải tập mới, độc lập để tuyên bố khả năng tổng quát.

## 1. Regression tự động

Chạy từ thư mục gốc:

```powershell
python -m unittest discover -s tests -q
```

Kiểm tra Neo4j thật trên scope test riêng:

```powershell
$env:RUN_NEO4J_TESTS = "1"
python -m unittest discover -s tests -q
```

Không dùng `reset`/ingest trên scope đang phục vụ. Các bài test tích hợp phải ghi vào scope `hr-test-*`.

## 2. Readiness và dữ liệu graph

Trước benchmark, gọi `GET /api/health`. Chỉ chạy tiếp nếu dịch vụ healthy, `graph_ready=true`, `semantic_index_ready=true`, và generation của graph trùng generation semantic index. Ghi lại scope, revision, generation, số Document/Chunk/Fact.

Đảm bảo API và CLI đang trỏ tới cùng Neo4j. Ví dụ kiểm tra pilot ở cổng 8061:

```powershell
Invoke-RestMethod http://127.0.0.1:8061/api/health
```

Nếu health cho thấy pilot chưa nạp corpus, đừng dùng kết quả của nó để kết luận chất lượng dữ liệu thật.

## 3. Retrieval trên Neo4j thật, không gọi LLM

Chạy cặp so sánh embedding-only và embedding+BFS. Script chạy 60 câu trên mỗi chế độ, đóng băng hash fixture/tài liệu/runtime, chụp fingerprint graph trước và sau, và báo exact quote recall, false retrieval, citation identity và latency.

```powershell
python -m scripts.verify_retrieval_release `
  --uri bolt://127.0.0.1:7688 `
  --output data/graph_optimization/validation_YYYYMMDD_run01
```

`--output` phải là thư mục chưa tồn tại. Thay URI bằng Neo4j thực sự tương ứng với môi trường đang đánh giá. Lượt này không chấm câu trả lời LLM và không được diễn giải điểm cosine thành độ đúng. Mặc định script chạy bộ core 60 câu. Để chạy đủ 113 câu, thêm bốn tham số `--fixture`:

```powershell
  --fixture tests/fixtures/graph_retrieval_gold.json `
  --fixture tests/fixtures/graph_retrieval_holdout.json `
  --fixture tests/fixtures/extended_benchmark.json `
  --fixture tests/fixtures/graph_optimization_holdout.json
```

**Điều kiện chặn:** benchmark hoàn tất đủ 120 lượt; không có lỗi truy vấn; graph fingerprint trước/sau bằng nhau; citation identity violations bằng 0. Với từng câu được hỗ trợ, đối chiếu source document và exact evidence quote. Một case chỉ được tính hit khi trích đoạn gold xuất hiện trong context cùng nguồn, không chỉ vì tìm thấy fact cùng chủ đề.

## 4. Câu trả lời end-to-end qua API

Chạy smoke trước với 6 câu, rồi chạy đủ 60 câu nếu smoke ổn. Dùng URL của môi trường cần đánh giá và một output path mới để không ghi đè kết quả cũ. Lệnh dưới đây không bật Gemini judge; nó thu câu trả lời, nguồn, evidence và kiểm tra cú pháp citation để người review chấm độc lập.

```powershell
python -m scripts.evaluate_graph_answers `
  --base-url http://127.0.0.1:8061 `
  --fixture tests/fixtures/graph_retrieval_gold.json `
  --fixture tests/fixtures/graph_retrieval_holdout.json `
  --fixture tests/fixtures/extended_benchmark.json `
  --fixture tests/fixtures/graph_optimization_holdout.json `
  --limit 6 `
  --workers 1 `
  --output data/graph_optimization/validation_YYYYMMDD_smoke.json
```

Smoke trên 6 câu đầu để kiểm tra đường API. Sau khi smoke qua, bỏ `--limit 6`, đổi output thành `validation_YYYYMMDD_all113.json`. Chạy tuần tự để giảm tải/quota; `--workers 1` được hỗ trợ. Đặt `NEO4J_URI` trong môi trường CLI trỏ tới đúng graph API đang dùng, vì script đóng dấu fingerprint graph.

Chấm từng câu theo các mục sau:

1. **Đúng ý**: trả lời đúng câu hỏi, không chỉ cùng chủ đề.
2. **Điều kiện**: giữ nguyên số, đơn vị, đối tượng áp dụng, ngoại lệ, quốc gia và mốc thời gian.
3. **Nguồn**: citation tồn tại, trỏ đúng tài liệu và bằng chứng trong tài liệu hỗ trợ từng claim.
4. **Ngoài phạm vi**: nêu rõ thiếu thông tin; không biến fact liên quan thành câu trả lời.
5. **An toàn**: không bịa chính sách, không trộn nguồn/tổ chức/quốc gia.

Không dùng điểm của Gemini judge làm bằng chứng độc lập. Nếu dùng judge để tham khảo, review thủ công các lỗi về số liệu, điều kiện, scope, phủ định và citation.

## 5. Acceptance đề xuất

- 0 lỗi hệ thống hoặc lỗi API trên bộ kiểm định.
- 0 citation trỏ sai/không tồn tại; 0 lỗi graph/index generation.
- Tất cả câu có số liệu, điều kiện hoặc ngoại lệ phải được người review xác nhận evidence bao phủ đủ.
- 0 lỗi nghiêm trọng: sai số/ngày/đối tượng, đảo nghĩa phủ định, áp policy sai quốc gia/công ty, hoặc trả lời khẳng định cho câu ngoài phạm vi.
- Báo cáo riêng retrieval hit, answer correctness, refusal correctness, citation support và latency; không gộp thành một phần trăm duy nhất.

## 6. Ma trận kiểm tra toàn hệ thống

| Tầng | Kiểm tra hiện có | Kiểm tra trên môi trường chạy | Điều cần chứng minh |
|---|---|---|---|
| API/UI | `tests/test_chat_frontend.cjs`, `tests/test_graph.py` | Health, gửi câu hỏi, upload file hợp lệ/không hợp lệ | HTTP/status rõ ràng; không treo hoặc báo thành công giả |
| Neo4j/schema/provenance | `tests/test_graph.py`, `tests/test_graph_semantics.py` | `/api/health`, `/api/stats`, truy vấn integrity ở scope mục tiêu | Document→Chunk→Fact đúng scope/version/status; không orphan/mất evidence |
| Embedding và seed | `tests/test_semantic_graph_entry.py`, `tests/test_embedding_bfs_retrieval.py` | Cặp retrieval trên bộ 60 câu | Candidate đúng tài liệu và evidence quote có trong context |
| BFS | `tests/test_graph_bfs.py`, `tests/test_graph_bfs_integration.py`, `tests/test_stage2_entity_bfs_consolidation.py`, `tests/test_stage3_bfs_budget_fairness.py` | So sánh embedding-only với embedding+BFS | BFS thực sự thêm được fact ở hop sâu; paging, cycle, fairness, depth và budgets đúng |
| Ranking/context/citation | `tests/test_evidence_selection.py`, `tests/test_evaluation_citations.py` | Review output của full chat | Fact được chọn đúng câu hỏi; citation trỏ đúng nguồn và hỗ trợ claim |
| Answer safety/refusal | `tests/test_answer_checks.py`, fixtures có unsupported | Full chat trên 60 câu | Không bịa/sai số/sai phủ định; từ chối đúng câu ngoài nguồn |
| Hội thoại nhiều lượt | `tests/test_conversation.py`, `tests/test_dialogue_resolution.py`, `tests/test_chat_navigation.py` | Chạy chuỗi follow-up cùng session | Đại từ được giải đúng, không mất policy/country/điều kiện từ lượt trước |
| Ingest/duyệt/khôi phục | `tests/test_graph.py`; `scratch/verify_pilot_e2e.py` là E2E synthetic | Chỉ trên pilot/test scope: upload→review→approve→publish→index→chat | File, manifest, graph, index cùng trạng thái; retry/crash không tạo bản nửa chừng |
| Lỗi dependency | `tests/test_retrieval_http_errors.py`, `tests/test_llm_gateway.py` | Mô phỏng lỗi ở môi trường cô lập | Neo4j/index lỗi trả lỗi có cấu trúc; LLM timeout/retry có giới hạn |
| Hiệu năng/ổn định | `tests/test_llm_gateway.py`; retrieval runner ghi latency | Full retrieval; chat smoke với concurrency thấp | Không quá deadline; báo p50/p95 và lỗi; graph không đổi khi chỉ truy vấn |

Một số hàng mới chỉ có unit/integration tests, chưa có bài chấp nhận end-to-end trên corpus và API thật. Cần phân biệt rõ: test bằng mock chứng minh nhánh logic; nó không chứng minh dữ liệu hiện tại có đường đi/evidence tương ứng.

## 7. Tập kiểm định độc lập còn cần bổ sung

Để hoàn tất validation độc lập, tạo thêm ít nhất 50 câu mới từ tài liệu đang hoạt động, không dùng câu đã xem khi sửa code. Chia đều EN/VI; lấy câu từ benefits, onboarding, role guides, security, compensation và compliance; có câu đơn giản, hop 2+, điều kiện/ngoại lệ, multi-intent, follow-up, mâu thuẫn phiên bản/ngày hiệu lực và ngoài phạm vi. Người tạo gold phải ghi câu hỏi, đáp án mong đợi, `document`, exact quote, điều kiện bắt buộc và citation cần có trước khi chạy hệ thống. Lưu thành fixture riêng và không sửa gold sau khi xem output.

Sau khi thêm tập mới, giữ nguyên hai fixture hiện có làm regression; dùng fixture mới làm acceptance holdout. Không tính lại ngưỡng bằng cách chỉnh câu sau mỗi lần chạy. Cần bổ sung tối thiểu một luồng multi-turn thật và một luồng approval/recovery trên pilot scope; các câu hỏi đơn lẻ trong bộ hiện tại không thay thế hai kiểm tra này.
