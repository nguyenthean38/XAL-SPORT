/* Trình khám phá pha bóng: sân bóng, chia công theo Shapley, bật / tắt cầu thủ theo bảng v(S) của mô hình. */
"use strict";

const STAGE_VI = { "Group Stage": "Vòng bảng", "Round of 16": "Vòng 1/8", "Quarter-finals": "Tứ kết", "Semi-finals": "Bán kết", "3rd Place Final": "Tranh hạng ba", "Final": "Chung kết" };
const PATTERN_VI = { "Regular Play": "Bóng sống", "From Corner": "Từ phạt góc", "From Free Kick": "Từ đá phạt", "From Throw In": "Từ ném biên", "From Counter": "Phản công",
  "From Goal Kick": "Từ phát bóng lên", "From Keeper": "Từ thủ môn", "From Kick Off": "Từ giao bóng", "Other": "Khác" };
const SHOT_VI = { Goal: "bàn thắng", Saved: "bị cản phá", Off: "ra ngoài", "Off T": "ra ngoài", Blocked: "bị chặn", Post: "trúng khung gỗ", Wayward: "chệch hướng", "Saved Off Target": "bị cản phá", "Saved to Post": "bị cản phá" };
const POS_VI = ["Thủ môn", "Hậu vệ", "Tiền vệ", "Tiền đạo"];
const pname = (id) => (WC.core.players[id] || [String(id)])[0];
const matchTitle = (m) => `${WC.core.teams[m.home]} ${m.hs}–${m.as} ${WC.core.teams[m.away]}`;
const clock = (p) => `${p.mi}:${String(p.se).padStart(2, "0")}`;

const EX = { matchId: null, possId: null, team: -1, filter: "all", sort: "time", mask: 0, layer: "graph", edge: "count", showShot: true };

/** Vẽ một pha bóng lên sân. st: {mask, layer, edge, showShot, onToggle, compact} */
function drawPossession(m, p, st) {
  const svg = pitchSvg(), cr = credits(p), n = p.pl.length;
  svg.setAttribute("aria-label", `Sân bóng: ${n} cầu thủ tham gia pha bóng, đội tấn công sang phải`);
  const X = (v) => v * 120, Y = (v) => v * 80;
  const maxAbs = Math.max(...cr.phi.map(Math.abs), 1e-9);
  const defs = s("defs", null,
    s("marker", { id: "ah", viewBox: "0 0 10 10", refX: 8.5, refY: 5, markerUnits: "userSpaceOnUse", markerWidth: 2.4, markerHeight: 2.4, orient: "auto-start-reverse" }, s("path", { d: "M0 0L10 5L0 10z", fill: "var(--pitch-ink)" })),
    s("marker", { id: "ahh", viewBox: "0 0 10 10", refX: 8.5, refY: 5, markerUnits: "userSpaceOnUse", markerWidth: 2.4, markerHeight: 2.4, orient: "auto-start-reverse" }, s("path", { d: "M0 0L10 5L0 10z", fill: "var(--pitch-hi)" })));
  svg.append(defs);
  svg.append(s("text", { x: 60, y: 85.2, "text-anchor": "middle", fill: "var(--pitch-ink)", "font-size": 2.6, opacity: .75 }, "Hướng tấn công →"));
  const R = (i) => 2.1 + 2.9 * Math.sqrt(Math.abs(cr.phi[i]) / maxAbs);

  if (st.layer === "events") {
    let k = 0;
    for (const [code, , x, y, ex, ey, ok] of p.ev) {
      if (code === 0 && ex != null) {
        k++;
        svg.append(s("line", { x1: X(x), y1: Y(y), x2: X(ex), y2: Y(ey), stroke: "var(--pitch-ink)", "stroke-width": 0.45, opacity: ok ? .9 : .45, "marker-end": "url(#ah)" }));
        if (!ok) svg.append(s("text", { x: X(ex), y: Y(ey) + 1, "text-anchor": "middle", fill: "var(--pitch-ink)", "font-size": 3 }, "×"));
        svg.append(s("text", { x: X(x) + 0.8, y: Y(y) - 0.9, fill: "var(--pitch-ink)", "font-size": 2.1, opacity: .85 }, k));
      } else if (code === 1 && ex != null) {
        svg.append(s("line", { x1: X(x), y1: Y(y), x2: X(ex), y2: Y(ey), stroke: "var(--pitch-ink)", "stroke-width": 0.35, opacity: .6, "stroke-dasharray": "1 0.9" }));
      } else {
        svg.append(s("rect", { x: X(x) - 0.6, y: Y(y) - 0.6, width: 1.2, height: 1.2, fill: "var(--pitch-ink)", opacity: .7, transform: `rotate(45 ${X(x)} ${Y(y)})` }));
      }
    }
  } else {
    const maxW = Math.max(...p.e.map((e) => (st.edge === "gx" ? e[4] : e[2])), 1e-9);
    const pairs = new Set(p.e.map((e) => e[0] + "-" + e[1]));
    for (const [a, b, cnt, comp, w] of p.e) {
      if (a === b) continue;
      const on = (st.mask >> a & 1) && (st.mask >> b & 1), t = (st.edge === "gx" ? w : cnt) / maxW;
      const x1 = X(p.px[a]), y1 = Y(p.py[a]), x2 = X(p.px[b]), y2 = Y(p.py[b]);
      const dx = x2 - x1, dy = y2 - y1, len = Math.hypot(dx, dy) || 1, ux = dx / len, uy = dy / len;
      const bend = pairs.has(b + "-" + a) ? 0.14 : 0.06;              // hai chiều A→B và B→A cong về hai phía
      const cx = (x1 + x2) / 2 - uy * len * bend, cy = (y1 + y2) / 2 + ux * len * bend;
      const sx = x1 + ux * (R(a) + 0.4), sy = y1 + uy * (R(a) + 0.4), tx = x2 - ux * (R(b) + 1.1), ty = y2 - uy * (R(b) + 1.1);
      const path = s("path", { d: `M${sx} ${sy}Q${cx} ${cy} ${tx} ${ty}`, fill: "none", stroke: st.edge === "gx" ? "var(--pitch-hi)" : "var(--pitch-ink)",
        "stroke-width": 0.3 + 1.0 * t, opacity: on ? 0.35 + 0.6 * t : 0.14, "marker-end": st.edge === "gx" ? "url(#ahh)" : "url(#ah)", "stroke-linecap": "round" });
      const hitp = s("path", { d: `M${sx} ${sy}Q${cx} ${cy} ${tx} ${ty}`, fill: "none", stroke: "transparent", "stroke-width": 3.2 });
      tip(hitp, `${pname(p.pl[a])} → ${pname(p.pl[b])}`, [["đường chuyền", String(cnt)], ["tỉ lệ thành công", fpct(comp, 0)], ["trọng số GNNExplainer (tổng các cạnh = 1)", f(w, 3)]]);
      svg.append(path, hitp);
    }
  }
  if (st.showShot && p.sh) {
    const sh = p.sh, x = X(sh.x), y = Y(sh.y);
    if (sh.ex != null) svg.append(s("line", { x1: x, y1: y, x2: X(sh.ex), y2: Y(sh.ey), stroke: "var(--pitch-hi)", "stroke-width": 0.5, "stroke-dasharray": "1.4 1", "marker-end": "url(#ahh)" }));
    const star = s("path", { d: `M${x} ${y - 2.2}L${x + 0.65} ${y - 0.7}L${x + 2.2} ${y - 0.65}L${x + 1} ${y + 0.4}L${x + 1.4} ${y + 2}L${x} ${y + 1.1}L${x - 1.4} ${y + 2}L${x - 1} ${y + 0.4}L${x - 2.2} ${y - 0.65}L${x - 0.65} ${y - 0.7}Z`,
      fill: "var(--pitch-hi)", stroke: "var(--pitch)", "stroke-width": 0.3 });
    tip(star, "Cú sút (sau điểm cắt, mô hình không được thấy)", [["người sút", pname(sh.p)], ["xG", f(sh.xg, 3)], ["kết quả", SHOT_VI[sh.o] || sh.o]]);
    svg.append(star);
  }
  // nhãn tên: đẩy xuống khi chồng nhau
  const lab = p.pl.map((id, i) => ({ i, x: X(p.px[i]), y: Y(p.py[i]) + R(i) + 3, t: shortName(pname(id)) }));
  lab.sort((a, b) => a.y - b.y);
  for (let it = 0; it < 4; it++) for (let a = 0; a < lab.length; a++) for (let b = a + 1; b < lab.length; b++) {
    const wa = lab[a].t.length * 0.75 + lab[b].t.length * 0.75;
    if (Math.abs(lab[a].x - lab[b].x) < wa && Math.abs(lab[a].y - lab[b].y) < 2.9) lab[b].y = lab[a].y + 2.9;
  }
  for (let i = 0; i < n; i++) {
    const on = st.mask >> i & 1, x = X(p.px[i]), y = Y(p.py[i]), r = R(i), id = p.pl[i];
    const g = s("g", { tabindex: 0, role: "button", "aria-pressed": on ? "true" : "false", "aria-label": `${pname(id)}, giá trị Shapley ${fs(cr.phi[i])}`, style: st.onToggle ? "cursor:pointer" : "" });
    g.append(s("circle", { cx: x, cy: y, r, fill: on ? (cr.phi[i] >= 0 ? "var(--pos)" : "var(--neg)") : "var(--pitch)", stroke: "var(--pitch-ink)", "stroke-width": 0.45,
      "stroke-dasharray": on ? null : "0.9 0.7", opacity: on ? 1 : .8 }));
    const j = m.jersey[id];
    if (j != null) g.append(s("text", { x, y: y + 0.95, "text-anchor": "middle", fill: "var(--pitch-ink)", "font-size": Math.min(2.7, r * 1.05), "font-weight": 600 }, j));
    tip(g, `${pname(id)} · ${POS_VI[p.pg[i]]}`, [["giá trị Shapley φ", fs(cr.phi[i]), cr.phi[i] >= 0 ? "var(--pos)" : "var(--neg)"], ["bỏ-một-người", fs(cr.loo[i])], ["một mình", fs(cr.solo[i])],
      ["GNNExplainer", f(cr.gx[i], 3)], ["TreeSHAP trên VAEP-lite", fs(cr.tv[i])]]);
    if (st.onToggle) {
      g.addEventListener("click", () => st.onToggle(i));
      g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); st.onToggle(i); } });
    }
    svg.append(g);
  }
  for (const l of lab) svg.append(s("text", { x: clamp(l.x, 5, 115), y: clamp(l.y, 3, 82), "text-anchor": "middle", fill: "var(--pitch-ink)", "font-size": 2.5, "font-weight": 500,
    stroke: "var(--pitch)", "stroke-width": 0.7, "paint-order": "stroke", "pointer-events": "none", opacity: (st.mask >> l.i & 1) ? 1 : .6 }, l.t));
  return svg;
}

/** Thác nước: v(∅) → cộng dần φ của từng cầu thủ → ŷ. */
function waterfall(p, mask, onToggle) {
  const cr = credits(p), v = vtable(p), order = cr.phi.map((_, i) => i).sort((a, b) => cr.phi[b] - cr.phi[a]);
  let cum = v[0]; const starts = {}; let lo = Math.min(0, v[0]), hi = v[0];
  for (const i of order) { starts[i] = cum; cum += cr.phi[i]; lo = Math.min(lo, cum); hi = Math.max(hi, cum); }
  hi = Math.max(hi, v[v.length - 1]); const span = (hi - lo) || 1, P = (x) => (x - lo) / span * 100;
  const row = (cb, name, a, b, color, text, off, title, rows) => {
    const tr = h("div.tr", { tabindex: 0 }, h("s", { style: { left: P(0) + "%" } }), h("i", { style: { left: P(Math.min(a, b)) + "%", width: Math.max(Math.abs(P(b) - P(a)), 0.5) + "%", background: color } }));
    tip(tr, title, rows);
    return h("div.wfrow" + (off ? ".off" : ""), cb || h("span"), h("div.nm", name), tr, h("div.vv", text));
  };
  const box = h("div.wf");
  box.append(row(null, h("span", "v(∅) ", h("small", "mọi cầu thủ ở mức trung bình")), 0, v[0], "var(--mute)", f(v[0], 3), false, "Đường cơ sở v(∅)", [["dự đoán khi mọi cầu thủ được thay bằng cầu thủ trung bình", f(v[0], 4)]]));
  for (const i of order) {
    const on = mask >> i & 1, id = "wf-" + p.id + "-" + i;
    const cb = h("input", { type: "checkbox", id, checked: !!on, "aria-label": `Giữ ${pname(p.pl[i])} trong nhóm`, onchange: () => onToggle(i) });
    box.append(row(cb, h("label", { for: id, style: { cursor: "pointer" } }, pname(p.pl[i])), starts[i], starts[i] + cr.phi[i], cr.phi[i] >= 0 ? "var(--pos)" : "var(--neg)", fs(cr.phi[i], 3), !on,
      pname(p.pl[i]), [["giá trị Shapley φ", fs(cr.phi[i], 4)], ["từ", f(starts[i], 4)], ["đến", f(starts[i] + cr.phi[i], 4)]]));
  }
  box.append(row(null, h("span", "ŷ ", h("small", "dự đoán của GAT")), 0, v[v.length - 1], "var(--ink)", f(v[v.length - 1], 3), false, "Dự đoán ŷ = v(N)", [["xác suất dẫn đến cú sút theo GAT", f(v[v.length - 1], 4)]]));
  return box;
}

function interactionMatrix(p) {
  const I = interactions(vtable(p)), n = p.pl.length;
  let mx = 1e-9; for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) mx = Math.max(mx, Math.abs(I[i][j]));
  const names = p.pl.map((id) => shortName(pname(id)));
  const tb = h("table", h("thead", h("tr", h("th"), names.map((t) => h("th", t)))));
  const body = h("tbody");
  for (let i = 0; i < n; i++) {
    const tr = h("tr", h("th.rowh", names[i]));
    for (let j = 0; j < n; j++) {
      if (i === j) { tr.append(h("td", { style: { background: "var(--surface-2)" } }, "")); continue; }
      const val = I[i][j], a = Math.round(8 + 50 * Math.abs(val) / mx);
      const td = h("td", { tabindex: 0, style: { background: `color-mix(in srgb, ${val >= 0 ? "var(--pos)" : "var(--neg)"} ${a}%, var(--surface))` } }, fs(val, 2));
      tip(td, `${pname(p.pl[i])} và ${pname(p.pl[j])}`, [["chỉ số tương tác I", fs(val, 4)], [val >= 0 ? "bổ trợ nhau: có cả hai thì tăng nhiều hơn tổng từng người" : "thay thế nhau: có cả hai thì tăng ít hơn tổng từng người", ""]]);
      tr.append(td);
    }
    body.append(tr);
  }
  tb.append(body);
  return h("div.matrix", tb);
}

/* ---------- trang "Pha bóng" ---------- */
function viewExplorer(root) {
  const C = WC.core;
  if (EX.matchId == null) { const fin = C.matches.find((m) => m.stage === "Final"); EX.matchId = fin.id; }
  const sel = h("select", { id: "ex-match", onchange: (e) => { EX.matchId = +e.target.value; EX.possId = null; EX.team = -1; load(); } });
  for (const st of Object.keys(STAGE_VI)) {
    const og = h("optgroup", { label: STAGE_VI[st] });
    for (const m of C.matches.filter((x) => x.stage === st)) og.append(h("option", { value: m.id, selected: m.id === EX.matchId }, `${matchTitle(m)} · ${m.date.slice(8)}/${m.date.slice(5, 7)}`));
    sel.append(og);
  }
  const seg = (items, key, after) => h("div.seg", { role: "group" }, items.map(([val, label]) => h("button", { type: "button", "aria-pressed": String(EX[key] === val), onclick: () => { EX[key] = val; (after || render)(); } }, label)));
  const ctrl = h("div.controls"), body = h("div");
  root.append(
    h("header", h("span.eyebrow", "Khám phá"), h("h1", "Từng pha bóng, từng cầu thủ"),
      h("p.lead", "Chọn một trận và một pha bóng. Sân bóng vẽ đúng đồ thị mà mô hình nhìn thấy; thanh bên dưới chia xác suất dẫn đến cú sút cho từng cầu thủ. Tắt một cầu thủ để xem dự đoán của mô hình thay đổi ra sao.")),
    ctrl, body);

  function load() {
    clear(body).append(h("div.loading", "Đang nạp dữ liệu trận…"));
    loadMatch(EX.matchId).then(render).catch((e) => clear(body).append(h("div.note", e.message + ". Hãy kiểm tra thư mục web/data/m.")));
  }
  function visible(m) {
    let ps = m.poss.filter((p) => (EX.team < 0 || p.t === EX.team) && (EX.filter === "all" || (EX.filter === "shot" ? p.y === 1 : p.g === 1)));
    if (EX.sort === "yhat") ps = [...ps].sort((a, b) => b.yh - a.yh);
    return ps;
  }
  function pick(p) { EX.possId = p.id; EX.mask = (1 << p.pl.length) - 1; }
  function render() {
    const m = WC.matches[EX.matchId]; if (!m) return load();
    const info = C.matches.find((x) => x.id === EX.matchId);
    clear(ctrl).append(
      h("label.field", { for: "ex-match" }, h("span", "Trận đấu"), sel),
      h("div.field", h("span", "Đội giữ bóng"), seg([[-1, "Cả hai"], [info.home, C.teams[info.home]], [info.away, C.teams[info.away]]], "team", () => { EX.possId = null; render(); })),
      h("div.field", h("span", "Kết cục thật"), seg([["all", "Tất cả"], ["shot", "Có cú sút"], ["goal", "Bàn thắng"]], "filter", () => { EX.possId = null; render(); })),
      h("div.field", h("span", "Sắp xếp"), seg([["time", "Thời gian"], ["yhat", "ŷ cao nhất"]], "sort")));
    const ps = visible(m);
    let p = ps.find((x) => x.id === EX.possId);
    if (!p && ps.length) {                              // mặc định: pha bóng dẫn đến bàn thắng có ŷ cao nhất, nếu không thì ŷ cao nhất
      const goals = ps.filter((x) => x.g && x.pl.length >= 4);
      p = (goals.length ? goals : ps).reduce((a, b) => (b.yh > a.yh ? b : a));
      pick(p);
    }
    const list = h("ol");
    for (const q of ps) {
      const oc = q.g ? h("span.chip.goal.oc", "Bàn thắng") : q.y ? h("span.chip.acc.oc", "Có sút") : null;
      list.append(h("li", h("button", { type: "button", "aria-current": String(p && q.id === p.id), onclick: () => { pick(q); render(); } },
        h("span.tm", `${q.mi}'`),
        h("span.pb", h("span", `${C.teams[q.t]} · ${q.pl.length} cầu thủ`), h("span.meter", h("i", { style: { width: q.yh * 100 + "%" } }))),
        h("span", { style: { display: "flex", gap: "6px", alignItems: "center" } }, oc, h("span.yv", f(q.yh, 2))))));
    }
    const side = h("div.plist", h("div.phead", h("span", `${fi(ps.length)} pha bóng`), h("span", "ŷ = dự đoán của GAT")), list);
    clear(body).append(h("div.explorer", side, p ? stage(m, info, p) : h("div.note", "Không có pha bóng nào khớp bộ lọc.")));
    const cur = list.querySelector('[aria-current="true"]');
    if (cur) list.scrollTop = Math.max(0, cur.offsetTop - list.clientHeight / 2);
  }
  function stage(m, info, p) {
    const cr = credits(p), v = vtable(p), n = p.pl.length, thr = C.prediction.curves.threshold.gat_42, vS = v[EX.mask], full = (1 << n) - 1;
    const toggle = (i) => { EX.mask ^= 1 << i; render(); };
    const truth = p.g ? h("span.chip.goal", `Thật: bàn thắng · ${pname(p.sh.p)} · xG ${f(p.xg, 2)}`)
      : p.y ? h("span.chip.acc", `Thật: có cú sút (${SHOT_VI[p.sh.o] || p.sh.o}) · ${pname(p.sh.p)} · xG ${f(p.xg, 2)}`) : h("span.chip", "Thật: không có cú sút");
    const predPos = p.yh >= thr, right = predPos === (p.y === 1);
    const hdr = h("div.phdr",
      h("div.ttl", h("h2", `${C.teams[p.t]} · phút ${clock(p)}`), h("span.muted.small", `${matchTitle(info)} · ${STAGE_VI[info.stage]} · hiệp ${p.pe} · ${PATTERN_VI[p.pp] || p.pp} · pha bóng số ${p.id}`)),
      h("div.chips", truth, h("span.chip." + (right ? "ok" : "bad"), `${right ? "✓" : "✗"} Mô hình: ${predPos ? "có sút" : "không sút"} (ngưỡng ${f(thr, 2)})`)));
    const pitch = h("div.pitchwrap", drawPossession(m, p, { mask: EX.mask, layer: EX.layer, edge: EX.edge, showShot: EX.showShot, onToggle: toggle }));
    const segL = (items, key) => h("div.seg", { role: "group" }, items.map(([val, label]) => h("button", { type: "button", "aria-pressed": String(EX[key] === val), onclick: () => { EX[key] = val; render(); } }, label)));
    const bar = h("div.pitchbar",
      h("div.controls", segL([["graph", "Đồ thị mô hình thấy"], ["events", "Diễn biến thật"]], "layer"),
        EX.layer === "graph" ? segL([["count", "Cạnh: số đường chuyền"], ["gx", "Cạnh: trọng số GNNExplainer"]], "edge") : null,
        p.sh ? segL([[true, "Hiện cú sút"], [false, "Ẩn cú sút"]], "showShot") : null),
      legend([["tăng xác suất", "var(--pos)", "dot"], ["giảm xác suất", "var(--neg)", "dot"], ["vòng tròn to = |φ| lớn", "var(--mute)", "dot"]]));
    const readout = h("div.readout",
      h("div.stat", h("span.label", "Dự đoán ŷ của GAT"), h("span.value", f(p.yh, 3)), h("span.sub", `GCN ${f(p.alt[0], 2)} · GAT 3 seed ${f(p.alt[1], 2)}`)),
      h("div.stat", h("span.label", "Đường cơ sở v(∅)"), h("span.value", f(p.v0, 3)), h("span.sub", "mọi cầu thủ ở mức trung bình")),
      h("div.stat", h("span.label", EX.mask === full ? "Nhóm đang chọn: đủ người" : `Nhóm đang chọn: ${POP[EX.mask]}/${n} người`), h("span.value", f(vS, 3), EX.mask === full ? null : h("small", ` ${fs(vS - p.yh, 3)}`)),
        h("span.sub", "v(S): mô hình dự đoán khi chỉ còn nhóm này")),
      h("div.stat", h("span.label", "Baseline học ở Euro"), h("span.value", f(p.alt[3], 2), h("small", " VAEP-lite")), h("span.sub", `xT lớn nhất ${f(p.alt[2], 3)} (không phải xác suất)`)));
    const wfCard = h("div.card",
      h("div", { style: { display: "flex", justifyContent: "space-between", gap: "10px", flexWrap: "wrap", alignItems: "center" } },
        h("h3", "Chia xác suất cho từng cầu thủ"),
        h("div.controls", h("button.btn", { type: "button", onclick: () => { EX.mask = full; render(); } }, "Bật tất cả"), h("button.btn", { type: "button", onclick: () => { EX.mask = 0; render(); } }, "Tắt tất cả"))),
      h("p.muted.small", "Mỗi thanh là giá trị Shapley φ của một cầu thủ, tính chính xác từ " + fi(v.length) + " nhóm con. Bỏ dấu chọn (hoặc bấm vào cầu thủ trên sân) để thay cầu thủ đó bằng cầu thủ trung bình."),
      waterfall(p, EX.mask, toggle),
      h("div.eq", `v(∅) + Σφ = ${f(p.v0, 4)} + ${f(cr.sumPhi, 4)} = ${f(p.v0 + cr.sumPhi, 4)} = ŷ   (sai lệch ${fexp(cr.gap)})`));
    // bảng đối chiếu các cách chấm trong pha bóng này
    const role = (id) => (p.sh && p.sh.p === id ? "sút" : p.sh && p.sh.a === id ? "chuyền quyết định" : "");
    const order = cr.phi.map((_, i) => i).sort((a, b) => cr.phi[b] - cr.phi[a]);
    const mxp = Math.max(...cr.phi.map(Math.abs), 1e-9);
    const cmp = h("div.tscroll", h("table",
      h("thead", h("tr", h("th", "Cầu thủ"), h("th", "Vai trò thật"), h("th.r", "Shapley φ"), h("th.r", "Bỏ-một-người"), h("th.r", "Một mình"), h("th.r", "GNNExplainer"), h("th.r", "TreeSHAP-VAEP"))),
      h("tbody", order.map((i) => h("tr", h("td.name", pname(p.pl[i]), h("div.muted.small", { style: { fontWeight: 400 } }, POS_VI[p.pg[i]])), h("td.small", role(p.pl[i]) || "–"),
        h("td.r", h("span.cellbar" + (cr.phi[i] < 0 ? ".neg" : ""), { style: { width: 60 * Math.abs(cr.phi[i]) / mxp + "px" } }), fs(cr.phi[i])),
        h("td.r", fs(cr.loo[i])), h("td.r", fs(cr.solo[i])), h("td.r", f(cr.gx[i], 3)), h("td.r", cr.tv[i] ? fs(cr.tv[i]) : "0")),
      ), h("tr", h("td.name", "Tổng"), h("td.small.muted", `cần bằng ŷ − v(∅) = ${fs(p.yh - p.v0)}`), h("td.r", fs(cr.sumPhi)), h("td.r", fs(sum(cr.loo))), h("td.r", fs(sum(cr.solo))),
        h("td.r.muted", "(Σ cạnh = 1)"), h("td.r", fs(sum(cr.tv)))))));
    const cmpCard = h("div.card", h("h3", "Cùng pha bóng, năm cách chấm"),
      h("p.muted.small", "Chỉ Shapley có tổng bằng đúng ŷ − v(∅). TreeSHAP trên VAEP-lite chia một dự đoán khác (của mô hình cây) và chỉ cho người thực hiện vài hành động cuối. Vai trò thật lấy từ cú sút, là thông tin mô hình không được thấy."),
      cmp);
    const interCard = n >= 2 ? h("div.card", h("h3", "Hai cầu thủ bổ trợ hay thay thế nhau"),
      h("p.muted.small", "Chỉ số tương tác Shapley của từng cặp, tính từ cùng bảng v(S). Xanh: có cả hai thì xác suất tăng nhiều hơn tổng mức tăng của từng người. Đỏ: hai người thay thế được cho nhau."),
      interactionMatrix(p)) : null;
    return h("div.stage", hdr, pitch, bar, readout, wfCard, cmpCard, interCard);
  }
  load();
}
