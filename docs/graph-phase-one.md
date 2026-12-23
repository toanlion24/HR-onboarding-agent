# Neo4j primary graph

The runtime uses only Neo4j. Retired SQLite source/tests and obsolete reports have
been removed. Recovery uses scoped Neo4j exports; recovery backups remain.

## Model

Owned nodes have `HRGraphV2` and `NEO4J_SCOPE`. Entity identity is canonical by
type/name; Value identity stays chunk-scoped. Entities store base/derived aliases
and intrinsic metadata. Document/Chunk/Fact store approval, version and evidence.
Chunks retain full text.

Paths are `Document-CONTAINS->Chunk-SUPPORTS->Fact` and
`Entity-SUBJECT_OF->Fact-OBJECT->Entity`. Constraints protect scoped identities.
Facts are reified to retain qualifiers/provenance.

## Publication and reads

Extraction and evidence validation finish before mutation. One transaction locks
GraphState, rejects stale preparation, replaces the scope or selected sources,
writes nodes/links, prunes orphan entities and advances generation. Failure rolls
everything back; stale writers return 409. Other scopes are not cleared.

Full reset removes missing sources. Incremental mode retains absent sources.
The API still prepares the full source folder; changed-file extraction is not
implemented. Shared entity metadata never stores document approval or eligibility.

Retrieval links questions to persisted aliases, fetches candidates by Cypher and
ranks evidence in Python. Provenance version/status must agree; sources with
multiple approved versions are excluded. Duplicate passages are collapsed. This
is graph retrieval, not yet semantic multi-policy reasoning.

The catalog cache is keyed by scope/generation. Generation is checked before
and after retrieval; a changed graph is retried. Supported writes advance it.
Unmanaged Cypher edits bypass this contract and may leave a stale alias catalog.

## Failure, migration and verification

Neo4j errors return 503 without fallback. Startup requires an initialized v3
graph; fresh installations run the reindex CLI first. Gemini failures are handled
separately. A missing runtime SQLite file has no effect on the application.

`scripts.restore_english_corpus` restores the original English files and scoped
Neo4j snapshot. It validates identity/evidence/provenance, archives active files
and graph before replacement, and checks parity after publication. Historical
restoration preserves old ontology; normal ingest still enforces current guards.

`scripts.evaluate_neo4j` benchmarks production retrieval without an LLM. Answer
quality requires collecting fresh answers and direct Codex review; pre-migration
answer scores do not certify a new runtime.

`RUN_NEO4J_TESTS=1` tests unique `hr-test-*` scopes: atomic rollback, stale-write
rejection, full/incremental replacement, version/status filters, metadata removal,
catalog invalidation and API access to the real graph.
