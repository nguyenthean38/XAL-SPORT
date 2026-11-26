// Bộ slide THUYẾT TRÌNH CHI TIẾT: bài toán → dữ liệu → mô hình → giải thích bằng Shapley → kết quả → kết luận.
// Mọi số liệu đọc từ outputs/slides_talk/facts.json và facts_more.json; mọi hình từ outputs/slides_talk/*.png.
// Chạy: python -X utf8 scripts/slides/make_figures.py && python -X utf8 scripts/slides/make_figures_more.py
//       NODE_PATH=<thư mục có node_modules/pptxgenjs> node scripts/slides/build_slides_talk.js
const pptxgen = require("pptxgenjs");
const path = require("path");
const fs = require("fs");
const { applyTheme } = require("C:/Users/ADMIN/.claude/skills/synced/91521eb8-0312-457d-b875-96c5d14c1046_874e1fb0-1ed2-4a3f-a2b7-0e6e8219799e/pptx/scripts/apply_theme.js");

const HERE = __dirname, ROOT = path.resolve(HERE, "..", ".."), FIG = path.join(ROOT, "outputs", "slides_talk");
const OUTFILE = path.join(ROOT, "ThuyetTrinh_Shapley_XAI_GNN.pptx");
const F = JSON.parse(fs.readFileSync(path.join(FIG, "facts.json"), "utf8"));
const G = JSON.parse(fs.readFileSync(path.join(FIG, "facts_more.json"), "utf8"));

const THEME = {
  name: "XAI Football Pitch", headFontFace: "Segoe UI", bodyFontFace: "Segoe UI",
  colors: { dk1: "1C2420", lt1: "FFFFFF", dk2: "0F3D2E", lt2: "F2F6F3", accent1: "1E8A5A", accent2: "D4951B", accent3: "3F7F86", accent4: "6B7872", accent5: "C8402F", accent6: "D3DFD7", hlink: "1E8A5A", folHlink: "3F7F86" },
};
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: "Segoe UI", bodyFontFace: "Segoe UI" };
pres.title = "Giải thích dự đoán của GNN trên mạng chuyền bóng bằng giá trị Shapley";
pres.author = "Nguyễn Thế An, Đặng Hữu Nghĩa";
const C = pres.SchemeColor, H = THEME.colors;
const SECTIONS = ["Bài toán", "Dữ liệu", "Mô hình", "Giải thích", "Kết quả", "Kết luận"];

// ---------- định dạng số (kiểu Việt Nam) ----------
const vn = (v, d = 3) => v.toFixed(d).replace(".", ",");
const pct = (v, d = 0) => (100 * v).toFixed(d).replace(".", ",") + "%";
const sg = (v, d = 3) => (v >= 0 ? "+" : "−") + vn(Math.abs(v), d);
const int = (v) => Math.round(v).toLocaleString("de-DE");
const pv = (p) => (p < 0.001 ? "< 0,001" : vn(p, p < 0.1 ? 3 : 2));
const sup = (e) => String(e).replace("-", "⁻").replace(/\d/g, (c) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[c]);
const sci = (v) => { const e = Math.floor(Math.log10(v)); return `${vn(v / 10 ** e, 0)}·10${sup(e)}`; };

pres.defineSlideMaster({
  title: "CONTENT", background: { color: H.lt2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.78, w: 12.15, h: 0.85, fontSize: 28, bold: true, color: C.text2, margin: 0, valign: "top", align: "left" } } },
    { text: { text: "Giải thích dự đoán của GNN trên mạng chuyền bóng · Đồ án CNTT · ĐH Tôn Đức Thắng", options: { x: 0.6, y: 7.06, w: 10, h: 0.28, fontSize: 9.5, color: C.accent4, margin: 0 } } },
  ],
  slideNumber: { x: 12.2, y: 7.06, w: 0.55, h: 0.28, fontSize: 10, color: H.accent4, align: "right" },
});
pres.defineSlideMaster({ title: "DARK", background: { color: H.dk2 }, objects: [], slideNumber: { x: 12.2, y: 7.06, w: 0.55, h: 0.28, fontSize: 10, color: "8FA89C", align: "right" } });

// ---------- thành phần dùng lại ----------
const shadow = () => ({ type: "outer", color: "0F3D2E", blur: 10, offset: 2, angle: 90, opacity: 0.1 });
let slideNo = 0;
/** Trang nội dung: hàng chỉ đường (6 phần, phần hiện tại tô đậm) + tiêu đề. */
function content(sec, title, notes) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: SECTIONS[sec] });
  slideNo += 1;
  SECTIONS.forEach((name, i) => {
    const on = i === sec, x = 0.6 + i * 1.5;
    s.addShape(pres.ShapeType.roundRect, { x, y: 0.3, w: 1.4, h: 0.28, fill: { color: on ? C.text2 : C.background1 }, line: { color: on ? C.text2 : C.accent6, width: 0.75 }, rectRadius: 0.14, objectName: "nav-" + i });
    s.addText(`${i + 1}  ${name}`, { x, y: 0.3, w: 1.4, h: 0.28, fontSize: 10, bold: on, color: on ? C.background1 : C.accent4, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "nav-text-" + i });
  });
  s.addText(title, { placeholder: "title" });
  s.addNotes(notes);
  return s;
}
function card(s, x, y, w, h, fill = C.background1, name = "card") {
  s.addShape(pres.ShapeType.roundRect, { x, y, w, h, fill: { color: fill }, line: { color: C.accent6, width: 0.5 }, rectRadius: 0.1, shadow: shadow(), objectName: name });
}
/** Hình đặt trong thẻ trắng. */
function figCard(s, name, x, y, w, h, pad = 0.15) {
  card(s, x, y, w, h, C.background1, "fig-card");
  s.addImage({ path: path.join(FIG, name), x: x + pad, y: y + pad, w: w - 2 * pad, h: h - 2 * pad, sizing: { type: "contain", w: w - 2 * pad, h: h - 2 * pad }, objectName: "figure-" + name });
}
const txt = (s, t, x, y, w, h, o = {}) => s.addText(t, Object.assign({ x, y, w, h, fontSize: 14, color: C.text1, margin: 0, isTextBox: true, valign: "top", objectName: "text" }, o));
const head = (s, t, x, y, w, o = {}) => txt(s, t, x, y, w, 0.36, Object.assign({ fontSize: 16, bold: true, color: C.text2, objectName: "heading" }, o));
function bullets(s, items, x, y, w, h, o = {}) {
  s.addText(items.map((it, i) => ({ text: typeof it === "string" ? it : it.t, options: { bullet: { indent: 14 }, breakLine: i < items.length - 1, bold: !!it.b, paraSpaceAfter: o.after ?? 7 } })),
    { x, y, w, h, fontSize: o.size || 14, color: o.color || C.text1, margin: 0, isTextBox: true, valign: "top", objectName: "bullets" });
}
function badge(s, label, x, y, d = 0.5, fill = C.accent2, size = 16) {
  s.addShape(pres.ShapeType.ellipse, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: "badge" });
  txt(s, String(label), x, y, d, d, { fontSize: size, bold: true, color: C.background1, align: "center", valign: "middle", objectName: "badge-text" });
}
/** Thẻ có tiêu đề + các gạch đầu dòng. */
function infoCard(s, x, y, w, h, title, items, o = {}) {
  card(s, x, y, w, h, o.fill || C.background1);
  const dark = o.fill === C.text2;
  if (o.badge != null) badge(s, o.badge, x + 0.22, y + 0.2, 0.46, C.accent2, 15);
  const tx = x + (o.badge != null ? 0.82 : 0.25);
  txt(s, title, tx, y + 0.2, w - (tx - x) - 0.2, 0.46, { fontSize: o.titleSize || 16, bold: true, color: dark ? C.background1 : C.text2, valign: "middle", objectName: "card-title" });
  if (items && items.length) {
    if (o.plain) txt(s, items.join("\n"), x + 0.25, y + 0.78, w - 0.5, h - 0.95, { fontSize: o.size || 13.5, color: dark ? C.accent6 : C.text1, paraSpaceAfter: 5, objectName: "card-body" });
    else bullets(s, items, x + 0.25, y + 0.78, w - 0.5, h - 0.95, { size: o.size || 13.5, color: dark ? C.accent6 : C.text1, after: o.after ?? 6 });
  }
}
function stat(s, x, y, w, h, value, label, o = {}) {
  card(s, x, y, w, h, o.fill || C.background1, "stat");
  const dark = o.fill === C.text2;
  txt(s, value, x + 0.22, y + 0.12, w - 0.44, h * 0.52, { fontSize: o.size || 34, bold: true, color: C.accent2, valign: "middle", objectName: "stat-value" });
  txt(s, label, x + 0.22, y + 0.12 + h * 0.52, w - 0.44, h * 0.48 - 0.2, { fontSize: o.labelSize || 13, color: dark ? C.accent6 : C.text1, objectName: "stat-label" });
}
function takeaway(s, text, y = 6.22) {
  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y, w: 12.15, h: 0.64, fill: { color: C.text2 }, line: { color: C.text2, width: 0 }, rectRadius: 0.1, objectName: "takeaway-bg" });
  badge(s, "→", 0.78, y + 0.12, 0.4, C.accent2, 14);
  txt(s, text, 1.35, y, 11.2, 0.64, { fontSize: 15, bold: true, color: C.background1, valign: "middle", objectName: "takeaway" });
}
function table(s, rows, { x, y, w, colW, fontSize = 13, rowH = 0.42, align = null, hl = [] }) {
  const data = rows.map((r, ri) => r.map((cell, ci) => {
    const o = typeof cell === "object" && cell !== null ? cell : { t: String(cell) };
    const isHead = ri === 0;
    return { text: o.t, options: { fontSize, bold: isHead || !!o.b, color: isHead ? C.background1 : o.c || C.text1, fill: { color: isHead ? H.dk2 : hl.includes(ri) ? "FBF1D9" : "FFFFFF" },
      align: o.align || (align ? align[ci] : ci === 0 ? "left" : "center"), valign: "middle", margin: [3, 7, 3, 7], border: { type: "solid", pt: 0.5, color: H.accent6 } } };
  }));
  s.addTable(data, { x, y, w, colW, rowH, objectName: "table" });
}
/** Vạch sân bóng làm hoạ tiết cho trang tối. */
function pitchMotif(s) {
  const line = { color: "1D5A44", width: 1.5 };
  s.addShape(pres.ShapeType.line, { x: 10.2, y: 0, w: 0, h: 7.5, line, objectName: "motif-halfway" });
  s.addShape(pres.ShapeType.ellipse, { x: 8.55, y: 2.1, w: 3.3, h: 3.3, fill: { type: "none" }, line, objectName: "motif-circle" });
  s.addShape(pres.ShapeType.ellipse, { x: 10.13, y: 3.68, w: 0.14, h: 0.14, fill: { color: "1D5A44" }, line, objectName: "motif-spot" });
  s.addShape(pres.ShapeType.rect, { x: 12.0, y: 2.0, w: 1.4, h: 3.5, fill: { type: "none" }, line, objectName: "motif-box" });
}
function divider(sec, title, lines, notes) {
  pres.addSection({ title: SECTIONS[sec] });
  const s = pres.addSlide({ masterName: "DARK", sectionTitle: SECTIONS[sec] }); slideNo += 1;
  pitchMotif(s);
  txt(s, `PHẦN ${sec + 1} / ${SECTIONS.length}`, 0.8, 1.5, 6, 0.4, { fontSize: 14, bold: true, color: C.accent2, charSpacing: 3, objectName: "div-kicker" });
  txt(s, "0" + (sec + 1), 0.8, 1.95, 3, 1.5, { fontSize: 96, bold: true, color: C.accent2, valign: "middle", objectName: "div-num" });
  txt(s, title, 0.8, 3.55, 7.4, 1.0, { fontSize: 38, bold: true, color: C.background1, valign: "top", objectName: "div-title" });
  txt(s, lines.join("   ·   "), 0.8, 4.75, 7.4, 0.9, { fontSize: 16, color: C.accent6, objectName: "div-sub" });
  s.addNotes(notes);
  return s;
}

const ex = F.example, P = F.profile, T = F.target, S = F.source, D = G.data;
const shp = P["Shapley trên GAT"], solo = P["Một mình trên GAT"], tv = P["TreeSHAP trên VAEP-lite"], gx = P["GNNExplainer"], loo = P["Bỏ-một-người trên GAT"], prk = P["PageRank"];
const gat = F.pred.gat_42, vaep = F.pred.vaep_euro, xt = F.pred.xt_euro, gcn = F.pred.gcn_42, gm = F.gat;
const phi = Object.fromEntries(ex.short.map((n, i) => [n, ex.phi[i]]));
const nf = G.features;

// ===================================================================== 1. BÌA
pres.addSection({ title: "Mở đầu" });
{
  const s = pres.addSlide({ masterName: "DARK", sectionTitle: "Mở đầu" }); slideNo += 1;
  pitchMotif(s);
  s.addShape(pres.ShapeType.roundRect, { x: 0.8, y: 0.6, w: 2.1, h: 1.2, fill: { color: C.background1 }, line: { color: C.background1, width: 0 }, rectRadius: 0.1, objectName: "logo-bg" });
  s.addImage({ path: path.join(HERE, "media/image1.png"), x: 0.9, y: 0.68, w: 1.9, h: 1.05, sizing: { type: "contain", w: 1.9, h: 1.05 }, objectName: "logo" });
  txt(s, "TRƯỜNG ĐẠI HỌC TÔN ĐỨC THẮNG · KHOA CÔNG NGHỆ THÔNG TIN", 3.2, 0.8, 6.9, 0.4, { fontSize: 11, bold: true, color: C.accent6, charSpacing: 1.5, objectName: "school" });
  txt(s, "ĐỒ ÁN CÔNG NGHỆ THÔNG TIN", 3.2, 1.2, 6.6, 0.4, { fontSize: 12, bold: true, color: C.accent2, charSpacing: 1.5, objectName: "kind" });
  txt(s, "Giải thích dự đoán của mạng nơ-ron đồ thị trên mạng chuyền bóng để đánh giá đóng góp tấn công của cầu thủ bóng đá", 0.8, 2.35, 8.9, 2.1, { fontSize: 31, bold: true, color: C.background1, objectName: "title" });
  txt(s, "Trong một pha tấn công, mỗi cầu thủ đóng góp bao nhiêu?", 0.8, 4.55, 8.9, 0.5, { fontSize: 19, color: C.accent2, objectName: "subtitle" });
  txt(s, [{ text: "Nguyễn Thế An", options: { bold: true, color: C.background1, breakLine: true } }, { text: "MSSV 52300003", options: { color: C.accent6, breakLine: true } }, { text: " ", options: { fontSize: 6, breakLine: true } },
    { text: "Đặng Hữu Nghĩa", options: { bold: true, color: C.background1, breakLine: true } }, { text: "MSSV 52300227", options: { color: C.accent6 } }], 0.8, 5.5, 4, 1.3, { fontSize: 14, objectName: "students" });
  txt(s, [{ text: "Giảng viên hướng dẫn", options: { color: C.accent6, breakLine: true } }, { text: "TS. Lê Văn Vang", options: { bold: true, color: C.background1 } }], 5.2, 5.5, 4, 1.3, { fontSize: 14, objectName: "advisor" });
  s.addNotes("Kính chào thầy cô và các bạn. Đồ án của nhóm em trả lời một câu hỏi: trong một pha tấn công, mỗi cầu thủ đóng góp bao nhiêu. Nhóm dùng một mạng nơ-ron đồ thị để dự đoán pha bóng nào dẫn đến cú sút, rồi dùng giá trị Shapley để chia dự đoán đó cho từng cầu thủ.");
}

// ===================================================================== 2. NỘI DUNG
{
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Mở đầu" }); slideNo += 1;
  s.addText("Nội dung trình bày", { placeholder: "title" });
  const items = [["Bài toán", "Chỉ số hiện có ghi công cho ai, bỏ sót ai; câu hỏi của đồ án"], ["Dữ liệu", "StatsBomb: học ở Euro 2024, thử ở World Cup 2022; từ sự kiện đến đồ thị"],
    ["Mô hình", "Mạng GAT dự đoán pha bóng dẫn đến cú sút; so với xT, VAEP-lite, GCN"], ["Giải thích", "Trò chơi hợp tác và giá trị Shapley chính xác của từng cầu thủ"],
    ["Kết quả", "Sáu tiêu chí đánh giá, xếp hạng World Cup 2022, kiểm chứng tái lập"], ["Kết luận", "Hạn chế, đóng góp, hướng phát triển"]];
  items.forEach(([h_, d], i) => {
    const x = 0.6 + (i % 3) * 4.1, y = 1.85 + Math.floor(i / 3) * 2.45;
    card(s, x, y, 3.85, 2.2);
    badge(s, i + 1, x + 0.25, y + 0.25, 0.62, C.accent2, 20);
    txt(s, h_, x + 1.05, y + 0.25, 2.6, 0.62, { fontSize: 21, bold: true, color: C.text2, valign: "middle", objectName: "agenda-head" });
    txt(s, d, x + 0.25, y + 1.05, 3.35, 1.0, { fontSize: 14, objectName: "agenda-body" });
  });
  s.addNotes("Bài trình bày gồm sáu phần. Em đi từ bài toán, đến dữ liệu, mô hình dự đoán, cách giải thích mô hình bằng giá trị Shapley, kết quả, và kết luận. Ở góc trên mỗi trang có hàng chỉ đường cho biết đang ở phần nào.");
}

// ===================================================================== PHẦN 1: BÀI TOÁN
divider(0, "Bài toán", ["Bóng đá đo đóng góp tấn công bằng gì", "Khoảng trống", "Câu hỏi của đồ án"],
  "Phần một: bài toán. Em sẽ nói bóng đá hiện nay đo đóng góp tấn công bằng gì, các chỉ số đó bỏ sót điều gì, và đồ án đặt câu hỏi nào.");
{
  const s = content(0, "Chỉ số quen thuộc chỉ ghi công hai người chạm bóng cuối",
    `Hai chỉ số phổ biến nhất là xG và xA. xG, bàn thắng kỳ vọng, là xác suất một cú sút thành bàn, ghi cho người sút. xA, kiến tạo kỳ vọng, là xG của cú sút mà đường chuyền tạo ra, ghi cho người chuyền cuối. Hình bên là một pha bóng thật: bàn thắng của ${ex.shooter} trong trận chung kết World Cup 2022. Năm cầu thủ Argentina tham gia, nhưng xG cộng xA chỉ ghi công hai người. Bên phải là kết quả của đồ án: cả năm người đều có phần.`);
  figCard(s, "f01_two_views.png", 0.6, 1.75, 8.6, 4.3);
  infoCard(s, 9.45, 1.75, 3.3, 2.05, "xG và xA là gì", ["xG: xác suất cú sút thành bàn, ghi cho người sút", "xA: xG của cú sút mà đường chuyền tạo ra, ghi cho người chuyền cuối"], { size: 13 });
  infoCard(s, 9.45, 4.0, 3.3, 2.05, "Trong pha bóng này", [`5 cầu thủ ${ex.team} tham gia`, "xG + xA ghi công 2 người", "3 người triển khai bóng: 0 điểm"], { size: 13, fill: C.text2 });
  takeaway(s, "Người triển khai bóng không sút, không chuyền cuối, nên gần như vô hình trước các chỉ số quen thuộc.");
}
{
  const s = content(0, "Các hướng đã có và khoảng trống mà đồ án nhắm tới",
    "Đã có nhiều hướng mở rộng. xGChain và xGBuildup của StatsBomb chia đều xG của pha bóng cho mọi người tham gia, nên không phân biệt ai quan trọng hơn. xT của Karun Singh và VAEP của Decroos định giá từng hành động, nhưng mỗi hành động được xét riêng, không xét cả tập cầu thủ. Gần đây có các mô hình đồ thị như GoalNet. Về phía giải thích mô hình có SHAP và GNNExplainer. Khoảng trống là: chưa có cách chia dự đoán của một mô hình đồ thị cho từng cầu thủ sao cho cộng lại đúng bằng dự đoán. Đó là chỗ đồ án nhắm tới.");
  table(s, [["Hướng", "Ý tưởng", "Hạn chế với câu hỏi chia công"],
    ["xG + xA", "Ghi công người sút và người chuyền cuối", "Bỏ qua toàn bộ khâu triển khai"],
    ["xGChain, xGBuildup (Lawrence, StatsBomb 2018)", "xG của pha bóng cho mọi người tham gia", "Chia đều: mọi người nhận như nhau"],
    ["xT (Singh 2019), VAEP (Decroos và cs., KDD 2019)", "Định giá từng hành động theo vị trí, ngữ cảnh", "Xét từng hành động riêng lẻ, không xét tập cầu thủ"],
    ["GNN trên mạng chuyền bóng (ví dụ GoalNet 2025)", "Mô hình hoá pha bóng như một đồ thị cầu thủ", "Cần thêm bước giải thích để ra điểm từng người"],
    ["GNNExplainer (Ying và cs. 2019), SHAP (Lundberg và Lee 2017)", "Giải thích dự đoán của mô hình", "Trọng số cạnh không cộng thành dự đoán; SHAP chia cho đặc trưng"],
    [{ t: "Đồ án này", b: true }, { t: "Giá trị Shapley chính xác, người chơi là cầu thủ", b: true, align: "left" }, { t: "Cộng đủ thành dự đoán, chấm mọi người tham gia", b: true, align: "left" }]],
  { x: 0.6, y: 1.75, w: 12.15, colW: [4.15, 4.0, 4.0], fontSize: 13, rowH: 0.56, align: ["left", "left", "left"], hl: [6] });
  takeaway(s, "Khoảng trống: chia dự đoán của một mô hình đồ thị cho từng cầu thủ, sao cho các phần cộng lại đúng bằng dự đoán.");
}
{
  const s = content(0, "Câu hỏi nghiên cứu và hướng tiếp cận",
    "Đồ án đặt ba câu hỏi. Một: mạng nơ-ron đồ thị có dự đoán được pha bóng nào dẫn đến cú sút không, và có dùng được ở giải khác không. Hai: chia dự đoán đó cho từng cầu thủ thế nào cho cộng đủ. Ba: cách chia đó có tốt hơn các cách khác không, và đo bằng gì. Hướng tiếp cận: coi mỗi pha bóng là một trò chơi hợp tác giữa các cầu thủ và tính giá trị Shapley chính xác.");
  [["Dự đoán", "GNN có dự đoán được pha bóng dẫn đến cú sút, và có chuyển sang giải khác được không?", "Phần 3"],
    ["Chia công", "Chia dự đoán cho từng cầu thủ thế nào để các phần cộng lại đúng bằng dự đoán?", "Phần 4"],
    ["Đánh giá", "Cách chia đó so với các cách khác ra sao, đo bằng những tiêu chí nào?", "Phần 5"]].forEach(([h_, q, where], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.75, 3.85, 2.7);
    badge(s, "Q" + (i + 1), x + 0.25, 2.0, 0.7, C.accent2, 17);
    txt(s, h_, x + 1.1, 2.0, 2.5, 0.7, { fontSize: 21, bold: true, color: C.text2, valign: "middle", objectName: "q-head" });
    txt(s, q, x + 0.25, 2.9, 3.35, 1.1, { fontSize: 14.5, objectName: "q-body" });
    txt(s, where, x + 0.25, 3.98, 3.35, 0.3, { fontSize: 12, bold: true, color: C.accent1, objectName: "q-where" });
  });
  card(s, 0.6, 4.7, 12.15, 1.3, C.text2);
  txt(s, "Hướng tiếp cận", 0.9, 4.82, 3, 0.35, { fontSize: 13, bold: true, color: C.accent2, charSpacing: 1.5, objectName: "approach-k" });
  txt(s, "Mỗi pha bóng là một trò chơi hợp tác: người chơi là các cầu thủ, giá trị của một nhóm là xác suất mô hình dự đoán khi chỉ còn nhóm đó. Giá trị Shapley chia xác suất ấy cho từng người.", 0.9, 5.15, 11.6, 0.8, { fontSize: 15, color: C.background1, objectName: "approach" });
  takeaway(s, "Mô hình dự đoán trước, giải thích sau: giải thích chỉ có nghĩa khi mô hình dự đoán đủ tốt.");
}
{
  const s = content(0, "Toàn cảnh pipeline: 19 bước, chỉ một bước huấn luyện GNN",
    "Đây là toàn bộ quy trình, gồm mười chín bước chia thành năm chặng. Chặng một: tải và tiền xử lý dữ liệu. Chặng hai: dựng đồ thị và các baseline. Chặng ba: huấn luyện GNN, là bước duy nhất có huấn luyện mạng. Chặng bốn: giải thích, gồm thử nghiệm đầu với GNNExplainer và phần chính là Shapley. Chặng năm: đánh giá, kiểm thử trên World Cup và trang web. Từ bước mười một trở đi chỉ chạy suy luận trên mô hình đã lưu.");
  const stages = [["Dữ liệu", "01–02", ["Tải StatsBomb Open Data", "Chuẩn hoá toạ độ", "Gom pha bóng, gắn nhãn", "Cắt đối xứng, chia theo trận"]],
    ["Đồ thị và baseline", "03–06", ["xT: lưới 12 × 8", "Mạng chuyền bóng, PageRank", "Pha bóng → đồ thị", "VAEP-lite"]],
    ["Mô hình", "07", ["GCN và GAT", "3 seed mỗi loại", "Dừng sớm theo val", "Lưu checkpoint"]],
    ["Giải thích", "08–11", ["GNNExplainer", "Thử kết hợp centrality", "Sang World Cup 2022", "Shapley chính xác"]],
    ["Đánh giá", "12–19", ["So 10 cách chấm", "TreeSHAP, tương tác, seed", "Kiểm thử đầy đủ", "Trang web"]]];
  stages.forEach(([h_, steps, lines], i) => {
    const x = 0.6 + i * 2.46, main = i === 3;
    card(s, x, 1.75, 2.26, 4.25, main ? C.text2 : C.background1);
    badge(s, i + 1, x + 0.2, 1.95, 0.5, C.accent2, 16);
    txt(s, "bước " + steps, x + 0.82, 1.95, 1.3, 0.5, { fontSize: 12, bold: true, color: main ? C.accent2 : C.accent1, valign: "middle", objectName: "stage-steps" });
    txt(s, h_, x + 0.2, 2.6, 1.9, 0.75, { fontSize: 18, bold: true, color: main ? C.background1 : C.text2, objectName: "stage-head" });
    bullets(s, lines, x + 0.2, 3.45, 1.9, 2.4, { size: 13, color: main ? C.accent6 : C.text1, after: 8 });
    if (i < 4) txt(s, "›", x + 2.26, 3.5, 0.2, 0.6, { fontSize: 22, bold: true, color: C.accent4, align: "center", valign: "middle", objectName: "stage-arrow" });
  });
  takeaway(s, "Mỗi bước là một script đọc file của bước trước và ghi file kết quả: chạy lại được từng phần, số liệu truy được nguồn.");
}

// ===================================================================== PHẦN 2: DỮ LIỆU
divider(1, "Dữ liệu", ["Hai giải đấu", "Từ sự kiện đến pha bóng", "Chống rò rỉ nhãn", "Đồ thị và đặc trưng"],
  "Phần hai: dữ liệu. Em trình bày nguồn dữ liệu, cách biến sự kiện thành pha bóng, một lỗi rò rỉ nhãn nhóm đã phát hiện và sửa, và cách dựng đồ thị.");
{
  const s = content(1, "Học ở Euro 2024, thử ở World Cup 2022",
    `Dữ liệu là StatsBomb Open Data, ghi lại từng sự kiện trong trận: chuyền, dẫn bóng, sút, kèm toạ độ và cầu thủ. Mô hình học trên Euro 2024: ${D.euro.matches} trận, chia theo trận thành ${S.split_matches.train} trận học, ${S.split_matches.val} trận chọn tham số, ${S.split_matches.test} trận test. Chia theo trận chứ không theo pha bóng, để các pha bóng cùng trận không nằm ở cả hai phía. Sau đó giữ nguyên trọng số, đem sang World Cup 2022: ${D.wc.matches} trận, không trận nào trùng. Đây là phép thử chính.`);
  table(s, [["", "UEFA Euro 2024 (học)", "FIFA World Cup 2022 (thử)"],
    ["Số trận", int(D.euro.matches), int(D.wc.matches)], ["Sự kiện", int(D.euro.events), int(D.wc.events)], ["Cầu thủ", int(D.euro.players), int(D.wc.players)],
    ["Pha bóng", int(D.euro.possessions), int(D.wc.possessions)], ["Tỉ lệ pha bóng có cú sút", pct(D.euro.shot_rate, 1), pct(D.wc.shot_rate, 1)],
    ["Pha bóng dựng được đồ thị", int(D.euro.graphs), int(D.wc.graphs)], ["Cầu thủ trung bình mỗi đồ thị", vn(D.euro.mean_nodes, 1), vn(D.wc.mean_nodes, 1)]],
  { x: 0.6, y: 1.75, w: 7.4, colW: [3.0, 2.2, 2.2], fontSize: 14, rowH: 0.52 });
  infoCard(s, 8.25, 1.75, 4.5, 2.0, "Giao thức", [`Euro chia theo trận ${S.split_matches.train} / ${S.split_matches.val} / ${S.split_matches.test}`, "Mọi tham số chọn trên val của Euro", "World Cup: giữ nguyên, không tinh chỉnh"], { badge: "1" });
  infoCard(s, 8.25, 3.95, 4.5, 2.0, "Vì sao chia theo trận", ["Các pha bóng cùng trận giống nhau", "Chia theo pha bóng sẽ làm kết quả test đẹp giả tạo"], { badge: "2", fill: C.text2 });
  takeaway(s, "Hai giải không có trận chung: mọi kết quả trên World Cup đều là trên dữ liệu mô hình chưa từng thấy.");
}
{
  const s = content(1, "Từ sự kiện đến pha bóng, và cái mô hình được phép thấy",
    `Một pha bóng là chuỗi hành động liên tục của một đội, từ lúc giành bóng đến lúc mất bóng. Nhãn cần dự đoán: pha bóng có dẫn đến cú sút không. Hình là dòng thời gian của pha bóng ví dụ: ${G.timeline.n_events_seen} hành động, trong đó ${G.timeline.n_passes} đường chuyền, qua bốn cầu thủ. Vạch đỏ là điểm cắt. Mọi thứ sau vạch đỏ, kể cả cú sút của ${ex.short[4]}, mô hình không được thấy. Nếu thấy cú sút thì bài toán thành vô nghĩa.`);
  figCard(s, "g01_timeline.png", 0.6, 1.75, 8.3, 4.3);
  infoCard(s, 9.15, 1.75, 3.6, 1.8, "Pha bóng", ["Chuỗi hành động liên tục của một đội", "Giữ pha bóng có từ 3 sự kiện và 1 đường chuyền"], { size: 12.5 });
  infoCard(s, 9.15, 3.72, 3.6, 2.33, "Nhãn và điểm cắt", ["Nhãn: có cú sút hay không", "Đặc trưng chỉ lấy trước điểm cắt", "Cú sút luôn nằm sau điểm cắt"], { size: 12.5, fill: C.text2 });
  takeaway(s, "Mô hình phải đoán kết cục từ cách triển khai bóng, không được nhìn thấy kết cục.");
}
{
  const L = G.leak;
  const s = content(1, "Một lỗi rò rỉ nhãn đã phát hiện, và cách sửa: cắt đối xứng",
    `Đây là một bài học của đồ án. Ban đầu nhóm chỉ cắt bỏ cú sút. Nhưng pha bóng không có cú sút thường kết thúc bằng một hành động hỏng, ví dụ chuyền hỏng: ${pct(L.frac_fail_y0)} số pha bóng không sút kết thúc như vậy, so với ${pct(L.frac_fail_y1)} ở pha bóng có sút. Vậy chỉ cần hỏi "hành động cuối có hỏng không" là đoán được nhãn, AUC lên tới ${vn(L.auc_old, 2)}. Mô hình sẽ học mẹo này thay vì học bóng đá. Cách sửa gọi là cắt đối xứng: bỏ cả cú sút lẫn mọi hành động hỏng ở cuối, ở cả hai lớp. Sau khi sửa, câu hỏi kia chỉ còn AUC ${vn(L.auc_new, 2)}, tức đoán bừa.`);
  figCard(s, "g08_leak.png", 0.6, 1.75, 7.0, 2.85);
  stat(s, 0.6, 4.75, 3.4, 1.3, pct(L.frac_fail_y0), "pha bóng KHÔNG sút kết thúc bằng hành động hỏng", { size: 26, labelSize: 12 });
  stat(s, 4.2, 4.75, 3.4, 1.3, pct(L.frac_fail_y1), "pha bóng CÓ sút kết thúc bằng hành động hỏng", { size: 26, labelSize: 12 });
  infoCard(s, 7.85, 1.75, 4.9, 2.05, "Vấn đề", ["Chỉ cắt trước cú sút thì cách pha bóng kết thúc đã tiết lộ nhãn", "Mô hình đạt điểm cao nhờ mẹo, không phải nhờ hiểu pha bóng"], { badge: "!", size: 13.5 });
  infoCard(s, 7.85, 3.95, 4.9, 2.1, "Cắt đối xứng", ["Bỏ cú sút VÀ mọi hành động hỏng ở cuối", "Áp dụng cho cả hai lớp", "Mọi pha bóng đều kết thúc bằng một hành động thành công"], { badge: "✓", fill: C.text2, size: 13 });
  takeaway(s, `Sau khi sửa, mẹo "hành động cuối có hỏng không" chỉ còn AUC ${vn(L.auc_new, 2)}: mọi kết quả về sau đều tính trên dữ liệu đã sửa.`);
}
{
  const s = content(1, "Pha bóng thành đồ thị: cầu thủ là đỉnh, đường chuyền là cạnh",
    `Mỗi pha bóng sau khi cắt được dựng thành một đồ thị. Đỉnh là các cầu thủ tham gia, đặt ở vị trí trung bình của họ. Cạnh có hướng là đường chuyền từ người chuyền đến người nhận; nhiều đường chuyền giữa cùng hai người được gộp lại. Trung bình mỗi đồ thị World Cup có ${vn(T.mean_players_per_graph, 1)} cầu thủ, nhiều nhất ${T.max_players_per_graph}. Mũi tên vàng là cú sút, chỉ vẽ để minh hoạ, không có trong đồ thị.`);
  figCard(s, "f02_graph.png", 0.6, 1.75, 7.6, 4.3);
  infoCard(s, 8.45, 1.75, 4.3, 1.3, "Đỉnh", ["Cầu thủ chạm bóng hoặc nhận đường chuyền"], { badge: "●", size: 13.5 });
  infoCard(s, 8.45, 3.2, 4.3, 1.3, "Cạnh có hướng", ["Đường chuyền; gộp các đường chuyền lặp lại"], { badge: "→", size: 13.5 });
  stat(s, 8.45, 4.65, 2.05, 1.4, vn(T.mean_players_per_graph, 1), "cầu thủ mỗi đồ thị", { size: 30 });
  stat(s, 10.7, 4.65, 2.05, 1.4, int(T.n_graphs), "đồ thị World Cup", { size: 30 });
  takeaway(s, "Đầu vào của mô hình là cả tập cầu thủ của pha bóng: đây là lý do chọn mạng nơ-ron đồ thị.");
}
{
  const s = content(1, `Đặc trưng: ${nf.node.length} cho đỉnh, ${nf.edge.length} cho cạnh, ${nf.graph.length} cho bối cảnh`,
    `Mỗi đỉnh có ${nf.node.length} đặc trưng mô tả cầu thủ làm gì trong pha bóng: vị trí, số lần chạm bóng, số đường chuyền, tuyến thi đấu. Mỗi cạnh có ${nf.edge.length} đặc trưng mô tả đường chuyền: số lượng, độ dài, hướng. Thêm ${nf.graph.length} đặc trưng bối cảnh của cả pha bóng: bắt đầu ở đâu, kéo dài bao lâu, mở đầu kiểu gì. Tất cả được chuẩn hoá theo thống kê của tập train Euro, và thống kê đó được lưu cùng mô hình để dùng lại ở World Cup.`);
  infoCard(s, 0.6, 1.75, 3.9, 4.3, `Đỉnh · ${nf.node.length} đặc trưng`, ["Vị trí: trung bình, xa nhất, đầu, cuối", "Số lần chạm, chuyền, nhận, dẫn bóng", "Quãng đường tiến lên phía trước", "Tỉ lệ bị áp sát, tỉ lệ chuyền chính xác", "Thứ tự xuất hiện trong pha bóng", "Tuyến: thủ môn, hậu vệ, tiền vệ, tiền đạo", "Khoảng cách tới khung thành"], { badge: "●", size: 14, after: 7 });
  infoCard(s, 4.72, 1.75, 3.9, 4.3, `Cạnh · ${nf.edge.length} đặc trưng`, ["Tỉ trọng số đường chuyền", "Tỉ lệ chuyền thành công", "Độ dài trung bình", "Độ tiến lên phía trước", "Điểm xuất phát và điểm đến", "Tỉ lệ chuyền khi bị áp sát"], { badge: "→", size: 14, after: 7 });
  infoCard(s, 8.85, 1.75, 3.9, 4.3, `Bối cảnh · ${nf.graph.length} đặc trưng`, ["Vị trí bắt đầu pha bóng", "Số sự kiện, thời lượng", "Kiểu mở đầu: bóng sống, phạt góc, phản công… (9 loại)", "Số đường chuyền, số cầu thủ", "Tỉ lệ chuyền chính xác cả pha", "Hiệp đấu"], { badge: "≡", size: 14, after: 7, fill: C.text2 });
  takeaway(s, "Chuẩn hoá z-score theo tập train Euro; thống kê lưu trong checkpoint và dùng nguyên cho World Cup.");
}

// ===================================================================== PHẦN 3: MÔ HÌNH
divider(2, "Mô hình dự đoán", ["Kiến trúc GAT", "Huấn luyện", "Baseline", "Kết quả ở Euro và World Cup"],
  "Phần ba: mô hình dự đoán. Kiến trúc, cách huấn luyện, các mô hình so sánh, và kết quả ở Euro rồi ở World Cup.");
{
  const hp = G.train.hparams;
  const s = content(2, "Kiến trúc: ba tầng GATv2, gộp đồ thị, rồi một MLP ra xác suất",
    `Mô hình là GAT, mạng chú ý đồ thị, bản GATv2 của Brody và cộng sự. Ba tầng GATv2, mỗi tầng ${hp.heads} đầu chú ý, ${hp.hidden} chiều, có dùng đặc trưng cạnh. Qua mỗi tầng, mỗi cầu thủ nhận thông tin từ những người chuyền bóng cho mình, và cơ chế chú ý quyết định nghe ai nhiều hơn. Sau ba tầng, gộp cả đồ thị bằng trung bình và cực đại, nối thêm ${hp.u_dim} đặc trưng bối cảnh, đưa qua một MLP và hàm sigmoid để ra xác suất ŷ. Mô hình rất nhỏ, chỉ ${int(G.train.n_params)} tham số.`);
  const blocks = [["Đồ thị pha bóng", `đỉnh: ${hp.in_dim} đặc trưng\ncạnh: ${hp.edge_dim}\nbối cảnh: ${hp.u_dim}`, false], [`${hp.layers} × GATv2`, `${hp.heads} đầu chú ý, ${hp.hidden} chiều\nBatchNorm, ReLU\ndropout ${vn(hp.dropout, 1)}`, true],
    ["Gộp đồ thị", `trung bình ‖ cực đại\n→ ${2 * hp.hidden} chiều`, false], ["Nối bối cảnh", `+ ${hp.u_dim} đặc trưng u\n→ ${2 * hp.hidden + hp.u_dim} chiều`, false], ["MLP + sigmoid", `${2 * hp.hidden + hp.u_dim} → ${hp.hidden} → 1\nŷ ∈ [0, 1]`, true]];
  blocks.forEach(([h_, d, dark], i) => {
    const x = 0.6 + i * 2.46;
    card(s, x, 1.85, 2.2, 2.0, dark ? C.text2 : C.background1);
    txt(s, h_, x + 0.18, 2.0, 1.84, 0.6, { fontSize: 16.5, bold: true, color: dark ? C.background1 : C.text2, valign: "middle", objectName: "arch-head" });
    txt(s, d, x + 0.18, 2.62, 1.9, 1.15, { fontSize: 13.5, color: dark ? C.accent6 : C.text1, objectName: "arch-body" });
    if (i < 4) txt(s, "→", x + 2.2, 2.55, 0.26, 0.6, { fontSize: 20, bold: true, color: C.accent2, align: "center", valign: "middle", objectName: "arch-arrow" });
  });
  infoCard(s, 0.6, 4.1, 5.95, 1.95, "Vì sao GAT", ["Cơ chế chú ý: mỗi cầu thủ cân nhắc nghe ai nhiều hơn", "Dùng được đặc trưng của đường chuyền (GCN thì không)", "GATv2 sửa hạn chế chú ý tĩnh của GAT gốc"], { size: 13.5 });
  stat(s, 6.8, 4.1, 2.85, 1.95, int(G.train.n_params), "tham số của GAT", { size: 32 });
  stat(s, 9.9, 4.1, 2.85, 1.95, int(G.train.gcn_params), "tham số của GCN (baseline)", { size: 32 });
  takeaway(s, "Giao diện mô hình nhận cả đồ thị: thêm hay bớt một cầu thủ là đổi đầu vào, đúng điều giá trị Shapley cần.");
}
{
  const c = G.train.cfg, b = G.train.best;
  const s = content(2, "Huấn luyện: dừng sớm theo tập val, lặp lại với ba seed",
    `Huấn luyện bằng Adam, tốc độ học ${String(c.lr).replace(".", ",")}, tối đa ${c.epochs} vòng, dừng sớm nếu AUC-PR trên val không tăng sau ${c.patience} vòng. Vì chỉ khoảng 16 phần trăm pha bóng có cú sút, hàm mất mát nhân trọng số ${vn(G.train.pos_weight, 2)} cho lớp dương. Hệ quả là xác suất đầu ra bị đẩy cao lên; em sẽ nói lại điều này ở phần hạn chế. Mỗi kiến trúc huấn luyện ba lần với ba seed khác nhau để biết kết quả có phụ thuộc may rủi không. Ngưỡng phân loại chọn theo F1 cao nhất trên val, không nhìn test.`);
  figCard(s, "g02_training.png", 0.6, 1.75, 7.0, 4.3);
  table(s, [["Thiết lập", "Giá trị"], ["Tối ưu", `Adam, lr ${String(c.lr).replace(".", ",")}, weight decay ${String(c.weight_decay).replace(".", ",")}`], ["Số vòng tối đa / kiên nhẫn", `${c.epochs} / ${c.patience}`], ["Kích thước lô", String(c.batch_size)],
    ["Trọng số lớp dương", vn(G.train.pos_weight, 2)], ["Tiêu chí dừng sớm", "AUC-PR trên val"], ["Ngưỡng phân loại", "F1 cao nhất trên val"],
    ["Seed 42 / 43 / 44", `giữ epoch ${b[42].epoch} / ${b[43].epoch} / ${b[44].epoch}`]], { x: 7.85, y: 1.75, w: 4.9, colW: [2.3, 2.6], fontSize: 13, rowH: 0.52, align: ["left", "left"] });
  takeaway(s, "Mọi lựa chọn (dừng ở đâu, ngưỡng bao nhiêu) đều làm trên val của Euro; test Euro và World Cup không được dùng để chọn gì.");
}
{
  const s = content(2, "Ba mô hình để so sánh: xT, VAEP-lite và GCN",
    "Để biết GAT tốt đến đâu cần mô hình so sánh. xT, Expected Threat, chia sân thành lưới 12 nhân 8 ô; mỗi ô có một giá trị là xác suất có bàn nếu đang giữ bóng ở đó. Hình bên là lưới xT học trên train Euro: càng gần khung thành càng đậm. VAEP-lite là bản rút gọn của VAEP: một mô hình cây dự đoán đội có sút trong mười hành động tới hay không, từ đặc trưng của ba hành động gần nhất. GCN là mạng đồ thị đơn giản hơn GAT, không dùng đặc trưng cạnh.");
  figCard(s, "g05_xt.png", 0.6, 1.75, 5.6, 4.3);
  infoCard(s, 6.45, 1.75, 6.3, 1.32, "xT · Expected Threat (Singh 2019)", ["Lưới 12 × 8 ô; giá trị ô = xác suất có bàn khi giữ bóng ở đó"], { badge: "1", size: 13 });
  infoCard(s, 6.45, 3.24, 6.3, 1.32, "VAEP-lite (theo Decroos và cs. 2019)", ["Mô hình cây: P(đội có cú sút trong 10 hành động tới), từ 3 hành động gần nhất"], { badge: "2", size: 13 });
  infoCard(s, 6.45, 4.73, 6.3, 1.32, "GCN", ["Mạng đồ thị không có chú ý, không dùng đặc trưng cạnh"], { badge: "3", size: 13 });
  takeaway(s, "xT và VAEP-lite nhìn từng vị trí, từng hành động. GCN và GAT nhìn cả pha bóng như một đồ thị cầu thủ.");
}
{
  const B = Object.fromEntries(G.euro_bench.map((r) => [r.model, r]));
  const row = (m, hl) => [{ t: m, b: hl }, vn(B[m].auc_roc_mean) + (B[m].auc_roc_std ? ` ± ${vn(B[m].auc_roc_std)}` : ""), vn(B[m].auc_pr_mean) + (B[m].auc_pr_std ? ` ± ${vn(B[m].auc_pr_std)}` : ""), vn(B[m].precision), vn(B[m].recall), vn(B[m].f1)];
  const A = G.ablation;
  const s = content(2, "Trên phần test của Euro: GAT hơn GCN và xT, kém VAEP-lite",
    `Kết quả trên ${B.GAT.n} pha bóng test của Euro. GAT đạt AUC-ROC ${vn(B.GAT.auc_roc_mean)}, AUC-PR ${vn(B.GAT.auc_pr_mean)}, trung bình ba seed. Nó hơn GCN ở cả hai độ đo, và hơn xT rõ ở AUC-PR. Nhưng VAEP-lite cao hơn hẳn: ${vn(B["VAEP-lite"].auc_roc_mean)}. Nhóm không giấu điều này. Lý do: VAEP-lite thấy toạ độ chính xác của từng hành động gần nhất, còn GAT thấy bản tóm tắt theo cầu thủ. Bảng dưới là thử bỏ bớt thành phần của GAT: bỏ đặc trưng cạnh hay bỏ bối cảnh đều không làm kém đi, tức phần lớn thông tin nằm ở đặc trưng đỉnh và cấu trúc.`);
  table(s, [["Mô hình", "AUC-ROC", "AUC-PR", "Precision", "Recall", "F1"], row("VAEP-lite"), row("GAT", true), row("xT"), row("GCN")], { x: 0.6, y: 1.75, w: 12.15, colW: [2.65, 2.4, 2.4, 1.55, 1.55, 1.6], fontSize: 15, rowH: 0.55, hl: [2] });
  head(s, "Bỏ bớt thành phần của GAT (seed 42)", 0.6, 4.72, 7);
  table(s, [["Biến thể", "AUC-ROC", "AUC-PR"], ...A.map((r) => [r.model_variant.replace(" (u=None)", "").replace(" (edge_attr=0)", ""), vn(r.auc_roc_test), vn(r.auc_pr_test)])], { x: 0.6, y: 5.12, w: 7.4, colW: [3.8, 1.8, 1.8], fontSize: 12.5, rowH: 0.27 });
  infoCard(s, 8.25, 4.72, 4.5, 1.5, "Đọc bảng", ["± là độ lệch chuẩn qua 3 seed", "Ngưỡng của mỗi mô hình chọn trên val"], { size: 12.5 });
}
{
  const s = content(2, `Sang World Cup 2022: GAT đạt AUC-ROC ${vn(gat.auc_roc)}, không kém Euro`,
    `Giữ nguyên mô hình, chạy trên ${int(T.n_graphs)} pha bóng của World Cup. GAT đạt AUC-ROC ${vn(gat.auc_roc)}, khoảng tin cậy 95% từ ${vn(gat.roc_lo)} đến ${vn(gat.roc_hi)}. Để công bằng, xT và VAEP-lite cũng chỉ học ở Euro rồi mới áp sang. Thứ tự giữ nguyên như ở Euro: VAEP-lite cao nhất, ${vn(vaep.auc_roc)}, rồi GAT, xT, GCN. Vạch đen là khoảng tin cậy; nhóm lấy mẫu lại theo trận, 2000 lần, vì các pha bóng cùng trận không độc lập với nhau.`);
  figCard(s, "f03_auc.png", 0.6, 1.75, 8.6, 4.3);
  stat(s, 9.45, 1.75, 3.3, 1.35, `${vn(F.transfer.euro_roc)} → ${vn(F.transfer.wc_roc)}`, "AUC-ROC của GAT: test Euro sang World Cup (3 seed)", { size: 23, labelSize: 12 });
  stat(s, 9.45, 3.22, 3.3, 1.35, `${vn(gat.roc_lo)} – ${vn(gat.roc_hi)}`, "khoảng tin cậy 95%, lấy mẫu lại theo trận", { size: 23, labelSize: 12 });
  stat(s, 9.45, 4.7, 3.3, 1.35, `${F.checks.passed}/${F.checks.n}`, "phép chạy lại từ checkpoint khớp số đã lưu", { size: 23, labelSize: 12 });
  takeaway(s, `GAT ${vn(gat.auc_roc)}, VAEP-lite ${vn(vaep.auc_roc)}: GAT được chọn để giải thích vì đầu vào của nó là tập cầu thủ, không phải vì dự đoán giỏi nhất.`);
}
{
  const s = content(2, "Nhìn kỹ hơn: ROC, precision–recall và ma trận nhầm lẫn",
    `Bên trái là đường ROC và đường precision–recall của bốn mô hình trên World Cup. GAT, màu xanh đậm, nằm giữa VAEP-lite và hai mô hình còn lại. Bên phải là ma trận nhầm lẫn của GAT tại ngưỡng ${vn(gat.threshold, 2)} chọn từ Euro. Trong ${int(gm.n_pos)} pha bóng thật sự có cú sút, mô hình bắt được ${int(gm.tp)}, bỏ sót ${int(gm.fn)}. Trong số pha bóng mô hình báo có sút, ${pct(gat.precision)} là đúng. Ngưỡng này thiên về chắc chắn hơn là bắt hết.`);
  figCard(s, "g03_roc_pr.png", 0.6, 1.75, 7.9, 4.3);
  head(s, `Ma trận nhầm lẫn của GAT · ngưỡng ${vn(gat.threshold, 2)}`, 8.75, 1.75, 4.0, { fontSize: 14 });
  table(s, [["", "Báo có sút", "Báo không"], ["Thật có sút", { t: int(gm.tp), b: true }, int(gm.fn)], ["Thật không", int(gm.fp), { t: int(gm.tn), b: true }]], { x: 8.75, y: 2.2, w: 4.0, colW: [1.5, 1.25, 1.25], fontSize: 14, rowH: 0.52 });
  stat(s, 8.75, 4.0, 1.9, 1.3, pct(gat.precision), "precision", { size: 28 });
  stat(s, 10.85, 4.0, 1.9, 1.3, pct(gat.recall), "recall", { size: 28 });
  txt(s, "Ngưỡng chọn trên val Euro, không chỉnh lại trên World Cup.", 8.75, 5.42, 4.0, 0.6, { fontSize: 12, color: C.accent4, objectName: "caption" });
  takeaway(s, `Trong ${int(gm.n_pos)} pha bóng có cú sút, GAT bắt được ${int(gm.tp)}; cứ 10 lần báo có sút thì khoảng 6 lần đúng.`);
}
{
  const a = G.auc_by_n;
  const s = content(2, "Mô hình mạnh, yếu ở đâu và xác suất của nó đáng tin tới mức nào",
    `Hai điều cần biết về mô hình trước khi giải thích nó. Một: pha bóng càng nhiều người tham gia càng khó dự đoán. Với pha bóng hai người AUC là ${vn(a["2"], 2)}, với pha bóng chín đến mười một người chỉ còn ${vn(a["9–11"], 2)}. Hai: xác suất của mô hình chưa được hiệu chỉnh. Hình phải: đường xanh nằm dưới đường chéo, tức mô hình nói cao hơn thực tế. Mô hình nói trung bình ${vn(gm.mean_pred, 2)}, trong khi chỉ ${pct(gm.pos_rate, 1)} pha bóng có sút. Nguyên nhân là trọng số lớp dương khi huấn luyện. Thứ hạng vẫn đúng, nhưng con số không nên đọc như xác suất thật.`);
  figCard(s, "g09_auc_by_n.png", 0.6, 1.75, 6.3, 4.3);
  figCard(s, "f13_calibration.png", 7.1, 1.75, 3.6, 4.3);
  stat(s, 10.9, 1.75, 1.85, 1.35, vn(gm.mean_pred, 2), "mô hình nói trung bình", { size: 26, labelSize: 11.5 });
  stat(s, 10.9, 3.22, 1.85, 1.35, pct(gm.pos_rate, 1), "thực tế có cú sút", { size: 26, labelSize: 11.5 });
  stat(s, 10.9, 4.7, 1.85, 1.35, vn(gm.ece, 2), "sai số hiệu chỉnh ECE", { size: 26, labelSize: 11.5 });
  takeaway(s, "Thứ hạng của mô hình tốt, nhưng ŷ cao hơn tần suất thật: giá trị Shapley về sau mang thang đo của ŷ.");
}

// ===================================================================== PHẦN 4: GIẢI THÍCH
divider(3, "Giải thích bằng Shapley", ["Thử nghiệm đầu", "Trò chơi hợp tác", "Tính chính xác", "Ví dụ thật"],
  "Phần bốn là đóng góp chính: giải thích mô hình. Em nói ngắn về thử nghiệm đầu không thành, rồi đến giá trị Shapley.");
{
  const s = content(3, "Thử nghiệm đầu với GNNExplainer, và vì sao đổi hướng",
    `Hướng ban đầu là Hybrid Centrality: kết hợp PageRank trên mạng chuyền bóng với điểm từ GNNExplainer, theo trọng số alpha. GNNExplainer là thuật toán học một mặt nạ trên các cạnh để biết đường chuyền nào quan trọng với dự đoán. Nhóm dò alpha trên tập val, và kết quả tốt nhất là alpha bằng không: PageRank không bổ sung được gì. Thêm nữa, trọng số của GNNExplainer được chuẩn hoá tổng bằng một, không có đơn vị, không cộng thành dự đoán, và phải tự đặt quy tắc quy từ cạnh về cầu thủ. Vì vậy nhóm chuyển sang giá trị Shapley. GNNExplainer được giữ làm phương pháp so sánh.`);
  figCard(s, "g07_alpha.png", 0.6, 1.75, 6.5, 4.3);
  infoCard(s, 7.35, 1.75, 5.4, 1.95, "Ý tưởng ban đầu", ["Điểm = α · PageRank + (1 − α) · điểm GNNExplainer", "Dò α trên val theo Spearman với xG + xA"], { badge: "1", size: 13.5 });
  infoCard(s, 7.35, 3.9, 5.4, 2.15, "Hai lý do đổi hướng", [`α tốt nhất = 0: PageRank không bổ sung thông tin (ρ từ ${vn(G.alpha.rho_alpha0)} tụt xuống ${vn(G.alpha.rho_alpha1)} khi α = 1)`, "Trọng số cạnh không có đơn vị và không cộng thành dự đoán"], { badge: "2", size: 13.5, fill: C.text2 });
  takeaway(s, "Cần một cách chia có đơn vị rõ ràng và cộng đủ thành dự đoán: đó là giá trị Shapley.");
}
{
  const s = content(3, "Mỗi pha bóng là một trò chơi hợp tác giữa các cầu thủ",
    `Giá trị Shapley đến từ lý thuyết trò chơi, do Lloyd Shapley đề xuất năm 1953, để chia phần thưởng công bằng cho những người cùng hợp tác. Áp vào đây: người chơi là các cầu thủ của pha bóng. Giá trị của một nhóm S, ký hiệu v của S, là xác suất mô hình dự đoán khi chỉ còn nhóm S. "Chỉ còn nhóm S" nghĩa là những người ngoài nhóm được thay bằng một cầu thủ trung bình của tập huấn luyện. Phần thưởng cần chia là dự đoán khi đủ người trừ đi dự đoán khi chưa có ai. Khác với thư viện SHAP thường dùng, người chơi ở đây là cầu thủ, không phải đặc trưng.`);
  [["Người chơi", "n cầu thủ của pha bóng", `n từ 2 đến ${T.max_players_per_graph}`], ["Giá trị của nhóm S", "v(S) = xác suất GAT dự đoán khi chỉ còn nhóm S", "người vắng mặt → cầu thủ trung bình"], ["Phần cần chia", "v(N) − v(∅) = ŷ − v(∅)", "dự đoán đủ người trừ dự đoán chưa có ai"]].forEach(([h_, d, sub], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.75, 3.85, 1.9);
    badge(s, i + 1, x + 0.22, 1.95, 0.5, C.accent2, 16);
    txt(s, h_, x + 0.88, 1.95, 2.8, 0.5, { fontSize: 17, bold: true, color: C.text2, valign: "middle", objectName: "game-head" });
    txt(s, d, x + 0.25, 2.58, 3.4, 0.5, { fontSize: 14, bold: true, objectName: "game-def" });
    txt(s, sub, x + 0.25, 3.12, 3.4, 0.4, { fontSize: 12.5, color: C.accent4, objectName: "game-sub" });
  });
  card(s, 0.6, 3.9, 12.15, 1.15, C.text2);
  txt(s, "φᵢ  =  Σ  |S|! · (n − |S| − 1)! / n!  ·  ( v(S ∪ {i}) − v(S) )        tổng trên mọi nhóm S không chứa i", 0.9, 3.9, 11.6, 1.15, { fontSize: 18, color: C.background1, valign: "middle", italic: true, objectName: "formula" });
  infoCard(s, 0.6, 5.22, 5.95, 0.9, "Tính hiệu quả:  Σ φᵢ = ŷ − v(∅)", [], { titleSize: 15 });
  infoCard(s, 6.8, 5.22, 5.95, 0.9, "Người chơi là cầu thủ, không phải đặc trưng", [], { titleSize: 15 });
  takeaway(s, "φᵢ là mức tăng trung bình mà cầu thủ i mang lại khi gia nhập, tính trên mọi nhóm đồng đội có thể có.", 6.26);
}
{
  const o = F.orders;
  const s = content(3, "Trực giác: phần của một cầu thủ phụ thuộc ai đã có mặt trước",
    `Công thức trông phức tạp nhưng ý tưởng đơn giản. Thêm lần lượt từng người vào pha bóng và xem dự đoán tăng bao nhiêu. Vấn đề là kết quả phụ thuộc thứ tự. Bên trái, ${ex.short[4]} vào sau cùng, khi bốn đồng đội đã có mặt: dự đoán chỉ tăng ${vn(o.last, 2)}. Bên phải, anh vào đầu tiên: tăng ${vn(o.first, 2)}. Cùng một cầu thủ, hai con số rất khác. Giá trị Shapley lấy trung bình trên mọi thứ tự có thể, ở đây là ${o.n_orders} thứ tự, ra ${vn(o.phi, 3)}.`);
  figCard(s, "f05_orders.png", 0.6, 1.75, 8.9, 4.3);
  stat(s, 9.75, 1.75, 3.0, 1.35, `${sg(o.last, 2)} hay ${sg(o.first, 2)}`, `cùng là ${ex.short[4]}, hai thứ tự`, { size: 22 });
  stat(s, 9.75, 3.22, 3.0, 1.35, String(o.n_orders), "thứ tự có thể của 5 cầu thủ", { size: 30 });
  stat(s, 9.75, 4.7, 3.0, 1.35, sg(o.phi, 3), "giá trị Shapley: trung bình mọi thứ tự", { size: 30, fill: C.text2 });
  takeaway(s, "Lấy trung bình trên mọi thứ tự thì không còn phụ thuộc việc ai được xét trước, ai sau.");
}
{
  const V = Object.fromEntries(G.variants.map((r) => [r.column, r]));
  const s = content(3, "Tính chính xác được vì mỗi pha bóng nhiều nhất 11 người",
    `Thông thường giá trị Shapley phải ước lượng bằng lấy mẫu, vì số nhóm con tăng theo hai mũ n. Ở đây mỗi pha bóng nhiều nhất ${T.max_players_per_graph} cầu thủ, nên số nhóm con nhiều nhất là 2048. Nhóm duyệt hết, không lấy mẫu. Hình trái cho thấy phần lớn pha bóng chỉ có hai đến sáu người. Tổng cộng mô hình chạy trên ${int(F.n_coalitions)} nhóm con cho ${int(T.n_graphs)} pha bóng. Còn một lựa chọn nữa: cầu thủ vắng mặt thì thay bằng gì. Nhóm thử hai cách, xoá hẳn hoặc thay bằng cầu thủ trung bình, mỗi cách hai đường cơ sở, và chọn trên val của Euro. Cách thay bằng trung bình thắng, vì xoá hẳn tạo ra đồ thị mà mô hình chưa từng gặp.`);
  figCard(s, "g06_nplayers.png", 0.6, 1.75, 6.3, 4.3);
  stat(s, 7.15, 1.75, 2.7, 1.3, int(F.n_coalitions), "nhóm con được duyệt", { size: 25, labelSize: 12 });
  stat(s, 10.05, 1.75, 2.7, 1.3, "0", "lần lấy mẫu xấp xỉ", { size: 25, labelSize: 12 });
  head(s, "Chọn cách định nghĩa \"vắng mặt\" trên val Euro", 7.15, 3.22, 5.6, { fontSize: 14 });
  table(s, [["Cách thay cầu thủ vắng mặt", "ρ trên val"], ["Xoá hẳn khỏi đồ thị", vn(V.shap_remove.rho_val_mean)], ["Xoá hẳn, đường cơ sở tỉ lệ nền", vn(V.shap_remove_prior.rho_val_mean)],
    [{ t: "Thay bằng cầu thủ trung bình", b: true }, { t: vn(V.shap_mean.rho_val_mean), b: true }], ["Thay bằng trung bình, đường cơ sở tỉ lệ nền", vn(V.shap_mean_prior.rho_val_mean)]],
  { x: 7.15, y: 3.62, w: 5.6, colW: [4.2, 1.4], fontSize: 13, rowH: 0.48, hl: [3] });
  takeaway(s, "Không lấy mẫu nên không có sai số ước lượng: hai lần chạy cho đúng cùng một kết quả.");
}
{
  const s = content(3, `Ví dụ thật: dự đoán ${vn(ex.yhat, 3)} được chia cho 5 cầu thủ`,
    `Áp dụng cho pha bóng ví dụ. Mô hình cho xác suất ${vn(ex.yhat, 3)}. Khi chưa có ai, tức cả năm người đều là cầu thủ trung bình, mô hình cho ${vn(ex.v0, 3)}. Phần chênh lệch được chia: ${ex.short[4]} ${sg(phi[ex.short[4]])}, ${ex.short[1]} ${sg(phi[ex.short[1]])}, ${ex.short[3]} ${sg(phi[ex.short[3]])}, ${ex.short[0]} ${sg(phi[ex.short[0]])}, và ${ex.short[2]} gần như bằng không trong pha này. Cộng lại ra đúng ${vn(ex.yhat, 3)}. Đáng chú ý: mô hình không thấy cú sút, nhưng vẫn cho người sau đó ghi bàn điểm cao nhất, nhờ vị trí nhận bóng sát vòng cấm.`);
  figCard(s, "f06_pitch_phi.png", 0.6, 1.75, 6.3, 4.3);
  figCard(s, "f06_waterfall.png", 7.1, 1.75, 5.65, 4.3);
  takeaway(s, `${vn(ex.v0, 3)} + ${vn(ex.sum_phi, 3)} = ${vn(ex.yhat, 3)}: các phần cộng lại đúng bằng dự đoán của mô hình.`);
}
{
  const I = G.interaction;
  const s = content(3, "Thêm một tầng: hai cầu thủ bổ trợ hay thay thế nhau",
    `Từ cùng bảng giá trị, nhóm tính được chỉ số tương tác Shapley cho từng cặp cầu thủ. Số dương nghĩa là có cả hai thì xác suất tăng nhiều hơn tổng của từng người, tức bổ trợ nhau. Số âm nghĩa là hai người thay thế được cho nhau. Trong pha bóng ví dụ, cặp ${ex.short[1]} và ${ex.short[4]}, người kiến tạo và người sút, có tương tác ${sg(I.shooter_assister, 2)}. Đây là quy luật chung: trên ${int(I.n_key)} cặp kiến tạo và sút của World Cup, tương tác trung bình là ${sg(I.key_mean, 2)}, âm ở ${pct(I.key_share_neg)} trường hợp. Với mô hình, chỉ cần một trong hai người ở vị trí nguy hiểm là xác suất đã cao.`);
  figCard(s, "g04_interaction.png", 0.6, 1.75, 5.9, 4.3);
  infoCard(s, 6.75, 1.75, 6.0, 1.55, "Đọc ma trận", ["Xanh: bổ trợ nhau · Đỏ: thay thế nhau", "Tính chính xác từ cùng bảng v(S), không chạy thêm mô hình"], { size: 13.5 });
  stat(s, 6.75, 3.45, 2.9, 1.25, sg(I.key_mean, 2), `tương tác trung bình của ${int(I.n_key)} cặp (kiến tạo, sút)`, { size: 28, labelSize: 12 });
  stat(s, 9.85, 3.45, 2.9, 1.25, pct(I.key_share_neg), "số cặp đó có tương tác âm", { size: 28, labelSize: 12 });
  stat(s, 6.75, 4.85, 6.0, 1.2, pct(I.mean_abs / I.mean_abs_phi), "độ lớn tương tác so với giá trị Shapley của một người: trò chơi không cộng tính", { size: 26, labelSize: 12 });
  takeaway(s, "Trọng số cạnh của GNNExplainer và SHAP theo đặc trưng không cho được đại lượng này ở mức cặp cầu thủ.");
}

// ===================================================================== PHẦN 5: KẾT QUẢ
divider(4, "Kết quả trên World Cup 2022", ["Bộ tiêu chí", "Sáu kết quả", "Xếp hạng cả giải", "Kiểm chứng"],
  "Phần năm: kết quả. Mọi con số trong phần này là trên World Cup 2022, giải mô hình chưa từng thấy.");
{
  const s = content(4, "Không có đáp án đúng, nên đánh giá bằng nhiều tiêu chí",
    "Khó khăn lớn nhất: không ai biết đáp án đúng cho việc chia công. Nếu chỉ so với xG cộng xA thì cách nào dồn công cho người chạm bóng cuối cũng thắng, vì xG cộng xA chỉ ghi nhận hai người đó. Vì vậy nhóm đặt mọi cách chấm lên cùng một bộ tiêu chí, mỗi tiêu chí đo một điều khác nhau. Có mười cách chấm được so: Shapley, hai cách đơn giản hơn trên cùng mô hình là bỏ-một-người và một mình, GNNExplainer, TreeSHAP trên VAEP-lite, và các chỉ số truyền thống.");
  [["Cộng đủ", "Tổng điểm có bằng dự đoán không"], ["Độ phủ", "Có ai tham gia mà bị 0 điểm không"], ["Người kết thúc", "Tương quan với xG + xA"],
    ["Người triển khai", "Tương quan với xGBuildup ở nhóm xG + xA = 0"], ["Độ ổn định", "Điểm có lặp lại giữa các trận không"], ["Trung thành với mô hình", "Bỏ người điểm cao nhất, dự đoán giảm bao nhiêu"]].forEach(([h_, d], i) => {
    const x = 0.6 + (i % 3) * 4.1, y = 1.75 + Math.floor(i / 3) * 1.55;
    card(s, x, y, 3.85, 1.35);
    badge(s, i + 1, x + 0.22, y + 0.2, 0.5, C.accent2, 16);
    txt(s, h_, x + 0.88, y + 0.2, 2.8, 0.5, { fontSize: 16.5, bold: true, color: C.text2, valign: "middle", objectName: "crit-head" });
    txt(s, d, x + 0.25, y + 0.8, 3.4, 0.45, { fontSize: 13, objectName: "crit-body" });
  });
  card(s, 0.6, 4.9, 12.15, 1.15, C.text2);
  txt(s, "10 cách chấm được so sánh", 0.9, 5.0, 4, 0.35, { fontSize: 13, bold: true, color: C.accent2, charSpacing: 1.5, objectName: "methods-k" });
  txt(s, "Shapley · Bỏ-một-người · Một mình · GNNExplainer · TreeSHAP trên VAEP-lite (2 biến thể) · VAEP-lite gốc · xT · xGChain · PageRank", 0.9, 5.35, 11.6, 0.6, { fontSize: 14.5, color: C.background1, objectName: "methods" });
  takeaway(s, "Một cách chấm tốt phải vừa cộng đủ, vừa không bỏ sót ai, vừa ổn định: không tiêu chí đơn lẻ nào đủ.");
}
{
  const s = content(4, "Kết quả 1 · Chỉ Shapley có tổng điểm đúng bằng dự đoán",
    `Tiêu chí một: cộng đủ. Với Shapley, tổng điểm các cầu thủ bằng đúng dự đoán trên mọi pha bóng; sai lệch lớn nhất là ${sci(F.max_gap)}, tức chỉ còn sai số làm tròn của máy tính. Hai cách đơn giản hơn trên cùng mô hình thì không. Bỏ-một-người, tức bỏ từng người ra xem dự đoán giảm bao nhiêu, chỉ cộng được ${pct(loo.sum_ratio)}: nó bỏ sót phần đóng góp chung. Một mình, tức xét từng người khi không có ai khác, cộng thành ${pct(solo.sum_ratio)}: nó đếm trùng. Cả hai đều không phải phép chia.`);
  figCard(s, "f07_sum.png", 0.6, 1.75, 7.4, 4.3);
  stat(s, 8.25, 1.75, 4.5, 1.35, sci(F.max_gap), `sai lệch lớn nhất giữa tổng điểm và dự đoán, trên ${int(T.n_graphs)} pha bóng`, { size: 30, labelSize: 12 });
  infoCard(s, 8.25, 3.25, 4.5, 1.32, `Bỏ-một-người: ${pct(loo.sum_ratio)}`, ["Bỏ sót phần đóng góp chung của nhiều người"], { size: 13 });
  infoCard(s, 8.25, 4.72, 4.5, 1.32, `Một mình: ${pct(solo.sum_ratio)}`, ["Đếm trùng phần mà nhiều người cùng tạo ra"], { size: 13 });
  takeaway(s, "Muốn tổng điểm bằng đúng dự đoán thì phải xét mọi nhóm con: đó là lý do dùng Shapley thay vì cách đơn giản hơn.");
}
{
  const s = content(4, "Kết quả 2 · Shapley chấm mọi cầu thủ, TreeSHAP bỏ sót phần lớn",
    `Tiêu chí hai: độ phủ. Đây cũng là câu trả lời cho câu hỏi: VAEP-lite dự đoán tốt hơn, sao không giải thích nó bằng TreeSHAP? Nhóm đã làm thử. TreeSHAP trên VAEP-lite cho ${pct(tv.zero_share)} cầu thủ tham gia đúng không điểm, vì mô hình cây chỉ nhìn ba hành động cuối. Những người không sút và không chuyền cuối chiếm ${pct(F.nonfinisher_share)} số người tham gia nhưng chỉ nhận ${pct(tv.share_nonfinisher, 1)} tổng điểm. Với Shapley trên GAT, không ai bị điểm không, và nhóm này nhận ${pct(shp.share_nonfinisher, 1)}.`);
  figCard(s, "f08_coverage.png", 0.6, 1.75, 8.9, 4.3);
  stat(s, 9.75, 1.75, 3.0, 1.35, pct(tv.zero_share), "cầu thủ bị TreeSHAP-VAEP cho 0 điểm", { size: 30, labelSize: 12 });
  stat(s, 9.75, 3.22, 3.0, 1.35, pct(shp.zero_share), "cầu thủ bị Shapley cho 0 điểm", { size: 30, labelSize: 12, fill: C.text2 });
  stat(s, 9.75, 4.7, 3.0, 1.35, pct(F.nonfinisher_share), "người tham gia không sút, không chuyền cuối", { size: 30, labelSize: 12 });
  takeaway(s, "Muốn đánh giá cả khâu triển khai bóng thì cần một mô hình nhìn cả tập cầu thủ.");
}
{
  const s = content(4, "Kết quả 3 · Tương quan với xG + xA: ngang nhóm đầu",
    `Tiêu chí ba: có nhận ra người kết thúc không, đo bằng tương quan Spearman với xG cộng xA trên ${F.n_team_matches} đội-trận. Shapley đạt ${vn(shp.rho_xg_xa)}. Nhóm nói rõ: nó không đứng đầu. Cách một mình cao hơn, ${vn(solo.rho_xg_xa)}. TreeSHAP trên VAEP-lite ${vn(tv.rho_xg_xa)} và GNNExplainer ${vn(gx.rho_xg_xa)}; chênh lệch với hai cách này chưa có ý nghĩa thống kê, p lần lượt ${pv(tv.d_xg_xa_p)} và ${pv(gx.d_xg_xa_p)}. Shapley hơn hẳn xT, VAEP-lite gốc và PageRank. Ở tiêu chí người triển khai, GNNExplainer và PageRank làm tốt hơn Shapley: ${vn(gx.rho_buildup_nf, 2)} và ${vn(prk.rho_buildup_nf, 2)} so với ${vn(shp.rho_buildup_nf, 2)}.`);
  figCard(s, "f09_rho.png", 0.6, 1.75, 7.4, 4.3);
  infoCard(s, 8.25, 1.75, 4.5, 1.32, `Shapley: ${vn(shp.rho_xg_xa)}`, [`Ở Euro: ${vn(F.shap_euro.rho_xg_xa)}. Hơn hẳn xT, VAEP-lite gốc, PageRank`], { size: 13 });
  infoCard(s, 8.25, 3.24, 4.5, 1.32, "Chưa khác biệt với nhóm đầu", [`So với TreeSHAP-VAEP p = ${pv(tv.d_xg_xa_p)}; GNNExplainer p = ${pv(gx.d_xg_xa_p)}`], { size: 13 });
  infoCard(s, 8.25, 4.73, 4.5, 1.32, "Người triển khai bóng", [`GNNExplainer ${vn(gx.rho_buildup_nf, 2)}, PageRank ${vn(prk.rho_buildup_nf, 2)}, Shapley ${vn(shp.rho_buildup_nf, 2)}`], { size: 13, fill: C.text2 });
  takeaway(s, "Shapley không thắng ở hai tiêu chí tương quan. Điểm mạnh của nó nằm ở chỗ khác: cộng đủ, phủ hết, ổn định.");
}
{
  const s = content(4, "Kết quả 4 · Ổn định giữa các trận và các lần huấn luyện",
    `Tiêu chí năm: độ ổn định. Cầu thủ được điểm cao ở trận này cũng phải được điểm cao ở trận khác. Nhóm chia các trận của mỗi cầu thủ thành trận lẻ và trận chẵn rồi so hai nửa. Shapley đạt ${vn(shp.stability, 2)}, khoảng tin cậy từ ${vn(shp.stability_ci_low, 2)} đến ${vn(shp.stability_ci_high, 2)}, cao hơn GNNExplainer ${vn(gx.stability, 2)} và TreeSHAP ${vn(tv.stability, 2)}. Chỉ cách một mình cao hơn. Ngoài ra, huấn luyện lại GAT ba lần với seed khác nhau, xếp hạng cả giải gần như không đổi: tương quan từ ${vn(F.seed_agreement[0], 2)} đến ${vn(F.seed_agreement[1], 2)}.`);
  figCard(s, "f10_stability.png", 0.6, 1.75, 7.4, 4.3);
  stat(s, 8.25, 1.75, 4.5, 1.35, vn(shp.stability, 2), `độ ổn định của Shapley · khoảng 95%: ${vn(shp.stability_ci_low, 2)} – ${vn(shp.stability_ci_high, 2)}`, { size: 34, labelSize: 12 });
  stat(s, 8.25, 3.22, 4.5, 1.35, `${vn(F.seed_agreement[0], 2)} – ${vn(F.seed_agreement[1], 2)}`, "xếp hạng cả giải giống nhau giữa 3 lần huấn luyện lại", { size: 34, labelSize: 12 });
  infoCard(s, 8.25, 4.7, 4.5, 1.35, "Cách đo", ["Cầu thủ từ 4 trận; Spearman giữa điểm mỗi 90 phút ở hai nửa số trận"], { size: 12.5 });
  takeaway(s, "Điểm không phải nhiễu của một trận hay của một lần huấn luyện.");
}
{
  const d = F.del1, d2 = F.del2;
  const s = content(4, "Kết quả 5 · Bỏ người điểm cao nhất, dự đoán giảm gần tối đa",
    `Tiêu chí sáu: lời giải thích có trung thành với mô hình không. Nếu điểm đúng thì bỏ người điểm cao nhất, dự đoán phải giảm mạnh. Trên ${int(d.n)} pha bóng, bỏ người điểm Shapley cao nhất làm dự đoán giảm trung bình ${vn(d.shapley)}, sát mức tối đa có thể là ${vn(d.oracle)}. Chọn theo GNNExplainer chỉ giảm ${vn(d.gnnexplainer)}, gần như chọn ngẫu nhiên, ${vn(d.random)}. Bỏ hai người cho kết quả tương tự: ${vn(d2.shapley)} trên mức tối đa ${vn(d2.oracle)}. Nhóm lưu ý: phép thử dùng đúng cách bỏ cầu thủ mà Shapley được tính trên đó, nên có lợi cho Shapley; điều đáng nhìn là nó sát mức tối đa.`);
  figCard(s, "f11_deletion.png", 0.6, 1.75, 12.15, 3.1);
  stat(s, 0.6, 4.98, 3.9, 1.1, pct(d.shapley / d.oracle), "của mức tối đa khi bỏ theo Shapley", { size: 24, labelSize: 12 });
  stat(s, 4.72, 4.98, 3.9, 1.1, pct(d.gnnexplainer / d.oracle), "của mức tối đa khi bỏ theo GNNExplainer", { size: 24, labelSize: 12 });
  stat(s, 8.85, 4.98, 3.9, 1.1, pct(d.random / d.oracle), "của mức tối đa khi bỏ ngẫu nhiên", { size: 24, labelSize: 12 });
  takeaway(s, `Bỏ theo Shapley: ŷ giảm ${vn(d.shapley)} trên mức tối đa ${vn(d.oracle)}. Theo GNNExplainer: ${vn(d.gnnexplainer)}, gần như ngẫu nhiên (${vn(d.random)}).`);
}
{
  const N = { shap_mean: "Shapley trên GAT", solo: "Một mình trên GAT", leave_one_out: "Bỏ-một-người trên GAT", xai_norm: "GNNExplainer", vshap_state: "TreeSHAP trên VAEP-lite", vaep_contrib: "VAEP-lite gốc", xt_contrib: "xT", xgchain: "xGChain", c_norm: "PageRank" };
  const R = G.profile_rows.filter((r) => N[r.column]);
  const c = (v, f) => (v === null || v === undefined ? "–" : f(v));
  const s = content(4, "Bảng tổng hợp: Shapley không yếu rõ ở tiêu chí nào",
    "Đây là bảng tổng hợp chín cách chấm trên sáu tiêu chí. Hàng Shapley được tô. Đọc theo cột: Shapley không đứng đầu cột tương quan nào, nhưng nó là cách duy nhất vừa cộng đủ một trăm phần trăm, vừa không cho ai điểm không, và có độ ổn định thuộc nhóm cao. Mỗi cách khác đều có một điểm yếu rõ: một mình thì cộng thành một trăm ba mươi phần trăm; TreeSHAP bỏ sót sáu mươi phần trăm cầu thủ; GNNExplainer không cộng thành dự đoán và kém ổn định hơn; xGChain rất kém ổn định.");
  table(s, [["Cách chấm", "ρ xG + xA", "ρ xGBuildup", "Ổn định", "Công cho người không kết thúc", "Bị 0 điểm", "Tổng / dự đoán"],
    ...R.map((r) => [{ t: N[r.column], b: r.column === "shap_mean" }, c(r.rho_xg_xa, (v) => vn(v)), r.column === "xgchain" ? "–" : c(r.rho_buildup_nf, (v) => vn(v)), c(r.stability, (v) => vn(v, 2)), c(r.share_nonfinisher, (v) => pct(v, 1)), c(r.zero_share, (v) => pct(v, 1)), c(r.sum_ratio, (v) => pct(v))])],
  { x: 0.6, y: 1.75, w: 12.15, colW: [3.25, 1.4, 1.5, 1.2, 2.1, 1.3, 1.4], fontSize: 13, rowH: 0.43, hl: [R.findIndex((r) => r.column === "shap_mean") + 1] });
  takeaway(s, "Shapley là cách duy nhất vừa cộng đủ, vừa chấm mọi người tham gia, và không yếu rõ ở tiêu chí nào.");
}
{
  const A = Object.fromEntries(F.awards.map((a) => [a.ref_name, a]));
  const s = content(4, "Xếp hạng World Cup 2022: Messi và Mbappé đứng đầu",
    `Cộng điểm Shapley qua mọi pha bóng và mọi trận, ra xếp hạng cả giải. Hai người đứng đầu là Messi và Mbappé, đúng là Quả bóng Vàng và Quả bóng Bạc của FIFA. Modrić, Quả bóng Đồng, đứng thứ ${A["Luka Modrić"].shap_rank}, dù theo xG cộng xA anh chỉ đứng thứ ${A["Luka Modrić"].xg_xa_rank}: ví dụ về người triển khai bóng mà chỉ số cũ bỏ sót. Ngược lại, Giroud, Chiếc giày Đồng, chỉ đứng thứ ${A["Olivier Giroud"].shap_rank}, vì anh chủ yếu xuất hiện để dứt điểm, mà mô hình không thấy cú sút. FIFA không công bố đội hình tiêu biểu cho giải này nên nhóm đối chiếu với sáu giải thưởng cá nhân. Đây là kiểm tra cảm quan, không dùng để chỉnh phương pháp.`);
  figCard(s, "f12_top10.png", 0.6, 1.75, 7.4, 4.3);
  table(s, [["Giải thưởng FIFA", "Hạng Shapley", "Hạng xG + xA"], ...F.awards.filter((a) => a.position_group !== "GK").map((a) => [a.ref_name, String(a.shap_rank), String(a.xg_xa_rank)])],
    { x: 8.25, y: 1.75, w: 4.5, colW: [2.2, 1.15, 1.15], fontSize: 13, rowH: 0.47 });
  infoCard(s, 8.25, 4.72, 4.5, 1.33, "Đọc kết quả", [`Xếp trong ${F.n_ranked} cầu thủ đá từ 3 trận; cột vàng là người nhận giải`], { size: 12.5 });
  takeaway(s, "Người triển khai bóng (Modrić) được nhận ra; người chỉ dứt điểm (Giroud) bị chấm thấp vì mô hình không thấy cú sút.");
}
{
  const s = content(4, "Kiểm chứng: chạy lại từ checkpoint và trang web",
    `Để người khác tin được số liệu, nhóm làm hai việc. Một: viết một bước kiểm thử nạp lại các mô hình đã lưu, chạy lại suy luận trên cả ${T.n_matches} trận, và so từng con số với kết quả cũ: ${F.checks.passed} trên ${F.checks.n} phép đối chiếu khớp. Hai: một trang web trình bày toàn bộ kết quả. Người xem chọn trận, chọn pha bóng, thấy đồ thị trên sân và phần của từng cầu thủ, và có thể tắt một cầu thủ để xem dự đoán thay đổi. Trang web không dùng số gõ tay: nó nạp bảng giá trị của mô hình và tự tính lại Shapley trong trình duyệt. Nếu có thời gian em xin trình diễn trực tiếp.`);
  figCard(s, "f14_web.png", 0.6, 1.75, 7.7, 4.3, 0.1);
  stat(s, 8.55, 1.75, 2.0, 1.35, `${F.checks.passed}/${F.checks.n}`, "phép chạy lại khớp", { size: 26, labelSize: 12 });
  stat(s, 10.75, 1.75, 2.0, 1.35, "85", "kiểm thử tự động", { size: 26, labelSize: 12 });
  infoCard(s, 8.55, 3.25, 4.2, 2.8, "Trang web", [`${T.n_matches} trận, ${int(T.n_graphs)} pha bóng xem được trên sân`, "Bật / tắt cầu thủ: dự đoán đổi theo đúng mô hình", "Trình duyệt tự tính lại Shapley, khớp kết quả Python", "Mở web/index.html, không cần cài đặt"], { size: 13, fill: C.text2 });
  takeaway(s, "Mọi con số trong bài đều truy được về file kết quả và chạy lại được.");
}

// ===================================================================== PHẦN 6: KẾT LUẬN
divider(5, "Kết luận", ["Hạn chế", "Đóng góp", "Hướng phát triển"], "Phần cuối: hạn chế, đóng góp và hướng phát triển.");
{
  const s = content(5, "Hạn chế cần biết khi dùng các con số này",
    `Nhóm xin nêu rõ bốn hạn chế. Một: giá trị Shapley giải thích mô hình, không đo trực tiếp giá trị cầu thủ; mô hình sai ở đâu thì lời giải thích sai ở đó. Hai: xác suất của mô hình chưa hiệu chỉnh, trung bình ${vn(gm.mean_pred, 2)} so với thực tế ${pct(gm.pos_rate, 1)}; thứ hạng đúng nhưng thang đo bị đẩy cao. Ba: mô hình chỉ thấy phần pha bóng trước cú sút, nên người chỉ dứt điểm và thủ môn bị chấm thấp. Bốn: mới thử trên một giải ngoài là World Cup nam; chưa kết luận được cho giải vô địch quốc gia hay bóng đá nữ. Và như đã nói, GAT chưa phải mô hình dự đoán tốt nhất.`);
  [["Giải thích mô hình, không phải sự thật", "Mô hình sai ở đâu thì lời giải thích sai ở đó. GAT còn kém VAEP-lite về dự đoán."], ["Xác suất chưa hiệu chỉnh", `Mô hình nói trung bình ${vn(gm.mean_pred, 2)}, thực tế ${pct(gm.pos_rate, 1)} pha bóng có sút.`],
    ["Không thấy cú sút", "Người chỉ dứt điểm và thủ môn bị chấm thấp (Giroud, E. Martínez)."], ["Một giải ngoài", "Mới thử trên World Cup nam; chưa nói được cho giải vô địch quốc gia hay bóng đá nữ."]].forEach(([h_, d], i) => {
    const x = 0.6 + (i % 2) * 6.2, y = 1.75 + Math.floor(i / 2) * 2.2;
    card(s, x, y, 5.95, 2.0);
    badge(s, i + 1, x + 0.25, y + 0.25, 0.56, C.accent5, 18);
    txt(s, h_, x + 1.0, y + 0.25, 4.7, 0.56, { fontSize: 17.5, bold: true, color: C.text2, valign: "middle", objectName: "lim-head" });
    txt(s, d, x + 0.25, y + 0.98, 5.45, 0.9, { fontSize: 15.5, objectName: "lim-body" });
  });
  takeaway(s, "Điểm Shapley nên được đọc như một cách nhìn bổ sung cho các chỉ số hiện có, không phải thay thế.");
}
{
  const s = pres.addSlide({ masterName: "DARK", sectionTitle: SECTIONS[5] }); slideNo += 1;
  txt(s, "KẾT LUẬN", 0.6, 0.45, 6, 0.35, { fontSize: 13, bold: true, color: C.accent2, charSpacing: 3, objectName: "kicker" });
  txt(s, "Đóng góp của đồ án và hướng phát triển", 0.6, 0.85, 12.15, 0.8, { fontSize: 30, bold: true, color: C.background1, objectName: "title" });
  [["1", "Chia công cộng đủ", `Giá trị Shapley chính xác của cầu thủ trên GNN: tổng điểm bằng đúng dự đoán (sai lệch ${sci(F.max_gap)}), không ai bị 0 điểm.`],
    ["2", "Đánh giá trung thực trên giải chưa thấy", `World Cup 2022: AUC-ROC ${vn(F.transfer.wc_roc)}, độ ổn định ${vn(shp.stability, 2)}; nêu rõ chỗ Shapley không đứng đầu.`],
    ["3", "Kiểm chứng được", `Pipeline 19 bước chạy lại được; ${F.checks.passed}/${F.checks.n} phép đối chiếu khớp; trang web cho xem từng pha bóng.`]].forEach(([n, h_, b], i) => {
    const x = 0.6 + i * 4.1;
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.95, w: 3.85, h: 2.85, fill: { color: "174D3B" }, line: { color: "2A6B54", width: 0.75 }, rectRadius: 0.1, objectName: "concl-card" });
    badge(s, n, x + 0.25, 2.15, 0.62, C.accent2, 20);
    txt(s, h_, x + 0.25, 2.95, 3.35, 0.75, { fontSize: 18, bold: true, color: C.background1, objectName: "concl-title" });
    txt(s, b, x + 0.25, 3.72, 3.35, 1.0, { fontSize: 13.5, color: C.accent6, objectName: "concl-body" });
  });
  txt(s, "HƯỚNG PHÁT TRIỂN", 0.6, 5.1, 6, 0.35, { fontSize: 13, bold: true, color: C.accent2, charSpacing: 3, objectName: "next-k" });
  ["Huấn luyện GNN có che ngẫu nhiên cầu thủ, để nhóm con nằm trong phân phối", "Shapley lấy mẫu cho đồ thị cả trận và dữ liệu tracking", "Thêm giải đấu (Wyscout Open Dataset)", "So với PGExplainer, đồ thị giàu cạnh hơn"].forEach((t, i) => {
    const x = 0.6 + i * 3.07;
    s.addShape(pres.ShapeType.roundRect, { x, y: 5.5, w: 2.92, h: 0.95, fill: { color: "174D3B" }, line: { color: "2A6B54", width: 0.75 }, rectRadius: 0.1, objectName: "next-card" });
    txt(s, t, x + 0.18, 5.5, 2.56, 0.95, { fontSize: 12.5, color: C.background1, valign: "middle", objectName: "next-text" });
  });
  s.addNotes(`Tóm lại, đồ án có ba đóng góp. Một: coi mỗi pha bóng là một trò chơi hợp tác giữa các cầu thủ và tính giá trị Shapley chính xác trên mạng nơ-ron đồ thị, nên điểm cộng lại đúng bằng dự đoán và không ai bị bỏ sót. Hai: đánh giá trên một giải mô hình chưa từng thấy, bằng nhiều tiêu chí, và báo cáo trung thực cả những chỗ Shapley không đứng đầu. Ba: toàn bộ quy trình chạy lại được và có trang web để kiểm tra từng con số. Hướng phát triển, như đã nêu trong báo cáo: huấn luyện mô hình có che ngẫu nhiên cầu thủ để việc bỏ một cầu thủ không còn là tình huống lạ với mô hình; chuyển sang Shapley lấy mẫu khi mở rộng lên đồ thị cả trận hay dữ liệu tracking, vì khi đó không duyệt hết được; thử thêm giải đấu khác; và so với các phương pháp giải thích khác như PGExplainer.`);
}
{
  const s = content(5, "Tài liệu tham khảo chính", "Đây là các tài liệu chính mà đồ án dựa vào: dữ liệu của StatsBomb, các chỉ số bóng đá, mô hình đồ thị, và các phương pháp giải thích.");
  const refs = [["Dữ liệu và chỉ số bóng đá", ["StatsBomb Open Data: UEFA Euro 2024, FIFA World Cup 2022", "T. Lawrence (2018). Introducing xGChain and xGBuildup. StatsBomb", "K. Singh (2019). Introducing Expected Threat (xT). karun.in/blog/expected-threat.html", "T. Decroos, L. Bransen, J. Van Haaren, J. Davis (2019). Actions Speak Louder than Goals: Valuing Player Actions in Soccer. KDD, tr. 1851–1861"]],
    ["Mô hình và giải thích", ["S. Brody, U. Alon, E. Yahav (2022). How Attentive are Graph Attention Networks? ICLR", "L. S. Shapley (1953). A Value for n-Person Games. Contributions to the Theory of Games II, Princeton Univ. Press, tr. 307–317", "S. Lundberg, S.-I. Lee (2017). A Unified Approach to Interpreting Model Predictions. NeurIPS 30, tr. 4765–4774", "S. Lundberg và cs. (2020). From Local Explanations to Global Understanding with Explainable AI for Trees. Nature Machine Intelligence 2, tr. 56–67", "R. Ying, D. Bourgeois, J. You, M. Zitnik, J. Leskovec (2019). GNNExplainer: Generating Explanations for Graph Neural Networks. NeurIPS 32", "M. Grabisch, M. Roubens (1999). An Axiomatic Approach to the Concept of Interaction among Players in Cooperative Games. Int. J. Game Theory 28(4), tr. 547–565"]]];
  refs.forEach(([h_, items], i) => {
    const x = 0.6 + i * 6.2;
    card(s, x, 1.75, 5.95, 4.95);
    txt(s, h_, x + 0.25, 1.92, 5.45, 0.4, { fontSize: 16, bold: true, color: C.text2, objectName: "ref-head" });
    bullets(s, items, x + 0.25, 2.45, 5.45, 4.15, { size: 12.5, after: 8 });
  });
}
{
  const s = pres.addSlide({ masterName: "DARK", sectionTitle: SECTIONS[5] }); slideNo += 1;
  pitchMotif(s);
  txt(s, "Em xin cảm ơn thầy cô và các bạn", 0.8, 2.3, 7.6, 1.6, { fontSize: 40, bold: true, color: C.background1, valign: "middle", objectName: "thanks-title" });
  txt(s, "Rất mong nhận được câu hỏi và góp ý", 0.8, 4.0, 7.6, 0.6, { fontSize: 20, color: C.accent2, objectName: "thanks-sub" });
  txt(s, [{ text: "Nguyễn Thế An · 52300003", options: { breakLine: true } }, { text: "Đặng Hữu Nghĩa · 52300227", options: { breakLine: true } }, { text: "GVHD: TS. Lê Văn Vang" }], 0.8, 5.3, 7, 1.2, { fontSize: 14, color: C.accent6, objectName: "thanks-team" });
  s.addNotes("Em xin cảm ơn thầy cô và các bạn đã lắng nghe. Em xin nhận câu hỏi.");
}

(async () => {
  await pres.writeFile({ fileName: OUTFILE });
  await applyTheme(OUTFILE, THEME);
  console.log("written", OUTFILE, "slides:", slideNo);
})().catch((e) => { console.error(e); process.exit(1); });
