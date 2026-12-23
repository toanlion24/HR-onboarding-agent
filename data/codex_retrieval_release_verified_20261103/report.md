# Retrieval release verification — 2026-11-03

## Kết quả

- Toàn bộ test suite: **278 passed, 46 skipped, 13 warnings, 29 subtests passed**. Không có test thất bại.
- Bộ kiểm thử tích hợp với Neo4j biệt lập: **13 passed** (`data/codex_retrieval_release_integration.log`).
- Service sau khi build/recreate: trang `/` và `/api/health` đều trả **HTTP 200**; trạng thái `healthy`, `semantic_index_ready=true`, Neo4j là primary store, graph revision `17`.
- Smoke GraphSearch trực tiếp: hai truy vấn pension trả 15 Facts; thời gian lần lượt **389.88 ms** và **308.62 ms**. Fact đầu tiên cho Grade 9–10 chứa bằng chứng `Grade 9 - 10: 6% employer matched`.
- Snapshot Neo4j trước/sau benchmark không đổi: 15,373 nodes, 22,325 relationships; SHA-256 `00b810df671524ecf2a26ece5dd77fe151c80c82c74fd2fc9bb33da13062f194`. Không gọi LLM trong benchmark.

## Paired benchmark: embedding-only (B) so với embedding + BFS candidate (C)

60 câu đóng băng, gồm 50 câu có nguồn hỗ trợ và 10 câu không có nguồn hỗ trợ. Đây là đánh giá **retrieval**, không phải đánh giá chất lượng câu trả lời do LLM tạo.

| Chỉ số | B: embedding-only | C: BFS candidate |
|---|---:|---:|
| Quote nguồn hoàn chỉnh được lấy / 50 câu hỗ trợ | 45/50 (90%) | 45/50 (90%) |
| Lỗi deadline | 1 | 1 |
| p50 của lần chạy thành công | 261.87 ms | 298.96 ms |
| p95 của lần chạy thành công | 515.12 ms | 672.65 ms |
| Case thực sự chọn Fact ở depth 2 | 0 | 0 |
| Vi phạm nhận dạng citation | 0 | 0 |

Hai timeout ghi nhận là `holiday_long_en` ở B (1,593.74 ms) và `flex_notice_vi` ở C (2,717.07 ms). Retrieval candidate không cải thiện số quote đúng trên bộ này; BFS candidate có latency cao hơn và không chọn được Fact depth 2. Vì vậy benchmark **chưa chứng minh lợi ích của BFS**. Giữ cờ BFS tắt mặc định cho đến khi bộ holdout có ca multi-hop thật sự được chọn ở depth 2 và cải thiện recall mà không vượt ngưỡng noise/latency.

## Giới hạn cần ghi rõ

- **Chưa đánh giá câu trả lời LLM**: độ đúng nội dung, điều kiện, con số và mức độ citation trong câu trả lời chưa được chấm; không thể dùng các chỉ số retrieval để suy ra câu trả lời chính xác.
- 45/50 quote recall cho thấy còn 5 câu có nguồn mà retrieval không đưa được quote hoàn chỉnh vào context. Hai lỗi deadline là một phần của phần thiếu này.
- 10/10 câu unsupported có kết quả được gắn `unknown_false_retrieval` trong benchmark; đây là tín hiệu cần đọc lại định nghĩa và kiểm tra thủ công từng case. Không diễn giải trực tiếp thành ảo giác câu trả lời, vì benchmark không gọi LLM.
- 46 test bị skip theo cấu hình môi trường; xem log test để biết từng skip. Không tính skip là pass.
- Container ứng dụng được khởi động lại sau khi build. Lần khởi động đầu phải tải/khởi tạo model embedding nên mất thêm thời gian; sau khi sẵn sàng, health và GraphSearch smoke đều trả thành công.

## Quyết định

**Service và pipeline retrieval sẵn sàng chạy smoke, nhưng nghiệm thu chất lượng đầu-cuối chưa hoàn tất.** Không bật BFS dựa trên benchmark hiện tại. Bước tiếp theo có giá trị là kiểm tra thủ công 5 câu thiếu quote, 10 ca unsupported và hai ca timeout; sau đó chạy tập câu hỏi multi-hop được xác nhận bằng evidence, rồi mới quyết định có bật BFS. Cần thêm vòng chấm câu trả lời LLM riêng trước khi tuyên bố nghiệm thu đầu-cuối.

## Artifact và log

- Benchmark: `summary.json`, `results.json`, `cases_frozen.json`, `verification.json`, `graph_verification.json` trong thư mục này.
- Test full suite: `data/codex_retrieval_release_verified_tests.log`.
- Integration tests: `data/codex_retrieval_release_integration.log`.
- Cypher PROFILE trước/sau đổi hydration query: `data/codex_retrieval_release_final_20261103/hydration_profile_repeated.json` (272,456 xuống 41,629 DB hits; cùng tập Fact ID trả về).
