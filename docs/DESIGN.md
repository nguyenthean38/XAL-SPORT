# Thiết kế pipeline – XAI cho mạng chuyền bóng (GNN + giá trị Shapley của cầu thủ)

Tài liệu này là **hợp đồng giao diện** giữa các bước. Mọi script/module mới phải tuân theo
đường dẫn, tên cột và quy ước ở đây để các bước ghép được với nhau.

## 0. Quy ước chung

* Python 3.13, CPU only (không GPU). Chạy script bằng `python -X utf8 scripts/NN_xxx.py [config.yaml]`.
* Mã nguồn trong `src/xai_football/` (package), script tuần tự trong `scripts/`, kết quả trong
  `outputs/` (có thể ghi đè), dữ liệu trong `data/` (gitignore).
* Docstring/log/comment bằng tiếng Việt, tên biến/hàm tiếng Anh. Seed cố định `cfg["seed"]=42`
  qua `xai_football.config.set_seed`.
* Mọi script nhận đường dẫn config làm tham số 1 (mặc định `config.yaml`); dùng
  `load_config`, `resolve(cfg, "data.processed_dir")`, … để lấy đường dẫn.
* Không rò rỉ nhãn: đặc trưng của possession chỉ dùng sự kiện có `index < cut_index` (cắt đối xứng, §1b), mọi thống kê học được (xT, chuẩn hoá đặc trưng, mô hình) chỉ fit trên
  các trận `split["train"]`.
* Kết quả số luôn ghi ra CSV trong `outputs/` và in tóm tắt ra stdout để đưa vào báo cáo.

## 1. Dữ liệu đã có (xong)

| File | Nội dung |
|---|---|
| `data/processed/events.parquet` | 187,864 sự kiện Euro 2024 (đã bỏ loạt sút luân lưu, `preprocess.drop_shootout`); cột chính: `match_id, possession, possession_team, team, player_id, player, position, type, index, period, timestamp, minute, second, x, y, end_x, end_y` (chuẩn hoá [0,1]), `pass_outcome` ("Complete" = thành công), `pass_recipient_id`, `shot_statsbomb_xg`, `shot_outcome`, `under_pressure`, `pass_length`, `pass_assisted_shot_id`, `play_pattern`, `dist_goal`, `angle_goal`, `duration` |
| `data/processed/possessions.parquet` | 7,180 possession: `match_id, possession, team, team_id, period, start_minute, n_events, n_passes, has_shot, has_goal, first_shot_index, cut_index, sum_xg, play_pattern, y, split` |
| `data/processed/split.json` | `{"train": [match_id...], "val": [...], "test": [...]}` 36/8/7 trận |
| `data/raw/matches.parquet`, `data/raw/lineups/*.parquet` | thông tin trận, đội hình (có `nickname`) |
| `outputs/xt_*.csv` | baseline xT: `xt_possession_scores.csv` (`match_id, possession, xt_max, xt_last, y, split`), `xt_player_match.csv` (`match_id, team, player_id, xt_contrib, player, xg, xa, xg_xa`), `xt_prediction_metrics.csv` |
| `outputs/centrality_player_match.csv` | Bước 1 HC: `match_id, team, player_id, player, weighted_degree, betweenness, pagerank, eigenvector, closeness, *_norm, xt_contrib, xg, xa, xg_xa, position, position_group, split` |

Tiện ích có sẵn: `data/possessions.py` (`iter_possessions`, `player_match_xg_xa`,
`player_match_minutes`, `player_roster`), `graphs/passing_network.py`, `baselines/xt.py`,
`graphs/possession_graph.py` (nháp, cần kiểm thử), `baselines/vaep_lite.py` (nháp).


## 1b. Định nghĩa đặc trưng possession – "cắt đối xứng" (symmetric cut) – QUAN TRỌNG

Phát hiện khi chạy baseline VAEP-lite (AUC 0.98): với cách cắt cũ (chỉ cắt trước cú sút), possession
**không** sút hầu như luôn kết thúc bằng một hành động **thất bại** (89%: chuyền hỏng, mất bóng, nhận
bóng hỏng), còn possession **có** sút được cắt ngay sau một hành động **thành công** (chỉ 8% kết thúc
bằng thất bại). Chỉ riêng đặc trưng "hành động cuối có thất bại không" đã cho AUC-ROC 0.906 → nhãn bị
lộ qua *cách possession kết thúc* chứ không phải qua nội dung pha bóng.

Khắc phục (`preprocess.symmetric_cut: true`, mặc định): `label_target` tính thêm `cut_index` = (index của
hành động thành công cuối cùng trước cú sút) + 1; mọi nơi lấy đặc trưng (`iter_possessions`,
`iter_possessions_fast`, VAEP-lite, xT) chỉ dùng sự kiện `index < cut_index` qua `data.possessions.cut_bound(row)`.
Hành động thành công = Pass Complete, Carry, Dribble Complete, Ball Receipt* Complete. Kết quả kiểm chứng:
AUC(hành động cuối thất bại) = 0.50 ở cả hai lớp; vị trí cuối vẫn giàu thông tin (AUC 0.84) – đây là
thông tin hợp lệ (bóng đã vào vùng nguy hiểm). 314 possession trở nên rỗng (273 âm, 41 dương) và 427
possession không dựng được đồ thị → **mọi bảng so sánh mô hình phải merge theo (match_id, possession)
trên cùng tập possession**.

Số liệu baseline sau khi sửa (Euro 2024, test): xT xt_max AUC-ROC 0.875 / AUC-PR 0.493; VAEP-lite vaep_sum
0.928 / 0.769 (trước khi sửa: 0.802/0.327 và 0.983/0.937). Báo cáo tổng kết phải trình bày phát hiện này.

## 2. Bước 5 – Tập đồ thị possession  (`scripts/05_build_graphs.py`)

* Dùng `graphs/possession_graph.build_graph_dataset(events, poss)`; sửa lỗi nếu có, giữ nguyên
  tên đặc trưng `NODE_FEATURES`, `EDGE_FEATURES`, `GRAPH_FEATURES` (được phép thêm, không đổi tên cũ).
* Mỗi `Data` có: `x [n, F_node]`, `edge_index [2, E]`, `edge_attr [E, F_edge]`, `y [1]` float,
  `u [1, F_graph]`, `player_ids` (LongTensor, thứ tự đúng với `x`), `match_id` (int),
  `possession` (int), `team` (str), `split` (str).
* Lưu: `data/processed/graphs/{train,val,test}.pt` bằng `torch.save(list_of_Data)`;
  đọc bằng `torch.load(path, weights_only=False)`.
* Lưu thống kê `outputs/graph_dataset_stats.csv`: theo split: `n_graphs, pos_rate, mean_nodes,
  mean_edges, n_skipped`. In ra stdout.
* Chuẩn hoá đặc trưng (z-score theo train) **không** làm ở đây mà ở bước 7 (lưu mean/std vào model).

## 3. Bước 6 – Baseline VAEP-lite  (`scripts/06_baseline_vaep.py`)

* Hoàn thiện `baselines/vaep_lite.py`: fit trên sự kiện các trận train, `horizon=cfg["vaep_lite"]["horizon"]`.
* Xuất `outputs/vaep_possession_scores.csv` (`match_id, possession, vaep_max, vaep_sum, y, split`; cột chính `vaep_sum`, chọn theo AUC-PR val),
  `outputs/vaep_prediction_metrics.csv` (cùng cột như xT: `split, n, pos_rate, auc_roc, auc_pr`),
  `outputs/vaep_player_match.csv` (`match_id, team, player_id, vaep_contrib, xg_xa`), và
  Spearman(vaep_contrib, xg_xa) theo (trận, đội) in ra.
* Điểm possession chỉ dùng hành động có `index < cut_index` (cắt đối xứng, §1b) qua `cut_bound(row)`.

## 4. Bước 7 – GNN dự đoán possession → sút  (`scripts/07_train_gnn.py`, `src/xai_football/models/gnn.py`)

> **ĐÃ CÓ SẴN** (đã kiểm thử, `tests/test_gnn_model.py`): `models/gnn.py` với `GraphClassifier(arch, in_dim, edge_dim, u_dim, hidden, layers, heads, dropout)`,
> `compute_norm(graphs)`, `apply_norm(g, norm)`, `normalise_all`, `save_model(model, norm, path, threshold, extra)`,
> `load_model(path) -> (model, norm, hparams)`, `predict_graphs(model, graphs, norm)`, `feature_dims(graphs)`.
> Script 07 chỉ cần viết vòng huấn luyện/đánh giá dùng các hàm này; không viết lại mô hình. GNNExplainer đã được
> kiểm tra chạy được với giao diện `model(x, edge_index, edge_attr=..., u=...)`.

* Hai kiến trúc theo `cfg["gnn"]`: `gcn` (GCNConv thuần cấu trúc, **không** dùng đặc trưng cạnh – baseline GNN) và `gat`
  (GATv2Conv với `edge_dim=F_edge`, heads=cfg). Mỗi mô hình: `layers` tầng conv + BatchNorm/ReLU/Dropout,
  readout `global_mean_pool ‖ global_max_pool ‖ u` → MLP → 1 logit.
* Giao diện bắt buộc (để GNNExplainer dùng được):
  `model(x, edge_index, edge_attr=None, batch=None, u=None) -> logits [B]`.
  Phải chạy được khi `batch=None` (một đồ thị) và khi `u=None` (dùng vector 0).
* Chuẩn hoá: z-score `x`, `edge_attr`, `u` theo thống kê train; lưu mean/std trong checkpoint.
* Huấn luyện: BCEWithLogits + `pos_weight`, Adam(lr, weight_decay), early stopping theo AUC-PR
  trên val (`patience`), tối đa `epochs`. Chạy **3 seed** (42, 43, 44) cho mỗi kiến trúc; báo mean ± std.
* Lưu: `outputs/models/{gcn,gat}_seed{seed}.pt` =
  `{"state_dict", "arch", "hparams", "norm": {"x_mean","x_std","edge_mean","edge_std","u_mean","u_std"}, "threshold"}`,
  trong đó `threshold` là ngưỡng tối đa F1 trên val.
* Lưu dự đoán `outputs/gnn_predictions.csv` (`model, seed, match_id, possession, split, y, y_hat`).
* Lưu `outputs/model_comparison.csv`: một dòng mỗi (model, split) với `auc_roc, auc_pr, f1, precision,
  recall, accuracy` (mean, std qua seed); **gồm cả xT và VAEP-lite** (đọc từ CSV của bước 3, 6) để
  có bảng benchmark đầy đủ. Vẽ `outputs/roc_pr_test.png`.
* Hàm tiện ích `load_model(path) -> (model, norm, hparams)` và `predict_graphs(model, graphs, norm) -> np.ndarray`
  trong `models/gnn.py` để bước 8–10 dùng lại.

## 5. Bước 8 – Giải thích bằng GNNExplainer  (`scripts/08_explain.py`, `src/xai_football/explain/`)

> **ĐÃ CÓ SẴN** (đã kiểm thử, `tests/test_explain_metrics.py`): `explain/metrics.py` với `predict_prob`, `topk_mask`,
> `normalise_mask` (tổng = 1), `fidelity(model, g, edge_mask, topk)`, `random_fidelity`, `mask_similarity`,
> `stability(explain_fn, g, base_mask, noise, samples)`. Script 08 dùng các hàm này, không viết lại độ đo.

* Dùng `torch_geometric.explain.Explainer(model, algorithm=GNNExplainer(epochs=cfg.explain.epochs, lr=...),
  explanation_type="model", edge_mask_type="object", node_mask_type=None/"attributes",
  model_config=dict(mode="binary_classification", task_level="graph", return_type="raw"))`
  trên mô hình tốt nhất (GAT seed 42 mặc định, có tuỳ chọn GCN để ablation).
* Giải thích **mọi possession** của cả 3 split (HC cần đủ trận). Nếu quá chậm, giảm epochs nhưng ghi rõ.
* Xuất `outputs/explanations/edge_importance_{arch}.parquet` với cột:
  `match_id, possession, team, split, src_player_id, dst_player_id, w_e, y, y_hat`
  trong đó `w_e` đã chuẩn hoá **tổng = 1 trong mỗi possession** (đúng định nghĩa công thức HC).
* Đánh giá giải thích, xuất `outputs/explanation_metrics_{arch}.csv`:
  * **Fidelity+** / **Fidelity−** với top-k = `cfg.explain.fidelity_topk` cạnh quan trọng nhất
    (xoá top-k → dự đoán đổi bao nhiêu; chỉ giữ top-k → giữ được bao nhiêu), trung bình trên test.
  * **Stability**: thêm nhiễu Gaussian `stability_noise` vào `x`, giải thích lại `stability_samples`
    lần, đo Spearman/cosine giữa mask gốc và mask nhiễu, trung bình.
  * **Sparsity**: tỉ lệ khối lượng mask nằm trong top-k cạnh.
  * So sánh với baseline giải thích ngẫu nhiên (mask random) để chứng minh có ý nghĩa.
* Vẽ 2–3 hình minh hoạ possession dẫn đến bàn thắng với độ dày cạnh = `w_e`
  (`outputs/explanations/example_{match}_{possession}.png`).

### Lưu ý quan trọng về giải thích theo lô (phát hiện 17/10/2026)
GNNExplainer (PyG 2.8) có loss dự đoán **trung bình theo đồ thị** nhưng phạt kích thước mask **tổng theo cạnh của lô**;
gộp B đồ thị làm phạt mạnh gấp B lần → mask co về đều. `explain_batch` đặt `edge_size/B` cho từng lô; đã kiểm chứng
bằng so sánh với giải thích đơn lẻ. Kết quả trước khi sửa (XAI ρ 0.391 ≈ mask đều 0.390) là sai; sau khi sửa XAI ρ 0.563.

## 6. Bước 9 – Thí nghiệm ban đầu: kết hợp centrality + điểm GNNExplainer (tên cũ: Hybrid Centrality)  (`scripts/09_hybrid_centrality.py`, `src/xai_football/hybrid.py`)

> **ĐÃ CÓ SẴN** (đã kiểm thử, `tests/test_hybrid.py`): `hybrid.py` với `xai_scores(edge_importance)` (Bước 2),
> `hybrid_centrality(c_norm, xai_norm, alpha)` (Bước 3), `mean_spearman(df, a, b)`, `alpha_search(df_val, target, step)`,
> `assemble(centrality, xai, minutes, c_col, min_minutes)`. Script 09 chỉ cần ghép dữ liệu, gọi các hàm này, xuất CSV/hình.

Công thức (báo cáo 01/09, điều chỉnh 12/09 & 19/09):

* Bước 1: `C_norm(p)` = `pagerank_norm` từ `outputs/centrality_player_match.csv`
  (ablation: `betweenness_norm`).
* Bước 2: `XAI_raw(p) = Σ_{s∈S_p} ŷ_s · Σ_{e∈E_p(s)} w_e`, với `E_p(s)` = các cạnh có p là
  người chuyền **hoặc** người nhận trong possession s; `XAI_norm` = min-max trong (trận, đội).
* Bước 3: `HC_α(p) = α·C_norm(p) + (1−α)·XAI_norm(p)`.
* Chọn α: grid `0, 0.05, …, 1` trên các trận **val**, tối đa hoá Spearman(HC, xg_xa) trung bình
  theo (trận, đội); lọc cầu thủ có `minutes >= cfg.hybrid.min_minutes_player` (đặt 30 trong config)
  dùng `player_match_minutes`. Hoàn toàn định lượng, tái lập.
* Đánh giá trên **test**: Spearman với xg_xa của HC(α*), PageRank thuần (α=1), XAI thuần (α=0),
  betweenness thuần, đóng góp xT, VAEP-lite contrib. Thêm Spearman với `vaep_contrib` làm nhãn phụ.
* Xuất: `outputs/hc_alpha_search.csv` (`alpha, rho_val_mean, rho_val_std`),
  `outputs/hc_player_match.csv` (`match_id, team, player_id, player, position_group, minutes,
  c_norm, xai_raw, xai_norm, hc, xg_xa, xt_contrib, split`), `outputs/hc_comparison.csv`,
  `outputs/hc_alpha_curve.png`, `outputs/hc_player_season.csv` (top theo HC trung bình, ≥3 trận),
  bảng theo nhóm vị trí `outputs/hc_by_position.csv` (để chứng minh HC giảm thiên lệch DEF/FWD).
* Sanity check định tính: in top-5 HC của Tây Ban Nha trận chung kết (3943043) và đội vô địch.

## 7. Bước 10 – Tổng quát hoá trên giải thứ hai  (`config_wc2022.yaml`, `scripts/10_generalize.py`)

* `config_wc2022.yaml`: competition_id 43, season_id 106 (FIFA World Cup 2022, 64 trận),
  `raw_dir: data/raw_wc2022`, `processed_dir: data/processed_wc2022`, `outputs_dir: outputs/wc2022`.
  Chạy 01 → 06 với config này (xT/VAEP-lite/centrality nội bộ giải; 05 tạo đồ thị cho bước 10).
* `10_generalize.py`: coi **toàn bộ** WC 2022 là tập test ngoài: nạp mô hình GAT/GCN huấn luyện trên
  Euro, dự đoán → AUC; giải thích → HC với α* của Euro (không tinh chỉnh lại) → Spearman với xg_xa.
  Xuất `outputs/wc2022/generalization.csv`.

## 7a. Bước 11–13 – Giá trị Shapley của cầu thủ (đóng góp chính, thêm 21/11/2026)

Lý do: bước 9 cho α* = 0 (centrality không bổ sung thông tin) và trọng số GNNExplainer không cộng thành dự đoán.
Bước 11–13 thay cách chia công đó bằng giá trị Shapley chính xác; bước 9 trở thành thí nghiệm ban đầu và
điểm GNNExplainer là phương pháp so sánh.

* `src/xai_football/explain/shapley.py`
  * `shapley_from_values(v)`: φ [n] từ bảng v [2^n], chỉ số = mã nhị phân của nhóm (bit i ⇔ đỉnh i có mặt).
  * `coalition_values(model, norm, g_raw, mode)`: chạy GNN trên mọi nhóm con của MỘT đồ thị thô, theo lô.
    * `remove`: đồ thị con cảm sinh; tính lại tỉ trọng `count` của cạnh và `u[n_players, n_passes, pass_completion]`;
      v(∅) = tầng đầu ra với vector gộp 0 và u đã tính lại.
    * `mean`: giữ cấu trúc; x của đỉnh vắng = 0 sau z-score; edge_attr của cạnh có đầu vắng = 0; u giữ nguyên.
  * `rebase(df, v0)`: đổi đường cơ sở hậu nghiệm, φ_mới = φ + (v(∅) − v0)/n (không đổi thứ hạng trong possession).
  * Hợp đồng: `|Σφ − (v(N) − v(∅))| < 1e-5` cho mọi đồ thị; `v(N)` khớp `y_hat` của bước 07.
* `scripts/11_shapley.py [config] [--source-config] [--mode both] [--part K/N | --from-parts N]`
  → `outputs/shapley/player_shapley_{remove,mean}.parquet` (cột `match_id, possession, team, split, player_id, phi,
  v_single, n_players, y, y_hat, v_empty`), `sanity_*.csv`, `player_match_scores.csv` (khung bước 09 + `shap_remove`,
  `shap_remove_prior`, `shap_mean`, `shap_mean_prior`, `shap_n_poss`). Không huấn luyện mô hình.
* `src/xai_football/credit.py`: `chain_scores` (xGChain, xGBuildup theo StatsBomb), `per_team_rho`, `paired_test`,
  `split_half_stability`, `deletion_drops`.
* `scripts/12_compare_credit.py`: chọn biến thể Shapley trên val (`selection.json`), bảng `credit_comparison.csv`,
  `stability.csv`, `deletion_test.csv`, hình `waterfall_*.png`. Với `--source-config` (giải ngoài) dùng lựa chọn của
  giải nguồn và coi mọi trận là dữ liệu chưa thấy.
* `scripts/13_sanity_check.py`: `season_ranking.csv`, `team_of_tournament_check.csv` (danh sách UEFA ghi cứng kèm URL
  và ngày tra). Chỉ để kiểm tra, không dùng để chọn tham số.

## 7a-bis. Bước 14–17 – Đối chứng và kiểm tra độ vững (thêm 25/11/2026)

Trả lời hai góp ý của giảng viên về báo cáo 21/11: (1) sao không dùng TreeSHAP trên VAEP-lite; (2) Shapley hơn gì khi tương quan
với xG + xA không vượt trội. Không bước nào huấn luyện GNN.

* `scripts/14_vaep_treeshap.py [config] [--source-config] [--stage state|action|all]`: khớp lại VAEP-lite trên train giải nguồn
  (tất định), TreeSHAP cho từng trạng thái, quy 12 đặc trưng "thuộc về hành động" của mỗi khối (hiện tại, trước 1, trước 2) về
  người thực hiện; `t`, `period`, `dt`, `same_team` vào ô bối cảnh (`player_id = -2`), hành động trước của đối phương vào ô `-1`.
  Ba biến thể `vshap_state` (TreeSHAP can thiệp, thang xác suất, trạng thái cuối = dự đoán của possession vì Σ V(a) lồng nhau),
  `vshap_action`, `vshap_action_all` (TreeSHAP theo đường đi, log-odds, mọi hành động); chọn trên val (`vaep_shap_selection.json`).
  Hợp đồng: `|Σ V(a) − P_cuối| < 1e-9` với `vaep_possession_scores.csv`. File tạm `_cache_vshap_*.npz` có thể xoá.
* `explain/shapley.interaction_from_values(v)`: chỉ số tương tác Shapley [n, n] từ bảng v [2^n].
* `scripts/15_shapley_interaction.py`: `interaction_pairs.parquet` (mỗi dòng = một cặp trong một possession, `player_a < player_b`),
  `player_marginals.parquet` (`phi, leave_one_out = v(N) − v(N∖i), solo = v({i}) − v(∅)`), `interaction_summary.csv`,
  `interaction_{top,bottom}_pairs.csv`.
* `scripts/16_seed_robustness.py [--only-seed S]`: `player_shapley_{mode}_seed{S}.parquet`, `seed_robustness.csv`, `seed_agreement.csv`.
* `credit.split_half_stability(..., per90=<tập cột>)` và `credit.stability_difference`: độ ổn định phải đo trên điểm CỘNG DỒN gốc
  (`xai_raw`, không phải `xai_norm`); cột `source_column` của `stability.csv` ghi cột đã dùng.
* `scripts/17_credit_profile.py`: `credit_profile.csv` – mỗi cách chấm một dòng: `rho_xg_xa, rho_buildup_nf, stability,
  share_nonfinisher, zero_share, sum_ratio, deletion_drop` và các cột `d_*` (Shapley trừ cách đó, kèm p / CI).
  "Người kết thúc" = người sút cú sút đầu tiên của possession + người chuyền quyết định (`shot_key_pass_id`).

## 7b. Trạng thái hiện thực (cập nhật 25/11/2026)

| Bước | Script | Module | Trạng thái |
|---|---|---|---|
| 1–4 | 01–04 | data/*, baselines/xt, graphs/passing_network | xong, chạy cho Euro 2024 và WC 2022 |
| 5 | 05_build_graphs | graphs/possession_graph (viết lại, nhanh, có kiểm tra hợp đồng) | xong |
| 6 | 06_baseline_vaep | baselines/vaep_lite (nhãn vector hoá, cắt đối xứng) | xong |
| 7 | 07_train_gnn | models/gnn | xong (GCN/GAT × 3 seed, ablation) |
| 8 | 08_explain (theo lô, --tune trên val) | explain/gnn_explainer, explain/metrics | xong |
| 9 | 09_hybrid_centrality (kiểm định ghép cặp, ablation) | hybrid | xong |
| 10 | 10_generalize | – | xong |
| 11 | 11_shapley (--part / --from-parts) | explain/shapley | xong, Euro 2024 và WC 2022 |
| 12 | 12_compare_credit | credit | xong, Euro 2024 và WC 2022 |
| 13 | 13_sanity_check | – | xong (Euro 2024) |
| 14 | 14_vaep_treeshap (--stage) | baselines/vaep_lite | xong, Euro 2024 và WC 2022 |
| 15 | 15_shapley_interaction | explain/shapley | xong, Euro 2024 và WC 2022 |
| 16 | 16_seed_robustness (--only-seed) | explain/shapley | xong, Euro 2024 và WC 2022 |
| 17 | 17_credit_profile | credit | xong, Euro 2024 và WC 2022 |
| Báo cáo | make_report.py → BaoCaoTongKet_XAI_GNN.docx | – | sinh tự động từ CSV |
| Kiểm chứng | check_cut_leak.py, check_batched_explainer.py | – | tái lập các con số ở §1b và mục 4.3 báo cáo |

## 8. Kiểm thử & chất lượng

* `tests/` (pytest): tiền xử lý (toạ độ, nhãn, split không trộn trận), mạng chuyền bóng (trọng số,
  chuẩn hoá), đồ thị possession (không chứa sự kiện sau cú sút, `player_ids` khớp `x`), mô hình
  (forward đúng shape, chạy với batch=None), hybrid (α=1 ⇒ HC = C_norm, α=0 ⇒ HC = XAI_norm).
* Shapley: lời giải tay 3 người chơi, trò chơi cộng tính, đối xứng, người chơi vô dụng, định nghĩa theo hoán vị,
  v(N) = dự đoán của mô hình, đồ thị con dựng tay cho từng hàm giá trị, khôi phục số đường chuyền khi bị cắt ở 2.
* Credit: xGChain / xGBuildup trên possession dựng tay, kiểm định ghép cặp, độ ổn định (quy về 90 phút theo từng cột, hiệu độ ổn
  định), xoá cầu thủ trên trò chơi cộng tính.
* Tương tác Shapley: trò chơi cộng tính (= 0), cặp bổ trợ thuần (= 1), cặp thay thế (= −1), trò chơi 2-cộng tính khôi phục φ.
* Tiền xử lý: bỏ loạt sút luân lưu, giữ phạt đền trong trận.
* `requirements.txt` cập nhật; README cập nhật thứ tự chạy 01 → 13 và bảng kết quả.
