# Phân tích nguyên nhân RAG có exact evidence recall cao hơn GraphRAG

Phân tích này chỉ đọc mã nguồn và artifact đã chạy; không chỉnh tham số, không
chạy lại model và không sửa graph. Các nhận định dưới đây phân biệt điều quan sát
được với giả thuyết cần thí nghiệm thêm.

## Kết luận đúng phạm vi

Trên cấu hình và corpus hiện tại, RAG thuần đưa được nhiều đoạn gold vào context
hơn nhánh GraphRAG. Chỉ số là exact evidence recall, chưa phải answer correctness
hay kết luận chung rằng kiến trúc RAG thuần tốt hơn GraphRAG.

Ở 98 câu supported trong bộ lịch sử:

| Kết quả theo cặp câu hỏi | Số câu |
|---|---:|
| Cả hai cùng tìm đủ gold | 83 |
| Chỉ RAG tìm đủ gold | 9 |
| Chỉ GraphRAG tìm đủ gold | 4 |
| Cả hai đều chưa đủ gold | 2 |

RAG đạt 92/98, GraphRAG đạt 87/98: chênh lệch ròng 5 câu. Các cặp EN/VI cùng
chủ đề có tương quan nên không coi 98 câu là 98 quan sát độc lập hoàn toàn.

## 1. Hiệu chỉnh ngưỡng làm đảo thứ tự hai nhánh

Hai lượt có cùng vector build `7f8d6cb844304c6bbd579a5420f703e9`, cùng top-k 8,
corpus và model. RAG có kết quả:

| Cấu hình | RAG | GraphRAG |
|---|---:|---:|
| Ngưỡng RAG 0.80; graph 0.80 | 81/98 (82,65%) | 87/98 (88,78%) |
| Ngưỡng RAG 0.78; graph 0.80 | 92/98 (93,88%) | 87/98 (88,78%) |

11 câu RAG cải thiện sau khi hạ ngưỡng đều là câu tiếng Việt. Ngưỡng 0.78 được
chọn trên 30 câu development, không dùng tập mới để hiệu chỉnh.

Đây là bằng chứng rằng kết quả nhạy với cấu hình truy xuất. GraphRAG giữ ngưỡng
0.80 hiện có, chưa được hiệu chỉnh lại với cùng quy trình và ngân sách thử tham số
như baseline. Cần làm bước đó trước khi quy chênh lệch cho kiến trúc. Đặt cùng
ngưỡng số học cũng chưa đủ: phân phối cosine của chunk và fact/entity có thể khác
nhau, nhất là khi văn bản dùng để embedding có định dạng khác nhau.

Nguồn: `retrieval_113_20261215` và `retrieval_113_calibrated_20261215` trong
`data/rag_comparison`; manifest và tham số nằm trong `config.json` từng lượt.

## 2. top-k 8 hiện đang đếm hai đơn vị khác nhau

RAG lấy tối đa 8 chunk. GraphRAG chọn tối đa 8 fact; nhiều fact có thể cùng trỏ
về một chunk. Benchmark sau đó gộp các đoạn nguồn giống nhau trước khi đưa cho LLM.

Trung bình trên 98 câu supported:

| Đặc điểm context thực tế | RAG | GraphRAG |
|---|---:|---:|
| Đoạn bằng chứng được đưa vào context | 7,04 | 2,16 |
| Số ký tự context | 6.086 | 1.876 |

GraphRAG chọn trung bình 7,58 fact nhưng chỉ còn 2,16 đoạn khác nhau. Với cả
`lost_laptop_vi` và `counselling_budget_vi`, 8 fact được chọn chỉ bao phủ 1 đoạn.
Giới hạn chung 16.000 ký tự là trần, không buộc hai nhánh dùng cùng lượng thông tin.

Do đó RAG đang có lợi thế về độ bao phủ bằng chứng. Điều này cũng có đánh đổi:
trên 15 câu unsupported, RAG trả context cho 11 câu, graph cho 10 câu. Source MRR
của graph cao hơn (0,9388 so với 0,8624). Hai chỉ số đó không phải precision theo
claim, nhưng cho thấy không nên chỉ nhìn một chỉ số recall.

Vị trí mã: `graph_retrieval.py::_score_and_select`,
`compare_rag_graphrag.py::graph_hits`, `vector_retrieval.py::pack_context`.

## 3. Phần lớn câu thua là đúng tài liệu nhưng thiếu đúng đoạn

Phân loại 9 câu chỉ RAG tìm đủ gold:

- 7 câu: GraphRAG có đúng tài liệu gold trong context nhưng không có đoạn gold.
- 1 câu: GraphRAG không có context (`probation_review_vi`); trace có 0 candidate
  ở bước index search, vì vậy BFS không có seed để mở rộng.
- 1 câu: GraphRAG chọn tài liệu khác (`income_percentage_vi`), nghiêng về sick
  leave thay vì tài liệu bảo hiểm bảo vệ thu nhập.

Ví dụ kiểm tra được trực tiếp:

| Câu hỏi | RAG đưa vào context | GraphRAG đưa vào context |
|---|---|---|
| Laptop công ty bị mất thì làm gì đầu tiên? | Có đoạn “Made Tech laptop is lost or stolen” | Chỉ có đoạn “Client laptop is lost or stolen” |
| Có được tự chọn chuyên gia trị liệu không? | Có đoạn “Other options”, cho phép tự chọn và nêu ngân sách | Chỉ có đoạn “Unum Employee Assistance” |

Các ví dụ xác nhận nút thắt ở độ bao phủ/chọn đoạn cuối. Chúng chưa chứng minh
đoạn đúng đã xuất hiện trong mọi candidate ban đầu rồi bị loại ở chính xác bước
nào. Muốn định vị hoàn toàn cần trace nội dung/identity gold trước và sau mỗi tầng.

Không đủ bằng chứng để kết luận chung “trích xuất graph làm mất chính sách”. Mã
hiện tại có cả truy xuất embedding chunk, ngoài entity và fact; chunk tìm được
vẫn phải đi qua hydration fact và các bước lọc/chọn của graph.

## 4. Cách lọc graph có thể hạn chế câu hỏi nhiều nguồn

Trong `_score_and_select`, khi candidate khác tài liệu đứng đầu và kém điểm ngữ
nghĩa quá `ambiguity_margin=0.03`, candidate đó có thể bị bỏ qua. Entity, fact và
chunk cũng được gộp rồi cùng cạnh tranh trong danh sách 20 seed candidate.

Đây là những cơ chế có thể giúp tập trung vào một policy, nhưng có thể hạn chế
việc bao phủ hai nguồn độc lập. Bộ mới có 8 câu hai nguồn: RAG tìm đủ gold 2/8,
graph 0/8. Cần ablation bỏ/đổi giới hạn khác tài liệu để xác định đóng góp nhân quả
của quy tắc này, thay vì suy nguyên nhân chỉ từ tương quan.

Các câu hai nguồn hiện tại phần lớn là kết hợp hai yêu cầu, không tự động chứng
minh cần suy luận multi-hop qua quan hệ graph.

## 5. BFS có ích nhưng có thể làm thay đổi đoạn được ưu tiên

So sánh graph+BFS với graph tắt BFS trên cùng 98 câu supported:

- 9 câu được BFS cứu: trước thiếu gold, sau có gold.
- 3 câu mất gold khi bật BFS: `income_percentage_vi`, `counselling_budget_en`,
  `counselling_budget_vi`.
- Kết quả ròng: 81 lên 87 câu, tăng 6 câu.

Đây là bằng chứng BFS bổ sung được bằng chứng hữu ích, đồng thời có thể thay đổi
thứ hạng và lựa chọn context khi thêm candidate. Không thể bảo đảm mở rộng nhiều
hơn luôn làm recall sau bước lựa chọn tăng ở từng câu.

Graph cũng thắng RAG ở 4 câu: nhà cung cấp hưu trí, xử lý khoản vay xe đạp khi
nghỉ việc, mức đóng hưu trí tối thiểu và lịch trở lại sau thai sản (đều là bản VI).
Riêng câu nhà cung cấp hưu trí, trace cho thấy không hydrate được fact/chunk ở
depth 0 nhưng BFS tìm được bằng chứng. Các đoạn graph chọn có cosine dưới 0.78,
mà truy xuất RAG trực tiếp không nhận vào ở cấu hình hiện tại.

## 6. Benchmark hiện tại đo retrieval, chưa đo toàn bộ production GraphRAG

Runner gọi coordinator với nguyên câu hỏi thành một requirement. Không gọi planner
chia yêu cầu như luồng production. Sau retrieval, graph được chuyển thành văn bản
nguồn để dùng chung prompt sinh câu trả lời; không đưa nguyên triple/path graph
vào prompt đó. Các bước sửa câu trả lời riêng của production cũng được bỏ qua.

Thiết kế này giúp đo đóng góp của retrieval với bước sinh chung, nhưng chưa đủ
để kết luận chất lượng toàn bộ hai ứng dụng. Đặc biệt, câu hai yêu cầu có thể cần
planner để tách truy vấn và phân bổ seed cho từng phần.

Exact evidence hit yêu cầu đúng một tài liệu/trích đoạn gold đã chỉ định. Đoạn
tương đương ở nguồn khác vẫn có thể giúp trả lời đúng nhưng bị tính thiếu gold.
Vì vậy phải chấm độc lập answer correctness và citation support.

## Các thí nghiệm tiếp theo nên làm

1. Hiệu chỉnh từng nhánh trên cùng tập development và cùng ngân sách thử tham số;
   khóa cấu hình trước khi mở tập kiểm định mới.
2. Thêm ablation chọn theo số chunk khác nhau, khử trùng lặp theo chunk trước khi
   hết quota fact; báo cả độ dài và token context thực tế.
3. Đo độ bao phủ gold trước/sau seed, hydration, BFS, ranking và context packing;
   kiểm tra riêng tác động của quy tắc khoảng cách điểm giữa các tài liệu.
4. So sánh pipeline production đầy đủ, có planner và các bước kiểm tra câu trả lời;
   báo thêm số lần gọi LLM, token, latency và tỷ lệ từ chối đúng.
5. Bổ sung câu suy luận quan hệ có gold path và bằng chứng đầy đủ trong corpus;
   để người review chấm mù các câu trả lời và nguồn tương đương.

## Đoạn giải thích có thể trình bày với giảng viên

“Trong thí nghiệm hiện tại, RAG thuần có exact evidence recall cao hơn vì truy xuất
trực tiếp chunk giữ được nhiều đoạn nguồn trong context, trong khi cấu hình graph
chọn nhiều fact cùng thuộc một đoạn và có các bước lọc làm giảm độ bao phủ. Ngưỡng
retrieval cũng ảnh hưởng lớn: RAG tăng từ 81 lên 92 câu sau hiệu chỉnh, còn graph
giữ nguyên 87 câu. Tuy nhiên BFS thực sự có đóng góp, giúp graph tăng từ 81 lên
87 câu và tìm được một số bằng chứng RAG bỏ sót. Kết quả này đánh giá cấu hình
retrieval hiện tại; cần hiệu chỉnh đối xứng, kiểm soát context và đánh giá pipeline
đầy đủ trước khi kết luận về ưu thế kiến trúc.”
