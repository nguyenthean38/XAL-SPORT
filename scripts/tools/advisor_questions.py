"""Trả lời 20 câu hỏi của thầy ở buổi vấn đáp. Dùng chung cho báo cáo 01/12 và tài liệu ôn tập, mọi con số đọc từ outputs/.

``answers(R, M)`` trả danh sách (nhóm, số câu, câu hỏi, trả lời, căn cứ). ``R``: make_report.Results; ``M``: module make_report.
"""
import pandas as pd


def answers(R, M) -> list[tuple[str, int, str, str, str]]:
    f2, f3, pct, ci, ci0 = M.f2, M.f3, M.pct, M.ci, M.ci0
    B, F = M.Bench(R), M.seq_facts(R)
    W = M.WC_ALL
    agg, seq, end, vaep = (F["cmp"][(W, k)] for k in ("agg", "seq", "end", "vaep"))
    qs, qe = F["qual"][(W, "seq")], F["qual"][(W, "end")]
    ce, ca = F["conc"][(W, "end")], F["conc"][(W, "agg")]
    w = R.il_sum.set_index("dataset").loc["World Cup 2022"]
    pf = R.credit_profile_t
    me, gx, so, lo, ch, tv = (R.row(pf, c) for c in (R.sh_sel, "xai_norm", "solo", "leave_one_out", "xgchain", R.vsel["selected"]))
    sa = R.seed_agreement_t
    b = lambda met, m, mode="mean": f3(B.g(met, m, mode)["mean"])
    rn, r = B.g("deletion_auc", "gnnexplainer_n"), B.g("deletion_auc", "gnnexplainer")
    win, lose, tot = B.all_gx_worse()
    d = R.iv_disc.set_index("column")
    i5 = R.iv_ind[R.iv_ind.given != "xG + xA"].set_index("column")
    fx = R.iv_fc[R.iv_fc.target == "xG + xA"].set_index("column")
    ft = R.out_t / "full_test"
    cs = pd.read_csv(ft / "classification_summary_seeds.csv").query("subset == 'mọi trận (64)'").set_index("arch")
    cm = pd.read_csv(ft / "classification_metrics.csv").query("subset == 'mọi trận (64)'").set_index("column")
    ag = F["pair"] if "pair" in F else None
    gap = max(m["max_efficiency_gap"] for m in R.sh_info_t["summary"])
    e = lambda met, m: f3(B.e.loc[(M.XB_ALL, met, m)]["mean"])
    st = lambda k, m: f3(B.st.loc[(k, "spearman", m)]["mean"])
    pl = R.xc_pl.set_index("column")
    gn = pl.loc["gnnexplainer_n"]
    rb = R.xc_rb.set_index(["mode", "target", "metric", "method"])["mean"]
    xi = R.xc_info["restricted"]
    nseed = 1 + sum(v is not None for v in R.xb_seeds.values())

    G1, G2, G3 = "Về đồ thị và đặc trưng", "Về tính mới và đóng góp", "Về giải thích và đánh giá lời giải thích"
    return [
        (G1, 1, "18 đặc trưng là của đỉnh, vậy 9 đặc trưng là gì? Chín cạnh là sao?",
         "9 là số **đặc trưng của mỗi cạnh**, không phải 9 cạnh. Một cạnh là các đường chuyền từ cầu thủ A đến cầu thủ B trong pha bóng; chín đặc trưng của nó là: tỉ trọng "
         "số đường chuyền, tỉ lệ thành công, độ dài trung bình, độ tiến về phía trước trung bình, điểm đến trung bình (x, y), tỉ lệ chuyền khi bị áp lực, điểm xuất phát "
         "trung bình (x, y). Số cạnh thì mỗi pha bóng một khác.", "src/xai_football/graphs/possession_graph.py, EDGE_FEATURES"),
        (G1, 2, "18 đặc trưng của cầu thủ gồm những gì?",
         "Vị trí trên sân (5): x, y trung bình, x lớn nhất, x lần chạm đầu, x lần chạm cuối. Khối lượng tham gia (5): số lần chạm, số đường chuyền đi, số lần nhận bóng, số lần "
         "dẫn bóng, tổng quãng tiến bóng. Bối cảnh (2): tỉ lệ bị áp lực, thứ tự xuất hiện trong pha bóng. Nhóm vị trí thi đấu (4, dạng 0/1). Bổ sung (2): tỉ lệ chuyền thành công, "
         "khoảng cách trung bình tới khung thành. Tổng 5 + 5 + 2 + 4 + 2 = 18.", "possession_graph.py, NODE_FEATURES"),
        (G1, 3, "Mỗi đỉnh là một cầu thủ, đúng không? 18 đặc trưng của một cầu thủ có giống nhau trên mọi đồ thị không?",
         "Đúng, mỗi đỉnh là một cầu thủ của đội cầm bóng có tham gia pha bóng. Đặc trưng **tính lại cho từng pha bóng** từ các hành động của cầu thủ trong chính pha bóng đó, nên cùng "
         "một cầu thủ ở hai pha bóng có hai vector khác nhau; chỉ nhóm vị trí thi đấu là thường giữ nguyên.", "possession_graph.py, hàm possession_to_graph"),
        (G1, 4, "Hai cầu thủ chuyền qua lại nhiều lần mà gộp thành một cạnh thì có mất thông tin không?",
         f"Có. Cạnh gộp giữ số lượng và các giá trị trung bình, mất thứ tự và vị trí của từng lần chuyền. Đo trên World Cup: {pct(w.share_poss_level2)} pha bóng có cạnh bị gộp, "
         f"{pct(w.share_passes_merged)} đường chuyền không còn cạnh riêng. Em dựng lại đồ thị không gộp, có thứ tự, huấn luyện lại 3 seed: AUC-ROC {f3(seq.auc_roc)} so với "
         f"{f3(agg.auc_roc)}, tức mất thông tin nhưng không ảnh hưởng đo được tới dự đoán. Điểm cầu thủ thì tương quan với xG + xA giảm nhẹ nhưng có ý nghĩa ({f3(qs.rho_xg_xa_new)} so với "
         f"{f3(qs.rho_xg_xa_old)}).", "bước 20, 21; mục 5.12, 5.13 báo cáo tổng kết"),
        (G1, 5, "A chuyền B và B chuyền lại A có tính là hai cạnh không? B lại chuyền A lần nữa thì là 3 cạnh hay 2 cạnh?",
         "A→B và B→A là **hai cạnh** vì đồ thị có hướng. Lần chuyền thứ ba trùng hướng với một cạnh đã có thì gộp vào cạnh đó, nên vẫn **2 cạnh**, đặc trưng tỉ trọng của cạnh đó tăng. "
         "Ví dụ này được viết thành kiểm thử tự động: 2 cạnh khi gộp, 3 cạnh khi không gộp.", "tests/test_sequence_variants.py"),
        (G1, 6, "Với chuỗi A→B, B→A rồi A sút ghi bàn, đồ thị có gộp lại không? Có mất thông tin không (ví dụ vị trí đối phương)?",
         f"Có 2 đỉnh và 2 cạnh, không cạnh nào bị gộp. **Cú sút không nằm trong đồ thị**: chuỗi bị cắt trước cú sút để không lộ đáp án. Vị trí đối phương không có, vì dữ liệu chỉ ghi sự "
         f"kiện có bóng; thông tin gần nhất là cầu thủ có bị áp lực không. Thứ mất đi và có ảnh hưởng là **trạng thái cuối** của chuỗi: thêm nó vào đỉnh thì AUC-ROC lên {f3(end.auc_roc)}, "
         f"nhưng {pct(ce.last_player_share_of_abs_phi)} điểm dồn vào người giữ bóng cuối (đồ thị hiện tại {pct(ca.last_player_share_of_abs_phi)}), nên em không đưa vào mô hình chính.",
         "mục 5.13"),
        (G1, 7, "Có so sánh VAEP-lite với GAT không? Trình bày so sánh giữa các mô hình.",
         f"Có. World Cup 2022, 64 trận chưa từng thấy, AUC-ROC / AUC-PR: VAEP-lite {f3(cm.loc['vaep_euro'].auc_roc)} / {f3(cm.loc['vaep_euro'].auc_pr)}; GAT (3 seed) "
         f"{f3(cs.loc['GAT'].auc_roc_mean)} / {f3(cs.loc['GAT'].auc_pr_mean)}; GCN (3 seed) {f3(cs.loc['GCN'].auc_roc_mean)} / {f3(cs.loc['GCN'].auc_pr_mean)}; xT "
         f"{f3(cm.loc['xt_euro'].auc_roc)} / {f3(cm.loc['xt_euro'].auc_pr)}. VAEP-lite dự đoán tốt hơn vì nó nhìn trạng thái cuối của chuỗi, không phải vì nhìn từng hành động (bước 20, 21). "
         "Em không tuyên bố dự đoán tốt hơn.", "outputs/wc2022/full_test"),
        (G2, 8, "Giới khoa học quốc tế đã có công bố nào làm bài toán như vậy chưa?",
         "Từng phần đã có, em đọc và nêu tên được; trong các bài đó chưa có bài nào kết hợp cả ba: GNN trên đồ thị chuyền bóng của từng pha bóng, hàm giá trị là dự đoán của chính GNN đó, Shapley chính "
         "xác cho mọi cầu thủ, kèm độ đo chấm lời giải thích. **SoccerAI** (ĐH Bologna, 2025, trang dự án): GNN dự đoán cú sút và giải thích bằng GNNExplainer, nhưng phần giải thích trên trang chỉ có hình minh "
         "hoạ, không có độ đo. **Cefis, Metulini & Carpita (2026)**: Shapley giới hạn theo mạng chuyền bóng, hàm giá trị từ XGBoost, và bài ghi “global efficiency no longer holds in general”. "
         "**Zúñiga-Leyton et al. (2026, Scientific Reports)**: Shapley trên mạng chuyền cả trận, không giải thích mô hình học máy nào. **Chứng minh thế nào**: không so số trực tiếp được vì khác dữ liệu và "
         f"nhãn, nên em đặt cách giải thích của họ lên cùng GNN của em. GNNExplainer: Deletion AUC {b('deletion_auc', 'gnnexplainer_n')} (tốt nhất) so với Shapley {b('deletion_auc', 'shapley')}. Ý tưởng giới hạn "
         f"nhóm của Cefis: Deletion AUC ngang ({rb[('mean', 'pred', 'deletion_auc', 'restricted')]:.4f} và {rb[('mean', 'pred', 'deletion_auc', 'shapley')]:.4f}) nhưng chỉ cộng đúng ở "
         f"{pct(xi['share_exact_restricted_ge3'])} pha bóng từ 3 cầu thủ, Shapley đầy đủ thì mọi pha. Em chưa tái lập bài Cefis trên dữ liệu của họ.",
         "Cefis et al. (2026), mục 2 và trang 15; SoccerAI (2025); Zúñiga-Leyton et al. (2026); mục 2.5 và 5.14"),
        (G2, 9, "Nhóm có đề xuất mô hình hoặc kiến trúc mới không, hay chỉ cài đặt lại mô hình của người khác?",
         "Không có kiến trúc mới. GATv2 (Brody et al., 2022), GNNExplainer (Ying et al., 2019), giá trị Shapley (1953) đều có sẵn, dùng qua PyTorch Geometric hoặc tự cài theo công thức. Phần của "
         "nhóm là định nghĩa trò chơi hợp tác giữa cầu thủ trên GNN, tính chính xác, và cách kiểm chứng.", "mục 1.2"),
        (G2, 10, "Vậy đóng góp của nhóm ở đây là gì?",
         "Một đóng góp chính: **phương pháp giải thích** cho bài toán chia công cho cầu thủ, trung thành với mô hình hơn GNNExplainer, và ổn định hơn khi chạy lại và khi đầu vào bị nhiễu. Các phần đi kèm: bộ kiểm chứng trên giải ngoài; "
         "hai lỗi phương pháp được phát hiện và sửa (rò rỉ nhãn qua cách cắt pha bóng, lỗi hàm mục tiêu khi chạy GNNExplainer theo lô); phát hiện rằng thêm trạng thái cuối làm dự đoán tốt hơn "
         "nhưng phép chia công xấu đi.", "mục 1.1, 1.2"),
        (G2, 11, "Chứng minh đóng góp đó bằng cách nào?",
         f"Bằng độ đo có trong tài liệu, trên 64 trận mô hình chưa từng thấy. Deletion AUC (thấp là tốt): Shapley {b('deletion_auc', 'shapley')}, GNNExplainer quy từ cạnh "
         f"{b('deletion_auc', 'gnnexplainer')}, GNNExplainer mặt nạ đỉnh {b('deletion_auc', 'gnnexplainer_n')}, ngẫu nhiên {b('deletion_auc', 'random')}, tốt nhất có thể "
         f"{b('deletion_auc', 'best')}. Shapley hơn có ý nghĩa ở {win}/{tot} so sánh, kể cả khi bỏ cầu thủ theo cách nó không được tính trên đó. Các phần cộng lại đúng bằng mức chênh dự đoán (sai "
         f"lệch {gap:.0e}); kết quả giữ trên cả {nseed} mô hình GAT khác seed (bảng ở mục 5.14); xếp hạng cả giải giữa ba seed tương quan {f2(sa.season_p90_spearman.min())}–{f2(sa.season_p90_spearman.max())}.", "bước 22; mục 5.14"),
        (G2, 12, "Đề xuất tiêu chí đánh giá cầu thủ mới thì nó có lợi ích và điểm mạnh gì, tại sao phải dùng thêm?",
         f"Ba điều đo được. (1) Thông tin mới: khi đã biết xG + xA, xGChain, xGBuildup, xT, VAEP-lite, điểm Shapley còn tính độc lập I = {f3(i5.loc['shap'].independence)} "
         f"{ci0(i5.loc['shap'].ci_low, i5.loc['shap'].ci_high)} (xGChain {f3(i5.loc['xgchain'].independence)}). (2) Phân biệt cầu thủ: D = {f3(d.loc['shap'].discrimination)} so với "
         f"{f3(d.loc['xg_xa'].discrimination)} của xG + xA. (3) Chấm được người mà xG + xA bỏ qua: {pct(pf.zero_label_share.iloc[0])} cầu thủ-trận có xG + xA = 0. Điều chưa có: nó **không** dự báo "
         f"thành tích sau đó tốt hơn GNNExplainer ({f3(fx.loc['shap'].rho)} và {f3(fx.loc['xai_raw'].rho)}), kém \"một mình\" ({f3(fx.loc['solo'].rho)}), và Integrated Gradients cho điểm cầu thủ ngang "
         f"hoặc nhỉnh hơn (độ phân biệt {f3(pl.discrimination['ig'])}).",
         "Franks et al. (2016), phương trình 2 và 8; Davis et al. (2024), trang 6992; mục 5.15"),
        (G2, 13, "Ngoài việc khảo sát và thực nghiệm lại các mô hình dự đoán thì còn đóng góp gì nữa không?",
         f"Có; chạy lại mô hình dự đoán chỉ để có mốc. Còn: phương pháp giải thích ở mức cầu thủ; bộ so sánh {tot} phép với GNNExplainer; đo giá trị của điểm cầu thủ bằng khung của Franks et al.; các "
         f"phát hiện (PageRank không bổ sung thông tin, α* = {R.alpha_star:.0f}; người kiến tạo và người sút thay thế nhau với mô hình; dự đoán tốt hơn không cho phép chia công tốt hơn); hai lỗi phương "
         "pháp đã sửa.", "mục 5.4, 5.10, 5.13, 5.14, 5.15"),
        (G2, 14, "Nếu cho tiêu chí đó là quan trọng thì phải chứng minh sự quan trọng của nó bằng cách nào?",
         f"Ba lớp. **Bài báo**: trung thành (Petsiuk 2018, Samek 2017, Nauta 2023), cộng đủ (Lundberg & Lee 2017, Sundararajan 2017), ổn định (Franks 2016, Davis 2024). **Hậu quả khi vi phạm**: \"một "
         f"mình\" cộng thành {pct(so.sum_ratio)}, bỏ-một-người {pct(lo.sum_ratio)}; TreeSHAP trên VAEP-lite để {pct(tv.zero_share)} cầu thủ nhận 0; xGChain có độ ổn định {f2(ch.stability)}. "
         f"**Lợi ích**: cách chấm ổn định hơn thì thường dự báo tốt hơn (tương quan hạng {f2(R.iv_info['link']['xG + xA']['spearman_stability_vs_forecast'])} trên "
         f"{R.iv_info['link']['xG + xA']['n_methods']} cách chấm, chỉ là mô tả). Tiêu chí độ phủ thì chỉ động cơ có bài báo (Decroos 2019, 2020), tên tiêu chí là của nhóm. Chưa có chuyên gia xác nhận.",
         "mục 4.7, 5.9, 5.15"),
        (G3, 15, "Từ kết quả dự đoán, bước tiếp theo là giải thích? Rồi sẽ làm gì với lời giải thích đó?",
         "Đúng. Dự đoán cho xác suất pha bóng dẫn đến cú sút; giải thích chia xác suất đó cho từng cầu thủ. Dùng lời giải thích để: cộng thành điểm cầu thủ theo trận và theo giải rồi xếp hạng; xem trong "
         "một pha bóng ai quan trọng; tìm cặp cầu thủ bổ trợ hay thay thế nhau.", "mục 1.1, 5.5, 5.10"),
        (G3, 16, "Tại sao lại cắt bỏ cầu thủ ra khỏi pha bóng?",
         "Vì hai việc. Để **tính** Shapley: đóng góp của một người là mức thay đổi dự đoán khi có và không có người đó, trung bình trên mọi nhóm đồng đội. Để **kiểm tra**: nếu lời giải thích nói đúng ai quan "
         "trọng thì bỏ người đó dự đoán phải đổi mạnh (“The deletion metric measures the drop in the probability of a class”). Cắt bỏ bằng hai cách, thay bằng cầu thủ trung bình và xoá hẳn, vì kết quả phụ "
         "thuộc cách định nghĩa vắng mặt; cả hai đều đưa mô hình ra ngoài phân phối huấn luyện (Hooker et al., 2019), là giới hạn phải nói.",
         "Petsiuk et al. (2018), mục 1 và 4.1; Covert et al. (2021); Hooker et al. (2019)"),
        (G3, 17, "Dùng độ đo gì để đánh giá chất lượng của một lời giải thích?",
         "Chính: Deletion AUC và Insertion AUC ở mức cầu thủ (Petsiuk 2018), kèm AOPC (Samek 2017). Phụ: cộng đủ; lặp lại khi khởi tạo lại và ổn định khi nhiễu (Nauta 2023, Agarwal 2023); fidelity+ / fidelity− ở "
         "mức cạnh cho GNNExplainer (Yuan 2022). Tương quan với xG + xA chỉ là phép kiểm tra ngoài mô hình.", "mục 1.1, 4.7"),
        (G3, 18, "Đóng góp là đưa ra mô hình dự đoán tốt hơn, hay phương pháp giải thích tốt hơn?",
         f"**Phương pháp giải thích.** Về dự đoán GAT thua VAEP-lite ({f3(agg.auc_roc)} so với {f3(vaep.auc_roc)}).", "mục 1.1"),
        (G3, 19, "Mục đích cuối cùng của nhóm là gì?",
         "Đánh giá đóng góp tấn công của từng cầu thủ bằng cách chia xác suất mà mô hình dự đoán cho những người tham gia pha bóng. Vì mục đích là chia theo mô hình nên độ đo chính là độ trung thành với mô hình; "
         "“The claim of the research should match the type of the evaluation.”", "Doshi-Velez & Kim (2017), mục 5; Davis et al. (2024), trang 7002"),
        (G3, 20, "Nếu nói phương pháp của mình giải thích tốt hơn GNNExplainer thì chứng minh trên độ đo nào?",
         f"Trên **Deletion AUC** và **Insertion AUC** mức cầu thủ: {b('deletion_auc', 'shapley')} / {b('insertion_auc', 'shapley')} so với {b('deletion_auc', 'gnnexplainer')} / "
         f"{b('insertion_auc', 'gnnexplainer')} (quy từ cạnh) và {b('deletion_auc', 'gnnexplainer_n')} / {b('insertion_auc', 'gnnexplainer_n')} (mặt nạ đỉnh, đã dò tham số theo đúng độ đo này). Hiệu "
         f"Deletion AUC so với bản mặt nạ đỉnh {f3(-rn.diff_ref_minus)}, CI 95% {ci(-rn.diff_ci_high, -rn.diff_ci_low)}; hơn ở {pct(rn.share_ref_less)} pha bóng, bằng {pct(rn.share_tie)}, kém "
         f"{pct(rn.share_ref_greater)}. Lặp lại khi khởi tạo lại {st('restart', 'shapley')} so với {st('restart', 'gnnexplainer')} và {st('restart', 'gnnexplainer_n')}; ổn định khi nhiễu "
         f"{st('noise', 'shapley')} so với {st('noise', 'gnnexplainer')} và {st('noise', 'gnnexplainer_n')}. **Không hơn**: ổn định giữa hai nửa số trận so với bản mặt nạ đỉnh ({f3(me.stability)} và {f3(gn.stability)}, chưa có "
         f"ý nghĩa); tương quan xG + xA (ngang); người triển khai bóng (thua, {f3(me.rho_buildup_nf)} so với {f3(gx.rho_buildup_nf)} và {f3(gn.rho_buildup_nf)}); fidelity+ mức cạnh (thua, {e('fidelity_plus', 'shapley')} so với "
         f"{e('fidelity_plus', 'gnnexplainer')}).",
         "Petsiuk et al. (2018), mục 4.1; mục 5.14"),
    ]
