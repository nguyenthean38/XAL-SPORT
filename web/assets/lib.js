/* Tiện ích chung: nạp dữ liệu, định dạng số, phép tính Shapley từ bảng v(S), và các hình vẽ SVG cơ bản.
   Không dùng thư viện ngoài để trang mở được không cần mạng. */
"use strict";

const WC = { core: null, matches: {}, pending: {} };
window.WC_CORE = (d) => { WC.core = d; };
window.WC_MATCH = (d) => {
  for (const p of d.poss) p.vt = null;                 // bảng v(S) giải mã khi cần
  WC.matches[d.id] = d;
  if (WC.pending[d.id]) { WC.pending[d.id].forEach((f) => f(d)); delete WC.pending[d.id]; }
};
/** Nạp dữ liệu một trận bằng thẻ <script> (chạy được cả khi mở file trực tiếp). */
function loadMatch(id) {
  if (WC.matches[id]) return Promise.resolve(WC.matches[id]);
  return new Promise((resolve, reject) => {
    if (WC.pending[id]) { WC.pending[id].push(resolve); return; }
    WC.pending[id] = [resolve];
    const s = document.createElement("script");
    s.src = `data/m/${id}.js`;
    s.onerror = () => { delete WC.pending[id]; reject(new Error(`Không nạp được dữ liệu trận ${id}`)); };
    document.head.appendChild(s);
  });
}

/* ---------- DOM ---------- */
const SVGNS = "http://www.w3.org/2000/svg";
/** h("div.card", {onclick}, child, ...) – con là chuỗi (chèn bằng textContent) hoặc phần tử. */
function h(tag, attrs, ...kids) {
  const [name, ...cls] = tag.split(".");
  const e = document.createElement(name || "div");
  if (cls.length) e.className = cls.join(" ");
  if (attrs != null && (typeof attrs !== "object" || attrs.nodeType || Array.isArray(attrs))) { kids.unshift(attrs); attrs = null; }
  if (attrs) for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") { for (const [p, x] of Object.entries(v)) if (x != null) (p.startsWith("--") ? e.style.setProperty(p, x) : (e.style[p] = x)); }
    else if (k === "html") e.innerHTML = v;             // chỉ dùng cho chuỗi tĩnh viết trong mã nguồn
    else e.setAttribute(k, v === true ? "" : v);
  }
  add(e, kids);
  return e;
}
function add(e, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k == null || k === false) continue;
    e.appendChild(k.nodeType ? k : document.createTextNode(String(k)));
  }
  return e;
}
function s(tag, attrs, ...kids) {
  const e = document.createElementNS(SVGNS, tag);
  if (attrs) for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v);
  }
  add(e, kids);
  return e;
}
const clear = (e) => { while (e.firstChild) e.removeChild(e.firstChild); return e; };

/* ---------- số ---------- */
/** Số thập phân kiểu Việt Nam: dấu phẩy thập phân, dấu chấm hàng nghìn. */
function f(v, d = 3) {
  if (v == null || !isFinite(v)) return "–";
  const neg = v < 0 && Math.abs(v) >= 0.5 * Math.pow(10, -d);
  const [a, b] = Math.abs(v).toFixed(d).split(".");
  return (neg ? "−" : "") + a.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + (b ? "," + b : "");
}
const fi = (v) => f(v, 0);
const fs = (v, d = 3) => (v == null || !isFinite(v) ? "–" : (v > 0 && Math.abs(v) >= 0.5 * Math.pow(10, -d) ? "+" : "") + f(v, d));
const fpct = (v, d = 1) => (v == null || !isFinite(v) ? "–" : f(100 * v, d) + "%");
function fp(p) {                                       // giá trị p
  if (p == null || !isFinite(p)) return "–";
  if (p < 0.001) return "< 0,001";
  return f(p, p < 0.1 ? 3 : 2);
}
function fexp(v) {                                     // số rất nhỏ: 2,2·10⁻¹⁶
  if (v === 0) return "0";
  const e = Math.floor(Math.log10(Math.abs(v)));
  const sup = String(e).replace("-", "⁻").replace(/\d/g, (c) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[c]);
  return f(v / Math.pow(10, e), 1) + "·10" + sup;
}
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const sum = (a) => a.reduce((x, y) => x + y, 0);

/* ---------- Shapley từ bảng v(S) ---------- */
const FACT = [1]; for (let i = 1; i <= 16; i++) FACT.push(FACT[i - 1] * i);
const POP = new Uint8Array(1 << 12); for (let i = 1; i < POP.length; i++) POP[i] = POP[i >> 1] + (i & 1);
/** Giải mã bảng v(S): base64 của 2^n số thực 64 bit (thứ tự byte nhỏ trước). Chỉ số = mã nhị phân của nhóm. */
function decodeV(b64) {
  const bin = atob(b64), u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  return new Float64Array(u8.buffer);
}
function vtable(p) { return p.vt || (p.vt = decodeV(p.v)); }
/** φ_i = Σ_{S ∌ i} |S|!(n−|S|−1)!/n! · (v(S ∪ {i}) − v(S)) – đúng công thức của explain/shapley.py. */
function shapley(v) {
  const n = Math.round(Math.log2(v.length)), phi = new Float64Array(n), w = [];
  for (let k = 0; k < n; k++) w.push(FACT[k] * FACT[n - k - 1] / FACT[n]);
  for (let i = 0; i < n; i++) {
    const bit = 1 << i; let acc = 0;
    for (let S = 0; S < v.length; S++) if (!(S & bit)) acc += w[POP[S]] * (v[S | bit] - v[S]);
    phi[i] = acc;
  }
  return phi;
}
/** Chỉ số tương tác Shapley I_ij (Grabisch & Roubens, 1999) cho mọi cặp. Trả mảng n×n. */
function interactions(v) {
  const n = Math.round(Math.log2(v.length)), out = Array.from({ length: n }, () => new Float64Array(n));
  if (n < 2) return out;
  const w = [];
  for (let k = 0; k < n - 1; k++) w.push(FACT[k] * FACT[n - k - 2] / FACT[n - 1]);
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
    const bi = 1 << i, bj = 1 << j; let acc = 0;
    for (let S = 0; S < v.length; S++) if (!(S & bi) && !(S & bj)) acc += w[POP[S]] * (v[S | bi | bj] - v[S | bi] - v[S | bj] + v[S]);
    out[i][j] = out[j][i] = acc;
  }
  return out;
}
/** Mọi cách chấm của một pha bóng, theo thứ tự cầu thủ của đồ thị. */
function credits(p) {
  if (p.cr) return p.cr;
  const v = vtable(p), n = p.pl.length, full = v.length - 1, phi = shapley(v);
  const loo = [], solo = [], gx = new Array(n).fill(0);
  for (let i = 0; i < n; i++) { loo.push(v[full] - v[full & ~(1 << i)]); solo.push(v[1 << i] - v[0]); }
  for (const [a, b, , , w] of p.e) { gx[a] += w; if (a !== b) gx[b] += w; }   // Σ w_e các cạnh gắn với cầu thủ (bước 12)
  let sp = 0; for (let i = 0; i < n; i++) sp += phi[i];
  return (p.cr = { phi: Array.from(phi), loo, solo, gx, tv: p.tv, gap: Math.abs(sp - (v[full] - v[0])), sumPhi: sp });
}

/* ---------- chú giải nổi ---------- */
const tipEl = () => document.getElementById("tip");
function showTip(ev, build) {
  const t = tipEl(); clear(t); build(t); t.hidden = false;
  const pad = 14, r = t.getBoundingClientRect();
  let x = ev.clientX + pad, y = ev.clientY + pad;
  if (x + r.width > innerWidth - 8) x = ev.clientX - r.width - pad;
  if (y + r.height > innerHeight - 8) y = ev.clientY - r.height - pad;
  t.style.left = Math.max(8, x) + "px"; t.style.top = Math.max(8, y) + "px";
}
function hideTip() { tipEl().hidden = true; }
/** Gắn chú giải cho một phần tử (rê chuột và bàn phím). rows: [[nhãn, giá trị, màu?], ...] */
function tip(node, title, rows) {
  const build = (t) => {
    if (title) t.appendChild(h("span.t", title));
    for (const [k, val, c] of (typeof rows === "function" ? rows() : rows)) {
      const line = h("div");
      if (c) line.appendChild(h("i.k", { style: { background: c } }));
      line.appendChild(h("b", val)); line.appendChild(document.createTextNode(" " + k));
      t.appendChild(line);
    }
  };
  node.addEventListener("pointermove", (e) => showTip(e, build));
  node.addEventListener("pointerleave", hideTip);
  node.addEventListener("focus", () => { const r = node.getBoundingClientRect(); showTip({ clientX: r.left + r.width / 2, clientY: r.top }, build); });
  node.addEventListener("blur", hideTip);
  return node;
}

/* ---------- biểu đồ ---------- */
function niceTicks(lo, hi, n = 5) {
  const span = hi - lo, step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((m) => span / m <= n + 0.5);
  const out = [];
  for (let t = Math.ceil(lo / step - 1e-9) * step; t <= hi + 1e-9; t += step) out.push(Math.round(t / step) * step);
  return out;
}
function legend(items) {
  return h("div.legend", items.map(([name, color, kind]) => h("span", h("i" + (kind ? "." + kind : ""), { style: { "--c": color } }), name)));
}
/** Bảng dữ liệu kèm theo biểu đồ (mọi giá trị đọc được mà không cần rê chuột). */
function tableView(cols, rows, label = "Xem bảng số liệu") {
  return h("details.tbl", h("summary", label), h("div.tscroll", h("table",
    h("thead", h("tr", cols.map((c, i) => h("th" + (i ? ".r" : ""), c)))),
    h("tbody", rows.map((r) => h("tr", r.map((c, i) => h("td" + (i ? ".r" : ""), c))))))));
}
/**
 * Biểu đồ đường trên một hệ trục. series: [{name, color, pts: [[x, y], ...], dots?}]
 * opts: {w, h, x: [lo, hi], y: [lo, hi], xl, yl, diag, fx, fy, hline, vline, tipX(x) → nhãn}
 */
function lineChart(series, o) {
  const W = o.w || 520, H = o.h || 360, m = { l: 46, r: 16, t: 12, b: 40 };
  const [x0, x1] = o.x, [y0, y1] = o.y, pw = W - m.l - m.r, ph = H - m.t - m.b;
  const X = (v) => m.l + (v - x0) / (x1 - x0) * pw, Y = (v) => m.t + ph - (v - y0) / (y1 - y0) * ph;
  const fx = o.fx || ((v) => f(v, 1)), fy = o.fy || ((v) => f(v, 1));
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": o.label || "" });
  for (const t of niceTicks(y0, y1)) svg.append(s("line", { class: "gridl", x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t) }),
    s("text", { class: "tick", x: m.l - 8, y: Y(t) + 4, "text-anchor": "end" }, fy(t)));
  for (const t of niceTicks(x0, x1)) svg.append(s("text", { class: "tick", x: X(t), y: H - m.b + 16, "text-anchor": "middle" }, fx(t)));
  svg.append(s("line", { class: "axisl", x1: m.l, x2: W - m.r, y1: Y(y0), y2: Y(y0) }));
  if (o.xl) svg.append(s("text", { x: m.l + pw / 2, y: H - 6, "text-anchor": "middle" }, o.xl));
  if (o.yl) svg.append(s("text", { x: 12, y: m.t + ph / 2, "text-anchor": "middle", transform: `rotate(-90 12 ${m.t + ph / 2})` }, o.yl));
  if (o.diag) svg.append(s("line", { class: "axisl", x1: X(o.diag[0]), y1: Y(o.diag[1]), x2: X(o.diag[2]), y2: Y(o.diag[3]) }));
  if (o.hline != null) svg.append(s("line", { class: "axisl", x1: m.l, x2: W - m.r, y1: Y(o.hline), y2: Y(o.hline) }));
  for (const se of series) {
    if (se.pts.length > 1 && !se.only) svg.append(s("polyline", { points: se.pts.map(([a, b]) => `${X(a).toFixed(1)},${Y(b).toFixed(1)}`).join(" "),
      fill: "none", stroke: se.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    if (se.dots) for (const [a, b, extra] of se.pts) svg.append(s("circle", { cx: X(a), cy: Y(b), r: se.r || 4.5, fill: se.color, stroke: "var(--surface)", "stroke-width": 2 }));
  }
  for (const mk of o.marks || []) {                    // điểm đánh dấu (ví dụ: điểm làm việc tại ngưỡng)
    svg.append(s("circle", { cx: X(mk.x), cy: Y(mk.y), r: 5.5, fill: mk.color, stroke: "var(--surface)", "stroke-width": 2 }));
    if (mk.label) svg.append(s("text", { class: "lbl", x: X(mk.x) + (mk.dx ?? 9), y: Y(mk.y) + (mk.dy ?? 4), "text-anchor": mk.anchor || "start" }, mk.label));
  }
  // lớp rê chuột: vạch dọc bám theo điểm x gần nhất, liệt kê mọi đường
  const cross = s("line", { class: "axisl", y1: m.t, y2: m.t + ph, visibility: "hidden" });
  const hit = s("rect", { x: m.l, y: m.t, width: pw, height: ph, fill: "transparent" });
  const at = (se, xv) => { let best = se.pts[0]; for (const p of se.pts) if (Math.abs(p[0] - xv) < Math.abs(best[0] - xv)) best = p; return best; };
  hit.addEventListener("pointermove", (e) => {
    const r = svg.getBoundingClientRect(), xv = x0 + ((e.clientX - r.left) / r.width * W - m.l) / pw * (x1 - x0);
    cross.setAttribute("x1", X(xv)); cross.setAttribute("x2", X(xv)); cross.setAttribute("visibility", "visible");
    showTip(e, (t) => {
      t.appendChild(h("span.t", (o.tipX || ((v) => `${o.xl || "x"} ≈ ${fx(v)}`))(xv)));
      for (const se of series) { const p = at(se, xv); t.appendChild(h("div", h("i.k", { style: { background: se.color } }), h("b", (o.tipY || ((v) => f(v, 3)))(p[1], p)), " " + se.name)); }
    });
  });
  hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
  svg.append(cross, hit);
  return h("div.chart", svg);
}

/** Thanh ngang so sánh: rows [{label, sub, value, lo, hi, main, text}], opts {max, min, fmt, zero} */
function barList(rows, o = {}) {
  const lo = o.min ?? Math.min(0, ...rows.map((r) => r.lo ?? r.value)), hi = o.max ?? Math.max(...rows.map((r) => r.hi ?? r.value)) * 1.04;
  const P = (v) => clamp((v - lo) / (hi - lo) * 100, 0, 100);
  const box = h("div.bars", { role: "list" });
  for (const r of rows) {
    const tr = h("div.bt");
    if (lo < 0) tr.appendChild(h("s", { style: { left: P(0) + "%" } }));
    if (o.ref != null) tr.appendChild(h("s", { style: { left: P(o.ref) + "%" } }));
    const a = Math.min(P(0), P(r.value)), b = Math.max(P(0), P(r.value));
    const bar = h("i" + (r.main ? ".main" : ""), { style: { left: a + "%", width: Math.max(b - a, 0.4) + "%", background: r.color || null, borderRadius: r.value < 0 ? "4px 0 0 4px" : null } });
    tr.appendChild(bar);
    if (r.lo != null && r.hi != null) tr.appendChild(h("u", { style: { left: P(r.lo) + "%", width: (P(r.hi) - P(r.lo)) + "%" } }));
    const fmt = o.fmt || ((v) => f(v, 3));
    tip(tr, r.label, [[o.unit || "", fmt(r.value)], ...(r.lo != null ? [["khoảng tin cậy 95%", `${fmt(r.lo)} – ${fmt(r.hi)}`]] : []), ...(r.tips || [])]);
    tr.tabIndex = 0;
    box.append(h("div.bl", { role: "listitem" }, r.label, r.sub ? h("small", r.sub) : null), tr, h("div.bv", r.text ?? fmt(r.value)));
  }
  return box;
}

/* ---------- sân bóng (đơn vị StatsBomb 120 × 80, đội giữ bóng luôn tấn công sang phải) ---------- */
function pitchSvg() {
  const svg = s("svg", { viewBox: "-3 -3 126 90", role: "img" });
  const L = (a) => s("path", { d: a, fill: "none", stroke: "var(--pitch-line)", "stroke-width": 0.35, "vector-effect": "none" });
  for (let i = 0; i < 6; i++) svg.append(s("rect", { x: i * 20, y: 0, width: 20, height: 80, fill: i % 2 ? "var(--pitch)" : "var(--pitch-2)" }));
  svg.append(L("M0 0H120V80H0Z"), L("M60 0V80"), s("circle", { cx: 60, cy: 40, r: 10, fill: "none", stroke: "var(--pitch-line)", "stroke-width": 0.35 }),
    L("M0 18H18V62H0"), L("M0 30H6V50H0"), L("M120 18H102V62H120"), L("M120 30H114V50H120"),
    L("M18 32A10 10 0 0 1 18 48"), L("M102 32A10 10 0 0 0 102 48"), L("M120 36H122.4V44H120"), L("M0 36H-2.4V44H0"),
    s("circle", { cx: 12, cy: 40, r: 0.5, fill: "var(--pitch-line)" }), s("circle", { cx: 108, cy: 40, r: 0.5, fill: "var(--pitch-line)" }),
    s("circle", { cx: 60, cy: 40, r: 0.5, fill: "var(--pitch-line)" }));
  return svg;
}
/** Họ (từ cuối) của tên hiển thị, dùng làm nhãn ngắn trên sân. */
function shortName(n) {
  const parts = String(n).trim().split(/\s+/);
  return parts.length > 1 ? parts[parts.length - 1] : parts[0];
}
