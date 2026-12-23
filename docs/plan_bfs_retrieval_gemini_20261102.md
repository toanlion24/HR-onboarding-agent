# Prompt triển khai BFS có kiểm soát cho HR Graph Assistant

Bạn là kỹ sư triển khai và kiểm thử trong repository `hr-onboarding-agent`. Hãy thực hiện kế hoạch dưới đây, không chỉ trả lại một đề xuất. Đọc mã nguồn thực tế trước khi sửa. Ghi rõ những gì thực sự đã chạy, những gì chưa chạy và nguyên nhân.

## 1. Mục tiêu và giới hạn

Thêm bounded BFS theo Entity–Fact–Entity để mở rộng bằng chứng theo từng yêu cầu của câu hỏi. Giữ nguyên Neo4j schema v3, corpus và dữ liệu hiện tại. Tái sử dụng planner, bộ lọc, GraphFact, CitationRegistry và quá trình dựng context.

Đây là thử nghiệm retrieval có feature flag, mặc định tắt. Không tự bật trên hệ thống chính. Không ingest/re-index, không tạo/sửa/xóa node/cạnh, không thêm graph embedding, không chuyển về SQLite/vector store. Không thay model/prompt trả lời để che lỗi retrieval. Không sửa gold cho phù hợp với output.

Không cam kết truy vấn tuyệt đối không thừa/thiếu. Phải đo mức cải thiện và giới hạn. BFS chỉ quyết định thứ tự mở rộng; đường đi không chứng minh một kết luận HR. Heuristic topic/facet không phải bộ kiểm chứng ngữ nghĩa.

## 2. Đọc và đóng băng baseline

Đọc ít nhất:

- `app/rag/graph_search.py`: match_strength, catalog, CANDIDATES, ranking, bộ lọc và kiểm tra generation.
- `app/rag/retrievers.py`, `app/rag/models.py`, `app/rag/neo4j_store.py`.
- `app/rag/retrieval_plan.py`, `app/rag/multihop.py`.
- `app/rag/service.py`: legacy, coordinator, consistency retry, fallback.
- `app/rag/evidence_selection.py`, `app/rag/citation_registry.py`, `app/rag/answer_checks.py`.
- `app/config.py`, `.env.example`, các test liên quan.

Kiểm tra AGENTS.md áp dụng và git status. Bảo toàn thay đổi có sẵn, không reset/clean toàn repository. Không in secret từ .env.

Chạy toàn bộ test hiện có trước khi sửa. Ghi lệnh, exit code, pass/fail/skip; không lấy số lượng test của báo cáo cũ làm kết quả hiện tại. Lỗi baseline ghi riêng, không nhận là lỗi do BFS và không bỏ qua âm thầm.

Tạo thư mục kết quả riêng có timestamp trong `data/graph_optimization/`. Ghi hash mã nguồn liên quan, cấu hình đã loại secret, fixture và dữ liệu đánh giá. Không ghi .env nguyên văn.

Nếu đọc graph thật: dùng kết nối chỉ đọc; không khởi tạo luồng tự gọi ensure_schema/ingest. Chụp snapshot chuẩn hóa toàn bộ thuộc tính node/cạnh trong scope trước và sau, sort ổn định và tính SHA-256. Không chỉ dùng node count hoặc GraphState fingerprint để khẳng định graph không đổi. Full snapshot có thể được loại khỏi git và chỉ công bố hash.

## 3. Định nghĩa chính xác một bước

Schema thực tế:

```text
Document --CONTAINS--> Chunk --SUPPORTS--> Fact
Entity --SUBJECT_OF--> Fact --OBJECT--> Entity
```

`Fact.relation` là quan hệ nghiệp vụ; không coi HAS_LIMIT/REQUIRES là cạnh vật lý nếu database không có chúng. Entity.kind là loại thực thể.

Một business step = đi từ một Entity qua một Fact hợp lệ tới Entity ở đầu còn lại: hai cạnh vật lý. depth=1 là các Fact kề seed; depth=2 là mở rộng từ Entity cầu nối của lớp trước. Ghi rõ định nghĩa trong code/doc/test.

Document/Chunk dùng làm provenance và xác minh bằng chứng; không dùng đường đi qua chung Document để suy ra hai chính sách liên quan về nghiệp vụ. document_passage có thể là nguồn trả lời theo hành vi cũ nhưng không tự động là cạnh cầu nối nghiệp vụ.

## 4. Kiến trúc đề xuất

### 4.1 Module traversal mới

Tạo `app/rag/graph_traversal.py` với coordinator độc lập, dependency injection để test không cần API/database. Tránh vòng import với graph_search/multihop.

Interface minh họa; điều chỉnh theo mã nguồn thật nhưng giữ nguyên ý nghĩa:

```python
@dataclass
class TraversalLimits:
    max_business_depth: int = 2
    max_seed_entities: int = 8
    max_frontier_entities: int = 12
    max_candidates_per_entity: int = 20
    max_total_candidates: int = 120
    max_adjacency_calls: int = 4
    max_elapsed_ms: int = 1500

def traverse_requirement(requirement, seed_ids, *, expand_fn,
                         request_budget, as_of, scope, generation):
    # Trả GraphFact, bằng chứng đường đi, trạng thái và trace.
    ...
```

Các số trên là điểm khởi đầu thử nghiệm, không phải ngưỡng tối ưu đã được chứng minh. Max_total_candidates và budget tổng phải chia sẻ cho cả request, các requirement, fallback và retry. Giới hạn layer/frontier có thể áp dụng theo requirement nhưng không nhân ngân sách tổng lên vô hạn.

### 4.2 Tách API lấy adjacency khỏi tìm kiếm câu chữ

Trong `graph_search.py` hoặc adapter riêng, bổ sung hàm nhận Entity ID đã được xác thực và trả Fact kề cùng endpoint IDs. Không giả BFS bằng cách gọi lại `search()` với target_node dưới dạng text.

Tái sử dụng/tách helper cho lọc và map GraphFact, tránh hai bản filter lệch nhau. API tìm kiếm cũ và GraphFact constructor vẫn tương thích.

Seed cho mỗi requirement lấy từ catalog/linking hiện có, hoặc endpoint phù hợp của Fact lớp đầu; phải nêu và test cách chọn. Không coi mọi endpoint của mọi Fact là seed liên quan. Không cần thay planner thành một hệ thống entity linking mới trong lượt này. Thiếu seed phải ghi `no_seed`, không mở rộng toàn graph; đây vẫn là giới hạn hiểu câu hỏi chưa được BFS giải quyết.

### 4.3 Truy vấn Neo4j

Dùng Cypher cố định và parameterized, chỉ đọc. Mẫu logic:

```text
frontier Entity ID
  → Fact kề qua SUBJECT_OF hoặc OBJECT
  → nối lại subject/object đúng chiều và provenance Document/Chunk
  → áp dụng bộ lọc hiện hành
  → trả fact + endpoints + nguồn
```

Không dùng variable-length path không giới hạn, shortestPath bất kỳ giữa node phổ thông hoặc để LLM tự sinh/chạy Cypher.

Giữ các ràng buộc hiện có: scope của mọi node, status của Fact/Chunk/Document, loại quarantined, effective date và cùng as_of, evidence không rỗng, chunk_id/document_id/source/version nhất quán, phiên bản mơ hồ bị loại.

Giữ thông tin country/organization; không tự coi department là quyền truy cập. Nếu bổ sung filter scope rõ ràng phải áp dụng đồng nhất mọi lớp và có test. Không mặc định tài liệu GB áp dụng cho VN.

Giới hạn số hàng nhận về từng Entity trong database, không fetch mọi hàng rồi mới slice Python. Dùng thứ tự ổn định khi truncation và ghi cờ truncated; không tuyên bố đó là top-k semantic nếu mới sắp ID. LIMIT cuối câu query không đảm bảo chi phí duyệt đã bị giới hạn: kiểm tra EXPLAIN/PROFILE trên database thử nghiệm, chú ý Entity hub, đặt timeout giao dịch theo thời gian còn lại. Không tự tạo index trên production.

### 4.4 Thuật toán BFS theo lớp

1. Giữ requirement gốc và anchors chính sách trong toàn bộ quá trình, không thay bằng tên cầu nối rồi mất chủ đề.
2. Khởi tạo frontier từ seed IDs; visited_entities theo ID trong cùng requirement, seen_facts theo stable_fact_key. Cache adjacency dùng chung request được key theo scope, generation, as_of, filters, ID và giới hạn liên quan.
3. Query một batch của lớp hiện tại. Lưu nhận diện depth và đường đi cha. Thu thập các parent path cần thiết khi nhiều seed cùng dẫn đến một Fact; có cap số path để tránh tăng bộ nhớ vô hạn.
4. Lọc Fact bằng điều kiện nguồn, topic/facet của requirement, giữ evidence/qualifiers/điều kiện/ngoại lệ. Điểm thấp hoặc bị loại ghi reason tổng hợp.
5. Thu thập candidate và chọn Entity cầu nối cho lớp kế tiếp từ các Fact phù hợp. Điều kiện mở rộng cầu nối có thể khác điều kiện Fact đủ để trả lời facet: Fact về completed probation có thể là cầu nối nhưng không tự trả lời ai duyệt. Không yêu cầu mọi cầu nối đã trả lời hoàn chỉnh requirement, vì như vậy sẽ chặn multi-hop thực sự.
6. Không dùng Value (số tiền/thời gian), node thông tin chung hoặc document_passage làm cầu nối mặc định. Hub Employee/Made Tech không được tự do mở rộng; chỉ cho phép theo chính sách rõ ràng, có cap và test. Không dựa duy nhất vào danh sách tên tiếng Anh để nhận diện hub.
7. Chính sách chiều/quan hệ phải dựa vào Fact.relation, endpoint kind và facet. Cho phép đọc một Fact từ hai đầu không có nghĩa được đảo ngữ nghĩa quan hệ.
8. Xếp hạng frontier phù hợp requirement rồi mới cap, giữ traversal theo lớp. Gọi đây là bounded, relevance-filtered BFS; không tuyên bố BFS đầy đủ/shortest path guarantee sau pruning.
9. Dừng với lý do rõ ràng: no_seed, frontier_exhausted, no_new_evidence, max_depth, candidate_budget, query_budget, deadline, generation_changed, hoặc heuristic_candidate_coverage. Trạng thái coverage không được đặt tên semantic_verified chỉ từ lexical overlap.
10. Kiểm tra generation/revision nhất quán. Nếu đổi, loại toàn bộ kết quả pha trộn và retry tối đa một lần trong ngân sách/thời gian còn lại; không reset budget. Database unavailable phải phân biệt với không có tài liệu.

Nếu gate heuristic coverage dừng sớm, phải có test chống dừng khi mới có tên policy nhưng thiếu amount/condition/approval; lưu đây vẫn chỉ là heuristic, không bảo đảm đầy đủ ngữ nghĩa.

### 4.5 Tích hợp coordinator và service

Tích hợp trước hết vào requirement-level retrieval của MultiHopCoordinator; giữ planner hiện tại. `MULTIHOP_ENABLED` và cờ BFS là hai chức năng riêng. Cần ma trận hành vi:

- multihop off + BFS off: legacy hiện tại.
- multihop on + BFS off: coordinator hiện tại.
- multihop on + BFS on: planner/coordinator với BFS mở rộng.
- multihop off + BFS on: không âm thầm bật planner; quy định rõ BFS không hoạt động và trace báo prerequisite disabled, hoặc kiểm tra config sớm bằng lỗi dễ hiểu. Chọn một cách và test.

Luồng direct trong multihop hiện có thể bypass coordinator: phải chọn rõ direct giữ nguyên hay được mở rộng khi thiếu bằng chứng. Bản đầu có thể giữ direct nguyên để giảm scope; khi benchmark phải báo nhóm nào thực sự chạy BFS, không nhận công của BFS ở các case bypass.

Gộp seed search, text expansion cũ, adjacency BFS, retry và fallback vào một bộ đếm/budget tổng. Tách số retrieval operation, adjacency query và GraphState read để báo cáo minh bạch. Không chạy đồng thời cả text expansion cũ và BFS một cách trùng lặp không được tính budget.

Không hạ điều kiện/facet để lấy nguồn bất kỳ khi thiếu. Một requirement không có bằng chứng không được lấp bằng nguồn của requirement khác. Câu trả lời có thể trả phần biết và nêu phần chưa có căn cứ.

Giữ build_multihop_context, CitationRegistry và update_final_coverage; citation được đánh sau lựa chọn context. Không cắt mất câu điều kiện để ép vào giới hạn. Mất nguồn do context budget phải chuyển requirement tương ứng sang missing/unverified.

## 5. Cấu hình và trace

Thêm `GRAPH_BFS_ENABLED=false` và các giới hạn tương ứng trong settings/.env.example, validate kiểu/range. Không ghi cờ bật vào .env thật, không restart production.

Trace tối thiểu:

- mode, scope, as_of, generation/revision; seed IDs và requirement ID.
- depth_definition; số lớp thực chạy.
- frontier trước/sau lọc; visited count; số candidate lấy/giữ/loại; truncated.
- path Entity–Fact–Entity với Fact key và hướng đọc, không chỉ chuỗi text query.
- thời gian và bộ đếm dùng/chưa dùng; cache hits; stop_reason.
- requirement status trước/sau dựng context và missing_requirements.

Trace có cap, không log API key, toàn bộ lịch sử hội thoại hoặc sao chép toàn corpus.

## 6. Test bắt buộc

### 6.1 Unit tests không gọi API/Neo4j thật

Tạo fixture graph nhỏ có nội dung rõ ràng và fake adjacency ghi log mọi lời gọi. Tối thiểu các nhóm sau:

1. Feature flag off giữ hành vi cũ và không gọi adjacency.
2. Ma trận hai flag đúng hợp đồng, không tự bật planner.
3. Một bước trả Fact đúng, không query lớp sau khi không cần theo stop policy.
4. Chuỗi A→B→C: lớp sau thật sự query ID B lấy từ cạnh A→B; không chỉ query lại câu hỏi.
5. Hai nhánh A→B và A→D: chứng minh xử lý lớp gần trước khi sang lớp sâu, không biến thành DFS.
6. Cycle A→B→A không lặp vô hạn; self-loop và duplicate được xử lý.
7. Một Fact qua nhiều seed/path không nhân citation; hai requirement vẫn có mapping riêng.
8. Không có seed; frontier rỗng; không có fact mới đều có stop_reason đúng.
9. Max depth tính theo business steps, không nhầm với cạnh vật lý.
10. Cap frontier, candidates mỗi Entity, tổng candidates, query budget và deadline hoạt động; dependency injection clock để test deterministic.
11. Giới hạn dùng chung khi nhiều requirement, retry, fallback; không reset budget khi generation đổi.
12. Generic hub không kéo cả graph; Value £2500 không nối hai policy chỉ vì cùng số.
13. Fact làm cầu nối có thể chưa trả lời facet; không bị loại hết trước khi tới bằng chứng lớp sau.
14. PROHIBITS/negation/condition không bị đảo nghĩa khi đọc từ target về subject.
15. Một Role/MANAGED_BY hoặc mention manager không đủ chứng minh approval.
16. Người duyệt Cycle to Work không bị gán sang Season Ticket Loan dù cùng Employee/People team.
17. Quarantined, unapproved, future-effective, scope khác, source/version lệch và phiên bản mơ hồ bị loại ở mọi lớp.
18. document_passage không được dùng như cạnh cầu nối nghiệp vụ; context nguồn vẫn được giữ theo hợp đồng.
19. Generation đổi giữa lớp: không trộn graph; đổi lần nữa trả lỗi rõ ràng.
20. Database timeout/unavailable không bị biến thành câu 'tài liệu không có'.
21. Kết quả cùng score có thứ tự ổn định; truncated phản ánh đúng.
22. Context cap thật; không mất điều kiện, ngoại lệ, đơn vị, tiền tệ.
23. Citation IDs tồn tại trong registry cuối; duplicate/path khác nhau không tạo ID sai; nguồn bị bỏ không còn citation.
24. Không suy ra đủ bằng chứng chỉ vì có từ khóa; final context thiếu requirement phải phản ánh thiếu.
25. Cache không dùng lẫn as_of/scope/generation/filters hoặc làm mất coverage requirement khác.

Test phải kiểm tra kết quả và lời gọi thực tế, không chỉ assert mock trả về hoặc string có chữ BFS.

### 6.2 Integration trên Neo4j biệt lập

Dùng database/container/scope thử nghiệm riêng; các fixture synthetic phải được nạp vào nơi biệt lập. Tuyệt đối không cleanup bằng query thiếu scope/container guard.

Kiểm tra query thực tế nhận frontier IDs, trả endpoint/path đúng, toàn bộ filters, cap từng Entity, transaction timeout, hub lớn và generation consistency. Nếu môi trường không có Neo4j, ghi rõ integration NOT RUN, không gọi unit mock là integration PASS.

Chạy test suite đầy đủ sau thay đổi. Không sửa/skip test cũ để che regression. Báo riêng baseline fail, new fail, skip có lý do.

## 7. Benchmark retrieval và review

Chuẩn bị 60 câu cố định với source spans và expected evidence groups được kiểm tra thủ công từ corpus hiện tại:

- 15 direct control.
- 15 chuỗi hai bước thực sự cần Entity cầu nối.
- 10 câu nhiều ý nhưng độc lập, để phân biệt decomposition với traversal.
- 10 case bẫy: generic hub, sai policy approval, thiếu nguồn, điều kiện phủ định, khác scope/version.
- 10 biến thể tiếng Việt/ngữ cảnh tiếp nối, ghi nhận giới hạn seed linking.

Chia 30 development + 30 holdout cố định, phân tầng các nhóm. Với case không tìm được chuỗi thực hợp lệ trong corpus, báo thiếu topology và thay thiết kế trước khi khóa benchmark; không tự tạo cạnh production. Giữ test synthetic riêng, không trộn vào tỷ lệ thành công corpus thật.

Gold phải chấp nhận nhiều tập bằng chứng tương đương, không yêu cầu trùng duy nhất một Fact ID nếu cùng nguồn chứng minh. Có expected_missing cho thông tin corpus thực sự không có; không bịa đáp án hoặc lấy luật ngoài corpus làm gold.

So sánh cùng snapshot/config/as_of, A: BFS off; B: BFS on, giữ nguyên planner. Để tách ảnh hưởng LLM, freeze/replay cùng RetrievalPlan cho A/B ở benchmark retrieval. Case bypass phải báo riêng.

Đo trước generation, không gọi model trả lời:

- Evidence-group recall@context: tỷ lệ nhóm bằng chứng bắt buộc thực sự còn trong context cuối.
- Precision/noise bằng nhãn relevance đã review; không dùng alias score làm gold.
- Coverage theo từng ý; thiếu điều kiện/ngoại lệ/con số.
- Tính hợp lệ provenance, citation registry; phân biệt citation tồn tại với citation chứng minh nội dung.
- Latency p50/p95/max, query count, frontier/candidate size, chars context, truncation và stop_reason.
- Số case thật sự đi depth≥2 và có expected proof chain; không gọi decomposition là BFS thành công.

Đếm warm/cold riêng và ghi số lần lặp; interleave A/B, không so lần cold của A với lần warm của B. Giới hạn snapshot/index/cache phải nêu rõ.

Tiêu chí GO đề xuất, khóa trước khi xem holdout:

1. Không có regression P0/P1, không có rò scope/quarantined, không có provenance/citation ID hỏng trong bộ test.
2. Evidence-group recall trên tập cần chuỗi tăng ít nhất 10 điểm phần trăm so với baseline; báo cả tử số/mẫu số. Đây là tiêu chí thử nghiệm, không bảo đảm thống kê với mẫu nhỏ.
3. Nhóm direct không mất bằng chứng bắt buộc; wrong-policy approval không xuất hiện trong case bẫy.
4. Noise của candidate không tăng quá 5 điểm phần trăm; báo cách gán nhãn và denominator.
5. Retrieval p95 tăng không quá 500 ms trên cùng môi trường và mọi giới hạn truy vấn/thời gian có hiệu lực. Budget 1500 ms là điểm khởi đầu; nếu baseline đã vượt, điều chỉnh có lý do trước khi mở holdout, không sửa sau khi thấy fail.
6. Nếu không đủ case thực cần depth≥2 để kết luận, verdict là insufficient_evidence, không phải PASS toàn bộ.

Không đạt: giữ flag off, báo nguyên nhân tập trung; không tự mở thêm chu kỳ chỉnh vô hạn hoặc đổi ngưỡng để PASS. Giữ kết quả holdout đầu tiên; chỉnh theo holdout phải gọi là development và cần tập đánh giá mới nếu muốn tuyên bố khả năng khái quát.

## 8. Kiểm tra câu trả lời qua model

Chỉ làm sau retrieval/integration ổn; dùng provider hiện có qua gateway, có checkpoint/resume và giới hạn retry. Chọn 20 câu đại diện từ bộ đã khóa, chạy paired A/B với cùng model/config. Nếu quota không đủ, lưu kết quả đã có và ghi NOT COMPLETE; không tự động đổi provider giữa A/B mà không tách thống kê.

Review từng câu theo: đúng nội dung; đủ điều kiện/ngoại lệ; số, đơn vị, tiền tệ; có trả đủ các ý; claim được citation hỗ trợ; xử lý unknown đúng; không chuyển thẩm quyền từ policy khác.

Chấm PASS/PARTIAL/FAIL, gắn claim và source span. Tách rõ API failure, seed/planner failure, traversal/filter/ranking failure, context truncation, model hallucination và answer-check/fallback failure. Lỗi HTTP không tự tính là chất lượng graph kém; vẫn báo độ hoàn tất end-to-end riêng.

Self-review của cùng Gemini chỉ là review nội bộ, không ghi đã có human/Codex độc lập chấm. Chuẩn bị output đủ để chủ dự án/Codex review tiếp, không tự gọi thêm một hệ thống chấm ngoài cấu hình.

## 9. Vòng review mã nguồn cuối

Sau test, đọc lại toàn bộ diff như reviewer. Ưu tiên kiểm tra:

- Có BFS theo lớp và truy xuất ID thật không? Còn lẫn text expansion không tính budget không?
- Có giữ nghĩa chiều quan hệ, chủ thể policy, điều kiện và nguồn không?
- Có bị hub explosion, query không bounded, LIMIT giả hoặc timeout chỉ kiểm tra trước query không?
- Có cache/citation/visited dùng sai scope hoặc làm mất một requirement không?
- Có mất độ đúng khi fallback, retry, context budget hoặc flag off không?
- Báo cáo có lấy lexical score/coverage làm semantic correctness hoặc gọi nhiều subquery là nhiều hop không?

Mỗi finding có severity, file:line, cách tái hiện, ảnh hưởng và test chứng minh. Sửa lỗi nghiêm trọng, chạy lại các test chịu ảnh hưởng và suite cần thiết; không chạy lại benchmark tốn API nếu phần thay đổi không ảnh hưởng kết quả. Giữ lịch sử output trước/sau, không ghi đè để xóa failure.

## 10. Artifact bàn giao và điểm dừng

Bàn giao tối thiểu:

- Source code, unit/integration tests, config mặc định tắt.
- Tài liệu luồng và định nghĩa depth/budget/stop/coverage, cách bật trong thử nghiệm và rollback bằng flag.
- baseline_tests.log, final_tests.log, integration.log.
- cases_frozen.json, gold/source hashes, retrieval_baseline.json, retrieval_candidate.json.
- traversal_trace.jsonl với path và stop_reason thật.
- code_review.md, issue_closure.md, verification.json, report.md.
- Nếu đã gọi model: answers_baseline.json, answers_candidate.json và answer_review.md; đánh dấu tự review.

Report phải nêu số case chạy/không chạy, số thật sự mở rộng BFS, mức thay đổi recall/noise/latency, lỗi còn lại và verdict GO/NO-GO/INSUFFICIENT_EVIDENCE. Không đưa phần trăm hoàn thiện toàn dự án từ một benchmark retrieval.

Dừng sau khi bàn giao kết quả review được. Production flag, graph và corpus giữ nguyên. Không tự triển khai lên chính thức chỉ vì unit tests PASS.
