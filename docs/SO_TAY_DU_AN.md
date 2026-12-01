# Sổ tay dự án: đọc để hiểu toàn bộ từ đầu đến cuối

Tài liệu này viết cho người chưa học đồ thị hay XAI. Đọc theo thứ tự từ trên xuống, khoảng 60 đến 90 phút. Mọi con số lấy từ thư mục `outputs/` (bản ngày 25/11/2026).

Cách đọc: phần 1 đến 3 cho biết dự án làm gì và chạy theo luồng nào. Phần 4 đến 8 giải thích từng khối. Phần 9 là kết quả. Phần 10 là những câu thầy và hội đồng dễ hỏi. Phần 11 và 12 để tra cứu.

---

## 1. Dự án trong 5 câu

1. Dữ liệu là nhật ký từng lần chạm bóng của 51 trận Euro 2024.
2. Mỗi **pha bóng** (một lần một đội cầm bóng liên tục) được vẽ thành một **đồ thị**: cầu thủ là điểm, đường chuyền là đường nối.
3. Một mô hình học sâu trên đồ thị (**GNN**) học cách nhìn đồ thị đó rồi nói: pha này có bao nhiêu phần trăm sẽ dẫn đến một cú sút.
4. **Giá trị Shapley** chia con số phần trăm đó cho từng cầu thủ trong pha bóng, sao cho các phần cộng lại đúng bằng con số ban đầu.
5. Cộng phần của mỗi cầu thủ qua mọi pha bóng thì ra **điểm đóng góp tấn công** của cầu thủ, rồi kiểm tra điểm đó có đáng tin không.

Tên đề tài: *Giải thích dự đoán của mạng nơ-ron đồ thị trên mạng chuyền bóng để đánh giá đóng góp tấn công của cầu thủ bóng đá.*

Ghép tên với 5 câu trên:

| Cụm trong tên đề tài | Ứng với |
|---|---|
| mạng chuyền bóng | đồ thị của pha bóng (câu 2) |
| mạng nơ-ron đồ thị | mô hình GNN (câu 3) |
| giải thích dự đoán | giá trị Shapley (câu 4) |
| đánh giá đóng góp tấn công của cầu thủ | điểm cầu thủ (câu 5) |

---

## 2. Vì sao làm việc này

Thống kê quen thuộc chỉ ghi tên người sút và người chuyền cuối. Người chuyền thứ ba, thứ tư từ trước đó không được ghi gì, dù không có họ thì bóng không lên được.

Dự án muốn một con số cho **mọi** cầu thủ tham gia pha bóng, và con số đó phải thoả hai điều:

- **Cộng đủ**: phần của các cầu thủ cộng lại đúng bằng mức nguy hiểm của pha bóng, không thừa không thiếu.
- **Kiểm chứng được**: so được với các chỉ số bóng đá có sẵn.

---

## 3. Luồng chạy 17 bước

Mỗi bước là một file trong `scripts/`. Bước sau dùng kết quả của bước trước.

```
CHẶNG A · Chuẩn bị dữ liệu
  01  Tải dữ liệu StatsBomb
  02  Tiền xử lý: gom pha bóng, gắn nhãn có sút / không sút, cắt đối xứng, chia tập
  05  Mỗi pha bóng → một đồ thị

CHẶNG B · Các mốc so sánh (không phải đóng góp của đồ án)
  03  xT
  04  Mạng chuyền bóng cả trận + PageRank
  06  VAEP-lite

CHẶNG C · Mô hình
  07  Huấn luyện GCN và GAT        ← bước DUY NHẤT huấn luyện GNN
  10  Đem mô hình sang World Cup 2022

CHẶNG D · Hướng thử ban đầu (đã bỏ)
  08  GNNExplainer: chấm điểm từng đường chuyền
  09  Kết hợp PageRank với điểm GNNExplainer → kết quả α* = 0

CHẶNG E · Đóng góp chính
  11  Giá trị Shapley của từng cầu thủ trong từng pha bóng
  12  So Shapley với mọi cách chấm khác
  13  Đối chiếu Đội hình tiêu biểu UEFA

CHẶNG F · Đối chứng (trả lời góp ý của thầy)
  14  TreeSHAP trên VAEP-lite
  15  Tương tác giữa hai cầu thủ; "bỏ từng người"; "từng người một mình"
  16  Shapley trên mô hình seed 43, 44
  17  Bảng nhiều tiêu chí cho mọi cách chấm
```

Ba điều phải nhớ về luồng này:

- **Chỉ bước 07 huấn luyện GNN.** Từ bước 08 trở đi chỉ lấy mô hình đã lưu ra dùng.
- **Chặng D là hướng cũ.** Nó cho kết quả "PageRank không giúp gì", và đó là lý do chuyển sang Shapley.
- **Chặng E và F là phần riêng của đồ án.** Ai hỏi "em làm được gì mới" thì trả lời bằng hai chặng này.

---

## 4. Dữ liệu

### 4.1. StatsBomb Open Data

Bộ dữ liệu bóng đá miễn phí. Người của StatsBomb xem video và ghi lại **từng sự kiện có bóng**: chuyền, nhận bóng, dẫn bóng, rê, sút. Mỗi sự kiện có người thực hiện, đội, phút giây, toạ độ trên sân (sân quy ước 120 × 80), và kết quả.

| | Euro 2024 | World Cup 2022 |
|---|---|---|
| Vai trò | huấn luyện và kiểm tra | kiểm tra ngoài, mô hình chưa từng thấy |
| Số trận | 51 | 64 |
| Số sự kiện | 187.864 | 234.531 |
| Số pha bóng | 7.180 | 9.846 |
| Số đồ thị | 6.753 | 9.293 |

Hạn chế: dữ liệu chỉ có sự kiện **có bóng**. Cầu thủ chạy chỗ không bóng không xuất hiện, nên không được chấm điểm.

### 4.2. Các từ về dữ liệu

| Từ | Nghĩa | Trong dự án |
|---|---|---|
| **Sự kiện (event)** | một lần chạm bóng được ghi lại | đơn vị nhỏ nhất của dữ liệu |
| **Possession (pha bóng)** | chuỗi sự kiện liên tục của một đội khi giữ bóng | đơn vị phân tích; mỗi pha là một đồ thị |
| **Nhãn y** | đáp án đúng mà mô hình phải đoán | y = 1 nếu pha bóng có ít nhất một cú sút; 15,7% pha có sút |
| **Luân lưu** | loạt sút sau hiệp phụ | bị loại khỏi dữ liệu vì không thuộc pha bóng nào |

### 4.3. Chia tập train / val / test

| Tập | Số trận | Số pha bóng | Dùng để |
|---|---|---|---|
| **train** | 36 | 5.102 | cho mô hình học |
| **val** (validation) | 8 | 1.141 | chọn mọi tham số và lựa chọn |
| **test** | 7 | 937 | chỉ để báo cáo kết quả cuối |

Hai quy tắc quan trọng:

- **Chia theo trận**, không chia theo pha bóng. Nếu các pha của cùng một trận nằm ở cả train lẫn test thì mô hình như được xem trước đề.
- **Không bao giờ chọn gì dựa trên test.** Mọi lựa chọn (dừng huấn luyện lúc nào, ngưỡng, α, biến thể Shapley) đều làm trên val.

### 4.4. Rò rỉ nhãn và cắt đối xứng

Đây là một phát hiện của đồ án, hội đồng hay hỏi.

**Rò rỉ nhãn** là khi đầu vào vô tình chứa đáp án. Mô hình khi đó đạt điểm rất cao nhưng thực ra không học được gì.

Chuyện xảy ra thế này:

- Muốn đoán pha bóng có sút không thì không được cho mô hình thấy cú sút. Cách tự nhiên là cắt pha bóng ngay trước cú sút.
- Nhưng pha **không** sút thì kết thúc thế nào? Gần như luôn bằng một hành động hỏng (chuyền hỏng, mất bóng): 89% trường hợp.
- Còn pha **có** sút, sau khi cắt, kết thúc bằng một hành động thành công: chỉ 8% kết thúc bằng hành động hỏng.
- Vậy mô hình chỉ cần nhìn "hành động cuối có hỏng không" là đoán được. Riêng đặc trưng đó đã cho AUC 0,906. VAEP-lite lúc đó đạt 0,98, cao bất thường, nhờ vậy mới phát hiện ra.

**Cắt đối xứng** là cách sửa: với cả hai loại pha bóng, bỏ cú sút và mọi hành động hỏng ở cuối, chỉ giữ đến hành động thành công cuối cùng. Sau khi sửa, đặc trưng "hành động cuối có hỏng không" cho AUC 0,50, tức không còn đoán được gì.

Nằm ở: `src/xai_football/data/preprocess.py`, hàm `label_target`. Kiểm chứng: `scripts/check_cut_leak.py`.

---

## 5. Đồ thị

### 5.1. Từ vựng

| Từ | Nghĩa | Trong dự án |
|---|---|---|
| **Đồ thị (graph)** | tập các điểm và các đường nối giữa chúng | một pha bóng |
| **Đỉnh (node)** | một điểm | một cầu thủ tham gia pha bóng |
| **Cạnh (edge)** | một đường nối có hướng | đường chuyền từ người này tới người kia |
| **Đặc trưng (feature)** | các con số mô tả một đối tượng | xem bảng dưới |

Một đồ thị pha bóng rất nhỏ: trung bình 5 đỉnh và 6 cạnh.

### 5.2. Ba nhóm đặc trưng

| Nhóm | Số lượng | Mô tả gì | Ví dụ |
|---|---|---|---|
| Của đỉnh (cầu thủ) | 18 | cầu thủ làm gì trong pha này | vị trí trung bình, số lần chạm bóng, số đường chuyền đi và nhận, quãng đưa bóng lên, khoảng cách tới khung thành, tuyến thi đấu |
| Của cạnh (đường chuyền) | 9 | đường chuyền giữa hai người ra sao | số lần chuyền, tỉ lệ thành công, độ dài, có hướng lên không, điểm đầu và điểm cuối |
| Của cả đồ thị (pha bóng) | 17 | bối cảnh chung | điểm bắt đầu, thời lượng, kiểu tình huống (phạt góc, phản công...), số cầu thủ, hiệp |

Nằm ở: `src/xai_football/graphs/possession_graph.py`.

### 5.3. Hai loại đồ thị, đừng nhầm

| | Đồ thị pha bóng | Mạng chuyền bóng cả trận |
|---|---|---|
| Phạm vi | một pha bóng | cả trận của một đội |
| Dùng cho | GNN và Shapley | PageRank |
| Bước | 05 | 04 |

---

## 6. Các mô hình

Có 5 mô hình. Chia làm hai nhóm: mốc so sánh có sẵn và mô hình của đồ án.

### 6.1. xT (Expected Threat), mốc so sánh

- **Ý tưởng**: chia sân thành lưới 12 × 8 ô. Mỗi ô có một con số: bóng ở ô này thì nguy hiểm tới đâu. Ô càng gần khung thành số càng cao.
- **Cách chấm cầu thủ**: chuyền hoặc dẫn bóng từ ô thấp sang ô cao thì được cộng phần chênh lệch.
- **Điểm yếu**: chỉ nhìn toạ độ, không biết ai đứng quanh.
- **Kết quả dự đoán**: AUC-ROC 0,888.

### 6.2. VAEP-lite, mốc so sánh

- **Ý tưởng**: một mô hình cây (gradient boosting) nhìn hành động hiện tại và 2 hành động ngay trước, rồi đoán xác suất đội sẽ sút trong 10 hành động tới.
- **Cách chấm cầu thủ**: mỗi hành động có giá trị bằng xác suất sau hành động trừ xác suất trước hành động. Cộng lại theo cầu thủ.
- **Điểm mạnh**: dự đoán tốt nhất trong các mô hình, AUC-ROC 0,951.
- **Điểm yếu**: chỉ nhìn **3 hành động gần nhất**. Đây là chìa khoá để trả lời câu hỏi của thầy (phần 9.3).
- "lite" vì đây là bản rút gọn của VAEP gốc.

### 6.3. GCN, mô hình GNN làm mốc

- **GNN (mạng nơ-ron đồ thị)** là loại mạng nơ-ron chạy trên đồ thị. Ý tưởng chung: mỗi đỉnh "hỏi thăm" các đỉnh nối với nó, cập nhật hiểu biết của mình, lặp lại vài vòng. Sau đó gộp hiểu biết của mọi đỉnh thành một kết luận cho cả đồ thị.
- **GCN** là loại GNN đơn giản nhất: mỗi đỉnh lấy trung bình thông tin từ các đỉnh nối với nó, coi mọi đỉnh quan trọng như nhau, không dùng đặc trưng của cạnh.
- **Kết quả**: AUC-ROC 0,857.

### 6.4. GAT, mô hình chính

- **GAT** thêm cơ chế **attention (chú ý)**: mỗi đỉnh tự học xem nên nghe đỉnh nào nhiều hơn, và dùng được đặc trưng của cạnh. Dự án dùng bản cải tiến tên GATv2, với 4 "đầu chú ý" (4 cách chú ý song song).
- **Cấu trúc**: 3 tầng, mỗi tầng 64 chiều. Sau 3 tầng, gộp các đỉnh lại (lấy trung bình và lấy giá trị lớn nhất), nối thêm 17 đặc trưng của pha bóng, đưa qua một mạng nhỏ để ra một con số: xác suất có sút, ký hiệu **ŷ**.
- **Kết quả**: AUC-ROC 0,893, AUC-PR 0,605. Trên World Cup 2022: 0,915 và 0,625.
- Mọi phần giải thích phía sau đều làm trên mô hình này.

Nằm ở: `src/xai_football/models/gnn.py`, huấn luyện ở `scripts/07_train_gnn.py`.

### 6.5. Bảng so sánh dự đoán

Cùng 880 pha bóng test:

| Mô hình | AUC-ROC | AUC-PR |
|---|---|---|
| xT | 0,888 | 0,483 |
| **VAEP-lite** | **0,951** | **0,785** |
| GCN | 0,857 | 0,515 |
| GAT | 0,893 | 0,605 |

**GAT dự đoán kém VAEP-lite.** Phải nói thẳng điều này. GAT không được chọn vì dự đoán giỏi; nó được chọn vì đầu vào của nó là cả tập cầu thủ của pha bóng, nên chia được dự đoán cho mọi người tham gia.

### 6.6. Từ vựng huấn luyện

| Từ | Nghĩa | Giá trị trong dự án |
|---|---|---|
| **Epoch** | một lượt mô hình xem hết tập train | tối đa 60 |
| **Batch** | số mẫu xem cùng lúc trước khi chỉnh mô hình | 64 |
| **Learning rate** | mỗi lần chỉnh mạnh tay tới đâu | 0,001 |
| **Dropout** | tắt ngẫu nhiên một phần mạng khi học, để khỏi học vẹt | 0,2 |
| **Early stopping** | dừng sớm khi điểm trên val không tăng nữa | chờ 10 epoch |
| **Seed** | con số cố định sự ngẫu nhiên để chạy lại ra đúng kết quả | 42, 43, 44 |
| **Overfitting (quá khớp)** | học thuộc train, làm kém trên dữ liệu mới | GAT: train 0,933, test 0,893 |
| **pos_weight** | tăng trọng số cho lớp hiếm | khoảng 5, vì chỉ 16% pha có sút |
| **z-score** | đưa các con số về cùng thang đo | tính trên train |
| **Ablation** | thử bỏ bớt một phần xem kết quả đổi ra sao | bỏ đặc trưng cạnh: không kém đi |
| **Baseline** | mốc so sánh | xT, VAEP-lite, GCN |

### 6.7. Thước đo dự đoán

| Thước đo | Nghĩa |
|---|---|
| **AUC-ROC** | lấy ngẫu nhiên một pha có sút và một pha không sút, xác suất mô hình cho pha có sút điểm cao hơn. 0,5 là đoán mò, 1,0 là hoàn hảo |
| **AUC-PR** | giống trên nhưng nghiêm hơn khi lớp cần tìm hiếm. Đoán mò chỉ được khoảng 0,16 |
| **Precision** | trong số pha mô hình bảo "có sút", bao nhiêu phần đúng |
| **Recall** | trong số pha thật sự có sút, mô hình bắt được bao nhiêu phần |
| **F1** | gộp precision và recall thành một số |

---

## 7. Giải thích mô hình (XAI)

**XAI** là AI có thể giải thích: không chỉ đưa ra con số mà còn chỉ ra vì sao.

### 7.1. GNNExplainer (hướng ban đầu)

- **Làm gì**: với mỗi pha bóng, tìm xem đường chuyền nào quan trọng nhất với dự đoán. Kết quả là một trọng số **w_e** cho mỗi đường chuyền, các trọng số trong một pha cộng lại bằng 1.
- **Thước đo chất lượng**:

| Thước đo | Nghĩa | GNNExplainer | Ngẫu nhiên |
|---|---|---|---|
| **Fidelity+** | xoá các đường chuyền quan trọng thì dự đoán đổi bao nhiêu (càng cao càng tốt) | 0,055 | 0,044 |
| **Fidelity−** | chỉ giữ các đường quan trọng thì dự đoán lệch bao nhiêu (càng thấp càng tốt) | 0,038 | 0,045 |
| **Sparsity** | trọng số có dồn vào ít đường không | 0,75 | 0,30 |
| **Stability** | thêm nhiễu nhẹ thì lời giải thích có giữ không | 0,61 | 0,04 |

- **Nhận xét**: ổn định hơn hẳn ngẫu nhiên, nhưng fidelity chỉ nhỉnh hơn một chút.
- **Lỗi đã sửa**: khi chạy nhiều đồ thị cùng lúc cho nhanh, hàm phạt của thư viện bị nhân lên theo số đồ thị, làm mọi trọng số co về đều nhau. Sửa bằng cách chia hệ số phạt cho số đồ thị. Kiểm chứng: `scripts/check_batched_explainer.py`.

### 7.2. Centrality và PageRank

- **Centrality (độ trung tâm)**: con số cho biết một đỉnh "nằm giữa" mạng tới đâu.
- **PageRank**: một loại centrality. Cầu thủ có điểm cao nếu nhận nhiều đường chuyền từ những cầu thủ cũng có điểm cao. Thực tế nó đo ai là trạm trung chuyển bóng, nên trung vệ và tiền vệ trụ thường cao nhất.
- **Điểm yếu**: gần như không liên quan tới tạo cơ hội. Tương quan với xG + xA chỉ 0,09 trên test.

### 7.3. Thí nghiệm kết hợp và α* = 0

Ý tưởng ban đầu của đồ án (tên cũ: Hybrid Centrality):

```
Điểm = α × PageRank + (1 − α) × điểm GNNExplainer
```

- **α** là tỉ lệ pha trộn, từ 0 đến 1.
- **α\*** là giá trị α tốt nhất, tìm bằng cách thử 0; 0,05; 0,10; ... ; 1 trên tập val.
- **Kết quả: α\* = 0.** Tức là tốt nhất khi bỏ hẳn PageRank. Tương quan trên val giảm đều khi tăng α: 0,642 (α = 0), 0,430 (α = 0,5), 0,168 (α = 1).
- **Ý nghĩa**: PageRank không bổ sung thông tin về đóng góp tấn công. Phép kết hợp vô ích, nên đồ án bỏ hướng này.

Còn một vấn đề nữa: trọng số GNNExplainer không có đơn vị và không cộng lại thành dự đoán. Muốn đổi sang điểm cầu thủ phải tự đặt quy tắc. Hai lý do này dẫn tới Shapley.

---

## 8. Giá trị Shapley, đóng góp chính

Ví dụ tính tay với 3 cầu thủ nằm ở `docs/HOC_NHANH_SHAPLEY.md`, nên đọc file đó ngay sau phần này.

### 8.1. Ý tưởng

Coi mỗi pha bóng là một **trò chơi hợp tác**: các cầu thủ cùng nhau tạo ra một kết quả chung (xác suất có sút), giờ phải chia kết quả đó cho từng người.

Cách chia của Shapley: tưởng tượng các cầu thủ lần lượt bước vào pha bóng theo một thứ tự. Mỗi người được ghi công bằng mức xác suất tăng thêm lúc họ bước vào. Làm vậy với **mọi thứ tự có thể**, rồi lấy trung bình.

### 8.2. Ký hiệu

| Ký hiệu | Đọc là | Nghĩa |
|---|---|---|
| **N** | tập N | tất cả cầu thủ của pha bóng |
| **n** | n | số cầu thủ, nhiều nhất 11 |
| **S** | tập S | một nhóm con cầu thủ |
| **v(S)** | giá trị của S | xác suất GNN dự đoán khi chỉ còn nhóm S |
| **v(N)** | | dự đoán khi đủ mọi người, bằng ŷ |
| **v(∅)** | giá trị tập rỗng | dự đoán khi chưa có ai, gọi là mức nền |
| **φ_i** | phi i | giá trị Shapley của cầu thủ i |
| **ŷ** | y mũ | xác suất mô hình dự đoán |

Công thức:

```
φ_i = Σ  |S|! · (n − |S| − 1)! / n!  ·  ( v(S ∪ {i}) − v(S) )
      S không chứa i
```

Đọc bằng lời: với mọi nhóm S không có cầu thủ i, xem thêm i vào thì giá trị tăng bao nhiêu, rồi lấy trung bình có trọng số.

### 8.3. Bốn điều cần hiểu

**Tính chất cộng đủ**: Σφ = ŷ − v(∅). Tổng phần của mọi cầu thủ bằng đúng dự đoán trừ mức nền. Trong dự án, sai lệch lớn nhất là 2·10⁻¹⁶, tức bằng 0 về mặt tính toán.

**Tính chính xác, không lấy mẫu**: với n cầu thủ có 2ⁿ nhóm con. Thông thường con số này quá lớn nên phải ước lượng. Ở đây n nhiều nhất 11 nên 2ⁿ nhiều nhất 2.048, tính hết được. Cả Euro 2024 cần chạy mô hình 991.868 lần, xong trong vài phút.

**Hàm giá trị, tức "chỉ còn nhóm S" nghĩa là gì**: có hai cách hiểu, dự án thử cả hai:

| Cách | Làm gì với cầu thủ vắng mặt | Tương quan trên val |
|---|---|---|
| Xoá cầu thủ | bỏ hẳn khỏi đồ thị | 0,401 |
| **Thay bằng trung bình** | giữ chỗ, thay bằng một cầu thủ "trung bình" | **0,644** |

Val chọn cách thay bằng trung bình. Xoá hẳn tạo ra những đồ thị mô hình chưa từng thấy lúc học, nên kết quả kém.

**Không huấn luyện lại**: Shapley chỉ chạy mô hình GAT đã có trên các nhóm con.

### 8.4. Ví dụ thật

Tây Ban Nha gặp Croatia, bàn thắng của Fabián Ruiz. Mô hình cho pha này 0,719.

| Cầu thủ | Giá trị Shapley |
|---|---|
| Fabián Ruiz | +0,441 |
| Pedri | +0,091 |
| Marc Cucurella | +0,063 |
| Lamine Yamal | +0,061 |
| Nico Williams | +0,049 |
| Mức nền | 0,013 |
| **Tổng** | **0,719** |

Ba người cuối không sút, không kiến tạo, vẫn được ghi phần triển khai bóng. Giá trị Shapley có thể **âm**: nghĩa là theo mô hình, phần tham gia của người đó làm pha bóng kém nguy hiểm đi.

### 8.5. Điểm cầu thủ

Điểm của một cầu thủ trong một trận bằng tổng φ của họ qua mọi pha bóng. Xếp hạng cả giải Euro 2024:

| Hạng | Cầu thủ | Điểm Shapley | Hạng theo xG + xA |
|---|---|---|---|
| 1 | Nico Williams | 22,7 | 11 |
| 2 | Kylian Mbappé | 21,2 | 5 |
| 3 | Memphis Depay | 19,2 | 6 |
| 4 | Toni Kroos | 18,1 | 59 |
| 5 | Lamine Yamal | 16,8 | 3 |

Kroos là ví dụ dễ nhớ: ít sút, ít chuyền quyết định, nhưng rất nhiều pha tấn công của Đức đi qua chân anh.

Nằm ở: `src/xai_football/explain/shapley.py`, `scripts/11_shapley.py`.

---

## 9. Kiểm chứng và kết quả

### 9.1. Các chỉ số dùng để so

| Chỉ số | Nghĩa |
|---|---|
| **xG** | bàn thắng kỳ vọng: xác suất một cú sút thành bàn |
| **xA** | kiến tạo kỳ vọng: xG của cú sút mà đường chuyền tạo ra |
| **xG + xA** | thước đo chính của đồ án. Chỉ ghi công người sút và người chuyền cuối |
| **xGChain** | cộng xG của pha bóng cho **mọi** người tham gia, chia đều |
| **xGBuildup** | như xGChain nhưng bỏ người sút và người chuyền cuối, chỉ còn người triển khai |
| **Mỗi 90 phút** | chia điểm cho số phút thi đấu rồi nhân 90, để so công bằng người đá nhiều với người đá ít |
| **Đội-trận** | một đội trong một trận, đơn vị để tính tương quan |

### 9.2. Từ vựng thống kê

| Từ | Nghĩa |
|---|---|
| **Spearman ρ** | hai bảng xếp hạng giống nhau tới đâu. 1 là giống hệt, 0 là không liên quan, âm là ngược nhau |
| **p-value (p)** | xác suất thấy khác biệt như vậy nếu thực ra hai cách không khác nhau. p < 0,05 mới gọi là khác biệt có ý nghĩa thống kê |
| **Wilcoxon ghép cặp** | phép kiểm định so hai cách chấm trên cùng các đội-trận |
| **Bootstrap, CI 95%** | lấy mẫu lại nhiều lần để ra khoảng tin cậy: giá trị thật nhiều khả năng nằm trong khoảng này |
| **Độ ổn định hai nửa** | tính điểm cầu thủ ở các trận lẻ và ở các trận chẵn rồi so hai bảng xếp hạng. Cao nghĩa là chỉ số đo được thứ gì đó thật của cầu thủ |

### 9.3. Kết quả chính

Tương quan Spearman với xG + xA:

| Cách chấm | Test Euro (14 đội-trận) | World Cup (127 đội-trận) |
|---|---|---|
| **Shapley** | **0,627** | **0,562** |
| GNNExplainer | 0,563 | 0,539 |
| xGChain | 0,462 | 0,537 |
| VAEP-lite | 0,315 | 0,235 |
| xT | 0,198 | 0,291 |
| PageRank | 0,091 | 0,103 |

Shapley cao nhất trong bảng, nhưng so với GNNExplainer thì **khác biệt chưa có ý nghĩa thống kê** (p = 0,90 và 0,34). Không được nói Shapley "thắng" GNNExplainer về tương quan.

### 9.4. Bốn phép đối chứng (bước 14 đến 17)

**Đối chứng 1: có cần GNN không? (TreeSHAP trên VAEP-lite)**

VAEP-lite dự đoán tốt hơn và cũng giải thích được bằng TreeSHAP (một cách tính Shapley nhanh cho mô hình cây). Vậy sao không dùng nó?

| World Cup | Shapley trên GNN | TreeSHAP trên VAEP-lite |
|---|---|---|
| Tương quan với xG + xA | 0,562 | 0,598 (ngang nhau, p = 0,07) |
| Cầu thủ tham gia nhận đúng 0 điểm | 0% | 60% |
| Phần điểm cho người không sút, không chuyền quyết định | 31% | 3% |

Lý do: VAEP-lite chỉ nhìn 3 hành động gần nhất, nên công chỉ đến tối đa 3 người chạm bóng cuối. Nó tương quan cao với xG + xA vì xG + xA cũng chỉ ghi đúng những người đó.

**Đối chứng 2: có cần xét mọi nhóm con không?**

Hai cách chấm đơn giản hơn trên cùng GNN:

| Cách | Công thức | Tổng điểm so với dự đoán |
|---|---|---|
| Bỏ từng người | v(N) − v(N không có i) | 69%, bỏ sót |
| Từng người một mình | v({i}) − v(∅) | 130%, đếm trùng |
| **Shapley** | trung bình qua mọi nhóm | **100%** |

**Đối chứng 3: tương tác giữa hai cầu thủ**

Chỉ số tương tác I_ij đo: có cả hai người thì xác suất tăng nhiều hơn hay ít hơn tổng của từng người.

- Dương: hai người bổ trợ nhau.
- Âm: hai người thay thế được cho nhau.

Kết quả: cặp (người kiến tạo, người sút) có tương tác **âm** ở hơn 80% pha bóng. Với mô hình, có một trong hai người ở gần khung thành là đã biết pha bóng nguy hiểm. Điều này giải thích vì sao "bỏ từng người" chấm thấp chính những người kết thúc.

**Đối chứng 4: đổi lần huấn luyện có đổi kết quả không?**

Tính lại Shapley trên mô hình seed 43 và 44. Xếp hạng cầu thủ cả giải giữa các seed giống nhau ở mức 0,96 đến 0,98.

### 9.5. Bảng nhiều tiêu chí (World Cup)

| Cách chấm | ρ xG + xA | ρ người triển khai | Ổn định | Tổng / dự đoán |
|---|---|---|---|---|
| **Shapley** | 0,562 | 0,278 | 0,78 | 100% |
| Bỏ từng người | 0,297 | 0,266 | 0,50 | 69% |
| Từng người một mình | 0,632 | 0,235 | 0,85 | 130% |
| GNNExplainer | 0,539 | 0,396 | 0,65 | không áp dụng |
| TreeSHAP trên VAEP-lite | 0,598 | −0,022 | 0,62 | không áp dụng |
| xGChain | 0,537 | không áp dụng | 0,17 | không áp dụng |
| PageRank | 0,103 | 0,430 | 0,77 | không áp dụng |

"ρ người triển khai" là tương quan với xGBuildup, chỉ tính trên những cầu thủ có xG + xA = 0.

### 9.6. Kết luận phải thuộc

**Shapley không đứng đầu ở tiêu chí tương quan nào.** Cách "từng người một mình" tương quan với xG + xA cao hơn; GNNExplainer và PageRank phân biệt người triển khai tốt hơn.

**Giá trị của Shapley là hai điều cùng lúc:**

1. Là phép chia đúng nghĩa: cộng đủ 100% dự đoán, và chấm mọi cầu thủ tham gia.
2. Không yếu rõ ở tiêu chí nào, trong khi mỗi cách khác đều có một chỗ yếu.

Thêm vào đó, điểm Shapley giữ nguyên khi đổi seed, và khi bỏ cầu thủ có Shapley cao nhất thì dự đoán giảm 0,102 (bỏ theo GNNExplainer chỉ giảm 0,033, gần bằng chọn ngẫu nhiên 0,029).

---

## 10. Câu hỏi dễ gặp và cách trả lời

**Dự án của em làm gì?**
Chia xác suất dẫn đến cú sút của một pha bóng cho từng cầu thủ tham gia, bằng giá trị Shapley tính trên một mô hình GNN, rồi kiểm chứng điểm số thu được.

**Sao không dùng mô hình dự đoán tốt nhất (VAEP-lite)?**
Em đã thử giải thích nó bằng TreeSHAP. Tương quan với xG + xA ngang Shapley, nhưng VAEP-lite chỉ nhìn 3 hành động cuối nên 60% cầu thủ tham gia nhận 0 điểm. GNN nhận cả tập cầu thủ làm đầu vào nên chia được cho mọi người.

**Shapley hơn gì khi tương quan không vượt trội?**
Nó không hơn về tương quan. Nó trung thành với mô hình hơn GNNExplainer (Deletion AUC 0,679 so với 0,698 và 0,753, bước 22), ổn định hơn khi chạy lại và khi đầu vào bị nhiễu, cộng đủ thành dự đoán (Integrated Gradients cũng cộng đủ) và chấm mọi cầu thủ; nó thua GNNExplainer ở việc nhận ra người triển khai bóng.

**Sao bỏ Hybrid Centrality?**
Dò α trên val ra α* = 0, tức PageRank không bổ sung gì. Và trọng số GNNExplainer không cộng thành dự đoán.

**Vì sao tính chính xác được?**
Mỗi pha bóng nhiều nhất 11 cầu thủ, tức nhiều nhất 2.048 nhóm con, chạy hết được.

**Rò rỉ nhãn là gì, sửa thế nào?**
Pha không sút gần như luôn kết thúc bằng hành động hỏng, nên mô hình đoán được đáp án từ cách pha bóng kết thúc. Sửa bằng cắt đối xứng: bỏ hành động hỏng ở cuối của cả hai loại pha bóng.

**Shapley có phải quan hệ nhân quả không?**
Không. Nó đo cầu thủ quan trọng thế nào **đối với mô hình**. Mô hình sai thì phần chia cũng sai theo.

**Vì sao hậu vệ và thủ môn xếp thấp?**
Mô hình đoán khả năng dẫn đến cú sút, nên chỉ đo đóng góp tấn công.

**Hạn chế lớn nhất?**
Tập test chỉ 7 trận; chỉ đo cầu thủ có chạm bóng; GAT dự đoán kém VAEP-lite; lời giải thích cho một pha bóng cụ thể phụ thuộc vào mô hình nhiều hơn điểm tổng hợp.

**Khác gì khoá luận cùng hướng?**
Khoá luận so các kiến trúc GNN, giải thích ở mức đường chuyền, và xây chỉ số trung tâm lai theo mùa trên Premier League. Đồ án này chia xác suất từng pha bóng cho từng cầu thủ bằng Shapley trên Euro 2024.

---

## 11. Bảng tra ký hiệu

| Ký hiệu | Nghĩa |
|---|---|
| y | nhãn thật: 1 nếu pha bóng có sút |
| ŷ | xác suất mô hình dự đoán |
| φ, φ_i | giá trị Shapley (của cầu thủ i) |
| v(S) | dự đoán khi chỉ còn nhóm cầu thủ S |
| v(∅) | mức nền, khi chưa có cầu thủ nào |
| N, n | tập mọi cầu thủ của pha bóng, và số lượng |
| I_ij | chỉ số tương tác giữa cầu thủ i và j |
| α, α* | tỉ lệ pha trộn PageRank, và giá trị tốt nhất |
| ρ | tương quan hạng Spearman |
| p | p-value |
| w_e | trọng số GNNExplainer của một đường chuyền |
| Σ | tổng |
| 2ⁿ | số nhóm con của n cầu thủ |

---

## 12. Bản đồ thư mục

```
config.yaml, config_wc2022.yaml   tham số của Euro 2024 và World Cup 2022
data/                             dữ liệu thô và đã xử lý (không đưa lên git)
src/xai_football/                 mã nguồn chính
  data/          tải dữ liệu, tiền xử lý, cắt đối xứng
  baselines/     xT, VAEP-lite
  graphs/        dựng đồ thị pha bóng, mạng chuyền bóng cả trận
  models/        GCN, GAT, huấn luyện
  explain/       GNNExplainer, Shapley, tương tác
  credit.py      xGChain, kiểm định, độ ổn định
  hybrid.py      phép kết hợp với centrality (hướng cũ)
scripts/                          17 bước chạy tuần tự, make_report.py
tests/                            kiểm thử tự động
outputs/                          mọi kết quả (bảng csv, hình, mô hình)
  shapley/       kết quả Shapley và các đối chứng của Euro
  wc2022/        kết quả của World Cup
docs/                             tài liệu
```

Các file kết quả hay cần mở:

| File | Chứa gì |
|---|---|
| `outputs/model_comparison.csv` | bảng dự đoán của 4 mô hình |
| `outputs/shapley/credit_comparison.csv` | tương quan với xG + xA của mọi cách chấm |
| `outputs/shapley/credit_profile.csv` | bảng nhiều tiêu chí |
| `outputs/shapley/season_ranking.csv` | xếp hạng cầu thủ cả giải |
| `outputs/shapley/waterfall_*.png` | hình chia công của ba pha bóng |
| `outputs/leak_check.csv` | kiểm chứng rò rỉ nhãn |

---

## 13. Đọc gì tiếp

1. `docs/HOC_NHANH_SHAPLEY.md`: ví dụ tính Shapley bằng tay và bộ câu hỏi của thầy.
2. `BaoCaoTienDo_25-11-2026.docx`: bản trả lời hai góp ý của thầy.
3. `BaoCaoTongKet_XAI_GNN.docx`: báo cáo đầy đủ.
4. `docs/DESIGN.md`: chi tiết kỹ thuật, chỉ cần khi muốn sửa code.
