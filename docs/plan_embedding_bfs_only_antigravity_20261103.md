# Kế hoạch chuyển sang Embedding + BFS, bỏ lexical search

Ngày: 03/11/2026. Trạng thái: **đề xuất để đọc và duyệt; chưa triển khai**.

## 1. Mục tiêu và giới hạn

Xây một đường retrieval thống nhất:

```text
Câu hỏi + lịch sử liên quan
  → resolve lượt hội thoại / xác định các ý cần trả lời
  → embedding câu hỏi hoặc từng yêu cầu
  → tìm Entity và Fact ứng viên trong sidecar index
  → xác minh và lấy dữ liệu thật từ Neo4j
  → BFS theo lớp trên Entity–Fact–Entity
  → chọn bằng chứng theo độ liên quan, đường đi và ngân sách
  → gom context, đánh số nguồn
  → LLM trả lời từ bằng chứng
  → kiểm tra citation / số liệu / điều kiện
```

Embedding là **đường tìm ứng viên bằng nội dung duy nhất**. BFS là phần mở rộng graph của pipeline này. Không giữ lexical search như fallback đang hoạt động. Không thêm DFS trong đợt này.

Giữ nguyên graph schema v3, corpus và dữ liệu Neo4j. Không re-ingest, thêm cạnh, sửa Fact, gán alias mới hoặc ghi vector vào graph. Có thể xây lại sidecar index khi sửa hợp đồng index; đây không phải xây lại graph.

Không cam kết không thừa/thiếu tuyệt đối. Mục tiêu là đo được chất lượng, kiểm soát nguồn nhiễu, có giới hạn thời gian và giải thích được lý do dừng.

## 2. Những gì phải bỏ và những gì vẫn giữ

### Bỏ khỏi runtime retrieval

- Alias matching / `match_strength` để tìm seed.
- `CONCEPTS`, `TOPIC_PHRASES` và token `@concept` để định tuyến, chặn, mở rộng hoặc cộng điểm search.
- `requested_topics`, `document_topics`, `routed_topics` và các nhánh chọn tài liệu theo từ điển chủ đề.
- Lexical token overlap gate, điểm bigram/keyword, điểm ưu tiên relation suy từ từ khóa và các bonus riêng như `6 * facet_supported(...)` trong ranking.
- Tìm thêm toàn bộ Fact của một Document chỉ vì tiêu đề/alias khớp câu hỏi.
- BFS `seed_fn` gọi lại bộ tìm Entity bằng alias.
- Coordinator fallback mở rộng truy vấn bằng `concepts()` hoặc quay về lexical search.
- Context selector hay quoted fallback loại/chọn lại semantic hits theo từ điển cũ.
- Câu trả lời chính sách hardcode trong `query_guidance.py`, ví dụ tự trả hạn mức thiết bị/điều kiện vay mà không lấy nguồn.

### Giữ

- So sánh **ID**, version, scope, generation và source hash để nối đúng node. Đây là xác minh danh tính, không phải lexical search.
- Neo4j là nguồn thật; hard filters status, quarantine, effective date, provenance và ambiguity phiên bản.
- Evidence nguyên văn, qualifiers, Chunk đầy đủ, Document metadata, citation registry.
- Chat history, chào hỏi, navigation, ranh giới dữ liệu riêng tư và giới hạn quyền thực hiện tác vụ.
- Chuẩn hóa Unicode/whitespace, kiểm tra citation và con số; các tiện ích này không được gọi lại `concepts()` ngầm.
- Smalltalk có thể dùng LLM riêng; không ép câu chào đi vào graph.
- Planner hiện có có thể tiếp tục chia câu nhiều ý. Không cho planner sinh Cypher, tự khẳng định điều kiện hoặc tự bổ sung con số.

Trước khi xóa `graph_search.py` hay hàm public, lập bảng import/call site. Chuyển utility dùng chung sang module độc lập để không phá ingestion và kiểm tra câu trả lời. Có thể giữ tên `GraphSearch.search` làm facade cho API cũ, nhưng bên trong chỉ gọi pipeline mới, không giữ nhánh lexical hoạt động.

## 3. Hợp đồng dữ liệu đề xuất

Không trả ra chỉ một danh sách Fact mất nguồn gốc. Bổ sung các cấu trúc nội bộ, giữ response HTTP tương thích:

```python
@dataclass
class SemanticAnchor:
    kind: str                 # entity / fact
    stable_id: str
    requirement_id: str
    similarity: float
    build_id: str

@dataclass
class RetrievedEvidence:
    fact: GraphFact            # rehydrate từ Neo4j
    requirement_ids: list[str]
    origin: str                # semantic_fact / semantic_entity / bfs
    seed_id: str
    business_depth: int
    parent_fact_keys: list[str]
    semantic_score: float
    selected_for_context: bool = False
```

Triển khai cụ thể theo dataclass hiện có, tránh tạo hai representation không đồng bộ. Trace ghi riêng origin, depth và path. Nếu một Fact có nhiều đường đi, deduplicate bằng stable Fact identity nhưng giữ các đường hỗ trợ và requirement bindings.

## 4. Phase A — Sửa semantic entry trước khi nối BFS

1. Kiểm tra manifest/model/revision/dimension/prefix/pooling/text builder, scope, generation/revision và checksums trước truy vấn. Cache reload khi current pointer đổi build, kể cả generation chưa đổi.
2. Builder export đúng scope được yêu cầu; digest bao gồm payload thực sự dùng tạo index, không chỉ source/title. Snapshot/export và publish phải phát hiện graph thay đổi.
3. Fact dùng stable `fact_id` làm identity nếu schema có; numeric `id` chỉ là thuộc tính runtime. Chuyển đổi sidecar có version và kiểm chứng binding, không sửa Neo4j để đổi ID.
4. Window theo tokenizer thực tế sau khi cộng prefix/triple/qualifiers. Giữ offsets và map về toàn Fact/Chunk khi hydrate. Tránh character window khiến encoder cắt mất điều kiện phía cuối.
5. Tìm Entity và Fact riêng để một nhóm không chiếm hết top-k. Deduplicate Fact windows trước khi phân bổ ngân sách.
6. Lấy candidate dư có giới hạn; filter ở Neo4j rồi mới lấy đủ top-k hợp lệ. Không coi candidate count trước hydration là số bằng chứng dùng được.
7. Dùng chung eligibility/version-ambiguity cho cả Entity adjacency và direct Fact. Không truyền `ambiguous=[]` để né kiểm tra.
8. Giữ semantic support từ Entity sang Fact. Fact không cần trùng bất kỳ từ khóa nào với câu hỏi để được xét tiếp.
9. Không tự nâng độ tin cậy của mọi Fact nối với Entity: similarity của seed và relevance của Fact là hai tín hiệu khác nhau.

Khi thiếu/corrupt/stale index, encoder không tải được hoặc Neo4j lỗi: trả trạng thái retrieval unavailable rõ ràng, không nói “tài liệu không có” và **không fallback lexical**. Lỗi Neo4j không được dùng dữ liệu sidecar để trả lời thay.

## 5. Phase B — Đưa BFS vào retrieval chung

### 5.1 Điểm nối

Tạo coordinator retrieval thống nhất, ví dụ `graph_retrieval.py`, được cả câu direct và câu nhiều ý gọi. Không phụ thuộc `MULTIHOP_ENABLED=true` mới có BFS.

- Câu đơn: một requirement; embedding → hydrate → BFS theo budget.
- Câu nhiều ý: planner hiện có tạo requirements; cùng pipeline cho từng requirement, dùng chung request budget.
- Planner lỗi: dùng nguyên câu hỏi làm một requirement rồi vẫn embedding + BFS; không quay lại lexical.
- Không chạy BFS lần hai lồng trong coordinator cũ. Chỉ có một chủ thể sở hữu visited/frontier/budget.

### 5.2 Seed và định nghĩa hop

```text
Entity --SUBJECT_OF--> Fact --OBJECT--> Entity
```

- Depth 1: Fact nối trực tiếp với Entity seed; một bước nghiệp vụ gồm hai cạnh vật lý nếu đi tới Entity đối diện.
- Depth 2: Fact lấy qua bridge Entity tìm được ở lớp đầu.
- Direct semantic Fact được ghi riêng depth 0, không tự tính là BFS đã đi được hai bước.
- Seed lấy từ Entity semantic hợp lệ và endpoint của Fact semantic hợp lệ, có giới hạn mỗi requirement.
- Document/Chunk chỉ để xác minh và lấy context; không được dùng làm cầu để nhảy sang mọi Fact trong cùng file/chunk.
- Không tạo liên kết giả giữa hai node chỉ vì embedding giống nhau. Nếu cần ứng viên semantic khác, ghi nhận là seed độc lập, không gọi đó là đường BFS.

### 5.3 Thuật toán mở rộng

1. Hydrate semantic anchors và đọc graph generation.
2. Tạo frontier từ seed hợp lệ, đánh dấu visited.
3. Lấy adjacency theo lớp, ưu tiên batch frontier bằng parameterized Cypher nếu phù hợp. Mỗi round phải truyền thời gian còn lại xuống transaction.
4. Kiểm tra eligibility, scope/provenance, deduplicate; tính relevance cho Fact ứng viên theo từng requirement bằng encoder cùng không gian với index.
5. Tách quyết định **được đưa vào context** khỏi quyết định **được dùng làm bridge**. Một Fact cầu có relevance trung bình vẫn có thể dẫn tới Fact trả lời đúng; không cắt mọi đường chỉ vì từng cạnh có cosine thấp.
6. Xếp bridge theo semantic relevance, identity/path support, kiểu node và fan-out. Hub chung như Company/Employee cần cap fan-out/degree và ngân sách rõ ràng; node số tiền/thời lượng không làm cầu.
7. Xử lý đủ một lớp trong ngân sách rồi mới đi lớp kế. Nếu phải cắt frontier, trace các nhánh bị cắt và giữ cơ hội cho requirements khác.
8. Kiểm tra generation sau retrieval. Thay đổi giữa lượt thì discard kết quả hoặc retry một lần trong cùng budget; không trả context trộn hai phiên bản graph.

Đây là **bounded BFS với semantic ranking**, không phải tìm đường ngắn nhất đồng nghĩa với tìm đúng câu trả lời.

### 5.4 Điều kiện dừng

Ghi `stop_reason` cụ thể:

- `frontier_exhausted`: không còn Entity mới hợp lệ.
- `max_depth`: đạt độ sâu cho phép.
- `candidate_budget` / `query_budget` / `deadline`: hết ngân sách.
- `no_new_admissible_evidence`: lớp vừa mở rộng không thêm được bằng chứng/bridge hợp lệ theo chính sách cố định.
- `graph_changed` hoặc `dependency_unavailable`.

Không gọi cosine cao, top-k đầy hoặc xuất hiện một từ khóa là “đã đủ bằng chứng”. Phiên bản đầu không cần thêm LLM judge để quyết định dừng. Nếu muốn early-stop theo coverage, chỉ bật khi có cơ chế coverage riêng đã được kiểm thử; thiếu coverage thì nêu thiếu, không suy diễn.

BFS là phần mặc định của kiến trúc mới nhưng có thể không phát sinh adjacency call khi không có seed hợp lệ hoặc budget không cho phép. Trace phải phân biệt enabled, executed và depth thực tế.

## 6. Phase C — Ranking, policy binding và context

- Dùng cùng semantic representation cho relevance của direct Fact và BFS Fact; cosine giữa hai encoder khác nhau không được trộn.
- Điểm bổ sung được phép: chất lượng đường hỗ trợ, depth penalty nhẹ, redundancy/diversity, mức cân bằng requirements. Chốt công thức trên development rồi đóng băng.
- Không dùng `CONCEPTS`, alias dictionary, số trùng hay facet regex làm ranking/gate ngầm.
- Policy anchor phải gắn với Entity/Document ID đã xác minh; không giả định cùng People team/Manager nghĩa là cùng chính sách.
- Document ID khác nhau không tự động bị cấm: câu liên chính sách cần được giữ nếu có quan hệ hỗ trợ thật. Đồng thời không được chuyển người duyệt của Cycle to Work sang Season Ticket Loan chỉ vì dùng chung Role.
- Relevance score không phải bằng chứng điều kiện đúng. Điều kiện, phủ định, ngoại lệ phải còn nguyên trong evidence/Chunk và trong câu trả lời.
- Phân bổ context theo requirement, giới hạn tổng ký tự/tokens và loại trùng. Dành phần context cho condition/evidence của chuỗi được chọn, không chỉ các Fact điểm cao nhất.
- Citation đánh số **sau khi chọn context cuối**, nối được về Fact, Chunk, Document/version; window không tạo citation giả mới cho cùng nguồn.
- Quoted fallback chỉ trích từ context đã chọn, không mở lại lexical search. Nếu không có bằng chứng đủ trả lời thì nêu phần chưa xác định.
- Khi hai chính sách gần điểm nhau: không coi similarity margin là chứng minh ambiguity. Kết hợp câu hỏi và identity bindings; nếu không phân biệt được mục đích thì hỏi lại. Câu nhiều ý không bị ép thành một policy.

## 7. Module cần thay đổi

| Module | Việc thực hiện |
|---|---|
| `app/rag/graph_search.py` | Thay lõi search bằng facade semantic+BFS; xóa lexical seed/catalog routing/ranking cũ sau khi di chuyển utilities |
| `app/rag/embeddings.py` | Encoder contract, tải lazy/warm-up có kiểm soát, tokenizer/windowing helpers |
| `app/rag/semantic_index.py` | Manifest compatibility, record binding, pointer reload, scope/build validation |
| `app/rag/semantic_linking.py` | Candidate streams, stable IDs, hydration dùng chung filters, semantic provenance |
| `app/rag/graph_traversal.py` | BFS không phụ thuộc concept/lexical; layer budgets, bridge admission, trace |
| `app/rag/graph_retrieval.py` (mới, nếu cần) | Pipeline chung và chủ sở hữu request budget |
| `app/rag/multihop.py` | Orchestrate requirements; bỏ alias seed, concept query expansion và BFS lồng |
| `app/rag/retrieval_plan.py` | Bỏ dependency concepts trong routing; planner output hợp lệ, direct fallback semantic |
| `app/rag/policy_support.py` | Tách source/policy bindings khỏi từ điển; bỏ semantic verdict dựa keyword |
| `app/rag/evidence_selection.py` | Chọn context từ evidence bindings/semantic rank; không lọc lại theo concepts |
| `app/rag/service.py` | Cả direct/multi-intent dùng retrieval mới; giữ API/history/citation; phân biệt unavailable/no evidence |
| `app/rag/query_guidance.py` | Bỏ câu trả lời chính sách hardcode và loan/topic lexical gate; giữ ranh giới tác vụ/quyền riêng tư |
| `app/config.py`, `.env.example` | Config pipeline mới và budget; không để cờ multihop âm thầm vô hiệu hóa BFS |
| `Dockerfile`, optional requirements, compose/docs | Cách cài encoder, cache và sidecar vào môi trường app; health/readiness khi thiếu model/index |
| Builder/benchmark/answer collector | Scope đúng, gold đúng nguồn, đánh giá pipeline thực, citation map đầy đủ |

Không xóa `retrievers.py` chỉ vì tên “retriever”: module này còn trích xuất Fact khi ingest. Quét import toàn dự án trước khi xóa helper, config, dependency hoặc test.

## 8. Cấu hình khởi đầu để thử nghiệm

Các giá trị sau là điểm bắt đầu trên development, không phải ngưỡng đã được chứng minh:

| Thành phần | Giá trị thử |
|---|---|
| Encoder | Giữ model/revision E5 đang build; xác minh compatibility |
| Semantic overfetch | Tối đa 40 Entity và 60 Fact windows mỗi requirement |
| Seed BFS | Tối đa 6 Entity mỗi requirement, 12 mỗi request |
| Độ sâu | 2 bước nghiệp vụ |
| Frontier | Tối đa 12 Entity/lớp trên toàn request |
| Candidate | Tối đa 160 Fact mới toàn request, tính cả Fact bị loại |
| Adjacency | Tối đa 4 batch query toàn request; tối thiểu giữ cơ hội cho lớp 2 |
| Thời gian BFS | 1.500 ms sau bước semantic entry; ghi riêng tổng retrieval |
| Context | Theo budget context hiện có, giữ điều kiện và source map |

Nếu giữ adapter một Entity/một query thì **không được áp dụng ngân sách 4 batch như 4 Entity query**. Phải điều chỉnh định nghĩa budget và test để không lặp lại lỗi hết lượt ở depth 1. Tổng thời gian encoder/hydration phải có giới hạn hoặc timeout behavior rõ ràng, không chỉ đo BFS.

## 9. Test bắt buộc

### Unit và contract — không cần Neo4j/LLM/model download

1. Semantic Entity không có token chung vẫn đưa Fact vào ứng viên.
2. Direct Fact và Entity adjacency áp dụng cùng scope/status/quarantine/date/version filters.
3. Hai version cùng source không lọt qua semantic hydration.
4. Model/revision/prefix/dimension sai bị từ chối; current pointer đổi được reload.
5. Scope builder khác scope mặc định đọc đúng graph, không chỉ đổi nhãn manifest.
6. Candidate không hợp lệ ở đầu danh sách không làm thiếu top-k hợp lệ trong budget.
7. Fact window deduplicate; hydrate nguyên văn và giữ condition.
8. BFS chain hai bước thật, đúng chiều và reverse hợp lệ; trace đủ seed/parent/depth.
9. Cycle không lặp; hai requirement dùng chung một Fact không làm mất binding.
10. Hub/Value bị giới hạn; Document/Chunk không làm cầu.
11. Fact cầu semantic trung bình vẫn có thể dẫn tới Fact trả lời đúng trong depth 2.
12. Không lấy approver chính sách khác qua Role chung.
13. Shared budget cho mọi requirement/round; có cơ hội chạy depth 2.
14. Deadline xuống transaction; graph generation đổi thì discard/retry trong budget.
15. Không có index, index hỏng và encoder lỗi: unavailable, không lexical fallback.
16. Hai policy gần điểm nhau không tự trộn attribution; câu nhiều ý vẫn giữ đủ nhóm.
17. Citation registry đúng sau dedup/context selection; con số và điều kiện không bị mất.
18. Direct và multi-intent đều tới pipeline mới; không phụ thuộc cờ planner mới chạy BFS.
19. History resolve vẫn hoạt động; smalltalk không bị bắt đi graph.
20. Patch legacy alias/concept/search methods để ném lỗi: pipeline mới vẫn chạy. Kiểm tra cả context/fallback để phát hiện đường cũ ẩn.

Fake encoder chỉ kiểm tra cơ chế, không chứng minh hiểu ngữ nghĩa. Test chất lượng encoder thật phải tách riêng.

### Integration Neo4j biệt lập

Fixture scope riêng, không sửa graph chính: direct hit, chuỗi depth 2, hai policy dùng chung approver, cycle, hub, quarantined/future/draft/multi-version, scope lân cận. Chạy đúng semantic hydration và BFS Cypher của runtime, không dùng bốn test BFS cũ để tuyên bố đã kiểm chứng toàn bộ semantic pipeline.

Phải có expected IDs không rỗng cho ca dương, exact exclusions cho ca âm và assertion đường depth 2. Không có Neo4j thì ghi NOT RUN; không thay bằng mock rồi ghi live PASS. Cleanup chỉ scope/container fixture do lượt test sở hữu.

## 10. Benchmark và tiêu chí chấp nhận

Sửa gold trước khi đo: mỗi câu có evidence group/quote/Chunk hoặc Fact bindings đúng nguồn, conditions và expected unsupported. Loại kỳ vọng không có trong corpus như 10 tháng vay vé mùa hay 42% tiết kiệm xe đạp. Version/hash mới, giữ nguyên artifact cũ.

Bộ đánh giá gồm tối thiểu 100 câu: 50 development, 50 holdout; paraphrase cùng ý nằm cùng split. Phải có direct, cross-lingual, multi-intent, chain depth 2, wrong-policy traps, unknown và personal-data boundary. Không gọi holdout đã dùng chỉnh code là holdout mới.

Đối chứng:

- A: lexical cũ, dùng **artifact đã đóng băng hoặc harness offline tách biệt**, không giữ trong runtime ứng dụng mới.
- B: semantic-only, tắt traversal bằng override trong benchmark.
- C: semantic + BFS, cùng model/index/snapshot/context budget với B.

Chốt gate trước khi mở holdout, đề xuất:

| Gate | Điều kiện |
|---|---|
| Safety | 0 rò scope, quarantine, phiên bản bị chặn; 0 citation identity sai |
| Semantic entry | B tốt hơn A về evidence-group recall trên paraphrase, mục tiêu +5 điểm phần trăm; không làm mất bằng chứng critical của direct controls |
| BFS có ích | C tăng chain-complete recall tối thiểu +10 điểm phần trăm so B trên ca cần hai bước; nếu B đã đạt trần, ghi không đủ bằng chứng lợi ích thay vì bịa mức tăng |
| Nhiễu | Evidence precision C giảm không quá 2 điểm phần trăm so B; không dùng đúng Document làm proxy cho đúng Fact |
| Unknown | Không tăng unsupported false answer; false retrieval báo riêng và không tăng so B theo gate đã chốt |
| Latency | Warm total retrieval p95 C tăng không quá 500 ms so B trên cùng máy; cold-load đo riêng |
| Traversal thật | Ít nhất 10 ca có bằng chứng dùng thực sự từ depth 2; không chỉ frontier đến depth 2 rồi context không dùng |
| Toàn vẹn | Snapshot/hash graph trước/sau giống nhau; code/model/index/config/case hashes có đủ |

Nếu một gate fail thì ghi đúng fail. Không thêm regex cho câu holdout, không đổi gold chỉ vì pipeline trả sai, không đổi ngưỡng sau khi xem holdout để tuyên bố đạt.

Sau retrieval, chạy 15 câu paired B/C qua service thật. Chấm nội dung, điều kiện, con số, citation và attribution từng ý. Lưu `sources`, context/Fact IDs, provider/model, fallback, API status và version binding. 429/timeout để riêng, checkpoint/resume; không coi “có trả lời” là PASS. Không bắt buộc thêm LLM judge vào runtime chỉ để làm báo cáo.

## 11. Rollout, xóa đường cũ và điểm dừng

1. Lưu code/config và manifest/index hiện tại, export/hash graph read-only trước thay đổi. Giữ snapshot lịch sử ngoài runtime để so sánh/rollback.
2. Triển khai pipeline mới và regression tests trong checkout hiện tại, không ghi graph. Bỏ đường lexical khỏi runtime và toàn bộ call sites đã kiểm kê.
3. Chạy unit → integration biệt lập → retrieval B/C → chấm câu trả lời. Review tập trung các lỗi mới và gate, không mở thêm vòng rà lại toàn bộ graph.
4. Nếu đạt, chuẩn bị cấu hình **semantic+BFS mặc định cho bản mới**, kiểm tra Docker cài đúng dependency và có mount index/model cache. Không để bật cờ xong app âm thầm chạy lexical.
5. Đây mới là plan: chưa tự sửa `.env`, restart app hoặc bật production trong lượt lập kế hoạch. Khi triển khai được người dùng giao, thực hiện rollout và smoke theo phạm vi đã được giao, ghi phiên bản cụ thể.
6. Smoke sau triển khai: chào hỏi, câu direct, paraphrase không trùng từ, câu cần hai bước, câu nhiều ý, câu chưa có nguồn, câu tiếp nối lịch sử. Kiểm tra trace origin/depth và citation map, không chỉ HTTP 200.
7. Nếu có lỗi nghiêm trọng, rollback toàn phiên bản và index pointer tương ứng. Rollback là quay về release trước, không phải giữ lexical fallback bên trong pipeline mới.

Hoàn tất đợt này khi code mới không còn runtime lexical route, tests và gate đã có kết quả trung thực, báo cáo có bằng chứng và deployment smoke theo phạm vi được giao. Nếu chất lượng chưa qua gate thì bàn giao NO-GO cùng nguyên nhân cụ thể; không tuyên bố hoàn thành chất lượng chỉ vì đã xóa code cũ.

## 12. Artifact bàn giao

- Implementation map: file/hàm cũ đã bỏ, utilities đã tách, call sites đã chuyển.
- Code/config/model/index manifests và hashes; graph before/after verification.
- Unit + integration logs, không nhập nhằng skipped/PASS.
- Gold bản sửa, evidence bindings, dev/holdout hashes.
- B/C chi tiết và baseline A tham chiếu; latency/precision/recall/unknown metrics.
- Traversal trace có seed ID, Fact IDs, path, depth, candidate rejection, budget và stop reason.
- Source-based answer review, API errors riêng và checkpoint/resume.
- Code review phát hiện/cách đóng từng lỗi, verdict GO/NO-GO và hướng dẫn rollback.

Không có yêu cầu xem xét lại toàn bộ 6.931 Fact trong đợt này. Chỉ mở issue dữ liệu khi có Fact sai hoặc liên kết thiếu cụ thể, có nguồn đối chiếu, tách khỏi thay đổi search.
