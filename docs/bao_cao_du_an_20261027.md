# Xây dựng chatbot hỗ trợ nhân sự và hành chính dựa trên đồ thị tri thức

**BÁO CÁO ĐỒ ÁN**

Tên hệ thống: HR Graph Assistant  
Mã dự án: hr-onboarding-agent  
Đơn vị đào tạo: [Bổ sung tên trường và khoa]  
Sinh viên thực hiện: [Bổ sung họ tên và mã sinh viên]  
Giảng viên hướng dẫn: [Bổ sung họ tên]  
Ngày lập báo cáo: 27 tháng 10 năm 2026  
Mốc số liệu thực nghiệm: các artifact ngày 26 tháng 10 năm 2026

## Tóm tắt

Đề tài xây dựng chatbot hỗ trợ nhân viên và bộ phận nhân sự, hành chính tra cứu chính sách, phúc lợi, onboarding và quy trình nội bộ. Hệ thống sử dụng Neo4j làm kho tri thức chính, tổ chức tài liệu thành các Document, Chunk, Entity và Fact có bằng chứng nguồn. Câu hỏi được liên kết với alias, lấy ứng viên bằng Cypher và xếp hạng lexical bằng Python. Context được tạo từ các đoạn nguồn trước khi mô hình ngôn ngữ sinh câu trả lời có citation.

Corpus đang hoạt động gồm 173 tài liệu Markdown tiếng Anh của Made Tech Handbook. Chatbot có thể trả lời tiếng Việt, nhưng không vì vậy mà chính sách được chuyển thành chính sách Việt Nam. Bản dữ liệu hiện hành là handbook doanh nghiệp tại Anh và có yếu tố lịch sử; báo cáo không chứng nhận tính cập nhật pháp lý của các nội dung đó. Snapshot graph revision 17 có 1.532 Chunk, 6.736 Entity và 6.931 bản ghi Fact. Các Fact được mô hình hóa thành node để giữ được bằng chứng, điều kiện và liên kết nguồn.

Đánh giá được tách thành kiểm tra cấu trúc graph, benchmark retrieval, nghiệm thu câu trả lời và kiểm thử vận hành. Lượt benchmark code được kiểm tra ngày 26/10 ghi nhận tìm đúng tài liệu ở 97/98 câu có đáp án và tìm đúng fact evidence ở 84/98 câu. Bộ kiểm thử Python ghi nhận 100 test đạt, 46 test bỏ qua; hai kiểm thử frontend đạt. Báo cáo nghiệm thu câu trả lời gần nhất ghi 40/50 PASS và 7/10 PASS ở nhóm ngoài phạm vi hoặc thiếu dữ kiện. Những kết quả này chưa đạt ngưỡng đã đặt là 45/50 và 9/10, đồng thời một số quyết định chấm cần được hiệu chuẩn lại.

Kết quả cho thấy nền tảng graph và luồng truy xuất đã hoạt động, khả năng truy nguyên nguồn khá rõ, nhưng việc bảo toàn điều kiện và kiểm soát câu trả lời qua mọi nhánh hội thoại chưa hoàn chỉnh. Đề tài có thể trình diễn như một nguyên mẫu có giới hạn; chưa đủ căn cứ để tuyên bố đã nghiệm thu đạt hoặc sẵn sàng thay thế bộ phận HR trong quyết định nghiệp vụ. [N1–N7]

## Cách đọc và phạm vi số liệu

Báo cáo mô tả phiên bản dự án đã được kiểm tra, không coi mọi thống kê trong README hoặc báo cáo cũ là trạng thái hiện hành. Số liệu graph lấy theo revision 17; số liệu câu trả lời lấy theo từng run được chỉ rõ. Các cập nhật dialogue resolution mới hơn lượt nghiệm thu 50 câu chỉ có kiểm thử chức năng và smoke test, chưa có lượt nghiệm thu đầy đủ tương ứng. Một tỷ lệ PASS trên tập câu hỏi không được đổi tên thành phần trăm hoàn thành toàn dự án.

Thông tin trường, sinh viên và giảng viên trên bìa là trường cần bổ sung trước khi nộp. Các nhận định về sản phẩm, tài liệu và số liệu được phân biệt với phần đề xuất. Báo cáo không đưa API key, mật khẩu Neo4j, nội dung .env hoặc dữ liệu cá nhân vào phụ lục.

## Danh mục từ viết tắt

| Thuật ngữ | Giải thích trong báo cáo |
|---|---|
| HR | Human Resources, bộ phận nhân sự |
| LLM | Large Language Model, mô hình ngôn ngữ lớn |
| KG | Knowledge Graph, đồ thị tri thức |
| Graph retrieval | Truy xuất thông tin qua dữ liệu và liên kết trong graph |
| RAG | Sinh câu trả lời có bổ sung thông tin từ nguồn truy xuất |
| Evidence | Đoạn văn nguồn dùng làm căn cứ cho một Fact hoặc câu trả lời |
| Provenance | Thông tin truy nguyên về tài liệu, chunk và phiên bản nguồn |
| Citation | Mã tham chiếu như [1], [2] gắn với danh sách nguồn của một lượt trả lời |
| Alias | Tên gọi thay thế hoặc từ đồng nghĩa của thực thể, chủ đề |
| Fallback | Cách xử lý thay thế khi API hoặc câu trả lời không đáp ứng kiểm tra |
| Scope | Phạm vi dữ liệu được quản lý độc lập trong Neo4j |
| Revision | Số phiên bản xuất bản graph |
| Generation | Định danh lần xuất bản, dùng kiểm soát cache và cập nhật đồng thời |
| Holdout | Tập để đánh giá; chỉ có tính độc lập khi chưa dùng để chỉnh hệ thống |

# Chương 1 Tổng quan đề tài

## 1.1 Bối cảnh và bài toán

Nhân viên thường phải tìm câu trả lời từ nhiều tài liệu khác nhau: quy định nghỉ phép, chế độ bảo hiểm, chính sách mua sắm thiết bị, thủ tục báo mất laptop hoặc nội dung chuẩn bị khi bắt đầu công việc. Việc tìm kiếm thủ công dễ dẫn đến bỏ sót điều kiện, đọc nhầm phiên bản hoặc áp dụng một quyền lợi cho sai nhóm nhân viên. Bộ phận HR và hành chính cũng phải giải đáp lặp lại nhiều câu hỏi, dù thông tin đã có trong handbook.

Một chatbot chỉ dựa vào kiến thức có sẵn của mô hình có thể trả lời trôi chảy nhưng không biết chính sách cụ thể của doanh nghiệp. Bài toán vì vậy không chỉ là tạo ra câu văn tự nhiên, mà là trả lời đúng phạm vi, giữ được điều kiện hưởng và chỉ rõ nguồn. Những câu như “Tôi đang thử việc có được vay vé đi lại không?” đòi hỏi phân biệt trạng thái nhân viên, chương trình quyền lợi và điều kiện hoàn thành thử việc.

Đề tài lựa chọn tổ chức nguồn tri thức bằng graph để thể hiện mối liên hệ giữa chính sách, đối tượng áp dụng, giá trị, điều kiện và tài liệu gốc. LLM đảm nhiệm hiểu và diễn đạt ngôn ngữ; Neo4j lưu tri thức có cấu trúc và nguyên văn nguồn để kiểm chứng. Cách phân chia này tạo điều kiện truy nguyên câu trả lời, nhưng không tự loại bỏ mọi sai sót khi trích xuất hoặc sinh văn bản.

## 1.2 Mục tiêu

Mục tiêu tổng quát là xây dựng một nguyên mẫu chatbot hỗ trợ tra cứu HR và hành chính dựa trên graph, có câu trả lời kèm nguồn và cơ chế xử lý khi thiếu bằng chứng. Các mục tiêu cụ thể gồm tổ chức được corpus trong Neo4j; tìm lại thông tin liên quan bằng câu hỏi tiếng Việt hoặc tiếng Anh; giữ số liệu cùng điều kiện; hỗ trợ hội thoại nhiều lượt; và đánh giá riêng retrieval, nội dung trả lời, lỗi API.

Đề tài cũng đặt mục tiêu làm cho việc bảo trì dữ liệu có thể kiểm soát: tài liệu có trạng thái và phiên bản, thao tác xuất bản graph dùng transaction, có backup trước thay đổi lớn và có kết quả kiểm thử có thể lưu lại. Đây là các điều kiện để hệ thống có thể cải tiến mà không làm mất nguồn hoặc âm thầm thay đổi ý nghĩa chính sách.

## 1.3 Đối tượng sử dụng và phạm vi

Nhóm sử dụng nghiệp vụ dự kiến gồm nhân viên mới, nhân viên đang làm việc và bộ phận HR hoặc hành chính. Nhân viên có thể hỏi về onboarding, nghỉ phép, phúc lợi, quy trình nội bộ; người quản trị nguyên mẫu có thể xem thống kê, kiểm tra graph hoặc nạp tài liệu. Các vai trò này là phân loại nhu cầu sử dụng, không phải bằng chứng ứng dụng đã có hệ thống đăng nhập và phân quyền doanh nghiệp hoàn chỉnh.

Hệ thống không thực hiện đăng ký nghỉ phép, giải ngân khoản vay, mua thiết bị, thay đổi hồ sơ hay xác nhận một yêu cầu đã được phê duyệt. Nó hỗ trợ tra cứu và hướng dẫn dựa trên nguồn. Số dư phép cá nhân, bảng lương từng người hoặc dữ liệu nhạy cảm cần hệ thống có xác thực và phân quyền riêng, nằm ngoài phạm vi nguyên mẫu.

Corpus hiện tại là tài liệu doanh nghiệp tại Anh. Việc dùng tiếng Việt là hỗ trợ ngôn ngữ giao tiếp, không phải nội địa hóa quyền lợi hoặc chuyển đổi pháp luật. Các câu hỏi yêu cầu áp dụng luật Việt Nam phải được phân biệt với nội dung handbook; nếu không có nguồn phù hợp, hệ thống cần nêu rõ giới hạn thay vì đưa ra kết luận pháp lý.

## 1.4 Đóng góp và giới hạn nghiên cứu

Đóng góp chính là một pipeline có thể vận hành từ tài liệu tới graph và câu trả lời, đồng thời lưu provenance ở mức Fact và Chunk. Các cơ chế alias, metadata, kiểm tra số liệu và fallback giúp quan sát được vì sao một câu trả lời được tạo ra hoặc bị thay bằng đoạn nguồn. Bộ công cụ benchmark và kiểm thử tách được một phần lỗi hạ tầng khỏi lỗi nội dung.

Giới hạn quan trọng là hệ thống hiện chủ yếu truy xuất graph và xếp hạng lexical, chưa chứng minh khả năng suy luận nghiệp vụ nhiều bước trên toàn bộ các chính sách. Các tập đánh giá đã được dùng trong quá trình phát triển nên không còn là holdout độc lập hoàn toàn. Việc chưa có nhiều người chấm độc lập cũng giới hạn độ chắc chắn của các tỷ lệ chất lượng câu trả lời.

# Chương 2 Cơ sở lý thuyết và lựa chọn tiếp cận

## 2.1 Mô hình ngôn ngữ và thông tin doanh nghiệp

LLM có thể diễn đạt và tổng hợp ngôn ngữ, nhưng không nên được coi là nguồn xác nhận chính sách nội bộ. Thông tin doanh nghiệp có thể thay đổi, khác giữa quốc gia và kèm điều kiện mà một câu trả lời ngắn dễ bỏ qua. Khi dùng LLM trong bài toán HR, cần tách kiến thức tham số của mô hình khỏi bằng chứng được truy xuất cho từng câu hỏi.

Lewis và cộng sự trình bày RAG như một cách kết hợp mô hình sinh với bộ nhớ thông tin ngoài mô hình. Trong đề tài này, nguyên lý bổ sung nguồn cho câu trả lời vẫn được sử dụng, nhưng kho truy xuất đang hoạt động là Neo4j và các đoạn nguồn liên kết với Fact, thay cho một vector index độc lập. Không có phép đo đối chứng trong báo cáo đủ để kết luận cách này luôn tốt hơn mọi hệ RAG khác. [T1]

## 2.2 Đồ thị tri thức và mô hình property graph

Trong mô hình property graph, dữ liệu được biểu diễn bằng node, relationship và các thuộc tính gắn với chúng. Node có thể đại diện một chính sách hoặc vai trò; quan hệ thể hiện sự liên hệ có hướng và có loại xác định. Neo4j hỗ trợ mô hình này cùng ngôn ngữ truy vấn Cypher. [T3]

Tri thức nghiệp vụ không chỉ gồm cặp thực thể. Một quyền lợi có thể bị giới hạn bởi giai đoạn thử việc, cấp bậc hoặc thời gian làm việc. Nếu chỉ giữ “nhân viên được hưởng quyền lợi”, điều kiện có thể bị đánh mất. Do đó dự án giữ thêm đoạn evidence và qualifiers bên cạnh quan hệ, liên kết chúng với chunk và phiên bản nguồn.

Mô hình hóa như vậy giúp truy vết và kiểm tra, nhưng tính hợp lệ về kiểu thực thể không chứng minh được quan hệ là đúng về ngữ nghĩa. Một cạnh có source Role, target Benefit và predicate hợp lệ vẫn có thể đảo ý nghĩa phủ định. Việc đánh giá cần kết hợp guard tự động, mẫu rà nguồn và kiểm tra câu trả lời cuối.

## 2.3 Graph retrieval trong dự án

Truy xuất hiện hành liên kết câu hỏi với alias của thực thể và tài liệu, lấy ứng viên bằng Cypher, sau đó xếp hạng evidence bằng Python. Các liên kết vật lý còn cho phép đi từ Fact tới Chunk và Document để lấy nội dung nguyên văn. Nguyên mẫu không triển khai truy vấn Cypher tùy ý do LLM sinh rồi thực thi trực tiếp.

Thuật ngữ graph retrieval trong báo cáo chỉ cơ chế trên. Nó không đồng nghĩa toàn bộ câu trả lời được suy diễn từ một chuỗi quan hệ nghiệp vụ dài. Ví dụ lấy quan hệ HAS_CONDITION rồi đọc đoạn nguồn để diễn đạt điều kiện là truy xuất có cấu trúc; suy ra tất cả tổ hợp điều kiện giữa nhiều chính sách là một bài toán rộng hơn chưa được kiểm chứng.

Edge và cộng sự mô tả GraphRAG với việc xây entity graph và tổng hợp cộng đồng để xử lý câu hỏi tổng quát trên corpus. Dự án này không triển khai đầy đủ pipeline đó, đặc biệt chưa có community summaries hay cơ chế global answer tương ứng. Nghiên cứu được dùng làm bối cảnh, không dùng tên GraphRAG để gán các tính năng chưa có cho nguyên mẫu. [T2]

## 2.4 Các khái niệm đánh giá

Document Hit@k cho biết trong k kết quả đầu có ít nhất một tài liệu đúng theo gold hay không. Evidence Hit@k dùng điều kiện hỗ trợ của fixture để kiểm tra có fact evidence mục tiêu hay không. Hai chỉ số khác nhau: tìm đúng handbook không bảo đảm lấy đúng đoạn chứa số tiền hoặc điều kiện cần trả lời.

MRR là trung bình nghịch đảo thứ hạng kết quả đầu tiên đúng; câu không có hit đóng góp bằng không. Chỉ số này phản ánh kết quả đúng có được đưa lên vị trí sớm hay không. Tỷ lệ khớp quote trong chunk context là chỉ báo cơ học về sự hiện diện văn bản, không phải chứng minh mọi claim của câu trả lời đều được hỗ trợ.

Độ trễ p50 mô tả trung vị của tập đo, còn p95 là mức mà phần lớn yêu cầu nằm dưới theo cách tính của script. Độ trễ retrieval không được gộp với độ trễ gọi LLM. Tương tự, tỷ lệ HTTP thành công không được gọi là tỷ lệ nội dung chính xác.

# Chương 3 Phân tích yêu cầu

## 3.1 Các nhóm chức năng

| Mã | Chức năng | Trạng thái hoặc giới hạn |
|---|---|---|
| F01 | Đọc và chia đoạn tài liệu | Có loader cho Markdown, TXT, PDF, CSV, XLSX, XLS; corpus hiện hành là Markdown |
| F02 | Trích xuất Fact có bằng chứng | LLM tạo dữ liệu cấu trúc; guard kiểm tra schema, evidence và qualifiers |
| F03 | Lưu và truy vấn tri thức | Neo4j là primary store, có scope và provenance |
| F04 | Trả lời câu hỏi HR | Có graph retrieval, context, LLM và citation |
| F05 | Hỏi lại và hội thoại nhiều lượt | Có lịch sử ngắn và bước hiểu lại; chưa bảo đảm mọi diễn đạt đều đúng |
| F06 | Xử lý thiếu nguồn hoặc lỗi API | Có thông báo giới hạn, retry và provider fallback có điều kiện |
| F07 | Nạp và duyệt tài liệu | Có staging, trạng thái job và bước approval; chưa phải phân quyền doanh nghiệp |
| F08 | Đánh giá và sao lưu | Có benchmark, bộ test, snapshot và hồ sơ triển khai |

## 3.2 Các tình huống sử dụng chính

Tình huống tra cứu chính sách bắt đầu khi nhân viên gửi câu hỏi cụ thể, chẳng hạn điều kiện Season Ticket Loan. Hệ thống xác định chủ đề, tìm bằng chứng, tạo câu trả lời với citation và giữ các điều kiện quan trọng. Nếu nguồn không đủ cho một vế, câu trả lời cần phân biệt phần biết với phần chưa có căn cứ.

Tình huống hỏi mơ hồ xuất hiện khi người dùng hỏi “Tôi được nghỉ bao nhiêu ngày?” hoặc “Tôi có thể vay tiền không?”. Ứng dụng cần xác định thiếu loại nghỉ, loại khoản vay hoặc trạng thái nhân viên. Hỏi lại đúng dữ kiện là kết quả hợp lệ; tự chọn một chính sách chỉ vì trùng từ không phải hành vi mong muốn.

Trong hội thoại nối tiếp, câu “Còn đang thử việc thì sao?” có thể liên quan đến khoản vay vừa được hỏi. Hệ thống cần dùng lịch sử để hiểu tham chiếu, nhưng vẫn tra lại nguồn hiện tại. Citation ở câu trả lời cũ không giữ nguyên ý nghĩa ở câu trả lời mới; một nguồn [1] trong lượt trước có thể là tài liệu khác ở lượt sau.

Tình huống ngoài phạm vi yêu cầu phân biệt thiếu bằng chứng với bằng chứng phủ định. Không tìm thấy trợ cấp nhà ở không đủ để kết luận doanh nghiệp tuyệt đối không có khoản trợ cấp đó. Tương tự, không được dùng chính sách Anh để trả lời chắc chắn một yêu cầu về pháp luật Việt Nam.

## 3.3 Yêu cầu chất lượng

Yêu cầu quan trọng nhất là tính có căn cứ: claim chính sách cần được nguồn hiện tại hỗ trợ, số liệu phải đi cùng đơn vị và điều kiện. Yêu cầu về tính nhất quán gồm quản lý phiên bản nguồn, không đọc nhầm tài liệu chưa duyệt và không làm mất graph đã xuất bản khi trích xuất thất bại.

Yêu cầu vận hành gồm phản hồi lỗi có kiểm soát, giới hạn retry và lưu dấu vết đủ để phân biệt model, retrieval và API. Yêu cầu hội thoại gồm cách diễn đạt thân thiện, không lặp thông báo thiếu nguồn cho lời chào hoặc phản ứng giao tiếp, đồng thời không bỏ kiểm tra nguồn chỉ để câu trả lời trôi chảy hơn.

Các yêu cầu bảo mật ở nguyên mẫu gồm giữ secrets ngoài báo cáo, không cho lịch sử client gửi role system, giới hạn kích thước tin nhắn và sử dụng truy vấn có tham số. Đăng nhập, phân quyền theo tài liệu, lưu vết truy cập và kiểm soát PII ở mức doanh nghiệp vẫn cần thiết nếu triển khai ngoài phạm vi local.

## 3.4 Tiêu chí nghiệm thu được lựa chọn

Bộ nghiệm thu đã chốt 50 câu, yêu cầu tối thiểu 45 câu PASS; nhóm ngoài phạm vi và thiếu dữ kiện cần tối thiểu 9/10 PASS; không có lỗi nghiêm trọng chưa xử lý trong tập đo. PARTIAL không được cộng vào PASS. Lỗi API chưa thu được đáp án phải được báo riêng, không âm thầm loại khỏi mẫu số.

Đây là tiêu chí của đợt nghiệm thu dự án, không phải một tiêu chuẩn chung bắt buộc cho mọi chatbot. Nếu rubric được hiệu chỉnh sau human review, cần tạo phiên bản mới, giữ nguyên kết quả lịch sử và chấm nhất quán các run đem so sánh. Không được hạ yêu cầu sau khi xem output để đạt ngưỡng mong muốn. [N4]

# Chương 4 Thiết kế hệ thống

## 4.1 Kiến trúc tổng thể

![Kiến trúc hệ thống](assets/architecture.png)

Hình 1 Kiến trúc xử lý tài liệu và câu hỏi

Giao diện web viết bằng HTML, CSS và JavaScript gửi yêu cầu tới FastAPI. Backend tách logic nạp tài liệu, quản lý Neo4j, tìm kiếm, xây context, giao tiếp LLM và kiểm tra câu trả lời thành các module. Neo4j lưu cả tri thức và văn bản chunk; không có cơ chế chuyển sang SQLite để trả lời khi Neo4j lỗi.

Luồng dữ liệu và luồng chat có vòng đời khác nhau. Nạp tài liệu có thể cần gọi model để trích xuất, sau đó xuất bản graph bằng transaction. Chat chủ yếu đọc graph, có thể gọi model hiểu lại câu hỏi khi cần, rồi gọi model tạo câu trả lời. Thay đổi cách hội thoại hoặc xếp hạng không mặc định yêu cầu reindex toàn corpus.

## 4.2 Mô hình lưu trữ graph

![Mô hình provenance](assets/graph_model.png)

Hình 2 Liên kết nguồn và biểu diễn Fact thành node

| Nhãn node | Vai trò | Thuộc tính tiêu biểu |
|---|---|---|
| Document | Định danh tài liệu và phiên bản nguồn | source, document_id, version, status, organization, country |
| Chunk | Đoạn văn có nội dung nguyên văn | chunk_id, chunk_index, content, citation, version |
| Entity | Thực thể nghiệp vụ dùng chung | entity_id, name, kind, aliases, metadata_json |
| Fact | Bản ghi quan hệ kèm bằng chứng | fact_id, relation, evidence, qualifiers, review_status |
| GraphState | Trạng thái xuất bản của scope | scope, revision, generation, ready, next_fact_id |

Liên kết Document–CONTAINS–Chunk–SUPPORTS–Fact giữ đường đi từ nhận định về nguồn gốc. Hai liên kết Entity–SUBJECT_OF–Fact–OBJECT–Entity xác định subject và object của một Fact. Quan hệ nghiệp vụ như HAS_CONDITION được lưu trong thuộc tính relation của Fact, thay vì bắt buộc là một relationship Neo4j trực tiếp giữa hai Entity.

Cách biểu diễn Fact thành node giúp gắn nhiều thuộc tính và provenance vào từng nhận định. Nó cũng làm tăng số node và số bước truy vấn so với mô hình chỉ có cạnh trực tiếp. Vì vậy, 6.931 Fact trong báo cáo là số nhận định nghiệp vụ được lưu, không phải khẳng định graph chỉ có 6.931 relationship vật lý.

Ví dụ một Fact về Season Ticket Loan biểu diễn điều kiện hoàn thành thử việc, kèm evidence “On completion of the probation period, we offer a season ticket loan”. Văn bản này phải đi cùng claim về quyền hưởng; một cạnh APPLIES_TO riêng lẻ không nên được diễn giải là nhân viên đang thử việc cũng được vay.

## 4.3 Ontology và metadata

Schema khai báo 16 nhóm thực thể, gồm Organization, Department, Role, Policy, Procedure, Benefit, Equipment, System, Value, Location, Skill, Metric, Grade, Activity, Rule và Information. Tập quan hệ có kiểm soát bao gồm các nhóm áp dụng và eligibility, điều kiện và giới hạn, quy trình, quản lý, công cụ và trách nhiệm. Danh sách đầy đủ được giữ trong graph_schema.py và phần phụ lục kỹ thuật. [N1]

Metadata Document, Chunk và Fact giữ approval, version và thông tin nguồn; Entity ưu tiên tên chuẩn, alias và metadata nội tại. Điều này tránh gán một điều kiện của một văn bản cụ thể thành thuộc tính toàn cục của thực thể dùng chung. Country, organization và language giúp tách phạm vi doanh nghiệp, quốc gia và ngôn ngữ khỏi ngôn ngữ câu hỏi.

Cần phân biệt status của nguồn với review_status của nhận định. Một tài liệu được duyệt để dùng không có nghĩa mọi triple trích xuất từ tài liệu đều được human review. Các nhãn type_checked hoặc approved lịch sử không thay thế đối chiếu ngữ nghĩa. Evidence và context vẫn là căn cứ quan trọng khi một quan hệ còn chưa được xác nhận.

## 4.4 Định danh và quản lý phiên bản

ID ổn định được tạo từ hash của các thành phần định danh. Entity thông thường được chuẩn hóa theo kiểu và tên; Value cần scope theo chunk để hạn chế đồng nhất các giá trị có cùng cách viết nhưng khác ý nghĩa. Fact còn gắn với chunk, endpoints, predicate, evidence và qualifiers để nhận diện nội dung cụ thể.

GraphState cung cấp revision và generation cho mỗi scope. Khi dữ liệu được xuất bản, generation thay đổi để cache alias được làm mới. Cập nhật chuẩn kiểm tra generation đã dùng khi chuẩn bị dữ liệu, giúp từ chối writer đang làm việc trên trạng thái cũ. Tuy nhiên, fingerprint dựa trên GraphState không tự phát hiện mọi sửa đổi Cypher thủ công nếu thao tác đó không tăng revision; cần checksum nội dung khi đối chiếu backup hoặc điều tra thay đổi ngoài quy trình.

## 4.5 Thiết kế hội thoại và truy xuất

Lời chào, cảm ơn hoặc giới thiệu khả năng đi qua nhánh hội thoại. Câu hỏi chính sách đi qua truy xuất graph. Khi tham chiếu chưa rõ hoặc không tìm được context trong phạm vi được hỗ trợ, dialogue resolution có thể dùng LLM để viết lại truy vấn độc lập hoặc hỏi lại dữ kiện. Query được dùng như chuỗi tìm kiếm, không được thực thi như Cypher tùy ý.

Frontend giữ transcript ngắn trong sessionStorage của tab và gửi tối đa tám tin nhắn user/assistant gần nhất. Mỗi tin lịch sử bị giới hạn độ dài; server không nhận role system từ client. History giúp hiểu “khoản đó” hoặc “đang thử việc”, nhưng không được coi là chứng cứ xác nhận một con số cũ.

Phiên bản hiện tại còn một giới hạn: nhánh trả reply của planner chỉ kiểm tra định dạng và một số ký tự, chưa bảo đảm reply không chứa policy claim bằng chữ. Đây là khoảng trống đã tái hiện trong review và được giữ trong phần hạn chế, không được mô tả như cơ chế an toàn đã hoàn thiện.

# Chương 5 Cài đặt và vận hành

## 5.1 Công nghệ và cấu trúc mã nguồn

| Thành phần | Công nghệ hoặc module |
|---|---|
| API | FastAPI 0.115.13, Uvicorn 0.34.3, Pydantic 2.11.7 |
| Graph database | Neo4j 5 Community, Python driver 5.27.0 |
| Giao tiếp model | OpenAI Python SDK 1.90.0 dùng giao diện tương thích |
| Đọc tài liệu | pypdf, openpyxl, xlrd và loader Markdown/TXT/CSV |
| Giao diện | HTML, CSS, JavaScript thuần |
| Đóng gói | Dockerfile và Docker Compose |
| Kiểm thử | unittest của Python và Node test runner cho frontend |

Các phiên bản trên lấy từ requirements.txt hoặc cấu hình của dự án, không phải đề xuất phiên bản mới nhất. Tên model theo snapshot cấu hình là gemini-3.5-flash-lite; dự phòng openai/gpt-oss-120b qua provider dự phòng. Đây là tên được runtime báo, không phải một nghiên cứu đối chứng giữa các model. [N1–N2]

| Đường dẫn | Trách nhiệm chính |
|---|---|
| app/main.py | Khai báo API, schema request, lỗi và static files |
| app/rag/loaders.py | Đọc tài liệu và metadata |
| app/rag/retrievers.py | Trích xuất fact, kiểm tra evidence, gọi GraphSearch |
| app/rag/neo4j_store.py | Schema, transaction, đọc ghi và trạng thái graph |
| app/rag/graph_search.py | Alias linking, Cypher candidates, lexical ranking |
| app/rag/evidence_selection.py | Chọn đoạn, gom chunk và bổ sung context liền kề |
| app/rag/answer_checks.py | Kiểm tra citation, số liệu, đơn vị và fallback |
| app/rag/conversation.py | Lịch sử ngắn, social intent, query resolution |
| app/rag/llm_gateway.py | Timeout, retry, provider failover và metrics |
| scripts và tests | Bảo trì, backup, benchmark, collection và kiểm thử |

## 5.2 Luồng nạp tài liệu

Loader đọc nội dung và metadata, chia tài liệu thành các chunk có citation. Mỗi chunk được đưa vào bước trích xuất Fact. Đầu ra của model phải đáp ứng schema định trước; evidence phải có trong văn bản, qualifiers phải có cơ sở và các kiểu thực thể hoặc predicate cần hợp lệ với ontology guard. Một kết quả guard hợp lệ vẫn không đồng nghĩa Fact đã được chuyên gia xác nhận.

Cache trích xuất dùng khóa phụ thuộc nội dung, metadata, schema, prompt và cấu hình model để giảm gọi lại không cần thiết. Luồng ingest kiểm tra thay đổi nguồn và chuẩn bị batch trước mutation. Việc xuất bản dùng transaction để không tạo graph nửa chừng khi một bước lỗi; source bị thay thế, entity dùng chung và phiên bản phải được xử lý theo quy ước store.

Upload được staging thành gói chờ duyệt, có preview và trạng thái job. Khi duyệt, hệ thống xác minh nội dung và trích xuất trước khi publish. Việc ghi tên người duyệt vào metadata chỉ là thông tin khai báo của operator trong nguyên mẫu, chưa phải chứng minh danh tính hay phân quyền có thể kiểm toán ở môi trường doanh nghiệp.

## 5.3 Truy xuất và tạo context

GraphSearch chuẩn hóa câu hỏi, nhận diện concept và alias, lấy candidate bằng Cypher rồi xếp hạng dựa trên evidence và context. Candidate phải thuộc scope đang dùng, trạng thái và phiên bản phù hợp; các Fact quarantined bị loại khỏi luồng sử dụng. Cache catalog theo generation giảm đọc lặp nhưng cần writer tuân thủ quy trình cập nhật trạng thái.

Context builder gom những hit cùng tài liệu, version và chunk để tránh lặp nguyên văn nhiều lần. Các ID citation gốc được giữ để model và sources không lệch nhau. Bộ chọn đoạn ưu tiên thông tin bổ sung các facet được hỏi, chẳng hạn salary, bonus và pension, thay vì chọn nhiều đoạn đều chỉ nói về salary.

Để bổ sung phần điều kiện nằm ngay cạnh chunk đã tìm, hệ thống có thể đọc tối đa sáu chunk liền kề trong tài liệu và phiên bản đã duyệt. Đó là mở rộng context có giới hạn từ Neo4j, không phải đọc tùy ý mọi file hoặc tự tạo Fact mới. Các kiểm tra về trạng thái, ngày hiệu lực và quarantine vẫn áp dụng.

Fallback dùng tối đa tám đoạn và ngân sách 7.000 ký tự; context dùng ngân sách 20.000 ký tự ở phiên bản được mô tả. Các đoạn được giữ nguyên thay vì cắt ngang một điều kiện để vừa budget. Khi một chunk quá dài bị bỏ, trace cần ghi rõ. Các giới hạn này kiểm soát kích thước, không chứng minh tất cả ý cần thiết luôn nằm trong context.

## 5.4 Sinh câu trả lời và hai loại fallback

Cần phân biệt provider fallback với evidence fallback. Provider fallback chuyển lời gọi từ API chính sang API dự phòng khi gặp các lỗi được hỗ trợ. Evidence fallback thay một câu trả lời không vượt kiểm tra bằng trích đoạn nguồn hoặc thông báo chưa đủ căn cứ. Hai cơ chế giải quyết hai loại lỗi khác nhau và phải được thống kê riêng.

Sau khi model sinh văn bản, answer_checks kiểm tra ID citation, số liệu, một số đơn vị và tiền tệ; kiểm tra riêng còn ngăn tự cộng các mức quyền lợi chưa được nguồn cho phép. Nếu bị chặn, bộ chọn evidence tạo excerpt có nguồn, không mặc định excerpt là đáp án ngữ nghĩa đạt. Một quote đúng nhưng nói về quy trình thử việc không trả lời được câu hỏi về xe công ty.

Answer trace lưu output trước gate, lý do gate và các đoạn được chọn cho fallback để hỗ trợ chẩn đoán. Thông tin này là dữ liệu kỹ thuật có thể chứa câu chưa xác minh, không nên hiển thị như câu trả lời được tin cậy hoặc lưu tràn lan ở client. Frontend chỉ lưu transcript hiển thị và thông tin nguồn cần thiết, không lưu raw debug trace vào sessionStorage.

## 5.5 Lỗi và độ sẵn sàng

LLM gateway có retry giới hạn, timeout, cooldown cho provider đang lỗi và metrics về số lần gọi. Từng lần gọi gateway có ngân sách cho provider chính và dự phòng. Một lượt chat có thể gọi gateway nhiều hơn một lần do query resolution, nên không thể mặc định tổng thời gian chat luôn bằng một ngân sách lời gọi đơn.

Khi Neo4j không khả dụng, ứng dụng báo lỗi thay vì chuyển sang SQLite. Health phản ánh kết nối và trạng thái runtime; nó không xác nhận model đang trả lời đúng. Các mã lỗi API, request ID và lỗi provider giúp tách sự cố hạ tầng khỏi thiếu nguồn hoặc lỗi model.

Docker Compose có service hr-agent và neo4j; cổng ứng dụng local là 8060, Neo4j Browser là 7475 và Bolt từ host là 7688. Trong mạng container, ứng dụng kết nối service neo4j qua cổng nội bộ 7687. Báo cáo chỉ mô tả cấu hình local hiện có, không công bố đây là thiết kế production có xác thực đầy đủ.

# Chương 6 Dữ liệu và phương pháp đánh giá

## 6.1 Corpus và snapshot

| Thành phần | Số lượng tại revision 17 | Cách hiểu |
|---|---:|---|
| Document | 173 | Tài liệu tiếng Anh đang được lập chỉ mục |
| Chunk | 1.532 | Đoạn nguồn lưu nguyên văn trong Neo4j |
| Entity | 6.736 | Thực thể theo kiểu và định danh của store |
| Fact | 6.931 | Bản ghi quan hệ được reify, gồm các trạng thái review khác nhau |
| GraphState | 1 | Trạng thái scope chính |
| Tổng node | 15.373 | Tổng năm nhóm trên |

Corpus gồm các nhóm benefits, guides, company và roles. Các chủ đề có nghỉ phép, hưu trí, bảo hiểm, làm việc linh hoạt, chi phí công tác, thiết bị, tuyển dụng, bảo mật và onboarding. Nhóm hành chính được hỗ trợ qua các tài liệu liên quan văn phòng, thiết bị, chi phí và quy trình; dữ liệu không bao phủ toàn bộ nghiệp vụ hành chính của một doanh nghiệp Việt Nam.

Hồ sơ backup so sánh 183 file nguồn gốc; đó không đồng nghĩa có 183 tài liệu Markdown được index. File metadata phát sinh cũng không phải tài liệu nghiệp vụ mới. Khi trình bày quy mô corpus, báo cáo dùng số Document trong graph và nói rõ các loại file ở mức thư mục. [N2, N3]

Gói sửa gần nhất áp dụng 33 quarantine, năm replace và một split, giữ revision tăng từ 16 lên 17. Các thay đổi đã được thử trong scope riêng trước khi đưa vào graph chính. Việc cách ly một Fact không đồng nghĩa xóa tài liệu nguồn; nguồn có thể vẫn được dùng để đọc đúng ý nghĩa mà triple cũ biểu diễn sai. [N2]

## 6.2 Thiết kế đánh giá nhiều tầng

Tầng cấu trúc kiểm tra Fact có subject, object và Chunk hỗ trợ, đồng thời tìm liên kết xuyên scope. Tầng retrieval đo tìm đúng tài liệu, đúng fact evidence, thứ hạng và sự hiện diện quote trong context. Tầng câu trả lời đối chiếu output cuối với rubric, không chỉ đo câu trả lời model trước khi bị fallback thay thế.

Tầng vận hành ghi HTTP failures, retry, failover và thời gian phản hồi. Tầng hội thoại kiểm tra gửi lịch sử, giữ transcript sau reload, hỏi nối tiếp và xử lý phản ứng giao tiếp. Một tầng đạt không được dùng để kết luận các tầng khác đã đạt: test UI history đạt không chứng minh bot hiểu mọi cách diễn đạt tự nhiên.

## 6.3 Benchmark retrieval

| Bộ fixture | Tổng câu | Có đáp án | Ngoài phạm vi |
|---|---:|---:|---:|
| regression | 30 | 26 | 4 |
| holdout | 30 | 24 | 6 |
| tuned_new_holdout | 10 | 10 | 0 |
| extended | 43 | 38 | 5 |
| Tổng | 113 | 98 | 15 |

Các chỉ số Hit@15 cho câu supported lấy mẫu số 98 hoặc số supported tương ứng từng bộ, không lấy 113 cho cùng một phép đo. Các câu unsupported được phân tích riêng; có hit hoặc điểm thấp ở retrieval chưa đủ để kết luận bot đã từ chối đúng ở câu trả lời cuối. [N3]

Tên holdout là tên fixture; một số fixture đã được dùng để phát triển alias hoặc điều chỉnh ranking. Vì vậy báo cáo không coi tên file là bằng chứng độc lập thống kê. Muốn đo khả năng tổng quát cần một tập mới được chốt trước khi xem output hoặc đánh giá từ người sử dụng chưa tham gia viết code.

## 6.4 Bộ nghiệm thu 50 câu

Bộ nghiệm thu gồm 30 câu một chủ đề, 10 câu nhiều ý, năm câu ngoài phạm vi và năm câu thiếu dữ kiện; phân bố ngôn ngữ là 35 câu tiếng Việt và 15 câu tiếng Anh. Gold nêu expected behavior, required_points, điều kiện, số liệu và tài liệu chứng minh. Questions và gold được hash trước collection để không đổi tiêu chí sau khi xem kết quả.

PASS yêu cầu đáp ứng tiêu chí đã chốt; PARTIAL chỉ đúng một phần hoặc thiếu nội dung/citation; FAIL là không đáp ứng trọng tâm hoặc sai; BLOCKED_API và PENDING không được giả thành điểm đúng. Nhận xét cần chỉ rõ ý thiếu hoặc claim sai, không tự động cho đạt vì có citation hay tên tài liệu đúng.

Người chấm hiện là AI agent đối chiếu trực tiếp, chưa phải hội đồng chuyên gia HR độc lập. Human review cần thiết ở các case có tranh luận giữa câu hỏi thực tế và required_points rộng hơn câu hỏi. Nếu hai reviewer không dùng cùng cách hiểu rubric, thay đổi số PASS không thể được diễn giải ngay thành tác động của một bản sửa code.

# Chương 7 Kết quả thực nghiệm và thảo luận

## 7.1 Tính toàn vẹn cấu trúc

Các truy vấn review không phát hiện Fact thiếu subject, thiếu object hoặc thiếu Chunk hỗ trợ; số liên kết nối sang scope khác trong phép kiểm tra là không. Graph giữ revision 17 và fingerprint đã lưu sau khi chạy benchmark chỉ đọc. Kết quả này hỗ trợ nhận định cấu trúc và provenance đang nhất quán trong các kiểm tra đã thực hiện.

Tuy nhiên, các phép đếm này không đánh giá ý nghĩa của predicate, không chứng minh mọi điều kiện được biểu diễn đầy đủ và không thay thế rà mẫu nội dung. Một graph không có node mồ côi vẫn có thể chứa quan hệ đảo phủ định. Trạng thái ready cũng không phải chứng nhận chất lượng nội dung. [N3]

## 7.2 Kết quả retrieval của lượt review mới nhất

| Bộ dữ liệu | Doc Hit@15 | Evidence Hit@15 | Quote trong context |
|---|---:|---:|---:|
| regression | 26/26 | 22/26 | 26/26 |
| holdout | 24/24 | 22/24 | 24/24 |
| tuned_new_holdout | 10/10 | 9/10 | 10/10 |
| extended | 37/38 | 31/38 | 36/38 |
| Tổng | 97/98 | 84/98 | 96/98 |

Tỷ lệ tương ứng là 98,98% tìm đúng tài liệu, 85,71% tìm đúng fact evidence và 97,96% có gold quote trong context. Chênh lệch giữa tài liệu và evidence cho thấy một phần thông tin được lưu trong đúng tài liệu nhưng không nằm ở Fact được ưu tiên. Khả năng sử dụng context là cần thiết, nhưng chỉ số khớp quote không tự chứng minh câu trả lời giữ đủ điều kiện.

Đây là phép đo GraphSearch, không gọi model và chưa đánh giá riêng mọi thay đổi context builder hoặc dialogue resolution. Không so sánh nhân quả trực tiếp với các tỷ lệ 89/98 của run trước nếu chưa kiểm soát code, cấu hình và cách tính. Báo cáo giữ cả mốc số liệu thay vì chọn run có điểm cao nhất. [N3]

## 7.3 Kết quả nghiệm thu câu trả lời

| Chỉ số | Yêu cầu đã chốt | Kết quả báo cáo gần nhất |
|---|---:|---:|
| Tổng câu thu được | 50 | 50 |
| PASS | Ít nhất 45 | 40 |
| PARTIAL | Không cộng vào PASS | 10 |
| Nhóm đặc biệt PASS | Ít nhất 9/10 | 7/10 |
| HTTP attempts thất bại | Báo riêng | 0/50 |
| Lỗi nghiêm trọng được ghi nhận trong run | 0 | 0 theo reviewer của run |
| Kết luận theo ngưỡng | Đủ cả các điều kiện | Chưa đạt |

Con số 40/50 là nhãn trong báo cáo nghiệm thu, chưa phải điểm được human review xác nhận. Review sau đó phát hiện case xe công ty chỉ quote quy trình thử việc nhưng được chấm PARTIAL; một số câu thiếu citation được nâng PASS dù output không thay đổi tương ứng. Do đó có thể dùng bảng để mô tả kết quả run, nhưng không nên gọi 80% là accuracy toàn hệ thống đã được chứng nhận. [N4, N5]

Provider metrics cần phân biệt request ứng dụng và lời gọi model. Run có 50 HTTP request nhưng chỉ báo 43 gateway attempts; bảy câu được xử lý bằng routing hoặc thông báo giới hạn. Việc một bảng provider gán Gemini cho cả 50 câu không chứng minh 50 câu đều gọi model. Báo cáo này dùng số request như đo hạ tầng, không chuyển thành số câu model thực sự đã sinh. [N4]

## 7.4 Các cải thiện đã quan sát

| Tình huống | Quan sát sau sửa context và fallback |
|---|---|
| Railcard trong notice period | Có câu trả lời trực tiếp về điều kiện không được claim trong notice period |
| Work Ready có danh mục được và không được mua | Context bổ sung được chunk liền kề có danh sách bị cấm |
| Flexible Working ảnh hưởng pension | Excerpt đã giữ phần pension cùng salary/bonus thay vì chỉ có giảm 20% lương |
| Housing allowance hoặc tài trợ học phí không có nguồn | Tránh trích referral/anti-bribery như thể đó là câu trả lời |
| Lời chào và khả năng hỗ trợ | Không bắt buộc graph evidence cho một lời chào |
| Hội thoại nối tiếp | Có history ngắn và bước resolution; smoke test cho thấy một số lượt hiểu lại thành công |

Những cải thiện này là quan sát trong các case đã lưu, không chứng minh lỗi đã bị loại bỏ hoàn toàn ở mọi biến thể. Riêng smoke test hội thoại mới hơn run 50 câu phải được đánh dấu là kiểm tra chức năng, không dùng để nâng điểm nghiệm thu cũ. [N5–N7]

## 7.5 Kiểm thử tự động

Bộ Python mới nhất trong hồ sơ readiness ghi tổng 146 test: 100 đạt, 46 skipped, không có failure. Hai test Node kiểm tra transcript/history sống qua reload và reset khi bắt đầu cuộc trò chuyện mới đều đạt. Các test tích hợp Neo4j có điều kiện kích hoạt riêng; việc chúng bị bỏ qua trong suite mặc định phải được công bố, không tính là đã thực thi đạt.

Unit test có giá trị tái hiện các lỗi đã biết như sai citation, sai số liệu hoặc mất lịch sử. Tuy nhiên, nhiều test dùng model mock nên không đo chất lượng sinh văn bản thực tế. Các câu kiểm tra cũng không đại diện đầy đủ mọi diễn đạt, nên tỷ lệ test đạt không phải tỷ lệ câu hỏi người dùng sẽ được trả lời đúng. [N3]

## 7.6 Những lỗi còn được xác minh

Thứ nhất, planner có thể trả một reply chứa claim chính sách bằng chữ qua action clarify mà không có sources. Probe mock câu “Nhân viên chưa qua thử việc vẫn được vay. Bạn muốn đăng ký không?” được service trả nguyên văn mà không search graph. Đây là lỗ hổng ràng buộc luồng trả lời; không phải khẳng định live model đã thực sự sinh hallucination đó trong run nghiệm thu.

Thứ hai, gate tiền tệ nhận VND nhưng chưa nhận đủ cách viết tự nhiên như “đồng”. Với nguồn £250, câu “250 VND” bị chặn trong khi “250 đồng” có thể không bị báo lỗi. Đối với chatbot phúc lợi, cùng số 250 nhưng đổi đơn vị là sai nội dung vật chất. Chuẩn hóa số tiền cần xét cặp giá trị và currency, không chỉ kiểm tra con số xuất hiện ở đâu đó trong context.

Thứ ba, một số câu clarification dùng template có số tiền hardcode và trả sources rỗng. Điều này vừa gây thiếu citation, vừa làm dữ liệu trong code có thể khác graph nếu chính sách thay đổi. Hướng phù hợp là chỉ hỏi mục đích khi chưa biết chương trình; nếu đưa hạn mức thì phải lấy từ nguồn đã duyệt. [N3]

## 7.7 Khả năng ứng dụng và rủi ro

Nguyên mẫu phù hợp để trình diễn cách tổ chức tri thức, kiểm tra nguồn và trả lời các nhóm câu hỏi trong corpus. Nó chưa nên là căn cứ duy nhất cho quyết định cấp quyền lợi, phê duyệt tài chính hoặc diễn giải luật. Với tình huống ảnh hưởng trực tiếp đến nhân viên, câu trả lời cần dẫn nguồn và cho phép kiểm tra lại với bộ phận có thẩm quyền.

Các rủi ro đánh giá gồm tập câu hỏi đã dùng phát triển, thiếu nhiều reviewer độc lập, rubric có ý ngoài câu hỏi và code hội thoại thay đổi sau run nghiệm thu. Các rủi ro vận hành gồm thiếu xác thực doanh nghiệp, dữ liệu nhạy cảm có thể xuất hiện trong trace, API bên ngoài có quota và lịch sử tab không phải kho hội thoại lâu dài. Những giới hạn này cần được công bố thay vì che bằng một điểm tổng ước lượng.

# Chương 8 Kết luận và hướng phát triển

## 8.1 Kết luận

Đề tài đã xây dựng được HR Graph Assistant với Neo4j làm kho tri thức chính, pipeline nạp tài liệu, quản lý nguồn và luồng trả lời có citation. Dữ liệu hiện hành có quy mô 173 Document và 6.931 Fact; cơ chế provenance cho phép lần từ câu trả lời tới chunk và tài liệu gốc. Giao diện có hội thoại ngắn nhiều lượt, provider gateway chịu lỗi và các công cụ đánh giá được tách theo tầng.

Kết quả retrieval cho thấy khả năng định vị đúng tài liệu cao hơn khả năng lấy chính xác fact mục tiêu. Các sửa context giúp khôi phục những phần điều kiện hoặc danh sách trước đây bị bỏ sót, nhưng chưa giải quyết mọi vấn đề kiểm chứng ngữ nghĩa. Theo tiêu chí đã đặt, đợt nghiệm thu câu trả lời vẫn chưa đạt và còn nhãn cần human review. Vì vậy kết luận phù hợp là nguyên mẫu đã hoạt động và có giá trị trình diễn, chưa phải hệ thống HR được chứng nhận đúng hoặc sản phẩm production hoàn chỉnh.

## 8.2 Ưu tiên hoàn thiện có giới hạn

Ưu tiên đầu tiên là giữ ranh giới giữa planner và đáp án nghiệp vụ. Planner chỉ nên xác định intent, truy vấn và dữ kiện thiếu; claim chính sách không được đi thẳng ra ngoài chỉ vì được gắn action clarify. Ưu tiên tiếp theo là chuẩn hóa tiền tệ tiếng Việt và đảm bảo các clarification có số tiền lấy từ graph với citation.

Về đánh giá, cần human review các case tranh luận, tách đáp ứng câu hỏi khỏi required_points rộng hơn, rồi cố định một phiên bản rubric. Một tập câu mới chưa dùng chỉnh code sẽ giúp đo tổng quát tốt hơn. Kết quả cần công bố cả phần chưa thu được do API, không chỉ các câu có đáp án hoàn tất.

Các hướng phát triển sau phạm vi nghiệm thu gồm phân quyền tài liệu, lưu hội thoại theo người dùng có xác thực, đánh giá semantic precision bằng mẫu phân tầng, biểu diễn điều kiện/phủ định chặt hơn và kiểm chứng suy luận nhiều bước. Không cần coi việc đọc và duyệt thủ công mọi Fact là điều kiện mặc định để kết thúc đồ án; cần ưu tiên nhóm rủi ro cao và có tiêu chí dừng rõ ràng.

# Phụ lục A Hướng dẫn chạy và kiểm tra

## A.1 Chuẩn bị môi trường

Máy chạy cần Docker và Docker Compose; cấu hình biến môi trường theo .env.example với Neo4j và provider LLM phù hợp. Secrets được nhập cục bộ, không sao chép vào báo cáo hoặc commit. Cần dùng đúng phiên bản phụ thuộc của dự án khi tái hiện test; không giả định môi trường global đã có đủ thư viện.

Nếu graph hiện có đã sẵn sàng, có thể khởi động các service theo cấu hình. Khởi tạo graph mới là thao tác riêng có thể gọi model và ghi dữ liệu; không chạy reindex trên graph đang dùng chỉ để thử giao diện.

```sh
docker compose up -d --build
docker compose ps
```

Ứng dụng local: http://127.0.0.1:8060. Neo4j Browser: http://127.0.0.1:7475. Cổng Bolt từ host: 7688. Không đưa mật khẩu vào ví dụ lệnh hoặc ảnh trình chiếu.

## A.2 API tiêu biểu

| Endpoint | Công dụng | Tác động |
|---|---|---|
| GET /api/health | Trạng thái runtime, graph scope/revision | Đọc |
| GET /api/stats | Thống kê graph | Đọc |
| GET /api/graph/search | Thử retrieval không gọi model | Đọc |
| GET /api/graph/nodes | Xem và lọc entity | Đọc |
| POST /api/chat | Hội thoại và trả lời | Đọc graph, có thể gọi LLM |
| POST /api/ingest | Nạp/cập nhật corpus | Có thể ghi graph và gọi LLM |
| POST /api/upload | Staging tài liệu | Ghi gói chờ xử lý |
| GET /api/jobs/{id} | Theo dõi job | Đọc |
| POST /api/jobs/{id}/approve | Phê duyệt gói upload | Có thể gọi model và ghi graph |

Ví dụ payload chat chỉ có một lượt vẫn được hỗ trợ. Khi có history, mỗi phần tử chỉ có role user hoặc assistant; server giới hạn tối đa tám tin nhắn lịch sử.

```json
{
  "message": "Còn đang thử việc thì sao?",
  "history": [
    {"role": "user", "content": "Điều kiện Season Ticket Loan là gì?"},
    {"role": "assistant", "content": "Tôi vừa giải thích chương trình này bằng nguồn của lượt trước."}
  ]
}
```

Payload chỉ minh họa giao thức, không phải một câu trả lời chính sách có thể dùng làm gold. History chỉ giữ ngữ cảnh; nguồn phải được truy xuất lại ở lượt hiện tại.

## A.3 Lệnh kiểm thử

```sh
python -m unittest discover -s tests -q
node --test tests/test_chat_frontend.cjs
```

Các test Neo4j thực cần RUN_NEO4J_TESTS=1 và graph test scope riêng. Trước khi bật, cần đọc test hiện tại để xác nhận chúng không sử dụng scope chính như dữ liệu ghi. Những phép kiểm tra assumptions về snapshot cụ thể có thể cần hiệu chỉnh khi graph đổi phiên bản; không sửa expected chỉ để cho test qua mà không kiểm tra nguyên nhân.

## A.4 Sao lưu và thay đổi graph

Trước khi áp dụng một patch nghiệp vụ, cần tạo backup nhất quán gồm node, thuộc tính, quan hệ và GraphState. Kiểm tra hash record và snapshot trước ghi, từ chối mismatch, thử trong scope riêng và lưu diff sau commit. Một file backup đọc được chưa chứng minh chắc chắn khôi phục thành công; cần có quy trình restore đã kiểm tra khi chuẩn bị môi trường triển khai thực.

Không dùng lệnh xóa toàn graph để xử lý lỗi chatbot hoặc cập nhật lời chào. Đổi prompt, routing hoặc context thường chỉ cần thay code và triển khai service ứng dụng. Việc ghi graph phải giữ contract revision/generation để tránh cache cũ.

# Phụ lục B Kịch bản trình diễn

## B.1 Kịch bản khoảng mười phút

| Bước | Thao tác | Điều cần chứng minh |
|---|---|---|
| 1 | Mở health và thống kê | Neo4j primary, đúng scope/revision và corpus |
| 2 | Gửi lời chào, hỏi khả năng | Không yêu cầu graph evidence cho xã giao |
| 3 | Hỏi Season Ticket Loan | Trả lời có nguồn, giữ điều kiện sau thử việc |
| 4 | Hỏi tiếp đang thử việc | History được dùng để hiểu, không lấy fact cũ làm nguồn |
| 5 | Hỏi Work Ready được và không được mua | Context có cả danh sách cho phép và bị loại |
| 6 | Hỏi câu ngoài corpus | Nêu chưa đủ căn cứ thay vì quote chính sách gần chủ đề |
| 7 | Mở một citation và trace kỹ thuật | Phân biệt evidence, context, output trước gate và final answer |
| 8 | Trình bày bảng kết quả và giới hạn | Không gọi mọi unit test đạt là accuracy 100% |

Đây là kịch bản đề xuất, không phải cam kết mọi lần chạy live model đều cho đúng cùng một văn bản. Khi trình diễn, không sửa nguồn hoặc gold giữa chừng. Nếu provider lỗi, nêu rõ đó là lỗi API; nếu nội dung sai, ghi nhận lỗi nội dung thay vì chạy lại để chỉ giữ response đẹp nhất.

## B.2 Các câu hỏi bảo vệ thường gặp

**Vì sao dùng graph?** Graph cho phép tổ chức quan hệ và truy nguyên tới nguồn có cấu trúc. Trong dự án, lợi ích đã thể hiện ở lưu provenance, alias và quản lý phiên bản; chưa có thí nghiệm đối chứng đủ để khẳng định graph luôn vượt vector retrieval.

**Đây có phải hệ suy luận đa bước hoàn chỉnh không?** Chưa. Phần hiện có là graph retrieval và xếp hạng lexical, context từ các Fact/Chunk liên quan, sau đó LLM diễn đạt. Suy luận liên chính sách có kiểm chứng là hướng phát triển.

**Tại sao nguồn tiếng Anh mà trả lời tiếng Việt?** Tách ngôn ngữ nguồn và ngôn ngữ giao tiếp cho phép dùng corpus có sẵn. Khi chuyển ngôn ngữ phải giữ đơn vị, điều kiện và phạm vi; không tự đổi GBP thành VND hoặc chính sách Anh thành luật Việt Nam.

**100 test đạt có chứng minh chatbot đúng không?** Không. Đó là các hành vi đã được test, có phần dùng mock. Chất lượng câu trả lời phải được đo riêng trên output thật với nguồn và rubric, đồng thời báo số test skipped.

**Tại sao chưa coi dự án hoàn thành 80 phần trăm?** 80% là nhãn PASS của một run 50 câu còn cần hiệu chuẩn, không phải độ hoàn thành toàn dự án. Kết luận nghiệm thu phải theo mục tiêu, phạm vi và bộ tiêu chí đã cố định.

**Có cần duyệt tay toàn bộ Fact không?** Không mặc định. Có thể rà toàn bộ cấu trúc tự động, ưu tiên nội dung rủi ro cao và lấy mẫu phần còn lại. Khi phát hiện lỗi có quy luật cần sửa cơ chế trích xuất hoặc biểu diễn, thay vì chỉ sửa từng câu test.

# Phụ lục C Hồ sơ nguồn và tài liệu tham khảo

## C.1 Tài liệu nền tảng

[T1] Patrick Lewis và cộng sự. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS 2020; arXiv:2005.11401. Nguồn: https://arxiv.org/abs/2005.11401. Truy cập ngày 27/10/2026.

[T2] Darren Edge và cộng sự. From Local to Global: A Graph RAG Approach to Query-Focused Summarization. arXiv:2404.16130, công bố lần đầu 2024. Nguồn: https://arxiv.org/abs/2404.16130. Truy cập ngày 27/10/2026.

[T3] Neo4j. Graph database concepts. Tài liệu chính thức: https://neo4j.com/docs/getting-started/appendix/graphdb-concepts/. Truy cập ngày 27/10/2026.

## C.2 Bằng chứng trong repository

| Mã | Tài liệu hoặc mã nguồn | Dùng để đối chiếu |
|---|---|---|
| N1 | app/rag, app/main.py, requirements.txt, docker-compose.yml | Kiến trúc, API, kiểu graph và công nghệ |
| N2 | data/graph_optimization/production_deployment_20261026 | Gói 39 thay đổi, snapshot revision 17 và backup |
| N3 | data/graph_optimization/readiness_review_20261026_codex | Benchmark mới nhất, integrity, probes và test |
| N4 | data/graph_optimization/acceptance_test_20261026 | Questions, gold và tiêu chí nghiệm thu đóng băng |
| N5 | data/graph_optimization/acceptance_after_context_fix_20261026_1416 | Run 50 câu thật, raw responses, metrics và nhãn chấm |
| N6 | data/graph_optimization/fallback_context_20261026 | Replay, context builder và fallback |
| N7 | data/graph_optimization/dialogue_resolution_20261026 và conversation_history_20261026 | Hội thoại, history và smoke test |
| N8 | data/documents và các backup nguồn gốc | Văn bản chính sách tiếng Anh, không phải chứng nhận luật Việt Nam |

Các file được dẫn là bằng chứng nội bộ dự án, không được thay thế bằng một screenshot hoặc số liệu tóm tắt thiếu run ID. Khi cập nhật code, cần tạo snapshot và báo cáo mới thay vì sửa ngầm file lịch sử.

## C.3 Những mục cần bổ sung trước khi nộp

Điền thông tin bìa theo yêu cầu của đơn vị đào tạo; kiểm tra lại định dạng theo mẫu trường nếu có. Nếu thêm ảnh giao diện, che secrets và dữ liệu cá nhân. Nếu có lượt đo mới sau ngày 26/10, tạo phụ lục so sánh có định danh phiên bản thay vì thay số cũ mà không giải thích.

Không thêm lời cam đoan, kết quả human review hoặc xác nhận pháp lý nếu chưa có người chịu trách nhiệm thực sự thực hiện. Nếu hội đồng yêu cầu đánh giá trên dữ liệu Việt Nam, đó là thay đổi phạm vi dữ liệu cần nghiên cứu và phê duyệt nguồn riêng, không thể chỉ dịch handbook để tuyên bố đã đáp ứng.
