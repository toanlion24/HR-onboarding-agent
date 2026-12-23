# RAG / GraphRAG comparison

Retrieval metrics use only evidence actually included in context. Errors are shown separately.

| Mode | Cases | Errors | Source hit | Exact evidence | MRR | Unsupported context | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| graphrag | 6 | 0 | 0.8333 | 0.5 | 0.75 | None | 441.25 / 615.39 |
| rag | 6 | 0 | 0.8333 | 0.8333 | 0.8333 | None | 401.94 / 530.27 |

Unsupported context rate measures retrieval, not answer/refusal correctness.
Answer correctness, conditions, citation support and refusal require human review.
The shared budget is characters, not model tokens; provider usage is recorded for answer runs.
These historical fixtures do not provide an independent generalization estimate.
