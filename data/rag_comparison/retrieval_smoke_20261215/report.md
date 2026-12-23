# RAG / GraphRAG comparison

Retrieval metrics use only evidence actually included in context. Errors are shown separately.

| Mode | Cases | Errors | Source hit | Exact evidence | MRR | Unsupported context | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| graph_no_bfs | 6 | 0 | 0.6667 | 0.6667 | 0.6667 | None | 231.28 / 333.37 |
| graphrag | 6 | 0 | 1.0 | 1.0 | 1.0 | None | 1174.06 / 3762.47 |
| rag | 6 | 0 | 0.6667 | 0.6667 | 0.6667 | None | 239.88 / 285.48 |

Unsupported context rate measures retrieval, not answer/refusal correctness.
Answer correctness, conditions, citation support and refusal require human review.
The shared budget is characters, not model tokens; provider usage is recorded for answer runs.
These historical fixtures do not provide an independent generalization estimate.
