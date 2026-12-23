# RAG / GraphRAG comparison

Retrieval metrics use only evidence actually included in context. Errors are shown separately.

| Mode | Cases | Errors | Source hit | Exact evidence | MRR | Unsupported context | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| graph_no_bfs | 113 | 0 | 0.8776 | 0.8265 | 0.8605 | 0.5333 | 238.74 / 414.26 |
| graphrag | 113 | 0 | 0.9592 | 0.8878 | 0.9388 | 0.6667 | 349.61 / 603.73 |
| rag | 113 | 0 | 0.9694 | 0.9388 | 0.8624 | 0.7333 | 270.57 / 496.14 |

Unsupported context rate measures retrieval, not answer/refusal correctness.
Answer correctness, conditions, citation support and refusal require human review.
The shared budget is characters, not model tokens; provider usage is recorded for answer runs.
These historical fixtures do not provide an independent generalization estimate.
