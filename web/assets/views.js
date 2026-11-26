/* Các trang: Tổng quan, Dự đoán, Cầu thủ, So sánh cách chấm, Phương pháp. Mọi con số đọc từ WC.core (bước 10 – 18). */
"use strict";

const ALL = "mọi trận (64)";
const MODEL_ROWS = [["gat_42", "GAT (seed 42)", "var(--s1)"], ["gcn_42", "GCN (seed 42)", "var(--s2)"], ["xt_euro", "xT", "var(--s3)"], ["vaep_euro", "VAEP-lite", "var(--s4)"]];
const metric = (col, subset = ALL) => WC.core.prediction.metrics.find((r) => r.column === col && r.subset === subset);
const ciOf = (col, m) => WC.core.prediction.ci.find((r) => r.column === col && r.metric === m);
const seedsOf = (arch, subset = ALL) => WC.core.prediction.seeds.find((r) => r.arch === arch && r.subset === subset);
const prof = (col, euro) => (euro ? WC.core.credit.profile_euro : WC.core.credit.profile).find((r) => r.column === col);
const SEL = () => WC.core.selection.shapley.selected;
const VSEL = () => WC.core.selection.vaep_shap.selected;
const METHOD_VI = () => ({
  [SEL()]: ["Shapley chính xác trên GAT", "chia ŷ − v(∅) cho mọi cầu thủ, xét hết 2ⁿ nhóm con"],
  solo: ["Một mình trên GAT", "v({i}) − v(∅): chỉ có một mình cầu thủ đó"],
  leave_one_out: ["Bỏ-một-người trên GAT", "v(N) − v(N∖i): thiếu cầu thủ đó thì giảm bao nhiêu"],
  xai_norm: ["GNNExplainer", "trọng số cạnh quy về hai đầu đường chuyền"],
  [VSEL()]: ["TreeSHAP trên VAEP-lite", "chia dự đoán của mô hình cây cho người thực hiện hành động"],
  vshap_action: ["TreeSHAP trên VAEP-lite, mọi hành động", "cộng phần của hành động hiện tại, thang log-odds"],
  vaep_contrib: ["VAEP-lite gốc", "Σ V(a) các hành động của cầu thủ"],
  xt_contrib: ["xT", "Σ mức tăng Expected Threat của chuyền và dẫn bóng"],
  xgchain: ["xGChain", "xG của pha bóng cho mọi người tham gia"],
  c_norm: ["PageRank", "độ trung tâm trên mạng chuyền bóng cả trận"],
});
const stat = (label, value, sub) => h("div.card", h("div.stat", h("span.label", label), h("span.value", value), sub ? h("span.sub", sub) : null));
const pm = (mean, sd, d = 3) => `${f(mean, d)} ± ${f(sd, d)}`;

/* ====================================================================== */
function viewOverview(root) {
  const C = WC.core, T = C.provenance.target, S = C.provenance.source, gat = seedsOf("GAT"), sh = prof(SEL()), she = prof(SEL(), true);
  const gx = prof("xai_norm"), tv = prof(VSEL()), solo = prof("solo"), loo = prof("leave_one_out");
  const euroGat = C.prediction.euro_benchmark.find((r) => r.model === "GAT" && r.split === "test");
  const vaep = metric("vaep_euro"), g42 = metric("gat_42");
  const del1 = (meth) => C.credit.deletion.find((r) => r.subset.startsWith("mọi pha bóng") && r.k === 1 && r.method === meth);
  const sa = C.credit.seed_agreement.map((r) => r.season_p90_spearman);
  const example = h("div.card", h("div.loading", "Đang nạp ví dụ…"));
  root.append(
    h("header", h("span.eyebrow", "Đồ án CNTT · XAI cho mạng chuyền bóng"),
      h("h1", "Ai đóng góp bao nhiêu vào một pha tấn công?"),
      h("p.lead", `Một mạng nơ-ron đồ thị (GAT) học trên ${S.competition} dự đoán pha bóng nào dẫn đến cú sút. Trang này đem nguyên mô hình đó sang ${T.competition}, ` +
        "một giải nó chưa từng thấy, rồi chia từng dự đoán cho các cầu thủ tham gia bằng giá trị Shapley chính xác.")),
    h("div.protocol",
      h("div.box", h("span.eyebrow", "Học"), h("span.big", S.competition),
        h("span.muted", `${S.n_matches} trận, chia theo trận ${S.split_matches.train} / ${S.split_matches.val} / ${S.split_matches.test} (train / val / test). GAT và GCN, mỗi loại 3 seed. Ngưỡng phân loại và biến thể Shapley chọn trên val.`)),
      h("div.arrow", h("span", "giữ nguyên trọng số, không tinh chỉnh"), s("svg", { width: 44, height: 16, viewBox: "0 0 44 16", "aria-hidden": "true" }, s("path", { d: "M0 8H40M33 2L41 8L33 14", fill: "none", stroke: "currentColor", "stroke-width": 2 }))),
      h("div.box.test", h("span.eyebrow", "Thử"), h("span.big", T.competition),
        h("span.muted", `${T.n_matches} trận, ${fi(T.n_graphs)} pha bóng dựng được đồ thị (${fpct(T.pos_rate_graphs)} có cú sút), ${fi(C.shapley_info.n_coalitions)} nhóm con cầu thủ được chạy qua mô hình.`))),
    h("div.grid.g4",
      stat("AUC-ROC của GAT trên World Cup", pm(gat.auc_roc_mean, gat.auc_roc_std), `3 seed · trên test Euro: ${f(euroGat.auc_roc_mean, 3)}`),
      stat("Shapley so với xG + xA", f(sh.rho_xg_xa, 3), `Spearman trung bình ${sh.n_team_matches} đội-trận · Euro: ${f(she.rho_xg_xa, 3)}`),
      stat("Độ ổn định của điểm Shapley", f(sh.stability, 2), `trận lẻ so với trận chẵn · khoảng 95%: ${f(sh.stability_ci_low, 2)} – ${f(sh.stability_ci_high, 2)}`),
      stat("Đối chiếu với kết quả đã lưu", `${C.summary.n_passed}/${C.summary.n_checks}`, "phép chạy lại từ checkpoint cho đúng số cũ")),
    h("section.section", h("div.head", h("h2", "Kết quả chính"), h("p.muted", "Viết đúng như số liệu cho thấy, kể cả chỗ Shapley không đứng đầu.")),
      h("div.findings",
        finding(f(gat.auc_roc_mean, 3), "AUC-ROC, 3 seed", ["Mô hình học ở Euro vẫn dự đoán được ở World Cup. ", h("strong", `AUC-PR ${f(gat.auc_pr_mean, 3)}`), `, so với ${f(euroGat.auc_pr_mean, 3)} trên phần test của Euro. Không có trận nào của World Cup nằm trong dữ liệu học.`]),
        finding(f(vaep.auc_roc, 3), "AUC-ROC của VAEP-lite", ["GAT không phải mô hình dự đoán tốt nhất. ", h("strong", "VAEP-lite, một mô hình cây, dự đoán tốt hơn"), ` (GAT seed 42: ${f(g42.auc_roc, 3)}). GAT được dùng vì nó nhìn pha bóng như một mạng chuyền bóng, nên lời giải thích ra thẳng mức cầu thủ.`]),
        finding(fpct(sh.sum_ratio, 0), "tổng điểm / dự đoán", ["Điểm Shapley của các cầu thủ cộng lại đúng bằng dự đoán. ", h("strong", `Sai lệch lớn nhất ${fexp(C.shapley_info.max_efficiency_gap)}`), ` trên ${fi(C.shapley_info.n_graphs)} pha bóng. Cùng mô hình, cách bỏ-một-người chỉ cộng được ${fpct(loo.sum_ratio, 0)}, cách một mình cộng thành ${fpct(solo.sum_ratio, 0)}.`]),
        finding(fpct(sh.share_nonfinisher, 1), "công cho người không kết thúc", ["Shapley chấm mọi cầu thủ tham gia. ", h("strong", `TreeSHAP trên VAEP-lite cho ${fpct(tv.zero_share, 0)} cầu thủ đúng 0 điểm`), ` và chỉ dành ${fpct(tv.share_nonfinisher, 1)} cho người không sút, không chuyền quyết định.`]),
        finding(f(sh.rho_xg_xa, 3), "Spearman với xG + xA", ["Shapley không đứng đầu về tương quan với xG + xA. ", h("strong", `Một mình ${f(solo.rho_xg_xa, 3)}, TreeSHAP-VAEP ${f(tv.rho_xg_xa, 3)}, GNNExplainer ${f(gx.rho_xg_xa, 3)}`), `. Chênh lệch với TreeSHAP-VAEP (p = ${fp(tv.d_xg_xa_p)}) và GNNExplainer (p = ${fp(gx.d_xg_xa_p)}) chưa có ý nghĩa thống kê.`]),
        finding(f(del1("shapley").mean_drop, 3), "mức giảm ŷ khi bỏ 1 người", ["Bỏ cầu thủ có điểm Shapley cao nhất thì dự đoán giảm gần mức tối đa có thể ", h("strong", `(${f(del1("oracle").mean_drop, 3)})`), `; bỏ theo GNNExplainer giảm ${f(del1("gnnexplainer").mean_drop, 3)}, bỏ ngẫu nhiên ${f(del1("random").mean_drop, 3)}. Phép thử dùng cùng hàm giá trị với Shapley nên có lợi cho Shapley.`]),
        finding(`${f(Math.min(...sa), 2)}–${f(Math.max(...sa), 2)}`, "đồng thuận giữa 3 seed", ["Xếp hạng cả giải gần như không đổi khi huấn luyện lại. ", h("strong", "Spearman điểm / 90 phút giữa ba lần huấn luyện"), " GAT khác seed, trên cùng các trận World Cup."]))),
    h("section.section", h("div.head", h("h2", "Một pha bóng làm ví dụ"), h("p.muted", "Pha bóng dẫn đến bàn thắng được mô hình cho xác suất cao nhất trong trận chung kết.")), example),
    h("div.note", h("strong", "Đọc số liệu thế nào. "), "ŷ là đầu ra của GAT, đã học với trọng số lớp dương nên cao hơn tần suất thật (xem trang Dự đoán). Giá trị Shapley chia đúng con số ŷ đó; nó giải thích mô hình, không phải một phép đo trực tiếp giá trị cầu thủ."));

  const fin = C.matches.find((m) => m.stage === "Final");
  loadMatch(fin.id).then((m) => {
    const cand = m.poss.filter((p) => p.g && p.pl.length >= 4), p = cand.reduce((a, b) => (b.yh > a.yh ? b : a));
    const cr = credits(p), order = cr.phi.map((_, i) => i).sort((a, b) => cr.phi[b] - cr.phi[a]), mx = Math.max(...cr.phi.map(Math.abs));
    clear(example).append(
      h("div.phdr", h("div.ttl", h("h3", `${C.teams[p.t]} · phút ${clock(p)} · ${matchTitle(fin)}`), h("span.muted.small", `ŷ = ${f(p.yh, 3)} · v(∅) = ${f(p.v0, 3)} · bàn thắng của ${pname(p.sh.p)} (xG ${f(p.xg, 2)}), mô hình không được thấy cú sút`)),
        h("button.btn.primary", { type: "button", onclick: () => { EX.matchId = fin.id; EX.possId = p.id; EX.mask = (1 << p.pl.length) - 1; EX.team = -1; EX.filter = "all"; location.hash = "#pha-bong"; } }, "Mở trong trình khám phá")),
      h("div.grid.g2", h("div.pitchwrap", drawPossession(m, p, { mask: (1 << p.pl.length) - 1, layer: "graph", edge: "count", showShot: true })),
        h("div", { style: { display: "flex", flexDirection: "column", gap: "10px", minWidth: 0 } },
          barList(order.map((i) => ({ label: pname(p.pl[i]), sub: POS_VI[p.pg[i]], value: cr.phi[i], color: cr.phi[i] >= 0 ? "var(--pos)" : "var(--neg)", text: fs(cr.phi[i], 3) })), { min: Math.min(0, ...cr.phi) * 1.05, max: mx * 1.05, fmt: (v) => fs(v, 3), unit: "giá trị Shapley φ" }),
          h("div.eq", `v(∅) + Σφ = ${f(p.v0, 3)} + ${f(cr.sumPhi, 3)} = ${f(p.yh, 3)} = ŷ`))));
  }).catch((e) => clear(example).append(h("p.muted", e.message)));
}
function finding(fig, unit, text) { return h("div.finding", h("div.fig", fig, h("small", unit)), h("p", text)); }

/* ====================================================================== */
function viewPrediction(root) {
  const C = WC.core, P = C.prediction, cv = P.curves, T = C.provenance.target;
  const rows = MODEL_ROWS.map(([col, name, color]) => ({ col, name, color, m: metric(col), roc: ciOf(col, "auc_roc"), pr: ciOf(col, "auc_pr") }));
  const g = metric("gat_42"), gs = seedsOf("GAT"), cs = seedsOf("GCN");
  const tbl = h("div.tscroll", h("table",
    h("thead", h("tr", ["Mô hình (học ở Euro 2024)", "AUC-ROC", "khoảng 95%", "AUC-PR", "khoảng 95%", "Ngưỡng (val Euro)", "Precision", "Recall", "F1"].map((c, i) => h("th" + (i ? ".r" : ""), c)))),
    h("tbody", rows.map((r) => h("tr" + (r.col === "gat_42" ? ".hl" : ""), h("td.name", h("i", { style: { display: "inline-block", width: "10px", height: "10px", borderRadius: "2px", background: r.color, marginRight: "8px" } }), r.name),
      h("td.r", f(r.m.auc_roc, 3)), h("td.r.muted", `${f(r.roc.ci_low, 3)} – ${f(r.roc.ci_high, 3)}`), h("td.r", f(r.m.auc_pr, 3)), h("td.r.muted", `${f(r.pr.ci_low, 3)} – ${f(r.pr.ci_high, 3)}`),
      h("td.r", f(r.m.threshold, 3)), h("td.r", f(r.m.precision, 3)), h("td.r", f(r.m.recall, 3)), h("td.r", f(r.m.f1, 3)))))));
  const roc = lineChart(rows.map((r) => ({ name: r.name, color: r.color, pts: cv.roc[r.col].fpr.map((x, i) => [x, cv.roc[r.col].tpr[i]]) })),
    { x: [0, 1], y: [0, 1], xl: "Tỉ lệ báo động giả (FPR)", yl: "Tỉ lệ bắt đúng (TPR)", diag: [0, 0, 1, 1], label: "Đường ROC của bốn mô hình",
      marks: [{ x: g.fp / (g.fp + g.tn), y: g.recall, color: "var(--s1)", label: `GAT tại ngưỡng ${f(g.threshold, 2)}`, dx: 10, dy: 12 }] });
  const pr = lineChart(rows.map((r) => ({ name: r.name, color: r.color, pts: cv.pr[r.col].recall.map((x, i) => [x, cv.pr[r.col].precision[i]]) })),
    { x: [0, 1], y: [0, 1], xl: "Recall", yl: "Precision", hline: cv.pos_rate, label: "Đường precision–recall của bốn mô hình",
      marks: [{ x: g.recall, y: g.precision, color: "var(--s1)", label: `GAT tại ngưỡng ${f(g.threshold, 2)}` }, { x: 0.985, y: cv.pos_rate, color: "var(--mute)", label: `tỉ lệ nền ${fpct(cv.pos_rate)}`, anchor: "end", dx: -10, dy: -8 }] });
  const cal = cv.calibration.gat_42.filter((b) => b.n > 0);
  const calChart = lineChart([{ name: "GAT (seed 42)", color: "var(--s1)", pts: cal.map((b) => [b.mean_pred, b.frac_pos, b.n]), dots: true }],
    { x: [0, 1], y: [0, 1], xl: "Xác suất mô hình dự đoán (trung bình của khoảng)", yl: "Tỉ lệ thật sự có cú sút", diag: [0, 0, 1, 1], label: "Độ hiệu chỉnh của GAT",
      tipX: (x) => `ŷ ≈ ${f(x, 2)}`, tipY: (y, p) => `${fpct(y, 1)} thật sự có sút · ${fi(p[2])} pha bóng` });
  const hist = cv.histogram.gat_42, nNeg = sum(hist.neg), nPos = sum(hist.pos);
  const histChart = groupedColumns(hist.edges.slice(0, -1).map((e, i) => ({ x: `${f(e, 2)}–${f(hist.edges[i + 1], 2)}`, tick: i % 4 === 0 ? f(e, 1) : "", vals: [hist.neg[i] / nNeg, hist.pos[i] / nPos], raw: [hist.neg[i], hist.pos[i]] })),
    [["Không có cú sút", "var(--mute)"], ["Có cú sút", "var(--s1)"]], { yl: "Tỉ lệ trong lớp", xl: "ŷ của GAT", thr: g.threshold });
  const conf = h("div.tscroll", h("table", { style: { tableLayout: "fixed" } },
    h("thead", h("tr", h("th", ""), h("th.r", "Mô hình: có sút"), h("th.r", "Mô hình: không sút"), h("th.r", "Tổng"))),
    h("tbody", h("tr", h("td.name", "Thật: có cú sút"), h("td.r", fi(g.tp)), h("td.r", fi(g.fn)), h("td.r.muted", fi(g.tp + g.fn))),
      h("tr", h("td.name", "Thật: không có"), h("td.r", fi(g.fp)), h("td.r", fi(g.tn)), h("td.r.muted", fi(g.fp + g.tn))),
      h("tr", h("td.name.muted", "Tổng"), h("td.r.muted", fi(g.tp + g.fp)), h("td.r.muted", fi(g.fn + g.tn)), h("td.r.muted", fi(g.n))))));
  const seedTbl = h("div.tscroll", h("table",
    h("thead", h("tr", ["Mô hình", "AUC-ROC", "AUC-PR", "Brier", "ECE", "Ngưỡng", "Precision", "Recall", "F1"].map((c, i) => h("th" + (i ? ".r" : ""), c)))),
    h("tbody", ["gat_42", "gat_43", "gat_44", "gat_mean", "gcn_42", "gcn_43", "gcn_44", "gcn_mean"].map((c) => { const m = metric(c); return h("tr" + (c === "gat_42" ? ".hl" : ""),
      h("td.name", m.model), h("td.r", f(m.auc_roc, 3)), h("td.r", f(m.auc_pr, 3)), h("td.r", f(m.brier, 3)), h("td.r", f(m.ece, 3)), h("td.r", f(m.threshold, 3)), h("td.r", f(m.precision, 3)), h("td.r", f(m.recall, 3)), h("td.r", f(m.f1, 3))); }),
      [["GAT", gs], ["GCN", cs]].map(([a, x]) => h("tr", h("td.name", `${a}: trung bình ± độ lệch chuẩn 3 seed`), h("td.r", pm(x.auc_roc_mean, x.auc_roc_std)), h("td.r", pm(x.auc_pr_mean, x.auc_pr_std)),
        h("td.r", pm(x.brier_mean, x.brier_std)), h("td.r", pm(x.ece_mean, x.ece_std)), h("td.r", ""), h("td.r", pm(x.precision_mean, x.precision_std)), h("td.r", pm(x.recall_mean, x.recall_std)), h("td.r", pm(x.f1_mean, x.f1_std)))))));
  const dims = [...new Set(P.breakdown.map((r) => r.dimension))].filter((d) => d !== "Giai đoạn" && d !== "Phần chia của World Cup");
  const ORDER = { "Số cầu thủ tham gia": ["2", "3", "4", "5–6", "7–8", "9–11"] };
  const bd = h("div.grid.g2", dims.map((d) => {
    let rs = P.breakdown.filter((r) => r.dimension === d);
    if (ORDER[d]) rs = ORDER[d].map((k) => rs.find((r) => r.group === k)).filter(Boolean);
    else if (d === "Kiểu mở đầu pha bóng") rs = rs.map((r) => ({ ...r, group: PATTERN_VI[r.group] || r.group })).sort((a, b) => b.n - a.n);
    return h("div.card", h("h3", d), barList(rs.map((r) => ({ label: r.group, sub: `${fi(r.n)} pha bóng · ${fpct(r.pos_rate, 1)} có sút`, value: r.auc_roc, main: true,
      tips: [["AUC-PR", f(r.auc_pr, 3)], ["AUC-ROC của VAEP-lite", f(r.auc_roc_vaep_euro, 3)], ["ŷ trung bình", f(r.mean_pred, 3)]] })), { min: 0.5, max: 1, ref: g.auc_roc, unit: "AUC-ROC của GAT" }));
  }));
  const pmatch = C.matches.map((m) => ({ m, v: m.auc_roc })).sort((a, b) => a.v - b.v);
  const hst = C.provenance.checkpoints.gat_seed42.history;
  const train = lineChart([{ name: "AUC-PR trên val Euro", color: "var(--s1)", pts: hst.epoch.map((e, i) => [e, hst.val_auc_pr[i]]) }],
    { w: 520, h: 260, x: [1, hst.epoch.length], y: [0.4, 0.7], xl: "Vòng huấn luyện (epoch)", yl: "AUC-PR trên val", fx: (v) => fi(v), label: "Đường huấn luyện GAT seed 42",
      marks: [{ x: C.provenance.checkpoints.gat_seed42.best_epoch, y: C.provenance.checkpoints.gat_seed42.best_val_auc_pr, color: "var(--s1)", label: `giữ epoch ${C.provenance.checkpoints.gat_seed42.best_epoch}`, anchor: "end", dx: -9, dy: -8 }] });
  const inWc = [["xt_wc", "xT"], ["vaep_wc", "VAEP-lite"]].map(([c, n]) => [n, metric(c, "phần test của World Cup"), metric(c.replace("_wc", "_euro"), "phần test của World Cup")]);

  root.append(
    h("header", h("span.eyebrow", "Kiểm thử mô hình"), h("h1", "Dự đoán pha bóng nào dẫn đến cú sút"),
      h("p.lead", `Bốn mô hình đều học ở Euro 2024 rồi được chấm trên toàn bộ ${T.n_matches} trận World Cup 2022: ${fi(T.n_graphs)} pha bóng, trong đó ${fi(T.n_graphs_with_shot)} pha có cú sút. Đặc trưng bị cắt trước cú sút nên không mô hình nào thấy kết cục.`)),
    h("section.section", tbl, h("p.muted.small", `Khoảng tin cậy 95% lấy mẫu lại theo trận (${fi(rows[0].roc.n_boot)} lần, 64 trận), vì các pha bóng cùng trận không độc lập. Precision, recall và F1 tính tại ngưỡng đã chọn trên val Euro, không chỉnh lại trên World Cup.`)),
    h("div.grid.g2",
      h("div.card", h("h3", "Đường ROC"), legend(rows.map((r) => [r.name, r.color])), roc, curveTable(rows, cv.roc, "fpr", "tpr", ["FPR", "TPR"])),
      h("div.card", h("h3", "Đường precision–recall"), legend(rows.map((r) => [r.name, r.color])), pr, curveTable(rows, cv.pr, "recall", "precision", ["Recall", "Precision"]))),
    h("div.note", h("strong", "VAEP-lite dự đoán tốt hơn GAT, cả ở Euro lẫn World Cup. "), `Hiệu AUC-ROC (GAT − VAEP-lite) là ${fs(rows[3].roc.gat42_minus_this, 3)}, khoảng 95% từ ${fs(rows[3].roc.diff_ci_low, 3)} đến ${fs(rows[3].roc.diff_ci_high, 3)}. ` +
      "VAEP-lite nhìn từng hành động với toạ độ chính xác; GAT nhìn pha bóng như một đồ thị cầu thủ và đường chuyền. Đồ án chọn giải thích GAT vì người chơi của trò chơi Shapley khi đó chính là cầu thủ."),
    h("section.section", h("div.head", h("h2", "Xác suất của GAT có đáng tin không"), h("p.muted", `GAT học với trọng số lớp dương ${f(C.provenance.checkpoints.gat_seed42.pos_weight, 2)} để bù mất cân bằng, nên ŷ cao hơn tần suất thật: ŷ trung bình ${f(g.mean_pred, 3)} trong khi ${fpct(g.pos_rate)} pha bóng có cú sút. Thứ hạng vẫn tốt (AUC), nhưng ŷ không nên đọc như xác suất đã hiệu chỉnh.`)),
      h("div.grid.g2",
        h("div.card", h("h3", "Độ hiệu chỉnh"), h("p.muted.small", `Điểm nằm dưới đường chéo nghĩa là mô hình nói cao hơn thực tế. ECE = ${f(g.ece, 3)}, Brier = ${f(g.brier, 3)}.`), calChart,
          tableView(["Khoảng ŷ", "Số pha bóng", "ŷ trung bình", "Tỉ lệ có sút thật"], cv.calibration.gat_42.map((b) => [`${f(b.lo, 1)} – ${f(b.hi, 1)}`, fi(b.n), f(b.mean_pred, 3), fpct(b.frac_pos, 1)]))),
        h("div.card", h("h3", "Phân bố ŷ theo kết cục thật"), legend([["Không có cú sút", "var(--mute)", "box"], ["Có cú sút", "var(--s1)", "box"]]), histChart,
          tableView(["Khoảng ŷ", "Không có cú sút", "Có cú sút"], hist.edges.slice(0, -1).map((e, i) => [`${f(e, 2)} – ${f(hist.edges[i + 1], 2)}`, fi(hist.neg[i]), fi(hist.pos[i])]))))),
    h("section.section", h("div.head", h("h2", `Ma trận nhầm lẫn của GAT tại ngưỡng ${f(g.threshold, 3)}`), h("p.muted", `Precision ${f(g.precision, 3)}, recall ${f(g.recall, 3)}, độ đặc hiệu ${f(g.specificity, 3)}, độ chính xác cân bằng ${f(g.balanced_accuracy, 3)}.`)), conf),
    h("section.section", h("div.head", h("h2", "Từng seed và trung bình"), h("p.muted", "Mọi bước giải thích dùng GAT seed 42. Hai seed còn lại để kiểm tra kết luận có phụ thuộc lần huấn luyện không.")), seedTbl),
    h("section.section", h("div.head", h("h2", "Mô hình mạnh, yếu ở đâu"), h("p.muted", `AUC-ROC của GAT seed 42 theo từng nhóm pha bóng. Vạch dọc là mức chung ${f(g.auc_roc, 3)}. Pha bóng càng nhiều người tham gia càng khó dự đoán.`)), bd),
    h("section.section", h("div.head", h("h2", "AUC-ROC theo từng trận"), h("p.muted", `Thấp nhất ${f(pmatch[0].v, 3)} (${matchTitle(pmatch[0].m)}), cao nhất ${f(pmatch[pmatch.length - 1].v, 3)} (${matchTitle(pmatch[pmatch.length - 1].m)}). Rê chuột để xem trận.`)),
      h("div.card", dotStrip(pmatch.map((x) => ({ v: x.v, title: `${matchTitle(x.m)} · ${STAGE_VI[x.m.stage]}`, rows: [["AUC-ROC", f(x.v, 3)], ["AUC-PR", f(x.m.auc_pr, 3)], ["pha bóng", fi(x.m.n)], ["có cú sút", fi(x.m.n_shot)]] })), { lo: 0.75, hi: 1, ref: g.auc_roc, xl: "AUC-ROC của GAT seed 42 trong một trận" }),
        tableView(["Trận", "Vòng", "Pha bóng", "Có sút", "AUC-ROC", "AUC-PR"], [...C.matches].map((m) => [matchTitle(m), STAGE_VI[m.stage], fi(m.n), fi(m.n_shot), f(m.auc_roc, 3), f(m.auc_pr, 3)])))),
    h("section.section", h("div.head", h("h2", "Hai lưu ý về baseline"), h("p.muted", "xT và VAEP-lite ở bảng trên được fit lại trên train Euro, đúng như bước 03 và 06, để cùng điều kiện với GNN.")),
      h("div.grid.g2",
        h("div.card", h("h3", "Nếu baseline được học ngay trong World Cup"), h("p.muted.small", "Chỉ phần test của World Cup là chưa thấy với baseline fit trong giải; so trên cùng phần đó."),
          h("div.tscroll", h("table", h("thead", h("tr", h("th", "Baseline"), h("th.r", "Học ở Euro"), h("th.r", "Học ở train World Cup"))),
            h("tbody", inWc.map(([n, a, b]) => h("tr", h("td.name", `${n} · AUC-ROC`), h("td.r", f(b.auc_roc, 3)), h("td.r", f(a.auc_roc, 3)))), inWc.map(([n, a, b]) => h("tr", h("td.name", `${n} · AUC-PR`), h("td.r", f(b.auc_pr, 3)), h("td.r", f(a.auc_pr, 3)))))))),
        h("div.card", h("h3", "GAT đã dừng học ở đâu"), h("p.muted.small", `Dừng sớm theo AUC-PR trên val Euro. ${fi(C.provenance.checkpoints.gat_seed42.n_parameters)} tham số.`), train))));
}
function curveTable(rows, curves, kx, ky, names) {
  const grid = [0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9];
  const at = (c, x) => { let b = 0; for (let i = 0; i < c[kx].length; i++) if (Math.abs(c[kx][i] - x) < Math.abs(c[kx][b] - x)) b = i; return c[ky][b]; };
  return tableView([names[0], ...rows.map((r) => `${names[1]} · ${r.name}`)], grid.map((x) => [f(x, 2), ...rows.map((r) => f(at(curves[r.col], x), 3))]));
}
/** Cột ghép đôi theo nhóm (hai lớp), trục y chung. */
function groupedColumns(groups, series, o) {
  const W = 520, H = 300, m = { l: 46, r: 12, t: 10, b: 40 }, pw = W - m.l - m.r, ph = H - m.t - m.b;
  const mx = Math.max(...groups.flatMap((g) => g.vals)), ticks = niceTicks(0, mx, 4), top = Math.max(mx, ticks[ticks.length - 1]);
  const Y = (v) => m.t + ph - v / top * ph, bw = pw / groups.length;
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Phân bố ŷ theo kết cục thật" });
  for (const t of ticks) svg.append(s("line", { class: "gridl", x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t) }), s("text", { class: "tick", x: m.l - 8, y: Y(t) + 4, "text-anchor": "end" }, fpct(t, 0)));
  groups.forEach((g, i) => {
    const x = m.l + i * bw, w = Math.min(9, (bw - 4) / 2);
    g.vals.forEach((v, k) => { const hgt = Math.max(v / top * ph, v > 0 ? 1 : 0);
      svg.append(s("path", { d: `M${x + 2 + k * (w + 1)} ${Y(0)}v${-Math.max(hgt - 2, 0)}q0 -2 2 -2h${w - 4}q2 0 2 2v${Math.max(hgt - 2, 0)}z`, fill: series[k][1] })); });
    if (g.tick) svg.append(s("text", { class: "tick", x, y: H - m.b + 16, "text-anchor": "middle" }, g.tick));
    const hit = s("rect", { x, y: m.t, width: bw, height: ph, fill: "transparent", tabindex: 0 });
    tip(hit, `ŷ trong khoảng ${g.x}`, series.map(([n, c], k) => [`${n} (${fi(g.raw[k])} pha bóng)`, fpct(g.vals[k], 1), c]));
    svg.append(hit);
  });
  svg.append(s("text", { class: "tick", x: W - m.r, y: H - m.b + 16, "text-anchor": "middle" }, "1,0"));
  svg.append(s("line", { class: "axisl", x1: m.l, x2: W - m.r, y1: Y(0), y2: Y(0) }));
  if (o.thr != null) { const x = m.l + o.thr * pw; svg.append(s("line", { class: "axisl", x1: x, x2: x, y1: m.t, y2: m.t + ph }), s("text", { class: "lbl", x: x + 5, y: m.t + 10 }, `ngưỡng ${f(o.thr, 2)}`)); }
  svg.append(s("text", { x: m.l + pw / 2, y: H - 6, "text-anchor": "middle" }, o.xl), s("text", { x: 12, y: m.t + ph / 2, "text-anchor": "middle", transform: `rotate(-90 12 ${m.t + ph / 2})` }, o.yl));
  return h("div.chart", svg);
}
/** Dải điểm một chiều: mỗi điểm là một trận. */
function dotStrip(items, o) {
  const W = 1040, H = 110, m = { l: 16, r: 16, t: 14, b: 40 }, pw = W - m.l - m.r, X = (v) => m.l + (clamp(v, o.lo, o.hi) - o.lo) / (o.hi - o.lo) * pw;
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": o.xl });
  for (const t of niceTicks(o.lo, o.hi, 5)) svg.append(s("line", { class: "gridl", x1: X(t), x2: X(t), y1: m.t, y2: H - m.b }), s("text", { class: "tick", x: X(t), y: H - m.b + 16, "text-anchor": "middle" }, f(t, 2)));
  if (o.ref != null) svg.append(s("line", { class: "axisl", x1: X(o.ref), x2: X(o.ref), y1: m.t - 6, y2: H - m.b }), s("text", { class: "lbl", x: X(o.ref) + 5, y: m.t - 2 }, `chung ${f(o.ref, 3)}`));
  const used = [];
  for (const it of items) {                               // xếp chồng các điểm gần nhau
    const x = X(it.v); let lane = 0; while (used.some((u) => u.lane === lane && Math.abs(u.x - x) < 11)) lane++;
    used.push({ x, lane });
    const c = s("circle", { cx: x, cy: H - m.b - 8 - lane * 11, r: 4.5, fill: "var(--s1)", stroke: "var(--surface)", "stroke-width": 2, tabindex: 0 });
    const hit = s("circle", { cx: x, cy: H - m.b - 8 - lane * 11, r: 10, fill: "transparent" });
    tip(hit, it.title, it.rows); tip(c, it.title, it.rows);
    svg.append(c, hit);
  }
  svg.append(s("text", { x: m.l + pw / 2, y: H - 6, "text-anchor": "middle" }, o.xl));
  return h("div.chart", { style: { overflowX: "auto" } }, h("div", { style: { minWidth: "560px" } }, svg));
}

/* ====================================================================== */
const PL = { sort: "shap_mean", dir: -1, per90: false, team: -1, pos: -1, minM: 3, q: "", sel: null };
const PCOLS = [["shap_mean", "Shapley"], ["xg_xa", "xG + xA"], ["xai_raw", "GNNExplainer"], ["vshap_state", "TreeSHAP-VAEP"], ["solo", "Một mình"], ["leave_one_out", "Bỏ-một-người"], ["xgchain", "xGChain"], ["xgbuildup", "xGBuildup"], ["vaep_contrib", "VAEP-lite"], ["xt_contrib", "xT"], ["c_norm", "PageRank"]];
function seasonTable() {
  if (WC.season) return WC.season;
  const C = WC.core, ix = Object.fromEntries(C.pm_cols.map((c, i) => [c, i])), by = new Map();
  for (const r of C.pm) {
    let a = by.get(r[ix.player_id]);
    if (!a) by.set(r[ix.player_id], a = { id: r[ix.player_id], team: r[ix.team], posCount: [0, 0, 0, 0], matches: 0, minutes: 0, rows: [], tot: {} });
    a.matches++; a.minutes += r[ix.minutes]; a.posCount[r[ix.pos]]++; a.rows.push(r);
    for (const [c] of PCOLS) a.tot[c] = (a.tot[c] || 0) + r[ix[c]];
    a.tot.shap_n_poss = (a.tot.shap_n_poss || 0) + r[ix.shap_n_poss];
  }
  for (const a of by.values()) { a.pos = a.posCount.indexOf(Math.max(...a.posCount)); a.tot.c_norm /= a.matches; }
  return (WC.season = { list: [...by.values()], ix });
}
function viewPlayers(root) {
  const C = WC.core, { list, ix } = seasonTable();
  const val = (a, c) => (PL.per90 && c !== "c_norm" ? a.tot[c] * 90 / Math.max(a.minutes, 1) : a.tot[c]);
  const tableHost = h("div"), detail = h("div.sticky"), scatterHost = h("div.card");
  const seg = (items, key) => h("div.seg", { role: "group" }, items.map(([v, l]) => h("button", { type: "button", "aria-pressed": String(PL[key] === v), onclick: () => { PL[key] = v; render(); } }, l)));
  const ctrl = h("div.controls");
  const aw = C.credit.awards_check;
  root.append(
    h("header", h("span.eyebrow", "Xếp hạng"), h("h1", "Cầu thủ World Cup 2022 theo điểm Shapley"),
      h("p.lead", "Điểm của một cầu thủ trong một trận là tổng giá trị Shapley qua các pha bóng người đó tham gia; điểm cả giải là tổng qua các trận. Chỉ tính những trận cầu thủ thi đấu từ 30 phút trở lên.")),
    ctrl, h("div.split", h("div", { style: { display: "flex", flexDirection: "column", gap: "16px", minWidth: 0 } }, tableHost, scatterHost), detail),
    h("section.section", h("div.head", h("h2", "Đối chiếu với giải thưởng cá nhân của FIFA"),
      h("p.muted", "FIFA không công bố đội hình tiêu biểu cho World Cup 2022, nên phép kiểm tra cảm quan dùng sáu cầu thủ nhận giải thưởng chính thức. Thứ hạng tính trong các cầu thủ có từ 3 trận trở lên. Chỉ để kiểm tra, không dùng để chỉnh phương pháp.")),
      h("div.tscroll", h("table", h("thead", h("tr", ["Cầu thủ", "Giải thưởng", "Trận", "Điểm Shapley", "Hạng Shapley", "Hạng trong tuyến", "Hạng GNNExplainer", "Hạng xG + xA", "Hạng xGChain"].map((c, i) => h("th" + (i > 1 ? ".r" : ""), c)))),
        h("tbody", aw.map((r) => h("tr", h("td.name", r.ref_name, h("div.muted.small", { style: { fontWeight: 400 } }, r.ref_team)), h("td.small", r.award), h("td.r", fi(r.matches)), h("td.r", f(r.shap, 2)), h("td.r", fi(r.shap_rank)),
          h("td.r", `${fi(r.shap_rank_pos)} (${POS_VI[C.positions.indexOf(r.position_group)].toLowerCase()})`), h("td.r", fi(r.xai_norm_rank)), h("td.r", fi(r.xg_xa_rank)), h("td.r", fi(r.xgchain_rank))))))),
      h("p.muted.small", "Thủ môn và trung phong cắm xếp thấp theo Shapley vì mô hình chỉ thấy phần pha bóng trước cú sút: người chỉ xuất hiện để dứt điểm hoặc cản phá gần như không có mặt trong đồ thị. Với năm cầu thủ ngoài khung thành, các cách chấm cho kết quả tương tự nhau, nên phép kiểm tra này không phân biệt được chúng.")));

  function render() {
    clear(ctrl).append(
      h("label.field", { for: "pl-q" }, h("span", "Tìm cầu thủ"), h("input", { id: "pl-q", type: "search", placeholder: "Messi, Modrić…", value: PL.q, oninput: (e) => { PL.q = e.target.value; renderTable(); } })),
      h("label.field", { for: "pl-team" }, h("span", "Đội"), h("select", { id: "pl-team", onchange: (e) => { PL.team = +e.target.value; render(); } }, h("option", { value: -1 }, "Mọi đội"), C.teams.map((t, i) => h("option", { value: i, selected: PL.team === i }, t)))),
      h("div.field", h("span", "Tuyến"), seg([[-1, "Tất cả"], [0, "Thủ môn"], [1, "Hậu vệ"], [2, "Tiền vệ"], [3, "Tiền đạo"]], "pos")),
      h("div.field", h("span", "Số trận tối thiểu"), seg([[1, "1"], [3, "3"], [5, "5"]], "minM")),
      h("div.field", h("span", "Đơn vị"), seg([[false, "Tổng cả giải"], [true, "Mỗi 90 phút"]], "per90")));
    renderTable(); renderScatter(); renderDetail();
  }
  function rowsNow() {
    const q = PL.q.trim().toLowerCase();
    return list.filter((a) => a.matches >= PL.minM && (PL.team < 0 || a.team === PL.team) && (PL.pos < 0 || a.pos === PL.pos) &&
      (!q || C.players[a.id].some((n) => n.toLowerCase().includes(q)))).sort((a, b) => PL.dir * (val(a, PL.sort) - val(b, PL.sort)));
  }
  function renderTable() {
    const rows = rowsNow(), mx = Math.max(...rows.map((a) => Math.abs(val(a, "shap_mean"))), 1e-9), show = rows.slice(0, 60);
    const th = (c, l) => h("th.r", { "aria-sort": PL.sort === c ? (PL.dir < 0 ? "descending" : "ascending") : null },
      h("button", { type: "button", onclick: () => { if (PL.sort === c) PL.dir *= -1; else { PL.sort = c; PL.dir = -1; } renderTable(); } }, l));
    clear(tableHost).append(h("div.tscroll", { style: { maxHeight: "640px", overflowY: "auto" } }, h("table",
      h("thead", h("tr", h("th.r", "#"), h("th", "Cầu thủ"), h("th.r", "Trận"), h("th.r", "Phút"), PCOLS.slice(0, 7).map(([c, l]) => th(c, l)))),
      h("tbody", show.map((a, i) => h("tr.click" + (PL.sel === a.id ? ".sel" : ""), { tabindex: 0, onclick: () => { PL.sel = a.id; renderTable(); renderDetail(); renderScatter(); },
        onkeydown: (e) => { if (e.key === "Enter") { PL.sel = a.id; renderTable(); renderDetail(); renderScatter(); } } },
        h("td.r.muted", i + 1), h("td.name", { style: { whiteSpace: "nowrap" } }, C.players[a.id][0], h("div.muted.small", { style: { fontWeight: 400 } }, `${C.teams[a.team]} · ${POS_VI[a.pos]}`)), h("td.r", a.matches), h("td.r", fi(a.minutes)),
        PCOLS.slice(0, 7).map(([c], k) => h("td.r", k === 0 ? h("span.cellbar" + (val(a, c) < 0 ? ".neg" : ""), { style: { width: 54 * Math.abs(val(a, c)) / mx + "px" } }) : null, f(val(a, c), c === "c_norm" ? 3 : 2))))))),
      h("p.muted.small", { style: { marginTop: "8px" } }, `${fi(rows.length)} cầu thủ khớp bộ lọc` + (rows.length > 60 ? ", hiện 60 người đầu." : ".") + " Bấm tiêu đề cột để sắp xếp, bấm một dòng để xem từng trận.")));
  }
  function renderScatter() {
    const rows = list.filter((a) => a.matches >= PL.minM), W = 620, H = 360, m = { l: 48, r: 16, t: 12, b: 40 };
    const xs = rows.map((a) => val(a, "xg_xa")), ys = rows.map((a) => val(a, "shap_mean"));
    const x1 = Math.max(...xs) * 1.05, y0 = Math.min(0, ...ys) * 1.05, y1 = Math.max(...ys) * 1.05;
    const X = (v) => m.l + v / x1 * (W - m.l - m.r), Y = (v) => m.t + (H - m.t - m.b) * (1 - (v - y0) / (y1 - y0));
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Điểm Shapley so với xG + xA của từng cầu thủ" });
    for (const t of niceTicks(y0, y1)) svg.append(s("line", { class: "gridl", x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t) }), s("text", { class: "tick", x: m.l - 8, y: Y(t) + 4, "text-anchor": "end" }, f(t, PL.per90 ? 1 : 0)));
    for (const t of niceTicks(0, x1)) svg.append(s("text", { class: "tick", x: X(t), y: H - m.b + 16, "text-anchor": "middle" }, f(t, PL.per90 ? 1 : 0)));
    svg.append(s("line", { class: "axisl", x1: m.l, x2: W - m.r, y1: Y(0), y2: Y(0) }), s("text", { x: (m.l + W - m.r) / 2, y: H - 6, "text-anchor": "middle" }, "xG + xA" + (PL.per90 ? " mỗi 90 phút" : " cả giải")),
      s("text", { x: 12, y: H / 2, "text-anchor": "middle", transform: `rotate(-90 12 ${H / 2})` }, "Điểm Shapley"));
    const awards = new Set(C.credit.awards_check.map((r) => r.ref_name));
    const lab = rows.filter((a) => a.id === PL.sel).concat([...rows].sort((a, b) => val(b, "shap_mean") - val(a, "shap_mean")).slice(0, 4));
    for (const a of rows) {
      const sel = a.id === PL.sel, c = s("circle", { cx: X(val(a, "xg_xa")), cy: Y(val(a, "shap_mean")), r: sel ? 6 : 4, fill: sel ? "var(--s2)" : "var(--s1)", opacity: sel ? 1 : .55, stroke: "var(--surface)", "stroke-width": sel ? 2 : 1, tabindex: -1 });
      tip(c, `${C.players[a.id][0]} · ${C.teams[a.team]}`, [["điểm Shapley", f(val(a, "shap_mean"), 2)], ["xG + xA", f(val(a, "xg_xa"), 2)], ["trận", fi(a.matches)]]);
      c.addEventListener("click", () => { PL.sel = a.id; renderTable(); renderDetail(); renderScatter(); });
      c.style.cursor = "pointer"; svg.append(c);
    }
    const seen = new Set();
    for (const a of lab) { if (seen.has(a.id)) continue; seen.add(a.id);
      svg.append(s("text", { class: "lbl", x: X(val(a, "xg_xa")) - 8, y: Y(val(a, "shap_mean")) + 4, "text-anchor": "end" }, shortName(C.players[a.id][0]))); }
    clear(scatterHost).append(h("h3", "Shapley so với xG + xA"), h("p.muted.small", `Mỗi chấm là một cầu thủ có từ ${PL.minM} trận. xG + xA chỉ ghi công người sút và người chuyền cuối; cầu thủ nằm cao bên trái là người mô hình cho là quan trọng dù ít trực tiếp dứt điểm.`), h("div.chart", svg));
  }
  function renderDetail() {
    const a = list.find((x) => x.id === PL.sel) || rowsNow()[0];
    if (!a) { clear(detail).append(h("div.card", h("p.muted", "Không có cầu thủ nào khớp bộ lọc."))); return; }
    const ms = a.rows.map((r) => ({ r, m: C.matches.find((x) => x.id === r[ix.match_id]) })).sort((x, y) => x.m.date.localeCompare(y.m.date));
    const mx = Math.max(...ms.map((x) => Math.abs(x.r[ix.shap_mean])), 1e-9);
    clear(detail).append(h("div.card",
      h("div", h("h3", C.players[a.id][0]), h("p.muted.small", `${C.players[a.id][1]} · ${C.teams[a.team]} · ${POS_VI[a.pos]}`)),
      h("div.grid.g2", h("div.stat", h("span.label", "Điểm Shapley cả giải"), h("span.value", f(a.tot.shap_mean, 2)), h("span.sub", `${f(a.tot.shap_mean * 90 / Math.max(a.minutes, 1), 2)} mỗi 90 phút`)),
        h("div.stat", h("span.label", "xG + xA cả giải"), h("span.value", f(a.tot.xg_xa, 2)), h("span.sub", `${fi(a.tot.shap_n_poss)} pha bóng tham gia · ${fi(a.minutes)} phút`))),
      h("div.tscroll", h("table", h("thead", h("tr", h("th", "Đối thủ"), h("th.r", "Phút"), h("th.r", "Shapley"), h("th.r", "xG + xA"), h("th", ""))),
        h("tbody", ms.map(({ r, m }) => h("tr", h("td", h("div.name", C.teams[m.home === a.team ? m.away : m.home]), h("div.muted.small", `${STAGE_VI[m.stage]} · ${m.home === a.team ? m.hs : m.as}–${m.home === a.team ? m.as : m.hs} · ${r[ix.shap_n_poss]} pha bóng`)), h("td.r", r[ix.minutes]),
          h("td.r", h("span.cellbar" + (r[ix.shap_mean] < 0 ? ".neg" : ""), { style: { width: 28 * Math.abs(r[ix.shap_mean]) / mx + "px" } }), f(r[ix.shap_mean], 2)), h("td.r", f(r[ix.xg_xa], 2)),
          h("td", h("button.btn", { type: "button", onclick: () => { EX.matchId = m.id; EX.possId = null; EX.team = a.team; EX.filter = "all"; EX.sort = "yhat"; location.hash = "#pha-bong"; } }, "Mở"))))))),
      h("p.muted.small", "Các cách chấm khác, tổng cả giải: " + PCOLS.slice(2).map(([c, l]) => `${l} ${f(a.tot[c], c === "c_norm" ? 3 : 2)}`).join(" · ") + ". PageRank là trung bình theo trận.")));
  }
  render();
}

/* ====================================================================== */
const CMP = { euro: false, delSubset: 0 };
function viewCompare(root) {
  const C = WC.core, host = h("div.view");
  root.append(
    h("header", h("span.eyebrow", "So sánh"), h("h1", "Mười cách ghi công, bảy tiêu chí"),
      h("p.lead", "Tương quan với xG + xA một mình không đủ để xếp hạng: xG + xA chỉ ghi nhận người sút và người chuyền cuối, nên cách nào dồn công cho người chạm bóng cuối cũng đạt tương quan cao. Mỗi tiêu chí dưới đây đo một điều khác.")),
    h("div.controls", h("div.field", h("span", "Giải đấu"), h("div.seg", { role: "group" }, [[false, "World Cup 2022 · mọi trận đều chưa thấy"], [true, "Euro 2024 · phần test"]].map(([v, l]) =>
      h("button", { type: "button", "aria-pressed": String(CMP.euro === v), onclick: (e) => { CMP.euro = v; e.target.parentNode.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.target))); render(); } }, l))))),
    host);
  function render() {
    const P = (CMP.euro ? C.credit.profile_euro : C.credit.profile), names = METHOD_VI(), sh = P.find((r) => r.column === SEL());
    const row = (r) => ({ label: names[r.column] ? names[r.column][0] : r.method, sub: names[r.column] ? names[r.column][1] : "", main: r.column === SEL() });
    const sig = (p) => (p == null ? "" : p < 0.05 ? "khác Shapley có ý nghĩa" : "chưa khác Shapley có ý nghĩa");
    const by = (k) => [...P].filter((r) => r[k] != null).sort((a, b) => b[k] - a[k]);
    const chart = (k, o, tips) => barList(by(k).map((r) => ({ ...row(r), value: r[k], lo: o.ci ? r[o.ci[0]] : null, hi: o.ci ? r[o.ci[1]] : null, tips: tips ? tips(r) : [] })), o);
    const cell = (v, d = 3, best) => h("td.r", best ? { style: { fontWeight: 650 } } : null, v == null ? "–" : f(v, d));
    const bestOf = (k, dir = 1) => { const vs = P.map((r) => r[k]).filter((v) => v != null); return dir > 0 ? Math.max(...vs) : Math.min(...vs); };
    const table = h("div.tscroll", h("table",
      h("thead", h("tr", ["Cách ghi công", "ρ với xG + xA", "ρ với xGBuildup (người không kết thúc)", "Độ ổn định", "Công cho người không kết thúc", "Cầu thủ nhận 0 điểm", "Tổng điểm / dự đoán", "Mức giảm ŷ khi bỏ người điểm cao nhất"].map((c, i) => h("th" + (i ? ".r" : ""), { style: { whiteSpace: "normal", minWidth: i ? "96px" : "220px" } }, c)))),
      h("tbody", P.map((r) => h("tr" + (r.column === SEL() ? ".hl" : ""), h("td.name", row(r).label, h("div.muted.small", { style: { fontWeight: 400 } }, row(r).sub)),
        cell(r.rho_xg_xa, 3, r.rho_xg_xa === bestOf("rho_xg_xa")), cell(r.rho_buildup_nf, 3, r.column !== "xgchain" && r.rho_buildup_nf === Math.max(...P.filter((x) => x.column !== "xgchain").map((x) => x.rho_buildup_nf))),
        cell(r.stability, 2, r.stability === bestOf("stability")), h("td.r", r.share_nonfinisher == null ? "–" : fpct(r.share_nonfinisher, 1)), h("td.r", r.zero_share == null ? "–" : fpct(r.zero_share, 1)),
        h("td.r", r.sum_ratio == null ? "–" : fpct(r.sum_ratio, 0)), cell(r.deletion_drop, 3))))));
    const dsub = [...new Set(C.credit.deletion.map((r) => r.subset))], dS = dsub[CMP.delSubset];
    const DM = [["shapley", "Theo Shapley", "var(--s1)"], ["gnnexplainer", "Theo GNNExplainer", "var(--mute)"], ["solo", "Theo điểm một mình", "var(--mute)"], ["random", "Ngẫu nhiên", "var(--mute)"], ["oracle", "Tối đa có thể", "var(--mute)"]];
    const delCard = (k) => { const rs = C.credit.deletion.filter((r) => r.subset === dS && r.k === k); const mx = rs.find((r) => r.method === "oracle").mean_drop;
      return h("div.card", h("h3", `Bỏ ${k} cầu thủ`), h("p.muted.small", `${fi(rs[0].n_graphs)} pha bóng còn ít nhất 2 người sau khi bỏ.`),
        barList(DM.map(([mth, l, c]) => { const r = rs.find((x) => x.method === mth); return { label: l, value: r.mean_drop, color: c, tips: [["phần của mức tối đa", fpct(r.mean_drop / mx, 0)], ["tỉ lệ pha bóng giảm ít nhất bằng ngẫu nhiên", fpct(r.frac_ge_random, 0)]] }; }), { min: 0, max: mx * 1.05, unit: "mức giảm ŷ trung bình" })); };
    const sr = C.credit.seed_robustness, sa = C.credit.seed_agreement, em = C.credit.explainer_metrics.filter((r) => r.subset.startsWith("mọi pha bóng")), E = (k) => em.find((r) => r.metric === k);
    const isum = C.credit.interaction_summary, I = (k) => isum.find((r) => r.group.startsWith(k));
    const wcOnly = CMP.euro ? h("div.note", "Các mục từ đây trở xuống chỉ có số liệu World Cup 2022.") : null;
    add(clear(host), [
      h("section.section", h("div.head", h("h2", "Hồ sơ đầy đủ"), h("p.muted", `${CMP.euro ? "Phần test của Euro 2024" : "Cả 64 trận World Cup 2022"}: ${fi(sh.n_shot_possessions)} pha bóng có sút, ${fpct(sh.nonfinisher_share_of_participants, 0)} cầu thủ tham gia không sút và không chuyền quyết định, ${fpct(sh.zero_label_share, 0)} cầu thủ-trận có xG + xA bằng 0. Số in đậm là cao nhất cột.`)), table,
        h("p.muted.small", "xGChain trùng định nghĩa với xGBuildup ở nhóm cầu thủ có xG + xA bằng 0 nên ρ = 1 của nó không được tính là cao nhất.")),
      h("div.grid.g2",
        h("div.card", h("h3", "Có nhận ra người kết thúc không"), h("p.muted.small", `Spearman với xG + xA, trung bình ${sh.n_team_matches} đội-trận. Rê chuột để xem kiểm định ghép cặp so với Shapley.`),
          chart("rho_xg_xa", { min: 0, max: 0.75, unit: "ρ với xG + xA" }, (r) => (r.column === SEL() ? [] : [["hiệu Shapley − cách này", fs(r.d_xg_xa, 3)], ["p (Wilcoxon ghép cặp)", fp(r.d_xg_xa_p)], [sig(r.d_xg_xa_p), ""]]))),
        h("div.card", h("h3", "Điểm có lặp lại giữa các trận không"), h("p.muted.small", "Spearman giữa điểm ở các trận lẻ và các trận chẵn của cùng cầu thủ (từ 4 trận). Vạch ngang là khoảng tin cậy 95%."),
          chart("stability", { min: 0, max: 1, unit: "độ ổn định", ci: ["stability_ci_low", "stability_ci_high"], fmt: (v) => f(v, 2) }, (r) => (r.column === SEL() ? [] : [["hiệu Shapley − cách này", fs(r.d_stability, 2)], ["p (bootstrap)", fp(r.d_stability_p)]])))),
      h("div.grid.g2",
        h("div.card", h("h3", "Có phân biệt được người triển khai bóng không"), h("p.muted.small", `Chỉ xét cầu thủ có xG + xA bằng 0 trong trận: Spearman với xGBuildup, ${sh.n_team_matches_nf} đội-trận. GNNExplainer và PageRank làm việc này tốt hơn Shapley.`),
          barList(by("rho_buildup_nf").filter((r) => r.column !== "xgchain").map((r) => ({ ...row(r), value: r.rho_buildup_nf, tips: r.column === SEL() ? [] : [["hiệu Shapley − cách này", fs(r.d_buildup, 3)], ["p", fp(r.d_buildup_p)]] })), { min: -0.25, max: 0.5, unit: "ρ với xGBuildup" })),
        h("div.card", h("h3", "Điểm có cộng đủ thành dự đoán không"), h("p.muted.small", "Tổng điểm các cầu thủ của một pha bóng chia cho ŷ − v(∅), gộp mọi pha bóng. Chỉ ba cách trên cùng mô hình GAT so được với nhau."),
          barList(P.filter((r) => r.sum_ratio != null).map((r) => ({ ...row(r), value: r.sum_ratio, text: fpct(r.sum_ratio, 0) })), { min: 0, max: 1.4, ref: 1, fmt: (v) => fpct(v, 1), unit: "tổng điểm / (ŷ − v(∅))" }),
          h("h3", { style: { marginTop: "8px" } }, "Bao nhiêu cầu thủ tham gia bị cho 0 điểm"),
          barList(P.filter((r) => r.zero_share != null).map((r) => ({ ...row(r), value: r.zero_share, text: fpct(r.zero_share, 1) })), { min: 0, max: 1, fmt: (v) => fpct(v, 1), unit: "cầu thủ nhận đúng 0" }))),
      wcOnly,
      h("section.section", h("div.head", h("h2", "Phép thử xoá cầu thủ, trên mọi pha bóng"), h("p.muted", "Bỏ cầu thủ được chấm cao nhất rồi xem dự đoán của GAT giảm bao nhiêu. Bước 12 của đồ án chỉ chạy phép thử này trên khoảng 1/7 số pha bóng; ở đây là toàn bộ. Việc bỏ một cầu thủ dùng đúng hàm giá trị mà Shapley được tính trên đó, nên phép thử có lợi cho Shapley; mốc cần nhìn là khoảng cách tới mức tối đa.")),
        h("div.controls", h("div.field", h("span", "Tập pha bóng"), h("select", { id: "cmp-del", onchange: (e) => { CMP.delSubset = +e.target.value; render(); } }, dsub.map((x, i) => h("option", { value: i, selected: i === CMP.delSubset }, x))))),
        h("div.grid.g2", delCard(1), delCard(2))),
      h("section.section", h("div.head", h("h2", "Kết luận có phụ thuộc lần huấn luyện không"), h("p.muted", "Tính lại Shapley trên hai mô hình GAT khác seed (đã lưu từ bước 07), cùng các trận World Cup.")),
        h("div.grid.g2",
          h("div.tscroll", h("table", h("thead", h("tr", ["Mô hình", "ρ với xG + xA", "Độ ổn định", "AUC-ROC", "v(∅) trung bình"].map((c, i) => h("th" + (i ? ".r" : ""), c)))),
            h("tbody", sr.map((r) => h("tr", h("td.name", r.score.replace("shap_seed_mean", "Trung bình điểm 3 seed").replace("shap_seed", "GAT seed ")), h("td.r", f(r.rho_xg_xa, 3)), h("td.r", f(r.stability, 2)), h("td.r", f(r.auc_roc, 3)), h("td.r", f(r.mean_v_empty, 3))))))),
          h("div.tscroll", h("table", h("thead", h("tr", ["Cặp seed", "Điểm / 90 phút cả giải", "Điểm theo đội-trận", "Thứ tự trong pha bóng", "Cùng người đứng đầu pha bóng"].map((c, i) => h("th" + (i ? ".r" : ""), { style: { whiteSpace: "normal" } }, c)))),
            h("tbody", sa.map((r) => h("tr", h("td.name", `${r.seed_a} và ${r.seed_b}`), h("td.r", f(r.season_p90_spearman, 3)), h("td.r", f(r.team_match_spearman_mean, 3)), h("td.r", f(r.possession_spearman_mean, 3)), h("td.r", fpct(r.possession_top1_agreement, 0))))))))),
      h("section.section", h("div.head", h("h2", "Tương tác giữa hai cầu thủ"), h("p.muted", `Trò chơi không cộng tính: |I| trung bình của một cặp là ${f(I("mọi cặp").mean_abs_interaction, 3)}, bằng ${fpct(I("mọi cặp").mean_abs_interaction / I("|φ|").mean_abs_interaction, 0)} của |φ| trung bình. Cặp (người kiến tạo, người sút) có tương tác trung bình ${fs(I("cặp (kiến tạo, sút): tương tác").mean_interaction, 2)}, âm ở ${fpct(1 - I("cặp (kiến tạo, sút): tương tác").share_positive, 0)} pha bóng: với mô hình, hai người kết thúc thay thế được cho nhau.`)),
        h("div.grid.g2", pairTable("Cặp bổ trợ nhau nhiều nhất cả giải", C.credit.interaction_top.slice(0, 8)), pairTable("Cặp thay thế nhau nhiều nhất cả giải", C.credit.interaction_bottom.slice(0, 8)))),
      h("section.section", h("div.head", h("h2", "GNNExplainer trên World Cup"), h("p.muted", `Siêu tham số dò trên val Euro, dùng nguyên. Lấy ${fpct(C.explain_cfg.fidelity_topk, 0)} cạnh quan trọng nhất theo mask rồi so với mask ngẫu nhiên, trên cả ${fi(E("fidelity_plus").n)} pha bóng.`)),
        h("div.tscroll", h("table", h("thead", h("tr", ["Độ đo", "GNNExplainer", "Mask ngẫu nhiên", "Hiệu", "p (Wilcoxon một phía)"].map((c, i) => h("th" + (i ? ".r" : ""), c)))),
          h("tbody", h("tr", h("td.name", "Fidelity+ ", h("span.muted.small", "xoá cạnh quan trọng, dự đoán đổi bao nhiêu (cao là tốt)")), h("td.r", f(E("fidelity_plus").mean, 4)), h("td.r", f(E("fidelity_plus_random").mean, 4)), h("td.r", fs(E("fidelity_plus_minus_random").mean, 4)), h("td.r", fp(E("fidelity_plus_minus_random").wilcoxon_p))),
            h("tr", h("td.name", "Fidelity− ", h("span.muted.small", "chỉ giữ cạnh quan trọng, dự đoán lệch bao nhiêu (thấp là tốt)")), h("td.r", f(E("fidelity_minus").mean, 4)), h("td.r", f(E("fidelity_minus_random").mean, 4)), h("td.r", fs(E("fidelity_minus_minus_random").mean, 4)), h("td.r", fp(E("fidelity_minus_minus_random").wilcoxon_p))),
            h("tr", h("td.name", "Sparsity ", h("span.muted.small", "phần khối lượng mask nằm trong các cạnh được giữ")), h("td.r", f(E("sparsity").mean, 3)), h("td.r", "–"), h("td.r", "–"), h("td.r", "–"))))))]);
  }
  render();
}
function pairTable(title, rows) {
  return h("div.card", h("h3", title), h("div.tscroll", h("table", h("thead", h("tr", h("th", "Cặp"), h("th.r", "Σ tương tác"), h("th.r", "Pha bóng chung"), h("th.r", "Có chuyền cho nhau"))),
    h("tbody", rows.map((r) => h("tr", h("td", h("div.name", `${r.name_a} và ${r.name_b}`), h("div.muted.small", r.team)), h("td.r", fs(r.interaction_sum, 2)), h("td.r", fi(r.n_possessions)), h("td.r", fpct(r.share_with_pass, 0))))))));
}

/* ====================================================================== */
function viewMethod(root) {
  const C = WC.core, PV = C.provenance, T = PV.target, ck = PV.checkpoints, rp = C.explainer_repro, sv = C.selection.variants_val_euro;
  const stageVi = { predict: "Dự đoán", shapley: "Shapley", explainer: "GNNExplainer" };
  root.append(
    h("header", h("span.eyebrow", "Phương pháp và tái lập"), h("h1", "Con số trên trang này từ đâu ra"),
      h("p.lead", `Mọi số liệu đọc từ file kết quả của pipeline, không gõ tay. Bản dữ liệu này được dựng lúc ${C.generated_at}.`)),
    h("section.section", h("div.head", h("h2", "Từ sự kiện trận đấu đến điểm cầu thủ")),
      h("div.flow",
        h("div", h("strong", "Pha bóng"), h("span", "Chuỗi hành động liên tục của một đội. Nhãn: pha bóng có ít nhất một cú sút hay không.")),
        h("div", h("strong", "Cắt đối xứng"), h("span", "Bỏ cú sút và mọi hành động hỏng ở cuối pha bóng, ở cả hai lớp, để cách kết thúc không làm lộ nhãn.")),
        h("div", h("strong", "Đồ thị"), h("span", "Đỉnh là cầu thủ tham gia (18 đặc trưng), cạnh có hướng là đường chuyền (9 đặc trưng), thêm 17 đặc trưng bối cảnh.")),
        h("div", h("strong", "GAT"), h("span", "3 tầng GATv2, gộp trung bình và cực đại, MLP ra một xác suất ŷ. Học trên train Euro 2024.")),
        h("div", h("strong", "Shapley"), h("span", "Chạy mô hình trên mọi nhóm con cầu thủ của pha bóng, rồi chia ŷ − v(∅) theo công thức Shapley.")))),
    h("section.section", h("div.head", h("h2", "Trò chơi hợp tác của một pha bóng")),
      h("div.prose",
        h("p", "Người chơi là n cầu thủ tham gia pha bóng (n ≤ " + T.max_players_per_graph + "). Giá trị v(S) là xác suất GAT dự đoán khi chỉ còn nhóm S: cầu thủ ngoài S được thay bằng cầu thủ trung bình của tập huấn luyện (đặc trưng đỉnh bằng 0 sau chuẩn hoá), đường chuyền có một đầu ngoài S nhận đặc trưng cạnh trung bình, cấu trúc đồ thị và bối cảnh giữ nguyên."),
        h("div.formula", "φᵢ = Σ_{S ⊆ N∖{i}}  |S|!·(n − |S| − 1)! / n!  ·  ( v(S ∪ {i}) − v(S) )        Σᵢ φᵢ = v(N) − v(∅) = ŷ − v(∅)"),
        h("p", `Vì n nhỏ nên duyệt hết 2ⁿ nhóm con, không lấy mẫu: ${fi(C.shapley_info.n_coalitions)} lần chạy mô hình cho ${fi(C.shapley_info.n_graphs)} pha bóng. Trang Pha bóng nạp nguyên bảng v(S) đó và tính lại φ ngay trong trình duyệt bằng cùng công thức.`),
        h("p", "Hai cách định nghĩa việc vắng một cầu thủ đã được thử, mỗi cách với hai đường cơ sở. Biến thể dùng để kết luận được chọn trên val Euro theo Spearman với xG + xA, trước khi nhìn test Euro hay World Cup:"),
        h("div.tscroll", h("table", h("thead", h("tr", h("th", "Biến thể"), h("th.r", "ρ trên val Euro"), h("th.r", "ρ trên test Euro"), h("th", ""))),
          h("tbody", sv.map((r) => h("tr" + (r.selected_on_val ? ".hl" : ""), h("td.name", r.variant), h("td.r", f(r.rho_val_mean, 3)), h("td.r", f(r.rho_test_mean, 3)), h("td", r.selected_on_val ? h("span.chip.acc", "được chọn") : ""))))))),
    ),
    h("section.section", h("div.head", h("h2", "Dữ liệu kiểm thử"), h("p.muted", "StatsBomb Open Data, FIFA World Cup 2022.")),
      h("div.grid.g4", stat("Trận", fi(T.n_matches), `${T.n_teams} đội · ${T.date_first.slice(8)}/${T.date_first.slice(5, 7)} – ${T.date_last.slice(8)}/${T.date_last.slice(5, 7)}/2022`), stat("Sự kiện", fi(T.n_events), `${fi(T.n_players)} cầu thủ · đã bỏ loạt sút luân lưu`),
        stat("Pha bóng", fi(T.n_possessions), `${fi(T.n_possessions_with_shot)} có cú sút · ${fi(T.n_possessions_without_graph)} không dựng được đồ thị`), stat("Đồ thị", fi(T.n_graphs), `trung bình ${f(T.mean_players_per_graph, 1)} cầu thủ, ${f(T.mean_edges_per_graph, 1)} cạnh`))),
    h("section.section", h("div.head", h("h2", "Chạy lại từ checkpoint có ra đúng số cũ không"),
      h("p.muted", `Bước 18 nạp lại các checkpoint, chạy lại suy luận trên cả 64 trận và so từng con số với kết quả đã lưu của các bước 10 – 15. ${C.summary.n_passed} trên ${C.summary.n_checks} phép đối chiếu đạt.`)),
      h("div.tscroll", h("table", h("thead", h("tr", h("th", "Phần"), h("th", "Phép đối chiếu"), h("th.r", "Sai lệch lớn nhất"), h("th.r", "Ngưỡng"), h("th", "Kết quả"))),
        h("tbody", C.summary.checks.map((c) => h("tr", h("td.small.muted", stageVi[c.stage] || c.stage), h("td", c.check, c.detail ? h("span.muted.small", ` · ${c.detail}`) : null), h("td.r", c.value === 0 ? "0" : Math.abs(c.value) < 1e-3 ? fexp(Math.abs(c.value)) : f(c.value, 4)),
          h("td.r.muted", c.tolerance === 0 ? "0" : fexp(c.tolerance)), h("td", h("span.chip." + (c.passed ? "ok" : "bad"), c.passed ? "✓ Đạt" : "✗ Lệch"))))))),
      rp.n_graphs ? h("p.muted.small", `GNNExplainer là thuật toán tối ưu có khởi tạo ngẫu nhiên. Chạy lại ${fi(rp.n_graphs)} pha bóng đầu với cùng seed cho mask lệch nhiều nhất ${fexp(rp.max_abs_mask_diff)} so với mask đã lưu (${rp.epochs} vòng, lr ${f(rp.lr, 2)}).`) : null),
    h("section.section", h("div.head", h("h2", "Các mô hình đã dùng"), h("p.muted", "Mã băm SHA-256 của file checkpoint, để kiểm tra đúng là các mô hình của bước 07. Không file nào bị ghi lại khi kiểm thử.")),
      h("div.tscroll", h("table", h("thead", h("tr", ["Checkpoint", "Dừng ở epoch", "AUC-PR val Euro", "Ngưỡng (val Euro)", "Tham số", "SHA-256"].map((c, i) => h("th" + (i && i < 5 ? ".r" : ""), c)))),
        h("tbody", Object.entries(ck).map(([k, v]) => h("tr" + (k === "gat_seed42" ? ".hl" : ""), h("td.name.mono", v.file), h("td.r", fi(v.best_epoch)), h("td.r", f(v.best_val_auc_pr, 3)), h("td.r", f(v.threshold_val_source, 3)), h("td.r", fi(v.n_parameters)), h("td.mono.small", v.sha256.slice(0, 16) + "…"))))))),
    h("section.section", h("div.head", h("h2", "Chạy lại toàn bộ")),
      h("pre.cmd", [
        "pip install -r requirements.txt",
        "# dữ liệu và baseline của World Cup 2022 (không có bước huấn luyện GNN nào)",
        "python -X utf8 scripts/01_download_data.py config_wc2022.yaml      # … đến 06, cùng config",
        "python -X utf8 scripts/10_generalize.py config_wc2022.yaml --source-config config.yaml",
        "python -X utf8 scripts/11_shapley.py    config_wc2022.yaml --source-config config.yaml   # … đến 17",
        "python -X utf8 scripts/18_external_test.py config_wc2022.yaml --source-config config.yaml",
        "python -X utf8 scripts/19_export_web.py    config_wc2022.yaml --source-config config.yaml",
        "# mở web/index.html, hoặc: python -m http.server 8000 --directory web",
      ].join("\n")),
      h("p.muted.small", `Phần mềm: Python ${PV.software.python}, PyTorch ${PV.software.torch}, PyTorch Geometric ${PV.software.torch_geometric}, NumPy ${PV.software.numpy}, pandas ${PV.software.pandas}, scikit-learn ${PV.software.sklearn}.`)),
    h("section.section", h("div.head", h("h2", "Giới hạn cần biết khi dùng số liệu")),
      h("div.prose", h("ul",
        h("li", "Giá trị Shapley giải thích mô hình GAT, không đo trực tiếp giá trị cầu thủ. Nếu mô hình sai ở một pha bóng thì lời giải thích cũng mô tả cái sai đó."),
        h("li", "ŷ chưa được hiệu chỉnh và cao hơn tần suất thật. Điểm của cầu thủ vì thế có thang của ŷ, không phải số cú sút kỳ vọng."),
        h("li", "Mô hình chỉ thấy phần pha bóng trước cú sút. Người chỉ xuất hiện để dứt điểm, và thủ môn, nhận rất ít điểm."),
        h("li", "xG + xA là mốc so sánh chứ không phải sự thật: nó bỏ qua toàn bộ khâu triển khai. Vì vậy trang So sánh dùng thêm sáu tiêu chí khác."),
        h("li", "Điểm cả giải là tổng, nên cầu thủ đá nhiều trận có lợi. Dùng đơn vị mỗi 90 phút khi so người đá ít."),
        h("li", "Một giải đấu ngoài là một phép thử. Kết quả cho thấy mô hình chuyển được từ Euro sang World Cup nam, chưa nói gì về giải vô địch quốc gia hay bóng đá nữ.")))),
  );
}
