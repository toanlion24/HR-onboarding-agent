# Đánh giá Neo4j primary

Retrieval chạy đúng code production qua Neo4j; không dùng SQLite, không gọi LLM và không thay graph trong bài đo.
Fingerprint: b59394489a30a8a530ce84d517a5eea885db93ce8770b78059d4eb39cf032a32; graph giữ nguyên trong lượt đo: True.
Toàn vẹn: {'missing_subject': 0, 'missing_object': 0, 'missing_provenance': 0, 'orphan_entities': 0, 'bad_endpoints': 0, 'bad_provenance': 0, 'empty_chunks': 0, 'missing_aliases': 0}

| Bộ | Có evidence | Hit@15 | Hit@5 | Hit@1 | MRR | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| regression | 24/26 | 24/26 | 24/26 | 22/26 | 0.8846 | 57.66 |
| old_holdout | 24/24 | 24/24 | 23/24 | 15/24 | 0.7774 | 54.13 |
| tuned_new_holdout | 9/10 | 9/10 | 9/10 | 0/10 | 0.35 | 68.53 |
| extended | 36/38 | 32/38 | 29/38 | 14/38 | 0.5287 | 89.7 |

Tải sau warm-up: {'requests': 24, 'workers': 4, 'errors': 0, 'median_ms': 153.18, 'p95_ms': 410.53}
Đây là kiểm tra retrieval, không phải điểm câu trả lời LLM. Các câu kiểm tra này đã được dùng khi phát triển; cần tập kiểm định độc lập để đánh giá khả năng tổng quát.
Neo4j là nguồn chính cho ingest, facts, provenance, aliases và metadata. Không có fallback SQLite. Các kết quả Codex/Gemini trước migration là lịch sử.
