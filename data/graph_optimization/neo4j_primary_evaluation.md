# Đánh giá Neo4j primary

Retrieval chạy đúng code production qua Neo4j; không dùng SQLite, không gọi LLM và không thay graph trong bài đo.
Fingerprint: 97b0ce19eea09637607b72bc1a0fc79924242b44521800e6a3f4a2e158631543; graph giữ nguyên trong lượt đo: True.
Toàn vẹn: {'missing_subject': 0, 'missing_object': 0, 'missing_provenance': 0, 'orphan_entities': 0, 'bad_endpoints': 0, 'bad_provenance': 0, 'empty_chunks': 0, 'missing_aliases': 0}

| Bộ | Có evidence | Hit@15 | Hit@5 | Hit@1 | MRR | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| regression | 24/26 | 24/26 | 24/26 | 22/26 | 0.8846 | 92.16 |
| holdout | 24/24 | 17/24 | 16/24 | 14/24 | 0.6319 | 65.25 |

Tải sau warm-up: {'requests': 24, 'workers': 4, 'errors': 0, 'median_ms': 269.42, 'p95_ms': 583.8}
Đây là kiểm tra retrieval, không phải điểm câu trả lời LLM. Các câu kiểm tra này đã được dùng khi phát triển; cần tập kiểm định độc lập để đánh giá khả năng tổng quát.
Neo4j là nguồn chính cho ingest, facts, provenance, aliases và metadata. Không có fallback SQLite. Các kết quả Codex/Gemini trước migration là lịch sử.
