# Prompt Antigravity: thêm semantic entry retrieval cho graph hiện tại

Hãy triển khai và kiểm thử kế hoạch này trong repository `hr-onboarding-agent`. Thực hiện công việc đến khi có code, kết quả kiểm chứng và review; không chỉ viết lại kế hoạch. Nếu thiếu môi trường/model thì báo rõ mục chưa chạy, không lấy mock làm bằng chứng chất lượng embedding.

## 1. Kết quả cần đạt

Thêm embedding văn bản để tìm Entity/Fact phù hợp với nghĩa câu hỏi, nhất là câu tiếng Việt hỏi dữ liệu tiếng Anh. Từ ID tìm được, đọc và mở rộng graph Neo4j để lấy bằng chứng, nguồn và điều kiện. Giảm phụ thuộc vào alias/regex/điểm cộng thủ công.

Luồng mục tiêu:

```text
Câu hỏi đã xử lý lịch sử / requirement hiện có
  → semantic index trả candidate Entity/Fact IDs + scores
  → Neo4j xác minh ID, scope, trạng thái, phiên bản và nguồn
  → lấy Fact / Entity-Fact-Entity / Document-Chunk-Fact
  → lựa chọn context, giữ nguyên điều kiện và citation
  → generator và checks hiện có
```

Embedding chỉ là chỉ mục dẫn vào graph. Không dùng bản sao evidence trong index để trả lời nếu chưa đọc lại Neo4j. Không đưa vector giống nhau thành cạnh nghiệp vụ mới. Không coi similarity là xác nhận eligibility/approval.

## 2. Ràng buộc bắt buộc

- Giữ nguyên graph/corpus/schema v3; không ingest/re-index tài liệu, không CREATE/MERGE/SET/DELETE node hoặc relationship production.
- Trong vòng này không ghi vector property/index vào Neo4j chính. Dùng sidecar chỉ mục tái tạo được ở `data/search_indexes/`; Neo4j vẫn là nguồn sự thật.
- Không thêm SQLite, không tạo luồng vector RAG trả lời độc lập từ bản sao tài liệu.
- Không bật BFS, multi-hop hoặc semantic entry trên production; không sửa .env thật, không restart/deploy tự động ở cuối thử nghiệm.
- Không thêm PPR, GNN, Node2Vec, community summary hoặc đổi ontology trong cùng PR/lượt triển khai.
- Giữ nguyên model/prompt generation, planner và answer checks khi đo tác động embedding. Nếu có lỗi độc lập phải ghi riêng và tách kết quả.
- Không thêm alias/từ khóa/câu ngoại lệ chỉ để làm các case benchmark PASS. Các hard guard scope/status/provenance/quarantine phải giữ.
- Đọc AGENTS.md áp dụng, git status và bảo toàn thay đổi có sẵn. Không reset/clean repo, không in key/password hoặc đưa secret vào artifact.

## 3. Đọc code và baseline trước khi sửa

Đọc ít nhất:

- `app/rag/graph_search.py`: catalog, `_search`, `_find_seed_entities`, `CANDIDATES`, `ENTITY_ADJACENCY`, ranking/cutoff.
- `app/rag/neo4j_store.py`, `models.py`, `graph_schema.py`.
- `retrievers.py`, `service.py`, `retrieval_plan.py`, `multihop.py`, `graph_traversal.py`.
- `policy_support.py`, `evidence_selection.py`, `citation_registry.py`, `answer_checks.py`, `conversation.py`.
- `app/config.py`, `.env.example`, requirements và Dockerfile.
- Test search, BFS, integration, query guidance và báo cáo `data/graph_optimization/live_schema_search_20261103/report.md`.

Chạy suite gốc và ghi số pass/fail/skip thật. Không dùng số 204 của báo cáo cũ thay kết quả mới. Giữ log baseline trước chỉnh sửa.

Tạo thư mục artifact timestamp mới. Chụp mã nguồn/config đã loại secret; ghi graph scope, generation/revision, thời điểm as_of. Với graph thật, export toàn bộ node/relationship cùng property, sort chuẩn hóa và SHA-256 trước/sau. Count và GraphState fingerprint không thay full-content hash.

Không gọi constructor HRKnowledgeBase có ensure_schema khi benchmark read-only; dùng cách khởi tạo read-only đã có. Neo4j integration fixture phải ở đích test riêng như test hiện tại.

## 4. Phạm vi embedding đầu tiên

Chỉ hai loại record:

### Entity record

- ID: entity_id thực trong scope.
- Text: name, kind, aliases và description/display name có sẵn nếu có.
- Không nhờ LLM sáng tác mô tả, dịch hoặc bổ sung quyền lợi.
- Value và hub phổ thông không được ưu tiên làm seed nghiệp vụ. Phải kiểm bằng kind và tín hiệu dữ liệu, không chỉ blacklist vài tên tiếng Anh.
- Có thể dùng tên Document đang hỗ trợ Entity làm context ngắn nếu liên kết được xác minh; không nhét tất cả facts quanh Employee vào một embedding.

### Fact record

- ID: fact_id nếu có; nếu thiếu dùng stable_fact_key + provenance đầy đủ, không dùng một số id cục bộ mà quên scope/version.
- Text: subject + relation + object, nguyên văn evidence, qualifiers và tiêu đề/tên nguồn ngắn để biết đang nói policy nào.
- Không embed toàn bộ metadata quản trị vào cùng text, không bỏ negation/condition để rút gọn.
- Chunk/Document chưa cần embedding ở vòng đầu. Full chunk vẫn được đọc từ Neo4j để giữ điều kiện xung quanh.
- Evidence quá dài cần window theo token của model; mỗi window trỏ về cùng Fact ID. Dedupe sau truy xuất; luôn hydrate Fact/chunk đầy đủ. Ghi offsets/window count, không im lặng cắt phần điều kiện.

Đánh giá tách **Entity-only** và **Entity+Fact**, không mặc định một loại chắc chắn tốt nhất.

## 5. Chọn model và môi trường

Model khởi đầu: `intfloat/multilingual-e5-base`, encoder local. Đây là lựa chọn thử nghiệm, chưa kết luận tốt nhất cho dữ liệu HR.

- Pin model revision/commit sau khi kiểm tra model card, không chỉ ghi tên mutable.
- Tuân thủ prefix `query: ` và `passage: ` cho cả tiếng Việt/Anh theo model card.
- Query/passages dùng cùng model, revision, pooling, normalization và dimension.
- Dùng float32, L2-normalize rồi cosine/dot product trên vector đã normalize.
- Đọc dimension/max_tokens từ model; kiểm manifest, không dựa vào một con số hardcode trong nhiều module.
- Không lấy giá trị cosine 0.8 làm ngưỡng đúng phổ quát. Điểm và margin phải được hiệu chỉnh trên development có cả câu không có đáp án.

Tài liệu chính: https://huggingface.co/intfloat/multilingual-e5-base

Đo RAM/VRAM, thời gian tải, cold/warm encode, throughput indexing và query trên máy thật. CPU là baseline được hỗ trợ; không hứa latency khi chưa đo. Dùng venv/Python tương thích hoặc container test, không ép cài PyTorch vào Python 3.14 nếu dependency chưa hỗ trợ.

Thêm dependency semantic vào nhóm/file optional và pin phiên bản đã chạy. Khi feature off, app phải khởi động/test được mà không import torch/sentence-transformers hoặc tải model. Không tự download model hàng GB trong startup health check. Build/download qua lệnh chủ động, dùng cache tái sử dụng.

Không gọi Gemini/Groq để tạo embedding. Nếu model tải không được, ghi dependency blocked, vẫn hoàn thiện unit contract và mã nguồn độc lập; không thay model giả rồi công bố benchmark semantic.

## 6. Lưu sidecar và build index

Với quy mô graph hiện tại, baseline dùng NumPy cosine exact search trước; chưa cần FAISS/vector DB. Sidecar không phải kho bằng chứng thay Neo4j.

Ví dụ:

```text
data/search_indexes/<scope>/<build_id>/
  entity_vectors.npy
  fact_vectors.npy
  records.json
  manifest.json
data/search_indexes/<scope>/current.json
```

`records.json` chỉ chứa mapping vector row → loại/ID/provenance/content hash và metadata cần lọc. Không chứa câu trả lời gold. Không dùng pickle/object array để load index.

Manifest tối thiểu:

- schema_version, scope, build_id, generation/revision, source snapshot digest;
- model name/revision, dimension, dtype, pooling/normalization/prefix/token settings;
- text builder version, index format version, IDs/counts, file hashes;
- eligibility filters, thời điểm build và số record/window bị bỏ/lỗi.

Build ở thư mục staging, xác minh vectors finite/shape/IDs/checksum rồi publish immutable build và atomically đổi pointer current. Build lỗi/interrupt không thay index đang tốt. Không publish index pha trộn hai generation; graph đổi giữa export/build/publish thì abort hoặc yêu cầu build lại.

Cache embedding bằng hash(model revision + encoder settings + text builder + exact input text). Resume build không encode lại record đã có cùng key. Không chỉ cache theo tên file/version.

Mọi đường dẫn build/scope phải được validate nằm trong thư mục index được phép. Không đưa thao tác xóa toàn data/ hay graph vào script build. Không commit vector/model cache lớn vào git.

## 7. Module/interface đề xuất

Tách tối thiểu:

- `app/rag/embeddings.py`: encoder protocol và local implementation, lazy load, batching, concurrency/timeout phù hợp.
- `app/rag/semantic_index.py`: manifest, load/build metadata, exact top-k, cache và validation.
- `app/rag/semantic_linking.py`: chuyển kết quả thành Entity/Fact candidates và trạng thái ambiguous/no-match.
- `scripts/build_semantic_graph_index.py`: read-only export và build chủ động, dry-run/inspect, resume.
- `scripts/benchmark_semantic_graph_entry.py`: benchmark có cấu hình cố định, checkpoint và artifact mới.

Interface minh họa, điều chỉnh theo code thật:

```python
class EmbeddingBackend(Protocol):
    def encode_queries(self, texts: list[str]): ...
    def encode_passages(self, texts: list[str]): ...

@dataclass(frozen=True)
class SemanticCandidate:
    kind: str                 # entity | fact
    identity: str
    score: float
    scope: str
    generation: str
    content_sha256: str

def semantic_candidates(query, index, *, limit, as_of): ...
def hydrate_candidates(candidates, *, scope, as_of, status): ...
```

Giữ GraphSearch public API tương thích; chỉ thêm tham số keyword nếu cần. Không phá GraphFact hoặc định dạng API/sources hiện có.

## 8. Tích hợp vào GraphSearch

### 8.1 Điểm vào semantic

Chạy semantic lookup cho query/requirement đã xử lý history, không chỉ khi alias thất bại. Alias khớp không có nghĩa đã hiểu hết câu hỏi.

Candidate Fact ID có thể đi thẳng tới bước hydrate nguồn mà không bắt buộc qua một Entity name alias. Candidate Entity ID đi qua adjacency/fact retrieval hiện có. Tất cả đều phải về cùng pipeline lọc và dựng context.

Không chuyển semantic hit thành tên text rồi gọi lại lexical search, vì sẽ mất lợi ích và có thể quay lại nút thắt alias. Giữ ID và provenance xuyên suốt.

### 8.2 Hydrate và filter

Dùng Cypher tham số để đọc lại candidate IDs + Document/Chunk/subject/object. Giữ mọi hard guard hiện tại ở mọi đường query: scope, approved status, quarantine, effective date/as_of, version ambiguity, source/chunk/document/version consistency và evidence nguyên văn.

Nếu index chứa ID đã xóa, đổi status, đổi nội dung hoặc khác generation, không đưa text từ sidecar ra trả lời. State/content mismatch phải có trace và fallback/read-only rebuild chỉ mục theo hợp đồng.

Overfetch có giới hạn hoặc eligibility mask giúp tránh top-k toàn nguồn không hợp lệ làm mất nguồn hợp lệ ngay sau đó. Filter trước/sau vector retrieval cần test tình huống này; không fetch vô hạn.

### 8.3 Không để lexical gate triệt tiêu semantic hit

Rà `policy_support.py`, topic routing và context filtering. Một hit semantic đã hydrate hợp lệ không được bị loại chỉ vì câu hỏi không có từ trong CONCEPTS hoặc tiếng Việt không trùng evidence tiếng Anh.

Phân biệt:

- hard policy/source scope: giữ nghiêm ngặt;
- lexical relevance heuristic: được thay/bổ sung bằng resolved graph IDs, semantic score và bằng chứng context;
- xác minh nội dung/điều kiện: không suy ra từ vector score.

Không bypass toàn bộ policy guard bằng `semantic=True`. Cần cơ chế neo vào Entity/Fact/Document ID đã xác minh; các case sai policy cùng People team/Employee phải tiếp tục bị chặn. Nếu hai policy có điểm gần nhau, đánh dấu ambiguity và hỏi rõ, không tự chọn top-1.

Với câu hỏi nhiều ý, giữ mapping candidate theo requirement. Kết quả chung có thể dedupe nhưng không để top-k toàn request lấp mất một ý.

### 8.4 Ranking và fallback

Vòng đầu không thêm reranker model/PPR. Đo riêng semantic entry bằng strategy rõ ràng:

- A: lexical graph search hiện tại.
- B: Entity semantic entry → cùng graph retrieval.
- C: Entity + Fact semantic entry → cùng graph retrieval.

Giữ BFS off trong cả ba khi đo tác động semantic entry. Không thay ba thành phần cùng lúc rồi nhận toàn bộ gain do embedding. Một ablation kiểm giữ lexical exact-match channel có thể làm ở development, nhưng phải ghi rõ; không tạo thêm generator/vector-document pipeline.

Nếu kết quả cho thấy thiếu reranker mới mở giai đoạn riêng. Không thay nguyên tắc bằng một loạt bonus theo câu hỏi hoặc source filename.

Index thiếu/stale/corrupt, backend chưa sẵn sàng hoặc timeout: fail soft về lexical graph search hiện có và ghi semantic_fallback_reason. Neo4j unavailable vẫn là service unavailable, không trả từ sidecar.

## 9. Cấu hình và trace

Thêm config mặc định tắt, tên có thể điều chỉnh:

```text
SEMANTIC_GRAPH_ENTRY_ENABLED=false
SEMANTIC_GRAPH_ENTRY_MODE=entity_fact
GRAPH_EMBEDDING_MODEL=intfloat/multilingual-e5-base
GRAPH_EMBEDDING_REVISION=<pinned_commit>
GRAPH_SEMANTIC_INDEX_DIR=data/search_indexes
GRAPH_SEMANTIC_CANDIDATE_LIMIT=<development_config>
```

Các budget số phải có default hữu hạn đã giải thích và validation; không để placeholder trong code chạy. Không ghi .env thật. Threshold/margin không được dùng mặc định chưa hiệu chỉnh để công bố out-of-domain detection.

Trace có cap: query normalized/hash, requirement ID, strategy, index/model revision, generation/as_of, record type/ID, scores/rank, eligible/rejected counts và lý do, ambiguous/no-match, hydrate/linking/context latency, fallback reason, final citation mapping. Không log secret hoặc toàn bộ hội thoại vào log chung.

## 10. Unit tests bắt buộc

Fake encoder chỉ dùng kiểm tra cơ chế, không đánh giá chất lượng ngữ nghĩa. Tối thiểu:

1. Feature off không load model, không đọc vector index, không đổi kết quả baseline.
2. Prefix query/passage, normalization và dimension hợp đồng đúng.
3. Vector NaN/Inf/zero/wrong shape, row mapping trùng/mất và checksum sai bị phát hiện.
4. Model revision/text builder/prefix khác thì cache miss hoặc index incompatible.
5. Build crash không thay current; resume reuse đúng exact text/model key.
6. Graph generation đổi giữa build/publish thì không publish mixed index.
7. Query trả ID thật, hydrate cùng ID; không chuyển lại qua lexical name search.
8. ID đã xóa/quarantined/future-effective/khác scope/version/content bị loại.
9. Top-k ban đầu toàn nguồn invalid không làm mất nguồn hợp lệ trong overfetch budget.
10. Một semantic hit không có alias/token/concept chung vẫn tới context khi có graph anchor/provenance hợp lệ.
11. Hit sai policy cùng manager/People team/Employee không được dùng chứng minh approval.
12. Ties/margin thấp giữa hai policy trả ambiguity theo contract; không auto-invent query/answer.
13. Multi-requirement giữ bằng chứng mỗi ý và dedupe ổn định.
14. Long evidence window hydrate nguyên Fact/chunk, không mất điều kiện/negation.
15. Metadata status/version/date filters áp dụng đồng nhất cho Entity-entry và Fact-entry.
16. Index thiếu/stale/corrupt/timeout fallback lexical và trace rõ; Neo4j down không đọc answer từ cache.
17. Deadline/concurrency/memory bounds; không load encoder mới cho mỗi request.
18. Index path không thoát thư mục cho phép; load không dùng pickle tùy ý.
19. Citation chỉ đánh sau chọn context; window/duplicate không làm nhân/sai ID.
20. Plain abstention không bị thay bằng đoạn policy lạc đề; factual/numeric answer vẫn bị kiểm citation.

Chạy suite đầy đủ, không bỏ/skip test cũ để làm xanh. Lỗi baseline ghi riêng. Test phải assert lời gọi/ID/context thật, không chỉ assert mock hoặc tên hàm có chữ semantic.

## 11. Integration và benchmark model thật

Hai mức tách biệt:

1. Neo4j test biệt lập: fixture Entity/Fact/Chunk/Document có invalid neighbors, chạy hydrate query thật với expected nonempty IDs.
2. Real encoder: tải đúng revision, build từ graph snapshot/read-only, chạy câu tiếng Việt thật. Thiếu encoder/server thì ghi NOT RUN, không dùng mock score để báo recall.

Tạo bộ 100 câu mới có nguồn được kiểm trước:

- 30 câu paraphrase tiếng Việt về những policy có nguồn;
- 20 câu tiếng Anh/cách nói khác, không chứa nguyên tiêu đề;
- 15 câu nhiều ý;
- 15 câu thiếu dữ kiện/không có đáp án;
- 10 câu bẫy cùng role/team nhưng khác policy;
- 10 control exact-name/numeric-condition/negation.

Mỗi case có expected evidence groups hoặc expected_unknown/clarification, source span/hash và accepted equivalent sources. Không đưa đáp án/số tiền/người duyệt vào query kế hoạch nếu người dùng chưa nêu.

Chia 50 development / 50 holdout trước khi tune; cùng paraphrase family phải cùng split. Không gọi câu của các vòng cũ là holdout mới. Bảo vệ holdout khỏi việc tune threshold/alias; nếu dùng để sửa thì ghi đã trở thành development.

Giai đoạn retrieval không gọi generator Gemini/Groq. Cùng snapshot/config/as_of và cùng requirement plan cho A/B/C; plan không được leak gold. Có bộ raw-question riêng để không bỏ qua lỗi hiểu câu hỏi. Chạy interleave, cold/warm riêng và ghi số lần lặp/hardware.

Đo:

- Correct entry Recall@k cho Entity/Fact trên tập applicable; chấp nhận nhiều đường vào đúng.
- Evidence-group recall trong context cuối, không chỉ vector hit.
- Precision/noise theo nhãn evidence, không dùng source_doc proxy làm semantic correctness.
- False acceptance với unknown/ambiguous, wrong-policy approval, điều kiện/con số bị thiếu.
- Citation/provenance validity và claim support được review riêng.
- Latency encode/search/hydrate/context, p50/p95; RAM/VRAM, index size/build time, cold startup.
- Dependency failures/fallback và số retrieval ops thực tế.

Ngưỡng đề xuất để khóa trước holdout, không phải lời hứa chất lượng:

- Không regression về scope/quarantine/provenance/citation ID trong test.
- Evidence-group recall tăng ít nhất 5 điểm phần trăm trên nhóm paraphrase; báo tử số/mẫu số, không chỉ phần trăm.
- Exact-name controls không mất evidence bắt buộc; không tăng wrong-policy approval.
- Precision giảm không quá 2 pp; false acceptance unknown không tăng.
- Warm retrieval p95 tăng không quá 500 ms trên môi trường thử cố định. Nếu CPU thực không đáp ứng, báo trade-off hoặc NO-GO, không đổi số đo thành PASS.

Chọn B/C bằng development; holdout chỉ dùng đánh giá cuối. Nếu cả hai không cải thiện thì giữ baseline, báo nguyên nhân; không tăng top-k vô hạn hoặc bỏ guard để ép recall.

## 12. Kiểm tra câu trả lời thật và review cuối

Khi retrieval đạt, chọn 15 câu đại diện chạy service A/B bằng generator/config hiện có. Checkpoint/resume, backoff 429 theo gateway, dừng có ngưỡng; không ghi đè kết quả failed hoặc tự đổi key/model. Ghi provider từng câu vì failover làm so sánh model không còn thuần nhất.

Chấm từng ý: đúng nội dung, đủ điều kiện/negation, số/đơn vị, citation hỗ trợ claim, unknown/clarification đúng. Tách API, linking, retrieval, context, generator và gate/fallback failures. Self-review Antigravity ghi là nội bộ, không tự nhận Codex/human đã chấm.

Review toàn diff sau test, đặc biệt:

- Semantic branch có thực sự đưa ID tới graph, hay lại bị lexical gate loại hết?
- Có dữ liệu stale/cross-scope nào đi vào answer từ index không?
- Có nhánh fallback âm thầm dùng file evidence thay Neo4j không?
- Có thay budget/BFS/planner/model cùng lúc làm benchmark mất ý nghĩa không?
- Có hardcode policy answers/gold words/threshold sau khi xem holdout không?
- Feature off, thiếu optional dependency và rollback có hoạt động không?

Mỗi finding có severity, file:line, reproduction và test đóng lỗi. Sửa lỗi nghiêm trọng, chạy lại các phần chịu ảnh hưởng và checks cần thiết. Không mở thêm vòng sửa ngoài mục tiêu đã chọn.

## 13. Bàn giao và điểm dừng

Bàn giao code, optional requirements, script build/query/benchmark, test và tài liệu vận hành. Artifact tối thiểu:

```text
baseline_tests.log / final_tests.log / integration.log
manifest.json / sanitized_config.json / source_hashes.json
cases_frozen.json / gold_hashes.json
entry_results_A_B_C.json / context_results_A_B_C.json
trace.jsonl / latency_memory.json / graph_verification.json
code_review.md / issue_closure.md / report.md
answers_AB.json / answer_review.md (nếu đã chạy model)
```

Report nêu model revision, text serialization, snapshot, dữ liệu/split, số thực chạy/chưa chạy, cách đo và GO/NO-GO/INSUFFICIENT_EVIDENCE. Không suy phần trăm hoàn thiện dự án từ recall. Không công bố như tái lập toàn bộ HippoRAG/GraphRAG chỉ vì dùng một thành phần tương tự.

Hoàn tất bằng một bản triển khai review được, default flag off. Không bật production hoặc sửa graph chính trong lượt này. Nếu muốn thử reranker/PPR sau đó, phải có bằng chứng nút thắt còn lại và kế hoạch riêng.
