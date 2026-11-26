// Deck: Báo cáo tiến độ tháng 11 – Giá trị Shapley của cầu thủ trên GNN, trả lời góp ý của giảng viên
// Mọi số liệu đọc từ outputs/shapley/slide_facts.json (sinh bằng scripts/slides/slide_facts.py).
// Chạy: python -X utf8 scripts/slides/slide_facts.py
//       NODE_PATH=<thư mục có node_modules/pptxgenjs> node scripts/slides/build_slides_shapley.js
// Bộ slide giữa kỳ (build_slides.js, Hybrid Centrality) được giữ nguyên làm lưu trữ.
const pptxgen = require("pptxgenjs");
const path = require("path");
const fs = require("fs");
const { applyTheme } = require("C:/Users/ADMIN/.claude/skills/synced/91521eb8-0312-457d-b875-96c5d14c1046_874e1fb0-1ed2-4a3f-a2b7-0e6e8219799e/pptx/scripts/apply_theme.js");

const HERE = __dirname;
const ROOT = path.resolve(HERE, "..", "..");
const OUT = path.join(ROOT, "outputs");
const OUTFILE = path.join(ROOT, "BaoCao_Shapley_XAI_GNN.pptx");
const F = JSON.parse(fs.readFileSync(path.join(OUT, "shapley", "slide_facts.json"), "utf8"));

const THEME = {
  name: "XAI Football Pitch",
  headFontFace: "Segoe UI",
  bodyFontFace: "Segoe UI",
  colors: {
    dk1: "1C2420", lt1: "FFFFFF", dk2: "0F3D2E", lt2: "F1F6F2", accent1: "1E8A5A", accent2: "D4951B",
    accent3: "3F7F86", accent4: "76817B", accent5: "C8402F", accent6: "D3DFD7", hlink: "1E8A5A", folHlink: "3F7F86",
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Giá trị Shapley của cầu thủ trên GNN – báo cáo tiến độ và trả lời góp ý";
pres.author = "Nguyễn Thế An, Đặng Hữu Nghĩa";
const C = pres.SchemeColor;
const H = THEME.colors;
const FOOT = "Chia công cho cầu thủ bằng giá trị Shapley trên GNN · StatsBomb Euro 2024 và World Cup 2022";

// ---------- định dạng số ----------
const f3 = (v) => (v === null || v === undefined || Number.isNaN(v) ? "–" : v.toFixed(3));
const f2 = (v) => (v === null || v === undefined || Number.isNaN(v) ? "–" : v.toFixed(2));
const pct = (v, d = 0) => (v === null || v === undefined ? "–" : (100 * v).toFixed(d) + "%");
const sg = (v, d = 3) => (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(d);
const pv = (p) => (p === null || p === undefined ? "–" : p < 0.001 ? "<0.001" : p.toFixed(3));
const int = (v) => v.toLocaleString("en-US");

// ---------- layouts ----------
for (const [title, bg, kc, tc] of [["CONTENT", H.lt1, C.accent1, C.text2], ["DARK", H.dk2, C.accent2, C.background1]]) {
  pres.defineSlideMaster({
    title,
    background: { color: bg },
    objects: [
      { placeholder: { options: { name: "kicker", type: "body", x: 0.6, y: 0.32, w: 11.5, h: 0.3, fontSize: 10.5, bold: true, color: kc, charSpacing: 2, margin: 0 } } },
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.6, w: 12.1, h: 0.95, fontSize: 24, bold: true, color: tc, margin: 0, valign: "top", align: "left" } } },
      { text: { text: FOOT, options: { x: 0.6, y: 7.02, w: 10, h: 0.3, fontSize: 9, color: C.accent4, margin: 0 } } },
    ],
    slideNumber: { x: 12.2, y: 7.02, w: 0.55, h: 0.3, fontSize: 9, color: H.accent4, align: "right" },
  });
}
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
function runs(items, opts = {}) {
  return items.map((it, i) => {
    const o = typeof it === "string" ? { t: it } : it;
    const options = Object.assign({}, opts, { breakLine: i < items.length - 1 });
    if (o.b) options.bold = true;
    if (o.i) options.italic = true;
    if (o.c) options.color = o.c;
    if (o.size) options.fontSize = o.size;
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
function card(slide, { x, y, w, h, fill = C.background2, head, headColor = C.text2, body = [], bodySize = 11.5, headSize = 13, pad = 0.18, objectName = "card" }) {
  slide.addShape(pres.ShapeType.roundRect, { x, y, w, h, fill: { color: fill }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.08, objectName });
  let cy = y + pad;
  if (head) {
    slide.addText(head, { x: x + pad, y: cy, w: w - 2 * pad, h: 0.36, fontSize: headSize, bold: true, color: headColor, margin: 0, isTextBox: true, valign: "top", objectName: objectName + "-head" });
    cy += 0.4;
  }
  if (body.length) {
    slide.addText(runs(body, { fontSize: bodySize, color: fill === C.text2 ? C.background1 : C.text1, paraSpaceAfter: 4 }), { x: x + pad, y: cy, w: w - 2 * pad, h: h - (cy - y) - pad, margin: 0, isTextBox: true, valign: "top", objectName: objectName + "-body" });
  }
}
function stat(slide, { x, y, w, h = 1.35, value, label, color = C.accent2, valueSize = 32, fill = C.background2, labelColor = C.text1, objectName = "stat" }) {
  slide.addShape(pres.ShapeType.roundRect, { x, y, w, h, fill: { color: fill }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.08, objectName });
  slide.addText(value, { x: x + 0.18, y: y + 0.1, w: w - 0.36, h: 0.72, fontSize: valueSize, bold: true, color, margin: 0, isTextBox: true, valign: "middle", objectName: objectName + "-value" });
  slide.addText(label, { x: x + 0.18, y: y + 0.82, w: w - 0.36, h: h - 0.9, fontSize: 10.5, color: labelColor, margin: 0, isTextBox: true, valign: "top", objectName: objectName + "-label" });
}
function table(slide, rows, { x, y, w, colW, fontSize = 11, rowH = 0.32, align = null, highlightRows = [], objectName = "table" }) {
  const data = rows.map((r, ri) =>
    r.map((cell, ci) => {
      const isHead = ri === 0;
      const o = typeof cell === "object" && cell !== null && cell.t !== undefined ? cell : { t: String(cell) };
      return {
        text: o.t,
        options: {
          fontSize, bold: isHead || !!o.b, color: isHead ? C.background1 : o.c || C.text1,
          fill: { color: isHead ? H.dk2 : highlightRows.includes(ri) ? "FBF3DD" : ri % 2 === 0 ? H.lt2 : H.lt1 },
          align: o.align || (align ? align[ci] : ci === 0 ? "left" : "center"), valign: "middle", margin: [2, 5, 2, 5],
          border: { type: "solid", pt: 0.5, color: H.accent6 },
        },
      };
    })
  );
  slide.addTable(data, { x, y, w, colW, rowH, objectName });
}
function img(slide, file, { x, y, w, h, objectName = "image" }) {
  slide.addImage({ path: file, x, y, w, h, sizing: { type: "contain", w, h }, objectName });
}
function note(slide, text, { x, y, w, h = 0.5, color = C.accent4, fontSize = 10 }) {
  slide.addText(text, { x, y, w, h, fontSize, color, italic: true, margin: 0, isTextBox: true, valign: "top", objectName: "caption" });
}
function takeaway(slide, text, { y = 6.2, h = 0.62 } = {}) {
  slide.addShape(pres.ShapeType.roundRect, { x: 0.6, y, w: 12.15, h, fill: { color: C.text2 }, line: { color: C.text2, width: 0 }, rectRadius: 0.06, objectName: "takeaway-bg" });
  slide.addText(text, { x: 0.8, y, w: 11.75, h, fontSize: 12.5, bold: true, color: C.background1, margin: 0, isTextBox: true, valign: "middle", objectName: "takeaway" });
}
function darkFooter(s) {
  s.addText(FOOT, { x: 0.6, y: 7.02, w: 10, h: 0.3, fontSize: 9, color: C.accent4, margin: 0, isTextBox: true, objectName: "footer" });
  s.addText(String(slideNo), { x: 12.2, y: 7.02, w: 0.55, h: 0.3, fontSize: 9, color: C.accent4, margin: 0, align: "right", isTextBox: true, objectName: "pageno" });
}

const P = Object.fromEntries(F.profile_w.map((r) => [r.column, r]));
const me = P[F.sel], vs = P[F.vsel], solo = P.solo, loo = P.leave_one_out, gx = P.xai_norm, chain = P.xgchain, prk = P.c_norm, act = P.vshap_action;

// ===================================================================== 1. TITLE
{
  const s = pres.addSlide({ masterName: "PLAIN_DARK" });
  slideNo += 1;
  s.addShape(pres.ShapeType.roundRect, { x: 0.8, y: 0.6, w: 2.1, h: 1.2, fill: { color: C.background1 }, line: { color: C.background1, width: 0 }, rectRadius: 0.08, objectName: "logo-bg" });
  s.addImage({ path: path.join(HERE, "media/image1.png"), x: 0.9, y: 0.68, w: 1.9, h: 1.05, sizing: { type: "contain", w: 1.9, h: 1.05 }, objectName: "logo" });
  s.addText("TRƯỜNG ĐẠI HỌC TÔN ĐỨC THẮNG · KHOA CÔNG NGHỆ THÔNG TIN", { x: 3.2, y: 0.75, w: 9.5, h: 0.4, fontSize: 11, bold: true, color: C.accent6, charSpacing: 1.5, margin: 0, isTextBox: true, objectName: "school" });
  s.addText("BÁO CÁO TIẾN ĐỘ ĐỒ ÁN · TRẢ LỜI GÓP Ý CỦA GIẢNG VIÊN", { x: 3.2, y: 1.15, w: 9.5, h: 0.4, fontSize: 11, bold: true, color: C.accent2, charSpacing: 1.5, margin: 0, isTextBox: true, objectName: "kind" });
  s.addText("Giải thích dự đoán của mạng nơ-ron đồ thị trên mạng chuyền bóng để đánh giá đóng góp tấn công của cầu thủ bóng đá", { x: 0.8, y: 2.25, w: 11.8, h: 1.7, fontSize: 30, bold: true, color: C.background1, margin: 0, isTextBox: true, valign: "top", objectName: "title" });
  s.addText("Mỗi pha bóng là một trò chơi hợp tác giữa các cầu thủ · Giá trị Shapley chính xác chia xác suất của GNN cho từng người · Các phần cộng lại đúng bằng dự đoán", { x: 0.8, y: 4.05, w: 11.3, h: 0.95, fontSize: 14, color: C.accent6, margin: 0, isTextBox: true, valign: "top", objectName: "subtitle" });
  s.addText(runs([{ t: "Nguyễn Thế An", b: true, c: C.background1 }, { t: "MSSV 52300003", c: C.accent6 }, { t: " ", size: 6 }, { t: "Đặng Hữu Nghĩa", b: true, c: C.background1 }, { t: "MSSV 52300227", c: C.accent6 }], { fontSize: 13 }), { x: 0.8, y: 5.45, w: 5, h: 1.4, margin: 0, isTextBox: true, valign: "top", objectName: "students" });
  s.addText(runs([{ t: "Giảng viên hướng dẫn", c: C.accent6 }, { t: "TS. Lê Văn Vang", b: true, c: C.background1 }, { t: " ", size: 6 }, { t: "Tháng 11 / 2026", c: C.accent6 }], { fontSize: 13 }), { x: 8.3, y: 5.45, w: 4.3, h: 1.4, margin: 0, isTextBox: true, valign: "top", align: "right", objectName: "advisor" });
  s.addNotes("Bài này trình bày phần đóng góp chính của đồ án sau khi đổi hướng từ Hybrid Centrality sang giá trị Shapley, và trả lời hai góp ý của thầy về báo cáo 21/11.");
}

// ===================================================================== 2. ĐỔI HƯỚNG
{
  const s = content("Từ giữa kỳ đến nay", "Đóng góp chính đổi từ Hybrid Centrality sang giá trị Shapley của cầu thủ", {
    notes: "Ở giữa kỳ, đóng góp chính là Hybrid Centrality. Dò α trên validation cho α* = 0, tức PageRank không bổ sung thông tin khi đã có điểm từ GNN. Thêm nữa trọng số GNNExplainer không cộng thành dự đoán. Vì vậy đồ án chuyển sang chia công bằng Shapley; phép kết hợp cũ chỉ còn là thí nghiệm ban đầu.",
  });
  card(s, { x: 0.6, y: 1.75, w: 5.85, h: 2.45, head: "Giữa kỳ: Hybrid Centrality", headColor: C.accent4, body: [
    "K_α = α·PageRank + (1−α)·điểm GNNExplainer",
    "Dò α trên validation theo Spearman với xG + xA",
    { t: "Kết quả: α* = 0", b: true, c: C.accent5 },
    "PageRank không bổ sung thông tin về đóng góp tấn công. Điểm kết hợp trùng với điểm GNNExplainer thuần.",
  ] });
  card(s, { x: 6.9, y: 1.75, w: 5.85, h: 2.45, fill: C.text2, head: "Hiện tại: giá trị Shapley chính xác", headColor: C.accent2, body: [
    "Mỗi pha bóng là một trò chơi hợp tác, người chơi là các cầu thủ",
    "v(S) = xác suất GNN dự đoán khi chỉ còn nhóm S",
    { t: "Σ φ = ŷ − v(∅): các phần cộng lại đúng bằng dự đoán", b: true, c: C.accent2 },
    "Không huấn luyện lại: dùng GAT đã có",
  ] });
  bullets(s, [
    { t: "Vì sao bỏ phép kết hợp: α* = 0 lặp lại với Betweenness, Closeness và với GCN.", b: true },
    "Vì sao cần cách chia khác: trọng số GNNExplainer chuẩn hoá cho tổng bằng 1, không có đơn vị, phải tự đặt quy tắc gộp về cầu thủ.",
    "Phép kết hợp với centrality được giữ lại như một thí nghiệm ban đầu; GNNExplainer trở thành phương pháp so sánh.",
  ], { x: 0.6, y: 4.45, w: 12.15, h: 1.55 });
  takeaway(s, "Câu hỏi của đồ án: xác suất của một pha bóng chia cho từng cầu thủ thế nào cho cộng đủ và kiểm chứng được?");
}

// ===================================================================== 3. PHƯƠNG PHÁP SHAPLEY
{
  const s = content("Phương pháp", "Mỗi pha bóng nhiều nhất 11 cầu thủ, nên duyệt hết 2ⁿ nhóm con và tính Shapley chính xác", {
    notes: "Công thức Shapley là trung bình có trọng số của đóng góp biên qua mọi nhóm con. Thông thường phải lấy mẫu vì số nhóm tăng theo 2 mũ n. Ở đây n nhiều nhất 11 nên tính chính xác được. Hàm giá trị được chọn trên validation là thay cầu thủ vắng mặt bằng cầu thủ trung bình.",
  });
  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 1.75, w: 12.15, h: 0.95, fill: { color: C.background2 }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.08, objectName: "formula-bg" });
  s.addText("φ_i  =  Σ_{S ⊆ N∖{i}}   |S|! · (n − |S| − 1)! / n!   ·   ( v(S ∪ {i}) − v(S) )", { x: 0.8, y: 1.75, w: 11.75, h: 0.95, fontSize: 19, italic: true, color: C.text2, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "formula" });
  stat(s, { x: 0.6, y: 2.95, w: 2.85, value: int(F.n_graphs), label: "đồ thị pha bóng của Euro 2024" });
  stat(s, { x: 3.7, y: 2.95, w: 2.85, value: int(F.n_subsets), label: "nhóm con được chạy qua GNN, không lấy mẫu" });
  stat(s, { x: 6.8, y: 2.95, w: 2.85, value: F.max_gap.toExponential(0).replace("e-", "·10⁻").replace("⁻16", "⁻¹⁶"), label: "sai lệch lớn nhất giữa Σφ và ŷ − v(∅)", valueSize: 28 });
  stat(s, { x: 9.9, y: 2.95, w: 2.85, value: "0", label: "lần huấn luyện lại; dùng GAT seed 42 đã lưu" });
  bullets(s, [
    { t: "Người chơi là cầu thủ (đỉnh của đồ thị), không phải đặc trưng như trong thư viện SHAP.", b: true },
    "\"Chỉ còn nhóm S\" có hai cách hiểu: xoá hẳn cầu thủ vắng mặt, hoặc thay bằng cầu thủ trung bình. Validation chọn cách thay bằng trung bình (xoá hẳn tạo ra đồ thị mô hình chưa từng thấy).",
    "Điểm cầu thủ theo trận = tổng φ qua mọi pha bóng của trận. Đánh giá trên test Euro và trên World Cup 2022, nơi mọi trận đều chưa từng thấy.",
  ], { x: 0.6, y: 4.6, w: 12.15, h: 1.5 });
  takeaway(s, `GAT dự đoán kém VAEP-lite (AUC-ROC ${f3(F.gat.auc_roc)} so với ${f3(F.vaep.auc_roc)}). Nó được chọn vì đầu vào là cả tập cầu thủ của pha bóng.`);
}

// ===================================================================== 4. VÍ DỤ
{
  const ex = F.example;
  const s = content("Ví dụ", "Bàn thắng của Fabián Ruiz: xác suất của pha bóng được chia cho năm cầu thủ tham gia", {
    notes: "Tây Ban Nha gặp Croatia, pha bóng thuộc tập test. Các bậc cộng lại đúng bằng khoảng cách từ mức nền đến dự đoán. Ba cầu thủ không sút, không kiến tạo vẫn được ghi phần triển khai bóng. Hình cho một pha bóng cụ thể nên được đọc như minh hoạ.",
  });
  img(s, path.join(OUT, "shapley", `waterfall_${ex.match_id}_${ex.possession}.png`), { x: 0.6, y: 1.7, w: 7.6, h: 4.35 });
  const rows = [["Cầu thủ", "Giá trị Shapley"]].concat(ex.players.map((p) => [p.name, sg(p.phi)]));
  rows.push([{ t: "Mức nền v(∅)", c: C.accent4 }, { t: f3(ex.v_empty), c: C.accent4 }]);
  rows.push([{ t: "Dự đoán của GNN", b: true }, { t: f3(ex.y_hat), b: true }]);
  table(s, rows, { x: 8.5, y: 1.75, w: 4.25, colW: [2.65, 1.6], fontSize: 11.5, rowH: 0.36 });
  note(s, `${ex.team}, trận ${ex.match_id}, pha bóng ${ex.possession}. Mức nền cộng các phần bằng dự đoán.`, { x: 8.5, y: 1.85 + 0.36 * rows.length, w: 4.25, h: 0.6 });
  takeaway(s, "Chỉ số bàn thắng kỳ vọng và kiến tạo kỳ vọng (xG + xA) ghi 0 cho ba người không sút, không chuyền cuối. Shapley vẫn chấm họ.");
}

// ===================================================================== 5. KẾT QUẢ CHÍNH
{
  const s = content("Kết quả", "Về tương quan với xG + xA, Shapley ngang GNNExplainer và xGChain, cao hơn các chỉ số còn lại", {
    notes: "Tương quan Spearman theo từng đội trong từng trận. Trên cả hai giải, Shapley không khác biệt có ý nghĩa với GNNExplainer. Đây chính là điểm thầy nêu trong góp ý thứ hai, và là lý do các slide sau không dựa vào tiêu chí này.",
  });
  const rows = [["Cách ghi công", `ρ test Euro (${F.n_tm_e} đội-trận)`, "p so với Shapley", `ρ World Cup (${F.n_tm_w} đội-trận)`, "p so với Shapley"]].concat(
    F.rho_table.map((r, i) => [{ t: r.name, b: i === 0 }, { t: f3(r.rho_e), b: i === 0 }, pv(r.p_e), { t: f3(r.rho_w), b: i === 0 }, pv(r.p_w)])
  );
  table(s, rows, { x: 0.6, y: 1.75, w: 12.15, colW: [3.75, 2.4, 1.8, 2.4, 1.8], fontSize: 12, rowH: 0.42, highlightRows: [1] });
  note(s, "ρ: tương quan hạng Spearman giữa điểm cầu thủ và xG + xA trong từng đội của từng trận, lấy trung bình. p: kiểm định Wilcoxon ghép cặp.", { x: 0.6, y: 4.8, w: 12.15, h: 0.4 });
  bullets(s, [
    "World Cup 2022 dùng nguyên mô hình huấn luyện trên Euro, không tinh chỉnh.",
    { t: "Không kết luận Shapley tương quan với xG + xA tốt hơn GNNExplainer hay xGChain.", b: true },
  ], { x: 0.6, y: 5.25, w: 12.15, h: 0.85 });
  takeaway(s, "Nếu chỉ nhìn tiêu chí này thì chưa thấy được Shapley hơn gì. Hai góp ý của thầy xuất phát từ đây.");
}

// ===================================================================== 6. GÓP Ý 1
{
  const s = content("Góp ý 1 của giảng viên", "Sao không dùng TreeSHAP trên VAEP-lite? Đã chạy: tương quan ngang nhau, nhưng công chia cho rất ít người", {
    notes: "VAEP-lite dự đoán tốt hơn GAT và giải thích được bằng TreeSHAP. Em quy các đặc trưng của mỗi hành động về người thực hiện. Kết quả: tương quan với xG + xA ngang Shapley. Nhưng mỗi trạng thái của VAEP-lite chỉ chứa ba hành động gần nhất, nên công chỉ đến tối đa ba người.",
  });
  card(s, { x: 0.6, y: 1.75, w: 5.6, h: 2.5, head: "Cách làm", body: [
    "VAEP-lite: 46 đặc trưng của một trạng thái = hành động hiện tại + hai hành động liền trước.",
    "TreeSHAP chia dự đoán cho 46 đặc trưng; 12 đặc trưng mô tả một hành động được quy về người thực hiện hành động đó.",
    "Điểm pha bóng của VAEP-lite là tổng lồng nhau, bằng đúng xác suất ở hành động cuối. Chia nó theo TreeSHAP chỉ đụng tới ba hành động cuối.",
  ], bodySize: 11 });
  table(s, [
    ["", "Shapley trên GNN", "TreeSHAP trên VAEP-lite", "p"],
    ["ρ xG + xA, test Euro", f3(F.vshap.shap_e), f3(F.vshap.rho_e), pv(F.vshap.p_e)],
    ["ρ xG + xA, World Cup", f3(F.vshap.shap_w), f3(F.vshap.rho_w), pv(F.vshap.p_w)],
  ], { x: 6.5, y: 1.75, w: 6.25, colW: [2.2, 1.55, 1.75, 0.75], fontSize: 11.5, rowH: 0.42 });
  note(s, "Trên World Cup, VAEP-lite khớp trên Euro được áp dụng nguyên trạng, như GNN.", { x: 6.5, y: 3.1, w: 6.25, h: 0.35 });
  stat(s, { x: 6.5, y: 3.55, w: 1.95, h: 1.5, value: f2(F.coverage.players_w), label: "cầu thủ trung bình trong một pha bóng", valueSize: 28 });
  stat(s, { x: 8.65, y: 3.55, w: 1.95, h: 1.5, value: f2(F.coverage.credited_w), label: "người được TreeSHAP chia điểm, tối đa 3", color: C.accent5, valueSize: 28 });
  stat(s, { x: 10.8, y: 3.55, w: 1.95, h: 1.5, value: pct(F.coverage.zero_w), label: "cầu thủ tham gia nhận đúng 0 điểm", color: C.accent5, valueSize: 28 });
  bullets(s, [
    { t: "Phải ghi nhận: nếu chỉ cần một điểm số tương quan với xG + xA thì không cần GNN.", b: true },
    `Người thực hiện hành động cuối giữ ${pct(F.coverage.last_w)} tổng điểm của TreeSHAP trên VAEP-lite. xG + xA cũng chỉ ghi công người sút và người chuyền cuối, nên hai thứ này cùng nhìn một chỗ.`,
  ], { x: 0.6, y: 4.5, w: 5.6, h: 1.55, fontSize: 11.5 });
  takeaway(s, "Câu \"điều mô hình cây không cho\" trong báo cáo 21/11 là sai. Khác biệt là phạm vi đầu vào: ba hành động cuối so với cả tập cầu thủ.");
}

// ===================================================================== 7. AI ĐƯỢC CHIA CÔNG
{
  const nf = F.nonfinisher;
  const s = content("Góp ý 1 · khác biệt thật sự", "Hơn nửa số cầu thủ trong một pha có sút không sút cũng không chuyền quyết định. Ai chấm điểm cho họ?", {
    notes: "Người sút và người chuyền quyết định lấy từ dữ liệu StatsBomb; cả hai mô hình đều không thấy vì đặc trưng bị cắt trước cú sút. Shapley chia cho nhóm còn lại khoảng một phần ba tổng điểm. TreeSHAP trên VAEP-lite gần như không chia gì.",
  });
  stat(s, { x: 0.6, y: 1.75, w: 3.85, h: 1.6, value: pct(nf.share_participants_w), label: `cầu thủ tham gia không sút, không chuyền quyết định (${int(nf.n_shot_w)} pha có sút, World Cup)`, color: C.text2 });
  stat(s, { x: 4.75, y: 1.75, w: 3.85, h: 1.6, value: pct(nf.shap_w), label: "tổng điểm Shapley dành cho nhóm này", color: C.accent1 });
  stat(s, { x: 8.9, y: 1.75, w: 3.85, h: 1.6, value: pct(nf.vshap_w, 1), label: "tổng điểm TreeSHAP trên VAEP-lite dành cho nhóm này", color: C.accent5 });
  card(s, { x: 0.6, y: 3.6, w: 5.9, h: 2.35, head: "Nhóm cầu thủ có xG + xA = 0", body: [
    `Khoảng ${pct(nf.zero_label_w)} số cầu thủ-trận có xG + xA bằng 0, nên xG + xA không xếp hạng được họ.`,
    "Phép đo: trong nhóm này, điểm của cách chấm có tương quan với xGBuildup (tham gia vào pha có sút mà không kết thúc) không?",
    { t: `Shapley ${f3(nf.buildup_shap_w)}   ·   TreeSHAP trên VAEP-lite ${f3(nf.buildup_vshap_w)}`, b: true, c: C.accent1 },
  ], bodySize: 11.5 });
  card(s, { x: 6.85, y: 3.6, w: 5.9, h: 2.35, head: "Lập luận thay cho câu cũ", body: [
    "GNN không được chọn vì dự đoán tốt hơn, cũng không vì mô hình cây không giải thích được.",
    "Nó được chọn vì đầu vào là toàn bộ tập cầu thủ của pha bóng, nên dự đoán chia được cho mọi người tham gia.",
    "Muốn làm vậy với mô hình cây thì phải đổi đầu vào thành đặc trưng của từng cầu thủ; lúc đó nó không còn là VAEP.",
  ], bodySize: 11.5 });
  takeaway(s, "TreeSHAP trên VAEP-lite trả lời \"ai thực hiện hành động cuối\". Đồ án cần chia công cho mọi cầu thủ của pha bóng.");
}

// ===================================================================== 8. GÓP Ý 2 – HỒ SƠ
{
  const s = content("Góp ý 2 của giảng viên", "Shapley hơn gì khi tương quan không vượt trội? Xét trên nhiều tiêu chí, nó không đứng đầu tiêu chí tương quan nào", {
    notes: "Bảng trên World Cup, mọi trận đều chưa thấy. Điểm một mình, tức giá trị của từng người khi không có ai khác, tương quan với xG + xA cao hơn Shapley và ổn định hơn. GNNExplainer và PageRank phân biệt người triển khai tốt hơn. Em ghi thẳng các kết quả này.",
  });
  const order = [F.sel, "leave_one_out", "solo", "xai_norm", F.vsel, "vshap_action", "xgchain", "c_norm"];
  const rows = [["Cách chấm", "ρ xG + xA", "ρ người triển khai", "Ổn định", "Nhận 0 điểm", "Tổng / dự đoán", "Xoá top-1"]].concat(
    order.filter((c) => P[c]).map((c, i) => {
      const r = P[c];
      return [{ t: r.name, b: i === 0 }, f3(r.rho), f3(r.buildup), f2(r.stability), r.zero === null ? "–" : pct(r.zero), r.sum_ratio === null ? "–" : pct(r.sum_ratio), f3(r.deletion)];
    })
  );
  table(s, rows, { x: 0.6, y: 1.75, w: 12.15, colW: [3.55, 1.3, 1.75, 1.15, 1.4, 1.6, 1.4], fontSize: 11.5, rowH: 0.385, highlightRows: [1] });
  note(s, `World Cup 2022, ${F.n_tm_w} đội-trận. ρ người triển khai: Spearman với xGBuildup trong nhóm cầu thủ có xG + xA = 0. Ổn định: Spearman giữa điểm mỗi 90 phút ở các trận lẻ và các trận chẵn. Xoá top-1: mức giảm dự đoán khi bỏ cầu thủ điểm cao nhất (ngẫu nhiên ${f3(F.deletion.random_w)}, tối đa ${f3(F.deletion.max_w)}). Dấu – là không áp dụng.`, { x: 0.6, y: 5.3, w: 12.15, h: 0.75, fontSize: 9.5 });
  takeaway(s, `Shapley thua "một mình" về xG + xA (${f3(me.rho)} so với ${f3(solo.rho)}) và thua GNNExplainer, PageRank ở người triển khai. Giá trị của nó nằm ở chỗ khác.`);
}

// ===================================================================== 9. CỘNG ĐỦ
{
  const s = content("Góp ý 2 · ý nghĩa của Shapley", "Chỉ Shapley cộng đủ thành dự đoán, và không yếu rõ ở tiêu chí nào", {
    notes: "Hai cách chấm đơn giản hơn trên cùng GNN là hai đầu mút của trung bình mà Shapley lấy. Bỏ từng người một chỉ cộng lại được khoảng hai phần ba dự đoán. Từng người một mình thì cộng thừa. Mỗi cách chấm khác đều có một cột yếu rõ.",
  });
  stat(s, { x: 0.6, y: 1.75, w: 3.85, h: 1.55, value: pct(me.sum_ratio), label: "Shapley: tổng điểm các cầu thủ bằng đúng dự đoán", color: C.accent1 });
  stat(s, { x: 4.75, y: 1.75, w: 3.85, h: 1.55, value: pct(loo.sum_ratio), label: "Bỏ từng người một, v(N) − v(N∖i): bỏ sót phần công mà nhiều người thay nhau gánh", color: C.accent5 });
  stat(s, { x: 8.9, y: 1.75, w: 3.85, h: 1.55, value: pct(solo.sum_ratio), label: "Từng người một mình, v({i}) − v(∅): đếm trùng phần công chung", color: C.accent5 });
  const d = F.gx_stab_diff_w;
  table(s, [
    ["Cách chấm", "Cột yếu rõ (World Cup)"],
    ["Bỏ từng người một (phép che)", `ρ xG + xA ${f3(loo.rho)}, ổn định ${f2(loo.stability)}`],
    ["Từng người một mình", `cộng thừa thành ${pct(solo.sum_ratio)}, không phải phép chia`],
    ["GNNExplainer", `ổn định ${f2(gx.stability)} (thấp hơn Shapley ${f2(d.d_stability)}, CI 95% ${sg(d.d_stability_ci_low, 2)} đến ${sg(d.d_stability_ci_high, 2)}); xoá top-1 chỉ giảm ${f3(gx.deletion)}`],
    ["TreeSHAP trên VAEP-lite", `${pct(vs.zero)} cầu thủ tham gia nhận 0; ρ người triển khai ${f3(vs.buildup)}`],
    ["xGChain", `ổn định ${f2(chain.stability)}`],
    ["PageRank", `ρ xG + xA ${f3(prk.rho)}`],
  ], { x: 0.6, y: 3.55, w: 12.15, colW: [3.6, 8.55], fontSize: 11.5, rowH: 0.345, align: ["left", "left"] });
  takeaway(s, "Đóng góp: một phép chia xác suất của pha bóng cho mọi cầu thủ tham gia, cộng đủ thành dự đoán, đã kiểm chứng trên nhiều tiêu chí.");
}

// ===================================================================== 10. TƯƠNG TÁC
{
  const it = F.interaction;
  const s = content("Vì sao phải xét mọi nhóm con", "Mô hình không cộng tính: hai người kết thúc một pha bóng thay thế được cho nhau", {
    notes: "Chỉ số tương tác Shapley giữa hai cầu thủ, tính chính xác từ cùng bảng giá trị. Cặp người kiến tạo và người sút có tương tác âm ở hơn tám mươi phần trăm số pha bóng. Có một người ở vị trí đó là mô hình đã biết bóng vào vùng nguy hiểm. Vì vậy bỏ từng người một chấm thấp chính những người kết thúc.",
  });
  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 1.75, w: 12.15, h: 0.75, fill: { color: C.background2 }, line: { color: C.accent6, width: 0.75 }, rectRadius: 0.08, objectName: "formula-bg" });
  s.addText("I_ij = Σ_{S ⊆ N∖{i,j}}  |S|!·(n − |S| − 2)! / (n − 1)!  ·  ( v(S∪{i,j}) − v(S∪{i}) − v(S∪{j}) + v(S) )", { x: 0.8, y: 1.75, w: 11.75, h: 0.75, fontSize: 15, italic: true, color: C.text2, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "formula" });
  stat(s, { x: 0.6, y: 2.75, w: 2.85, h: 1.5, value: pct(it.abs_pair / it.abs_phi), label: "độ lớn tương tác của một cặp so với giá trị Shapley của một cầu thủ", valueSize: 28 });
  stat(s, { x: 3.65, y: 2.75, w: 2.85, h: 1.5, value: sg(it.key_w), label: `tương tác trung bình của cặp (kiến tạo, sút), World Cup; các cặp khác ${sg(it.other_w)}`, color: C.accent5, valueSize: 28 });
  stat(s, { x: 0.6, y: 4.45, w: 2.85, h: 1.5, value: pct(it.key_neg_w), label: "số pha có sút mà cặp này tương tác âm", color: C.accent5, valueSize: 28 });
  stat(s, { x: 3.65, y: 4.45, w: 2.85, h: 1.5, value: f2(it.key_pct_w), label: "phân vị xếp hạng của cặp này trong pha bóng (ngẫu nhiên = 0.50)", color: C.accent5, valueSize: 28 });
  const rows = [["Đội", "Cặp cầu thủ (Euro 2024)", "Σ I", "Số pha chung"]]
    .concat(it.bottom.slice(0, 5).map((r) => [r.team, r.pair, { t: sg(r.sum, 1), c: C.accent5 }, String(r.n)]))
    .concat(it.top.slice(0, 2).map((r) => [r.team, r.pair, { t: sg(r.sum, 1), c: C.accent1 }, String(r.n)]));
  table(s, rows, { x: 6.8, y: 2.75, w: 5.95, colW: [1.25, 3.0, 0.7, 1.0], fontSize: 10, rowH: 0.31, align: ["left", "left", "center", "center"] });
  note(s, "Âm nhất: các cặp tấn công chủ lực của cùng một đội. Dương nhất: trung vệ với thủ môn. Đây không phải bảng xếp hạng cặp phối hợp; nó mô tả cấu trúc mà mô hình học được.", { x: 6.8, y: 2.85 + 0.31 * rows.length, w: 5.95, h: 0.6, fontSize: 9.5 });
  takeaway(s, "Bỏ một người kết thúc thì người kia vẫn giữ dự đoán, nên phép che chấm thấp họ; \"một mình\" lại đếm trùng. Shapley lấy trung bình qua mọi nhóm.");
}

// ===================================================================== 11. SEED
{
  const sd = F.seeds;
  const s = content("Độ vững", "Đổi lần huấn luyện, xếp hạng cầu thủ cả giải gần như giữ nguyên", {
    notes: "Shapley được tính lại trên hai mô hình GAT seed 43 và 44 đã lưu, không huấn luyện gì thêm. Điểm tổng hợp của cầu thủ rất vững. Lời giải thích cho một pha bóng cụ thể thì phụ thuộc mô hình nhiều hơn. Seed 42 dùng trong báo cáo không phải seed cho kết quả cao nhất.",
  });
  stat(s, { x: 0.6, y: 1.75, w: 3.85, h: 1.5, value: `${f2(sd.season_min)} – ${f2(sd.season_max)}`, label: "tương quan xếp hạng cả giải giữa các seed (Euro và World Cup)", color: C.accent1, valueSize: 28 });
  stat(s, { x: 4.75, y: 1.75, w: 3.85, h: 1.5, value: `${f2(sd.team_min)} – ${f2(sd.team_max)}`, label: "tương quan điểm cầu thủ trong từng đội của từng trận (test Euro)", color: C.accent1, valueSize: 28 });
  stat(s, { x: 8.9, y: 1.75, w: 3.85, h: 1.5, value: `${f2(sd.poss_min)} – ${f2(sd.poss_max)}`, label: "tương quan giá trị Shapley trong từng pha bóng: thấp hơn", color: C.accent2, valueSize: 28 });
  const rows = [["Mô hình GAT", "AUC-PR (test Euro)", "ρ xG + xA (test Euro)", "Ổn định (Euro)", "ρ xG + xA (World Cup)", "Ổn định (World Cup)"]].concat(
    sd.rows.map((r) => [`seed ${r.seed}` + (r.seed === "42" ? " (dùng trong báo cáo)" : ""), f3(r.auc_pr), f3(r.rho_e), f2(r.stab_e), f3(r.rho_w), f2(r.stab_w)])
  );
  table(s, rows, { x: 0.6, y: 3.55, w: 12.15, colW: [3.15, 1.8, 1.9, 1.6, 2.0, 1.7], fontSize: 11.5, rowH: 0.4 });
  bullets(s, [
    "Seed 42 không phải seed cho kết quả cao nhất, tức kết quả trong báo cáo không do chọn seed.",
    "GNNExplainer chưa được chạy lại trên hai seed kia (tốn nhiều giờ CPU), nên đây là so Shapley với chính nó.",
  ], { x: 0.6, y: 5.3, w: 12.15, h: 0.8, fontSize: 11.5 });
  takeaway(s, "Điểm tổng hợp của cầu thủ thì vững. Hình chia công của một pha bóng cụ thể nên được đọc như minh hoạ.");
}

// ===================================================================== 12. ĐÍNH CHÍNH
{
  const s = content("Đính chính", "Bốn điểm trong báo cáo 21/11 đã được sửa sau khi rà lại toàn bộ quy trình", {
    notes: "Khi rà lại để trả lời thầy, em tìm ra các điểm này. Quan trọng nhất là độ ổn định của GNNExplainer đã bị đo thiệt; đo công bằng thì khoảng cách với Shapley hẹp lại nhưng không mất.",
  });
  table(s, [
    ["Nội dung", "Báo cáo 21/11", "Sau khi sửa", "Nguyên nhân"],
    ["Lý do chọn GNN", "\"điều mô hình cây không cho\"", "phạm vi đầu vào của mô hình", "câu cũ sai; đã chạy đối chứng TreeSHAP"],
    ["Độ ổn định của GNNExplainer (Euro)", "0.65", f2(F.profile_e.find((r) => r.column === "xai_norm").stability), "đã đo trên điểm chuẩn hoá trong đội rồi mới chia theo phút"],
    ["Đội hình tiêu biểu UEFA: GNNExplainer", "6 / 10", "9 / 10, bằng Shapley", "cùng nguyên nhân; phép này không phân biệt được hai cách"],
    ["Loạt sút luân lưu", "tính vào xG + xA, xT, VAEP-lite", "đã loại ở bước tiền xử lý", "24 quả ở Euro; không đồ thị pha bóng nào đổi"],
  ], { x: 0.6, y: 1.75, w: 12.15, colW: [3.0, 2.6, 2.6, 3.95], fontSize: 11.5, rowH: 0.56, align: ["left", "center", "center", "left"] });
  bullets(s, [
    `Sau khi sửa: ổn định của Shapley trên Euro ${f2(F.profile_e.find((r) => r.column === F.sel).stability)} so với ${f2(F.profile_e.find((r) => r.column === "xai_norm").stability)}; trên World Cup ${f2(me.stability)} so với ${f2(gx.stability)}.`,
    { t: "Phần lớn trận Euro thuộc tập huấn luyện của GNN, nên với độ ổn định và xếp hạng cả giải, World Cup là con số chính.", b: true },
    `Tương quan của Shapley với xG + xA trên test Euro không đổi (${f3(F.vshap.shap_e)}); mô hình GNN và giá trị Shapley của từng pha bóng giữ nguyên.`,
  ], { x: 0.6, y: 4.75, w: 12.15, h: 1.35, fontSize: 11.5 });
  takeaway(s, "Khoảng cách về độ ổn định với GNNExplainer hẹp hơn báo cáo trước đã ghi, nhưng vẫn còn và có ý nghĩa thống kê trên World Cup.");
}

// ===================================================================== 13. PHÂN ĐỊNH VỚI KHOÁ LUẬN
{
  const s = content("Phạm vi", "Đồ án này và khoá luận cùng hướng chung bài toán nền, khác câu hỏi, đối tượng giải thích và cách kiểm chứng", {
    notes: "Hai đề tài cùng dùng StatsBomb và cùng dự đoán pha bóng có sút bằng GNN. Khoá luận giải thích ở mức đường chuyền và xây chỉ số trung tâm lai theo mùa. Đồ án chia xác suất của từng pha bóng cho từng cầu thủ. Hai giá trị α khác nhau vì chọn theo hai nhãn khác nhau.",
  });
  table(s, [
    ["", "Khoá luận (Premier League 2015/16)", "Đồ án này (Euro 2024)"],
    ["Câu hỏi", "Kiến trúc GNN nào dự đoán tốt; chỉ số trung tâm lai xếp hạng cầu thủ cả mùa", "Chia xác suất của một pha bóng cho từng cầu thủ, cộng đủ và kiểm chứng được"],
    ["Kiểm thử ngoài", "La Liga 2015/16", "World Cup 2022"],
    ["Mô hình và mốc so sánh", "4 kiến trúc GNN và 3 mô hình bảng, 5 seed", "GCN, GATv2; mốc là chỉ số bóng đá: xT, VAEP-lite, xGChain, xGBuildup"],
    ["Đối tượng giải thích", "Đường chuyền: GNNExplainer, PGExplainer, che từng cạnh", "Cầu thủ: Shapley chính xác, tương tác giữa hai cầu thủ"],
    ["Điểm cầu thủ", "α·hạng Betweenness + (1−α)·hạng điểm XAI, theo mùa, α* = 0.70", "Tổng giá trị Shapley theo trận; phép kết hợp cho α* = 0, không dùng"],
    ["Kiểm chứng", "xT, xA, key pass mỗi 90 phút", "xG + xA, người triển khai, cộng đủ, xoá cầu thủ, seed, đối chứng TreeSHAP"],
  ], { x: 0.6, y: 1.75, w: 12.15, colW: [2.35, 4.9, 4.9], fontSize: 10.5, rowH: 0.47, align: ["left", "left", "left"] });
  card(s, { x: 0.6, y: 5.15, w: 12.15, h: 0.95, head: "Vì sao α* = 0.70 ở khoá luận mà α* = 0 ở đồ án", body: [
    `Khoá luận chọn α theo xT mỗi 90 phút, nhãn đo việc đưa bóng lên; đồ án chọn theo xG + xA. Trong chính dữ liệu của đồ án, đổi nhãn sang xT thì α* trên validation là ${f2(F.alpha_xt)}. Hai kết quả không mâu thuẫn.`,
  ], bodySize: 11, headSize: 12, pad: 0.12 });
  takeaway(s, "Đồ án không dùng PGExplainer, không che từng đường chuyền, không so kiến trúc GNN hay mô hình bảng.");
}

// ===================================================================== 14. KẾT LUẬN
{
  const s = content("Kết luận", "Shapley không thắng về tương quan; nó là phép chia duy nhất cộng đủ cho mọi cầu thủ tham gia", {
    dark: true,
    notes: "Tóm lại ba ý: trả lời góp ý một, trả lời góp ý hai, và phần đính chính. Bốn câu xin ý kiến thầy nằm trong bản phản hồi ngày 25/11.",
  });
  const items = [
    ["1", "Góp ý 1", `TreeSHAP trên VAEP-lite ngang Shapley về xG + xA (${f3(F.vshap.rho_w)} so với ${f3(F.vshap.shap_w)} trên World Cup) nhưng để ${pct(F.coverage.zero_w)} cầu thủ tham gia nhận 0.`],
    ["2", "Góp ý 2", `Chỉ Shapley cộng đủ thành dự đoán (${pct(loo.sum_ratio)} và ${pct(solo.sum_ratio)} với hai cách đơn giản hơn) và không yếu rõ ở tiêu chí nào.`],
    ["3", "Độ vững", `Xếp hạng cầu thủ cả giải giữ ở ${f2(F.seeds.season_min)} đến ${f2(F.seeds.season_max)} khi đổi seed; lặp lại trên World Cup 2022 không tinh chỉnh.`],
    ["4", "Trung thực", `"Một mình" tương quan với xG + xA cao hơn (${f3(solo.rho)}); GNNExplainer và PageRank phân biệt người triển khai tốt hơn. Đã ghi trong báo cáo.`],
  ];
  items.forEach((k, i) => {
    const x = 0.6 + (i % 2) * 6.2, y = 1.8 + Math.floor(i / 2) * 1.85;
    s.addShape(pres.ShapeType.roundRect, { x, y, w: 5.95, h: 1.65, fill: { color: "174D3B" }, line: { color: "2A6B54", width: 0.75 }, rectRadius: 0.08, objectName: "concl-card" });
    s.addText(k[0], { x: x + 0.15, y: y + 0.15, w: 0.6, h: 0.6, fontSize: 26, bold: true, color: C.accent2, margin: 0, isTextBox: true, objectName: "concl-num" });
    s.addText(k[1], { x: x + 0.85, y: y + 0.15, w: 4.9, h: 0.4, fontSize: 13.5, bold: true, color: C.background1, margin: 0, isTextBox: true, objectName: "concl-title" });
    s.addText(k[2], { x: x + 0.85, y: y + 0.58, w: 4.9, h: 1.0, fontSize: 10.5, color: C.accent6, margin: 0, isTextBox: true, valign: "top", objectName: "concl-body" });
  });
  s.addText([{ text: "Xin ý kiến thầy: ", options: { bold: true, color: C.accent2, fontSize: 11.5 } }, { text: "cách phát biểu đóng góp như trên đã đủ chặt chưa; nên trình bày điểm \"một mình\" sâu tới đâu; có nhãn nào tốt hơn xGBuildup để kiểm chứng người triển khai; phân định với khoá luận đã đủ chưa.", options: { color: C.background1, fontSize: 11.5 } }], { x: 0.6, y: 5.65, w: 12.15, h: 0.85, margin: 0, isTextBox: true, valign: "top", objectName: "plan" });
}

// ===================================================================== 15. CẢM ƠN
{
  const s = pres.addSlide({ masterName: "PLAIN_DARK" });
  slideNo += 1;
  s.addText("Em cảm ơn thầy đã đọc và góp ý", { x: 0.8, y: 2.3, w: 11.7, h: 1.6, fontSize: 40, bold: true, color: C.background1, margin: 0, isTextBox: true, valign: "middle", objectName: "thanks-title" });
  s.addText("Chi tiết: BaoCaoTienDo_25-11-2026.docx và mục 4.6, 5.8–5.11 của báo cáo tổng kết", { x: 0.8, y: 3.95, w: 11.7, h: 0.6, fontSize: 16, color: C.accent2, margin: 0, isTextBox: true, objectName: "thanks-sub" });
  s.addText(runs([{ t: "Nguyễn Thế An · 52300003", c: C.accent6 }, { t: "Đặng Hữu Nghĩa · 52300227", c: C.accent6 }, { t: "GVHD: TS. Lê Văn Vang", c: C.accent6 }], { fontSize: 13 }), { x: 0.8, y: 5.2, w: 8, h: 1.3, margin: 0, isTextBox: true, valign: "top", objectName: "thanks-team" });
  darkFooter(s);
  s.addNotes("Cảm ơn thầy.");
}

(async () => {
  await pres.writeFile({ fileName: OUTFILE });
  await applyTheme(OUTFILE, THEME);
  console.log("written", OUTFILE, "slides:", slideNo);
})().catch((e) => { console.error(e); process.exit(1); });
