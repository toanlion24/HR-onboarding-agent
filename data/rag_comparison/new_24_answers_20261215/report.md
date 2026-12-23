# RAG / GraphRAG comparison

Retrieval metrics use only evidence actually included in context. Errors are shown separately.

| Mode | Cases | Errors | Source hit | Exact evidence | MRR | Unsupported context | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| graphrag | 24 | 3 | 0.375 | 0.1875 | 0.4375 | 0.6 | 430.33 / 785.68 |
| rag | 24 | 3 | 0.5625 | 0.5625 | 0.5872 | 0.6 | 329.09 / 635.28 |

Unsupported context rate measures retrieval, not answer/refusal correctness.
Answer correctness, conditions, citation support and refusal require human review.
The shared budget is characters, not model tokens; provider usage is recorded for answer runs.
These historical fixtures do not provide an independent generalization estimate.
