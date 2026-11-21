"""Báo cáo tiến độ 21/11/2026: những gì đã làm và thay đổi so với báo cáo 23/10, kèm câu hỏi xin ý kiến thầy.
Mọi số liệu đọc từ outputs/ qua lớp Results của scripts/make_report.py."""
import sys
from pathlib import Path

ROOT = Path("D:/dacntt--main")
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import make_report as M  # noqa: E402
from xai_football.config import load_config  # noqa: E402

f2, f3, fp, fpp, pct = M.f2, M.f3, M.fp, M.fpp, M.pct
OUT = ROOT / "BaoCaoTienDo_21-11-2026.docx"
UMBRELLA = "Hệ thống trí tuệ nhân tạo có thể giải thích (XAI) trong bài toán đánh giá và khám phá tri thức thể thao"

cfg = load_config(str(ROOT / "config.yaml"))
cfg_t = load_config(str(ROOT / "config_wc2022.yaml"))
R = M.Results(cfg, cfg_t)
S = M.shapley_facts(R)
D = M.Doc(M.TEMPLATE, OUT)
D.set_title_date("BÁO CÁO TIẾN ĐỘ ĐỒ ÁN", "TIẾN ĐỘ NGÀY 21/11/2026")

# ---- đầu trang: tên đăng ký (tên chung) + tên đề tài cụ thể ----
paras = D.d.paragraphs
assert paras[7].text.startswith("Đề tài:") and paras[8].text.startswith("Hướng nghiên cứu")
for i, text in ((7, f"Đề tài đăng ký: {UMBRELLA}"), (8, f"Tên đề tài cụ thể: {M.TOPIC}")):
    for r in paras[i].runs[1:]:
        r._r.getparent().remove(r._r)
    paras[i].runs[0].text = text

mc, o = R.model_cmp, R.out
sel, mode = S["col"], S["mode"]
info = R.sh_info["summary"]
info_t = R.sh_info_t["summary"]
hc, pr_, xai, uni = R.hc_row("hc"), R.hc_row("c_norm"), R.hc_row("xai_norm"), R.hc_row("xai_uniform_norm")
eg = R.expl_gat
E = lambda m: R.expl(eg, m)
dl, dl_t = R.sh_del, R.sh_del_t
dv = M.del_value


def row(df, c):
    return R.row(df, c)


# =========================================================================== 1
D.h("1. Tóm tắt những thay đổi so với báo cáo 23/10/2026", 1)
D.p("Báo cáo 23/10 dừng ở bước dựng đồ thị possession và baseline VAEP-lite, với kế hoạch huấn luyện GNN, chạy "
    "GNNExplainer và xây dựng chỉ số Hybrid Centrality. Từ đó đến nay nhóm đã hoàn thành các bước này (kết quả đã trình "
    "bày ở buổi báo cáo giữa kỳ), và có **một thay đổi về hướng đóng góp chính** mà nhóm xin trình bày rõ để thầy cho ý kiến: "
    "chuyển từ chỉ số Hybrid Centrality sang **giá trị Shapley chính xác của từng cầu thủ** tính trên GNN.")
rows = [
    ["Tên đề tài", "Chỉ có tên chung và dòng \"hướng nghiên cứu cụ thể\"", "Có tên đề tài cụ thể (đầu trang), đã điền trên hệ thống"],
    ["Đóng góp chính", "Chỉ số Hybrid Centrality = α·centrality + (1−α)·điểm XAI", "Giá trị Shapley chính xác của cầu thủ trên GNN; phép kết hợp cũ trở thành thí nghiệm ban đầu"],
    ["Mô hình dự đoán", "Chưa huấn luyện", f"GCN và GAT, 3 seed; GAT đạt AUC-ROC {f3(R.m(mc, 'GAT', 'test', 'auc_roc_mean'))} trên test"],
    ["Giải thích mô hình", "Chưa làm", "GNNExplainer (mức đường chuyền) và Shapley (mức cầu thủ)"],
    ["Phương pháp so sánh", "xT, VAEP-lite, centrality", "Thêm GNNExplainer quy về cầu thủ, xGChain, xGBuildup"],
    ["Cách kiểm chứng điểm cầu thủ", "Tương quan với xG + xA", "Thêm độ ổn định giữa các trận, phép thử xoá cầu thủ, đối chiếu Đội hình tiêu biểu UEFA"],
    ["Giải đấu thứ hai", "Chưa chạy", f"FIFA World Cup 2022, {int(S['sel_t'].n_team_matches)} đội-trận, không tinh chỉnh"],
    ["Kiểm thử tự động", "18 kiểm thử", f"{M.N_TESTS} hàm kiểm thử, đều đạt"],
]
D.table("Đối chiếu trạng thái đồ án giữa hai báo cáo", ["Hạng mục", "Báo cáo 23/10", "Hiện tại (21/11)"], rows,
        [1.5, 2.2, 2.9], aligns=["left", "left", "left"])
D.p("**Vì sao đổi hướng.** Có hai lý do, đều đến từ kết quả thực nghiệm:")
D.bullet(f"Khi chọn α hoàn toàn trên tập validation, kết quả là α* = {R.alpha_star:.2f}: phần centrality không bổ sung thông "
         f"tin nào khi đã có điểm suy ra từ mô hình. Chỉ số \"lai\" vì vậy trùng với điểm XAI thuần và không còn là một đóng góp "
         f"riêng (mục 2.3).")
D.bullet("Trọng số đường chuyền của GNNExplainer được chuẩn hoá cho tổng bằng 1 và không cộng lại thành dự đoán, nên muốn "
         "đổi thành điểm cầu thủ phải tự đặt quy tắc gộp. Giá trị Shapley thì có cơ sở lý thuyết: phần của các cầu thủ cộng "
         "lại đúng bằng dự đoán, và đây là hướng cải tiến nhóm đã nêu ở báo cáo 01/09 (\"Shapley-based centrality\").")
D.p("Mô hình GNN **không** phải huấn luyện lại: Shapley dùng nguyên mô hình GAT của mục 2.1. Dữ liệu, cách chia tập và các "
    "baseline giữ nguyên như báo cáo 23/10.")

# =========================================================================== 2
D.h("2. Nội dung đã làm (23/10 – 21/11/2026)", 1)

# ---- 2.1
D.h("2.1. Huấn luyện GCN và GAT cho bài toán possession dẫn đến cú sút", 2)
D.p("Hai kiến trúc dùng chung khung: 3 tầng tích chập đồ thị (64 chiều ẩn, BatchNorm, Dropout 0.2), gộp mean ‖ max ‖ đặc "
    "trưng toàn đồ thị rồi qua MLP. GCN chỉ dùng cấu trúc; GAT (GATv2, 4 đầu chú ý) dùng cả 9 đặc trưng cạnh. Huấn luyện bằng "
    "BCE có trọng số lớp, dừng sớm theo AUC-PR trên validation, 3 seed mỗi kiến trúc, chạy trên CPU.")
rows = []
for name in ("xT", "VAEP-lite", "GCN", "GAT"):
    r = mc[(mc.model == name) & (mc.split == "test")].iloc[0]
    auc = f"{r.auc_roc_mean:.3f}" + (f" ± {r.auc_roc_std:.3f}" if r.auc_roc_std > 0 else "")
    apr = f"{r.auc_pr_mean:.3f}" + (f" ± {r.auc_pr_std:.3f}" if r.auc_pr_std > 0 else "")
    rows.append([name, auc, apr, f3(r.f1), f3(r.precision), f3(r.recall)])
n_test = int(mc[(mc.model == "GAT") & (mc.split == "test")].n.iloc[0])
D.table(f"Kết quả dự đoán trên {n_test} possession test có đồ thị (GNN: trung bình ± độ lệch chuẩn qua 3 seed)",
        ["Mô hình", "AUC-ROC", "AUC-PR", "F1", "Precision", "Recall"], rows, [1.2, 1.4, 1.4, 0.8, 0.9, 0.8], bold_rows=[3])
g = R.gen
D.p(f"GAT tốt hơn GCN trên cả 3 seed và tương đương xT về AUC-ROC, cao hơn xT về AUC-PR, nhưng **thấp hơn VAEP-lite**. Nhóm "
    "báo cáo đúng kết quả này: VAEP-lite làm việc trên chuỗi hành động có thứ tự thời gian, còn đồ thị possession gộp các "
    "đường chuyền lặp lại nên mất thông tin tuần tự. GNN được dùng vì dự đoán của nó chia được về từng cầu thủ, điều mô hình "
    f"cây không cho. Trên World Cup 2022, GAT huấn luyện ở Euro đạt AUC-ROC {f3(g[g.model == 'GAT'].auc_roc_mean.iloc[0])} / "
    f"AUC-PR {f3(g[g.model == 'GAT'].auc_pr_mean.iloc[0])} mà không tinh chỉnh.")

# ---- 2.2
D.h("2.2. Giải thích ở mức đường chuyền bằng GNNExplainer", 2)
rows = [["Fidelity+ (xoá 30% cạnh quan trọng nhất, càng cao càng tốt)", f3(E("fidelity_plus")), f3(E("fidelity_plus_random"))],
        ["Fidelity− (chỉ giữ 30% cạnh đó, càng thấp càng tốt)", f3(E("fidelity_minus")), f3(E("fidelity_minus_random"))],
        ["Sparsity (khối lượng mask trong 30% cạnh đầu)", f3(E("sparsity_topk")), "0.300"],
        ["Stability (Spearman khi thêm nhiễu σ = 0.05)", f3(E("stability_spearman")), f3(E("random_pair_spearman"))]]
D.table("Chất lượng giải thích của GNNExplainer trên GAT, tập test", ["Độ đo", "GNNExplainer", "Mask ngẫu nhiên"], rows,
        [3.6, 1.2, 1.3])
D.p("Lời giải thích ổn định hơn hẳn ngẫu nhiên, còn fidelity chỉ nhỉnh hơn một chút vì đồ thị possession rất nhỏ (5–6 cạnh). "
    "**Một lỗi phương pháp đã được phát hiện và sửa**: để giải thích gần 7 000 possession trên CPU, nhóm chạy theo lô 64 đồ "
    "thị; hàm mục tiêu của GNNExplainer trong PyG lấy trung bình loss dự đoán theo đồ thị nhưng lấy tổng số hạng phạt kích "
    "thước mask trên cả lô, nên mức phạt mạnh gấp 64 lần và mask co về gần đều. Nhóm chia hệ số phạt cho số đồ thị trong lô, "
    "đối chiếu với giải thích từng đồ thị trên một mẫu, rồi chạy lại toàn bộ. Nếu không sửa, kết luận sẽ sai thành "
    "\"explainer không có tác dụng\".")

# ---- 2.3
D.h("2.3. Thí nghiệm kết hợp centrality với điểm GNNExplainer (chỉ số Hybrid Centrality trong các báo cáo trước)", 2)
D.p("Điểm XAI của cầu thủ = Σ qua các possession của (xác suất dự đoán × tổng trọng số các đường chuyền có cầu thủ tham "
    "gia), chuẩn hoá trong đội; điểm kết hợp K_α = α·PageRank + (1−α)·điểm XAI, với α dò trên validation theo Spearman với "
    "xG + xA (đúng quy trình định lượng thầy đã góp ý ở báo cáo 12/09 và 19/09).")
rows = [["Điểm kết hợp tại α* (trùng điểm GNNExplainer vì α* = 0)", f3(hc.rho_test_mean), "–"],
        ["PageRank thuần (α = 1)", f3(pr_.rho_test_mean), fp(pr_.vs_hc_wilcoxon_p)],
        ["Đối chứng: mask đều, không dùng explainer", f3(uni.rho_test_mean), fp(uni.vs_hc_wilcoxon_p)],
        ["Đóng góp VAEP-lite", f3(R.hc_row("vaep_contrib").rho_test_mean), fp(R.hc_row("vaep_contrib").vs_hc_wilcoxon_p)],
        ["Đóng góp xT", f3(R.hc_row("xt_contrib").rho_test_mean), fp(R.hc_row("xt_contrib").vs_hc_wilcoxon_p)]]
D.table(f"Thí nghiệm kết hợp: Spearman với xG + xA trên test ({int(hc.n_test)} đội-trận); p là kiểm định Wilcoxon ghép cặp so với dòng đầu",
        ["Phương pháp", "ρ trung bình", "p"], rows, [4.0, 1.1, 0.9], bold_rows=[0])
D.p(f"Đường cong theo α giảm đơn điệu trên validation, cho α* = {R.alpha_star:.2f}; kết quả lặp lại với betweenness, "
    "closeness và với GCN. Như vậy giả thuyết \"kết hợp tuyến tính sẽ tốt hơn từng thành phần\" bị dữ liệu bác bỏ với nhãn "
    "xG + xA. Nhóm không chỉnh quy trình để ép α > 0. Điểm tích cực là đối chứng mask đều cho thấy trọng số của GNNExplainer "
    f"có giá trị thật (ρ giảm từ {f3(hc.rho_test_mean)} xuống {f3(uni.rho_test_mean)} khi thay bằng mask đều), tức điểm suy ra từ "
    "GNN đáng để phát triển tiếp, chỉ là không cần centrality.")

# ---- 2.4
D.h("2.4. Định giá cầu thủ bằng giá trị Shapley chính xác (đóng góp chính mới)", 2)
D.p("Mỗi possession được coi là một trò chơi hợp tác: người chơi là các cầu thủ (đỉnh) của đồ thị, giá trị v(S) là xác suất "
    "dẫn đến cú sút mà GAT dự đoán khi chỉ còn nhóm cầu thủ S. Giá trị Shapley của cầu thủ i là:")
D.formula("φ_i = Σ_{S ⊆ N∖{i}}  |S|!·(n − |S| − 1)! / n!  ·  ( v(S ∪ {i}) − v(S) ),    Σ_i φ_i = ŷ − v(∅)")
D.p(f"Mỗi possession có nhiều nhất 11 cầu thủ nên nhóm **duyệt hết 2^n nhóm con, không lấy mẫu**: {info[0]['n_graphs']:,} đồ thị "
    f"Euro 2024 cần {info[0]['n_subsets']:,.0f} lần chạy mô hình, xong trong vài phút trên CPU. Hai phép kiểm tra trên mọi đồ thị: "
    f"tổng φ khớp ŷ − v(∅) với sai lệch lớn nhất {max(m['max_efficiency_gap'] for m in info):.0e}, và v(N) trùng xác suất đã lưu "
    f"lúc huấn luyện (sai khác lớn nhất {max(m['max_abs_diff_vs_step07'] for m in info):.0e}).")
D.p("\"Chỉ còn nhóm S\" có hai cách hiểu, nhóm tính cả hai:")
D.bullet("**Xoá cầu thủ**: bỏ đỉnh ngoài S cùng các đường chuyền gắn với chúng, tính lại các đặc trưng phụ thuộc tập cầu thủ "
         "(số cầu thủ, số đường chuyền, tỉ lệ chuyền thành công).")
D.bullet("**Thay bằng trung bình**: giữ nguyên cấu trúc, cầu thủ ngoài S nhận đặc trưng trung bình của tập train.")
v = R.sh_var
rows = [[*M.VARIANT_LABEL[r.column], f3(r.rho_val_mean), f3(r.rho_test_mean)] for r in v.itertuples()]
bold = [i for i, r in enumerate(v.itertuples()) if r.selected_on_val]
D.table("Bốn biến thể Shapley (2 hàm giá trị × 2 đường cơ sở): Spearman với xG + xA; dòng in đậm được chọn trên validation",
        ["Hàm giá trị", "Đường cơ sở v(∅)", "ρ validation", "ρ test"], rows, [1.7, 2.5, 1.0, 0.9],
        aligns=["left", "left", "center", "center"], bold_rows=bold)
by = {m["mode"]: m for m in info}
D.p(f"Validation chọn hàm \"thay bằng trung bình\". Hàm \"xoá cầu thủ\" kém hơn rõ: đồ thị con sau khi xoá nằm ngoài phân phối "
    f"huấn luyện, thể hiện ở đường cơ sở trung bình {f3(by['remove']['mean_v_empty'])}, cao hơn cả dự đoán đầy đủ "
    f"({f3(by['remove']['mean_v_full'])}). Đường cơ sở thì ít ảnh hưởng (hai dòng \"thay bằng trung bình\" gần bằng nhau).")
D.figure(R.sh_dir / "waterfall_3930160_54.png",
         "Chia công theo Shapley cho bàn thắng của Fabián Ruiz (Tây Ban Nha – Croatia, 15/06/2024, possession test): các bậc "
         "cộng lại đúng bằng khoảng cách từ đường cơ sở đến dự đoán của GNN. Ba cầu thủ không sút, không kiến tạo vẫn được ghi "
         "phần triển khai bóng.", 5.3)

# ---- 2.5
D.h("2.5. So sánh điểm Shapley với các cách ghi công khác", 2)
cmp_, cmp_t = R.sh_cmp, R.sh_cmp_t
rows = []
for c in [sel, "xai_norm", "xgchain", "xgbuildup", "vaep_contrib", "xt_contrib", "c_norm"]:
    a, b = row(cmp_, c), row(cmp_t, c)
    name = "Giá trị Shapley" if c == sel else M.METHOD_LABEL[c]
    rows.append([name, f3(a.rho_mean), "–" if c == sel else fp(a.shapley_minus_this_wilcoxon_p),
                 f3(b.rho_mean), "–" if c == sel else fp(b.shapley_minus_this_wilcoxon_p)])
n_e, n_w = int(S["sel"].n_team_matches), int(S["sel_t"].n_team_matches)
D.table(f"Spearman với xG + xA theo (trận, đội): test Euro 2024 ({n_e} đội-trận) và toàn bộ World Cup 2022 ({n_w} đội-trận, mô hình Euro); p là Wilcoxon ghép cặp giữa Shapley và từng phương pháp",
        ["Phương pháp", "ρ Euro (test)", "p", "ρ World Cup", "p"], rows, [2.9, 1.0, 0.7, 1.0, 0.7], bold_rows=[0])
gx, gxt = S["gx"], S["gx_t"]
D.p(f"**Kết quả cần nói rõ:** về tương quan với xG + xA, Shapley **ngang** điểm GNNExplainer chứ chưa hơn có ý nghĩa thống kê "
    f"({f3(S['sel'].rho_mean)} so với {f3(gx.rho_mean)} trên Euro, {fpp(gx.shapley_minus_this_wilcoxon_p)}; {f3(S['sel_t'].rho_mean)} so với "
    f"{f3(gxt.rho_mean)} trên World Cup, {fpp(gxt.shapley_minus_this_wilcoxon_p)}). Trên World Cup, Shapley cũng ngang xGChain, là "
    "chỉ số vốn có lợi thế vì chứa xG của chính cú sút. Shapley cao hơn có ý nghĩa so với xGBuildup, đóng góp VAEP-lite, đóng "
    "góp xT và PageRank ở cả hai giải. Lợi thế của Shapley so với GNNExplainer nằm ở hai phép đo dưới đây.")
st, st_t = R.sh_stab, R.sh_stab_t
rows = []
for c in [sel, "xai_norm", "c_norm", "xg_xa", "vaep_contrib", "xgchain"]:
    a, b = row(st, c), row(st_t, c)
    name = "Giá trị Shapley" if c == sel else M.METHOD_LABEL[c]
    rows.append([name, f"{a.rho_split_half:.2f}  [{a.ci_low:.2f}, {a.ci_high:.2f}]", f"{b.rho_split_half:.2f}  [{b.ci_low:.2f}, {b.ci_high:.2f}]"])
D.table(f"Độ ổn định: Spearman giữa điểm mỗi 90 phút ở các trận thứ lẻ và các trận thứ chẵn, cầu thủ ≥ 4 trận (n = {int(S['stab_sel'].n_players)} mỗi giải), kèm CI 95%",
        ["Phương pháp", "Euro 2024", "World Cup 2022"], rows, [3.0, 1.7, 1.7], bold_rows=[0])
rows = []
for k in (1, 2):
    rows.append([f"Bỏ {k} cầu thủ", f3(dv(dl, f"shapley_{mode}", k, mode)), f3(dv(dl, "gnnexplainer", k, mode)),
                 f3(dv(dl, "random", k, mode)), f3(dv(dl, "oracle", k, mode)), f3(dv(dl_t, f"shapley_{mode}", k, mode)),
                 f3(dv(dl_t, "gnnexplainer", k, mode))])
D.table("Phép thử xoá cầu thủ trên possession test: mức giảm trung bình của xác suất dự đoán khi bỏ cầu thủ quan trọng nhất theo từng cách chấm",
        ["", "Shapley", "GNNExplainer", "Ngẫu nhiên", "Tối đa có thể", "Shapley (WC)", "GNNExplainer (WC)"], rows,
        [1.1, 0.8, 1.0, 0.9, 1.0, 0.9, 1.1], size=9.5)
D.p(f"Điểm Shapley lặp lại giữa các trận tốt hơn ({f2(S['stab_sel'].rho_split_half)} so với {f2(S['stab_gx'].rho_split_half)} của "
    f"GNNExplainer trên Euro). Bỏ cầu thủ có Shapley cao nhất làm dự đoán giảm {f3(S['del_sel'])}, gần mức tối đa có thể, còn "
    f"bỏ theo GNNExplainer chỉ giảm {f3(S['del_gx'])}, gần bằng chọn ngẫu nhiên ({f3(S['del_rnd'])}): thứ tự cầu thủ theo "
    "GNNExplainer không phản ánh ảnh hưởng của cầu thủ lên dự đoán. Nhóm lưu ý phép thử này có lợi cho Shapley về cấu trúc, vì "
    f"Shapley được tính từ chính các giá trị v(S) dùng để đo; khi đo chéo bằng hàm \"xoá cầu thủ\", Shapley vẫn giảm "
    f"{f3(dv(dl, 'shapley_mean', 1, 'remove'))} so với {f3(dv(dl, 'random', 1, 'remove'))} của ngẫu nhiên.")

# ---- 2.6
D.h("2.6. Kiểm tra cảm quan với Đội hình tiêu biểu UEFA EURO 2024", 2)
se, t = R.sh_season, R.sh_tott
n_pos = se.position_group.value_counts().to_dict()
rows = [[r.uefa_name, r.uefa_team, r.position_group, f"{int(r.shap_rank)}", f"{int(r.shap_rank_pos)} / {n_pos[r.position_group]}",
         f"{int(r.xai_norm_rank_pos)}", f"{int(r.xg_xa_rank_pos)}"] for r in t.itertuples()]
D.table(f"Thứ hạng của 11 cầu thủ do quan sát viên kỹ thuật UEFA chọn, trong {len(se)} cầu thủ đá ≥ 3 trận (ba cột cuối: thứ hạng trong tuyến)",
        ["Cầu thủ", "Đội", "Tuyến", "Shapley (toàn giải)", "Shapley", "GNNExplainer", "xG + xA"], rows,
        [1.4, 1.0, 0.6, 1.2, 0.9, 1.0, 0.8], aligns=["left", "left", "center", "center", "center", "center", "center"])
ts = R.sh_tott_sum.set_index("column")
D.p(f"Trong 10 cầu thủ ngoài khung thành, {int(ts.loc['shap'].n_in_top25pct_of_position)} người thuộc nhóm 25% đầu của tuyến mình "
    f"theo Shapley (GNNExplainer {int(ts.loc['xai_norm'].n_in_top25pct_of_position)}, xG + xA {int(ts.loc['xg_xa'].n_in_top25pct_of_position)}, "
    f"xGBuildup {int(ts.loc['xgbuildup'].n_in_top25pct_of_position)}). Các tiền vệ và tiền đạo xếp rất cao, còn hậu vệ và thủ môn "
    "xếp thấp: mô hình dự đoán khả năng dẫn đến cú sút nên điểm chỉ đo **đóng góp tấn công**. Bước này chỉ để kiểm tra hợp lý, "
    "không dùng để chỉnh phương pháp.")

# ---- 2.7
D.h("2.7. Mã nguồn, kiểm thử và tài liệu", 2)
D.bullet("models/gnn.py, scripts/07_train_gnn.py: GCN / GAT, 3 seed, bảng benchmark; explain/gnn_explainer.py, "
         "scripts/08_explain.py: GNNExplainer theo lô đã sửa hàm mục tiêu; scripts/09 và 10: thí nghiệm kết hợp và World Cup 2022.")
D.bullet("explain/shapley.py và scripts/11_shapley.py: Shapley chính xác, hai hàm giá trị, kiểm tra tính hiệu quả trên mọi đồ thị.")
D.bullet("credit.py và scripts/12_compare_credit.py: xGChain / xGBuildup, kiểm định ghép cặp, độ ổn định, phép thử xoá cầu thủ, "
         "hình chia công; scripts/13_sanity_check.py: đối chiếu Đội hình tiêu biểu.")
D.bullet(f"Kiểm thử: {M.N_TESTS} hàm kiểm thử đều đạt, trong đó phần Shapley kiểm tra lời giải tay ba người chơi, tính đối "
         "xứng, người chơi vô dụng, định nghĩa theo hoán vị và so khớp với đồ thị con dựng tay.")
D.bullet("Báo cáo tổng kết (bản nháp 20 trang) được sinh tự động từ các file kết quả: BaoCaoTongKet_XAI_GNN.docx.")

# =========================================================================== 3
D.h("3. Việc còn lại và kế hoạch (21/11 – 05/12/2026)", 1)
D.bullet("Lập bảng xếp hạng cả giải theo Shapley cho World Cup 2022 (hiện mới có bảng theo trận).")
D.bullet("Cập nhật slide: bản giữa kỳ còn trình bày Hybrid Centrality là đóng góp chính.")
D.bullet("Hoàn thiện báo cáo tổng kết theo góp ý của thầy ở mục 4.")
D.bullet("Nếu thầy đồng ý (câu hỏi 4): huấn luyện thêm một mô hình có che ngẫu nhiên cầu thủ để hàm giá trị \"xoá cầu thủ\" "
         "nằm trong phân phối huấn luyện, rồi so lại hai hàm giá trị.")

# =========================================================================== 4
D.h("4. Nội dung xin ý kiến giảng viên", 1)
qs = [
    ("Về việc đổi đóng góp chính.", "Thầy có đồng ý để giá trị Shapley của cầu thủ là đóng góp chính, còn phép kết hợp centrality "
     "với điểm GNNExplainer (α* = 0) được trình bày như thí nghiệm ban đầu dẫn tới hướng này không ạ?"),
    ("Về tên đề tài cụ thể.", f"Tên hiện tại trên hệ thống là \"{M.TOPIC}\". Nhóm nên giữ nguyên, hay thêm cụm \"bằng giá trị "
     "Shapley\" để tên nêu rõ phương pháp ạ?"),
    ("Về mức độ đóng góp.", "Shapley ngang GNNExplainer về tương quan với xG + xA và hơn ở tính cộng đủ, độ ổn định và phép thử "
     "xoá cầu thủ. Theo thầy như vậy đã đủ để lập luận cho đóng góp chưa, hay cần thêm một tiêu chí đánh giá khác?"),
    ("Về hàm giá trị.", "Nhóm chọn \"thay bằng trung bình\" theo validation. Thầy thấy cách này chấp nhận được không, hay nhóm nên "
     "huấn luyện thêm mô hình có che ngẫu nhiên cầu thủ để dùng được hàm \"xoá cầu thủ\" một cách chặt chẽ hơn ạ?"),
    ("Về nhãn kiểm chứng.", "xG + xA chỉ đo đóng góp tấn công trực tiếp nên hậu vệ và tiền vệ tổ chức bị đánh giá thấp ở mọi "
     "phương pháp. Nhóm có nên bổ sung một nhãn khác (ví dụ điểm đánh giá của chuyên gia, hoặc xGBuildup) làm kiểm chứng phụ không ạ?"),
    ("Về phạm vi so với khóa luận cùng hướng.", "Đồ án này tập trung vào chia công cho cầu thủ bằng Shapley trên Euro 2024 và World "
     "Cup 2022; khóa luận tập trung vào so sánh các kiến trúc GNN, GNNExplainer với PGExplainer và chỉ số Hybrid Centrality trên "
     "giải khác. Thầy xem phân định như vậy đã đủ tách hai đề tài chưa ạ?"),
    ("Về báo cáo cuối kỳ.", "Khoa có mẫu báo cáo riêng cho đồ án không, và thầy muốn nhóm nộp bản nháp trước ngày nào ạ?"),
]
for i, (head, body) in enumerate(qs, start=1):
    D.p(f"**Câu {i}. {head}** {body}", after=5)

D.p("")
D.p("Em xin chân thành cảm ơn thầy đã đọc và góp ý cho em", align="right", italic=True)
D.save()
print("Đã tạo", OUT)
