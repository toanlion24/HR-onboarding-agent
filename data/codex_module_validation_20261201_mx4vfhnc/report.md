# Validation độc lập của Codex

- Bộ 86 ca: 66 PASS, 17 FAIL, 0 BLOCKED, 3 NOT_RUN.
- Điểm trên ca đã kiểm chứng: 66/83 (79.5%). Độ phủ: 83/86 (96.5%).
- Ca critical FAIL: CFG-03, ING-02, JOBS-03, IDX-04, BFS-05, DIALOG-03, GEN-01, GEN-02, HTTP-01, EVAL-01.
- Anti báo 72 PASS, 3 FAIL, 11 BLOCKED. Các lượt dùng môi trường khác nhau và các nhóm ca đã kiểm chứng không trùng hoàn toàn. Đối chiếu theo ID ở comparison.md.
- Python cục bộ: 307 passed, 46 skipped, 29 subtests passed. Frontend Node: 2/2.
- Neo4j riêng 5.26.29, snapshot revision 17 với 15.373 node và 22.325 quan hệ. 113 câu chạy qua app Python cục bộ. Smoke Docker build từ repo đạt health và chat HTTP 200 sau khi dùng giá trị .env đã được parse. Phép đo dùng lại chỉ mục đóng băng build_20261117_120341_ace945fc.
- Lượt Neo4j rộng có 13 lỗi gồm deadlock lúc khởi tạo schema đồng thời, timeout và thiếu/lệch chỉ mục trong fixture. Lượt Neo4j mục tiêu và lượt bật phục hồi index có log riêng.

## Điểm theo module

| Module | PASS | FAIL | BLOCKED | NOT_RUN | Điểm | Độ phủ |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| CFG | 4 | 1 | 0 | 0 | 4/5 | 5/5 |
| LOAD | 5 | 0 | 0 | 0 | 5/5 | 5/5 |
| EXT | 5 | 0 | 0 | 0 | 5/5 | 5/5 |
| ING | 3 | 2 | 0 | 0 | 3/5 | 5/5 |
| JOBS | 3 | 1 | 0 | 0 | 3/4 | 4/4 |
| STORE | 5 | 0 | 0 | 0 | 5/5 | 5/5 |
| EMB | 4 | 0 | 0 | 0 | 4/4 | 4/4 |
| IDX | 4 | 1 | 0 | 0 | 4/5 | 5/5 |
| SEARCH | 4 | 0 | 0 | 0 | 4/4 | 4/4 |
| BFS | 5 | 1 | 0 | 0 | 5/6 | 6/6 |
| PLAN | 4 | 0 | 0 | 0 | 4/4 | 4/4 |
| DIALOG | 2 | 2 | 0 | 0 | 2/4 | 4/4 |
| CTX | 3 | 1 | 0 | 0 | 3/4 | 4/4 |
| GEN | 1 | 4 | 0 | 0 | 1/5 | 5/5 |
| LLM | 4 | 0 | 0 | 0 | 4/4 | 4/4 |
| HTTP | 2 | 2 | 0 | 0 | 2/4 | 4/4 |
| UI | 3 | 0 | 0 | 1 | 3/3 | 3/4 |
| OPS | 1 | 1 | 0 | 2 | 1/2 | 2/4 |
| EVAL | 4 | 1 | 0 | 0 | 4/5 | 5/5 |

## Retrieval và câu trả lời

- Retrieval live: 97/98 HTTP 200. Nguồn @5/@10: 93/93 lượt khớp trên 97 phản hồi. MRR@10 0.9308. Khớp toàn bộ đoạn gold @10: 87/97. Kết quả đoạn gold dựa trên khớp văn bản, nên không đo mọi diễn giải hợp lệ.
- Benchmark 113: 113/113 phản hồi, 113/113 ca được Codex chấm trực tiếp. Lượt đầu 90/113, retry tuần tự thu đủ 23 ca thiếu. Lỗi HTTP được giữ lại để so sánh độ ổn định.
- Trong phạm vi: 83/98 đúng và đầy đủ, 9/98 từ chối nhầm. Ngoài phạm vi: 14/15 xử lý phù hợp.
- Holdout paraphrase riêng: 7/8 ca trong phạm vi đúng và 4/4 ca ngoài phạm vi xử lý phù hợp. Kết quả giữ riêng ngoài bộ 113.
- Tổng hợp nhãn đã chấm: correct=83, false_abstention=9, partial=5, incorrect=2, correct_clarification=1, correct_abstention=13. Trong đó có 2 lỗi nghiêm trọng.
- Bảng verdict chấm yêu cầu chính theo gold và ghi citation liên quan. Phần lớn claim phụ và liên kết ngữ nghĩa của từng citation chưa được chấm riêng.
- Hai câu counselling tiếp tục phủ nhận hoặc bỏ qua quyền tự chọn chuyên gia và hỗ trợ £360/năm. Câu holiday booking VI từ chối nhầm; lỗi hướng dẫn dùng DMS của run lịch sử không xuất hiện trong phản hồi lần này.

## Tệp để đối chiếu

- [So sánh 86 ID với Anti](comparison.md)
- [Kết quả module](module-results.jsonl)
- [Tổng hợp benchmark](benchmark-summary.json)
- [Verdict và claim](benchmark-verdicts.jsonl)
- [Tổng hợp retrieval](retrieval-summary.json)
- [Run manifest](run-manifest.json)
