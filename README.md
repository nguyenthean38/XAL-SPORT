# XAI cho mạng chuyền bóng – định giá cầu thủ bằng giá trị Shapley trên GNN

Đồ án CNTT, Khoa CNTT – ĐH Tôn Đức Thắng. GVHD: TS. Lê Văn Vang.

Đề tài: *Giải thích dự đoán của mạng nơ-ron đồ thị trên mạng chuyền bóng để đánh giá
đóng góp tấn công của cầu thủ bóng đá* (EN: *Explaining Graph Neural Network Predictions
on Passing Networks to Evaluate Football Players' Attacking Contributions*), cụ thể hoá từ
hướng chung "Hệ thống trí tuệ nhân tạo có thể giải thích (XAI) trong bài toán đánh giá và
khám phá tri thức thể thao". Thiết kế chi tiết và hợp đồng giao diện giữa các bước:
`docs/DESIGN.md`.

## Pipeline

Mười ba bước chạy tuần tự, mỗi bước là một script trong `scripts/`. Chỉ bước 07 có huấn luyện mô hình; bước 11
dùng lại mô hình GAT của bước 07 và chỉ chạy suy luận. Phần riêng của đồ án là các bước 11 → 13.

```mermaid
flowchart TD
    S01["01 · Tải StatsBomb Open Data<br/>Euro 2024"] --> S02["02 · Tiền xử lý<br/>gom possession, gắn nhãn có sút,<br/>cắt đối xứng, chia theo trận"]
    S02 --> S03["03 · Baseline xT"]
    S02 --> S04["04 · Mạng chuyền bóng cả trận<br/>PageRank và 4 centrality khác"]
    S02 --> S06["06 · Baseline VAEP-lite"]
    S02 --> S05["05 · Possession → đồ thị<br/>cầu thủ = đỉnh, đường chuyền = cạnh"]
    S05 --> S07["07 · Huấn luyện GCN / GAT<br/>3 seed, dự đoán possession có sút"]
    S07 --> S08["08 · GNNExplainer<br/>trọng số từng đường chuyền"]
    S08 --> S09["09 · Thí nghiệm ban đầu<br/>α·PageRank + (1−α)·điểm GNNExplainer<br/>kết quả α* = 0"]
    S04 --> S09
    S07 --> S11["11 · SHAPLEY CHÍNH XÁC<br/>duyệt 2^n nhóm con cầu thủ mỗi possession<br/>Σφ = ŷ − v(∅)"]
    S11 --> S12["12 · So sánh các cách ghi công<br/>tương quan xG + xA, độ ổn định,<br/>xoá cầu thủ, hình chia công"]
    S03 --> S12
    S06 --> S12
    S09 --> S12
    S12 --> S13["13 · Đối chiếu Đội hình tiêu biểu<br/>UEFA EURO 2024"]
    S12 --> REP["make_report · Báo cáo Word<br/>mọi số liệu đọc từ outputs/"]
    S07 --> S10["10 · World Cup 2022<br/>mô hình Euro, không tinh chỉnh"]
    S10 --> S11
    classDef main fill:#1F7A5C,stroke:#0F3D2E,color:#ffffff;
    class S11,S12,S13 main;
```

| Bước | Script | Làm gì | Kết quả |
|---|---|---|---|
| 01 | `01_download_data.py` | Tải dữ liệu sự kiện StatsBomb (Euro 2024) | `data/raw/` |
| 02 | `02_preprocess.py` | Chuẩn hoá toạ độ, gom possession, gắn nhãn có sút, cắt đối xứng, chia train/val/test theo trận | `data/processed/` |
| 03 | `03_baseline_xt.py` | Baseline Expected Threat | `outputs/xt_*` |
| 04 | `04_passing_network.py` | Mạng chuyền bóng cả trận + 5 centrality | `outputs/centrality_*` |
| 05 | `05_build_graphs.py` | Mỗi possession thành một đồ thị PyG | `data/processed/graphs/*.pt` |
| 06 | `06_baseline_vaep.py` | Baseline VAEP rút gọn | `outputs/vaep_*` |
| 07 | `07_train_gnn.py` | Huấn luyện GCN và GAT (3 seed), bảng benchmark | `outputs/models/`, `model_comparison.csv` |
| 08 | `08_explain.py` | GNNExplainer: trọng số từng đường chuyền, fidelity / sparsity / stability | `outputs/explanations/` |
| 09 | `09_hybrid_centrality.py` | Thí nghiệm ban đầu: kết hợp PageRank với điểm GNNExplainer, dò α trên validation | `outputs/hc_*` |
| 10 | `10_generalize.py` | Chạy mô hình Euro trên World Cup 2022 | `outputs/wc2022/` |
| **11** | `11_shapley.py` | **Giá trị Shapley chính xác của từng cầu thủ** trong từng possession, cộng thành điểm theo trận | `outputs/shapley/player_shapley_*.parquet` |
| **12** | `12_compare_credit.py` | So Shapley với GNNExplainer, PageRank, xT, VAEP, xGChain, xGBuildup; độ ổn định; xoá cầu thủ | `outputs/shapley/*.csv`, `waterfall_*.png` |
| **13** | `13_sanity_check.py` | Xếp hạng cả giải, đối chiếu Đội hình tiêu biểu UEFA | `outputs/shapley/season_ranking.csv` |
| — | `make_report.py` | Dựng báo cáo Word từ các file kết quả | `BaoCaoTongKet_XAI_GNN.docx` |

Ví dụ đầu ra của bước 12: xác suất dẫn đến cú sút của một pha bóng được chia cho từng cầu thủ, các phần cộng lại
đúng bằng dự đoán của GNN (bàn thắng của Fabián Ruiz, Tây Ban Nha – Croatia, Euro 2024).

![Chia công theo Shapley cho một possession dẫn đến bàn thắng](docs/img/waterfall_3930160_54.png)

Thư mục `data/` và `outputs/` không nằm trong repo (dữ liệu tải lại bằng bước 01, kết quả sinh lại bằng cách chạy
các bước theo thứ tự).

## Cài đặt

```powershell
pip install -r requirements.txt
```

## Chạy (Windows: luôn thêm `-X utf8`)

```powershell
python -X utf8 scripts/01_download_data.py    # tải StatsBomb Open Data (Euro 2024) -> data/raw
python -X utf8 scripts/02_preprocess.py       # 5 hàm tiền xử lý + cắt đối xứng possession -> data/processed
python -X utf8 scripts/03_baseline_xt.py      # baseline xT -> outputs/xt_*
python -X utf8 scripts/04_passing_network.py  # mạng chuyền bóng + 5 centrality -> outputs/centrality_*
python -X utf8 scripts/05_build_graphs.py     # possession -> đồ thị PyG -> data/processed/graphs/*.pt
python -X utf8 scripts/06_baseline_vaep.py    # baseline VAEP-lite -> outputs/vaep_*
python -X utf8 scripts/07_train_gnn.py        # GCN / GAT (3 seed) + bảng benchmark -> outputs/models, model_comparison.csv
python -X utf8 scripts/08_explain.py          # GNNExplainer -> outputs/explanations/*, explanation_metrics_*.csv
python -X utf8 scripts/09_hybrid_centrality.py# thí nghiệm ban đầu: α·PageRank + (1−α)·điểm GNNExplainer, grid search α -> outputs/hc_*
python -X utf8 scripts/10_generalize.py       # kiểm tra tổng quát hoá trên World Cup 2022 -> outputs/wc2022/generalization.csv
python -X utf8 scripts/11_shapley.py          # Shapley chính xác của cầu thủ (2 hàm giá trị) + điểm theo trận -> outputs/shapley/
python -X utf8 scripts/12_compare_credit.py   # so với GNNExplainer, PageRank, xT, VAEP, xGChain, xGBuildup; ổn định; xoá cầu thủ; hình thác nước
python -X utf8 scripts/13_sanity_check.py     # đối chiếu với Đội hình tiêu biểu UEFA EURO 2024
python -X utf8 scripts/11_shapley.py config_wc2022.yaml --source-config config.yaml         # Shapley trên World Cup 2022, mô hình Euro
python -X utf8 scripts/12_compare_credit.py config_wc2022.yaml --source-config config.yaml  # -> outputs/wc2022/shapley/
python -X utf8 scripts/check_cut_leak.py          # kiểm chứng rò rỉ nhãn theo cách cắt -> outputs/leak_check.csv
python -X utf8 scripts/check_batched_explainer.py # kiểm chứng giải thích theo lô vs đơn lẻ -> outputs/explanations/batched_vs_single_gat.csv
python -X utf8 -m pytest tests -q             # kiểm thử
```

Mọi script nhận file config làm tham số 1 (mặc định `config.yaml`). Giải thứ hai dùng
`config_wc2022.yaml` (chạy 01 → 06 với config này trước khi chạy 10). Bước 11 không huấn luyện gì thêm: nó dùng
`outputs/models/gat_seed42.pt` của bước 07. Nếu chạy quá lâu, chia nhỏ bằng `--part K/N` rồi ghép bằng `--from-parts N`.

## Định nghĩa bài toán và lưu ý về rò rỉ nhãn

* **Bài toán dự đoán**: mỗi possession (chuỗi hành động liên tục của một đội) → nhãn
  `y = 1` nếu đội giữ bóng có ít nhất một cú sút. Đặc trưng chỉ dùng sự kiện có
  `index < cut_index`.
* **Cắt đối xứng (`preprocess.symmetric_cut: true`)**: bỏ cú sút **và** mọi hành động thất
  bại ở cuối possession, ở cả hai lớp, nên mọi possession đều kết thúc bằng một hành động
  thành công. Nếu chỉ cắt trước cú sút (cách cũ), possession không sút hầu như luôn kết
  thúc bằng hành động thất bại → chỉ riêng "hành động cuối thất bại?" đã cho AUC 0.906 và
  VAEP-lite đạt AUC 0.98 giả tạo. Sau khi sửa, kiểm tra cho AUC 0.50. Chi tiết: `docs/DESIGN.md` §1b.
* **Bài toán đánh giá cầu thủ (đóng góp chính)**: mỗi possession là một trò chơi hợp tác, người chơi là các cầu
  thủ (đỉnh), giá trị `v(S)` là xác suất GAT dự đoán khi chỉ còn nhóm `S`. Vì mỗi possession có nhiều nhất 11 cầu
  thủ nên duyệt hết `2^n` nhóm con và tính giá trị Shapley **chính xác**: `Σ φ_i = ŷ − v(∅)`. Điểm cầu thủ theo trận
  là tổng `φ` qua các possession. Hai hàm giá trị (xoá cầu thủ / thay bằng trung bình) × hai đường cơ sở; biến thể
  kết luận chọn trên validation theo Spearman với xG + xA.
* **Thí nghiệm ban đầu**: `K_α = α·PageRank_norm + (1−α)·XAI_norm` với XAI_norm suy từ trọng số cạnh GNNExplainer;
  α* = 0 trên validation, tức centrality không bổ sung thông tin. Giữ lại làm phương pháp so sánh.

## Cấu trúc

```
src/xai_football/
  config.py                 đọc config.yaml, seed
  data/extract.py           extract_events() – tải & cache sự kiện theo trận
  data/preprocess.py        normalize_coordinates(), handle_missing_values(), label_target() (+cut_index), split_by_match()
  data/possessions.py       cut_bound(), iter_possessions(), xG+xA / số phút / vị trí cầu thủ theo trận
  baselines/xt.py           Expected Threat (Markov 12x8)
  baselines/vaep_lite.py    định giá hành động kiểu VAEP (HistGradientBoosting, P(sút trong 10 hành động))
  graphs/passing_network.py mạng chuyền bóng cả trận + 5 centrality, chuẩn hoá nội bộ đội
  graphs/possession_graph.py possession -> đồ thị PyG (18 đặc trưng đỉnh, 9 cạnh, 17 đồ thị)
  models/gnn.py             GraphClassifier (GCN / GATv2), chuẩn hoá, lưu/nạp, dự đoán
  explain/metrics.py        fidelity+/−, sparsity, stability, baseline ngẫu nhiên
  explain/gnn_explainer.py  GNNExplainer theo lô (đã sửa hàm mục tiêu), mask cạnh -> cầu thủ
  explain/shapley.py        Shapley chính xác: bảng v(S) cho 2^n nhóm con, hai hàm giá trị, kiểm tra tính hiệu quả
  credit.py                 xGChain / xGBuildup, kiểm định ghép cặp, độ ổn định hai nửa, phép thử xoá cầu thủ
  hybrid.py                 điểm cầu thủ từ GNNExplainer, phép kết hợp tuyến tính với centrality, grid search α
scripts/                    các bước chạy tuần tự 01 → 13
tests/                      pytest
outputs/                    kết quả (csv, png, models)
docs/DESIGN.md              thiết kế & hợp đồng giao diện
```

## Kết quả chính (Euro 2024, 51 trận; tập test = 7 trận)

| Mốc | Kết quả |
|---|---|
| Dữ liệu | 187,924 sự kiện, 7,180 possession (15.7% có sút), 6,753 đồ thị possession, split theo trận 36/8/7 |
| Dự đoán possession → sút (880 possession test có đồ thị), AUC-ROC / AUC-PR | xT 0.893 / 0.501 · VAEP-lite 0.951 / 0.787 · GCN 0.857 / 0.515 · **GAT 0.893 / 0.605** (3 seed) |
| Giải thích GNNExplainer (GAT, test; theo lô đã sửa hàm mục tiêu) | fidelity+ 0.055 vs ngẫu nhiên 0.044; fidelity− 0.038 vs 0.045; sparsity 0.75; stability Spearman 0.61 vs 0.04 |
| Centrality thuần – Spearman với xG+xA | 0.07–0.22 (PageRank cao nhất 0.216) |
| Thí nghiệm ban đầu: α·PageRank + (1−α)·điểm GNNExplainer, α chọn trên val | **α* = 0** với nhãn xG+xA → chỉ còn điểm GNNExplainer; ρ test = 0.563 so với PageRank 0.091, xT 0.159, VAEP-lite 0.335 (đều p < 0.01) |
| Đối chứng explainer | mask đều ρ = 0.390, Σŷ ρ = 0.380 → trọng số cạnh GNNExplainer **đóng góp thực** (+0.17, p = 0.004) |
| Tổng quát hoá World Cup 2022 (không tinh chỉnh) | GAT AUC-ROC 0.915 / AUC-PR 0.625; điểm GNNExplainer ρ = 0.532 so với PageRank 0.102, xT 0.283 |
| **Shapley chính xác** (GAT seed 42, không huấn luyện lại) | 6,753 đồ thị, 991,868 nhóm con mỗi hàm giá trị; sai lệch tính hiệu quả lớn nhất 2e-16; v(N) khớp ŷ bước 07 tới 2e-7 |
| Chọn biến thể trên val | "thay bằng trung bình" ρ val 0.644 (đường cơ sở tỉ lệ nền 0.615); "xoá cầu thủ" 0.401 / 0.511 (đồ thị con ngoài phân phối huấn luyện) |
| Shapley – Spearman với xG+xA, test (14 đội-trận) | **0.627**; GNNExplainer 0.563 (hiệu +0.064, p = 0.90, **chưa** có ý nghĩa); xGChain 0.462 (p = 0.017); xGBuildup 0.176, VAEP-lite 0.335, xT 0.159, PageRank 0.091 (đều p < 0.001) |
| Shapley – World Cup 2022 (127 đội-trận, mô hình Euro) | **0.556**; GNNExplainer 0.532 (p = 0.33); xGChain 0.557 (p = 0.92); xGBuildup 0.239, xT 0.283, VAEP-lite 0.244, PageRank 0.102 (đều p < 0.001) |
| Độ ổn định (trận lẻ vs trận chẵn, cầu thủ ≥ 4 trận, điểm / 90 phút) | Shapley **0.84** (WC 0.78); GNNExplainer 0.65 (0.63); PageRank 0.71; xG+xA 0.65; xGChain 0.32; xGBuildup 0.22 |
| Xoá cầu thủ quan trọng nhất (test, mức giảm ŷ) | theo Shapley **0.102**; theo GNNExplainer 0.033; ngẫu nhiên 0.029; tối đa có thể 0.106 |
| Đội hình tiêu biểu UEFA EURO 2024 (10 cầu thủ ngoài khung thành, trong nhóm 25% đầu của tuyến) | Shapley 9/10; GNNExplainer 6; xG+xA 6; xGChain 9; xGBuildup 10 |

Lưu ý kỹ thuật: khi giải thích theo lô, phải chia hệ số `edge_size` của GNNExplainer cho số đồ thị trong lô
(xem `explain/gnn_explainer.explain_batch`); nếu không mask co về đều và explainer trông như vô dụng.

Báo cáo tổng kết: `python -X utf8 scripts/make_report.py` → `BaoCaoTongKet_XAI_GNN.docx` (mọi số liệu đọc từ `outputs/`).
Các báo cáo tiến độ tuần: `BaoCaoTienDo_*.docx`, `report_01_09.docx`.
