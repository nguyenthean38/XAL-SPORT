**1. Đặt vấn đề**

Một pha tấn công dẫn đến cú sút hiếm khi là công của một người, nhưng các cách ghi công phổ biến hiện nay đều lệch về một phía. Thống kê xG + xA chỉ tính cho người dứt điểm và người chuyền cuối. Các chỉ số mạng (centrality) trên mạng chuyền bóng lại ưu ái người chạm bóng nhiều: trong trận chung kết Euro 2024, xếp hạng theo PageRank đưa các trung vệ Tây Ban Nha lên đầu, còn Lamine Yamal và Dani Olmo, những người trực tiếp tạo ra cơ hội, nằm ở nhóm thấp. Các mô hình định giá hành động như Expected Threat (xT) và VAEP chấm điểm từng hành động riêng lẻ nên không thấy được sự phối hợp giữa nhiều cầu thủ trong cùng một pha bóng.

Mạng nơ-ron đồ thị (GNN) học trên toàn bộ đồ thị chuyền bóng của một pha kiểm soát bóng (possession) và ước lượng xác suất pha bóng đó tạo ra cú sút, tức là đã tính đến sự phối hợp. Câu hỏi còn lại là chia xác suất ấy cho từng cầu thủ thế nào cho công bằng và kiểm chứng được. Trọng số đường chuyền của GNNExplainer không được thiết kế để cộng lại thành dự đoán, nên muốn đổi thành điểm cầu thủ phải thêm các quy tắc gộp tự chọn; thử nghiệm ban đầu của đề tài, kết hợp các trọng số này với centrality, cho thấy centrality không bổ sung thêm thông tin. Giá trị Shapley trong lý thuyết trò chơi hợp tác là cách chia duy nhất thoả đồng thời một nhóm tiêu chí công bằng, trong đó có: phần của mọi người cộng lại đúng bằng tổng giá trị; hai cầu thủ có vai trò hoán đổi được thì nhận phần như nhau; cầu thủ không làm thay đổi dự đoán trong bất kỳ tổ hợp nào thì nhận phần bằng không. Trở ngại thường gặp của Shapley là phải xét mọi tổ hợp người chơi, nhưng mỗi possession chỉ gồm vài cầu thủ (nhiều nhất 11), nên có thể tính chính xác thay vì ước lượng.

Đề tài thuộc hướng chung "Hệ thống trí tuệ nhân tạo có thể giải thích (XAI) trong bài toán đánh giá và khám phá tri thức thể thao": phần đánh giá là định giá đóng góp của cầu thủ, phần khám phá tri thức là chỉ ra ai thực sự tạo nên mỗi pha tấn công.

**2. Ý tưởng chính**

Mỗi possession được xem như một trò chơi hợp tác:

- Người chơi là các cầu thủ của đội đang giữ bóng có tham gia pha bóng.
- Giá trị của một nhóm cầu thủ là xác suất cú sút mà GNN đưa ra khi trong đồ thị chỉ còn nhóm đó.
- Giá trị Shapley của một cầu thủ là mức tăng xác suất khi cầu thủ ấy được thêm vào nhóm, lấy trung bình trên mọi thứ tự thêm người. Cộng giá trị Shapley của mọi cầu thủ tham gia sẽ ra đúng chênh lệch giữa xác suất của cả pha bóng và xác suất khi không còn ai.
- Cộng phần của mỗi cầu thủ qua các pha bóng trong trận được điểm đóng góp tấn công của cầu thủ đó.

Giá trị Shapley được tính chính xác trên toàn bộ possession, không lấy mẫu gần đúng.

**3. Mục tiêu và các câu hỏi đặt ra**

Mục tiêu là xây dựng một phương pháp định giá cầu thủ có thể giải thích: dùng GNN làm mô hình dự đoán, dùng giá trị Shapley chính xác để chia dự đoán cho từng cầu thủ, rồi kiểm chứng định lượng phương pháp này so với các cách ghi công hiện có. Mô hình dự đoán và lời giải thích được đánh giá bằng hai bộ độ đo riêng. Đề tài trả lời ba câu hỏi:

- **RQ1:** GNN dự đoán possession dẫn đến cú sút tốt đến đâu so với xT và VAEP, và có đủ tin cậy để làm nền cho việc chia công không?
- **RQ2:** Giá trị Shapley có phản ánh hành vi của mô hình sát hơn cách gộp trọng số đường chuyền của GNNExplainer không, và kết quả thay đổi thế nào theo cách "bỏ" một cầu thủ khỏi pha bóng?
- **RQ3:** Điểm đóng góp tính từ giá trị Shapley có xếp hạng cầu thủ sát với đóng góp tấn công thực tế hơn các cách ghi công khác không, có ổn định qua các trận, và có giữ được khi chuyển sang giải đấu khác không?

**4. Dữ liệu và phạm vi áp dụng**

- Dữ liệu sự kiện công khai StatsBomb Open Data: UEFA Euro 2024 được chia theo từng trận thành ba phần huấn luyện, kiểm định và kiểm tra, để các pha bóng của cùng một trận không rơi vào hai phần khác nhau; FIFA World Cup 2022 là giải đấu thử nghiệm bên ngoài, không dùng khi xây dựng mô hình.
- Mỗi mẫu là một possession, tức chuỗi hành động liên tục của một đội khi giữ bóng; pha bóng được gắn nhãn dương nếu đội cầm bóng có dứt điểm, vì số bàn thắng quá ít để làm nhãn.
- Chỉ dùng dữ liệu sự kiện, nên cầu thủ không chạm bóng (chạy chỗ, kéo giãn hàng thủ) không xuất hiện trong đồ thị và không được ghi công; chỉ xét đóng góp tấn công của đội đang cầm bóng. Toàn bộ thực nghiệm chạy được trên máy cá nhân không có GPU.

**5. Nội dung thực hiện**

**Giai đoạn 1 – Chuẩn bị đồ thị pha bóng.** Làm sạch, chuẩn hoá dữ liệu sự kiện, gom thành possession, gắn nhãn và biểu diễn mỗi possession bằng một đồ thị có hướng, trong đó mỗi cầu thủ là một nút và mỗi đường chuyền là một cung nối người chuyền với người nhận. Các pha có sút và không sút được cắt theo cùng một quy tắc, dừng ở hành động thành công cuối cùng, để mô hình không đoán được nhãn từ cách pha bóng kết thúc.

**Giai đoạn 2 – Mô hình dự đoán.** Huấn luyện GCN và GATv2 bằng PyTorch Geometric với nhiều seed, so với xT và một phiên bản rút gọn của VAEP trên cùng tập possession. Mô hình cho kết quả tốt hơn trên phần kiểm định được dùng làm hàm giá trị cho bước chia công.

**Giai đoạn 3 – Chia công bằng giá trị Shapley.** Định nghĩa giá trị của một nhóm cầu thủ theo hai cách: (a) xoá các cầu thủ ngoài nhóm cùng những đường chuyền gắn với họ; (b) giữ nguyên cấu trúc nhưng thay đặc trưng của họ bằng mức trung bình của phần dữ liệu huấn luyện. Duyệt mọi tập con cầu thủ để tính giá trị Shapley chính xác và kiểm tra tổng các phần khớp với dự đoán. GNNExplainer được chạy song song làm phương pháp giải thích đối chứng; trọng số đường chuyền của nó được quy về cầu thủ để so sánh.

**Giai đoạn 4 – Định giá cầu thủ và kiểm chứng.** Cộng dồn thành điểm cầu thủ theo trận, rồi so sánh với PageRank, với cách kết hợp centrality và trọng số GNNExplainer đã thử ở giai đoạn đầu, với đóng góp xT, đóng góp VAEP và xGChain. Mọi lựa chọn cấu hình đều dựa trên phần kiểm định; phần kiểm tra chỉ được mở ra ở bước kết luận cuối cùng. Sau đó áp dụng nguyên trạng mô hình và cấu hình của Euro 2024 cho World Cup 2022.

**6. Phương pháp đánh giá**

- Dự đoán: AUC-ROC, AUC-PR và F1 trên phần kiểm tra.
- Lời giải thích ở mức cầu thủ: lần lượt bỏ các cầu thủ được chấm điểm cao nhất rồi đo xác suất dự đoán giảm bao nhiêu, so với thứ tự theo GNNExplainer và thứ tự ngẫu nhiên; xem kết quả thay đổi ra sao giữa hai cách định nghĩa giá trị nhóm.
- Định giá cầu thủ: tương quan Spearman với xG + xA trong từng cặp trận – đội, kiểm định ghép cặp (bootstrap, Wilcoxon) giữa các phương pháp; độ ổn định đo bằng tương quan giữa điểm trung bình của một cầu thủ ở các trận lẻ và ở các trận chẵn; so sánh thêm với Đội hình tiêu biểu Euro 2024 do UEFA công bố như một phép thử cảm quan, không dùng để chỉnh phương pháp.

**7. Kết quả dự kiến**

- Mô-đun tính giá trị Shapley chính xác ở mức cầu thủ cho mô hình GNN trên đồ thị nhỏ, kèm kiểm thử tự động; toàn bộ quy trình chạy lại được với seed cố định.
- Bảng điểm đóng góp tấn công của cầu thủ theo trận và theo giải cho Euro 2024 và World Cup 2022.
- Biểu đồ chia công cho từng pha bóng: xác suất cú sút được tách thành phần của từng cầu thủ.
- Câu trả lời định lượng cho ba câu hỏi nghiên cứu, trong đó có so sánh giữa các cách ghi công và việc centrality còn cần thiết hay không khi đã có lời giải thích của mô hình.
- Báo cáo và slide trình bày, có phân tích các lỗi phương pháp gặp phải và cách khắc phục (rò rỉ nhãn do cách cắt possession, sai lệch khi chạy GNNExplainer theo lô).

**8. Giới hạn**

GNN, GNNExplainer và giá trị Shapley đều là công cụ đã có; phần mới của đề tài là áp dụng Shapley chính xác ở mức cầu thủ trên đồ thị pha bóng để định giá cầu thủ, cùng quy trình kiểm chứng phương pháp đó. Giá trị Shapley cho biết cầu thủ quan trọng thế nào đối với mô hình và phụ thuộc vào cách "bỏ" cầu thủ, nên không chứng minh quan hệ nhân quả trên sân. Đề tài chỉ đo đóng góp tấn công; vai trò phòng ngự và các pha chạy chỗ không chạm bóng nằm ngoài phạm vi.
