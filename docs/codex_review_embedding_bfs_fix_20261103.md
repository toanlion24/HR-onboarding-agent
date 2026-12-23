# Kiểm tra lại đợt sửa Embedding + BFS — 03/11/2026

## Kết luận

**Có tiến bộ thực chất, nhưng chưa GO cho production.** Không cần mở lại một vòng review toàn dự án hoặc xây lại graph. Còn ba nhóm trong phạm vi sửa đã giao: một coordinator, scoring/admission có ngân sách, và đánh giá có đủ bằng chứng.

Review không sửa runtime, graph, corpus hay `.env`, không gọi provider LLM. Kiểm tra bằng code, test, mock probes và image thử nghiệm biệt lập.

## Các lỗi đã xác nhận được sửa

| Lỗi cũ | Kết quả kiểm tra mới |
|---|---|
| Blacklist OOD và guard hardcode Season/Cycle | Không còn blacklist/early return và cặp substring filter trong coordinator mới |
| BFS gán điểm 0.60, ép slot depth 2 | Đã encode passage BFS, tính cosine và bỏ slot ép depth 2 |
| Duplicate Fact lớp đầu làm mất bridge | Probe A→B→C đã mở batch A rồi B, đạt depth 2 và lấy hai Fact |
| Citation treo khi budget quá nhỏ | Probe max_chars=1 trả context/citation/source rỗng |
| Nuốt lỗi graph state cuối | Probe ném GraphUnavailable, không trả evidence |
| State đọc sai scope | Neo4jStore.state đã nhận scope; coordinator truyền scope rõ ràng |
| Image thiếu NumPy/encoder | Tự chạy container từ image hr-graph-agent:test-embedding-bfs-fix, network disabled, import app.main/NumPy/sentence_transformers thành công: CODEX_IMAGE_IMPORT_OK |
| Điểm carry-over do có HiBob | Metric đã bỏ synonym sai đó và bỏ ghép các từ rời để đủ điểm |

Image import PASS chỉ chứng minh dependency và import, chưa phải full readiness/retrieval/live integration của deployment mới. Production container không bị restart.

## 1. [P1] Scoring mới nằm ngoài deadline và gây tăng độ trễ lớn

Vị trí: `app/rag/graph_retrieval.py:503–535,525–564`.

Code kiểm tra state cuối xong mới encode lại query và toàn bộ passage BFS. Bước scoring này không kiểm tra remaining deadline, không có budget riêng và không cache/reuse vector. Giới hạn thời gian retrieval vì vậy chưa bao phủ toàn pipeline.

Probe độc lập dùng virtual clock, timeout=10 ms: scoring mất 2.000 ms nhưng vẫn trả hai Fact, stop_reason=max_depth, không báo deadline. Không phải chỉ cold-load chậm: scoring ở warm path cũng nằm ngoài budget.

Artifact benchmark mới cũng ghi:

- B p50=481,50 ms; p95=1.077,41 ms.
- C p50=4.143,59 ms; p95=9.301,22 ms.
- Evidence recall B=C=64,22%; multi-intent B=C=70% theo metric hiện tại.

Đây là bằng chứng C chưa mang lại lợi ích đo được để bù chi phí. Cần reuse query vectors, dùng cache passage theo text/model contract hoặc vector index phù hợp, giới hạn scoring batches và dừng theo thời gian còn lại. Không tăng timeout để gọi đây là đã sửa deadline.

## 2. [P1] Chưa gom mọi route về một coordinator

Vị trí: `app/rag/service.py:440–442,613–741`; `tests/test_codex_embedding_bfs_fixes.py:425–430`.

Khi multihop_enabled=true, answer vẫn vào _answer_multihop cũ, lập plan rồi tạo MultiHopCoordinator. Coordinator cũ gọi search_fn vốn đã có semantic+BFS bên trong, nên vấn đề budget/traversal lồng chưa được đóng.

Probe có flag=true và plan hai requirements: **old_coordinator_called=true, unified_answer_called=false**. Không gọi LLM hay Neo4j thật trong probe.

Test mang comment “Single coordinator” hiện chỉ kiểm tra is_compound_question không import concepts, không kiểm tra dispatch. Bảng issue_closure đánh dấu mục này ĐÃ ĐÓNG là chưa đúng bằng chứng.

Cần chuyển cả direct và multi-intent qua cùng entry point, truyền requirements vào một coordinator. Regression phải assert không khởi tạo coordinator cũ và budget dùng chung khi bật flag.

## 3. [P1] Semantic admission chưa áp dụng đồng đều cho Entity hits

Vị trí: `app/rag/graph_retrieval.py:343–368,525–565`.

Đã có scoring thật cho `origin=bfs`, nhưng Fact direct/semantic_entity vẫn giữ candidate/seed score. Entity similarity không bảo đảm mọi Fact adjacent liên quan với câu hỏi. `eligible_candidates` còn cho mọi origin khác BFS đi qua bằng điều kiện `or ev.origin != 'bfs'`.

Vì vậy việc xóa blacklist là đúng, nhưng chưa có cơ chế admission tổng quát thay thế cho toàn bộ bằng chứng. Benchmark ghi OOD rejection=0% nghĩa là retrieval còn lấy Fact cho cả 15 ca OOD; **không được diễn giải thành model đã hallucinate 15/15** vì đây là retrieval metric, chưa chấm câu trả lời.

Cần kiểm tra relevance/admission của Fact thuộc mọi origin bằng cùng contract; Entity seed score chỉ hỗ trợ tìm điểm vào. Chọn/calibrate trên development với positive controls và unknown, không đưa blacklist trở lại. LLM entailment judge có thể là thí nghiệm sau, chưa phải bước bắt buộc để sửa lỗi admission này.

## 4. [P2] Đánh giá đã trung thực hơn nhưng chưa đủ để kết luận chất lượng

Vị trí: `scripts/run_benchmark_bc.py:57–100,190–236,285–299`; `scripts/run_answer_eval_bc.py:174–216`.

- Đã bỏ auto-win theo số Fact/depth và lưu raw response, nhưng direct/trap vẫn có thể tự gán TIE kèm nhận định “đúng con số/trích dẫn” chỉ vì không có answer_checks hay hai file cụ thể. Trạng thái đúng phải là PENDING khi chưa có claim-based review.
- Evidence metric vẫn là phrase/synonym matching, chưa có quote/Chunk/Fact binding và điều kiện bắt buộc. Ví dụ “salary deduction” không tự đồng nghĩa salary sacrifice; không dùng metric này để khẳng định đúng chế độ hưởng.
- Precision vẫn tính đúng Document, policy bleed vẫn suy từ đồng xuất hiện hai file; không phải đánh giá attribution từng claim. Câu so sánh chính sách có thể hợp lệ khi dùng hai nguồn.
- Baseline A vẫn được hardcode từ kết quả cũ khác gold/metric. Không coi chênh lệch A/B/C là paired improvement trên cùng protocol.
- Chưa có integration Neo4j biệt lập mới được lưu trong artifact đợt sửa. Full pytest với integration skipped không đóng yêu cầu đó.

Việc chưa gọi lại 15 paired LLM khi retrieval fail gate là đúng phạm vi. Không yêu cầu chạy thêm LLM để che các gate retrieval chưa đạt.

## Giới hạn giải thích nguyên nhân và số liệu graph

Chưa có phân tích connectivity/path cụ thể chứng minh graph thiếu cạnh liên tài liệu là nguyên nhân chính. Khi coordinator/scoring/budget còn các vấn đề trên, chưa thể quy kết chung do dữ liệu graph và đề xuất re-index.

Báo cáo mới ghi 6.736 “nodes”, 6.931 “edges” là tên metric business cũ: số Entity và Fact, không phải tổng physical nodes/relationships. Không dùng để thay thế thống kê Document/Chunk/Fact và cạnh vật lý. Hash trước/sau trong artifact trùng nhau; lượt review không tự export lại toàn graph.

## Kiểm chứng và tiêu chí đóng lượt này

Probe: `scratch/review_embedding_bfs_fix_20261103.py`.
Kết quả: `data/codex_embedding_bfs_fix_review_probes.json`.
Test log: `data/codex_embedding_bfs_fix_review_tests.log`.

Kết quả chạy lại: **254 passed, 50 skipped**, 29 subtests passed, 13 warnings trong 132,44 giây. Không tính skipped thành live integration PASS. Image import thử nghiệm đã thực hiện bằng container `--rm --network none`, container đã tự xóa; hai container production vẫn chạy, không restart.

Giữ nguyên graph. Chỉ đóng ba nhóm đang mở: route coordinator, scoring/admission/deadline, evaluation/integration. Khi đó chạy lại B/C một lần trên phiên bản/hash cố định và báo GO/NO-GO theo gate; không mở rộng thêm tính năng hoặc tiếp tục sửa từng câu holdout.
