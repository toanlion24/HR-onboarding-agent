# Đánh giá Neo4j primary

Retrieval chạy đúng code production qua Neo4j; không dùng SQLite, không gọi LLM và không thay graph trong bài đo.
Fingerprint: 7a2514a43e6e8141092f1179ba79f65c5a8882a0afbe3503e4fa4f67feaed5d6; graph giữ nguyên trong lượt đo: True.
Toàn vẹn: {'missing_subject': 0, 'missing_object': 0, 'missing_provenance': 0, 'orphan_entities': 0, 'bad_endpoints': 0, 'bad_provenance': 0, 'empty_chunks': 0, 'missing_aliases': 0}

| Bộ | Có evidence | Hit@15 | Hit@5 | Hit@1 | MRR | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| regression | 24/26 | 24/26 | 24/26 | 22/26 | 0.8846 | 84.03 |
| old_holdout | 24/24 | 17/24 | 16/24 | 14/24 | 0.6319 | 98.72 |
| new_holdout | 9/10 | 4/10 | 4/10 | 1/10 | 0.2333 | 56.3 |

Tải sau warm-up: {'requests': 24, 'workers': 4, 'errors': 0, 'median_ms': 175.1, 'p95_ms': 416.17}
Đây là kiểm tra retrieval, không phải điểm câu trả lời LLM. Các câu kiểm tra này đã được dùng khi phát triển; cần tập kiểm định độc lập để đánh giá khả năng tổng quát.
Neo4j là nguồn chính cho ingest, facts, provenance, aliases và metadata. Không có fallback SQLite. Các kết quả Codex/Gemini trước migration là lịch sử.
