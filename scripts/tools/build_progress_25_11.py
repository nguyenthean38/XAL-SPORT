"""Báo cáo ngày 25/11/2026: trả lời hai góp ý của thầy về báo cáo 21/11, đính chính số liệu và phân định với khóa luận cùng hướng.
Mọi số liệu đọc từ outputs/ qua lớp Results của scripts/make_report.py (cần đã chạy các bước 12–17 cho cả hai giải)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import make_report as M  # noqa: E402
from xai_football.config import load_config  # noqa: E402

f2, f3, fp, fpp, pct = M.f2, M.f3, M.fp, M.fpp, M.pct
OUT = ROOT / "BaoCaoTienDo_25-11-2026.docx"
UMBRELLA = "Hệ thống trí tuệ nhân tạo có thể giải thích (XAI) trong bài toán đánh giá và khám phá tri thức thể thao"

cfg = load_config(str(ROOT / "config.yaml"))
cfg_t = load_config(str(ROOT / "config_wc2022.yaml"))
R = M.Results(cfg, cfg_t)
S = M.shapley_facts(R)
D = M.Doc(M.TEMPLATE, OUT)
D.set_title_date("BÁO CÁO TIẾN ĐỘ ĐỒ ÁN", "PHẢN HỒI GÓP Ý – NGÀY 25/11/2026")
paras = D.d.paragraphs
assert paras[7].text.startswith("Đề tài:") and paras[8].text.startswith("Hướng nghiên cứu")
for i, text in ((7, f"Đề tài đăng ký: {UMBRELLA}"), (8, f"Tên đề tài cụ thể: {M.TOPIC}")):
    for r in paras[i].runs[1:]:
        r._r.getparent().remove(r._r)
    paras[i].runs[0].text = text

sel = S["col"]
vsel = R.vsel["selected"]
vc, vct = R.vaep_shap_comparison, R.vaep_shap_comparison_t
pf, pft = R.credit_profile, R.credit_profile_t
cv, cvt = R.vaep_shap_coverage, R.vaep_shap_coverage_t
isum, isum_t = R.interaction_summary, R.interaction_summary_t
sa, sat, sr = R.seed_agreement, R.seed_agreement_t, R.seed_robustness
row, cov, irow = R.row, M.cov_value, M.inter_row
mc = R.model_cmp
me, met = row(pf, sel), row(pft, sel)
v, vt = row(pf, vsel), row(pft, vsel)
so, lo, gx, prk, ch, act = (row(pft, c) for c in ("solo", "leave_one_out", "xai_norm", "c_norm", "xgchain", "vshap_action"))
a, at = row(vc, vsel), row(vct, vsel)

# =========================================================================== 1
D.h("1. Hai góp ý của thầy và câu trả lời ngắn", 1)
D.p("Thầy nhận xét về báo cáo 21/11 ở hai điểm. Em chạy thêm thực nghiệm để trả lời bằng số liệu; không huấn luyện lại GNN, "
    "mọi phép dưới đây dùng các mô hình đã lưu.")
D.p("**Góp ý 1.** \"Tại sao không dùng TreeSHAP trên VAEP-lite để chấm điểm cầu thủ thay vì dùng một mô hình GNN?\"")
D.p(f"Trả lời ngắn: em đã chạy đối chứng này. TreeSHAP trên VAEP-lite cho điểm cầu thủ tương quan với xG + xA **ngang** Shapley trên "
    f"GNN ({f3(a.rho_mean)} so với {f3(row(vc, sel).rho_mean)} trên test Euro, {f3(at.rho_mean)} so với {f3(row(vct, sel).rho_mean)} "
    f"trên World Cup). Nhưng vì mỗi trạng thái của VAEP-lite chỉ chứa ba hành động gần nhất, nó chỉ chia công cho tối đa ba người "
    f"thực hiện các hành động cuối: {pct(vt.zero_share)} cầu thủ tham gia pha bóng nhận đúng 0 điểm. Câu em viết ở báo cáo 21/11, "
    "\"điều mô hình cây không cho\", là **sai** và em xin rút lại; lý do đúng là phạm vi đầu vào của mô hình (mục 2).")
D.p("**Góp ý 2.** \"Tương quan của Shapley với xG + xA chưa vượt trội có ý nghĩa thống kê so với GNNExplainer hay xGChain. Vậy "
    "điểm vượt trội cũng như ý nghĩa của Shapley là gì?\"")
D.p(f"Trả lời ngắn: thầy nói đúng, và sau khi thêm đối chứng thì còn rõ hơn: Shapley **không đứng đầu** ở tiêu chí tương quan nào. "
    f"Ý nghĩa của Shapley không nằm ở tương quan với xG + xA mà ở chỗ nó là **phép chia duy nhất cộng đủ thành dự đoán và chấm mọi "
    f"cầu thủ tham gia**: hai cách chấm đơn giản hơn trên cùng GNN cộng lại chỉ được {pct(lo.sum_ratio)} (bỏ-một-người) hoặc cộng "
    f"thừa thành {pct(so.sum_ratio)} (một mình), và mỗi cách chấm khác đều yếu rõ ở ít nhất một tiêu chí (mục 3).")

# =========================================================================== 2
D.h("2. Trả lời góp ý 1: TreeSHAP trên VAEP-lite", 1)
D.h("2.1. Cách làm", 2)
D.p("VAEP-lite dự đoán P(đội có cú sút trong 10 hành động kế tiếp) từ 46 đặc trưng của một trạng thái: 14 đặc trưng của hành động "
    "hiện tại và 16 của mỗi hành động trong hai hành động liền trước. TreeSHAP chia dự đoán cho 46 đặc trưng này. Để ra điểm cầu "
    "thủ, em quy 12 đặc trưng mô tả một hành động (loại, toạ độ, hướng, khoảng cách và góc tới khung thành, kết quả, bị áp sát) về "
    "người thực hiện hành động đó; hành động trước của đối phương vào một ô chung; thời gian, hiệp và các cờ ngữ cảnh vào ô bối "
    "cảnh. Em thử ba biến thể và chọn trên validation như đã làm với Shapley:")
D.bullet("**A. Chia dự đoán của cả possession** (TreeSHAP can thiệp, thang xác suất). Điểm possession của VAEP-lite là Σ V(a), "
         "tổng này lồng nhau nên bằng P tại hành động cuối trước điểm cắt (em kiểm tra: lệch lớn nhất 2e-16 trên mọi possession). "
         "Vì vậy chia dự đoán của possession chỉ đụng tới ba hành động cuối.")
D.bullet("**B. Cộng qua mọi hành động**: phần TreeSHAP của khối \"hành động hiện tại\" cho người thực hiện, cộng qua mọi hành động "
         "của possession (thang log-odds).")
D.bullet("**C.** Như B nhưng tính cả hai khối hành động trước.")
D.p("Trên World Cup 2022, VAEP-lite khớp trên train của Euro được áp dụng nguyên trạng, giống cách dùng GNN, để cả hai cùng được "
    "kiểm tra trên dữ liệu chưa thấy.")
D.h("2.2. Kết quả", 2)
rows = []
for c in [sel, "vshap_state", "vshap_action", "vshap_action_all", "vaep_contrib"]:
    r, rt = row(vc, c), row(vct, c)
    name = "Giá trị Shapley trên GNN" if c == sel else M.PROFILE_LABEL[c] + (" (chọn trên val)" if c == vsel else "")
    rows.append([name, f3(r.rho_mean), "–" if c == sel else fp(r.shapley_minus_this_wilcoxon_p), f3(rt.rho_mean),
                 "–" if c == sel else fp(rt.shapley_minus_this_wilcoxon_p), f2(rt.stability)])
D.table(f"Spearman với xG + xA theo (trận, đội): test Euro ({int(row(vc, sel).n_team_matches)} đội-trận) và World Cup "
        f"({int(row(vct, sel).n_team_matches)} đội-trận); p là Wilcoxon ghép cặp so với Shapley; cột cuối là độ ổn định hai nửa trên World Cup",
        ["Cách chấm", "ρ Euro", "p", "ρ World Cup", "p", "Ổn định (WC)"], rows, [3.0, 0.7, 0.6, 0.9, 0.6, 0.9], size=9.5, bold_rows=[0])
key = "TreeSHAP-VAEP: "
rows = [["Số cầu thủ trung bình của một possession", f2(cov(cv, "số cầu thủ trung bình")), f2(cov(cvt, "số cầu thủ trung bình"))],
        ["TreeSHAP trên VAEP-lite: số cầu thủ trung bình được chia điểm", f2(cov(cv, key + "số cầu thủ trung bình nhận")), f2(cov(cvt, key + "số cầu thủ trung bình nhận"))],
        ["TreeSHAP trên VAEP-lite: số cầu thủ nhiều nhất được chia điểm", f"{cov(cv, key + 'số cầu thủ nhiều nhất'):.0f}", f"{cov(cvt, key + 'số cầu thủ nhiều nhất'):.0f}"],
        ["TreeSHAP trên VAEP-lite: cầu thủ tham gia nhận đúng 0", pct(cov(cv, key + "tỉ lệ cầu thủ tham gia")), pct(cov(cvt, key + "tỉ lệ cầu thủ tham gia"))],
        ["Shapley trên GNN: cầu thủ tham gia nhận đúng 0", pct(cov(cv, "Shapley trên GNN: tỉ lệ cầu thủ tham gia")), pct(cov(cvt, "Shapley trên GNN: tỉ lệ cầu thủ tham gia"))],
        ["TreeSHAP trên VAEP-lite: tỉ trọng điểm của người thực hiện hành động cuối", pct(cov(cv, key + "tỉ trọng |phần| thuộc về người thực hiện hành động cuối")),
         pct(cov(cvt, key + "tỉ trọng |phần| thuộc về người thực hiện hành động cuối"))],
        ["Possession có sút: phần điểm cho người không sút, không chuyền quyết định – Shapley", pct(me.share_nonfinisher), pct(met.share_nonfinisher)],
        ["Possession có sút: phần điểm cho người không sút, không chuyền quyết định – TreeSHAP trên VAEP-lite", pct(v.share_nonfinisher), pct(vt.share_nonfinisher)],
        ["Cầu thủ có xG + xA = 0: Spearman với xGBuildup – Shapley", f3(me.rho_buildup_nf), f3(met.rho_buildup_nf)],
        ["Cầu thủ có xG + xA = 0: Spearman với xGBuildup – TreeSHAP trên VAEP-lite", f3(v.rho_buildup_nf), f3(vt.rho_buildup_nf)]]
D.table("Ai được chia công: TreeSHAP trên VAEP-lite (biến thể A) so với Shapley trên GNN", ["Chỉ tiêu", "Euro 2024", "World Cup 2022"],
        rows, [4.4, 1.0, 1.2], aligns=["left", "center", "center"], size=9.5)
D.p(f"**Điều em phải ghi nhận.** Về tương quan với xG + xA, TreeSHAP trên VAEP-lite không kém Shapley; trên World Cup biến thể A "
    f"còn nhỉnh hơn (hiệu Shapley trừ TreeSHAP {at.shapley_minus_this_diff_mean:+.3f}, CI 95% [{at.shapley_minus_this_ci_low:+.3f}, "
    f"{at.shapley_minus_this_ci_high:+.3f}], {fpp(at.shapley_minus_this_wilcoxon_p)}). Biến thể B còn ổn định hơn Shapley "
    f"({f2(act.stability)} so với {f2(met.stability)}). Nếu mục tiêu chỉ là một điểm số tương quan với xG + xA thì không cần GNN.")
D.p(f"**Điều khác nhau.** Một possession có trung bình {f2(cov(cvt, 'số cầu thủ trung bình'))} cầu thủ, TreeSHAP trên VAEP-lite chia "
    f"điểm cho trung bình {f2(cov(cvt, key + 'số cầu thủ trung bình nhận'))} người và không bao giờ quá 3. Trong các possession có sút, "
    f"{pct(pft.nonfinisher_share_of_participants.iloc[0])} số cầu thủ tham gia không sút và không chuyền quyết định; Shapley chia cho "
    f"họ {pct(met.share_nonfinisher)} tổng điểm, TreeSHAP trên VAEP-lite chia {pct(vt.share_nonfinisher)}. Người sút và người chuyền "
    "quyết định lấy từ dữ liệu StatsBomb, hai mô hình đều không thấy vì đặc trưng bị cắt trước cú sút. Tương quan cao với xG + xA của "
    "TreeSHAP trên VAEP-lite đến từ chính điều này: cả hai cùng chỉ nhìn những lần chạm bóng cuối. Với nhóm cầu thủ có xG + xA = 0 "
    f"(khoảng {pct(pft.zero_label_share.iloc[0])} số cầu thủ-trận, xG + xA không xếp hạng được họ), điểm TreeSHAP trên VAEP-lite "
    f"không mang thông tin (Spearman với xGBuildup {f3(vt.rho_buildup_nf)}; Shapley {f3(met.rho_buildup_nf)}, {fpp(vt.d_buildup_p)}). "
    f"Biến thể B thì tương quan âm với xGBuildup trong nhóm này ({f3(act.rho_buildup_nf)}) và không phải phép chia của một dự đoán nào.")
D.p("**Lập luận em đề nghị dùng thay cho câu cũ.** GNN không được chọn vì dự đoán tốt hơn (nó kém VAEP-lite), cũng không vì mô hình "
    "cây không giải thích được. Nó được chọn vì đầu vào của nó là toàn bộ tập cầu thủ của pha bóng, nên dự đoán chia được cho mọi "
    "người tham gia. Muốn làm việc đó với mô hình cây thì phải đổi đầu vào thành đặc trưng của từng cầu thủ trong pha bóng, lúc đó "
    "mô hình không còn là VAEP.")

# =========================================================================== 3
D.h("3. Trả lời góp ý 2: ý nghĩa của Shapley", 1)
D.h("3.1. Hồ sơ nhiều tiêu chí", 2)
D.p("xG + xA chỉ ghi nhận người sút và người chuyền cuối, nên em đặt mọi cách chấm lên một bộ tiêu chí rộng hơn. Bảng dưới là World "
    "Cup 2022, nơi mọi trận đều là dữ liệu mô hình chưa thấy; bảng của Euro có trong báo cáo tổng kết (mục 5.9) và cho cùng hình mẫu.")
rows = []
for r in pft.itertuples():
    name = "Giá trị Shapley trên GNN" if r.column == sel else M.PROFILE_LABEL.get(r.column, r.method)
    nn = lambda x, f: f(x) if not np.isnan(x) else "–"
    rows.append([name, f3(r.rho_xg_xa), "–" if r.column == "xgchain" else f3(r.rho_buildup_nf), f2(r.stability),
                 nn(r.share_nonfinisher, pct), nn(r.zero_share, pct), nn(r.sum_ratio, pct), nn(r.deletion_drop, f3)])
D.table(f"Hồ sơ các cách ghi công trên World Cup 2022 ({int(pft.n_team_matches.iloc[0])} đội-trận). ρ triển khai: Spearman với xGBuildup "
        "trong nhóm cầu thủ có xG + xA = 0. Cho người không kết thúc: phần điểm cho người không sút, không chuyền quyết định trong "
        "possession có sút. Tổng / dự đoán: tổng điểm các cầu thủ chia cho ŷ − v(∅). Xoá top-1: mức giảm ŷ khi bỏ cầu thủ điểm cao nhất",
        ["Cách chấm", "ρ xG + xA", "ρ triển khai", "Ổn định", "Cho người không kết thúc", "Nhận 0", "Tổng / dự đoán", "Xoá top-1"],
        rows, [2.5, 0.65, 0.65, 0.6, 0.85, 0.6, 0.7, 0.65], size=9, bold_rows=[0])
D.p(f"**Shapley thua ở đâu.** Điểm \"một mình\" v({{i}}) − v(∅) tương quan với xG + xA cao hơn ({f3(so.rho_xg_xa)} so với "
    f"{f3(met.rho_xg_xa)}, {fpp(so.d_xg_xa_p)}) và ổn định hơn ({f2(so.stability)} so với {f2(met.stability)}). GNNExplainer và PageRank "
    f"phân biệt người triển khai tốt hơn ({f3(gx.rho_buildup_nf)} và {f3(prk.rho_buildup_nf)} so với {f3(met.rho_buildup_nf)}; "
    f"{fpp(gx.d_buildup_p)} và {fpp(prk.d_buildup_p)}). Em ghi các kết quả này vào báo cáo tổng kết.")
D.p("**Shapley có gì mà cách khác không có.** Hai điều cùng lúc:")
D.bullet(f"**Là một phép chia đúng nghĩa**: tổng điểm các cầu thủ của một possession bằng đúng ŷ − v(∅) (sai lệch lớn nhất 2e-16). "
         f"Điểm \"một mình\" cộng lại thành {pct(so.sum_ratio)} dự đoán, tức đếm trùng phần công chung; bỏ-một-người chỉ cộng được "
         f"{pct(lo.sum_ratio)}. Trọng số GNNExplainer chuẩn hoá cho tổng bằng 1, không có đơn vị.")
D.bullet(f"**Không có cột nào yếu rõ**: bỏ-một-người có ρ {f3(lo.rho_xg_xa)} và độ ổn định {f2(lo.stability)}; GNNExplainer có độ ổn "
         f"định {f2(gx.stability)} (thấp hơn Shapley, CI 95% của hiệu [{gx.d_stability_ci_low:+.2f}, {gx.d_stability_ci_high:+.2f}]) và "
         f"bỏ cầu thủ đứng đầu theo nó thì ŷ chỉ giảm {f3(gx.deletion_drop)}, ngang ngẫu nhiên ({f3(pft.deletion_random.iloc[0])}); "
         f"TreeSHAP trên VAEP-lite để {pct(vt.zero_share)} cầu thủ nhận 0; xGChain có độ ổn định {f2(ch.stability)}; PageRank có ρ xG + xA "
         f"{f3(prk.rho_xg_xa)}.")
D.h("3.2. Vì sao phải xét mọi nhóm con: trò chơi không cộng tính", 2)
al, phi_ = irow(isum, "mọi cặp"), irow(isum, "|φ| trung bình")
km, kmt = irow(isum, "cặp (kiến tạo, sút): tương tác trung bình"), irow(isum_t, "cặp (kiến tạo, sút): tương tác trung bình")
kp, kpt = irow(isum, "cặp (kiến tạo, sút): phân vị"), irow(isum_t, "cặp (kiến tạo, sút): phân vị")
D.p("Bỏ-một-người (phép che, cách giải thích trực tiếp nhất) và \"một mình\" là hai đầu mút của trung bình mà Shapley lấy: đóng góp "
    "biên khi cả đội có mặt và khi không có ai. Nếu mô hình cộng tính thì ba cách cho cùng kết quả. Em đo trực tiếp bằng chỉ số tương "
    "tác Shapley giữa hai cầu thủ (Grabisch & Roubens, 1999), tính chính xác từ cùng bảng 2^n giá trị:")
D.formula("I_ij = Σ_{S ⊆ N∖{i,j}}  |S|!·(n − |S| − 2)! / (n − 1)!  ·  ( v(S ∪ {i,j}) − v(S ∪ {i}) − v(S ∪ {j}) + v(S) )")
D.p(f"|I_ij| trung bình của một cặp là {al.mean_abs_interaction:.3f}, bằng khoảng {al.mean_abs_interaction / phi_.mean_abs_interaction:.0%} "
    f"của |φ| trung bình của một cầu thủ: trò chơi cách xa cộng tính. Trong possession có sút, cặp (người kiến tạo, người sút) có "
    f"tương tác trung bình {km.mean_interaction:+.3f} trên Euro và {kmt.mean_interaction:+.3f} trên World Cup, âm ở "
    f"{pct(1 - kmt.share_positive)} số possession, và xếp ở phân vị {kpt.mean_interaction:.2f} (CI 95% [{kpt.mean_abs_interaction:.2f}, "
    f"{kpt.share_positive:.2f}]) trong các cặp của cùng possession, thấp hơn rõ mức 0.5 của ngẫu nhiên. Tức là với mô hình, hai người "
    "kết thúc **thay thế nhau**: có một người ở vị trí đó là đủ biết bóng đã vào vùng nguy hiểm. Vì vậy bỏ-một-người đánh giá thấp "
    "chính những người kết thúc (bỏ một người thì người kia vẫn giữ dự đoán), còn \"một mình\" đếm trùng họ. Điều này giải thích hai "
    f"con số {pct(lo.sum_ratio)} và {pct(so.sum_ratio)} ở trên.")
bp = R.interaction_bottom_pairs
D.p("Cộng I_ij cả giải, các cặp âm nhất của Euro 2024 là: "
    + "; ".join(f"{r.name_a} – {r.name_b} ({r.interaction_sum:+.1f})" for r in bp.head(5).itertuples())
    + ". Đây đều là cặp tấn công chủ lực của cùng một đội. Các cặp dương nhất là trung vệ với thủ môn, giá trị mỗi lần rất nhỏ. Em "
    "không trình bày bảng này như bảng xếp hạng cặp phối hợp; nó mô tả cấu trúc trò chơi mà mô hình học được. Đại lượng này chỉ "
    "định nghĩa được khi người chơi là cầu thủ.")
D.h("3.3. Điểm Shapley không phụ thuộc lần huấn luyện", 2)
D.p(f"Em tính lại Shapley trên hai mô hình GAT seed 43 và 44 đã lưu. Tương quan xếp hạng cả giải giữa các seed từ "
    f"{f2(sa.season_p90_spearman.min())} đến {f2(sa.season_p90_spearman.max())} (World Cup {f2(sat.season_p90_spearman.min())} đến "
    f"{f2(sat.season_p90_spearman.max())}); theo (trận, đội) từ {f2(sa.team_match_spearman_mean.min())} đến "
    f"{f2(sa.team_match_spearman_mean.max())}. Tương quan với xG + xA trên test Euro của ba seed là "
    + ", ".join(f3(x) for x in sr.rho_xg_xa[:3]) + "; seed 42 dùng trong báo cáo không phải seed cao nhất. Trong từng possession mức "
    f"đồng thuận thấp hơn (Spearman {f2(sa.possession_spearman_mean.min())} đến {f2(sa.possession_spearman_mean.max())}), nên hình chia "
    "công của một pha bóng cụ thể nên được đọc như minh hoạ, còn điểm tổng hợp của cầu thủ thì vững.")

# =========================================================================== 4
D.h("4. Đính chính so với báo cáo 21/11", 1)
D.p("Khi rà lại toàn bộ pipeline để trả lời thầy, em tìm ra các điểm sau và đã sửa:")
st, stt = R.sh_stab, R.sh_stab_t
ts = R.sh_tott_sum.set_index("column")
D.bullet("**Câu \"điều mô hình cây không cho\"** (mục 2.1 báo cáo 21/11) sai, đã thay bằng lập luận ở mục 2 của báo cáo này.")
D.bullet(f"**Độ ổn định của GNNExplainer bị đo thiệt.** Báo cáo 21/11 ghi 0.65 (Euro) vì em đo trên XAI_norm, điểm đã chuẩn hoá "
         f"min-max trong đội rồi mới chia cho số phút. Đo trên điểm gốc như các cách khác thì được {f2(row(st, 'xai_norm').rho_split_half)} "
         f"(Euro) và {f2(row(stt, 'xai_norm').rho_split_half)} (World Cup). Shapley vẫn cao hơn ({f2(row(st, sel).rho_split_half)} và "
         f"{f2(row(stt, sel).rho_split_half)}; trên World Cup CI 95% của hiệu [{gx.d_stability_ci_low:+.2f}, {gx.d_stability_ci_high:+.2f}]) "
         "nhưng khoảng cách hẹp hơn em đã viết.")
D.bullet("**Phần lớn trận Euro thuộc tập train của GNN**, nên với độ ổn định và xếp hạng cả giải em lấy World Cup làm con số chính.")
D.bullet(f"**Đội hình tiêu biểu UEFA không phân biệt được Shapley với GNNExplainer.** Báo cáo 21/11 ghi 9 so với 6 trong 10 cầu thủ; "
         f"con số 6 cũng do cộng XAI_norm qua các trận. Cộng điểm gốc thì GNNExplainer được {int(ts.loc['xai_norm'].n_in_top25pct_of_position)}, "
         f"Shapley {int(ts.loc['shap'].n_in_top25pct_of_position)}.")
D.bullet("**Loạt sút luân lưu** (24 quả ở Euro, xG tổng 18.8, đều ở các trận train) bị tính vào xG + xA, xGChain và dữ liệu khớp của "
         "xT, VAEP-lite. Em bỏ chúng ở bước tiền xử lý. Đồ thị possession không đổi cái nào, mô hình GNN và giá trị Shapley của từng "
         f"possession giữ nguyên; tương quan của Shapley trên test Euro vẫn là {f3(S['sel'].rho_mean)}, trên World Cup đổi từ 0.556 "
         f"thành {f3(S['sel_t'].rho_mean)}; các baseline xT và VAEP-lite đổi nhẹ.")
D.bullet("**Ghi chú về ablation của GAT** (một seed): bỏ đặc trưng cạnh hoặc đặc trưng mức đồ thị không làm giảm hiệu năng. Vì "
         "vậy việc GAT hơn GCN không nên được hiểu là nhờ 9 đặc trưng cạnh; báo cáo tổng kết nêu rõ điều này ở mục 5.2.")

# =========================================================================== 5
D.h("5. Phân định với khóa luận cùng hướng", 1)
D.p("Hai đề tài chung dữ liệu StatsBomb và chung bài toán nền (dự đoán possession có dẫn đến cú sút bằng GNN trên đồ thị chuyền "
    "bóng). Chúng khác nhau ở câu hỏi nghiên cứu, ở đối tượng được giải thích và ở cách kiểm chứng:")
rows = [
    ["Câu hỏi", "Kiến trúc GNN nào dự đoán tốt; lời giải thích mức đường chuyền có đáng tin không; chỉ số trung tâm lai xếp hạng cầu thủ cả mùa thế nào",
     "Xác suất của một pha bóng chia cho từng cầu thủ thế nào cho cộng đủ và có kiểm chứng"],
    ["Dữ liệu", "Premier League 2015/16, kiểm thử ngoài trên La Liga 2015/16", "Euro 2024, kiểm thử ngoài trên World Cup 2022"],
    ["Mô hình và mốc so sánh", "GCN, MPNN, GATv2, GraphSAGE và ba mô hình bảng (LR, RF, ANN), 5 seed", "GCN, GATv2 (3 seed); mốc so sánh là chỉ số bóng đá: xT, VAEP-lite, xGChain, xGBuildup"],
    ["Đối tượng giải thích", "Đường chuyền (cạnh): GNNExplainer, PGExplainer, phép che từng cạnh", "Cầu thủ (đỉnh) như người chơi của trò chơi hợp tác: Shapley chính xác, tương tác giữa hai cầu thủ"],
    ["Điểm cầu thủ", "Hybrid Centrality = α·hạng Betweenness + (1−α)·hạng điểm XAI, theo mùa, α* = 0.70", "Tổng giá trị Shapley qua các possession, theo trận; phép kết hợp với centrality cho α* = 0 và không dùng"],
    ["Kiểm chứng", "Tương quan với xT, xA, key pass mỗi 90 phút; giao thức chia đôi tập trận", "xG + xA theo (trận, đội), nhóm người triển khai, tính cộng đủ, xoá cầu thủ, độ vững theo seed, đối chứng TreeSHAP trên VAEP-lite"],
]
D.table("Khóa luận (Premier League) và đồ án này (Euro 2024)", ["", "Khóa luận", "Đồ án này"], rows, [1.3, 2.7, 2.7],
        aligns=["left", "left", "left"], size=9.5)
bt = M.read_csv(R.out / "hc_alpha_by_target.csv")
xt_row = bt[bt.target.str.contains("xT")].iloc[0] if bt is not None and bt.target.str.contains("xT").any() else None
D.p("**Vì sao cùng một công thức mà khóa luận chọn α bằng 0.70 còn đồ án chọn α bằng 0.** Hai nơi chọn α theo hai nhãn khác nhau. Khóa luận "
    "chọn theo xT mỗi 90 phút, một nhãn đo việc đưa bóng lên, vốn đã tương quan với centrality. Đồ án chọn theo xG + xA, nhãn về sút "
    "và kiến tạo. "
    + (f"Chính dữ liệu của đồ án cũng cho thấy điều đó: đổi nhãn sang đóng góp xT thì α* trên validation là {f2(xt_row.alpha_star)} "
       "thay vì 0 (bảng α theo nhãn ở mục 5.4 báo cáo tổng kết). " if xt_row is not None else "")
    + "Hai kết quả vì vậy không mâu thuẫn: centrality bổ sung thông tin về luân chuyển bóng, không bổ sung thông tin về cơ hội ghi bàn.")
D.p("Trong báo cáo tổng kết, phần kết hợp với centrality của đồ án đã được thu gọn thành một mục ngắn dẫn tới Shapley. Đồ án không "
    "dùng PGExplainer, không dùng phép che từng cạnh, không so sánh kiến trúc GNN hay mô hình bảng.")

# =========================================================================== 6
D.h("6. Việc tiếp theo và nội dung xin ý kiến", 1)
D.bullet("Cập nhật slide theo lập luận mới (bản giữa kỳ còn trình bày Hybrid Centrality là đóng góp chính).")
D.bullet("Hoàn thiện báo cáo tổng kết; bản nháp hiện tại đã có các mục 4.6 và 5.8–5.11 cho những nội dung trên.")
qs = [
    ("Về lập luận cho đóng góp.", "Em đề nghị phát biểu đóng góp là \"một phép chia xác suất của pha bóng cho mọi cầu thủ tham gia, cộng "
     "đủ thành dự đoán, đã kiểm chứng trên nhiều tiêu chí\", không phát biểu là \"điểm số tương quan với xG + xA tốt nhất\". Thầy thấy "
     "cách phát biểu này đã đủ chặt chưa ạ?"),
    ("Về điểm \"một mình\".", "Nó tương quan với xG + xA cao hơn Shapley nhưng cộng thừa 30% dự đoán. Em nên trình bày nó như một đối "
     "chứng (như hiện tại), hay thầy muốn em phân tích sâu hơn vì sao đóng góp biên ở nhóm nhỏ khớp với xG + xA hơn ạ?"),
    ("Về tiêu chí người triển khai.", "Em dùng xGBuildup trong nhóm cầu thủ có xG + xA = 0. Ở tiêu chí này GNNExplainer và PageRank hơn "
     "Shapley. Thầy có gợi ý nhãn nào tốt hơn để kiểm chứng đóng góp của người không sút, không kiến tạo không ạ?"),
    ("Về phân định với khóa luận.", "Bảng ở mục 5 đã đủ để tách hai đề tài chưa ạ, hay em cần đổi thêm điều gì?"),
]
for i, (head, body) in enumerate(qs, start=1):
    D.p(f"**Câu {i}. {head}** {body}", after=5)

D.p("")
D.p("Em xin chân thành cảm ơn thầy đã đọc và góp ý cho em", align="right", italic=True)
D.save()
print("Đã tạo", OUT)
