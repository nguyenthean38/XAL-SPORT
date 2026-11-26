"""Dựng tài liệu ôn tập của đồ án (Word): đọc xong hiểu toàn bộ dự án, lý do chọn mô hình, và các câu hỏi có thể gặp.

Mọi con số đọc từ outputs/slides_talk/facts.json và facts_more.json (sinh bởi scripts/slides/make_figures*.py),
tức là từ chính file kết quả của pipeline. Hình lấy từ outputs/slides_talk/.
Dùng: python -X utf8 scripts/tools/build_study_guide.py   →  TaiLieuOnTap_DoAn.docx
"""
import json
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "outputs" / "slides_talk"
F = json.loads((FIG / "facts.json").read_text(encoding="utf-8"))
G = json.loads((FIG / "facts_more.json").read_text(encoding="utf-8"))
OUT = ROOT / "TaiLieuOnTap_DoAn.docx"
GREEN, GOLD, INK, MUTED = RGBColor(0x0F, 0x3D, 0x2E), RGBColor(0xB0, 0x7A, 0x10), RGBColor(0x1C, 0x24, 0x20), RGBColor(0x5A, 0x66, 0x60)

vn = lambda v, d=3: f"{v:.{d}f}".replace(".", ",")
pct = lambda v, d=0: f"{100 * v:.{d}f}".replace(".", ",") + "%"
sg = lambda v, d=3: ("+" if v >= 0 else "−") + vn(abs(v), d)
num = lambda v: f"{int(round(v)):,}".replace(",", ".")
pv = lambda p: "< 0,001" if p < 0.001 else vn(p, 3 if p < 0.1 else 2)


def sci(v):
    """2,2e-16 → 2·10⁻¹⁶"""
    import math
    e = math.floor(math.log10(v))
    return f"{v / 10 ** e:.0f}·10" + str(e).replace("-", "⁻").translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"))


doc = Document()
sec = doc.sections[0]
sec.left_margin = sec.right_margin = Cm(2.2)
sec.top_margin = sec.bottom_margin = Cm(2.0)
st = doc.styles["Normal"]
st.font.name = "Segoe UI"; st.font.size = Pt(11); st.font.color.rgb = INK
st.element.rPr.rFonts.set(qn("w:eastAsia"), "Segoe UI")
for lvl, size in ((1, 17), (2, 13.5), (3, 12)):
    h = doc.styles[f"Heading {lvl}"]
    h.font.name = "Segoe UI"; h.font.size = Pt(size); h.font.bold = True; h.font.color.rgb = GREEN
    h.element.rPr.rFonts.set(qn("w:eastAsia"), "Segoe UI")


def runs(par, text, size=None, color=None):
    """Chèn văn bản có **đậm**."""
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not part:
            continue
        r = par.add_run(part)
        r.bold = i % 2 == 1
        if size:
            r.font.size = Pt(size)
        if color is not None:
            r.font.color.rgb = color


def H(text, level=1):
    h = doc.add_heading(text, level)
    h.paragraph_format.space_before = Pt(16 if level == 1 else 11)
    h.paragraph_format.space_after = Pt(5)
    return h


def P(text, after=6, color=None, size=None, italic=False):
    par = doc.add_paragraph()
    par.paragraph_format.space_after = Pt(after)
    par.paragraph_format.line_spacing = 1.2
    runs(par, text, size, color)
    if italic:
        for r in par.runs:
            r.italic = True
    return par


def B(items, style="List Bullet"):
    for it in items:
        par = doc.add_paragraph(style=style)
        par.paragraph_format.space_after = Pt(3)
        par.paragraph_format.line_spacing = 1.2
        runs(par, it)


def shade(cell, hex_):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hex_)
    tcPr.append(shd)


def T(headers, rows, widths=None, hl=(), size=10):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h_ in enumerate(headers):
        c = t.rows[0].cells[i]; c.text = ""
        r = c.paragraphs[0].add_run(h_); r.bold = True; r.font.size = Pt(size); r.font.color.rgb = RGBColor(255, 255, 255)
        shade(c, "0F3D2E")
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            runs(cells[i].paragraphs[0], str(val), size)
            if ri in hl:
                shade(cells[i], "FBF1D9")
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def FIGURE(name, caption, width=15.5):
    doc.add_picture(str(FIG / name), width=Cm(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    c = P(caption, after=10, color=MUTED, size=9.5, italic=True)
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER


def BOX(title, text):
    """Khung nhấn: bảng một ô nền nhạt."""
    t = doc.add_table(rows=1, cols=1); t.style = "Table Grid"
    c = t.rows[0].cells[0]; shade(c, "F1F6F2"); c.text = ""
    r = c.paragraphs[0].add_run(title); r.bold = True; r.font.color.rgb = GREEN
    p2 = c.add_paragraph(); runs(p2, text)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


QN = [0]


def QA(q, a, short=None):
    QN[0] += 1
    par = doc.add_paragraph(); par.paragraph_format.space_before = Pt(7); par.paragraph_format.space_after = Pt(2); par.paragraph_format.keep_with_next = True
    r = par.add_run(f"Câu {QN[0]}. {q}"); r.bold = True; r.font.color.rgb = GREEN
    if short:
        p2 = doc.add_paragraph(); p2.paragraph_format.space_after = Pt(2)
        r = p2.add_run("Trả lời ngắn: "); r.bold = True; r.font.color.rgb = GOLD
        runs(p2, short)
    P(a, after=4)


# ------------------------------------------------------------------ số liệu dùng lại
ex, Pf, T_, S_, D = F["example"], F["profile"], F["target"], F["source"], G["data"]
shp, solo, tv, gx, loo, prk = Pf["Shapley trên GAT"], Pf["Một mình trên GAT"], Pf["TreeSHAP trên VAEP-lite"], Pf["GNNExplainer"], Pf["Bỏ-một-người trên GAT"], Pf["PageRank"]
gat, vaep, xt, gcn, gm = F["pred"]["gat_42"], F["pred"]["vaep_euro"], F["pred"]["xt_euro"], F["pred"]["gcn_42"], F["gat"]
EB = {r["model"]: r for r in G["euro_bench"]}
hp, cfg, L, I, o, d1, d2 = G["train"]["hparams"], G["train"]["cfg"], G["leak"], G["interaction"], F["orders"], F["del1"], F["del2"]
phi = dict(zip(ex["short"], ex["phi"]))
AW = {a["ref_name"]: a for a in F["awards"]}
V = {r["column"]: r for r in G["variants"]}
AB = G["ablation"]

# ================================================================== BÌA
t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.LEFT
r = t.add_run("TÀI LIỆU ÔN TẬP ĐỒ ÁN"); r.bold = True; r.font.size = Pt(11); r.font.color.rgb = GOLD
t = doc.add_paragraph(); r = t.add_run("Giải thích dự đoán của mạng nơ-ron đồ thị trên mạng chuyền bóng để đánh giá đóng góp tấn công của cầu thủ bóng đá")
r.bold = True; r.font.size = Pt(20); r.font.color.rgb = GREEN
P("Đọc xong tài liệu này, bạn cần nói lại được: đồ án làm gì, từng bước làm thế nào, vì sao chọn mô hình này mà không chọn mô hình khác, kết quả ra sao, và trả lời được các câu hỏi thầy cô có thể hỏi.", color=MUTED)
P(f"Mọi con số trong tài liệu đọc từ file kết quả của pipeline (bản dựng số liệu lúc {F['generated_at']}). Số viết theo kiểu Việt Nam: dấu phẩy là dấu thập phân.", color=MUTED, size=10)
BOX("Cách đọc", "Lần đầu: đọc mục 1 đến 9 theo thứ tự. Trước buổi báo cáo: đọc lại mục 1, mục 10 (các con số phải thuộc) và mục 11 (câu hỏi và trả lời). Mỗi câu hỏi có một \"trả lời ngắn\" để nói ngay, rồi phần giải thích nếu thầy cô hỏi sâu hơn.")

# ================================================================== 1
H("1. Đồ án trong một phút")
P(f"**Câu hỏi:** trong một pha tấn công có nhiều cầu thủ tham gia, mỗi người đóng góp bao nhiêu?")
P("**Cách làm, bốn bước:**")
B(["Lấy một **pha bóng** (chuỗi hành động liên tục của một đội).",
   "Biến nó thành một **đồ thị**: cầu thủ là đỉnh, đường chuyền là cạnh.",
   "Một mạng nơ-ron đồ thị tên **GAT** dự đoán xác suất pha bóng đó dẫn đến cú sút, ký hiệu ŷ.",
   "**Giá trị Shapley** chia xác suất ŷ cho từng cầu thủ. Các phần cộng lại đúng bằng ŷ."], "List Number")
P(f"**Kiểm thử:** mô hình học trên UEFA Euro 2024 ({S_['n_matches']} trận) rồi được đem nguyên sang FIFA World Cup 2022 ({T_['n_matches']} trận, {num(T_['n_graphs'])} pha bóng), một giải nó chưa từng thấy, không chỉnh gì.")
P("**Kết quả chính:**")
B([f"GAT dự đoán được: AUC-ROC **{vn(gat['auc_roc'])}** trên World Cup (trên test Euro: {vn(F['transfer']['euro_roc'])}).",
   f"Điểm Shapley của các cầu thủ **cộng lại đúng bằng dự đoán** (sai lệch lớn nhất {sci(F['max_gap'])}), và **không ai tham gia bị 0 điểm**.",
   f"Điểm **ổn định** giữa các trận ({vn(shp['stability'], 2)}) và giữa ba lần huấn luyện lại ({vn(F['seed_agreement'][0], 2)} đến {vn(F['seed_agreement'][1], 2)}).",
   "Cộng điểm cả giải: **Messi hạng 1, Mbappé hạng 2**, Modrić hạng 5.",
   "Nói thật: GAT **không** phải mô hình dự đoán tốt nhất (VAEP-lite tốt hơn), và Shapley **không** đứng đầu về tương quan với xG + xA."])
BOX("Một câu để mở đầu khi được hỏi \"em làm gì\"",
    "Em chia xác suất dẫn đến cú sút của một pha bóng cho từng cầu thủ tham gia, bằng giá trị Shapley tính chính xác trên một mạng nơ-ron đồ thị, rồi kiểm chứng điểm số đó trên một giải đấu mà mô hình chưa từng thấy.")

# ================================================================== 2
H("2. Bài toán và vì sao cần làm")
H("2.1. Các chỉ số hiện có ghi công cho ai", 2)
B(["**xG** (bàn thắng kỳ vọng): xác suất một cú sút thành bàn. Ghi cho **người sút**.",
   "**xA** (kiến tạo kỳ vọng): xG của cú sút mà đường chuyền tạo ra. Ghi cho **người chuyền cuối**.",
   "**xG + xA** vì vậy chỉ ghi công hai người chạm bóng cuối. Người triển khai bóng từ trước đó không được ghi gì."])
FIGURE("f01_two_views.png", f"Cùng một pha bóng (bàn thắng của {ex['shooter']}, chung kết World Cup 2022). Trái: xG + xA ghi công 2 người. Phải: Shapley chia cho cả 5 người.")
H("2.2. Các hướng đã có và chỗ còn thiếu", 2)
T(["Hướng", "Ý tưởng", "Thiếu gì với câu hỏi chia công"],
  [["xG + xA", "Ghi công người sút và người chuyền cuối", "Bỏ qua khâu triển khai"],
   ["xGChain, xGBuildup (StatsBomb, 2018)", "xG của pha bóng cho mọi người tham gia", "Chia đều, ai cũng nhận như nhau"],
   ["xT (Singh, 2019); VAEP (Decroos và cs., 2019)", "Định giá từng hành động", "Xét từng hành động riêng lẻ, không xét cả tập cầu thủ"],
   ["GNNExplainer (Ying và cs., 2019)", "Tìm đường chuyền quan trọng với dự đoán", "Trọng số không có đơn vị, không cộng thành dự đoán"],
   ["SHAP (Lundberg và Lee, 2017)", "Giá trị Shapley cho từng đặc trưng", "Chia cho đặc trưng, không phải cho cầu thủ"],
   ["**Đồ án này**", "**Shapley chính xác, người chơi là cầu thủ**", "**Cộng đủ thành dự đoán, chấm mọi người**"]],
  widths=[5.2, 5.6, 5.8], hl=(5,))
H("2.3. Ba câu hỏi của đồ án", 2)
B(["**Dự đoán:** GNN có dự đoán được pha bóng dẫn đến cú sút không, và có dùng được ở giải khác không?",
   "**Chia công:** chia dự đoán cho từng cầu thủ thế nào để các phần cộng lại đúng bằng dự đoán?",
   "**Đánh giá:** cách chia đó so với các cách khác ra sao, đo bằng gì?"], "List Number")

# ================================================================== 3
H("3. Dữ liệu")
H("3.1. Nguồn và quy mô", 2)
P("Dữ liệu là **StatsBomb Open Data**, loại dữ liệu sự kiện: mỗi dòng là một hành động có bóng (chuyền, dẫn bóng, sút…), kèm cầu thủ, thời điểm, toạ độ. Không có vị trí của cầu thủ không cầm bóng.")
T(["", "UEFA Euro 2024 (học)", "FIFA World Cup 2022 (thử)"],
  [["Số trận", num(D["euro"]["matches"]), num(D["wc"]["matches"])], ["Sự kiện", num(D["euro"]["events"]), num(D["wc"]["events"])],
   ["Pha bóng", num(D["euro"]["possessions"]), num(D["wc"]["possessions"])], ["Tỉ lệ pha bóng có cú sút", pct(D["euro"]["shot_rate"], 1), pct(D["wc"]["shot_rate"], 1)],
   ["Pha bóng dựng được đồ thị", num(D["euro"]["graphs"]), num(D["wc"]["graphs"])], ["Cầu thủ trung bình mỗi đồ thị", vn(D["euro"]["mean_nodes"], 1), vn(D["wc"]["mean_nodes"], 1)]],
  widths=[6.2, 5.0, 5.0])
H("3.2. Pha bóng, nhãn và điểm cắt", 2)
B(["**Pha bóng (possession):** chuỗi hành động liên tục của một đội, từ lúc có bóng đến lúc mất bóng.",
   "**Nhãn:** y = 1 nếu pha bóng có ít nhất một cú sút, ngược lại y = 0.",
   "**Điểm cắt:** mọi đặc trưng chỉ lấy từ các sự kiện **trước** điểm cắt. Cú sút luôn nằm sau điểm cắt, nên mô hình không bao giờ thấy cú sút."])
FIGURE("g01_timeline.png", f"Dòng thời gian của pha bóng ví dụ: {G['timeline']['n_events_seen']} hành động mô hình được thấy, rồi đến điểm cắt. Cú sút nằm sau điểm cắt.")
H("3.3. Lỗi rò rỉ nhãn và cách sửa (hay bị hỏi)", 2)
P(f"**Rò rỉ nhãn** là khi đầu vào vô tình chứa thông tin về đáp án. Ban đầu nhóm chỉ cắt bỏ cú sút. Nhưng pha bóng **không** sút thường kết thúc bằng một hành động hỏng (chuyền hỏng, mất bóng): **{pct(L['frac_fail_y0'])}** pha bóng không sút kết thúc như vậy, so với **{pct(L['frac_fail_y1'])}** ở pha bóng có sút. Vậy chỉ cần hỏi \"hành động cuối có hỏng không\" là đoán được nhãn, AUC lên tới **{vn(L['auc_old'], 2)}**. Mô hình sẽ học mẹo này thay vì học bóng đá.")
P(f"**Cách sửa: cắt đối xứng.** Bỏ cả cú sút lẫn mọi hành động hỏng ở cuối pha bóng, ở cả hai lớp. Sau khi sửa, mọi pha bóng đều kết thúc bằng một hành động thành công, và câu hỏi kia chỉ còn AUC **{vn(L['auc_new'], 2)}** (đoán bừa).")
H("3.4. Chia dữ liệu, và vì sao học một nơi thử một nơi", 2)
B([f"Euro 2024 chia **theo trận**: {S_['split_matches']['train']} trận train (để học), {S_['split_matches']['val']} trận val (để chọn: dừng huấn luyện lúc nào, ngưỡng bao nhiêu, cách tính Shapley nào), {S_['split_matches']['test']} trận test.",
   "Chia theo trận chứ không theo pha bóng, vì các pha bóng cùng trận rất giống nhau; nếu để chúng nằm ở cả hai phía thì kết quả test đẹp giả tạo.",
   "World Cup 2022 là **tập thử ngoài**: không trận nào trùng với Euro, không chỉnh bất kỳ tham số nào."])
P("**Vì sao phải thử ở giải khác:** để biết mô hình học được quy luật chung của một pha tấn công hay chỉ học thuộc Euro. Phần test của Euro chỉ có 7 trận, quá ít. World Cup có 64 trận, đội khác, cầu thủ khác, năm khác. Và vì mọi lựa chọn đã chốt trên Euro trước khi nhìn World Cup, số liệu World Cup không thể bị \"chỉnh cho đẹp\".")

# ================================================================== 4
H("4. Từ pha bóng đến đồ thị")
B(["**Đỉnh (node):** mỗi cầu thủ tham gia pha bóng (chạm bóng hoặc nhận đường chuyền).",
   "**Cạnh có hướng (edge):** đường chuyền từ người chuyền đến người nhận. Nhiều đường chuyền giữa cùng hai người được gộp thành một cạnh.",
   f"Mỗi đồ thị World Cup có trung bình {vn(T_['mean_players_per_graph'], 1)} cầu thủ, nhiều nhất {T_['max_players_per_graph']}."])
FIGURE("f02_graph.png", "Pha bóng ví dụ dưới dạng đồ thị. Số trong vòng tròn là số áo. Mũi tên vàng là cú sút, chỉ vẽ để minh hoạ, không có trong đồ thị.", 12.5)
T(["Nhóm", "Số đặc trưng", "Mô tả gì"],
  [["Đỉnh (cầu thủ)", str(len(G["features"]["node"])), "Vị trí trung bình, xa nhất, đầu, cuối; số lần chạm, chuyền, nhận, dẫn bóng; quãng tiến lên; tỉ lệ bị áp sát; tỉ lệ chuyền chính xác; thứ tự xuất hiện; tuyến (thủ môn, hậu vệ, tiền vệ, tiền đạo); khoảng cách tới khung thành"],
   ["Cạnh (đường chuyền)", str(len(G["features"]["edge"])), "Tỉ trọng số đường chuyền; tỉ lệ thành công; độ dài; độ tiến lên; điểm xuất phát và điểm đến; tỉ lệ chuyền khi bị áp sát"],
   ["Bối cảnh (cả pha bóng)", str(len(G["features"]["graph"])), "Vị trí bắt đầu; số sự kiện; thời lượng; kiểu mở đầu (bóng sống, phạt góc, phản công… 9 loại); số đường chuyền; số cầu thủ; tỉ lệ chuyền chính xác; hiệp"]],
  widths=[3.8, 2.4, 10.4])
P("Mọi đặc trưng được **chuẩn hoá z-score** (trừ trung bình, chia độ lệch chuẩn) theo thống kê của tập train Euro. Thống kê này lưu trong file mô hình và dùng nguyên cho World Cup.")

# ================================================================== 5
H("5. Mô hình dự đoán: GAT")
H("5.1. GNN và GAT là gì, nói đơn giản", 2)
B(["**GNN (mạng nơ-ron đồ thị):** mạng nơ-ron nhận đầu vào là một đồ thị. Ý tưởng cốt lõi là **truyền thông điệp**: ở mỗi tầng, mỗi đỉnh thu thông tin từ các đỉnh nối với nó rồi cập nhật biểu diễn của mình. Sau vài tầng, mỗi cầu thủ \"biết\" về những người quanh mình trong pha bóng.",
   "**GCN:** kiểu GNN đơn giản nhất, coi mọi hàng xóm quan trọng gần như nhau, và không dùng đặc trưng của cạnh.",
   "**GAT (Graph Attention Network):** thêm **cơ chế chú ý**. Mỗi đỉnh học cách cân nhắc nên \"nghe\" hàng xóm nào nhiều hơn. GAT dùng được đặc trưng của đường chuyền.",
   "**GATv2** (Brody và cs., 2022) là bản sửa của GAT gốc: GAT gốc chỉ có chú ý \"tĩnh\" (thứ tự ưu tiên hàng xóm giống nhau với mọi đỉnh), GATv2 cho chú ý \"động\". Đồ án dùng GATv2."])
H("5.2. Kiến trúc cụ thể", 2)
B([f"Đầu vào: đồ thị pha bóng (đỉnh {hp['in_dim']} đặc trưng, cạnh {hp['edge_dim']}, bối cảnh {hp['u_dim']}).",
   f"**{hp['layers']} tầng GATv2**, mỗi tầng {hp['heads']} đầu chú ý, {hp['hidden']} chiều; sau mỗi tầng có BatchNorm, ReLU, dropout {vn(hp['dropout'], 1)}.",
   f"**Gộp đồ thị (readout):** lấy trung bình và cực đại trên mọi đỉnh, nối lại thành {2 * hp['hidden']} chiều. Bước này biến số đỉnh bất kỳ thành một vector cố định.",
   f"Nối thêm {hp['u_dim']} đặc trưng bối cảnh, thành {2 * hp['hidden'] + hp['u_dim']} chiều.",
   f"**MLP** {2 * hp['hidden'] + hp['u_dim']} → {hp['hidden']} → 1, rồi hàm sigmoid cho ra ŷ nằm giữa 0 và 1.",
   f"Tổng cộng **{num(G['train']['n_params'])} tham số**: mô hình rất nhỏ (GCN: {num(G['train']['gcn_params'])})."])
H("5.3. Huấn luyện", 2)
T(["Thiết lập", "Giá trị", "Để làm gì"],
  [["Hàm mất mát", f"BCE có trọng số lớp dương {vn(G['train']['pos_weight'], 2)}", "Chỉ khoảng 16% pha bóng có sút; không bù thì mô hình đoán \"không sút\" cho mọi thứ"],
   ["Tối ưu", f"Adam, tốc độ học {str(cfg['lr']).replace('.', ',')}, weight decay {str(cfg['weight_decay']).replace('.', ',')}", "Cách cập nhật trọng số thông dụng"],
   ["Dừng sớm", f"tối đa {cfg['epochs']} vòng, dừng nếu {cfg['patience']} vòng không cải thiện AUC-PR trên val", "Tránh học thuộc tập train (overfitting)"],
   ["Ngưỡng phân loại", "ngưỡng cho F1 cao nhất trên val", "Đổi xác suất thành \"có sút / không sút\""],
   ["Số lần huấn luyện", "3 seed (42, 43, 44) mỗi kiến trúc", "Biết kết quả có phụ thuộc may rủi không"]],
  widths=[3.4, 6.2, 7.0])
P(f"**Hệ quả của trọng số lớp dương:** ŷ bị đẩy cao hơn tần suất thật. Trên World Cup, ŷ trung bình là {vn(gm['mean_pred'], 2)} trong khi chỉ {pct(gm['pos_rate'], 1)} pha bóng có sút. Thứ hạng vẫn đúng (AUC cao), nhưng ŷ không nên đọc như xác suất đã hiệu chỉnh. Đây là một hạn chế phải nói khi được hỏi.")
H("5.4. Đọc các thước đo", 2)
T(["Thước đo", "Nghĩa", "Đọc thế nào"],
  [["AUC-ROC", "Lấy ngẫu nhiên một pha có sút và một pha không sút; xác suất mô hình chấm pha có sút cao hơn", "0,5 = đoán bừa, 1 = hoàn hảo"],
   ["AUC-PR", "Diện tích dưới đường precision–recall", f"Hợp với dữ liệu lệch lớp; mức đoán bừa bằng tỉ lệ dương ({vn(gm['pos_rate'], 2)})"],
   ["Precision", "Trong các lần báo \"có sút\", bao nhiêu phần đúng", f"GAT: {pct(gat['precision'])}"],
   ["Recall", "Trong các pha thật sự có sút, bắt được bao nhiêu", f"GAT: {pct(gat['recall'])}"],
   ["F1", "Trung bình điều hoà của precision và recall", f"GAT: {vn(gat['f1'], 2)}"],
   ["ECE", "Sai số hiệu chỉnh: ŷ lệch tần suất thật bao nhiêu", f"GAT: {vn(gm['ece'], 2)} (càng nhỏ càng tốt)"],
   ["Spearman ρ", "Tương quan thứ hạng giữa hai cách xếp hạng", "1 = xếp giống hệt, 0 = không liên quan"]],
  widths=[2.6, 8.0, 6.0])
H("5.5. Kết quả dự đoán", 2)
T(["Mô hình (đều học ở Euro)", "AUC-ROC test Euro", "AUC-ROC World Cup", "AUC-PR World Cup"],
  [["VAEP-lite", vn(EB["VAEP-lite"]["auc_roc_mean"]), vn(vaep["auc_roc"]), vn(vaep["auc_pr"])],
   ["**GAT** (seed 42)", f"{vn(EB['GAT']['auc_roc_mean'])} (3 seed)", f"**{vn(gat['auc_roc'])}** (khoảng 95%: {vn(gat['roc_lo'])} – {vn(gat['roc_hi'])})", vn(gat["auc_pr"])],
   ["xT", vn(EB["xT"]["auc_roc_mean"]), vn(xt["auc_roc"]), vn(xt["auc_pr"])],
   ["GCN (seed 42)", f"{vn(EB['GCN']['auc_roc_mean'])} (3 seed)", vn(gcn["auc_roc"]), vn(gcn["auc_pr"])]],
  widths=[4.4, 3.6, 5.2, 3.4], hl=(1,))
FIGURE("f03_auc.png", "Bốn mô hình trên World Cup 2022. Vạch đen là khoảng tin cậy 95%, lấy mẫu lại theo trận.")
P(f"Tại ngưỡng chọn từ Euro ({vn(gat['threshold'], 2)}): trong {num(gm['n_pos'])} pha bóng thật sự có sút, GAT bắt được {num(gm['tp'])} và bỏ sót {num(gm['fn'])}; báo nhầm {num(gm['fp'])} pha.")
P(f"**Mô hình yếu ở đâu:** pha bóng càng nhiều người càng khó đoán. Pha 2 người: AUC {vn(G['auc_by_n']['2'], 2)}; pha 9 đến 11 người: {vn(G['auc_by_n']['9–11'], 2)}.")

# ================================================================== 6
H("6. Vì sao chọn GAT mà không chọn mô hình khác")
BOX("Ý chính phải nhớ", "GAT **không** được chọn vì dự đoán giỏi nhất. Nó được chọn vì **đầu vào của nó là cả tập cầu thủ của pha bóng**. Giá trị Shapley cần một mô hình mà khi thêm hay bớt một cầu thủ thì đầu vào thay đổi theo một cách có nghĩa. Mô hình đồ thị làm được điều đó một cách tự nhiên.")
H("6.1. So với từng mô hình dự đoán", 2)
T(["Mô hình", "Nó là gì", "Vì sao không chọn làm mô hình chính", "Đã thử chưa"],
  [["xT", "Lưới 12 × 8 ô, mỗi ô một giá trị nguy hiểm; không phải mô hình học sâu", f"Chỉ nhìn vị trí bóng, không biết ai tham gia. AUC-PR thấp ({vn(xt['auc_pr'])} so với {vn(gat['auc_pr'])} của GAT)", "Có, làm mốc so sánh"],
   ["VAEP-lite", "Mô hình cây (gradient boosting), nhìn 3 hành động gần nhất", f"Dự đoán **tốt hơn** GAT ({vn(vaep['auc_roc'])}). Nhưng khi giải thích bằng TreeSHAP thì **{pct(tv['zero_share'])} cầu thủ tham gia bị 0 điểm**, vì nó chỉ nhìn 3 hành động cuối", "Có, kể cả giải thích bằng TreeSHAP (bước 14)"],
   ["GCN", "GNN đơn giản, không chú ý, không dùng đặc trưng cạnh", f"Dự đoán kém GAT trên cả hai giải ({vn(gcn['auc_roc'])} so với {vn(gat['auc_roc'])} trên World Cup)", "Có, 3 seed"],
   ["GAT gốc (v1)", "Bản chú ý đầu tiên", "Chú ý tĩnh; GATv2 sửa hạn chế này với cùng chi phí", "Không; dùng thẳng GATv2"],
   ["GraphSAGE, GIN, Graph Transformer", "Các kiến trúc GNN khác", "Nhóm không thử. Đồ thị rất nhỏ (khoảng 5 đỉnh), mục tiêu là giải thích chứ không phải đua kiến trúc", "**Chưa thử** (nói thật khi được hỏi)"],
   ["LSTM / Transformer trên chuỗi sự kiện", "Mô hình chuỗi", "Đầu vào là chuỗi hành động, không phải tập cầu thủ; \"bỏ một cầu thủ\" khó định nghĩa", "Chưa thử"]],
  widths=[2.9, 3.6, 7.0, 3.1], size=9.5)
P("**Một kết quả nên biết để trả lời trung thực:** thử bỏ bớt thành phần của GAT (seed 42, test Euro) cho thấy bỏ đặc trưng cạnh hay bỏ bối cảnh không làm kém đi:")
T(["Biến thể", "AUC-ROC", "AUC-PR"], [[r["model_variant"], vn(r["auc_roc_test"]), vn(r["auc_pr_test"])] for r in AB], widths=[8.0, 3.0, 3.0])
P("Tức là phần lớn thông tin nằm ở đặc trưng đỉnh và cấu trúc đồ thị. Lợi thế của GAT so với GCN chủ yếu đến từ cơ chế chú ý, không phải từ đặc trưng cạnh. Nếu thầy cô hỏi \"đặc trưng cạnh có giúp không\", câu trả lời đúng là: trên dữ liệu này, không rõ.")
H("6.2. So với từng cách giải thích", 2)
T(["Cách", "Cho ra gì", "Vì sao không chọn làm cách chính", "Đã thử chưa"],
  [["GNNExplainer", "Trọng số cho từng cạnh, tổng = 1", f"Không có đơn vị, không cộng thành dự đoán; phải tự đặt quy tắc quy từ cạnh về cầu thủ; kém ổn định hơn ({vn(gx['stability'], 2)} so với {vn(shp['stability'], 2)})", "Có, là hướng ban đầu; giữ làm phương pháp so sánh"],
   ["Kết hợp với PageRank (Hybrid Centrality)", "α · PageRank + (1 − α) · điểm GNNExplainer", f"Dò α trên val cho α tốt nhất = 0: PageRank không bổ sung gì (ρ tụt từ {vn(G['alpha']['rho_alpha0'])} xuống {vn(G['alpha']['rho_alpha1'])})", "Có, là thí nghiệm ban đầu"],
   ["Bỏ-một-người", "v(N) − v(N bỏ i)", f"Tổng chỉ được {pct(loo['sum_ratio'])} dự đoán; ổn định thấp ({vn(loo['stability'], 2)})", "Có (bước 15)"],
   ["Một mình", "v({i}) − v(∅)", f"Tổng thành {pct(solo['sum_ratio'])}: đếm trùng, không phải phép chia. (Tương quan và ổn định thì cao hơn Shapley)", "Có (bước 15)"],
   ["TreeSHAP trên VAEP-lite", "Shapley theo đặc trưng của mô hình cây, quy về cầu thủ", f"{pct(tv['zero_share'])} cầu thủ bị 0 điểm; người không kết thúc chỉ nhận {pct(tv['share_nonfinisher'], 1)}", "Có (bước 14)"],
   ["KernelSHAP, lấy mẫu Monte Carlo", "Shapley xấp xỉ", f"Không cần: n ≤ {T_['max_players_per_graph']} nên tính chính xác được", "Không cần"],
   ["Trọng số chú ý của GAT", "Hệ số attention", "Không cộng thành dự đoán và không phải thước đo đóng góp", "Chưa thử"],
   ["PGExplainer, SubgraphX, GraphSVX", "Các phương pháp giải thích GNN khác", "Nhóm chưa thử; PGExplainer là hướng tiếp theo trong báo cáo", "**Chưa thử**"]],
  widths=[3.2, 3.6, 6.8, 3.0], size=9.5)

# ================================================================== 7
H("7. Giá trị Shapley: phần chính của đồ án")
H("7.1. Ý tưởng", 2)
P("Giá trị Shapley (Lloyd Shapley, 1953) đến từ lý thuyết trò chơi: khi nhiều người cùng làm ra một kết quả, chia phần thưởng cho từng người thế nào cho công bằng.")
T(["Khái niệm", "Trong đồ án"],
  [["Trò chơi", "Một pha bóng"], ["Người chơi", f"Các cầu thủ tham gia (n từ 2 đến {T_['max_players_per_graph']})"],
   ["Nhóm S (coalition)", "Một tập con bất kỳ của các cầu thủ"],
   ["Giá trị của nhóm, v(S)", "Xác suất GAT dự đoán khi **chỉ còn** nhóm S"],
   ["v(N)", "Khi đủ mọi người: chính là ŷ"], ["v(∅)", "Khi chưa có ai: mức nền"],
   ["Phần cần chia", "ŷ − v(∅)"], ["φᵢ", "Giá trị Shapley của cầu thủ i: phần của người đó"]], widths=[5.0, 11.6])
P("**\"Chỉ còn nhóm S\" nghĩa là gì:** cầu thủ ngoài nhóm được **thay bằng cầu thủ trung bình** của tập huấn luyện (đặc trưng bằng 0 sau chuẩn hoá); đường chuyền có một đầu ngoài nhóm nhận đặc trưng cạnh trung bình; cấu trúc đồ thị và bối cảnh giữ nguyên.")
H("7.2. Trực giác: thêm từng người và lấy trung bình mọi thứ tự", 2)
P(f"Thêm lần lượt từng cầu thủ vào và xem dự đoán tăng bao nhiêu. Vấn đề: kết quả phụ thuộc thứ tự. Trong ví dụ, nếu {ex['short'][4]} vào **sau cùng** thì dự đoán chỉ tăng {vn(o['last'], 2)}; nếu anh vào **đầu tiên** thì tăng {vn(o['first'], 2)}. Giá trị Shapley lấy **trung bình trên mọi thứ tự** ({o['n_orders']} thứ tự với 5 người), ra {vn(o['phi'], 3)}.")
FIGURE("f05_orders.png", f"Hai thứ tự thêm cầu thủ cho cùng một pha bóng. Cột vàng là phần của {ex['short'][4]}.")
P("Công thức (tương đương với lấy trung bình mọi thứ tự):")
P("φᵢ = Σ  |S|! · (n − |S| − 1)! / n!  ·  ( v(S ∪ {i}) − v(S) ),  tổng trên mọi nhóm S không chứa i", italic=True)
B(["**v(S ∪ {i}) − v(S)**: mức tăng khi i gia nhập nhóm S.", "**Hệ số phía trước**: tỉ lệ số thứ tự mà đúng nhóm S đứng trước i.",
   "**Tính hiệu quả**: Σ φᵢ = ŷ − v(∅). Đây là lý do các phần cộng lại đúng bằng dự đoán."])
H("7.3. Vì sao tính chính xác được", 2)
P(f"Số nhóm con là 2ⁿ. Bình thường phải lấy mẫu vì 2ⁿ quá lớn. Ở đây n ≤ {T_['max_players_per_graph']} nên nhiều nhất 2.048 nhóm con mỗi pha bóng. Nhóm duyệt hết: **{num(F['n_coalitions'])}** lần chạy mô hình cho {num(T_['n_graphs'])} pha bóng, không lấy mẫu, nên không có sai số ước lượng. Sai lệch lớn nhất giữa tổng điểm và dự đoán là {sci(F['max_gap'])}, tức chỉ còn sai số làm tròn của máy tính.")
H("7.4. Chọn cách định nghĩa \"vắng mặt\"", 2)
T(["Cách thay cầu thủ vắng mặt", "ρ với xG + xA trên val Euro"],
  [["Xoá hẳn khỏi đồ thị", vn(V["shap_remove"]["rho_val_mean"])], ["Xoá hẳn, mức nền = tỉ lệ nền", vn(V["shap_remove_prior"]["rho_val_mean"])],
   ["**Thay bằng cầu thủ trung bình** (được chọn)", f"**{vn(V['shap_mean']['rho_val_mean'])}**"], ["Thay bằng trung bình, mức nền = tỉ lệ nền", vn(V["shap_mean_prior"]["rho_val_mean"])]],
  widths=[10.0, 6.0], hl=(2,))
P("Chọn trên **val Euro**, trước khi nhìn test hay World Cup. Xoá hẳn kém hơn vì tạo ra đồ thị mà mô hình chưa từng gặp khi huấn luyện (nằm ngoài phân phối).")
H("7.5. Ví dụ thật", 2)
P(f"Pha bóng: {ex['team']}, phút {ex['minute']}:{ex['second']:02d}, trận {ex['match']} (chung kết). Mô hình cho ŷ = **{vn(ex['yhat'], 3)}**; mức nền v(∅) = {vn(ex['v0'], 3)}.")
T(["Cầu thủ", "Giá trị Shapley φ", "Vai trò thật (mô hình không thấy)"],
  [[n_, sg(phi[n_]), "ghi bàn" if ex["players"][i] == ex["shooter"] else "chuyền quyết định" if ex["players"][i] == ex["assister"] else "triển khai"] for i, n_ in sorted(enumerate(ex["short"]), key=lambda t_: -ex["phi"][t_[0]])]
  + [["**Tổng**", f"**{sg(ex['sum_phi'])}**", f"= ŷ − v(∅) = {vn(ex['yhat'], 3)} − {vn(ex['v0'], 3)}"]], widths=[4.5, 4.5, 7.5])
FIGURE("f06_waterfall.png", f"Từ mức nền {vn(ex['v0'], 3)}, cộng phần của từng người, ra đúng dự đoán {vn(ex['yhat'], 3)}.", 11.5)
P("Đáng chú ý: mô hình không thấy cú sút, nhưng vẫn cho người sau đó ghi bàn điểm cao nhất, nhờ vị trí nhận bóng sát vòng cấm.")
H("7.6. Điểm cầu thủ và tương tác", 2)
B(["**Điểm theo trận** = tổng φ qua mọi pha bóng cầu thủ tham gia. **Điểm cả giải** = tổng qua các trận (chỉ tính trận đá từ 30 phút).",
   f"**Tương tác cặp** (Grabisch và Roubens, 1999): số dương là hai người bổ trợ nhau, số âm là thay thế nhau. Cặp (người kiến tạo, người sút) có tương tác trung bình **{sg(I['key_mean'], 2)}**, âm ở **{pct(I['key_share_neg'])}** trường hợp ({num(I['n_key'])} cặp). Với mô hình, chỉ cần một trong hai người ở vị trí nguy hiểm là xác suất đã cao."])

# ================================================================== 8
H("8. Kết quả trên World Cup 2022")
P("Không ai biết đáp án đúng cho việc chia công, nên nhóm đặt mọi cách chấm lên cùng **sáu tiêu chí**:")
T(["Tiêu chí", "Đo gì", "Shapley", "Cách khác đáng chú ý"],
  [["Cộng đủ", "Tổng điểm / dự đoán", f"**{pct(shp['sum_ratio'])}**", f"Bỏ-một-người {pct(loo['sum_ratio'])}; Một mình {pct(solo['sum_ratio'])}"],
   ["Độ phủ", "Tỉ lệ cầu thủ tham gia bị 0 điểm", f"**{pct(shp['zero_share'])}**", f"TreeSHAP-VAEP {pct(tv['zero_share'])}"],
   ["Người kết thúc", "ρ với xG + xA", vn(shp["rho_xg_xa"]), f"Một mình {vn(solo['rho_xg_xa'])}; TreeSHAP {vn(tv['rho_xg_xa'])}; GNNExplainer {vn(gx['rho_xg_xa'])}"],
   ["Người triển khai", "ρ với xGBuildup (nhóm có xG + xA = 0)", vn(shp["rho_buildup_nf"]), f"PageRank {vn(prk['rho_buildup_nf'])}; GNNExplainer {vn(gx['rho_buildup_nf'])}"],
   ["Độ ổn định", "ρ giữa trận lẻ và trận chẵn", f"**{vn(shp['stability'], 2)}**", f"Một mình {vn(solo['stability'], 2)}; GNNExplainer {vn(gx['stability'], 2)}; TreeSHAP {vn(tv['stability'], 2)}"],
   ["Trung thành với mô hình", "Bỏ người điểm cao nhất, ŷ giảm bao nhiêu", f"**{vn(d1['shapley'])}**", f"Tối đa {vn(d1['oracle'])}; GNNExplainer {vn(d1['gnnexplainer'])}; ngẫu nhiên {vn(d1['random'])}"]],
  widths=[3.2, 4.6, 2.4, 6.4], size=9.5)
FIGURE("f09_rho.png", "Tương quan với xG + xA. Shapley ngang nhóm đầu nhưng không đứng đầu.", 11.5)
FIGURE("f10_stability.png", "Độ ổn định giữa trận lẻ và trận chẵn, kèm khoảng tin cậy 95%.", 11.5)
BOX("Kết luận phải thuộc, nói đúng như thế này",
    f"Shapley **không đứng đầu** ở tiêu chí tương quan nào: \"Một mình\" cao hơn về xG + xA; so với TreeSHAP-VAEP (p = {pv(tv['d_xg_xa_p'])}) và GNNExplainer (p = {pv(gx['d_xg_xa_p'])}) thì chưa khác biệt có ý nghĩa; GNNExplainer và PageRank phân biệt người triển khai tốt hơn. Giá trị của Shapley là: **cách duy nhất vừa cộng đủ thành dự đoán, vừa chấm mọi người tham gia, và không yếu rõ ở tiêu chí nào**. Không dùng từ \"tốt nhất\" hay \"vượt trội\".")
H("Xếp hạng cả giải", 2)
T(["Hạng", "Cầu thủ", "Đội", "Điểm Shapley", "xG + xA", "Giải thưởng FIFA"],
  [[str(i + 1), r["name"], r["team"], vn(r["shap"], 1), vn(r["xg_xa"], 2), r["award"] or ""] for i, r in enumerate(F["top10"])], widths=[1.3, 4.2, 2.8, 2.6, 2.0, 3.7], size=9.5)
P(f"Xếp trong {F['n_ranked']} cầu thủ đá từ 3 trận. FIFA không công bố đội hình tiêu biểu cho World Cup 2022, nên nhóm đối chiếu với các giải thưởng cá nhân. Modrić (Quả bóng Đồng) đứng thứ {AW['Luka Modrić']['shap_rank']} theo Shapley dù chỉ thứ {AW['Luka Modrić']['xg_xa_rank']} theo xG + xA: người triển khai bóng được nhận ra. Giroud (Chiếc giày Đồng) chỉ đứng thứ {AW['Olivier Giroud']['shap_rank']}: người chỉ dứt điểm bị chấm thấp vì mô hình không thấy cú sút. Đây là **kiểm tra cảm quan**, không dùng để chỉnh phương pháp.")
H("Kiểm chứng tái lập", 2)
B([f"Bước 18 nạp lại mô hình đã lưu, chạy lại trên cả {T_['n_matches']} trận và so với số cũ: **{F['checks']['passed']}/{F['checks']['n']}** phép đối chiếu khớp.",
   "GNNExplainer chạy lại với cùng seed cho mask trùng khít với mask đã lưu.",
   "Trang web (web/index.html) nạp bảng v(S) và tự tính lại Shapley trong trình duyệt; kết quả khớp với Python."])

# ================================================================== 9
H("9. Hạn chế (phải nói được, đừng né)")
B(["**Giải thích mô hình, không phải sự thật.** Giá trị Shapley cho biết cầu thủ quan trọng thế nào **đối với mô hình**. Mô hình sai ở đâu thì lời giải thích sai ở đó. Không phải quan hệ nhân quả.",
   f"**GAT chưa phải mô hình dự đoán tốt nhất**: VAEP-lite {vn(vaep['auc_roc'])} so với {vn(gat['auc_roc'])}.",
   f"**Xác suất chưa hiệu chỉnh**: ŷ trung bình {vn(gm['mean_pred'], 2)}, thực tế {pct(gm['pos_rate'], 1)}. Điểm Shapley mang thang đo của ŷ.",
   "**Không thấy cú sút**: người chỉ xuất hiện để dứt điểm và thủ môn bị chấm thấp.",
   "**Chỉ có dữ liệu có bóng**: cầu thủ chạy chỗ không bóng không có mặt trong đồ thị.",
   "**Cầu thủ trung bình không có thật**: việc thay người vắng mặt bằng cầu thủ trung bình là một quy ước; nhóm chọn nó theo val.",
   "**Phép thử xoá cầu thủ có lợi cho Shapley**: nó dùng đúng cách \"bỏ cầu thủ\" mà Shapley được tính trên đó.",
   "**Một giải ngoài**: Euro và World Cup đều là giải đội tuyển nam, cùng nguồn StatsBomb. Chưa kết luận được cho giải vô địch quốc gia hay bóng đá nữ.",
   "**Chỉ đo tấn công**: nhãn là \"dẫn đến cú sút\", nên hậu vệ và thủ môn xếp thấp."])
P("**Hướng phát triển (đã ghi trong báo cáo):** huấn luyện GNN có che ngẫu nhiên cầu thủ để việc bỏ cầu thủ nằm trong phân phối; Shapley lấy mẫu khi mở rộng lên đồ thị cả trận hay dữ liệu tracking; thêm giải đấu (Wyscout Open Dataset); so với PGExplainer.")

# ================================================================== 10
H("10. Các con số phải thuộc")
T(["Con số", "Giá trị", "Nói kèm"],
  [["Dữ liệu học", f"Euro 2024, {S_['n_matches']} trận, chia {S_['split_matches']['train']}/{S_['split_matches']['val']}/{S_['split_matches']['test']}", "chia theo trận"],
   ["Dữ liệu thử", f"World Cup 2022, {T_['n_matches']} trận, {num(T_['n_graphs'])} pha bóng", f"{pct(T_['pos_rate_graphs'], 1)} có sút"],
   ["Tham số GAT", num(G["train"]["n_params"]), f"{hp['layers']} tầng GATv2, {hp['heads']} đầu, {hp['hidden']} chiều"],
   ["AUC-ROC GAT", f"{vn(F['transfer']['euro_roc'])} (test Euro) → {vn(gat['auc_roc'])} (World Cup)", "không kém đi"],
   ["AUC-ROC VAEP-lite", vn(vaep["auc_roc"]), "tốt hơn GAT, nói thật"],
   ["Số nhóm con", num(F["n_coalitions"]), "duyệt hết, không lấy mẫu"],
   ["Tổng điểm / dự đoán", f"Shapley {pct(shp['sum_ratio'])}; bỏ-một-người {pct(loo['sum_ratio'])}; một mình {pct(solo['sum_ratio'])}", "chỉ Shapley cộng đủ"],
   ["Cầu thủ bị 0 điểm", f"Shapley {pct(shp['zero_share'])}; TreeSHAP-VAEP {pct(tv['zero_share'])}", ""],
   ["ρ với xG + xA", f"Shapley {vn(shp['rho_xg_xa'])}; một mình {vn(solo['rho_xg_xa'])}; TreeSHAP {vn(tv['rho_xg_xa'])}; GNNExplainer {vn(gx['rho_xg_xa'])}", "không đứng đầu"],
   ["Độ ổn định", f"Shapley {vn(shp['stability'], 2)}; GNNExplainer {vn(gx['stability'], 2)}", f"giữa 3 seed: {vn(F['seed_agreement'][0], 2)}–{vn(F['seed_agreement'][1], 2)}"],
   ["Xoá 1 cầu thủ", f"Shapley {vn(d1['shapley'])}; tối đa {vn(d1['oracle'])}; GNNExplainer {vn(d1['gnnexplainer'])}; ngẫu nhiên {vn(d1['random'])}", f"trên {num(d1['n'])} pha bóng"],
   ["Rò rỉ nhãn", f"AUC {vn(L['auc_old'], 2)} → {vn(L['auc_new'], 2)}", "sau cắt đối xứng"],
   ["Ví dụ", f"ŷ = {vn(ex['yhat'], 3)}; {ex['short'][4]} {sg(phi[ex['short'][4]])}", "chung kết, phút 35"],
   ["Tái lập", f"{F['checks']['passed']}/{F['checks']['n']} phép đối chiếu khớp", ""]],
  widths=[3.6, 8.4, 4.6], size=9.5)

# ================================================================== 11
H("11. Câu hỏi thầy cô có thể hỏi và cách trả lời")
H("A. Về bài toán và ý tưởng", 2)
QA("Đồ án của em làm gì?", "Bốn bước: pha bóng thành đồ thị, GAT dự đoán xác suất dẫn đến cú sút, giá trị Shapley chia xác suất đó cho từng cầu thủ, rồi đánh giá bằng sáu tiêu chí trên World Cup 2022.",
   "Em chia xác suất dẫn đến cú sút của một pha bóng cho từng cầu thủ tham gia bằng giá trị Shapley tính chính xác trên một mạng nơ-ron đồ thị, và kiểm chứng trên một giải mô hình chưa từng thấy.")
QA("Đã có xG, xA, xT, VAEP rồi, làm cái này để làm gì?", "xG + xA chỉ ghi công người sút và người chuyền cuối. xGChain chia đều cho mọi người. xT và VAEP định giá từng hành động riêng lẻ. Chưa có cách nào chia dự đoán của một mô hình nhìn cả tập cầu thủ sao cho các phần cộng lại đúng bằng dự đoán.",
   "Các chỉ số đó hoặc bỏ sót người triển khai bóng, hoặc chia đều, hoặc xét từng hành động riêng lẻ. Em muốn một cách chia có đơn vị, cộng đủ, và chấm mọi người tham gia.")
QA("Đóng góp mới của đồ án là gì?", f"(1) Dùng giá trị Shapley với người chơi là **cầu thủ** (không phải đặc trưng) trên một GNN, và tính **chính xác** nhờ n ≤ {T_['max_players_per_graph']}. (2) Bộ sáu tiêu chí đánh giá và các phép đối chứng (TreeSHAP trên VAEP-lite, bỏ-một-người, một mình, ba seed). (3) Kiểm thử trên giải ngoài và công cụ kiểm chứng (bước 18, trang web).",
   "Coi mỗi pha bóng là một trò chơi hợp tác giữa các cầu thủ và tính giá trị Shapley chính xác trên GNN; kèm một bộ tiêu chí đánh giá và kiểm thử trên giải ngoài.")
QA("Vì sao dự đoán \"có sút\" mà không dự đoán \"có bàn thắng\"?", f"Bàn thắng quá hiếm: nhãn dương sẽ rất ít, mô hình khó học và kết quả không ổn định. Cú sút xảy ra ở {pct(D['euro']['shot_rate'], 1)} pha bóng của Euro, đủ để học. Tạo ra cú sút cũng là mục tiêu trực tiếp của một pha tấn công.", "Bàn thắng quá hiếm để học ổn định; cú sút đủ nhiều và vẫn phản ánh một pha tấn công thành công.")
H("B. Về dữ liệu", 2)
QA("Vì sao huấn luyện ở Euro mà test ở World Cup?", "Phần test của Euro chỉ 7 trận. World Cup có 64 trận, đội khác, cầu thủ khác, năm khác. Mọi lựa chọn đã chốt trên Euro trước khi nhìn World Cup nên số liệu World Cup khách quan. Giới hạn: cả hai đều là giải đội tuyển nam, cùng nguồn dữ liệu.",
   f"Để chứng minh mô hình tổng quát hoá được chứ không học thuộc Euro. AUC-ROC từ {vn(F['transfer']['euro_roc'])} trên test Euro lên {vn(F['transfer']['wc_roc'])} trên World Cup, không chỉnh gì.")
QA("Vì sao chia theo trận mà không chia ngẫu nhiên theo pha bóng?", "Các pha bóng cùng trận có chung đội, chung cầu thủ, chung thế trận. Nếu chia ngẫu nhiên, pha bóng rất giống nhau sẽ nằm ở cả train lẫn test, làm kết quả test cao giả tạo.", "Để các pha bóng cùng trận không nằm ở cả hai phía; nếu không thì kết quả test đẹp giả tạo.")
QA("Rò rỉ nhãn là gì? Em phát hiện và sửa thế nào?", f"Trước khi sửa, {pct(L['frac_fail_y0'])} pha bóng không sút kết thúc bằng hành động hỏng, so với {pct(L['frac_fail_y1'])} ở pha có sút; chỉ một câu hỏi \"hành động cuối có hỏng không\" đã cho AUC {vn(L['auc_old'], 2)}. Sau cắt đối xứng còn {vn(L['auc_new'], 2)}. Script kiểm chứng: scripts/check_cut_leak.py.",
   "Cách pha bóng kết thúc tiết lộ nhãn. Em sửa bằng cắt đối xứng: bỏ cả cú sút lẫn mọi hành động hỏng ở cuối, ở cả hai lớp.")
QA("Dữ liệu có hạn chế gì?", "Chỉ có sự kiện có bóng: cầu thủ chạy chỗ không bóng không xuất hiện. Số phút thi đấu là ước lượng từ sự kiện đầu và cuối của cầu thủ. Chỉ có hai giải đội tuyển.", "Chỉ có sự kiện có bóng, nên cầu thủ di chuyển không bóng không được ghi nhận.")
H("C. Về mô hình", 2)
QA("GNN là gì? GAT khác GCN thế nào?", "GNN cập nhật biểu diễn của mỗi đỉnh bằng thông tin từ các đỉnh nối với nó, qua nhiều tầng. GCN coi hàng xóm gần như ngang nhau và không dùng đặc trưng cạnh. GAT có cơ chế chú ý, học được nên nghe hàng xóm nào nhiều hơn, và dùng được đặc trưng của đường chuyền.",
   "GNN là mạng nơ-ron truyền thông tin giữa các đỉnh của đồ thị. GAT thêm cơ chế chú ý để cân nhắc mức quan trọng của từng hàng xóm.")
QA("Vì sao chọn GAT mà không chọn mô hình dự đoán tốt nhất là VAEP-lite?", f"Em đã thử giải thích VAEP-lite bằng TreeSHAP. Tương quan với xG + xA ngang Shapley ({vn(tv['rho_xg_xa'])} so với {vn(shp['rho_xg_xa'])}, p = {pv(tv['d_xg_xa_p'])}), nhưng VAEP-lite chỉ nhìn 3 hành động cuối nên {pct(tv['zero_share'])} cầu thủ tham gia bị 0 điểm, và người không kết thúc chỉ nhận {pct(tv['share_nonfinisher'], 1)} tổng điểm.",
   "Vì mục tiêu là chia công cho cầu thủ. GAT nhận cả tập cầu thủ làm đầu vào nên chia được cho mọi người; VAEP-lite chỉ nhìn 3 hành động cuối.")
QA("Vì sao GAT dự đoán kém VAEP-lite?", "VAEP-lite thấy toạ độ chính xác và kết quả của từng hành động gần nhất. GAT thấy bản tóm tắt theo cầu thủ (vị trí trung bình, số lần chạm…), mất thông tin về thứ tự và thời điểm. Ngoài ra đồ thị rất nhỏ, khoảng 5 đỉnh.", "VAEP-lite nhìn từng hành động với toạ độ chính xác; GAT nhìn bản tóm tắt theo cầu thủ nên mất một phần thông tin về trình tự.")
QA("Vì sao không thử GraphSAGE, GIN hay Graph Transformer?", "Nói thật: nhóm chưa thử. Đồ thị pha bóng rất nhỏ nên khác biệt giữa các kiến trúc khó lớn, và mục tiêu của đồ án là cách giải thích chứ không phải đua kiến trúc. GCN đã được dùng làm mốc. Thử thêm kiến trúc là việc có thể làm tiếp.", "Em chưa thử. Em chọn GATv2 vì nó dùng được đặc trưng cạnh và có chú ý, còn trọng tâm của đồ án là phần giải thích.")
QA("Đặc trưng cạnh có giúp mô hình không?", f"Thử bỏ đặc trưng cạnh (seed 42, test Euro): AUC-ROC {vn(AB[2]['auc_roc_test'])} so với {vn(AB[0]['auc_roc_test'])} của bản đầy đủ. Không kém đi. Phần lớn thông tin nằm ở đặc trưng đỉnh và cấu trúc.", "Trên dữ liệu này thì không rõ: bỏ đặc trưng cạnh không làm mô hình kém đi.")
QA("Vì sao dùng trọng số lớp dương? Có hệ quả gì?", f"Chỉ khoảng 16% pha bóng có sút. Trọng số {vn(G['train']['pos_weight'], 2)} làm mô hình chú ý hơn đến lớp hiếm. Hệ quả: ŷ trung bình {vn(gm['mean_pred'], 2)} trong khi thực tế {pct(gm['pos_rate'], 1)}; ECE = {vn(gm['ece'], 2)}.", "Để bù mất cân bằng lớp. Hệ quả là xác suất bị đẩy cao, chưa hiệu chỉnh; thứ hạng thì vẫn đúng.")
QA("Mô hình có bị overfitting không?", f"Có dừng sớm theo val, dropout {vn(hp['dropout'], 1)}, weight decay. Bằng chứng mạnh nhất: kết quả trên World Cup ({vn(F['transfer']['wc_roc'])}) không thấp hơn test Euro ({vn(F['transfer']['euro_roc'])}). Mô hình cũng rất nhỏ ({num(G['train']['n_params'])} tham số).", "Em dùng dừng sớm và dropout; và kết quả trên giải ngoài không kém đi, nên không có dấu hiệu học thuộc.")
QA("AUC-ROC và AUC-PR khác nhau thế nào? Vì sao báo cả hai?", f"AUC-ROC: xác suất mô hình xếp một pha có sút cao hơn một pha không sút. AUC-PR nhạy với lớp hiếm hơn; mức đoán bừa của nó bằng tỉ lệ dương ({vn(gm['pos_rate'], 2)}), không phải 0,5. Với dữ liệu lệch lớp, AUC-ROC có thể trông đẹp trong khi AUC-PR cho thấy khoảng cách thật giữa các mô hình.", "AUC-ROC đo khả năng xếp hạng chung; AUC-PR khắt khe hơn với lớp hiếm. Dữ liệu lệch lớp nên em báo cả hai.")
H("D. Về giá trị Shapley", 2)
QA("Giá trị Shapley là gì?", f"Trong ví dụ: {ex['short'][4]} vào sau cùng thì dự đoán tăng {vn(o['last'], 2)}, vào đầu tiên thì tăng {vn(o['first'], 2)}; trung bình trên {o['n_orders']} thứ tự là {vn(o['phi'], 3)}.", "Là mức tăng trung bình mà một cầu thủ mang lại khi gia nhập, tính trên mọi thứ tự xuất hiện có thể có.")
QA("Khác gì thư viện SHAP?", "SHAP thường chia dự đoán cho các **đặc trưng** và phần lớn là xấp xỉ. Ở đây người chơi là **cầu thủ** (cả một đỉnh với mọi đặc trưng và các cạnh của nó), và tính chính xác bằng cách duyệt hết.", "SHAP chia cho đặc trưng và thường xấp xỉ; em chia cho cầu thủ và tính chính xác.")
QA("Vì sao tính chính xác được? Độ phức tạp thế nào?", f"Độ phức tạp là 2ⁿ lần chạy mô hình cho mỗi pha bóng. Với n ≤ {T_['max_players_per_graph']} là nhiều nhất 2.048. Tổng {num(F['n_coalitions'])} lần chạy, vài phút trên CPU. Với đồ thị cả trận (22 cầu thủ, khoảng 4 triệu nhóm con) thì phải quay lại lấy mẫu.", f"Mỗi pha bóng nhiều nhất {T_['max_players_per_graph']} cầu thủ, tức nhiều nhất 2.048 nhóm con, nên duyệt hết được.")
QA("\"Bỏ một cầu thủ\" nghĩa là gì? Vì sao thay bằng cầu thủ trung bình?", f"Hai cách đã thử: xoá hẳn đỉnh, hoặc thay đặc trưng của đỉnh bằng trung bình. Chọn trên val Euro: thay bằng trung bình cho ρ = {vn(V['shap_mean']['rho_val_mean'])}, xoá hẳn {vn(V['shap_remove']['rho_val_mean'])}. Xoá hẳn tạo ra đồ thị mô hình chưa từng gặp. Hạn chế: cầu thủ trung bình không có thật.",
   "Cầu thủ vắng mặt được thay bằng cầu thủ trung bình của tập huấn luyện. Em chọn cách này trên tập val; xoá hẳn thì tạo ra đồ thị nằm ngoài phân phối huấn luyện.")
QA("v(∅) là gì?", f"Là dự đoán khi mọi cầu thủ đều là cầu thủ trung bình. Trung bình trên World Cup khoảng 0,03. Nó chỉ dịch mọi φ trong cùng một pha bóng đi cùng một lượng, không đổi thứ hạng trong pha bóng.", "Là mức nền: dự đoán của mô hình khi chưa biết gì về từng cầu thủ.")
QA("Giá trị Shapley âm nghĩa là gì?", "Nghĩa là theo mô hình, sự có mặt của cầu thủ đó (so với một cầu thủ trung bình ở chỗ đó) làm giảm xác suất dẫn đến cú sút. Ví dụ: cầu thủ giữ bóng ở phần sân nhà, chuyền về.", "Cầu thủ đó làm dự đoán của mô hình thấp hơn so với khi thay bằng cầu thủ trung bình.")
QA("Giá trị Shapley có phải quan hệ nhân quả không?", "Không. Nó đo cầu thủ quan trọng thế nào đối với **mô hình**. Nó trung thành với mô hình (cộng đủ thành dự đoán), nhưng mô hình có thể sai, và mô hình chỉ thấy tương quan trong dữ liệu.", "Không. Nó giải thích mô hình, không chứng minh nguyên nhân.")
H("E. Về kết quả và đánh giá", 2)
QA("Shapley tương quan với xG + xA không cao hơn cách khác, vậy nó hơn ở đâu?", f"\"Một mình\" đạt {vn(solo['rho_xg_xa'])} nhưng tổng điểm thành {pct(solo['sum_ratio'])}; TreeSHAP-VAEP {vn(tv['rho_xg_xa'])} nhưng {pct(tv['zero_share'])} cầu thủ bị 0 điểm; GNNExplainer {vn(gx['rho_xg_xa'])} nhưng không cộng thành dự đoán và ổn định {vn(gx['stability'], 2)}. Thêm nữa, xG + xA chỉ ghi nhận hai người chạm bóng cuối nên không phải đáp án đúng.",
   "Nó không hơn về tương quan. Nó là cách duy nhất vừa cộng đủ thành dự đoán, vừa chấm mọi người tham gia, và không yếu rõ ở tiêu chí nào.")
QA("Nếu \"Một mình\" tương quan và ổn định cao hơn, sao không dùng nó?", f"Vì nó không phải phép chia: tổng điểm bằng {pct(solo['sum_ratio'])} dự đoán, tức đếm trùng phần mà nhiều người cùng tạo ra. Nó trả lời câu hỏi \"một mình người này làm được gì\", không phải \"người này đóng góp bao nhiêu vào pha bóng này\".", "Vì tổng điểm của nó vượt dự đoán 30%: nó đếm trùng, không phải cách chia công.")
QA("Vì sao bỏ hướng Hybrid Centrality ban đầu?", f"Điểm = α · PageRank + (1 − α) · điểm GNNExplainer. Dò α trên val: tốt nhất tại α = 0 (ρ = {vn(G['alpha']['rho_alpha0'])}), giảm dần đến {vn(G['alpha']['rho_alpha1'])} khi α = 1. Nhóm coi đây là một kết quả, không chỉnh quy trình để ép α > 0.", "Vì dò α trên tập val ra α = 0: PageRank không bổ sung thông tin; và trọng số GNNExplainer không cộng thành dự đoán.")
QA("Độ ổn định đo thế nào? Vì sao quan trọng?", f"Lấy cầu thủ đá từ 4 trận, xếp các trận theo thứ tự, tính điểm trung bình mỗi 90 phút ở các trận lẻ và các trận chẵn, rồi tính Spearman giữa hai nửa. Shapley {vn(shp['stability'], 2)} (khoảng 95%: {vn(shp['stability_ci_low'], 2)} – {vn(shp['stability_ci_high'], 2)}). Một cách chấm tốt phải phản ánh năng lực, không phải may rủi của một trận.", "Chia các trận của mỗi cầu thủ làm hai nửa rồi so điểm. Điểm phản ánh năng lực thì phải lặp lại giữa các trận.")
QA("Phép thử xoá cầu thủ có công bằng không?", f"Bỏ người điểm Shapley cao nhất làm ŷ giảm {vn(d1['shapley'])}, mức tối đa có thể là {vn(d1['oracle'])}; theo GNNExplainer {vn(d1['gnnexplainer'])}, ngẫu nhiên {vn(d1['random'])}. Phép thử dùng đúng cách bỏ cầu thủ mà Shapley được tính trên đó, nên nó có lợi cho Shapley. Điều đáng nhìn là Shapley sát mức tối đa.", "Không hoàn toàn: nó có lợi cho Shapley vì dùng cùng hàm giá trị. Em nêu rõ điều này và chỉ dùng nó để kiểm tra tính trung thành với mô hình.")
QA("Kết quả có phụ thuộc lần huấn luyện không?", f"Tính lại Shapley trên GAT seed 43 và 44: Spearman xếp hạng cả giải giữa các seed từ {vn(F['seed_agreement'][0], 2)} đến {vn(F['seed_agreement'][1], 2)}.", "Gần như không: xếp hạng cả giải giữa ba lần huấn luyện tương quan 0,96 đến 0,98.")
QA("Vì sao hậu vệ, thủ môn và trung phong cắm xếp thấp?", f"Nhãn là \"dẫn đến cú sút\" nên chỉ đo tấn công. Và mô hình không thấy cú sút: người chỉ xuất hiện để dứt điểm gần như không có mặt trong đồ thị. Giroud (Chiếc giày Đồng) đứng thứ {AW['Olivier Giroud']['shap_rank']}.", "Vì mô hình chỉ đo đóng góp tấn công và không thấy cú sút.")
QA("Khoảng tin cậy tính thế nào?", "Bootstrap theo trận: lấy mẫu lại 64 trận có hoàn lại, 2.000 lần, tính lại AUC mỗi lần, lấy phân vị 2,5% và 97,5%. Lấy mẫu theo trận chứ không theo pha bóng vì các pha bóng cùng trận không độc lập.", "Bootstrap lấy mẫu lại theo trận, 2.000 lần.")
H("F. Về hạn chế và hướng phát triển", 2)
QA("Hạn chế lớn nhất của đồ án là gì?", "Xem mục 9. Ba điểm nên nêu trước: giải thích mô hình chứ không phải sự thật; GAT kém VAEP-lite về dự đoán; mô hình không thấy cú sút và cầu thủ không bóng.", "Điểm Shapley giải thích mô hình, mà mô hình thì chưa phải tốt nhất và chỉ thấy phần có bóng trước cú sút.")
QA("Kết quả này dùng được vào việc gì?", "Xếp hạng đóng góp tấn công có tính đến người triển khai bóng (ví dụ Modrić); xem từng pha bóng ai quan trọng (trang web); tìm cặp cầu thủ bổ trợ hay thay thế nhau. Nên dùng như một góc nhìn bổ sung cho xG + xA, không thay thế.", "Bổ sung cho các chỉ số hiện có: nhận ra người triển khai bóng mà xG + xA bỏ sót.")
QA("Nếu có thêm thời gian em làm gì?", "Huấn luyện GNN có che ngẫu nhiên cầu thủ để việc bỏ cầu thủ nằm trong phân phối; hiệu chỉnh xác suất; Shapley lấy mẫu cho đồ thị cả trận và dữ liệu tracking; thêm giải đấu (Wyscout); so với PGExplainer.", "Huấn luyện mô hình có che cầu thủ, thử thêm giải đấu và so thêm phương pháp giải thích khác.")
QA("Làm sao tin được các con số của em?", f"Bước 18 nạp lại mô hình, chạy lại trên cả {T_['n_matches']} trận và so với số đã lưu: {F['checks']['passed']}/{F['checks']['n']} khớp. Có 85 kiểm thử tự động. Trang web tự tính lại Shapley trong trình duyệt và khớp với Python. Mã băm của file mô hình được ghi lại.", "Toàn bộ quy trình chạy lại được và đã được đối chiếu: 29 trên 29 phép chạy lại khớp số đã lưu.")

# ================================================================== 12
H("12. Bảng tra thuật ngữ")
T(["Thuật ngữ", "Nghĩa"],
  [["Pha bóng (possession)", "Chuỗi hành động liên tục của một đội"], ["Nhãn y", "1 nếu pha bóng có cú sút"], ["ŷ", "Xác suất mô hình dự đoán"],
   ["Đỉnh, cạnh", "Cầu thủ, đường chuyền"], ["Truyền thông điệp", "Mỗi đỉnh thu thông tin từ hàng xóm ở mỗi tầng GNN"], ["Chú ý (attention)", "Trọng số học được cho mỗi hàng xóm"],
   ["Readout", "Gộp mọi đỉnh thành một vector cho cả đồ thị"], ["Epoch", "Một vòng học qua toàn bộ tập train"], ["Seed", "Số khởi tạo ngẫu nhiên; đổi seed là huấn luyện lại"],
   ["Train / val / test", "Học / chọn tham số / đánh giá cuối"], ["Overfitting", "Học thuộc tập train, kém trên dữ liệu mới"], ["Dừng sớm", "Dừng huấn luyện khi val không cải thiện"],
   ["Hiệu chỉnh (calibration)", "ŷ khớp tần suất thật đến đâu"], ["Rò rỉ nhãn", "Đầu vào vô tình chứa thông tin về đáp án"], ["Cắt đối xứng", "Bỏ cú sút và hành động hỏng ở cuối, ở cả hai lớp"],
   ["Nhóm con S", "Một tập con cầu thủ của pha bóng"], ["v(S), v(∅), v(N)", "Dự đoán khi chỉ còn nhóm S / chưa có ai / đủ người"], ["φᵢ", "Giá trị Shapley của cầu thủ i"],
   ["Tính hiệu quả", "Σ φ = ŷ − v(∅)"], ["Bỏ-một-người", "v(N) − v(N bỏ i)"], ["Một mình", "v({i}) − v(∅)"],
   ["xG, xA", "Bàn thắng kỳ vọng, kiến tạo kỳ vọng"], ["xGChain, xGBuildup", "xG của pha bóng cho mọi người tham gia; bản không tính người sút và người chuyền cuối"],
   ["xT", "Expected Threat: giá trị nguy hiểm của từng ô sân"], ["VAEP", "Định giá hành động bằng thay đổi xác suất ghi bàn"], ["PageRank", "Độ trung tâm của đỉnh trên mạng chuyền bóng cả trận"],
   ["Spearman ρ", "Tương quan thứ hạng"], ["Bootstrap", "Lấy mẫu lại có hoàn lại để ước lượng khoảng tin cậy"], ["p-value", "Xác suất thấy chênh lệch như vậy nếu thật ra không có khác biệt; dưới 0,05 thường coi là có ý nghĩa"]],
  widths=[4.6, 12.0], size=9.5)

doc.save(OUT)
print(f"{OUT.name}: {QN[0]} câu hỏi, {len(doc.tables)} bảng, {len(doc.inline_shapes)} hình")
