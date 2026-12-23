# RAG / GraphRAG comparison

Retrieval metrics use only evidence actually included in context. Errors are shown separately.

| Mode | Cases | Errors | Source hit | Exact evidence | MRR | Unsupported context | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| graph_no_bfs | 113 | 0 | 0.8776 | 0.8265 | 0.8605 | 0.5333 | 238.07 / 524.33 |
| graphrag | 113 | 0 | 0.9592 | 0.8878 | 0.9388 | 0.6667 | 361.7 / 697.82 |
| rag | 113 | 0 | 0.8367 | 0.8265 | 0.7779 | 0.5333 | 266.94 / 443.26 |

Unsupported context rate measures retrieval, not answer/refusal correctness.
Answer correctness, conditions, citation support and refusal require human review.
The shared budget is characters, not model tokens; provider usage is recorded for answer runs.
These historical fixtures do not provide an independent generalization estimate.
