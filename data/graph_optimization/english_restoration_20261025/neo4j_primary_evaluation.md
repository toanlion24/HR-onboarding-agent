# Đánh giá Neo4j primary

Retrieval chạy đúng code production qua Neo4j; không dùng SQLite, không gọi LLM và không thay graph trong bài đo.
Fingerprint: a23046417c74a5a35bf067dcb70ef7d9c3ae74691c88e784930784018aec5e10; graph giữ nguyên trong lượt đo: True.
Toàn vẹn: {'missing_subject': 0, 'missing_object': 0, 'missing_provenance': 0, 'orphan_entities': 0, 'bad_endpoints': 0, 'bad_provenance': 0, 'empty_chunks': 0, 'missing_aliases': 0}

| Bộ | Có evidence | Hit@15 | Hit@5 | Hit@1 | MRR | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| regression | 26/26 | 11/26 | 11/26 | 8/26 | 0.3654 | 84.15 |
| holdout | 24/24 | 8/24 | 6/24 | 4/24 | 0.2052 | 55.66 |

Tải sau warm-up: {'requests': 24, 'workers': 4, 'errors': 0, 'median_ms': 154.78, 'p95_ms': 342.93}
Đây là kiểm tra retrieval, không phải điểm câu trả lời LLM. Các câu kiểm tra này đã được dùng khi phát triển; cần tập kiểm định độc lập để đánh giá khả năng tổng quát.
Neo4j là nguồn chính cho ingest, facts, provenance, aliases và metadata. Không có fallback SQLite. Các kết quả Codex/Gemini trước migration là lịch sử.
