// Deck: Báo cáo giữa kỳ – XAI cho mạng chuyền bóng (GNN + Hybrid Centrality)
// Mọi số liệu lấy từ BaoCaoTongKet_XAI_GNN.docx, các BaoCaoTienDo_*.docx và outputs/*.csv
const pptxgen = require("pptxgenjs");
const path = require("path");
const { applyTheme } = require("C:/Users/ADMIN/.claude/skills/synced/91521eb8-0312-457d-b875-96c5d14c1046_874e1fb0-1ed2-4a3f-a2b7-0e6e8219799e/pptx/scripts/apply_theme.js");

const OUT = "D:/dacntt--main/outputs";
const HERE = __dirname;
const OUTFILE = path.join(HERE, "BaoCaoGiuaKy_XAI_GNN.pptx");

const THEME = {
  name: "XAI Football Pitch",
  headFontFace: "Segoe UI",
  bodyFontFace: "Segoe UI",
  colors: {
    dk1: "1C2420", // text
    lt1: "FFFFFF", // background
    dk2: "0F3D2E", // deep pitch green dominant
    lt2: "F1F6F2", // card background
    accent1: "1E8A5A", // green
    accent2: "D4951B", // amber gold = XAI / key number
    accent3: "3F7F86", // teal
    accent4: "76817B", // grey text
    accent5: "C8402F", // red
    accent6: "D3DFD7", // light border
    hlink: "1E8A5A",
    folHlink: "3F7F86",
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Báo cáo giữa kỳ – XAI cho mạng chuyền bóng (GNN + Hybrid Centrality)";
pres.author = "Nguyễn Thế An, Đặng Hữu Nghĩa";
const C = pres.SchemeColor;
const H = THEME.colors; // hex for the few hex-only options

const W = 13.333;
const FOOT = "XAI cho mạng chuyền bóng · GNN + Hybrid Centrality · StatsBomb Euro 2024";

// ---------- layouts ----------
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: H.lt1 },
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", x: 0.6, y: 0.32, w: 11.5, h: 0.3, fontSize: 10.5, bold: true, color: C.accent1, charSpacing: 2, margin: 0 } } },
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.6, w: 12.1, h: 0.95, fontSize: 24, bold: true, color: C.text2, margin: 0, valign: "top", align: "left" } } },
    { text: { text: FOOT, options: { x: 0.6, y: 7.02, w: 10, h: 0.3, fontSize: 9, color: C.accent4, margin: 0 } } },
  ],
  slideNumber: { x: 12.2, y: 7.02, w: 0.55, h: 0.3, fontSize: 9, color: H.accent4, align: "right" },
});
pres.defineSlideMaster({
  title: "DARK",
  background: { color: H.dk2 },
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", x: 0.6, y: 0.32, w: 11.5, h: 0.3, fontSize: 10.5, bold: true, color: C.accent2, charSpacing: 2, margin: 0 } } },
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.6, w: 12.1, h: 0.95, fontSize: 24, bold: true, color: C.background1, margin: 0, valign: "top", align: "left" } } },
    { text: { text: FOOT, options: { x: 0.6, y: 7.02, w: 10, h: 0.3, fontSize: 9, color: C.accent4, margin: 0 } } },
  ],
  slideNumber: { x: 12.2, y: 7.02, w: 0.55, h: 0.3, fontSize: 9, color: H.accent4, align: "right" },
});
pres.defineSlideMaster({ title: "PLAIN_DARK", background: { color: H.dk2 }, objects: [] });

// ---------- helpers ----------
let slideNo = 0;
function content(kicker, title, { dark = false, notes = "" } = {}) {
  const s = pres.addSlide({ masterName: dark ? "DARK" : "CONTENT" });
  slideNo += 1;
  s.addText(kicker.toUpperCase(), { placeholder: "kicker" });
  s.addText(title, { placeholder: "title" });
  if (notes) s.addNotes(notes);
  return s;
}
function shadow() {
  return { type: "outer", color: "000000", blur: 4, offset: 1, angle: 90, opacity: 0.08 };
}
// text runs helper: items are strings or {t, b (bold), c (color), i (italic)}
function runs(items, opts = {}) {
  return items.map((it, i) => {
    const o = typeof it === "string" ? { t: it } : it;
    const options = Object.assign({}, opts, { breakLine: i < items.length - 1 });
    if (o.b) options.bold = true;
    if (o.i) options.italic = true;
    if (o.c) options.color = o.c;
    if (o.bullet) options.bullet = o.bullet === true ? { indent: 12 } : o.bullet;
    if (o.size) options.fontSize = o.size;
    if (o.after !== undefined) options.paraSpaceAfter = o.after;
    return { text: o.t, options };
  });
}
function bullets(slide, items, { x, y, w, h, fontSize = 12.5, color = C.text1, after = 5 } = {}) {
  slide.addText(
    items.map((it, i) => {
      const o = typeof it === "string" ? { t: it } : it;
      const options = { bullet: { indent: 12 }, breakLine: i < items.length - 1, paraSpaceAfter: after, fontSize: o.size || fontSize, color: o.c || color };
      if (o.b) options.bold = true;
      return { text: o.t, options };
    }),
    { x, y, w, h, isTextBox: true, margin: 0, valign: "top", objectName: "bullets" }
  );
}
function card(slide, { x, y, w, h, fill = C.background2, head, headColor = C.text2, body = [], bodySize = 11.5, headSize = 13, pad = 0.18, line = null, objectName = "card" }) {
  slide.addShape(pres.ShapeType.roundRect, { x, y, w, h, fill: { color: fill }, line: line || { color: C.accent6, width: 0.75 }, rectRadius: 0.08, objectName });
  let cy = y + pad;
  if (head) {
    slide.addText(head, { x: x + pad, y: cy, w: w - 2 * pad, h: 0.36, fontSize: headSize, bold: true, color: headColor, margin: 0, isTextBox: true, valign: "top", objectName: objectName + "-head" });
    cy += 0.4;
  }
  if (body.length) {
    slide.addText(runs(body, { fontSize: bodySize, color: C.text1, paraSpaceAfter: 4 }), { x: x + pad, y: cy, w: w - 2 * pad, h: h - (cy - y) - pad, margin: 0, isTextBox: true, valign: "top", objectName: objectName + "-body" });
  }
}
function stat(slide, { x, y, w, h = 1.35, value, label, color = C.accent2, valueSize = 34, fill = C.background2, labelColor = C.text1, objectName = "stat" }) {
  slide.addShape(pres.ShapeType.roundRect, { x, y, w, h, fill: { color: fill }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.08, objectName });
  slide.addText(value, { x: x + 0.18, y: y + 0.1, w: w - 0.36, h: 0.72, fontSize: valueSize, bold: true, color, margin: 0, isTextBox: true, valign: "middle", objectName: objectName + "-value" });
  slide.addText(label, { x: x + 0.18, y: y + 0.82, w: w - 0.36, h: h - 0.9, fontSize: 10.5, color: labelColor, margin: 0, isTextBox: true, valign: "top", objectName: objectName + "-label" });
}
function table(slide, rows, { x, y, w, colW, fontSize = 11, headFill = C.text2, headColor = C.background1, rowH = 0.32, align = null, boldFirstCol = false, highlightRows = [], objectName = "table" }) {
  const data = rows.map((r, ri) =>
    r.map((cell, ci) => {
      const isHead = ri === 0;
      const o = typeof cell === "object" && cell !== null && cell.t !== undefined ? cell : { t: String(cell) };
      const opt = {
        fontSize: isHead ? fontSize : fontSize,
        bold: isHead || (boldFirstCol && ci === 0) || !!o.b,
        color: isHead ? headColor : o.c || C.text1,
        fill: { color: isHead ? headFill : highlightRows.includes(ri) ? "FBF3DD" : ri % 2 === 0 ? H.lt2 : H.lt1 },
        align: o.align || (align ? align[ci] : ci === 0 ? "left" : "center"),
        valign: "middle",
        margin: [2, 5, 2, 5],
        border: { type: "solid", pt: 0.5, color: H.accent6 },
      };
      return { text: o.t, options: opt };
    })
  );
  slide.addTable(data, { x, y, w, colW, rowH, objectName });
}
function img(slide, file, { x, y, w, h, objectName = "image" }) {
  slide.addImage({ path: file, x, y, w, h, sizing: { type: "contain", w, h }, objectName });
}
function caption(slide, text, { x, y, w, h = 0.5, align = "left", color = C.accent4, fontSize = 10 }) {
  slide.addText(text, { x, y, w, h, fontSize, color, italic: true, margin: 0, isTextBox: true, align, valign: "top", objectName: "caption" });
}
function arrow(slide, { x, y, w = 0.35, h = 0.3, color = C.accent4 }) {
  slide.addShape(pres.ShapeType.rightArrow, { x, y, w, h, fill: { color }, line: { color, width: 0 }, objectName: "arrow" });
}
function section(num, title, sub) {
  const s = pres.addSlide({ masterName: "PLAIN_DARK" });
  slideNo += 1;
  s.addText(num, { x: 0.8, y: 2.1, w: 3, h: 1.4, fontSize: 72, bold: true, color: C.accent2, margin: 0, isTextBox: true, objectName: "section-num" });
  s.addText(title, { x: 0.8, y: 3.5, w: 11.5, h: 0.9, fontSize: 36, bold: true, color: C.background1, margin: 0, isTextBox: true, objectName: "section-title" });
  s.addText(sub, { x: 0.8, y: 4.45, w: 11.5, h: 0.9, fontSize: 15, color: C.accent6, margin: 0, isTextBox: true, valign: "top", objectName: "section-sub" });
  s.addText(FOOT, { x: 0.6, y: 7.02, w: 10, h: 0.3, fontSize: 9, color: C.accent4, margin: 0, isTextBox: true, objectName: "footer" });
  s.addText(String(slideNo), { x: 12.2, y: 7.02, w: 0.55, h: 0.3, fontSize: 9, color: C.accent4, margin: 0, align: "right", isTextBox: true, objectName: "pageno" });
  return s;
}

// =====================================================================
// 1. TITLE
// =====================================================================
pres.addSection({ title: "Mở đầu" });
{
  const s = pres.addSlide({ masterName: "PLAIN_DARK", sectionTitle: "Mở đầu" });
  slideNo += 1;
  s.addShape(pres.ShapeType.roundRect, { x: 0.8, y: 0.6, w: 2.1, h: 1.2, fill: { color: C.background1 }, line: { color: C.background1, width: 0 }, rectRadius: 0.08, objectName: "logo-bg" });
  s.addImage({ path: path.join(HERE, "media/image1.png"), x: 0.9, y: 0.68, w: 1.9, h: 1.05, sizing: { type: "contain", w: 1.9, h: 1.05 }, objectName: "logo" });
  s.addText("TRƯỜNG ĐẠI HỌC TÔN ĐỨC THẮNG · KHOA CÔNG NGHỆ THÔNG TIN", { x: 3.2, y: 0.75, w: 9.5, h: 0.4, fontSize: 11, bold: true, color: C.accent6, charSpacing: 1.5, margin: 0, isTextBox: true, objectName: "school" });
  s.addText("BÁO CÁO GIỮA KỲ ĐỒ ÁN CÔNG NGHỆ THÔNG TIN", { x: 3.2, y: 1.15, w: 9.5, h: 0.4, fontSize: 11, bold: true, color: C.accent2, charSpacing: 1.5, margin: 0, isTextBox: true, objectName: "kind" });
  s.addText("Giải thích dự đoán của mạng nơ-ron đồ thị trên mạng chuyền bóng để đánh giá đóng góp tấn công của cầu thủ bóng đá", { x: 0.8, y: 2.25, w: 11.8, h: 1.7, fontSize: 30, bold: true, color: C.background1, margin: 0, isTextBox: true, valign: "top", objectName: "title" });
  s.addText("GNN dự đoán possession dẫn đến cú sút · GNNExplainer chỉ ra đường chuyền quyết định · Hybrid Centrality xếp hạng đóng góp cầu thủ", { x: 0.8, y: 4.05, w: 11.3, h: 0.95, fontSize: 14, color: C.accent6, margin: 0, isTextBox: true, valign: "top", objectName: "subtitle" });
  s.addText(runs([{ t: "Nguyễn Thế An", b: true, c: C.background1 }, { t: "MSSV 52300003", c: C.accent6 }, { t: " ", size: 6 }, { t: "Đặng Hữu Nghĩa", b: true, c: C.background1 }, { t: "MSSV 52300227", c: C.accent6 }], { fontSize: 13 }), { x: 0.8, y: 5.45, w: 5, h: 1.4, margin: 0, isTextBox: true, valign: "top", objectName: "students" });
  s.addText(runs([{ t: "Giảng viên hướng dẫn", c: C.accent6 }, { t: "TS. Lê Văn Vang", b: true, c: C.background1 }, { t: " ", size: 6 }, { t: "Tháng 10 / 2026", c: C.accent6 }], { fontSize: 13 }), { x: 8.3, y: 5.45, w: 4.3, h: 1.4, margin: 0, isTextBox: true, valign: "top", align: "right", objectName: "advisor" });
  s.addNotes("Chào thầy và các bạn. Nhóm gồm hai thành viên: Nguyễn Thế An và Đặng Hữu Nghĩa, GVHD là TS. Lê Văn Vang. Đề tài thuộc hướng XAI cho dữ liệu thể thao; nhóm chọn bài toán cụ thể là mạng chuyền bóng và dùng GNN kết hợp XAI để xây dựng chỉ số Hybrid Centrality.");
}

// =====================================================================
// 2. AGENDA
// =====================================================================
{
  const s = content("Nội dung báo cáo", "Sáu phần, đi từ vấn đề đến kết quả và kết luận", {
    notes: "Bài báo cáo gồm 6 phần. Trọng tâm nằm ở phần 5 (kết quả): benchmark dự đoán, chất lượng giải thích, và kết quả quan trọng nhất là chỉ số Hybrid Centrality với α* = 0.",
  });
  const items = [
    ["1", "Bối cảnh, mục tiêu và đóng góp", "Khoảng trống giữa định giá hành động và centrality; 3 câu hỏi nghiên cứu; tiến độ", "3 – 7"],
    ["2", "Cơ sở lý thuyết", "xT, VAEP; GCN, GATv2; GNNExplainer và các độ đo giải thích", "8 – 10"],
    ["3", "Dữ liệu và đồ thị possession", "StatsBomb Euro 2024, tiền xử lý, phát hiện rò rỉ nhãn, biểu diễn đồ thị", "11 – 13"],
    ["4", "Phương pháp", "Quy trình 5 bước, kiến trúc GNN, giải thích theo lô, Hybrid Centrality và chọn α", "14 – 18"],
    ["5", "Kết quả thực nghiệm", "Centrality, benchmark dự đoán, chất lượng giải thích, α*, đối chứng, World Cup 2022", "19 – 28"],
    ["6", "Thảo luận và kết luận", "Ý nghĩa của α* = 0, hạn chế, hướng tiếp theo", "29 – 30"],
  ];
  items.forEach((it, i) => {
    const y = 1.75 + i * 0.84;
    s.addShape(pres.ShapeType.ellipse, { x: 0.7, y: y + 0.08, w: 0.55, h: 0.55, fill: { color: i === 4 ? C.accent2 : C.text2 }, line: { color: C.background1, width: 0 }, objectName: "agenda-dot" });
    s.addText(it[0], { x: 0.7, y: y + 0.08, w: 0.55, h: 0.55, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "agenda-num" });
    s.addText(it[1], { x: 1.5, y: y, w: 8.5, h: 0.36, fontSize: 15, bold: true, color: C.text2, margin: 0, isTextBox: true, objectName: "agenda-title" });
    s.addText(it[2], { x: 1.5, y: y + 0.36, w: 9.3, h: 0.36, fontSize: 11, color: C.accent4, margin: 0, isTextBox: true, objectName: "agenda-sub" });
    s.addText("Slide " + it[3], { x: 11.0, y: y + 0.08, w: 1.7, h: 0.4, fontSize: 11, color: C.accent4, align: "right", margin: 0, isTextBox: true, objectName: "agenda-pages" });
  });
}

// =====================================================================
// 3. BỐI CẢNH
// =====================================================================
{
  const s = content("Bối cảnh", "Hai hướng phân tích bóng đá phát triển song song nhưng chưa gặp nhau", {
    notes: "Hai hướng nghiên cứu: định giá hành động (xT, VAEP) và centrality trên mạng chuyền bóng. Hạn chế của centrality: thuần cấu trúc, không gắn với kết quả. GNN + XAI cho phép nối hai hướng này.",
  });
  card(s, { x: 0.6, y: 1.75, w: 5.9, h: 2.35, head: "Hướng 1 · Định giá hành động", headColor: C.accent1, body: [
    { t: "Expected Threat – xT (Singh, 2019) và VAEP (Decroos et al., KDD 2019)", b: true },
    "Ước lượng mức nguy hiểm mà mỗi đường chuyền, pha dẫn bóng tạo ra từ dữ liệu sự kiện.",
    "Gắn trực tiếp với kết quả (cú sút, bàn thắng) nhưng không nói gì về cấu trúc phối hợp của đội.",
  ] });
  card(s, { x: 6.85, y: 1.75, w: 5.9, h: 2.35, head: "Hướng 2 · Mạng chuyền bóng và centrality", headColor: C.accent3, body: [
    { t: "Peña & Touchette (2012), Buldú et al. (2018)", b: true },
    "Đỉnh là cầu thủ, cạnh là đường chuyền; đo vai trò bằng PageRank, betweenness, closeness…",
    "Mô tả tốt cấu trúc luân chuyển bóng nhưng thuần hình dạng mạng, không gắn với kết quả thực tế.",
  ] });
  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 4.35, w: 12.15, h: 2.3, fill: { color: C.text2 }, line: { color: C.text2, width: 0 }, rectRadius: 0.08, objectName: "gap-box" });
  s.addText("KHOẢNG TRỐNG", { x: 0.85, y: 4.5, w: 4, h: 0.3, fontSize: 10.5, bold: true, color: C.accent2, charSpacing: 2, margin: 0, isTextBox: true, objectName: "gap-k" });
  s.addText("Cầu thủ chuyền nhiều nhất chưa chắc là cầu thủ tạo ra nguy hiểm nhất. Centrality thuần cấu trúc đo khối lượng tham gia luân chuyển bóng, không đo đóng góp vào cơ hội ghi bàn.", { x: 0.85, y: 4.82, w: 11.7, h: 0.8, fontSize: 14, bold: true, color: C.background1, margin: 0, isTextBox: true, valign: "top", objectName: "gap-t" });
  s.addText("Ý tưởng của đồ án: huấn luyện GNN trên đồ thị chuyền bóng để dự đoán possession dẫn đến cú sút, dùng GNNExplainer để biết đường chuyền nào quyết định dự đoán, rồi tổng hợp trọng số đó thành điểm cầu thủ và kết hợp với centrality truyền thống thành chỉ số Hybrid Centrality.", { x: 0.85, y: 5.7, w: 11.7, h: 0.85, fontSize: 12.5, color: C.accent6, margin: 0, isTextBox: true, valign: "top", objectName: "gap-i" });
}

// =====================================================================
// 4. MINH HOẠ
// =====================================================================
{
  const s = content("Minh hoạ vấn đề", "Chung kết Euro 2024: PageRank đề cao trung vệ, còn cơ hội đến từ cầu thủ tấn công", {
    notes: "Mạng chuyền bóng Tây Ban Nha trong trận chung kết. Ba cầu thủ PageRank cao nhất đều là trung vệ và tiền vệ trụ (Le Normand, Laporte, Fabián Ruiz). Lamine Yamal và Dani Olmo có xG + xA cao nhất nhưng PageRank chỉ hạng 6 và 7. Đây là động cơ trực tiếp của Hybrid Centrality.",
  });
  img(s, `${OUT}/passing_network_3943043_Spain.png`, { x: 0.5, y: 1.65, w: 7.3, h: 4.9 });
  caption(s, "Mạng chuyền bóng Tây Ban Nha, Tây Ban Nha 2–1 Anh (14/07/2024). Kích thước và màu đỉnh theo PageRank chuẩn hoá nội bộ đội; cạnh có từ 3 đường chuyền thành công.", { x: 0.6, y: 6.5, w: 7.2, h: 0.5 });
  table(s, [
    ["Cầu thủ", "Vị trí", "PageRank", "xG + xA"],
    ["Robin Le Normand", "DEF", { t: "1.00", b: true }, "0.12"],
    ["Daniel Carvajal", "DEF", "0.68", "0.07"],
    ["Nico Williams", "FWD", "0.58", "0.57"],
    ["Lamine Yamal", "FWD", "0.37", { t: "0.71", b: true, c: C.accent2 }],
    ["Dani Olmo", "MID", "0.27", { t: "0.63", b: true, c: C.accent2 }],
  ], { x: 8.1, y: 1.75, w: 4.65, colW: [1.85, 0.7, 1.05, 1.05], fontSize: 11 });
  card(s, { x: 8.1, y: 3.95, w: 4.65, h: 2.6, head: "Điều hình vẽ cho thấy", body: [
    "14 cầu thủ, 112 cạnh, 518 đường chuyền thành công: thế trận kiểm soát bóng.",
    "Top 3 PageRank: Le Normand, Laporte, Fabián Ruiz (trung vệ, tiền vệ trụ).",
    "Yamal hạng 1 xG + xA nhưng hạng 6 PageRank; Olmo hạng 2 nhưng hạng 7; Morata hạng 4 nhưng hạng 12.",
    { t: "Centrality đo mức tham gia luân chuyển, không đo mức tạo nguy hiểm.", b: true, c: C.accent2 },
  ], bodySize: 11 });
}

// =====================================================================
// 5. MỤC TIÊU & RQ
// =====================================================================
{
  const s = content("Mục tiêu và câu hỏi nghiên cứu", "Hai bài toán con với hai bộ độ đo riêng, nối với nhau qua Hybrid Centrality", {
    notes: "Định nghĩa possession: chuỗi hành động liên tục của một đội khi giữ bóng. Đầu vào là dữ liệu sự kiện StatsBomb; đầu ra là xác suất cho mỗi possession, trọng số cho mỗi đường chuyền và điểm HC xếp hạng cầu thủ. Theo góp ý của thầy ngày 11/08, đề tài tách thành hai bài toán con với hai bộ độ đo riêng. Ba câu hỏi nghiên cứu tương ứng với ba nhóm kết quả ở phần 5.",
  });
  card(s, { x: 0.6, y: 1.75, w: 3.9, h: 1.75, fill: C.text2, head: "Bài toán dự đoán", headColor: C.accent2, body: [
    { t: "Possession → có dẫn đến cú sút hay không", c: C.background1 },
    { t: "Độ đo: AUC-ROC, AUC-PR, F1 trên tập test", c: C.accent6 },
    { t: "Đối sánh: xT, VAEP-lite, GCN, GAT", c: C.accent6 },
  ] });
  card(s, { x: 4.72, y: 1.75, w: 3.9, h: 1.75, fill: C.text2, head: "Bài toán giải thích", headColor: C.accent2, body: [
    { t: "Đường chuyền nào quyết định dự đoán của GNN", c: C.background1 },
    { t: "Độ đo: fidelity+, fidelity−, sparsity, stability", c: C.accent6 },
    { t: "Đối chứng: mask ngẫu nhiên, mask đều", c: C.accent6 },
  ] });
  card(s, { x: 8.84, y: 1.75, w: 3.9, h: 1.75, fill: C.text2, head: "Cầu nối: Hybrid Centrality", headColor: C.accent2, body: [
    { t: "HC = α·PageRank + (1−α)·điểm XAI", c: C.background1 },
    { t: "Độ đo: Spearman với xG + xA theo (trận, đội)", c: C.accent6 },
    { t: "α chọn định lượng trên tập validation", c: C.accent6 },
  ] });
  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 3.65, w: 12.15, h: 0.72, fill: { color: "FBF3DD" }, line: { color: C.accent2, width: 0.75 }, rectRadius: 0.06, objectName: "def-box" });
  s.addText([
    { text: "Possession: ", options: { bold: true, color: C.accent2, fontSize: 11 } },
    { text: "chuỗi hành động liên tục của một đội khi giữ bóng (lọc ≥ 3 sự kiện, ≥ 1 đường chuyền); mỗi possession là một mẫu dữ liệu.", options: { color: C.text1, fontSize: 11, breakLine: true } },
    { text: "Đầu vào: ", options: { bold: true, color: C.accent2, fontSize: 11 } },
    { text: "dữ liệu sự kiện StatsBomb của một trận  →  ", options: { color: C.text1, fontSize: 11 } },
    { text: "Đầu ra: ", options: { bold: true, color: C.accent2, fontSize: 11 } },
    { text: "xác suất ŷ cho mỗi possession, trọng số w_e cho mỗi đường chuyền, điểm HC(p) xếp hạng cầu thủ trong mỗi đội-trận.", options: { color: C.text1, fontSize: 11 } },
  ], { x: 0.8, y: 3.7, w: 11.8, h: 0.62, margin: 0, isTextBox: true, valign: "middle", objectName: "def-text" });
  const rq = [
    ["RQ1", "GNN dự đoán possession → cú sút tốt đến đâu so với các baseline xT và VAEP-lite?", "Benchmark 4 mô hình trên cùng 880 possession test, 3 seed, kèm ablation."],
    ["RQ2", "Lời giải thích của GNNExplainer có ý nghĩa hơn ngẫu nhiên và có ổn định không?", "Fidelity, sparsity, stability so với mask ngẫu nhiên; kiểm định ghép cặp."],
    ["RQ3", "Hybrid Centrality có tốt hơn centrality thuần không, α* bằng bao nhiêu, và có chuyển giao sang giải đấu khác?", "Grid search α trên validation; kiểm định ghép cặp trên test; kiểm tra trên World Cup 2022 không tinh chỉnh."],
  ];
  rq.forEach((r, i) => {
    const y = 4.52 + i * 0.76;
    s.addShape(pres.ShapeType.roundRect, { x: 0.6, y, w: 12.15, h: 0.68, fill: { color: C.background2 }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.06, objectName: "rq-box" });
    s.addText(r[0], { x: 0.8, y: y + 0.04, w: 0.9, h: 0.6, fontSize: 16, bold: true, color: C.accent1, margin: 0, isTextBox: true, valign: "middle", objectName: "rq-id" });
    s.addText(r[1], { x: 1.75, y: y + 0.04, w: 7.3, h: 0.6, fontSize: 12, bold: true, color: C.text2, margin: 0, isTextBox: true, valign: "middle", objectName: "rq-q" });
    s.addText(r[2], { x: 9.2, y: y + 0.04, w: 3.4, h: 0.6, fontSize: 10, color: C.accent4, margin: 0, isTextBox: true, valign: "middle", objectName: "rq-how" });
  });
}

// =====================================================================
// 6. ĐÓNG GÓP
// =====================================================================
{
  const s = content("Đóng góp của đồ án", "Bốn đóng góp chính, tất cả đều tái lập được bằng một chuỗi lệnh", {
    notes: "Bốn đóng góp: pipeline tái lập, phát hiện rò rỉ nhãn, benchmark có ablation, và chỉ số HC với quy trình chọn α định lượng cùng kiểm tra tổng quát hoá.",
  });
  const cs = [
    ["01", "Pipeline hoàn chỉnh, tái lập được", "Từ dữ liệu thô StatsBomb đến đồ thị possession, GNN, giải thích và HC; seed cố định, chia theo trận; package Python với 47 kiểm thử pytest; chạy lại toàn bộ bằng scripts 01 → 10.", C.accent3],
    ["02", "Phát hiện và khắc phục rò rỉ nhãn", "Nếu chỉ cắt possession trước cú sút, riêng đặc trưng \"hành động cuối thất bại?\" đã cho AUC 0.906. Đề xuất cắt đối xứng để hai lớp cùng kết thúc bằng hành động thành công.", C.accent5],
    ["03", "Benchmark 4 mô hình có ablation", "xT, VAEP-lite, GCN, GAT trên cùng tập possession test; 3 seed cho GNN; ablation đặc trưng cạnh và đặc trưng đồ thị; báo cáo trung thực cả chỗ GNN chưa vượt baseline.", C.accent1],
    ["04", "Hybrid Centrality với quy trình chọn α định lượng", "Grid search α trên validation theo Spearman với xG + xA; kiểm định ghép cặp (bootstrap, Wilcoxon) so với centrality thuần và hai đối chứng; kiểm tra tổng quát hoá trên World Cup 2022 không tinh chỉnh.", C.accent2],
  ];
  cs.forEach((c, i) => {
    const x = 0.6 + (i % 2) * 6.2, y = 1.75 + Math.floor(i / 2) * 2.5;
    s.addShape(pres.ShapeType.roundRect, { x, y, w: 5.95, h: 2.3, fill: { color: C.background2 }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.08, objectName: "contrib" });
    s.addText(c[0], { x: x + 0.2, y: y + 0.15, w: 1.0, h: 0.7, fontSize: 30, bold: true, color: c[3], margin: 0, isTextBox: true, objectName: "contrib-num" });
    s.addText(c[1], { x: x + 1.2, y: y + 0.2, w: 4.55, h: 0.6, fontSize: 13.5, bold: true, color: C.text2, margin: 0, isTextBox: true, valign: "top", objectName: "contrib-title" });
    s.addText(c[2], { x: x + 0.2, y: y + 0.95, w: 5.55, h: 1.25, fontSize: 11, color: C.text1, margin: 0, isTextBox: true, valign: "top", objectName: "contrib-body" });
  });
}

// =====================================================================
// 7. TIẾN ĐỘ
// =====================================================================
{
  const s = content("Tiến độ thực hiện", "Lộ trình theo tuần: mỗi báo cáo tiến độ hoàn thành một bước của pipeline", {
    notes: "Tóm tắt các mốc: góp ý 11/08 định hình hai bài toán con; 01/09 đề xuất HC và danh sách baseline; 12–19/09 chốt quy trình chọn α định lượng và thay EPV bằng xT; 04/10 tiền xử lý và xT; 11/10 mạng chuyền bóng, chọn PageRank; 23/10 đồ thị possession, VAEP-lite và sửa rò rỉ nhãn; sau đó GNN, giải thích, HC và kiểm tra trên World Cup 2022 được tổng hợp trong báo cáo tổng kết.",
  });
  const ms = [
    ["11/08", "Góp ý giảng viên", "Tách 2 bài toán con, 2 bộ độ đo riêng"],
    ["01/09", "Đề xuất HC", "Công thức Hybrid Centrality; 5 baseline, 2 bộ dữ liệu"],
    ["12–19/09", "Chốt phương pháp", "α chọn định lượng, 2 giai đoạn; xT thay EPV; khung code 5 hàm"],
    ["04/10", "Tiền xử lý + xT", "5/5 hàm; Euro 2024: 7,180 possession; baseline xT"],
    ["11/10", "Mạng chuyền bóng", "102 mạng, 5 centrality; chọn PageRank cho Bước 1"],
    ["23/10", "Đồ thị + VAEP-lite", "6,753 đồ thị PyG; VAEP-lite; phát hiện và sửa rò rỉ nhãn"],
    ["Tổng kết", "GNN → XAI → HC", "GCN/GAT 3 seed; GNNExplainer; α* = 0; World Cup 2022"],
  ];
  const x0 = 0.6, gap = 1.75;
  s.addShape(pres.ShapeType.line, { x: x0 + 0.3, y: 3.05, w: gap * 6, h: 0, line: { color: C.accent6, width: 2 }, objectName: "tl-line" });
  ms.forEach((m, i) => {
    const x = x0 + i * gap;
    const last = i === ms.length - 1;
    s.addShape(pres.ShapeType.ellipse, { x: x + 0.12, y: 2.87, w: 0.36, h: 0.36, fill: { color: last ? C.accent2 : C.accent1 }, line: { color: C.background1, width: 2 }, objectName: "tl-dot" });
    s.addText(m[0], { x: x - 0.2, y: 2.35, w: 1.0, h: 0.4, fontSize: 12, bold: true, color: C.text2, align: "center", margin: 0, isTextBox: true, objectName: "tl-date" });
    s.addShape(pres.ShapeType.roundRect, { x, y: 3.45, w: 1.6, h: 2.5, fill: { color: last ? C.text2 : C.background2 }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.06, objectName: "tl-card" });
    s.addText(m[1], { x: x + 0.12, y: 3.55, w: 1.36, h: 0.75, fontSize: 11.5, bold: true, color: last ? C.accent2 : C.text2, margin: 0, isTextBox: true, valign: "top", objectName: "tl-title" });
    s.addText(m[2], { x: x + 0.12, y: 4.3, w: 1.36, h: 1.55, fontSize: 10, color: last ? C.accent6 : C.text1, margin: 0, isTextBox: true, valign: "top", objectName: "tl-body" });
  });
  s.addText("Mọi báo cáo tiến độ đều gồm phần trả lời góp ý của giảng viên tuần trước, nội dung đã làm, và nội dung xin ý kiến cho tuần sau.", { x: 0.6, y: 6.25, w: 12.1, h: 0.4, fontSize: 11, italic: true, color: C.accent4, margin: 0, isTextBox: true, objectName: "tl-note" });
}

// =====================================================================
// 8. SECTION: LÝ THUYẾT
// =====================================================================
pres.addSection({ title: "Cơ sở lý thuyết" });
section("01", "Cơ sở lý thuyết", "Mô hình định giá hành động · Mạng chuyền bóng và centrality · GNN và XAI cho GNN");

// =====================================================================
// 9. xT & VAEP
// =====================================================================
{
  const s = content("Cơ sở lý thuyết · Định giá hành động", "Hai baseline: xT thuần vị trí, không học từ nhãn; VAEP-lite học từ chuỗi hành động", {
    notes: "xT là mô hình Markov trên lưới 12×8, chỉ cần toạ độ nên là mốc tối thiểu. VAEP-lite là bản rút gọn của VAEP: HistGradientBoosting dự đoán xác suất có cú sút trong 10 hành động tiếp theo. EPV cần dữ liệu tracking nên được thay bằng xT theo thống nhất với thầy ở báo cáo 12/09 và 19/09.",
  });
  card(s, { x: 0.6, y: 1.75, w: 5.95, h: 2.95, head: "Expected Threat – xT (Singh, 2019)", headColor: C.accent1, body: [
    { t: "xT(z) = s(z)·g(z) + m(z) · Σ T(z→z') · xT(z')", b: true, size: 13 },
    "s(z): xác suất sút; g(z): xác suất ghi bàn khi sút; m(z): xác suất di chuyển bóng; T: ma trận chuyển ô. Lưới 12 × 8 ô, giải lặp 50 vòng.",
    "Giá trị một đường chuyền / carry: ΔxT = xT(ô đến) − xT(ô đi).",
    "Điểm possession = xT lớn nhất bóng đi qua trước điểm cắt (xt_max); đóng góp cầu thủ = Σ ΔxT.",
    { t: "Không học tham số từ nhãn nên là mốc tối thiểu cho mọi mô hình học máy.", i: true, c: C.accent4 },
  ] });
  card(s, { x: 6.8, y: 1.75, w: 5.95, h: 2.95, head: "VAEP (Decroos et al., KDD 2019) → VAEP-lite", headColor: C.accent3, body: [
    { t: "V(a) = P(sút | sau a) − P(sút | trước a)", b: true, size: 13 },
    "HistGradientBoosting ước lượng P(đội có cú sút trong 10 hành động kế tiếp) từ loại hành động, toạ độ, khoảng cách và góc tới khung thành, áp lực, thời điểm và ngữ cảnh 2 hành động trước.",
    "Điểm possession = Σ V(a) (vaep_sum, chọn vì AUC-PR validation cao hơn vaep_max).",
    { t: "Khác bản gốc: nhãn là cú sút thay vì bàn thắng (Euro 2024 chỉ có 95 bàn), không mô hình hoá phòng ngự.", i: true, c: C.accent4 },
  ] });
  card(s, { x: 0.6, y: 4.95, w: 12.15, h: 1.5, fill: "FBF3DD", line: { color: C.accent2, width: 0.75 }, head: "Hai quyết định đã thống nhất với giảng viên", headColor: C.accent2, body: [
    "EPV (Fernández, Bornn & Cervone, 2019) cần dữ liệu tracking liên tục, StatsBomb chỉ có event data → thay bằng xT làm baseline trước 2020 (báo cáo 12/09, 19/09). TacticAI (Wang et al., 2024) chỉ dùng tham khảo cách biểu diễn đồ thị, không làm baseline số liệu vì khác bài toán.",
  ], bodySize: 11 });
}

// =====================================================================
// 10. GNN & XAI
// =====================================================================
{
  const s = content("Cơ sở lý thuyết · GNN và XAI cho GNN", "GCN và GATv2 để phân loại đồ thị; GNNExplainer để tìm cạnh quyết định dự đoán", {
    notes: "GCN lấy trung bình có chuẩn hoá của láng giềng, chỉ dùng cấu trúc. GATv2 học trọng số chú ý cho từng cạnh và cho phép đưa đặc trưng cạnh vào. GNNExplainer tối ưu một mask cạnh để tối đa hoá thông tin tương hỗ với dự đoán. Bốn độ đo giải thích theo khung của Yuan et al. 2022 và Agarwal et al. 2023.",
  });
  card(s, { x: 0.6, y: 1.75, w: 3.9, h: 2.45, head: "GCN (Kipf & Welling, 2017)", headColor: C.accent3, body: [
    "Cập nhật biểu diễn đỉnh bằng trung bình có chuẩn hoá của láng giềng.",
    "Chỉ dùng cấu trúc và trọng số cạnh (số đường chuyền); không dùng đặc trưng cạnh.",
    { t: "Vai trò: baseline GNN.", b: true },
  ] });
  card(s, { x: 4.72, y: 1.75, w: 3.9, h: 2.45, head: "GAT / GATv2 (Veličković 2018; Brody 2022)", headColor: C.accent1, body: [
    "Học trọng số chú ý riêng cho từng cạnh; GATv2 sửa hạn chế chú ý tĩnh của GAT.",
    "Cho phép đưa 9 đặc trưng cạnh vào tính toán (edge_dim).",
    { t: "Vai trò: mô hình chính.", b: true },
  ] });
  card(s, { x: 8.84, y: 1.75, w: 3.9, h: 2.45, head: "Phân loại đồ thị", headColor: C.text2, body: [
    "Biểu diễn đỉnh sau L tầng được gộp (readout) thành vector đồ thị rồi đưa qua MLP.",
    "Đồ thị possession rất nhỏ (5 đỉnh, 6 cạnh) nên cần readout mean ‖ max và đặc trưng mức đồ thị.",
  ] });
  card(s, { x: 0.6, y: 4.4, w: 5.95, h: 2.25, head: "GNNExplainer (Ying et al., NeurIPS 2019)", headColor: C.accent2, body: [
    "Tìm mask cạnh M ∈ [0,1]^E tối đa hoá thông tin tương hỗ giữa dự đoán và đồ thị con được giữ lại, kèm chính quy hoá kích thước và entropy của mask.",
    "Đầu ra mỗi possession: trọng số cạnh w_e (chuẩn hoá tổng = 1) và xác suất ŷ.",
    { t: "PGExplainer (Luo et al., 2020) là hướng so sánh tiếp theo.", i: true, c: C.accent4 },
  ] });
  card(s, { x: 6.8, y: 4.4, w: 5.95, h: 2.25, head: "Độ đo chất lượng giải thích (Yuan 2022; Agarwal 2023)", headColor: C.accent2, body: [
    { t: "Fidelity+ (↑): xoá top-k cạnh quan trọng, dự đoán thay đổi bao nhiêu.", b: false },
    "Fidelity− (↓): chỉ giữ top-k cạnh, dự đoán giữ được bao nhiêu.",
    "Sparsity: tỉ lệ khối lượng mask nằm trong top-k.",
    "Stability: Spearman giữa mask gốc và mask khi nhiễu nhẹ đặc trưng đỉnh.",
  ] });
}

// =====================================================================
// 11. DỮ LIỆU
// =====================================================================
pres.addSection({ title: "Dữ liệu" });
{
  const s = content("Dữ liệu và tiền xử lý", "StatsBomb Open Data – UEFA Euro 2024: 51 trận, 7,180 possession, chia theo trận", {
    notes: "Dữ liệu sự kiện StatsBomb Euro 2024. Pipeline tiền xử lý 5 hàm. Nhãn chính là cú sút vì bàn thắng chỉ chiếm 1.3%, đã xin ý kiến thầy ở báo cáo 04/10. Chia train/val/test theo trận để possession cùng trận không rơi vào hai tập.",
  });
  const stats = [["51", "trận đấu"], ["187,924", "sự kiện sau tiền xử lý"], ["7,180", "possession hợp lệ (≥ 3 sự kiện, ≥ 1 đường chuyền)"], ["15.7%", "dẫn đến cú sút (1,125); bàn thắng chỉ 95 (1.3%)"]];
  stats.forEach((st, i) => stat(s, { x: 0.6 + i * 3.075, y: 1.75, w: 2.9, h: 1.3, value: st[0], label: st[1], color: i === 3 ? C.accent2 : C.text2, valueSize: 30 }));
  card(s, { x: 0.6, y: 3.3, w: 5.95, h: 3.35, head: "Pipeline tiền xử lý 5 hàm (báo cáo 19/09, 04/10)", body: [
    { t: "extract_events(): tải và cache sự kiện theo trận qua statsbombpy.", b: false },
    "normalize_coordinates(): toạ độ về [0,1] (hệ 120 × 80), khoảng cách và góc tới khung thành.",
    "handle_missing_values(): theo ngữ nghĩa StatsBomb (pass_outcome rỗng = thành công; toạ độ kết thúc thiếu lấy từ sự kiện kế tiếp).",
    "label_target(): gom theo (trận, possession); y = 1 nếu đội giữ bóng có cú sút; tính điểm cắt đặc trưng.",
    "split_by_match(): 70 / 15 / 15 theo trận, seed 42.",
  ], bodySize: 11 });
  table(s, [
    ["Tập", "Số trận", "Possession", "Tỉ lệ có sút"],
    ["Train", "36", "5,102", "16.2%"],
    ["Validation", "8", "1,141", "13.7%"],
    ["Test", "7", "937", "15.3%"],
  ], { x: 6.8, y: 3.3, w: 5.95, colW: [1.7, 1.2, 1.5, 1.55], fontSize: 11.5, rowH: 0.36 });
  card(s, { x: 6.8, y: 4.95, w: 5.95, h: 1.7, head: "Vì sao chọn Euro 2024", body: [
    "Đủ lớn nhưng vẫn chạy được trên CPU máy cá nhân; có sẵn dữ liệu 360 dự phòng.",
    "Cùng cấp độ giải quốc tế với FIFA World Cup 2022, giải dùng để kiểm tra tổng quát hoá.",
  ], bodySize: 11 });
}

// =====================================================================
// 12. RÒ RỈ NHÃN
// =====================================================================
{
  const s = content("Phát hiện quan trọng về dữ liệu", "Rò rỉ nhãn qua cách possession kết thúc, và cách sửa bằng cắt đối xứng", {
    notes: "Lần chạy đầu VAEP-lite đạt AUC 0.983, cao bất thường. Nguyên nhân: possession không sút hầu như luôn kết thúc bằng hành động thất bại, còn possession có sút bị cắt ngay sau hành động thành công. Mô hình học cách possession kết thúc. Cách sửa: cắt đối xứng, cả hai lớp chỉ giữ tới hành động thành công cuối cùng. Sau sửa, đặc trưng rò rỉ chỉ còn AUC 0.50.",
  });
  stat(s, { x: 0.6, y: 1.75, w: 2.4, h: 1.3, value: "0.906", label: "AUC chỉ với đặc trưng \"hành động cuối thất bại?\" (cắt cũ)", color: C.accent5, valueSize: 30 });
  stat(s, { x: 3.15, y: 1.75, w: 2.4, h: 1.3, value: "0.500", label: "AUC của cùng đặc trưng sau khi cắt đối xứng", color: C.accent1, valueSize: 30 });
  card(s, { x: 0.6, y: 3.3, w: 4.95, h: 3.35, head: "Chuyện gì đã xảy ra", headColor: C.accent5, body: [
    { t: "Triệu chứng: VAEP-lite đạt AUC-ROC 0.983 / AUC-PR 0.937 trên test ở lần chạy đầu.", b: true },
    "Cắt cũ chỉ bỏ cú sút: possession không sút kết thúc bằng hành động thất bại ở 89.2% trường hợp, possession có sút chỉ 7.9%.",
    "Mô hình học \"possession kết thúc gọn gàng là possession có sút\" thay vì nội dung pha bóng.",
    { t: "Cách sửa: với cả hai lớp, chỉ giữ sự kiện tới hành động thành công cuối cùng (cột cut_index, tuỳ chọn preprocess.symmetric_cut). Mọi nơi lấy đặc trưng dùng chung điểm cắt này.", b: true, c: C.accent1 },
  ], bodySize: 10.5 });
  table(s, [
    ["Chỉ tiêu (test)", "Cắt trước cú sút (cũ)", "Cắt đối xứng (mới)"],
    ["% possession không sút kết thúc bằng thất bại", "89.2%", { t: "0.0%", b: true }],
    ["% possession có sút kết thúc bằng thất bại", "7.9%", { t: "0.0%", b: true }],
    ["AUC chỉ dùng \"hành động cuối thất bại?\"", { t: "0.906", c: C.accent5, b: true }, { t: "0.500", c: C.accent1, b: true }],
    ["AUC chỉ dùng toạ độ x của hành động cuối", "0.781", "0.842"],
    ["xT – AUC-ROC / AUC-PR", "0.802 / 0.327", "0.875 / 0.493"],
    ["VAEP-lite – AUC-ROC / AUC-PR", "0.983 / 0.937", "0.928 / 0.769"],
  ], { x: 5.8, y: 1.75, w: 6.95, colW: [3.35, 1.8, 1.8], fontSize: 10.5, rowH: 0.42 });
  card(s, { x: 5.8, y: 4.85, w: 6.95, h: 1.8, head: "Hệ quả", body: [
    "VAEP-lite giảm về mức hợp lý; xT lại tăng vì cách cắt cũ làm lệch vị trí cuối của possession có sút. Vị trí hành động cuối vẫn mang thông tin (AUC 0.84) nhưng đó là thông tin hợp lệ: bóng đã vào vùng nguy hiểm.",
    "Cái giá: 314 possession trở thành rỗng (273 âm, 41 dương). Kiểm chứng tái lập bằng scripts/check_cut_leak.py → outputs/leak_check.csv.",
  ], bodySize: 10.5 });
}

// =====================================================================
// 13. ĐỒ THỊ POSSESSION
// =====================================================================
{
  const s = content("Biểu diễn dữ liệu", "Mỗi possession là một đồ thị có hướng nhỏ: 18 đặc trưng đỉnh, 9 đặc trưng cạnh, 17 đặc trưng đồ thị", {
    notes: "Mỗi possession thành một đồ thị PyTorch Geometric cho bài toán phân loại đồ thị. Đồ thị rất nhỏ, trung bình 5 cầu thủ và 6 cạnh, khác hẳn mạng chuyền bóng cả trận. 427 possession bị bỏ vì không còn đường chuyền hợp lệ sau khi cắt; mọi mô hình được so trên cùng 880 possession test có đồ thị.",
  });
  card(s, { x: 0.6, y: 1.75, w: 3.9, h: 2.2, head: "Đỉnh · 18 đặc trưng", headColor: C.accent1, body: [
    "Cầu thủ đội giữ bóng có chạm bóng hoặc nhận chuyền.",
    "Vị trí TB / đầu / cuối / xa nhất, số chạm, chuyền đi – đến, carry, quãng tiến bóng, tỉ lệ bị pressing, thứ tự tham gia, tỉ lệ chuyền thành công, khoảng cách tới khung thành, one-hot GK/DEF/MID/FWD.",
  ], bodySize: 10.5 });
  card(s, { x: 4.72, y: 1.75, w: 3.9, h: 2.2, head: "Cạnh · 9 đặc trưng", headColor: C.accent3, body: [
    "Passer → recipient, gộp các đường chuyền lặp giữa cùng một cặp.",
    "Số đường chuyền (cũng là trọng số cạnh cho GCN), tỉ lệ thành công, độ dài, độ tiến lên, điểm đầu và điểm đến trung bình, tỉ lệ bị pressing.",
  ], bodySize: 10.5 });
  card(s, { x: 8.84, y: 1.75, w: 3.9, h: 2.2, head: "Đồ thị · 17 đặc trưng", headColor: C.accent2, body: [
    "Vị trí bắt đầu, số sự kiện, thời lượng, số đường chuyền, số cầu thủ, tỉ lệ chuyền thành công, hiệp đấu, one-hot kiểu tình huống (đá phạt, phạt góc, phản công…).",
    "Lưu kèm player_ids, match_id, possession để truy ngược trọng số giải thích về cầu thủ.",
  ], bodySize: 10.5 });
  table(s, [
    ["Tập", "Số đồ thị", "Tỉ lệ có sút", "Số đỉnh TB", "Số cạnh TB", "Bỏ qua"],
    ["Train", "4,794", "16.5%", "5.05", "6.07", "308"],
    ["Validation", "1,079", "13.9%", "4.83", "5.47", "62"],
    ["Test", { t: "880", b: true }, "15.7%", "5.19", "6.46", "57"],
  ], { x: 0.6, y: 4.2, w: 7.2, colW: [1.5, 1.2, 1.3, 1.1, 1.1, 1.0], fontSize: 11, rowH: 0.36 });
  bullets(s, [
    "Đồ thị possession nhỏ (5 đỉnh, 6 cạnh) khác hẳn mạng cả trận (15 cầu thủ, 117 cạnh) → readout mean ‖ max + đặc trưng đồ thị.",
    "Chuẩn hoá z-score fit trên tập train lúc huấn luyện, không rò thông tin từ val/test.",
    "Mọi phương pháp được so sánh trên cùng 880 possession test có đồ thị.",
  ], { x: 0.6, y: 5.75, w: 7.2, h: 1.0, fontSize: 10.5, after: 2 });
  img(s, path.join(HERE, "media23/image2.png"), { x: 8.1, y: 4.1, w: 4.65, h: 2.35 });
  caption(s, "Đồ thị possession dẫn đến bàn mở tỉ số của Tây Ban Nha, chung kết Euro 2024 (8 đỉnh, 10 cạnh).", { x: 8.1, y: 6.45, w: 4.65, h: 0.4, fontSize: 9 });
}

// =====================================================================
// 14. SECTION: PHƯƠNG PHÁP
// =====================================================================
pres.addSection({ title: "Phương pháp" });
section("02", "Phương pháp", "Quy trình 5 bước · Kiến trúc và huấn luyện GNN · Giải thích theo lô · Hybrid Centrality và quy trình chọn α");

// =====================================================================
// 15. QUY TRÌNH 5 BƯỚC
// =====================================================================
{
  const s = content("Phương pháp · Tổng quan", "Quy trình 5 bước nối bài toán dự đoán với bài toán đánh giá cầu thủ", {
    notes: "Bước 1 tính centrality truyền thống. Bước 2 huấn luyện GNN dự đoán possession dẫn đến cú sút. Bước 3 GNNExplainer cho trọng số cạnh. Bước 4 tổng hợp trọng số về cầu thủ thành điểm XAI. Bước 5 kết hợp thành Hybrid Centrality, α chọn trên validation.",
  });
  const steps = [
    ["1", "Centrality truyền thống", "Mạng chuyền bóng cả trận; 5 centrality; chọn PageRank; chuẩn hoá min-max nội bộ đội → C_norm(p)", C.accent3],
    ["2", "Mô hình dự đoán", "GCN / GATv2 phân loại possession → cú sút; đối sánh xT, VAEP-lite trên cùng tập test", C.accent1],
    ["3", "Giải thích", "GNNExplainer cho mọi possession → trọng số cạnh w_e (Σ = 1) và xác suất ŷ_s", C.accent2],
    ["4", "Điểm XAI của cầu thủ", "XAI_raw(p) = Σ_s ŷ_s · Σ_{e ∈ E_p(s)} w_e; chuẩn hoá nội bộ đội → XAI_norm(p)", C.accent2],
    ["5", "Hybrid Centrality", "HC_α = α·C_norm + (1−α)·XAI_norm; α chọn trên validation; đánh giá trên test và World Cup 2022", C.text2],
  ];
  steps.forEach((st, i) => {
    const x = 0.6 + i * 2.47;
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.85, w: 2.25, h: 2.9, fill: { color: C.background2 }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.08, objectName: "step" });
    s.addShape(pres.ShapeType.ellipse, { x: x + 0.15, y: 2.0, w: 0.55, h: 0.55, fill: { color: st[3] }, line: { color: st[3], width: 0 }, objectName: "step-dot" });
    s.addText(st[0], { x: x + 0.15, y: 2.0, w: 0.55, h: 0.55, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "step-num" });
    s.addText(st[1], { x: x + 0.15, y: 2.7, w: 1.95, h: 0.6, fontSize: 12.5, bold: true, color: C.text2, margin: 0, isTextBox: true, valign: "top", objectName: "step-title" });
    s.addText(st[2], { x: x + 0.15, y: 3.3, w: 1.95, h: 1.4, fontSize: 10.5, color: C.text1, margin: 0, isTextBox: true, valign: "top", objectName: "step-body" });
    if (i < steps.length - 1) arrow(s, { x: x + 2.27, y: 3.4, w: 0.18, h: 0.28 });
  });
  card(s, { x: 0.6, y: 5.05, w: 12.15, h: 1.3, fill: "FBF3DD", line: { color: C.accent2, width: 0.75 }, head: "Cách đánh giá xuyên suốt", headColor: C.accent2, body: [
    "Bài toán dự đoán: AUC-ROC, AUC-PR, F1 trên test (3 seed). Bài toán giải thích: fidelity, sparsity, stability so với mask ngẫu nhiên. Chỉ số HC: Spearman với xG + xA tính riêng từng (trận, đội) rồi lấy trung bình; lọc cầu thủ thi đấu dưới 30 phút.",
  ], bodySize: 11 });
}

// =====================================================================
// 16. KIẾN TRÚC GNN
// =====================================================================
{
  const s = content("Phương pháp · Mô hình dự đoán", "Một khung GraphClassifier dùng chung cho GCN và GATv2, huấn luyện 3 seed trên CPU", {
    notes: "Hai kiến trúc dùng chung khung: 3 tầng tích chập đồ thị ẩn 64, BatchNorm, ReLU, Dropout 0.2, readout mean pool nối max pool nối đặc trưng đồ thị rồi MLP. GCN không dùng đặc trưng cạnh; GAT dùng GATv2Conv 4 đầu với edge_dim 9. Huấn luyện bằng BCE có pos_weight, Adam, dừng sớm theo AUC-PR validation, 3 seed.",
  });
  // architecture flow
  const boxes = [
    ["Đồ thị possession", "18 đặc trưng đỉnh\n9 đặc trưng cạnh\n17 đặc trưng u", C.background2, C.text2],
    ["3 × Conv", "GCNConv hoặc GATv2Conv\nẩn 64 · BatchNorm\nReLU · Dropout 0.2", C.text2, C.background1],
    ["Readout", "mean pool ‖ max pool ‖ u", C.accent3, C.background1],
    ["MLP", "→ 1 logit\nŷ = P(có cú sút)", C.accent2, C.background1],
  ];
  const bw = 2.55, bx0 = 0.6, bgap = 0.65;
  boxes.forEach((b, i) => {
    const x = bx0 + i * (bw + bgap);
    s.addShape(pres.ShapeType.roundRect, { x, y: 1.85, w: bw, h: 1.5, fill: { color: b[2] }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.08, objectName: "arch-box" });
    s.addText(b[0], { x: x + 0.15, y: 1.92, w: bw - 0.3, h: 0.38, fontSize: 13, bold: true, color: b[3], margin: 0, isTextBox: true, objectName: "arch-title" });
    s.addText(b[1], { x: x + 0.15, y: 2.3, w: bw - 0.3, h: 1.0, fontSize: 10.5, color: b[3], margin: 0, isTextBox: true, valign: "top", objectName: "arch-body" });
    if (i < boxes.length - 1) arrow(s, { x: x + bw + 0.15, y: 2.45, w: 0.35, h: 0.3 });
  });
  card(s, { x: 0.6, y: 3.6, w: 5.95, h: 3.05, head: "Hai kiến trúc", body: [
    { t: "GCN – baseline GNN", b: true, c: C.accent3 },
    "GCNConv thuần cấu trúc; trọng số cạnh = số đường chuyền; không dùng 9 đặc trưng cạnh.",
    { t: "GAT – mô hình chính", b: true, c: C.accent1 },
    "GATv2Conv, 4 đầu chú ý, edge_dim = 9 để khai thác đặc trưng cạnh (tỉ lệ thành công, độ tiến lên, áp lực…).",
    { t: "Ablation (seed 42): GAT không u, GAT không edge_attr.", i: true, c: C.accent4 },
  ], bodySize: 11 });
  card(s, { x: 6.8, y: 3.6, w: 5.95, h: 3.05, head: "Huấn luyện", body: [
    "Đặc trưng z-score theo thống kê tập train.",
    "Loss BCEWithLogits có pos_weight để bù lệch lớp (≈ 16% dương).",
    "Adam, lr 10⁻³, weight decay 5·10⁻⁴, batch 64, tối đa 60 epoch.",
    "Dừng sớm theo AUC-PR trên validation (patience 10); ngưỡng phân loại = ngưỡng tối đa F1 trên validation.",
    "3 seed (42, 43, 44), báo cáo trung bình ± độ lệch chuẩn. Toàn bộ chạy trên CPU.",
  ], bodySize: 11 });
}

// =====================================================================
// 17. GNNEXPLAINER THEO LÔ
// =====================================================================
{
  const s = content("Phương pháp · Giải thích", "Giải thích gần 7,000 possession theo lô, và lỗi hàm mục tiêu suýt làm explainer trông vô dụng", {
    notes: "Để giải thích 6,753 possession trên CPU, nhóm chạy GNNExplainer theo lô 64 đồ thị, nhanh gần 30 lần. Nhưng loss dự đoán lấy trung bình theo đồ thị còn phạt kích thước mask lấy tổng trên mọi cạnh của lô, nên phạt mạnh gấp 64 lần, mask co về gần đều. Nhóm sửa bằng cách chia hệ số phạt cho số đồ thị trong lô và kiểm chứng trên 48 đồ thị test.",
  });
  card(s, { x: 0.6, y: 1.75, w: 5.95, h: 2.55, head: "Vấn đề khi gộp nhiều đồ thị vào một lô", headColor: C.accent5, body: [
    "Giải thích theo lô 64 đồ thị nhanh gần 30 lần so với từng đồ thị, cần thiết để chạy 6,753 possession trên CPU.",
    "Nhưng trong torch_geometric.explain: loss dự đoán lấy trung bình theo đồ thị, còn số hạng phạt kích thước mask lấy tổng trên mọi cạnh của lô.",
    { t: "Với lô 64 đồ thị, mức phạt mạnh gấp 64 lần → mask co về gần đều, explainer trông như vô dụng.", b: true },
  ], bodySize: 10.5 });
  card(s, { x: 0.6, y: 4.45, w: 5.95, h: 2.2, head: "Cách sửa và cách chọn siêu tham số", headColor: C.accent1, body: [
    { t: "Chia hệ số edge_size cho số đồ thị trong lô (explain_batch); kiểm chứng bằng scripts/check_batched_explainer.py.", b: true },
    "Siêu tham số dò trên 256 đồ thị validation theo tiêu chí fidelity+ − fidelity−, không nhìn test: lr = 0.05, 100 epoch, edge_size = 0.05 (GAT).",
    "Độ đo trên test với top-k = 30% cạnh, luôn so với mask ngẫu nhiên.",
  ], bodySize: 10.5 });
  table(s, [
    ["Chế độ (48 đồ thị test, GAT)", "Sparsity top-30%", "max / min w_e", "Thời gian"],
    ["Giải thích đơn lẻ từng đồ thị", "0.82", "71.2", "81.8 s"],
    [{ t: "Theo lô, đã sửa (edge_size / B)", b: true }, { t: "0.74", b: true }, { t: "42.4", b: true }, { t: "2.9 s", b: true }],
    ["Theo lô, chưa sửa (tổng theo lô)", { t: "0.49", c: C.accent5 }, { t: "1.11", c: C.accent5 }, "2.7 s"],
  ], { x: 6.8, y: 1.75, w: 5.95, colW: [2.75, 1.15, 1.05, 1.0], fontSize: 10.5, rowH: 0.45, highlightRows: [2] });
  stat(s, { x: 6.8, y: 3.75, w: 2.85, h: 1.25, value: "29×", label: "nhanh hơn khi giải thích theo lô, chất lượng mask gần với giải thích đơn lẻ", color: C.accent1, valueSize: 30 });
  stat(s, { x: 9.9, y: 3.75, w: 2.85, h: 1.25, value: "10 phút", label: "giải thích toàn bộ 6,753 possession bằng GAT trên CPU (GCN: 14 phút)", color: C.text2, valueSize: 26 });
  card(s, { x: 6.8, y: 5.2, w: 5.95, h: 1.45, fill: "FBF3DD", line: { color: C.accent2, width: 0.75 }, head: "Bài học", headColor: C.accent2, body: [
    "Mọi độ đo giải thích cần được đối chiếu với giải thích đơn lẻ trên một mẫu nhỏ trước khi chạy đại trà. Nhóm đã bổ sung kiểm tra này vào quy trình.",
  ], bodySize: 10.5 });
}

// =====================================================================
// 18. HYBRID CENTRALITY & α
// =====================================================================
{
  const s = content("Phương pháp · Hybrid Centrality", "Công thức ba bước và quy trình chọn α hoàn toàn định lượng, tái lập được", {
    notes: "Ba công thức. α được chọn bằng grid search trên validation để tối đa Spearman với xG + xA, theo góp ý của thầy ở báo cáo 12/09 và 19/09: đối chiếu định tính với chuyên môn chỉ là bước kiểm tra sau cùng, không dùng để chỉnh α. HC được kiểm định ghép cặp theo đội-trận với bootstrap và Wilcoxon.",
  });
  const f = [
    ["Bước 1", "C_norm(p) = minmax_T ( PageRank(p) )", "Centrality của cầu thủ p, chuẩn hoá min-max trong nội bộ đội T của trận đó", C.accent3],
    ["Bước 2 – 4", "XAI_raw(p) = Σ_{s ∈ S_p}  ŷ_s · Σ_{e ∈ E_p(s)}  w_e      →   XAI_norm(p) = minmax_T ( XAI_raw(p) )", "S_p: possession p tham gia; ŷ_s: xác suất GNN; E_p(s): cạnh có p là người chuyền hoặc nhận; w_e: trọng số GNNExplainer (Σ = 1)", C.accent2],
    ["Bước 5", "HC_α(p) = α · C_norm(p) + (1 − α) · XAI_norm(p),      α ∈ [0, 1]", "α = 1: PageRank thuần; α = 0: điểm XAI thuần", C.text2],
  ];
  f.forEach((r, i) => {
    const y = 1.75 + i * 1.12;
    s.addShape(pres.ShapeType.roundRect, { x: 0.6, y, w: 12.15, h: 1.0, fill: { color: C.background2 }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.06, objectName: "formula-box" });
    s.addText(r[0], { x: 0.8, y: y + 0.1, w: 1.5, h: 0.8, fontSize: 11, bold: true, color: r[3], margin: 0, isTextBox: true, valign: "middle", objectName: "formula-step" });
    s.addText(r[1], { x: 2.3, y: y + 0.08, w: 10.3, h: 0.5, fontSize: 15, bold: true, color: C.text2, margin: 0, isTextBox: true, valign: "middle", objectName: "formula" });
    s.addText(r[2], { x: 2.3, y: y + 0.58, w: 10.3, h: 0.38, fontSize: 10, color: C.accent4, margin: 0, isTextBox: true, valign: "top", objectName: "formula-note" });
  });
  card(s, { x: 0.6, y: 5.2, w: 5.95, h: 1.45, head: "Chọn α (góp ý giảng viên 12/09, 19/09)", headColor: C.accent1, body: [
    "Grid search α ∈ {0, 0.05, …, 1} trên các trận validation, tối đa hoá Spearman(HC_α, xG + xA) trung bình theo (trận, đội). Lọc cầu thủ < 30 phút. Đối chiếu chuyên môn chỉ là sanity check sau cùng.",
  ], bodySize: 10.5 });
  card(s, { x: 6.8, y: 5.2, w: 5.95, h: 1.45, head: "Kiểm định HC có thật sự tốt hơn", headColor: C.accent1, body: [
    "Hiệu Spearman giữa HC và phương pháp đối chứng trên cùng đội-trận (ghép cặp); khoảng tin cậy bootstrap 95% (2,000 lần) và kiểm định Wilcoxon có dấu.",
  ], bodySize: 10.5 });
}

// =====================================================================
// 19. SECTION: KẾT QUẢ
// =====================================================================
pres.addSection({ title: "Kết quả" });
section("03", "Kết quả thực nghiệm", "Centrality truyền thống · Benchmark dự đoán · Chất lượng giải thích · Hybrid Centrality và α* · Tổng quát hoá trên World Cup 2022");

// =====================================================================
// 20. BƯỚC 1 CENTRALITY
// =====================================================================
{
  const s = content("Kết quả · Bước 1", "Mọi centrality thuần tương quan yếu với xG + xA và thiên lệch theo vị trí; chọn PageRank", {
    notes: "102 mạng chuyền bóng. Năm centrality đều tương quan yếu với xG + xA, cao nhất PageRank 0.216. Thiên lệch vị trí rất rõ: hậu vệ PageRank 0.56 nhưng xG + xA 0.08, tiền đạo ngược lại. PageRank được chọn cho Bước 1; kết luận lặp lại trên World Cup 2022.",
  });
  table(s, [
    ["Centrality", "ρ với xG + xA", "% đội-trận dương", "ρ với đóng góp xT", "% dương"],
    ["Weighted degree", "0.098", "65.7%", "0.446", "99.0%"],
    ["Betweenness", "0.080", "55.9%", "0.402", "95.1%"],
    [{ t: "PageRank", b: true }, { t: "0.216", b: true, c: C.accent1 }, { t: "83.3%", b: true }, "0.447", "98.0%"],
    ["Eigenvector", "0.071", "61.8%", "0.429", "99.0%"],
    ["Closeness", "0.150", "70.6%", "0.460", "97.1%"],
  ], { x: 0.6, y: 1.75, w: 7.2, colW: [1.9, 1.4, 1.45, 1.45, 1.0], fontSize: 11, rowH: 0.4, highlightRows: [3] });
  caption(s, "Spearman trung bình theo (trận, đội) trên 102 đội-trận Euro 2024. Để so sánh, đóng góp xT đạt ρ = 0.289 với xG + xA.", { x: 0.6, y: 4.2, w: 7.2, h: 0.45 });
  card(s, { x: 0.6, y: 4.75, w: 7.2, h: 1.9, head: "Quyết định: PageRank cho Bước 1 (thay cho betweenness dự kiến ban đầu)", body: [
    "Tương quan cao nhất với nhãn xG + xA và gần cao nhất với xT; ít thiên lệch vị trí hơn betweenness; có cơ sở trong tài liệu (Peña & Touchette, 2012).",
    "Các centrality tương quan rất cao với nhau (0.74 – 0.95) nên dùng nhiều cùng lúc không thêm thông tin. Kết luận lặp lại trên World Cup 2022 (PageRank ρ = 0.221).",
  ], bodySize: 10.5 });
  s.addText("THIÊN LỆCH THEO VỊ TRÍ", { x: 8.1, y: 1.75, w: 4.65, h: 0.3, fontSize: 10.5, bold: true, color: C.accent1, charSpacing: 2, margin: 0, isTextBox: true, objectName: "bias-k" });
  stat(s, { x: 8.1, y: 2.1, w: 2.25, h: 1.5, value: "0.56", label: "PageRank chuẩn hoá TB của hậu vệ (tiền đạo: 0.26)", color: C.accent3, valueSize: 30 });
  stat(s, { x: 10.5, y: 2.1, w: 2.25, h: 1.5, value: "0.08", label: "xG + xA TB của hậu vệ (tiền đạo: 0.24)", color: C.accent2, valueSize: 30 });
  card(s, { x: 8.1, y: 3.85, w: 4.65, h: 2.8, head: "Hai xu hướng ngược chiều", body: [
    "Centrality thuần đo khối lượng luân chuyển bóng, tập trung ở tuyến dưới; đóng góp tấn công tập trung ở tuyến trên.",
    "Mạng khá dày (mật độ 0.54, 77% cạnh hai chiều) nên centrality dựa trên đường đi ngắn nhất có độ phân giải thấp.",
    { t: "Đây là khoảng trống mà thành phần XAI được thiết kế để bù đắp.", b: true, c: C.accent2 },
  ], bodySize: 10.5 });
}

// =====================================================================
// 21. BƯỚC 2 BENCHMARK
// =====================================================================
{
  const s = content("Kết quả · Bước 2 · Dự đoán possession → cú sút", "GAT là GNN tốt nhất: ngang xT về AUC-ROC, hơn về AUC-PR, nhưng chưa vượt VAEP-lite", {
    notes: "Bốn mô hình trên cùng 880 possession test có đồ thị. GAT đạt AUC-ROC 0.893, AUC-PR 0.605, vượt GCN nhất quán trên 3 seed, tương đương xT về AUC-ROC và tốt hơn về AUC-PR, nhưng thấp hơn VAEP-lite 0.787. Nhóm báo cáo trung thực kết quả này.",
  });
  table(s, [
    ["Mô hình", "AUC-ROC", "AUC-PR", "F1", "Precision", "Recall", "Accuracy"],
    ["xT (xt_max)", "0.893", "0.501", "0.608", "0.500", "0.775", "0.843"],
    ["VAEP-lite (vaep_sum)", { t: "0.951", b: true }, { t: "0.787", b: true }, { t: "0.713", b: true }, "0.689", "0.739", "0.907"],
    ["GCN (3 seed)", "0.857 ± 0.001", "0.515 ± 0.011", "0.484", "0.512", "0.464", "0.846"],
    [{ t: "GAT (3 seed)", b: true }, { t: "0.893 ± 0.002", b: true, c: C.accent1 }, { t: "0.605 ± 0.015", b: true, c: C.accent1 }, "0.518", "0.621", "0.447", "0.870"],
  ], { x: 0.6, y: 1.75, w: 7.4, colW: [1.75, 1.15, 1.15, 0.65, 0.95, 0.75, 1.0], fontSize: 10.5, rowH: 0.42, highlightRows: [4] });
  caption(s, "Cùng 880 possession test có đồ thị (tỉ lệ dương 15.7%, AUC-PR ngẫu nhiên ≈ 0.16). F1, precision, recall tại ngưỡng chọn trên validation. GNN: trung bình ± độ lệch chuẩn qua 3 seed.", { x: 0.6, y: 3.95, w: 7.4, h: 0.55 });
  img(s, `${OUT}/roc_pr_test.png`, { x: 8.2, y: 1.7, w: 4.55, h: 1.95 });
  card(s, { x: 0.6, y: 4.6, w: 3.95, h: 2.05, head: "GAT so với GCN", headColor: C.accent1, body: [
    "Vượt GCN nhất quán trên cả 3 seed: AUC-PR 0.605 so với 0.515, AUC-ROC 0.893 so với 0.857.",
    "Lợi thế đến từ cơ chế chú ý trên từng cạnh.",
  ], bodySize: 10.5 });
  card(s, { x: 4.7, y: 4.6, w: 3.95, h: 2.05, head: "GAT so với baseline", headColor: C.accent3, body: [
    "Tương đương xT về AUC-ROC (0.893), tốt hơn về AUC-PR (0.605 so với 0.501).",
    "Thấp hơn VAEP-lite (AUC-PR 0.787): VAEP-lite làm việc trên chuỗi hành động có thứ tự thời gian, còn đồ thị gộp đường chuyền lặp nên mất thông tin tuần tự.",
  ], bodySize: 10.5 });
  card(s, { x: 8.8, y: 4.6, w: 3.95, h: 2.05, fill: "FBF3DD", line: { color: C.accent2, width: 0.75 }, head: "Vì sao vẫn dùng GNN", headColor: C.accent2, body: [
    "Ưu điểm không nằm ở độ chính xác thô mà ở chỗ dự đoán được phân rã về từng đường chuyền giữa cặp cầu thủ, điều VAEP không cung cấp và là đầu vào cho Hybrid Centrality.",
  ], bodySize: 10.5 });
  caption(s, "Đường ROC và Precision–Recall trên test (GNN: seed 42).", { x: 8.2, y: 3.7, w: 4.55, h: 0.3, fontSize: 9 });
}

// =====================================================================
// 22. ABLATION & ĐƯỜNG HỌC
// =====================================================================
{
  const s = content("Kết quả · Bước 2 · Ablation và quá trình huấn luyện", "Tín hiệu dự đoán nằm chủ yếu ở đặc trưng đỉnh và cấu trúc; GAT hội tụ ổn định qua 3 seed", {
    notes: "Ablation một seed: bỏ đặc trưng đồ thị u hoặc đặc trưng cạnh không làm giảm hiệu năng, chênh lệch nằm trong biên dao động giữa các seed. Nghĩa là lợi thế của GAT đến từ cơ chế chú ý hơn là bản thân đặc trưng cạnh. Đường học cho thấy GAT ổn định trên AUC-PR validation ở khoảng 0.68.",
  });
  table(s, [
    ["Biến thể GAT (seed 42, test)", "AUC-ROC", "AUC-PR", "F1"],
    ["GAT đầy đủ", "0.890", "0.587", "0.482"],
    ["GAT không đặc trưng đồ thị u", "0.892", "0.613", "0.561"],
    ["GAT không đặc trưng cạnh (edge_attr = 0)", "0.898", "0.616", "0.575"],
  ], { x: 0.6, y: 1.75, w: 5.95, colW: [3.05, 0.95, 0.95, 1.0], fontSize: 10.5, rowH: 0.42 });
  card(s, { x: 0.6, y: 3.75, w: 5.95, h: 2.9, head: "Đọc kết quả ablation", body: [
    "Bỏ u hoặc đặc trưng cạnh không làm giảm hiệu năng; chênh lệch (≈ 0.03 AUC-PR) nằm trong biên dao động giữa các seed (± 0.015) nên không kết luận là tốt hơn.",
    "Tín hiệu dự đoán nằm chủ yếu ở đặc trưng đỉnh và cấu trúc đồ thị; lợi thế của GAT so với GCN đến từ cơ chế chú ý hơn là bản thân đặc trưng cạnh.",
    { t: "Hệ quả cho bước giải thích: xoá 1–2 cạnh làm dự đoán đổi ít, nên fidelity tuyệt đối sẽ nhỏ (slide 23).", b: true, c: C.accent2 },
  ], bodySize: 10.5 });
  img(s, `${OUT}/gnn_training_curves.png`, { x: 6.8, y: 1.7, w: 5.95, h: 3.35 });
  caption(s, "AUC-PR trên validation theo epoch, trung bình ± 1 std qua 3 seed; chấm là epoch tốt nhất của từng seed.", { x: 6.8, y: 5.1, w: 5.95, h: 0.4 });
  card(s, { x: 6.8, y: 5.55, w: 5.95, h: 1.1, head: "Quan sát", body: [
    "GAT vượt GCN từ khoảng epoch 10 và giữ ổn định quanh AUC-PR 0.68 trên validation; dừng sớm ở epoch 30 – 51 tuỳ seed.",
  ], bodySize: 10.5 });
}

// =====================================================================
// 23. BƯỚC 3 CHẤT LƯỢNG GIẢI THÍCH
// =====================================================================
{
  const s = content("Kết quả · Bước 3 · Chất lượng giải thích", "Lời giải thích học được ổn định hơn hẳn ngẫu nhiên; fidelity chỉ nhỉnh hơn vì đồ thị quá nhỏ", {
    notes: "So với mask ngẫu nhiên, mask học được có fidelity+ cao hơn và fidelity− thấp hơn, rõ hơn trên possession dương, kiểm định Wilcoxon p < 0.001, nhưng mức chênh nhỏ vì đồ thị chỉ có 5–6 cạnh. Khác biệt rõ nhất là độ ổn định: Spearman 0.61 so với 0.04. Câu hỏi quan trọng hơn, trọng số cạnh có cải thiện xếp hạng cầu thủ không, được trả lời ở slide 26.",
  });
  table(s, [
    ["Độ đo (test, top-k = 30% cạnh)", "GNNExplainer – GAT", "Ngẫu nhiên (GAT)", "GNNExplainer – GCN", "Ngẫu nhiên (GCN)"],
    ["Fidelity+ (↑)", { t: "0.055", b: true }, "0.044", { t: "0.129", b: true }, "0.107"],
    ["Fidelity+ trên possession dương (↑)", { t: "0.071", b: true }, "0.053", { t: "0.218", b: true }, "0.170"],
    ["Fidelity− (↓)", { t: "0.038", b: true }, "0.045", { t: "0.093", b: true }, "0.106"],
    ["Fidelity− trên possession dương (↓)", { t: "0.038", b: true }, "0.060", { t: "0.124", b: true }, "0.150"],
    ["Sparsity (khối lượng mask trong top-30%)", "0.751", "0.300 (đều)", "0.685", "0.300 (đều)"],
    ["Stability – Spearman (nhiễu σ = 0.05)", { t: "0.613", b: true, c: C.accent1 }, "0.044", { t: "0.693", b: true, c: C.accent1 }, "0.044"],
    ["Độ lặp lại – Spearman (khởi tạo khác)", "0.612", "0.044", "0.730", "0.044"],
  ], { x: 0.6, y: 1.75, w: 8.4, colW: [3.2, 1.3, 1.3, 1.3, 1.3], fontSize: 10.5, rowH: 0.4 });
  caption(s, "880 possession test (138 dương); stability trên 300 mẫu. Wilcoxon ghép cặp theo đồ thị (GAT): fidelity+ và fidelity− học được so với ngẫu nhiên đều p < 0.001.", { x: 0.6, y: 5.0, w: 8.4, h: 0.5 });
  stat(s, { x: 9.3, y: 1.75, w: 3.45, h: 1.5, value: "0.61 so với 0.04", label: "Stability: mask học được bền với nhiễu và lặp lại được, mask ngẫu nhiên thì không", color: C.accent1, valueSize: 24 });
  card(s, { x: 9.3, y: 3.45, w: 3.45, h: 3.2, head: "Vì sao fidelity nhỏ", body: [
    "Đồ thị possession chỉ có 5–6 cạnh: xoá 30% là xoá 1–2 đường chuyền.",
    "Ablation cho thấy GAT dựa chủ yếu vào đặc trưng đỉnh; GCN phụ thuộc cấu trúc hơn nên fidelity cao hơn.",
    { t: "Fidelity chỉ đo ảnh hưởng lên từng possession. Câu hỏi của đề tài là w_e có cải thiện xếp hạng cầu thủ không → đối chứng mask đều (slide 26).", b: true, c: C.accent2 },
  ], bodySize: 10.5 });
  caption(s, "Thời gian giải thích toàn bộ 6,753 possession trên CPU: GAT 10 phút (100 epoch), GCN 14 phút (300 epoch).", { x: 0.6, y: 5.55, w: 8.4, h: 0.4 });
  bullets(s, ["Nhận xét chung: lời giải thích có ý nghĩa thống kê và ổn định, nhưng biên độ fidelity tuyệt đối nhỏ; đây là hạn chế do cỡ đồ thị, được thảo luận ở phần cuối."], { x: 0.6, y: 6.0, w: 8.4, h: 0.65, fontSize: 10.5 });
}

// =====================================================================
// 24. VÍ DỤ GIẢI THÍCH
// =====================================================================
{
  const s = content("Kết quả · Bước 3 · Ví dụ trực quan", "GNNExplainer dồn trọng số vào đúng đường chuyền quyết định trong các pha dẫn đến bàn thắng", {
    notes: "Hai possession dẫn đến bàn thắng trong tập test. Bên trái: Tây Ban Nha 3–0 Croatia, đường chuyền Fabián Ruiz → Pedri nhận trọng số 0.95. Bên phải: Hungary 1–3 Thuỵ Sĩ, đường chuyền Aebischer → Duah nhận 0.87. Các đường chuyền còn lại gần 0.",
  });
  img(s, `${OUT}/explanations/example_gat_3930160_54.png`, { x: 0.5, y: 1.7, w: 6.1, h: 3.9 });
  img(s, `${OUT}/explanations/example_gat_3930159_24.png`, { x: 6.75, y: 1.7, w: 6.1, h: 3.9 });
  card(s, { x: 0.6, y: 5.65, w: 5.95, h: 1.0, head: "Tây Ban Nha 3–0 Croatia · possession 54 · ŷ = 0.72", headColor: C.accent1, body: ["Fabián Ruiz → Pedri nhận w_e = 0.95; 5 đường chuyền còn lại ≈ 0.01."], bodySize: 10.5, headSize: 11.5 });
  card(s, { x: 6.8, y: 5.65, w: 5.95, h: 1.0, head: "Hungary 1–3 Thuỵ Sĩ · possession 24 · ŷ = 0.70", headColor: C.accent1, body: ["Aebischer → Duah nhận w_e = 0.87; đường chuyền này dẫn thẳng tới cú sút."], bodySize: 10.5, headSize: 11.5 });
}

// =====================================================================
// 25. α* = 0
// =====================================================================
{
  const s = content("Kết quả · Bước 4–5 · Chọn α", "Grid search trên validation cho α* = 0: khi đã có điểm XAI, PageRank không bổ sung thông tin", {
    notes: "Đây là kết quả quan trọng nhất. Đường cong Spearman theo α giảm đơn điệu: α = 0 cho 0.642 trên validation, α = 1 (PageRank thuần) chỉ 0.168. Đường cong trên test có cùng dạng nên α* không phải khớp nhiễu. Hybrid Centrality vì vậy trùng với điểm XAI thuần. Với nhãn khác như đóng góp VAEP-lite hay xT, α* khác 0 nhưng lợi thế không ổn định trên test.",
  });
  img(s, `${OUT}/hc_alpha_curve.png`, { x: 0.5, y: 1.7, w: 6.6, h: 3.75 });
  caption(s, "Spearman(HC_α, xG + xA) theo α trên validation (dùng để chọn α*) và test (chỉ tham khảo). 1,259 cầu thủ-trận ≥ 30 phút; test 170 (14 đội-trận).", { x: 0.6, y: 5.45, w: 6.5, h: 0.5 });
  stat(s, { x: 7.35, y: 1.75, w: 2.55, h: 1.5, value: "α* = 0.00", label: "thành phần XAI chiếm toàn bộ trọng số", color: C.accent2, valueSize: 28 });
  stat(s, { x: 10.1, y: 1.75, w: 2.65, h: 1.5, value: "0.642 / 0.168", label: "ρ validation: XAI thuần (α = 0) so với PageRank thuần (α = 1)", color: C.text2, valueSize: 22 });
  card(s, { x: 7.35, y: 3.45, w: 5.4, h: 1.75, head: "Ý nghĩa", body: [
    "Đường cong giảm đơn điệu theo α và cùng dạng trên validation lẫn test → α* không phải khớp nhiễu.",
    { t: "Với nhãn xG + xA, Hybrid Centrality trùng với điểm XAI thuần: centrality cấu trúc không mang thông tin về đóng góp tấn công.", b: true },
  ], bodySize: 10.5 });
  table(s, [
    ["Nhãn định lượng", "α*", "ρ val HC", "ρ test HC", "ρ test α = 0"],
    [{ t: "xG + xA", b: true }, { t: "0.00", b: true }, "0.642", "0.563", "0.563"],
    ["Đóng góp VAEP-lite", "0.90", "0.259", "0.362", "0.385"],
    ["Đóng góp xT", "0.40", "0.374", "0.345", "0.267"],
  ], { x: 7.35, y: 5.35, w: 5.4, colW: [1.9, 0.6, 0.95, 0.95, 1.0], fontSize: 10, rowH: 0.3 });
  caption(s, "Với nhãn theo hành động, α* > 0 nhưng lợi thế của HC không ổn định trên test.", { x: 7.35, y: 6.55, w: 5.4, h: 0.3, fontSize: 9 });
}

// =====================================================================
// 26. SO SÁNH HC (CHART)
// =====================================================================
{
  const s = content("Kết quả · Bước 4–5 · So sánh trên tập test", "Điểm cầu thủ suy ra từ GNN đạt Spearman 0.563 với xG + xA, vượt mọi centrality và cả VAEP-lite", {
    notes: "Trên test, HC đạt 0.563 so với 0.091 của PageRank thuần, 0.159 của xT, 0.335 của VAEP-lite. Hai dòng đối chứng quan trọng: thay mask học được bằng mask đều chỉ còn 0.390, chỉ cộng ŷ của possession tham gia chỉ còn 0.380. Nghĩa là trọng số cạnh của GNNExplainer đóng góp thực, p = 0.004.",
  });
  const labels = ["Eigenvector thuần", "Betweenness thuần", "Weighted degree thuần", "Closeness thuần", "PageRank thuần (α = 1)", "Đóng góp xT", "Đóng góp VAEP-lite", "Đối chứng: Σ ŷ possession tham gia", "Đối chứng: XAI với mask đều", "Hybrid Centrality (α* = 0)"];
  const values = [-0.050, -0.041, -0.030, 0.035, 0.091, 0.159, 0.335, 0.380, 0.390, 0.563];
  const colors = labels.map((l) => (l.startsWith("Hybrid") ? H.accent2 : l.startsWith("Đối chứng") ? "EBD08F" : l.startsWith("Đóng góp") ? H.accent3 : H.accent4));
  s.addChart(pres.ChartType.bar, [{ name: "ρ Spearman với xG + xA (test)", labels, values }], {
    x: 0.6, y: 1.7, w: 7.6, h: 4.95, barDir: "bar", barGapWidthPct: 45,
    chartColors: colors,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000", dataLabelFontSize: 10, dataLabelColor: H.dk1, dataLabelFontFace: "+mn-lt",
    catAxisLabelFontSize: 10, catAxisLabelColor: H.dk1, catAxisLabelFontFace: "+mn-lt", catAxisLabelPos: "low",
    valAxisLabelFontSize: 9, valAxisLabelColor: H.accent4, valAxisLabelFontFace: "+mn-lt", valAxisMinVal: -0.3, valAxisMaxVal: 0.7, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0",
    valGridLine: { color: H.accent6, size: 0.5 }, catGridLine: { style: "none" },
    showLegend: false, showTitle: false,
    objectName: "hc-chart",
  });
  caption(s, "Spearman trung bình theo (trận, đội) với xG + xA; 14 đội-trận test, cầu thủ ≥ 30 phút.", { x: 0.6, y: 6.6, w: 7.6, h: 0.35, fontSize: 9 });
  s.addText("KIỂM ĐỊNH GHÉP CẶP (HC − PHƯƠNG PHÁP)", { x: 8.45, y: 1.75, w: 4.3, h: 0.3, fontSize: 10.5, bold: true, color: C.accent1, charSpacing: 2, margin: 0, isTextBox: true, objectName: "test-k" });
  const tests = [
    ["so với PageRank thuần", "+0.472", "CI 95% [+0.337, +0.617] · p < 0.001 · cải thiện ở 100% đội-trận", C.accent2],
    ["so với đóng góp VAEP-lite", "+0.228", "CI 95% [+0.092, +0.349] · p = 0.004", C.accent3],
    ["so với XAI với mask đều", "+0.173", "CI 95% [+0.090, +0.255] · p = 0.004", C.accent1],
    ["so với Σ ŷ possession tham gia", "+0.183", "CI 95% [+0.088, +0.278] · p = 0.007", C.accent1],
  ];
  tests.forEach((t, i) => {
    const y = 2.12 + i * 0.86;
    s.addShape(pres.ShapeType.roundRect, { x: 8.45, y, w: 4.3, h: 0.76, fill: { color: C.background2 }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.06, objectName: "test-box" });
    s.addText(t[1], { x: 8.6, y: y + 0.06, w: 1.2, h: 0.64, fontSize: 18, bold: true, color: t[3], margin: 0, isTextBox: true, valign: "middle", objectName: "test-val" });
    s.addText(runs([{ t: t[0], b: true, size: 10.5 }, { t: t[2], size: 9, c: C.accent4 }]), { x: 9.8, y: y + 0.05, w: 2.85, h: 0.68, margin: 0, isTextBox: true, valign: "middle", objectName: "test-txt" });
  });
  card(s, { x: 8.45, y: 5.6, w: 4.3, h: 1.05, fill: "FBF3DD", line: { color: C.accent2, width: 0.75 }, head: "Kết luận cho RQ2 và RQ3", headColor: C.accent2, body: [
    "Trọng số cạnh học được đóng góp thực (+0.17 so với mask đều), vượt trên thông tin \"tham gia possession nguy hiểm\".",
  ], bodySize: 10, headSize: 11.5 });
}

// =====================================================================
// 27. VỊ TRÍ & KIỂM TRA ĐỊNH TÍNH
// =====================================================================
{
  const s = content("Kết quả · Bước 4–5 · Kiểm tra hợp lý", "Thành phần XAI loại bỏ thiên lệch vị trí của PageRank và trùng với nhận định chuyên môn", {
    notes: "Theo nhóm vị trí, XAI nâng điểm tiền đạo từ 0.256 lên 0.521 và hạ điểm hậu vệ. Kiểm tra định tính trên trận chung kết: HC đưa Yamal, Olmo, Nico Williams lên đầu, trong khi PageRank xếp Le Normand, Laporte, Fabián Ruiz, Carvajal ở bốn vị trí đầu. Bước này chỉ để kiểm tra hợp lý, không dùng để chỉnh α.",
  });
  table(s, [
    ["Nhóm vị trí (Euro 2024, ≥ 30 phút)", "n", "PageRank norm", "XAI norm = HC", "xG + xA"],
    ["Thủ môn", "103", "0.117", "0.033", "0.000"],
    ["Hậu vệ", "472", { t: "0.576", b: true, c: C.accent3 }, "0.391", "0.090"],
    ["Tiền vệ", "392", "0.544", "0.524", "0.177"],
    ["Tiền đạo", "292", "0.256", { t: "0.521", b: true, c: C.accent2 }, { t: "0.301", b: true }],
  ], { x: 0.6, y: 1.75, w: 5.95, colW: [2.35, 0.6, 1.0, 1.1, 0.9], fontSize: 10.5, rowH: 0.4 });
  card(s, { x: 0.6, y: 3.9, w: 5.95, h: 1.3, head: "Đọc bảng", body: [
    "XAI nâng điểm tiền đạo (0.521 so với PageRank 0.256) và hạ điểm hậu vệ. Vì α* = 0 nên HC loại bỏ hoàn toàn thiên lệch cấu trúc chứ không pha trộn với nó.",
  ], bodySize: 10.5 });
  table(s, [
    ["Top 10 HC Euro 2024 (≥ 3 trận)", "HC", "PageRank", "xG + xA"],
    ["Kevin De Bruyne", "1.000", "0.830", "1.88"],
    ["Kristjan Asllani", "1.000", "1.000", "1.12"],
    ["Khvicha Kvaratskhelia", "1.000", "0.508", "0.92"],
    ["Christian Eriksen", "0.987", "0.661", "1.63"],
    ["Kylian Mbappé", "0.931", "0.544", "2.97"],
  ], { x: 0.6, y: 5.3, w: 5.95, colW: [2.95, 0.9, 1.1, 1.0], fontSize: 10, rowH: 0.23 });
  s.addText("KIỂM TRA ĐỊNH TÍNH · TÂY BAN NHA, CHUNG KẾT EURO 2024", { x: 6.8, y: 1.75, w: 5.95, h: 0.3, fontSize: 10.5, bold: true, color: C.accent1, charSpacing: 2, margin: 0, isTextBox: true, objectName: "qual-k" });
  table(s, [
    ["Cầu thủ", "Vị trí", "Phút", "PageRank", "XAI", "HC", "xG + xA"],
    ["Lamine Yamal", "FWD", "88", "0.37", "1.00", { t: "1.00", b: true, c: C.accent2 }, "0.71"],
    ["Dani Olmo", "MID", "92", "0.27", "0.97", { t: "0.97", b: true, c: C.accent2 }, "0.63"],
    ["Nico Williams", "FWD", "89", "0.58", "0.69", "0.69", "0.57"],
    ["Robin Le Normand", "DEF", "82", { t: "1.00", b: true, c: C.accent3 }, "0.66", "0.66", "0.12"],
    ["Daniel Carvajal", "DEF", "90", "0.68", "0.58", "0.58", "0.07"],
  ], { x: 6.8, y: 2.1, w: 5.95, colW: [1.8, 0.6, 0.6, 0.85, 0.65, 0.65, 0.8], fontSize: 10.5, rowH: 0.36 });
  card(s, { x: 6.8, y: 4.4, w: 5.95, h: 2.25, head: "So với PageRank thuần", body: [
    "PageRank xếp Le Normand – Laporte – Fabián Ruiz – Carvajal ở bốn vị trí đầu của cùng trận.",
    "HC đưa các cầu thủ tham gia trực tiếp vào những pha bóng dẫn đến cú sút lên nhóm đầu, nhất quán với nhận định chuyên môn về trận đấu.",
    { t: "Bước đối chiếu này chỉ để kiểm tra hợp lý, không dùng để chỉnh α (đúng quy trình đã thống nhất với giảng viên).", i: true, c: C.accent4 },
  ], bodySize: 10.5 });
}

// =====================================================================
// 28. WORLD CUP 2022
// =====================================================================
{
  const s = content("Kết quả · Tổng quát hoá", "Chuyển sang FIFA World Cup 2022 không tinh chỉnh: xu hướng giống Euro 2024", {
    notes: "World Cup 2022 là tập test ngoài: mô hình GNN, siêu tham số explainer và α* đều lấy từ Euro 2024, không tinh chỉnh. GAT vẫn đạt AUC-ROC 0.915; HC với α* chuyển giao đạt 0.532 so với 0.102 của PageRank thuần trên 127 đội-trận. xT và VAEP-lite không có tham số chuyển giao nên fit lại nội bộ.",
  });
  const st = [["64", "trận đấu"], ["9,847", "possession"], ["12.3%", "dẫn đến cú sút"], ["127", "đội-trận đánh giá HC"]];
  st.forEach((v, i) => stat(s, { x: 0.6 + i * 3.075, y: 1.75, w: 2.9, h: 1.15, value: v[0], label: v[1], color: C.text2, valueSize: 26 }));
  table(s, [
    ["Dự đoán possession → cú sút", "Nguồn tham số", "AUC-ROC", "AUC-PR"],
    [{ t: "GAT", b: true }, "Euro 2024, không tinh chỉnh", { t: "0.915 ± 0.002", b: true, c: C.accent1 }, { t: "0.625 ± 0.023", b: true, c: C.accent1 }],
    ["GCN", "Euro 2024, không tinh chỉnh", "0.886 ± 0.004", "0.529 ± 0.014"],
    ["VAEP-lite", "fit nội bộ trên train World Cup 2022", "0.972", "0.854"],
    ["xT", "fit nội bộ trên train World Cup 2022", "0.905", "0.470"],
  ], { x: 0.6, y: 3.15, w: 5.95, colW: [1.35, 2.5, 1.05, 1.05], fontSize: 10.5, rowH: 0.4 });
  table(s, [
    ["Đánh giá cầu thủ (Spearman với xG + xA)", "ρ TB", "ρ std"],
    [{ t: "Hybrid Centrality (α* = 0.00 từ Euro 2024)", b: true }, { t: "0.532", b: true, c: C.accent2 }, "0.216"],
    ["PageRank thuần (α = 1)", "0.102", "0.280"],
    ["Đóng góp xT (nội bộ)", "0.283", "0.240"],
    ["Đóng góp VAEP-lite (nội bộ)", "0.244", "0.272"],
    ["HC với α tối ưu hậu nghiệm trên World Cup (α = 0.00)", "0.532", "–"],
  ], { x: 6.8, y: 3.15, w: 5.95, colW: [3.95, 1.0, 1.0], fontSize: 10.5, rowH: 0.4 });
  card(s, { x: 0.6, y: 5.75, w: 12.15, h: 0.9, fill: "FBF3DD", line: { color: C.accent2, width: 0.75 }, head: "Kết luận cho RQ3 (phần chuyển giao)", headColor: C.accent2, body: [
    "Trên giải đấu chưa từng thấy, GAT giữ AUC-ROC 0.915 và HC với α* chuyển giao đạt ρ = 0.532 so với 0.102 của PageRank thuần; α tối ưu hậu nghiệm trên World Cup cũng bằng 0. Kết quả không phụ thuộc vào một giải đấu cụ thể.",
  ], bodySize: 10.5, headSize: 11.5 });
}

// =====================================================================
// 29. THẢO LUẬN & HẠN CHẾ
// =====================================================================
pres.addSection({ title: "Kết luận" });
{
  const s = content("Thảo luận", "α* = 0 là kết quả khoa học có kiểm định, không phải thất bại của ý tưởng Hybrid; vẫn còn các hạn chế rõ ràng", {
    notes: "Giả thuyết ban đầu là kết hợp tuyến tính sẽ tốt hơn từng thành phần; dữ liệu bác bỏ với nhãn xG + xA. Nhóm không ép α > 0. Khung HC vẫn hữu ích vì cho phép đo tường minh điều đó. Các hạn chế: GNN chưa vượt VAEP-lite, fidelity nhỏ, nhãn chỉ đo tấn công, cỡ mẫu test nhỏ, chuẩn hoá nội bộ đội.",
  });
  card(s, { x: 0.6, y: 1.75, w: 5.95, h: 4.9, head: "Ý nghĩa của các kết quả", headColor: C.accent1, body: [
    { t: "α* = 0 đối với \"Hybrid\"", b: true },
    "Dữ liệu bác bỏ giả thuyết kết hợp tuyến tính với nhãn xG + xA; kết quả được kiểm định thống kê và lặp lại trên giải thứ hai. Khung HC vẫn hữu ích: nó đo tường minh rằng centrality cấu trúc không mang thông tin về đóng góp tấn công; với nhãn khác (vai trò tổ chức lối chơi) α* có thể khác.",
    { t: "Rò rỉ nhãn qua cách possession kết thúc", b: true },
    "Các nghiên cứu cắt chuỗi ngay trước cú sút sẽ có AUC bị thổi phồng; cần cắt đối xứng hoặc dự đoán sớm với cửa sổ cố định.",
    { t: "Giải thích theo lô", b: true },
    "Gộp đồ thị làm thay đổi tỉ lệ giữa loss dự đoán và phạt kích thước mask; phải đối chiếu với giải thích đơn lẻ trước khi chạy đại trà.",
  ], bodySize: 12 });
  card(s, { x: 6.8, y: 1.75, w: 5.95, h: 4.9, head: "Hạn chế và hướng tiếp theo", headColor: C.accent5, body: [
    { t: "GNN chưa vượt VAEP-lite về dự đoán", b: true },
    "Đồ thị tĩnh mất thứ tự thời gian → đồ thị động / temporal (chuỗi snapshot nối bằng cạnh thời gian), thêm đặc trưng trạng thái cuối.",
    { t: "Fidelity nhỏ vì đồ thị chỉ 5–6 cạnh", b: true },
    "So sánh với PGExplainer và giải thích dựa trên attention; đánh giá bằng ground-truth nhân tạo; đồ thị giàu cạnh hơn.",
    { t: "Nhãn xG + xA chỉ đo đóng góp tấn công", b: true },
    "Cầu thủ phòng ngự, điều phối bị đánh giá thấp ở mọi phương pháp → bổ sung nhãn VAEP cộng dồn hoặc đánh giá chuyên gia.",
    { t: "Cỡ mẫu test nhỏ (7 trận, 14 đội-trận)", b: true },
    "Khoảng tin cậy rộng; World Cup 2022 (127 đội-trận) bù một phần → mở rộng Wyscout Open Dataset. Chuẩn hoá nội bộ đội làm dự bị gần 0 → chuẩn hoá theo phút.",
  ], bodySize: 12 });
}

// =====================================================================
// 30. KẾT LUẬN
// =====================================================================
{
  const s = content("Kết luận", "Pipeline hoàn chỉnh từ dữ liệu thô đến Hybrid Centrality, với bốn kết quả chính", {
    dark: true,
    notes: "Tóm tắt bốn kết quả chính và kế hoạch đến cuối kỳ. Cảm ơn thầy và các bạn đã lắng nghe.",
  });
  const ks = [
    ["1", "Centrality thuần chưa đủ", "Tương quan yếu với xG + xA (cao nhất PageRank 0.216) và thiên lệch theo vị trí: hậu vệ 0.56, tiền đạo 0.26."],
    ["2", "GAT là GNN tốt nhất", "AUC-ROC 0.893, AUC-PR 0.605 trên test; ngang xT, kém VAEP-lite, nhưng cho giải thích ở mức đường chuyền ổn định hơn hẳn ngẫu nhiên (0.61 so với 0.04)."],
    ["3", "α* = 0 và HC vượt mọi đối chứng", "ρ = 0.563 với xG + xA so với PageRank 0.091, xT 0.159, VAEP-lite 0.335 (p < 0.01); mask đều 0.390 (p = 0.004) → trọng số GNNExplainer đóng góp thực; chuyển giao World Cup 2022: 0.532."],
    ["4", "Hai phát hiện kỹ thuật", "Rò rỉ nhãn qua cách cắt possession (AUC 0.906 → 0.500) và lỗi hàm mục tiêu khi giải thích theo lô; cả hai có ý nghĩa cho nghiên cứu cùng hướng."],
  ];
  ks.forEach((k, i) => {
    const x = 0.6 + (i % 2) * 6.2, y = 1.75 + Math.floor(i / 2) * 1.95;
    s.addShape(pres.ShapeType.roundRect, { x, y, w: 5.95, h: 1.78, fill: { color: "174D3C" }, line: { color: "2C6B55", width: 0.75 }, rectRadius: 0.08, objectName: "concl" });
    s.addText(k[0], { x: x + 0.18, y: y + 0.12, w: 0.6, h: 0.6, fontSize: 26, bold: true, color: C.accent2, margin: 0, isTextBox: true, objectName: "concl-num" });
    s.addText(k[1], { x: x + 0.85, y: y + 0.15, w: 4.9, h: 0.4, fontSize: 13.5, bold: true, color: C.background1, margin: 0, isTextBox: true, objectName: "concl-title" });
    s.addText(k[2], { x: x + 0.85, y: y + 0.58, w: 4.9, h: 1.12, fontSize: 10.5, color: C.accent6, margin: 0, isTextBox: true, valign: "top", objectName: "concl-body" });
  });
  s.addText([{ text: "Kế hoạch đến cuối kỳ: ", options: { bold: true, color: C.accent2, fontSize: 11.5 } }, { text: "hoàn thiện báo cáo và mã nguồn (tái lập bằng scripts 01 → 10, 47 kiểm thử); thử đồ thị temporal và PGExplainer; mở rộng kiểm tra tổng quát hoá sang Wyscout Open Dataset.", options: { color: C.background1, fontSize: 11.5 } }], { x: 0.6, y: 5.7, w: 12.15, h: 0.6, margin: 0, isTextBox: true, valign: "top", objectName: "plan" });
}

// =====================================================================
// 31. CẢM ƠN
// =====================================================================
{
  const s = pres.addSlide({ masterName: "PLAIN_DARK" });
  slideNo += 1;
  s.addText("Em cảm ơn thầy và các bạn đã lắng nghe", { x: 0.8, y: 2.3, w: 11.7, h: 1.6, fontSize: 40, bold: true, color: C.background1, margin: 0, isTextBox: true, valign: "middle", objectName: "thanks-title" });
  s.addText("Nhóm xin lắng nghe góp ý của thầy và các bạn", { x: 0.8, y: 3.95, w: 11.7, h: 0.6, fontSize: 18, color: C.accent2, margin: 0, isTextBox: true, objectName: "thanks-sub" });
  s.addText(runs([{ t: "Nguyễn Thế An · 52300003", c: C.accent6 }, { t: "Đặng Hữu Nghĩa · 52300227", c: C.accent6 }, { t: "GVHD: TS. Lê Văn Vang", c: C.accent6 }], { fontSize: 13 }), { x: 0.8, y: 5.2, w: 8, h: 1.3, margin: 0, isTextBox: true, valign: "top", objectName: "thanks-team" });
  s.addText(FOOT, { x: 0.6, y: 7.02, w: 10, h: 0.3, fontSize: 9, color: C.accent4, margin: 0, isTextBox: true, objectName: "footer" });
  s.addText(String(slideNo), { x: 12.2, y: 7.02, w: 0.55, h: 0.3, fontSize: 9, color: C.accent4, margin: 0, align: "right", isTextBox: true, objectName: "pageno" });
  s.addNotes("Cảm ơn thầy và các bạn. Nhóm sẵn sàng trả lời câu hỏi.");
}

(async () => {
  await pres.writeFile({ fileName: OUTFILE });
  await applyTheme(OUTFILE, THEME);
  console.log("written", OUTFILE, "slides:", slideNo);
})().catch((e) => { console.error(e); process.exit(1); });
