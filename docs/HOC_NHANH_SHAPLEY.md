# Học nhanh giá trị Shapley (đọc khoảng 30 phút)

## 1. Ý tưởng trong một câu
Mô hình GNN cho một pha bóng xác suất dẫn đến cú sút là ŷ. **Giá trị Shapley chia ŷ cho từng cầu thủ** theo cách sau:
* Tưởng tượng các cầu thủ lần lượt "bước vào" pha bóng theo một thứ tự nào đó.
* Mỗi người được ghi công bằng mức xác suất tăng thêm đúng lúc họ bước vào.
* Lấy trung bình qua **mọi thứ tự có thể**.

## 2. Ví dụ tính tay: 3 cầu thủ H (hậu vệ), T (tiền vệ), Đ (tiền đạo)
v(S) là xác suất cú sút mô hình đưa ra khi pha bóng chỉ còn nhóm S (số giả định cho dễ tính):

| Nhóm S | ∅ | H | T | Đ | H,T | H,Đ | T,Đ | H,T,Đ |
|---|---|---|---|---|---|---|---|---|
| v(S) | 0,10 | 0,10 | 0,15 | 0,20 | 0,20 | 0,25 | 0,40 | **0,50** |

Có 3! = 6 thứ tự bước vào. Bảng ghi phần tăng thêm của từng người:

| Thứ tự | H | T | Đ |
|---|---|---|---|
| H → T → Đ | 0,00 | 0,10 | 0,30 |
| H → Đ → T | 0,00 | 0,25 | 0,15 |
| T → H → Đ | 0,05 | 0,05 | 0,30 |
| T → Đ → H | 0,10 | 0,05 | 0,25 |
| Đ → H → T | 0,05 | 0,25 | 0,10 |
| Đ → T → H | 0,10 | 0,20 | 0,10 |
| **Trung bình (Shapley)** | **0,05** | **0,15** | **0,20** |

Kiểm tra: 0,05 + 0,15 + 0,20 = **0,40** = v(cả đội) − v(∅) = 0,50 − 0,10. Tổng các phần luôn khớp như vậy.

So với xG + xA: nếu Đ sút và T kiến tạo thì H nhận 0 điểm. Shapley vẫn ghi cho H 0,05, tức phần công xây dựng lối chơi mà xG + xA bỏ sót.

## 3. Công thức (để viết vào báo cáo)
φ_i = Σ_{S ⊆ N∖{i}} [ |S|! · (n − |S| − 1)! / n! ] · ( v(S ∪ {i}) − v(S) )

Công thức này cho đúng kết quả của bảng "mọi thứ tự", nhưng chỉ cần 2^n giá trị v(S):
* 3 cầu thủ cần 8 giá trị;
* 11 cầu thủ cần 2.048 giá trị.

Cả 6.753 pha bóng Euro 2024 có tổng 991.868 nhóm, nên máy tính **tính chính xác** được, không phải ước lượng.

## 4. Ba tính chất để nói với thầy
Shapley (1953) chứng minh đây là **cách chia duy nhất** thoả cùng lúc các tính chất sau (cùng một tính chất kỹ thuật về cộng tính):
1. **Cộng đủ:** tổng phần của mọi cầu thủ bằng đúng ŷ − v(∅).
2. **Công bằng:** hai cầu thủ có vai trò như nhau thì nhận phần như nhau.
3. **Không góp thì không có điểm:** cầu thủ không làm đổi dự đoán ở bất kỳ nhóm nào thì nhận 0.

Lloyd Shapley được giải Nobel Kinh tế năm 2012, một phần nhờ lý thuyết này.

## 5. Nói với thầy trong 1 phút
"Thí nghiệm kết hợp centrality với điểm GNNExplainer cho α* = 0, tức centrality không bổ sung thông tin khi đã có lời giải thích của mô hình. Còn trọng số GNNExplainer thì không cộng lại thành dự đoán, nên phải tự chọn cách gộp. Vì vậy em dùng giá trị Shapley, hướng cải tiến em đã nêu từ báo cáo 01/09:
* Mỗi pha bóng là một trò chơi hợp tác giữa các cầu thủ.
* Xác suất sút của GNN được chia cho từng cầu thủ.
* Tổng các phần khớp đúng dự đoán.
* Pha bóng nhiều nhất 11 người nên tính chính xác được.

Sau đó em so điểm Shapley với PageRank, GNNExplainer, xT, VAEP, xGChain, rồi chuyển sang World Cup 2022. Về tương quan với xG + xA thì Shapley **không** đứng đầu; cái nó có mà cách khác không có là: chia cho mọi cầu thủ tham gia, cộng lại đúng bằng dự đoán, và không yếu rõ ở tiêu chí nào."

## 6. Câu hỏi thầy dễ hỏi

### Hai câu thầy đã hỏi về báo cáo 21/11 (phải thuộc)

* **Sao không dùng TreeSHAP trên VAEP-lite thay cho GNN?** Em đã chạy thử (bước 14). Kết quả:
  * Về tương quan với xG + xA thì **ngang nhau**: World Cup 0,598 (TreeSHAP trên VAEP-lite) so với 0,562 (Shapley), p = 0,07; test Euro 0,597 so với 0,627.
  * Nhưng VAEP-lite chỉ nhìn **3 hành động gần nhất**, nên TreeSHAP chỉ chia công cho nhiều nhất 3 người chạm bóng cuối. Một pha bóng có trung bình 5 cầu thủ; **60% số cầu thủ tham gia nhận đúng 0**.
  * Trong các pha có sút, khoảng 65% cầu thủ tham gia không sút cũng không chuyền quyết định. Shapley chia cho họ 31% tổng điểm; TreeSHAP trên VAEP-lite chỉ 3%.
  * Nó tương quan cao với xG + xA chính vì xG + xA cũng chỉ ghi công người sút và người chuyền cuối.
  * Câu trả lời gọn: "GNN không được chọn vì dự đoán tốt hơn, cũng không vì cây không giải thích được. Nó được chọn vì đầu vào là cả tập cầu thủ của pha bóng, nên chia được cho mọi người tham gia."
  * Câu cũ "điều mô hình cây không cho" là **sai**, đừng nói lại.
* **Tương quan không vượt trội thì Shapley hơn gì?** Nói thẳng: Shapley không đứng đầu ở tiêu chí tương quan nào. Ý nghĩa của nó là **phép chia**:
  * **Cộng đủ**: tổng điểm các cầu thủ bằng đúng dự đoán. Cách "bỏ từng người một" chỉ cộng được 69%; cách "từng người một mình" cộng thừa thành 130%.
  * **Không yếu rõ ở đâu**: GNNExplainer kém ổn định (0,65 so với 0,78 trên World Cup) và xoá cầu thủ đứng đầu theo nó thì dự đoán gần như không đổi; TreeSHAP trên VAEP-lite bỏ sót 60% cầu thủ; xGChain rất kém ổn định (0,17); PageRank không liên quan tới xG + xA (0,10).
  * **Vững**: đổi seed huấn luyện (42, 43, 44) thì xếp hạng cầu thủ cả giải gần như giữ nguyên (0,96 đến 0,98).
* **Vậy Shapley thua ở đâu?** (thầy hỏi thì nói thật)
  * Điểm "một mình" v({i}) − v(∅) tương quan với xG + xA cao hơn (0,632 so với 0,562) và ổn định hơn. Nhưng nó cộng thừa 30%, không phải phép chia.
  * GNNExplainer và PageRank phân biệt người triển khai bóng tốt hơn (0,40 và 0,43 so với 0,28).
* **Vì sao "bỏ từng người" và "một mình" cho kết quả khác Shapley?** Vì mô hình không cộng tính. Em đo bằng chỉ số tương tác giữa hai cầu thủ: cặp (người kiến tạo, người sút) có tương tác **âm** ở hơn 80% pha bóng, tức với mô hình hai người này thay thế nhau (có một người ở gần khung thành là đủ biết pha bóng nguy hiểm). Bỏ một người thì người kia vẫn giữ dự đoán, nên "bỏ từng người" chấm thấp chính những người kết thúc.
* **Sao khoá luận ra α = 0,70 mà đồ án ra α = 0?** Hai nơi chọn α theo hai nhãn khác nhau: khoá luận theo xT mỗi 90 phút (đo việc đưa bóng lên, vốn gần với centrality), đồ án theo xG + xA (sút và kiến tạo). Trong chính dữ liệu của đồ án, đổi nhãn sang xT thì α cũng thành 0,40. Hai kết quả không mâu thuẫn.

### Các câu khác
* **Khác GNNExplainer thế nào?** GNNExplainer tối ưu một mặt nạ cho các **đường chuyền** và không cộng thành dự đoán. Shapley chia cho **cầu thủ**, cộng đúng bằng dự đoán, và có định lý đảm bảo tính duy nhất.
* **Sao không dùng thư viện SHAP?** SHAP thường **ước lượng** bằng lấy mẫu và chia cho **đặc trưng**. Ở đây người chơi là cầu thủ, và đồ thị nhỏ nên tính **chính xác** được.
* **"Bỏ một cầu thủ" là làm gì?** Có hai cách: xoá hẳn cầu thủ và các đường chuyền của họ, hoặc thay bằng một cầu thủ "trung bình". Em tính cả hai và chọn trên validation: cách "thay bằng trung bình" tốt hơn (ρ 0,644 so với 0,401), vì xoá hẳn tạo ra đồ thị mô hình chưa từng thấy lúc huấn luyện.
* **Shapley có phải nhân quả không?** Không. Nó đo cầu thủ quan trọng thế nào **đối với mô hình**.
* **v(∅) là gì?** Là xác suất khi không còn cầu thủ nào, đóng vai trò mức nền. Với cách "thay bằng trung bình", đó là dự đoán khi mọi cầu thủ đều ở mức trung bình (trung bình 0,038). Đổi mức nền chỉ cộng cùng một lượng cho mọi cầu thủ trong pha bóng nên không đổi thứ hạng; em có thử thêm mức nền bằng tỉ lệ pha bóng có sút (16,5%) và kết quả gần như không đổi (ρ 0,621 so với 0,627).
* **Shapley có tốt hơn GNNExplainer không?** Về tương quan với xG + xA thì **ngang nhau**: 0,627 so với 0,563 trên test Euro (p = 0,90) và 0,562 so với 0,539 trên World Cup (p = 0,34), chưa có ý nghĩa thống kê. Shapley hơn ở ba điểm khác: cộng đủ thành dự đoán; ổn định giữa các trận hơn (World Cup 0,78 so với 0,65; Euro 0,84 so với 0,75); và bỏ cầu thủ Shapley cao nhất làm dự đoán giảm 0,102, còn bỏ theo GNNExplainer chỉ giảm 0,033, gần bằng chọn ngẫu nhiên (0,029). Lưu ý: báo cáo 21/11 ghi độ ổn định của GNNExplainer là 0,65 trên Euro; con số đó đo thiệt cho GNNExplainer, số đúng là 0,75.
* **Có phải huấn luyện lại mô hình không?** Không. Shapley chỉ chạy mô hình GAT đã huấn luyện ở bước 07 trên các nhóm con cầu thủ.

## 7. Ví dụ trên pha bóng thật (kết quả của chính đồ án)
Tây Ban Nha – Croatia 3–0, ngày 15/06/2024, phút 32: Pedri chuyền cho Fabián Ruiz, Fabián Ruiz rê bóng rồi sút ghi bàn (xG của cú sút 0,056). Pha bóng thuộc tập test, có 5 cầu thủ Tây Ban Nha tham gia, tức 2^5 = 32 nhóm con. Mô hình GAT cho ŷ = 0,719; mức nền v(∅) = 0,013.

| Cầu thủ | Giá trị Shapley | xG + xA của pha này |
|---|---|---|
| Marc Cucurella | +0,063 | 0 |
| Pedri | +0,091 | 0,056 (kiến tạo) |
| Fabián Ruiz | +0,441 | 0,056 (sút) |
| Lamine Yamal | +0,061 | 0 |
| Nico Williams | +0,049 | 0 |
| **Tổng** | **+0,705** | |

Kiểm tra: 0,013 + 0,705 = 0,718 ≈ ŷ = 0,719 (lệch do làm tròn 3 chữ số; trong máy sai lệch là 2·10⁻¹⁶).

Cách đọc: Fabián Ruiz nhận phần lớn nhất vì anh là người đưa bóng vào vị trí dứt điểm. Ba cầu thủ không sút không kiến tạo (Cucurella, Yamal, Nico Williams) vẫn được ghi công phần triển khai, điều xG + xA bỏ qua. Hình thác nước của pha này: `outputs/shapley/waterfall_3930160_54.png`.

## 8. Kết quả chính để nhớ (Euro 2024, kiểm tra lại trên World Cup 2022)
* Tính chính xác cho 6.753 pha bóng, 991.868 nhóm con; tổng các phần khớp dự đoán ở mọi pha bóng.
* Tương quan với xG + xA trên test: Shapley 0,627; GNNExplainer 0,563; xGChain 0,462; VAEP-lite 0,315; xT 0,198; PageRank 0,091.
* World Cup 2022 (mô hình Euro, không chỉnh): Shapley 0,562; GNNExplainer 0,539; xGChain 0,537; TreeSHAP trên VAEP-lite 0,598.
* Ổn định giữa các trận: World Cup là số chính (mọi trận đều chưa thấy): Shapley 0,78; GNNExplainer 0,65. Euro: 0,84 so với 0,75.
* Xoá cầu thủ quan trọng nhất: Shapley làm dự đoán giảm 0,102; GNNExplainer 0,033; ngẫu nhiên 0,029.
* Cộng đủ thành dự đoán: Shapley 100%; bỏ từng người 69%; từng người một mình 130%.
* Cầu thủ tham gia nhận đúng 0 điểm: Shapley 0%; TreeSHAP trên VAEP-lite 60%.
* Đổi seed huấn luyện: xếp hạng cầu thủ cả giải giữ nguyên ở mức 0,96 đến 0,98.
* Đội hình tiêu biểu UEFA: 9/10 cầu thủ ngoài khung thành nằm trong nhóm 25% đầu của tuyến theo Shapley; GNNExplainer cũng 9/10, nên phép này **không** phân biệt hai cách. Hậu vệ và thủ môn xếp thấp vì mô hình chỉ đo đóng góp tấn công.
* Dữ liệu đã bỏ loạt sút luân lưu (24 quả ở Euro), nên vài con số của xT và VAEP-lite khác bản 21/11 một chút.
