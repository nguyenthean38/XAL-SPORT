# XAI cho mạng chuyền bóng – định giá cầu thủ bằng giá trị Shapley trên GNN

Đồ án CNTT, Khoa CNTT – ĐH Tôn Đức Thắng. GVHD: TS. Lê Văn Vang.

Đề tài: *Giải thích dự đoán của mạng nơ-ron đồ thị trên mạng chuyền bóng để đánh giá
đóng góp tấn công của cầu thủ bóng đá* (EN: *Explaining Graph Neural Network Predictions
on Passing Networks to Evaluate Football Players' Attacking Contributions*), cụ thể hoá từ
hướng chung "Hệ thống trí tuệ nhân tạo có thể giải thích (XAI) trong bài toán đánh giá và
khám phá tri thức thể thao". Thiết kế chi tiết và hợp đồng giao diện giữa các bước:
`docs/DESIGN.md`.

## Pipeline

Mười chín bước chạy tuần tự, mỗi bước là một script trong `scripts/`. Chỉ bước 07 có huấn luyện GNN; từ bước 11 trở đi
chỉ dùng lại các mô hình GAT của bước 07 và chạy suy luận. Phần riêng của đồ án là các bước 11 → 17; bước 18 kiểm thử đầy đủ
trên World Cup 2022 và bước 19 xuất dữ liệu cho trang web trong `web/`.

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
    S06 --> S14["14 · Đối chứng: TreeSHAP trên VAEP-lite<br/>quy về cầu thủ"]
    S11 --> S15["15 · Tương tác Shapley giữa hai cầu thủ<br/>bỏ-một-người, một mình"]
    S07 --> S16["16 · Shapley trên GAT seed 43, 44<br/>độ vững theo lần huấn luyện"]
    S12 --> S17["17 · Hồ sơ nhiều tiêu chí<br/>của mọi cách ghi công"]
    S14 --> S17
    S15 --> S17
    S17 --> REP["make_report · Báo cáo Word<br/>mọi số liệu đọc từ outputs/"]
    S07 --> S10["10 · World Cup 2022<br/>mô hình Euro, không tinh chỉnh"]
    S10 --> S11
    S17 --> S18["18 · Kiểm thử đầy đủ trên World Cup 2022<br/>chạy lại từ checkpoint, đối chiếu số đã lưu"]
    S10 --> S18
    S18 --> S19["19 · Xuất dữ liệu"] --> WEB["web/ · Trang web tương tác"]
    classDef main fill:#1F7A5C,stroke:#0F3D2E,color:#ffffff;
    class S11,S12,S13,S14,S15,S16,S17,S18 main;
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
| **13** | `13_sanity_check.py` | Xếp hạng cả giải, đối chiếu Đội hình tiêu biểu UEFA (Euro) hoặc giải thưởng cá nhân của FIFA (World Cup) | `outputs/shapley/season_ranking.csv` |
| **14** | `14_vaep_treeshap.py` | Đối chứng: TreeSHAP trên VAEP-lite, quy đặc trưng về người thực hiện hành động | `outputs/shapley/vaep_shap_*.csv` |
| **15** | `15_shapley_interaction.py` | Chỉ số tương tác Shapley giữa hai cầu thủ; hai cách chấm bỏ-một-người và một mình | `outputs/shapley/interaction_*.csv`, `player_marginals.parquet` |
| **16** | `16_seed_robustness.py` | Shapley trên GAT seed 43, 44 (đã lưu), đồng thuận giữa ba seed | `outputs/shapley/seed_*.csv` |
| **17** | `17_credit_profile.py` | Hồ sơ nhiều tiêu chí của mọi cách ghi công, kiểm định ghép cặp so với Shapley | `outputs/shapley/credit_profile.csv` |
| **18** | `18_external_test.py` | Kiểm thử đầy đủ trên World Cup 2022: chạy lại suy luận từ checkpoint và đối chiếu với số đã lưu; độ đo phân loại kèm khoảng tin cậy bootstrap theo trận; bảng v(S) của mọi nhóm con; xoá cầu thủ trên mọi pha bóng; fidelity của GNNExplainer | `outputs/wc2022/full_test/` |
| **19** | `19_export_web.py` | Xuất kết quả World Cup 2022 thành dữ liệu cho trang web | `web/data/` |
| **20** | `20_graph_info_loss.py` | Đồ thị possession làm mất thông tin gì: đếm mức gộp cạnh, AUC của GAT và VAEP-lite theo mức gộp và theo số đường chuyền, mô hình cây chẩn đoán có / không có trạng thái cuối của chuỗi (không huấn luyện GNN) | `outputs/info_loss/` |
| **21** | `21_sequence_variant.py` | Dựng lại đồ thị theo bốn biến thể giữ thêm thông tin (bỏ gộp, thứ tự trên cạnh, thứ tự trên đỉnh, trạng thái cuối), huấn luyện GAT cùng siêu tham số, so dự đoán và so giá trị Shapley với mô hình trên đồ thị gộp | `outputs/sequence/`, `outputs/models/gat_<biến thể>_seed*.pt` |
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
python -X utf8 scripts/14_vaep_treeshap.py    # đối chứng TreeSHAP trên VAEP-lite (chạy dài: --stage state, rồi --stage action, rồi không cờ)
python -X utf8 scripts/15_shapley_interaction.py  # tương tác giữa hai cầu thủ, bỏ-một-người, một mình
python -X utf8 scripts/16_seed_robustness.py  # Shapley trên seed 43, 44 (chạy dài: --only-seed 43 trước)
python -X utf8 scripts/17_credit_profile.py   # hồ sơ nhiều tiêu chí (cần 12, 14, 15)
# bốn bước 14–17 chạy được cho World Cup 2022 bằng: config_wc2022.yaml --source-config config.yaml
python -X utf8 scripts/11_shapley.py config_wc2022.yaml --source-config config.yaml         # Shapley trên World Cup 2022, mô hình Euro
python -X utf8 scripts/12_compare_credit.py config_wc2022.yaml --source-config config.yaml  # -> outputs/wc2022/shapley/
python -X utf8 scripts/13_sanity_check.py config_wc2022.yaml --source-config config.yaml    # xếp hạng World Cup, đối chiếu giải thưởng FIFA
python -X utf8 scripts/18_external_test.py config_wc2022.yaml --source-config config.yaml   # kiểm thử đầy đủ trên World Cup (chạy dài: --stage predict | shapley | explainer | report)
python -X utf8 scripts/19_export_web.py config_wc2022.yaml --source-config config.yaml      # dữ liệu cho web/ ; kiểm: node web/tests/verify_data.mjs
python -X utf8 scripts/20_graph_info_loss.py      # mức gộp cạnh và ảnh hưởng tới dự đoán (cần 07, 18) -> outputs/info_loss/
python -X utf8 scripts/21_sequence_variant.py --stage build                    # đồ thị 4 biến thể -> data/processed*/graphs_<biến thể>/
python -X utf8 scripts/21_sequence_variant.py --stage train --variant agg --seed 42   # đối chứng: phải ra đúng ŷ của bước 07
python -X utf8 scripts/21_sequence_variant.py --stage train --variant seq --seed 42   # lặp cho multi | seq | seqn | end và seed 42, 43, 44
python -X utf8 scripts/21_sequence_variant.py --stage eval                     # so dự đoán với đồ thị gộp -> outputs/sequence/comparison.csv
python -X utf8 scripts/21_sequence_variant.py --stage shapley --variant seq    # (và --variant end) Shapley trên mô hình mới
python -X utf8 scripts/21_sequence_variant.py --stage agree                    # so Shapley mới với cũ -> outputs/sequence/shapley_*.csv
python -X utf8 scripts/22_explainer_benchmark.py --stage values   # rồi tune | scores | metrics | edges | stability | report -> outputs/wc2022/explainer_benchmark/
python -X utf8 scripts/23_indicator_value.py config_wc2022.yaml --source-config config.yaml   # độ phân biệt, độc lập, dự báo -> outputs/wc2022/indicator_value/
python -X utf8 scripts/22_explainer_benchmark.py --model-seed 43 --stage values   # rồi edgemask | tune | scores | metrics | report; lặp với 44
python -X utf8 scripts/24_extra_comparators.py config_wc2022.yaml --source-config config.yaml   # Shapley giới hạn (ý tưởng Cefis 2026), GStarX, điểm cầu thủ của IG và GNNExplainer đỉnh
python -X utf8 scripts/tools/verify_numbers.py                   # kiểm số bằng đường tính độc lập với pipeline
python -X utf8 scripts/tools/build_progress_01_12.py             # báo cáo 01/12: mục đích -> độ đo -> kết quả, trả lời 20 câu hỏi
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

## Trang web kết quả World Cup 2022

`web/index.html` trình bày toàn bộ kết quả kiểm thử trên World Cup 2022 (mô hình học ở Euro 2024, không tinh chỉnh). Bấm đúp để mở,
hoặc `python -m http.server 8000 --directory web` rồi vào `http://localhost:8000`. Không cần cài gì thêm, không cần mạng (trừ phông chữ).

| Trang | Nội dung |
|---|---|
| Tổng quan | Giao thức học ở Euro, thử ở World Cup; các kết quả chính; một pha bóng ví dụ |
| Dự đoán | AUC-ROC / AUC-PR của GAT, GCN, xT, VAEP-lite kèm khoảng tin cậy bootstrap theo trận; độ hiệu chỉnh; ma trận nhầm lẫn; theo vòng đấu, kiểu pha bóng, từng trận |
| Pha bóng | Chọn trận và pha bóng: đồ thị mô hình thấy vẽ trên sân, chia xác suất theo Shapley, bật / tắt từng cầu thủ để xem v(S), so năm cách chấm, ma trận tương tác |
| Cầu thủ | Xếp hạng cả giải theo mọi cách chấm, từng trận của một cầu thủ, đối chiếu giải thưởng cá nhân của FIFA |
| So sánh cách chấm | Hồ sơ nhiều tiêu chí (World Cup và Euro), xoá cầu thủ trên mọi pha bóng, độ vững theo seed, tương tác, fidelity của GNNExplainer |
| Phương pháp | Định nghĩa trò chơi, bảng đối chiếu chạy lại từ checkpoint, mã băm checkpoint, lệnh chạy lại, giới hạn |

Mọi con số trên trang đọc từ `web/data/` do bước 19 xuất ra từ `outputs/`. Trang Pha bóng nạp nguyên bảng v(S) của 2^n nhóm con
(1.133.040 giá trị cho 9.293 pha bóng) và tính lại giá trị Shapley trong trình duyệt; `node web/tests/verify_data.mjs` kiểm rằng kết quả
đó trùng với bước 11 (sai lệch < 1e-12) và bảng xếp hạng trùng với bước 13.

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
  graphs/possession_graph.py possession -> đồ thị PyG (18 đặc trưng đỉnh, 9 cạnh, 17 đồ thị); aggregate=False: mỗi đường chuyền một cạnh
  graphs/info_loss.py       đếm mức gộp của một chuỗi đường chuyền (ba mức: không lặp, lặp người chuyền, có cạnh bị gộp)
  graphs/sequence_variants.py bốn biến thể đồ thị giữ thêm thông tin: multi, seq, seqn, end (bước 21)
  models/gnn.py             GraphClassifier (GCN / GATv2), chuẩn hoá, lưu/nạp, dự đoán
  explain/metrics.py        fidelity+/−, sparsity, stability, baseline ngẫu nhiên
  explain/gnn_explainer.py  GNNExplainer theo lô (đã sửa hàm mục tiêu), mask cạnh -> cầu thủ
  explain/shapley.py        Shapley chính xác: bảng v(S) cho 2^n nhóm con, hai hàm giá trị, kiểm tra tính hiệu quả,
                            chỉ số tương tác giữa hai người chơi
  evaluation.py             độ đo của bước 18: AUC, Brier, ECE, ma trận nhầm lẫn, đường ROC / PR, bootstrap theo trận
  credit.py                 xGChain / xGBuildup, kiểm định ghép cặp, độ ổn định hai nửa và hiệu độ ổn định, phép thử xoá cầu thủ
  hybrid.py                 điểm cầu thủ từ GNNExplainer, phép kết hợp tuyến tính với centrality, grid search α
scripts/                    các bước chạy tuần tự 01 → 21
web/                        trang web tương tác (HTML + JavaScript thuần, không cần máy chủ)
tests/                      pytest
outputs/                    kết quả (csv, png, models)
docs/DESIGN.md              thiết kế & hợp đồng giao diện
```

## Kết quả chính (Euro 2024, 51 trận; tập test = 7 trận)

| Mốc | Kết quả |
|---|---|
| Dữ liệu | 187,864 sự kiện (đã bỏ 60 sự kiện của loạt sút luân lưu), 7,180 possession (15.7% có sút), 6,753 đồ thị possession, split theo trận 36/8/7 |
| Dự đoán possession → sút (880 possession test có đồ thị), AUC-ROC / AUC-PR | xT 0.888 / 0.483 · VAEP-lite 0.951 / 0.785 · GCN 0.857 / 0.515 · **GAT 0.893 / 0.605** (3 seed) |
| Giải thích GNNExplainer (GAT, test; theo lô đã sửa hàm mục tiêu) | fidelity+ 0.055 vs ngẫu nhiên 0.044; fidelity− 0.038 vs 0.045; sparsity 0.75; stability Spearman 0.61 vs 0.04 |
| Centrality thuần – Spearman với xG+xA | 0.07–0.22 (PageRank cao nhất 0.224) |
| Thí nghiệm ban đầu: α·PageRank + (1−α)·điểm GNNExplainer, α chọn trên val | **α* = 0** với nhãn xG+xA → chỉ còn điểm GNNExplainer; ρ test = 0.563 so với PageRank 0.091, xT 0.198, VAEP-lite 0.315 (đều p < 0.01) |
| Đối chứng explainer | mask đều ρ = 0.390, Σŷ ρ = 0.380 → trọng số cạnh GNNExplainer **đóng góp thực** (+0.17, p = 0.004) |
| Tổng quát hoá World Cup 2022 (không tinh chỉnh) | GAT AUC-ROC 0.915 / AUC-PR 0.625; điểm GNNExplainer ρ = 0.539 so với PageRank 0.103, xT 0.291 |
| **Shapley chính xác** (GAT seed 42, không huấn luyện lại) | 6,753 đồ thị, 991,868 nhóm con mỗi hàm giá trị; sai lệch tính hiệu quả lớn nhất 2e-16; v(N) khớp ŷ bước 07 tới 2e-7 |
| Chọn biến thể trên val | "thay bằng trung bình" ρ val 0.644 (đường cơ sở tỉ lệ nền 0.615); "xoá cầu thủ" 0.401 / 0.511 (đồ thị con ngoài phân phối huấn luyện) |
| Shapley – Spearman với xG+xA, test (14 đội-trận) | **0.627**; GNNExplainer 0.563 (hiệu +0.064, p = 0.90, **chưa** có ý nghĩa); xGChain 0.462 (p = 0.017); xGBuildup 0.176, VAEP-lite 0.315, xT 0.198, PageRank 0.091 (đều p < 0.001) |
| Shapley – World Cup 2022 (127 đội-trận, mô hình Euro) | **0.562**; GNNExplainer 0.539 (p = 0.34); xGChain 0.537 (p = 0.27); xGBuildup 0.240, xT 0.291, VAEP-lite 0.235, PageRank 0.103 (đều p < 0.001) |
| Độ ổn định (trận lẻ vs trận chẵn, cầu thủ ≥ 4 trận, đo trên điểm cộng dồn gốc / 90 phút) | Shapley **0.84** (WC **0.78**, là con số chính vì mọi trận WC đều chưa thấy); GNNExplainer 0.75 (0.65); PageRank 0.76 (0.77); xG+xA 0.66 (0.58); xGChain 0.30 (0.17); xGBuildup 0.22 (0.12) |
| Xoá cầu thủ quan trọng nhất (test, mức giảm ŷ) | theo Shapley **0.102**; theo GNNExplainer 0.033; ngẫu nhiên 0.029; tối đa có thể 0.106 |
| Đội hình tiêu biểu UEFA EURO 2024 (10 cầu thủ ngoài khung thành, trong nhóm 25% đầu của tuyến) | Shapley 9/10; GNNExplainer 9; xG+xA 5; xGChain 9; xGBuildup 10 (không phân biệt được Shapley với GNNExplainer) |
| **Đối chứng TreeSHAP trên VAEP-lite** (quy về cầu thủ; WC, 127 đội-trận) | ρ xG+xA 0.598 so với Shapley 0.562 (p = 0.07, ngang nhau); nhưng chỉ chia cho ≤ 3 người thực hiện các hành động cuối: 60% cầu thủ tham gia nhận đúng 0; người không sút, không chuyền quyết định nhận 2.9% tổng điểm (Shapley 31.4%); Spearman với xGBuildup trong nhóm xG+xA = 0 là −0.02 (Shapley 0.28) |
| **Có cần xét mọi nhóm con không** (cùng GNN; WC) | tổng điểm / dự đoán: Shapley 100%, bỏ-một-người 69%, một mình 130%. Bỏ-một-người: ρ 0.297, ổn định 0.50. Một mình: ρ 0.632, ổn định 0.85 (cao hơn Shapley nhưng không phải phép chia) |
| **Tương tác Shapley giữa hai cầu thủ** | trung bình \|I_ij\| = 35% của \|φ\| trung bình: trò chơi không cộng tính. Cặp (kiến tạo, sút) có I trung bình −0.12 (Euro) / −0.17 (WC), âm ở hơn 80% possession: hai người kết thúc thay thế nhau |
| **Kiểm thử đầy đủ trên World Cup 2022** (bước 18, 64 trận, 9,293 pha bóng) | 29 / 29 phép chạy lại từ checkpoint cho đúng số đã lưu. GAT seed 42: AUC-ROC 0.913 (khoảng 95% bootstrap theo trận 0.906–0.920), AUC-PR 0.604; tại ngưỡng của Euro precision 0.608, recall 0.469. Cùng học ở Euro: xT 0.907 / 0.475, VAEP-lite 0.961 / 0.792. ŷ chưa hiệu chỉnh (ECE 0.132, ŷ trung bình 0.257 so với tỉ lệ thật 0.124) |
| **Xoá cầu thủ trên mọi pha bóng World Cup** (7,475 pha bóng đủ điều kiện) | bỏ người điểm Shapley cao nhất: ŷ giảm 0.107 (tối đa có thể 0.109); theo GNNExplainer 0.034; ngẫu nhiên 0.032 |
| **GNNExplainer trên mọi pha bóng World Cup** | fidelity+ 0.059 so với ngẫu nhiên 0.049; fidelity− 0.039 so với 0.045 (đều p < 0.001); chạy lại cùng seed cho mask trùng khít |
| **Giải thưởng cá nhân FIFA World Cup 2022** (5 cầu thủ ngoài khung thành) | Messi hạng 1, Mbappé 2, Modrić 5, Enzo Fernández 36, Giroud 73 trong 323 cầu thủ; 4 / 5 nằm trong nhóm 25% đầu của tuyến (GNNExplainer cũng 4 / 5) |
| **Độ vững theo seed** (GAT seed 42 / 43 / 44) | Spearman điểm cả giải giữa các seed 0.96–0.98 (Euro và WC); ρ xG+xA test 0.627 / 0.677 / 0.645 |
| **Mức gộp của đồ thị** (bước 20; A→B, B→A, A→B cho 2 cạnh) | 22.0% possession World Cup (24.5% Euro) có cạnh bị gộp; 9.2% (10.0%) đường chuyền không còn cạnh riêng; tỉ lệ nén trung vị 1.00, lớn nhất 2.25. Không có possession nào ≤ 3 cầu thủ mà ≥ 10 đường chuyền (2 cầu thủ: nhiều nhất 4 đường chuyền) |
| **Gộp có làm GAT kém đi không** (WC, hiệu AUC-ROC VAEP-lite − GAT) | không lặp +0.030, có cạnh bị gộp +0.079; nhưng khi giữ nguyên số đường chuyền thì phần thua thêm do gộp là −0.019 (CI 95% [−0.057; +0.016]), còn trong các possession không gộp gì thì nhóm ≥ 6 đường chuyền vẫn thua nhiều hơn nhóm 1–2 đường chuyền +0.057 ([+0.038; +0.077]) → nguyên nhân là độ dài chuỗi, không phải phép gộp |
| **Thông tin nào bị mất** (mô hình cây chẩn đoán, khớp trên train Euro, đo trên WC) | mọi đặc trưng của đồ thị gộp: AUC-ROC 0.906 (GAT 0.915); thêm vị trí bóng cuối cùng (3 số): 0.962 (VAEP-lite 0.961); chỉ 3 số đó: 0.956 |
| **GAT trên 4 biến thể đồ thị** (bước 21; 3 seed, cùng siêu tham số; AUC-ROC / AUC-PR trên WC) | gộp (mô hình chính) 0.915 / 0.625 · bỏ gộp 0.914 / 0.619 · + thứ tự trên cạnh 0.912 / 0.610 · + thứ tự trên đỉnh 0.916 / 0.616 · **+ trạng thái cuối 0.954 / 0.731** (+0.040, CI 95% [+0.035; +0.044]); huấn luyện lại bản gộp cho đúng ŷ đã lưu (lệch 1e-16) |
| **So sánh phương pháp giải thích** (bước 22; cùng GAT, World Cup, 7.475 pha bóng; Deletion AUC ↓ / Insertion AUC ↑, đích là lớp được dự đoán) | **Shapley 0.679 / 0.835** · Integrated Gradients 0.685 / 0.833 · GNNExplainer mặt nạ đỉnh (dò tham số) 0.698 / 0.825 · GNNExplainer quy từ cạnh 0.753 / 0.781 · ngẫu nhiên 0.769 / 0.769 · tốt nhất có thể 0.677 / 0.838. Shapley hơn có ý nghĩa 128/128 so sánh với các biến thể GNNExplainer. **Thua**: fidelity+ mức cạnh (0.050 so với 0.062), fidelity không dấu khi xoá hẳn |
| **Đối chứng có xét cấu trúc** (bước 24; cùng GNN; Deletion AUC ↓) | Shapley giới hạn theo mạng chuyền (ý tưởng Cefis et al., 2026): 0.6795 so với 0.6790 của Shapley đầy đủ, gần như bằng; chỉ 1.6% pha bóng ≥ 3 cầu thủ cộng đúng (Shapley: mọi pha). GStarX (2022): trên cùng hàm giá trị Shapley hơn (0.679 so với 0.702; 0.600 so với 0.614), nhưng Shapley tính trên "thay trung bình" **thua** GStarX khi chấm bằng "xoá hẳn" (0.623 so với 0.614) |
| **Điểm cầu thủ cả giải** (bước 24) | Ổn định hai nửa: Shapley 0.783, GNNExplainer mặt nạ đỉnh 0.730 (**chưa khác biệt có ý nghĩa**), IG 0.800; người triển khai bóng: GNNExplainer mặt nạ đỉnh 0.449, Shapley 0.278 (**thua**) |
| **Giá trị của điểm cầu thủ** (bước 23; World Cup) | Độ phân biệt: Shapley 0.853, GNNExplainer 0.788, xG + xA 0.663, một mình 0.888 · Tính độc lập khi đã biết 5 chỉ số: 0.447 (GNNExplainer 0.354) · Dự báo xG + xA nửa sau: Shapley 0.613, GNNExplainer 0.594, một mình 0.660 (Shapley **không** hơn) |
| **Shapley có đổi khi đổi đồ thị không** (WC, seed 42) | giữ thứ tự: khớp mô hình chính 0.86 trong possession, 0.98 cả giải (hai seed của cùng mô hình: 0.80–0.82, 0.96–0.98); ρ xG+xA 0.516 (mô hình chính 0.562). Có trạng thái cuối: 70.1% \|φ\| dồn vào người giữ bóng cuối (mô hình chính 28.7%, chia đều 21.1%); ρ xG+xA 0.293; ổn định 0.50 (0.78) |

Kết luận trung thực: Shapley **không** đứng đầu ở tiêu chí tương quan nào (TreeSHAP trên VAEP-lite và điểm "một mình" ngang hoặc hơn về
xG+xA; GNNExplainer và PageRank phân biệt người triển khai tốt hơn). Điều chỉ Shapley có là vừa cộng đủ thành dự đoán, vừa chấm mọi
cầu thủ tham gia, và không yếu rõ ở tiêu chí nào. Bảng đầy đủ: `outputs/shapley/credit_profile.csv` (và bản World Cup).

Về cách biểu diễn (bước 20–21, ngày 30/11/2026): đồ thị gộp có làm mất thông tin, và phần mất có ảnh hưởng tới dự đoán là trạng thái
cuối của chuỗi (bóng kết thúc ở đâu), không phải việc gộp cạnh hay thứ tự đường chuyền. Đưa nó vào thì GAT tiến sát VAEP-lite nhưng
điểm Shapley dồn về người giữ bóng cuối và điểm cầu thủ kém đi. Đồ án giữ đồ thị gộp làm đầu vào của mô hình được giải thích; mô hình
đó vì vậy không phải mô hình dự đoán tốt nhất có thể. Bảng: `outputs/info_loss/`, `outputs/sequence/`.

Thay đổi ngày 25/11/2026 so với bản 21/11: (i) bỏ loạt sút luân lưu ở bước tiền xử lý (`preprocess.drop_shootout`), không đồ thị nào đổi;
(ii) độ ổn định đo trên điểm cộng dồn gốc của từng cách chấm thay vì điểm đã chuẩn hoá min-max (GNNExplainer 0.65 → 0.75 trên Euro);
(iii) điểm cả giải của GNNExplainer là tổng điểm gốc (đối chiếu UEFA 6 → 9); (iv) thêm các bước 14–17.

Lưu ý kỹ thuật: khi giải thích theo lô, phải chia hệ số `edge_size` của GNNExplainer cho số đồ thị trong lô
(xem `explain/gnn_explainer.explain_batch`); nếu không mask co về đều và explainer trông như vô dụng.

Báo cáo tổng kết: `python -X utf8 scripts/make_report.py` → `BaoCaoTongKet_XAI_GNN.docx` (mọi số liệu đọc từ `outputs/`).
Slide: `BaoCao_Shapley_XAI_GNN.pptx` (15 trang, lập luận Shapley và trả lời góp ý) dựng bằng `scripts/slides/slide_facts.py` rồi
`scripts/slides/build_slides_shapley.js`; `BaoCaoGiuaKy_XAI_GNN.pptx` là bộ slide giữa kỳ (Hybrid Centrality), giữ làm lưu trữ.
Các báo cáo tiến độ tuần: `BaoCaoTienDo_*.docx`, `report_01_09.docx`. Bản 25/11 (`scripts/tools/build_progress_25_11.py`) trả lời hai góp ý của
giảng viên về báo cáo 21/11 và phân định với khóa luận cùng hướng. Bản 30/11 (`scripts/tools/build_progress_30_11.py`) trả lời ba điểm
của buổi vấn đáp: đồ thị làm mất thông tin gì, vì sao GAT dự đoán kém VAEP-lite, và các công bố quốc tế gần với đề tài.
