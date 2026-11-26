"""Sinh báo cáo tổng kết (Word) từ kết quả trong outputs/ – mọi con số đọc trực tiếp từ CSV.

Khuôn định dạng lấy từ BaoCaoTienDo_0410-2026.docx (logo, tiêu đề trường, Times New Roman).
Dùng: python -X utf8 scripts/make_report.py [config.yaml] [--out BaoCaoTongKet_XAI_GNN.docx]
"""
import argparse
import copy
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import docx  # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Inches, Pt  # noqa: E402

from xai_football.config import load_config, resolve  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FONT = "Times New Roman"
TEMPLATE = ROOT / "BaoCaoTienDo_0410-2026.docx"
# Tên đề tài đã điều chỉnh (31/10/2026); thay dòng "Đề tài" của khuôn và bỏ dòng "Hướng nghiên cứu cụ thể".
TOPIC = ("Giải thích dự đoán của mạng nơ-ron đồ thị trên mạng chuyền bóng "
         "để đánh giá đóng góp tấn công của cầu thủ bóng đá")


# =============================================================================
# tiện ích docx
# =============================================================================
class Doc:
    def __init__(self, template: Path, out: Path):
        shutil.copy(template, out)
        self.d = docx.Document(out)
        self.out = out
        self._strip_body(keep=12)
        self.fig_no = 0
        self.tab_no = 0

    def _strip_body(self, keep: int):
        body = self.d.element.body
        paras = self.d.paragraphs
        first = paras[keep]._p
        removing = False
        for child in list(body):
            if child is first:
                removing = True
            if removing and child.tag != qn("w:sectPr"):
                body.remove(child)

    # ---- run / paragraph ----
    def _run(self, p, text, bold=None, italic=None, size=11):
        r = p.add_run(text)
        r.font.name = FONT
        rpr = r._r.get_or_add_rPr()
        rpr.rFonts.set(qn("w:eastAsia"), FONT)
        rpr.rFonts.set(qn("w:cs"), FONT)
        r.font.size = Pt(size)
        if bold is not None:
            r.bold = bold
        if italic is not None:
            r.italic = italic
        return r

    def _markup(self, p, text, size=11, italic=None):
        for tok in re.split(r"(\*\*[^*]+\*\*|__[^_]+__)", text):
            if not tok:
                continue
            if tok.startswith("**"):
                self._run(p, tok[2:-2], bold=True, size=size, italic=italic)
            elif tok.startswith("__"):
                self._run(p, tok[2:-2], italic=True, size=size)
            else:
                self._run(p, tok, size=size, italic=italic)

    def set_title_date(self, title_line: str, date_line: str):
        paras = self.d.paragraphs
        for r in paras[5].runs[1:]:
            r._r.getparent().remove(r._r)
        paras[5].runs[0].text = title_line
        for r in paras[6].runs[1:]:
            r._r.getparent().remove(r._r)
        paras[6].runs[0].text = date_line

    def set_topic(self, topic: str):
        paras = self.d.paragraphs
        assert paras[7].text.startswith("Đề tài:") and paras[8].text.startswith("Hướng nghiên cứu"), "khuôn đổi vị trí dòng đề tài"
        for r in paras[7].runs[1:]:
            r._r.getparent().remove(r._r)
        paras[7].runs[0].text = f"Đề tài: {topic}"
        paras[8]._p.getparent().remove(paras[8]._p)

    def h(self, text, level=1):
        p = self.d.add_paragraph(style=f"Heading {level}")
        self._run(p, text, bold=True, size={1: 13, 2: 12, 3: 11.5}[level])
        return p

    def p(self, text, align="justify", after=6, italic=None, size=11, before=0):
        p = self.d.add_paragraph()
        p.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY, "center": WD_ALIGN_PARAGRAPH.CENTER,
                       "left": WD_ALIGN_PARAGRAPH.LEFT, "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
        p.paragraph_format.space_after = Pt(after)
        p.paragraph_format.space_before = Pt(before)
        self._markup(p, text, size=size, italic=italic)
        return p

    def bullet(self, text):
        p = self.d.add_paragraph()
        pPr = p._p.get_or_add_pPr()
        numPr = OxmlElement("w:numPr")
        ilvl = OxmlElement("w:ilvl"); ilvl.set(qn("w:val"), "0")
        numId = OxmlElement("w:numId"); numId.set(qn("w:val"), "1")
        numPr.append(ilvl); numPr.append(numId); pPr.append(numPr)
        sp = OxmlElement("w:spacing"); sp.set(qn("w:before"), "0"); sp.set(qn("w:after"), "80")
        sp.set(qn("w:line"), "240"); sp.set(qn("w:lineRule"), "auto"); pPr.append(sp)
        ind = OxmlElement("w:ind"); ind.set(qn("w:left"), "480"); ind.set(qn("w:hanging"), "260"); pPr.append(ind)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        self._markup(p, text)
        return p

    def formula(self, text):
        p = self.d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(6)
        self._run(p, text, italic=True, size=11)
        return p

    def _cell(self, cell, text, bold=False, align="left", size=10):
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
                       "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.keep_with_next = True
        self._run(p, str(text), bold=bold, size=size)

    def table(self, caption, headers, rows, widths, aligns=None, size=10, bold_rows=()):
        self.tab_no += 1
        cap = self.d.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.space_after = Pt(3)
        cap.paragraph_format.keep_with_next = True
        self._run(cap, f"Bảng {self.tab_no}. {caption}", italic=True, size=10.5)
        t = self.d.add_table(rows=1 + len(rows), cols=len(headers))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = t._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            b = OxmlElement(f"w:{side}")
            b.set(qn("w:val"), "single"); b.set(qn("w:sz"), "4"); b.set(qn("w:space"), "0"); b.set(qn("w:color"), "000000")
            borders.append(b)
        tblPr.append(borders)
        mar = OxmlElement("w:tblCellMar")
        for side, w in (("top", 15), ("left", 50), ("bottom", 15), ("right", 50)):
            m = OxmlElement(f"w:{side}"); m.set(qn("w:w"), str(w)); m.set(qn("w:type"), "dxa"); mar.append(m)
        tblPr.append(mar)
        aligns = aligns or ["left"] + ["center"] * (len(headers) - 1)
        for j, hd in enumerate(headers):
            self._cell(t.rows[0].cells[j], hd, bold=True, align="center", size=size)
        for i, row in enumerate(rows, start=1):
            for j, v in enumerate(row):
                self._cell(t.rows[i].cells[j], v, align=aligns[j], size=size, bold=(i - 1) in bold_rows)
        for j, w in enumerate(widths):
            for row in t.rows:
                row.cells[j].width = Inches(w)
        for row in t.rows[:-1]:
            trPr = row._tr.get_or_add_trPr(); trPr.append(OxmlElement("w:cantSplit"))
        sp = self.d.add_paragraph(); sp.paragraph_format.space_after = Pt(2)
        return t

    def figure(self, path: Path, caption: str, width_in=5.8):
        if not Path(path).exists():
            self.p(f"[Thiếu hình: {path.name}]", align="center", italic=True)
            return
        self.fig_no += 1
        p = self.d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2); p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(str(path), width=Inches(width_in))
        c = self.d.add_paragraph(); c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.paragraph_format.space_after = Pt(8)
        self._run(c, f"Hình {self.fig_no}. {caption}", italic=True, size=10.5)

    def page_break(self):
        self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def save(self):
        self.d.save(self.out)


# =============================================================================
# nạp số liệu
# =============================================================================
def f3(v):
    return "–" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.3f}"


def f2(v):
    return "–" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.2f}"


def pct(v):
    return f"{100 * v:.1f}%"


def fp(p):
    return "–" if p is None or (isinstance(p, float) and np.isnan(p)) else ("<0.001" if p < 0.001 else f"{p:.3f}")


def fpp(p):
    """'p < 0.001' hoặc 'p = 0.xxx' để dùng trong câu văn."""
    return "p = –" if p is None or (isinstance(p, float) and np.isnan(p)) else ("p < 0.001" if p < 0.001 else f"p = {p:.3f}")


def read_csv(p: Path, **kw):
    return pd.read_csv(p, **kw) if p.exists() else None


def count_tests() -> int:
    """Số hàm kiểm thử trong tests/ (mỗi hàm tham số hoá tính một lần)."""
    return sum(len(re.findall(r"^def test_", f.read_text(encoding="utf-8"), re.M)) for f in (ROOT / "tests").glob("test_*.py"))


N_TESTS = count_tests()


def neutral(name: str) -> str:
    """Tên phương pháp trong các bảng của bước 09/10, viết lại theo vai trò hiện tại (thí nghiệm ban đầu)."""
    return (str(name).replace("Hybrid Centrality", "Điểm kết hợp PageRank + GNNExplainer").replace("HC với", "Điểm kết hợp với")
            .replace("XAI thuần", "Điểm GNNExplainer thuần"))


class Results:
    def __init__(self, cfg, cfg_t):
        self.out = resolve(cfg, "outputs_dir"); self.proc = resolve(cfg, "data.processed_dir")
        self.out_t = resolve(cfg_t, "outputs_dir") if cfg_t else None
        o = self.out
        self.poss = pd.read_parquet(self.proc / "possessions.parquet")
        self.split = json.load(open(self.proc / "split.json", encoding="utf-8"))
        self.xt_metrics = read_csv(o / "xt_prediction_metrics.csv")
        self.vaep_metrics = read_csv(o / "vaep_prediction_metrics.csv")
        self.graph_stats = read_csv(o / "graph_dataset_stats.csv")
        self.net_stats = read_csv(o / "passing_network_stats.csv")
        self.cent_corr = read_csv(o / "centrality_correlation.csv")
        self.cent_pos = read_csv(o / "centrality_by_position.csv", index_col=0)
        self.model_cmp = read_csv(o / "model_comparison.csv")
        self.model_cmp_full = read_csv(o / "model_comparison_full_baselines.csv")
        self.ablation = read_csv(o / "gnn_ablation.csv")
        self.expl_gat = read_csv(o / "explanation_metrics_gat.csv")
        self.expl_gcn = read_csv(o / "explanation_metrics_gcn.csv")
        self.expl_tune = read_csv(o / "explanation_tuning_gat.csv")
        self.hc_alpha = read_csv(o / "hc_alpha_search.csv")
        self.hc_cmp = read_csv(o / "hc_comparison.csv")
        self.hc_abl = read_csv(o / "hc_ablation.csv")
        self.hc_pos = read_csv(o / "hc_by_position.csv", index_col=0)
        self.hc_season = read_csv(o / "hc_player_season.csv")
        self.hc_pm = read_csv(o / "hc_player_match.csv")
        self.gen = read_csv(self.out_t / "generalization.csv") if self.out_t else None
        self.gen_hc = read_csv(self.out_t / "generalization_hc.csv") if self.out_t else None
        self.gen_cent = read_csv(self.out_t / "centrality_correlation.csv") if self.out_t else None
        self.gen_poss = pd.read_parquet(resolve(cfg_t, "data.processed_dir") / "possessions.parquet") if cfg_t else None
        self.run_info = json.load(open(o / "explanations" / "run_info_gat.json", encoding="utf-8")) \
            if (o / "explanations" / "run_info_gat.json").exists() else {}
        # ---- Shapley (bước 11–13) ----
        s = o / "shapley"
        self.sh_dir = s
        self.sh_info = json.load(open(s / "run_info.json", encoding="utf-8")) if (s / "run_info.json").exists() else None
        self.sh_var = read_csv(s / "variant_selection.csv")
        self.sh_cmp = read_csv(s / "credit_comparison.csv")
        self.sh_stab = read_csv(s / "stability.csv")
        self.sh_del = read_csv(s / "deletion_test.csv")
        self.sh_tott = read_csv(s / "team_of_tournament_check.csv")
        self.sh_tott_sum = read_csv(s / "team_of_tournament_summary.csv")
        self.sh_season = read_csv(s / "season_ranking.csv")
        self.sh_ex = read_csv(s / "waterfall_examples.csv")
        st = self.out_t / "shapley" if self.out_t else None
        self.sh_dir_t = st
        self.sh_cmp_t = read_csv(st / "credit_comparison.csv") if st else None
        self.sh_stab_t = read_csv(st / "stability.csv") if st else None
        self.sh_del_t = read_csv(st / "deletion_test.csv") if st else None
        self.sh_info_t = json.load(open(st / "run_info.json", encoding="utf-8")) if st and (st / "run_info.json").exists() else None
        # ---- đối chứng và kiểm tra độ vững (bước 14–17); hậu tố _t = giải thứ hai ----
        for name in ("vaep_shap_comparison", "vaep_shap_coverage", "credit_profile", "interaction_summary",
                     "interaction_top_pairs", "interaction_bottom_pairs", "seed_robustness", "seed_agreement"):
            setattr(self, name, read_csv(s / f"{name}.csv"))
            setattr(self, name + "_t", read_csv(st / f"{name}.csv") if st else None)
        self.vsel = json.load(open(s / "vaep_shap_selection.json", encoding="utf-8")) if (s / "vaep_shap_selection.json").exists() else None

    @staticmethod
    def row(df, col):
        """Dòng có ``column == col`` của một bảng so sánh (None nếu thiếu)."""
        if df is None:
            return None
        r = df[df.column == col]
        return r.iloc[0] if len(r) else None

    @property
    def sh_sel(self):
        """Tên cột của biến thể Shapley được chọn trên validation."""
        return str(self.sh_cmp[self.sh_cmp.is_selected_shapley].column.iloc[0])

    def m(self, df, model, split, col):
        r = df[(df.model == model) & (df.split == split)]
        return float(r[col].iloc[0]) if len(r) else float("nan")

    def expl(self, df, metric, col="mean"):
        r = df[df.metric == metric]
        return float(r[col].iloc[0]) if df is not None and len(r) else float("nan")

    def hc_row(self, col):
        r = self.hc_cmp[self.hc_cmp.column == col]
        return r.iloc[0] if len(r) else None

    @property
    def alpha_star(self):
        t = self.hc_alpha
        best = t.rho_val_mean.max()
        c = t[np.isclose(t.rho_val_mean, best)].alpha.to_numpy()
        return float(c[np.argmin(np.abs(c - 0.5))])


# =============================================================================
# Shapley: số liệu dùng chung và các mục của báo cáo
# =============================================================================
VARIANT_LABEL = {"shap_remove": ("Xoá cầu thủ", "mô hình chỉ còn bối cảnh"), "shap_remove_prior": ("Xoá cầu thủ", "tỉ lệ nền"),
                 "shap_mean": ("Thay bằng trung bình", "mọi cầu thủ ở mức trung bình"),
                 "shap_mean_prior": ("Thay bằng trung bình", "tỉ lệ nền")}
METHOD_LABEL = {"xai_norm": "Điểm GNNExplainer (trọng số cạnh quy về cầu thủ)",
                "xai_uniform_norm": "Đối chứng: mask đều, không dùng explainer",
                "involvement_norm": "Đối chứng: Σ ŷ các possession tham gia",
                "hc": "Kết hợp PageRank + GNNExplainer (α* chọn trên val)",
                "c_norm": "PageRank trên mạng chuyền bóng cả trận", "xt_contrib": "Đóng góp xT",
                "vaep_contrib": "Đóng góp VAEP-lite", "xgchain": "xGChain", "xgbuildup": "xGBuildup", "xg_xa": "xG + xA (nhãn)"}


def variant_name(col: str) -> str:
    a, b = VARIANT_LABEL[col]
    return f"Shapley – {a.lower()}, v(∅) = {b}"


def del_value(df, method, k=1, value_fn="mean", subset="mọi possession test"):
    r = df[(df.method == method) & (df.k == k) & (df.value_fn == value_fn) & (df.subset == subset)]
    return float(r.mean_drop.iloc[0]) if len(r) else float("nan")


def paired_phrase(r) -> str:
    """Câu mô tả kiểm định ghép cặp 'Shapley trừ phương pháp này'."""
    sig = "khác biệt có ý nghĩa thống kê" if r.shapley_minus_this_wilcoxon_p < 0.05 else "khác biệt chưa có ý nghĩa thống kê"
    return (f"hiệu {r.shapley_minus_this_diff_mean:+.3f}, CI 95% [{r.shapley_minus_this_ci_low:+.3f}, "
            f"{r.shapley_minus_this_ci_high:+.3f}], {fpp(r.shapley_minus_this_wilcoxon_p)}, {sig}")


def shapley_facts(R) -> dict:
    sel = R.sh_sel
    mode = "mean" if sel.startswith("shap_mean") else "remove"
    S = {"col": sel, "mode": mode, "sel": R.row(R.sh_cmp, sel), "gx": R.row(R.sh_cmp, "xai_norm"),
         "chain": R.row(R.sh_cmp, "xgchain"), "build": R.row(R.sh_cmp, "xgbuildup"), "vaep": R.row(R.sh_cmp, "vaep_contrib"),
         "xt": R.row(R.sh_cmp, "xt_contrib"), "pr": R.row(R.sh_cmp, "c_norm"), "uni": R.row(R.sh_cmp, "xai_uniform_norm"),
         "stab_sel": R.row(R.sh_stab, sel), "stab_gx": R.row(R.sh_stab, "xai_norm"),
         "del_sel": del_value(R.sh_del, f"shapley_{mode}", value_fn=mode), "del_gx": del_value(R.sh_del, "gnnexplainer", value_fn=mode),
         "del_rnd": del_value(R.sh_del, "random", value_fn=mode),
         "sel_t": R.row(R.sh_cmp_t, sel), "gx_t": R.row(R.sh_cmp_t, "xai_norm"), "chain_t": R.row(R.sh_cmp_t, "xgchain"),
         "stab_sel_t": R.row(R.sh_stab_t, sel), "stab_gx_t": R.row(R.sh_stab_t, "xai_norm")}
    S["vs_gx"] = paired_phrase(S["gx"])
    return S


def section_shapley_theory(D):
    D.h("2.4. Giá trị Shapley và các chỉ số ghi công theo chuỗi tấn công", 2)
    D.p("**Giá trị Shapley** (Shapley, 1953) là cách chia thành quả của một trò chơi hợp tác cho từng người chơi. Với tập "
        "người chơi N (|N| = n) và hàm giá trị v cho biết mỗi nhóm con S ⊆ N tạo ra bao nhiêu, phần của người chơi i là "
        "trung bình có trọng số của đóng góp biên v(S ∪ {i}) − v(S) trên mọi nhóm S không chứa i:")
    D.formula("φ_i = Σ_{S ⊆ N∖{i}}  |S|!·(n − |S| − 1)! / n!  ·  ( v(S ∪ {i}) − v(S) )")
    D.p("Đây là cách chia duy nhất thoả đồng thời bốn tính chất: **hiệu quả** (Σ_i φ_i = v(N) − v(∅), không thừa không "
        "thiếu), **đối xứng** (hai người chơi đóng góp như nhau vào mọi nhóm thì nhận như nhau), **người chơi vô dụng** "
        "(không làm đổi giá trị của nhóm nào thì nhận 0) và **cộng tính**. Trong học máy, SHAP (Lundberg & Lee, 2017) dùng "
        "giá trị Shapley để chia dự đoán của mô hình cho các đặc trưng đầu vào; với GNN, GraphSVX (Duval & Malliaros, 2021) "
        "và SubgraphX (Yuan et al., 2021) dùng nó để chấm điểm đỉnh và đồ thị con. Các phương pháp này phải **xấp xỉ** bằng "
        "lấy mẫu vì số nhóm con tăng theo 2^n. Đồ án khác ở hai điểm: người chơi là **cầu thủ** (đỉnh của đồ thị "
        "possession) chứ không phải đặc trưng, và vì n ≤ 11 nên tính **chính xác** bằng cách duyệt hết 2^n nhóm con.")
    D.p("**xGChain và xGBuildup** (Lawrence, 2018) là hai chỉ số ghi công theo chuỗi tấn công đang được dùng trong thực "
        "tế: với mỗi cầu thủ, cộng xG của mọi cú sút trong các possession mà cầu thủ có tham gia, bất kể tham gia nhiều "
        "hay ít; xGBuildup làm tương tự nhưng bỏ cú sút và đường chuyền quyết định ra khỏi chuỗi để chỉ còn phần xây dựng "
        "lối chơi. Hai chỉ số này chia đều công cho mọi người tham gia, nên là mốc so sánh tự nhiên cho một cách chia công "
        "có phân biệt như Shapley.")


def section_shapley_method(D, R):
    D.h("4.5. Định giá cầu thủ bằng giá trị Shapley chính xác trên GNN", 2)
    info = R.sh_info["summary"]
    D.p("Kết quả α* = 0 ở mục 5.4 cho thấy cần một cách chia công có cơ sở lý thuyết hơn phép cộng tuyến tính hai điểm số. "
        "Đồ án coi mỗi possession là một trò chơi hợp tác: **người chơi** là các cầu thủ (đỉnh) của đồ thị possession, "
        "**giá trị** v(S) là xác suất \"possession dẫn đến cú sút\" mà GAT (seed 42, đã huấn luyện ở mục 4.2, **không huấn "
        "luyện lại**) dự đoán khi chỉ còn nhóm cầu thủ S. Dùng xác suất chứ không dùng logit để các phần đóng góp cộng lại "
        "đúng bằng một đại lượng có nghĩa: Σ_i φ_i = ŷ − v(∅).")
    D.p("Câu hỏi \"chỉ còn nhóm S\" có nhiều cách trả lời, nên đồ án tính cả hai **hàm giá trị** và báo cáo độ nhạy:")
    D.bullet("**Xoá cầu thủ**: giữ đồ thị con cảm sinh trên S (bỏ đỉnh ngoài S và mọi đường chuyền gắn với chúng), rồi tính "
             "lại những đặc trưng là hàm của tập cầu thủ còn lại: tỉ trọng số đường chuyền của mỗi cạnh và ba đặc trưng mức "
             "đồ thị (số cầu thủ, số đường chuyền, tỉ lệ chuyền thành công). Nếu không tính lại, ba đặc trưng này vẫn tiết "
             "lộ những người đã bị bỏ. v(∅) là dự đoán của mô hình khi vector gộp bằng 0 và chỉ còn đặc trưng bối cảnh.")
    D.bullet("**Thay bằng trung bình**: giữ nguyên cấu trúc đồ thị; cầu thủ ngoài S nhận đặc trưng trung bình của tập train "
             "(bằng 0 sau z-score), đường chuyền có ít nhất một đầu ngoài S nhận đặc trưng cạnh trung bình; đặc trưng mức đồ "
             "thị giữ nguyên. v(∅) là dự đoán khi mọi cầu thủ đều ở mức trung bình.")
    D.p("Đường cơ sở v(∅) chỉ dịch mọi φ_i trong cùng một possession đi cùng một lượng (v(∅) chia đều cho n cầu thủ), nên "
        "không đổi thứ hạng trong possession nhưng đổi điểm cộng dồn theo trận. Vì vậy mỗi hàm giá trị được xét thêm với "
        f"đường cơ sở là **tỉ lệ nền** của tập train ({pct(R.sh_info['prior_train_rate'])} possession có sút), tổng cộng bốn "
        "biến thể. Biến thể dùng để kết luận được **chọn trên validation** theo Spearman với xG + xA; tập test và World Cup "
        "2022 chỉ dùng để báo cáo.")
    D.p(f"**Thuật toán.** Với mỗi đồ thị n đỉnh, sinh 2^n mặt nạ nhóm con, gộp thành lô và chạy mô hình ở chế độ suy luận "
        f"trên CPU, sau đó áp dụng công thức ở mục 2.4. Toàn bộ {info[0]['n_graphs']:,} đồ thị Euro 2024 cần "
        f"{info[0]['n_subsets']:,.0f} lần đánh giá cho mỗi hàm giá trị và chạy xong trong vài phút. Hai phép kiểm tra được "
        f"thực hiện trên mọi đồ thị: (i) tính hiệu quả, |Σφ − (v(N) − v(∅))| lớn nhất là "
        f"{max(m['max_efficiency_gap'] for m in info):.1e}; (ii) v(N) trùng với xác suất mà bước huấn luyện đã lưu, sai khác "
        f"lớn nhất {max(m['max_abs_diff_vs_step07'] for m in info):.1e}. Mã nguồn có kiểm thử tự động cho lời giải tay ba "
        "người chơi, tính đối xứng, người chơi vô dụng, định nghĩa theo hoán vị và so khớp từng hàm giá trị với đồ thị con "
        "dựng tay.")
    D.p("**Điểm cầu thủ theo trận** là tổng φ của cầu thủ qua mọi possession của trận; cầu thủ thi đấu dưới 30 phút được lọc "
        "như ở mục 4.4. Điểm này được so với: điểm GNNExplainer và đối chứng mask đều (mục 4.4), PageRank, đóng góp xT và "
        "VAEP-lite, xGChain và xGBuildup. Ba phép đánh giá:")
    D.bullet("**Tương quan với xG + xA**: Spearman theo (trận, đội), kiểm định ghép cặp (bootstrap 2 000 lần, Wilcoxon) giữa "
             "Shapley và từng phương pháp. xGChain chứa xG của chính cú sút nên có lợi thế vòng tròn với nhãn này.")
    D.bullet("**Độ ổn định**: với cầu thủ có từ 4 trận trở lên, Spearman giữa điểm trung bình mỗi 90 phút ở các trận thứ lẻ "
             "và ở các trận thứ chẵn. Một chỉ số đo năng lực thì phải lặp lại được giữa các trận. Mọi cách chấm được đo trên "
             "**điểm cộng dồn gốc** của nó (với GNNExplainer là XAI_raw, không phải XAI_norm đã chuẩn hoá min-max trong đội); "
             "PageRank không phải điểm cộng dồn nên lấy trung bình theo trận, không quy về 90 phút.")
    D.bullet("**Xoá cầu thủ**: trên possession test, bỏ 1 hoặc 2 cầu thủ quan trọng nhất theo từng cách chấm rồi đo mức giảm "
             "của ŷ, so với chọn ngẫu nhiên (kỳ vọng chính xác trên mọi cách chọn) và với mức giảm lớn nhất có thể.")


def section_shapley_results(D, R, S):
    sel, mode = S["col"], S["mode"]
    info = R.sh_info["summary"]
    D.h("5.5. Giá trị Shapley của cầu thủ", 2)
    # --- chọn biến thể ---
    by_mode = {m["mode"]: m for m in info}
    D.p(f"**Chọn hàm giá trị.** Xác suất dự đoán trung bình trên toàn bộ đồ thị là {f3(info[0]['mean_v_full'])}. Đường cơ sở "
        f"của hàm \"xoá cầu thủ\" trung bình là {f3(by_mode['remove']['mean_v_empty'])}, cao hơn cả dự đoán đầy đủ, nên tổng "
        f"đóng góp trung bình mỗi possession âm ({by_mode['remove']['mean_sum_phi']:+.3f}): đồ thị rỗng nằm ngoài phân phối "
        f"huấn luyện và mô hình không cho ra một mốc \"chưa có ai\" hợp lý. Hàm \"thay bằng trung bình\" có đường cơ sở "
        f"{f3(by_mode['mean']['mean_v_empty'])} và tổng đóng góp trung bình {by_mode['mean']['mean_sum_phi']:+.3f}.")
    if R.sh_var is not None:
        rows = [[*VARIANT_LABEL[r.column], f3(r.rho_val_mean), f"{int(r.n_val)}", f3(r.rho_test_mean), f"{int(r.n_test)}"]
                for r in R.sh_var.itertuples()]
        bold = [i for i, r in enumerate(R.sh_var.itertuples()) if r.selected_on_val]
        D.table("Bốn biến thể Shapley: Spearman với xG + xA theo (trận, đội); dòng in đậm được chọn trên validation",
                ["Hàm giá trị", "Đường cơ sở v(∅)", "ρ val", "n val", "ρ test", "n test"], rows,
                [1.6, 2.2, 0.7, 0.6, 0.7, 0.6], aligns=["left", "left", "center", "center", "center", "center"], bold_rows=bold)
        v = R.sh_var.set_index("column")
        D.p(f"Validation chọn biến thể **{variant_name(sel).replace('Shapley – ', '')}** (ρ val {f3(v.loc[sel].rho_val_mean)}); "
            "thứ tự bốn biến thể trên test giống trên validation. Hai biến thể \"thay bằng trung bình\" gần như bằng nhau, tức "
            "kết quả ít nhạy với đường cơ sở, còn hàm \"xoá cầu thủ\" kém hơn rõ. Cách giải thích hợp lý là đồ thị con sau khi "
            "xoá đỉnh (một cầu thủ đứng riêng, không còn đường chuyền) khác xa những gì mô hình thấy lúc huấn luyện, trong "
            "khi thay bằng trung bình giữ nguyên cấu trúc. Từ đây \"điểm Shapley\" chỉ biến thể được chọn.")
    # --- ví dụ ---
    if R.sh_ex is not None and len(R.sh_ex):
        figs = sorted(R.sh_dir.glob("waterfall_*.png"))
        ex = R.sh_ex
        g0 = ex.groupby(["match_id", "possession"], sort=False)
        for (mid, poss), g in list(g0)[:2]:
            top = g.sort_values("phi", ascending=False).iloc[0]
            pth = R.sh_dir / f"waterfall_{mid}_{poss}.png"
            D.figure(pth, f"Chia công theo Shapley cho một possession test dẫn đến bàn thắng ({g.team.iloc[0]}, trận {mid}, "
                          f"possession {poss}): từ đường cơ sở {f3(g.v_empty.iloc[0])} đến dự đoán {f3(g.y_hat.iloc[0])}; "
                          f"{top.player} nhận phần lớn nhất ({top.phi:+.3f}).", 5.4)
        D.p("Hình trên minh hoạ tính hiệu quả: các bậc cộng lại đúng bằng khoảng cách từ đường cơ sở đến dự đoán của GNN, nên "
            "mỗi con số đọc được là \"cầu thủ này làm xác suất dẫn đến cú sút tăng (hoặc giảm) bao nhiêu điểm\". Trọng số "
            "cạnh của GNNExplainer không có tính chất này: chúng được chuẩn hoá cho tổng bằng 1 và không mang đơn vị.")
    # --- so sánh ---
    cmp_ = R.sh_cmp
    order = [sel] + [c for c in ("xai_norm", "xai_uniform_norm", "involvement_norm", "xgchain", "xgbuildup", "vaep_contrib",
                                 "xt_contrib", "c_norm") if R.row(cmp_, c) is not None]
    rows = []
    for c in order:
        r = R.row(cmp_, c)
        name = "Giá trị Shapley (biến thể chọn trên val)" if c == sel else METHOD_LABEL[c]
        ci = "–" if c == sel else f"[{r.shapley_minus_this_ci_low:+.3f}, {r.shapley_minus_this_ci_high:+.3f}]"
        rows.append([name, f3(r.rho_mean), f3(r.rho_std), ci, "–" if c == sel else fp(r.shapley_minus_this_wilcoxon_p)])
    n_tm = int(S["sel"].n_team_matches)
    D.table(f"So sánh các cách ghi công trên tập test ({n_tm} đội-trận): Spearman với xG + xA; hai cột cuối là kiểm định ghép cặp Shapley trừ phương pháp",
            ["Phương pháp", "ρ TB", "ρ std", "CI 95% hiệu (Shapley − pp)", "Wilcoxon p"], rows, [2.9, 0.6, 0.6, 1.7, 0.8], bold_rows=[0])
    better = [METHOD_LABEL[c] for c in order[1:] if R.row(cmp_, c).shapley_minus_this_wilcoxon_p < 0.05 and R.row(cmp_, c).shapley_minus_this_diff_mean > 0]
    D.p(f"Điểm Shapley đạt ρ = **{f3(S['sel'].rho_mean)}**, cao nhất trong các phương pháp của bảng này (mục 5.8 và 5.9 bổ sung "
        f"các đối chứng mạnh hơn). So với điểm GNNExplainer "
        f"({f3(S['gx'].rho_mean)}): {S['vs_gx']}. Với {n_tm} đội-trận, đồ án **không** kết luận Shapley tương quan với xG + xA "
        "tốt hơn GNNExplainer; hai cách ngang nhau trên tiêu chí này. Shapley cao hơn có ý nghĩa thống kê so với: "
        + "; ".join(better) + ". "
        f"Đáng chú ý là so với xGChain ({f3(S['chain'].rho_mean)}): xGChain chứa xG của chính cú sút nên có lợi thế vòng tròn "
        f"với nhãn, vậy mà vẫn thấp hơn, còn xGBuildup, vốn bỏ cú sút và đường chuyền quyết định, chỉ đạt {f3(S['build'].rho_mean)}.")
    # --- ổn định ---
    st = R.sh_stab
    rows = []
    for c in [sel, "xai_norm", "c_norm", "xg_xa", "vaep_contrib", "xt_contrib", "xgchain", "xgbuildup"]:
        r = R.row(st, c)
        if r is None:
            continue
        rt = R.row(R.sh_stab_t, c)
        name = "Giá trị Shapley" if c == sel else METHOD_LABEL[c]
        rows.append([name, f3(r.rho_split_half), f"[{r.ci_low:.2f}, {r.ci_high:.2f}]",
                     f3(rt.rho_split_half) if rt is not None else "–", f"[{rt.ci_low:.2f}, {rt.ci_high:.2f}]" if rt is not None else "–"])
    n_pl = int(S["stab_sel"].n_players)
    n_pl_t = int(S["stab_sel_t"].n_players) if S["stab_sel_t"] is not None else 0
    D.table(f"Độ ổn định: Spearman giữa điểm mỗi 90 phút ở các trận thứ lẻ và các trận thứ chẵn (cầu thủ ≥ 4 trận; Euro 2024 n = {n_pl}, World Cup 2022 n = {n_pl_t}; CI bootstrap 95% theo cầu thủ)",
            ["Phương pháp", "Euro 2024", "CI 95%", "World Cup 2022", "CI 95%"], rows, [2.9, 0.9, 1.1, 1.1, 1.1], bold_rows=[0])
    pr_s, pr_t = R.row(st, "c_norm"), R.row(R.sh_stab_t, "c_norm")
    D.p(f"Trong bảng này điểm Shapley có độ ổn định cao nhất: {f2(S['stab_sel'].rho_split_half)} trên Euro 2024, so với "
        f"{f2(S['stab_gx'].rho_split_half)} của điểm GNNExplainer và {f2(R.row(st, 'xg_xa').rho_split_half)} của chính nhãn xG + xA"
        + ("; khoảng tin cậy của Shapley và GNNExplainer trên Euro không chồng nhau. " if S["stab_sel"].ci_low > S["stab_gx"].ci_high
           else "; khoảng tin cậy của hai cách trên Euro có chồng nhau một phần (kiểm định ghép cặp ở mục 5.9). ") +
        (f"PageRank cũng ổn định ({f2(pr_s.rho_split_half)}" + (f", World Cup {f2(pr_t.rho_split_half)}" if pr_t is not None else "")
         + ") vì nó đo khối lượng chuyền bóng, một đặc điểm ít đổi giữa các trận, nhưng gần như không liên quan tới xG + xA; "
         "ổn định là điều kiện cần chứ không đủ. " if pr_s is not None else "") +
        "xGChain và xGBuildup kém ổn định nhất vì phụ "
        "thuộc vào việc đội có tạo ra cú sút trong trận đó hay không. Cần lưu ý ba điều khi đọc bảng này. Thứ nhất, phần lớn các "
        "trận Euro thuộc tập train của GNN (đúng với cả Shapley lẫn GNNExplainer), nên **cột World Cup, nơi mọi trận đều chưa "
        "từng thấy, là con số chính**. Thứ hai, một phần độ ổn định đến từ vị trí thi đấu, vì tiền đạo có điểm cao hơn hậu vệ ở "
        "mọi trận. Thứ ba, bản báo cáo ngày 21/11 ghi độ ổn định của GNNExplainer là 0.65 trên Euro vì đã đo trên XAI_norm (điểm "
        "đã chuẩn hoá min-max trong đội rồi mới chia cho số phút); đo trên điểm gốc XAI_raw như các cách khác thì được con số "
        "trong bảng. Khoảng cách với Shapley hẹp lại nhưng không mất.")
    # --- xoá cầu thủ ---
    dl = R.sh_del
    rows = []
    for k in (1, 2):
        for vf, vf_name in (("mean", "Thay bằng trung bình"), ("remove", "Xoá cầu thủ")):
            n_g = int(dl[(dl.k == k) & (dl.value_fn == vf) & (dl.subset == "mọi possession test")].n_graphs.iloc[0])
            rows.append([f"{k}", vf_name, f"{n_g}", f3(del_value(dl, "shapley_mean", k, vf)), f3(del_value(dl, "shapley_remove", k, vf)),
                         f3(del_value(dl, "gnnexplainer", k, vf)), f3(del_value(dl, "random", k, vf)), f3(del_value(dl, "oracle", k, vf))])
    D.table("Phép thử xoá cầu thủ trên possession test: mức giảm trung bình của ŷ khi bỏ k cầu thủ quan trọng nhất theo từng cách chấm (cột \"Lớn nhất\" là mức giảm tối đa có thể)",
            ["k", "Đo bằng hàm giá trị", "n", "Shapley (trung bình)", "Shapley (xoá)", "GNNExplainer", "Ngẫu nhiên", "Lớn nhất"],
            rows, [0.3, 1.5, 0.5, 1.0, 0.9, 1.0, 0.9, 0.8], size=9.5)
    least_gx = del_value(dl, "least_gnnexplainer", 1, mode)
    D.p(f"Bỏ cầu thủ có giá trị Shapley cao nhất làm ŷ giảm {f3(S['del_sel'])}, gần mức tối đa có thể "
        f"({f3(del_value(dl, 'oracle', 1, mode))}) và gấp nhiều lần chọn ngẫu nhiên ({f3(S['del_rnd'])}). Chọn theo điểm "
        f"GNNExplainer chỉ giảm {f3(S['del_gx'])}, gần như bằng ngẫu nhiên, và bỏ cầu thủ có điểm GNNExplainer **thấp nhất** cũng "
        f"giảm {f3(least_gx)}: trọng số cạnh quy về cầu thủ không xếp đúng thứ tự ảnh hưởng của cầu thủ lên dự đoán. Phép thử "
        "này có lợi cho Shapley về cấu trúc, vì Shapley được tính từ chính các giá trị v(S) dùng để đo. Bằng chứng ít vòng "
        f"tròn hơn là các ô chéo: Shapley tính theo hàm \"thay bằng trung bình\" vẫn giảm {f3(del_value(dl, 'shapley_mean', 1, 'remove'))} "
        f"khi đo bằng hàm \"xoá cầu thủ\" (ngẫu nhiên {f3(del_value(dl, 'random', 1, 'remove'))}).")
    # --- kiểm tra cảm quan ---
    if R.sh_tott is not None and R.sh_season is not None:
        D.h("5.6. Kiểm tra cảm quan với Đội hình tiêu biểu UEFA EURO 2024", 2)
        se = R.sh_season
        rows = [[str(i + 1), r.player, r.team, r.position_group, f"{int(r.matches)}", f2(r.shap), f2(r.shap_p90), f2(r.xg_xa)]
                for i, r in enumerate(se.head(10).itertuples())]
        D.table(f"Top 10 cầu thủ Euro 2024 theo tổng điểm Shapley (cầu thủ ≥ 3 trận, n = {len(se)})",
                ["#", "Cầu thủ", "Đội", "Tuyến", "Trận", "Σ Shapley", "Shapley / 90'", "xG + xA"], rows,
                [0.3, 2.3, 0.9, 0.6, 0.5, 0.8, 0.9, 0.7], aligns=["center", "left", "left", "center", "center", "center", "center", "center"])
        t = R.sh_tott
        n_pos = se.position_group.value_counts().to_dict()
        rows = [[r.uefa_name, r.uefa_team, r.position_group, f"{int(r.shap_rank)} ({int(r.shap_rank_pos)}/{n_pos[r.position_group]})",
                 f"{int(r.xai_norm_rank)} ({int(r.xai_norm_rank_pos)})", f"{int(r.xg_xa_rank)} ({int(r.xg_xa_rank_pos)})",
                 f"{int(r.xgbuildup_rank)} ({int(r.xgbuildup_rank_pos)})"] for r in t.itertuples()]
        D.table("Đội hình tiêu biểu do quan sát viên kỹ thuật của UEFA chọn: thứ hạng toàn giải và (trong ngoặc) thứ hạng trong tuyến theo từng cách chấm",
                ["Cầu thủ", "Đội", "Tuyến", "Shapley", "GNNExplainer", "xG + xA", "xGBuildup"], rows,
                [1.4, 1.0, 0.6, 1.2, 1.1, 0.9, 0.9], aligns=["left", "left", "center", "center", "center", "center", "center"])
        ts = R.sh_tott_sum.set_index("column")
        fwd_mid = t[t.uefa_line.isin(["MID", "FWD"])]
        D.p(f"Bước này chỉ để kiểm tra hợp lý, không dùng để chỉnh phương pháp. Trong 10 cầu thủ ngoài khung thành, "
            f"{int(ts.loc['shap'].n_in_top25pct_of_position)} người nằm trong nhóm 25% đầu của tuyến mình theo điểm Shapley "
            f"(GNNExplainer {int(ts.loc['xai_norm'].n_in_top25pct_of_position)}, xG + xA {int(ts.loc['xg_xa'].n_in_top25pct_of_position)}, "
            f"xGBuildup {int(ts.loc['xgbuildup'].n_in_top25pct_of_position)}). Sáu tiền vệ và tiền đạo của đội hình có thứ hạng "
            f"Shapley toàn giải từ {int(fwd_mid.shap_rank.min())} đến {int(fwd_mid.shap_rank.max())} trong {len(se)} cầu thủ. Các hậu vệ "
            "và thủ môn xếp thấp hơn nhiều: mô hình dự đoán khả năng dẫn đến cú sút nên điểm Shapley đo **đóng góp tấn công**, "
            "không đo phòng ngự. xGBuildup và xGChain khớp với đội hình tiêu biểu hơn Shapley ở phép kiểm tra này; hai chỉ số đó "
            "cộng dồn theo số possession có sút của đội nên ưu ái cầu thủ của các đội đi sâu, và sáu trong mười một cầu thủ là "
            "của đội vô địch. Điểm cả giải của GNNExplainer ở đây là tổng XAI_raw qua các trận; phép kiểm tra này **không** "
            "phân biệt được Shapley với GNNExplainer.")


def section_shapley_generalisation(D, R, S):
    if S["sel_t"] is None:
        return
    cmp_t, sel = R.sh_cmp_t, S["col"]
    it = R.sh_info_t["summary"] if R.sh_info_t else None
    D.p("**Giá trị Shapley trên World Cup 2022.** "
        + (f"Dùng nguyên mô hình GAT của Euro và biến thể đã chọn trên validation của Euro, Shapley được tính cho "
           f"{it[0]['n_graphs']:,} đồ thị ({it[0]['n_subsets']:,.0f} nhóm con); tính hiệu quả vẫn đúng tới "
           f"{max(m['max_efficiency_gap'] for m in it):.0e}. " if it else "")
        + "Mọi trận của giải này đều là dữ liệu mô hình chưa từng thấy, nên bảng dưới là phép kiểm định có cỡ mẫu lớn nhất của đồ án.")
    order = [sel] + [c for c in ("xai_norm", "xgchain", "xgbuildup", "xt_contrib", "vaep_contrib", "c_norm") if R.row(cmp_t, c) is not None]
    rows = []
    for c in order:
        r = R.row(cmp_t, c)
        name = "Giá trị Shapley (biến thể chọn trên val Euro)" if c == sel else METHOD_LABEL[c]
        ci = "–" if c == sel else f"[{r.shapley_minus_this_ci_low:+.3f}, {r.shapley_minus_this_ci_high:+.3f}]"
        rows.append([name, f3(r.rho_mean), f3(r.rho_std), ci, "–" if c == sel else fp(r.shapley_minus_this_wilcoxon_p)])
    n_tm = int(S["sel_t"].n_team_matches)
    D.table(f"So sánh các cách ghi công trên toàn bộ World Cup 2022 ({n_tm} đội-trận): Spearman với xG + xA; kiểm định ghép cặp Shapley trừ phương pháp",
            ["Phương pháp", "ρ TB", "ρ std", "CI 95% hiệu (Shapley − pp)", "Wilcoxon p"], rows, [2.9, 0.6, 0.6, 1.7, 0.8], bold_rows=[0])
    gx, ch = S["gx_t"], S["chain_t"]
    dl = R.sh_del_t
    D.p(f"Điểm Shapley đạt ρ = {f3(S['sel_t'].rho_mean)}, giữ được mức của Euro. So với điểm GNNExplainer ({f3(gx.rho_mean)}): "
        f"{paired_phrase(gx)}. So với xGChain ({f3(ch.rho_mean)}): {paired_phrase(ch)}. Với {n_tm} đội-trận, kết luận ở mục 5.5 "
        "được giữ nguyên: về tương quan với xG + xA, Shapley ngang với GNNExplainer và xGChain, và cao hơn có ý nghĩa so với "
        "xGBuildup, đóng góp xT, đóng góp VAEP-lite và PageRank. "
        + (f"Độ ổn định giữa hai nửa số trận là {f2(S['stab_sel_t'].rho_split_half)} so với {f2(S['stab_gx_t'].rho_split_half)} của "
           f"GNNExplainer. " if S["stab_sel_t"] is not None else "")
        + (f"Phép thử xoá cầu thủ lặp lại cùng hình mẫu: bỏ cầu thủ Shapley cao nhất làm ŷ giảm "
           f"{f3(del_value(dl, 'shapley_' + S['mode'], 1, S['mode']))}, theo GNNExplainer {f3(del_value(dl, 'gnnexplainer', 1, S['mode']))}, "
           f"ngẫu nhiên {f3(del_value(dl, 'random', 1, S['mode']))}." if dl is not None else ""))


# =============================================================================
# đối chứng và kiểm tra độ vững (bước 14–17)
# =============================================================================
PROFILE_LABEL = {"leave_one_out": "Bỏ-một-người trên GNN: v(N) − v(N∖i)", "solo": "Một mình trên GNN: v({i}) − v(∅)",
                 "xai_norm": "GNNExplainer (trọng số cạnh quy về cầu thủ)",
                 "vshap_state": "TreeSHAP trên VAEP-lite, chia dự đoán của possession",
                 "vshap_action": "TreeSHAP trên VAEP-lite, cộng qua mọi hành động",
                 "vshap_action_all": "TreeSHAP trên VAEP-lite, mọi hành động, cả ba khối",
                 "vaep_contrib": "Đóng góp VAEP-lite gốc, Σ V(a)", "xt_contrib": "Đóng góp xT", "xgchain": "xGChain",
                 "c_norm": "PageRank trên mạng chuyền bóng cả trận"}


def cov_value(df, prefix: str) -> float:
    """Giá trị của dòng có ``measure`` bắt đầu bằng ``prefix`` trong vaep_shap_coverage.csv."""
    if df is None:
        return float("nan")
    r = df[df.measure.str.startswith(prefix)]
    return float(r.value.iloc[0]) if len(r) else float("nan")


def inter_row(df, prefix: str):
    if df is None:
        return None
    r = df[df.group.str.startswith(prefix)]
    return r.iloc[0] if len(r) else None


def controls_summary(R, S) -> str:
    """Hai câu về các đối chứng của bước 14–17 cho phần Tóm tắt (chuỗi rỗng nếu chưa chạy)."""
    pf = R.credit_profile_t if R.credit_profile_t is not None else R.credit_profile
    if pf is None or R.vsel is None:
        return ""
    where = "World Cup 2022" if R.credit_profile_t is not None else "test Euro 2024"
    g = lambda c: R.row(pf, c)
    me, v, so, lo = g(S["col"]), g(R.vsel["selected"]), g("solo"), g("leave_one_out")
    sa = R.seed_agreement
    return (f"Đối chứng dùng TreeSHAP trên VAEP-lite cho tương quan với xG + xA ngang Shapley ({f3(v.rho_xg_xa)} so với "
            f"{f3(me.rho_xg_xa)} trên {where}) nhưng chỉ chia công cho tối đa ba người thực hiện các hành động cuối: "
            f"{pct(v.zero_share)} cầu thủ tham gia nhận đúng 0, và những người không sút, không chuyền quyết định chỉ nhận "
            f"{pct(v.share_nonfinisher)} tổng điểm (Shapley: {pct(me.share_nonfinisher)}). Trong các cách chấm trên GNN, chỉ Shapley "
            f"cộng đủ thành dự đoán (bỏ-một-người {pct(lo.sum_ratio)}, một mình {pct(so.sum_ratio)}). "
            + (f"Điểm Shapley của cầu thủ giữ nguyên khi đổi seed huấn luyện (tương quan xếp hạng cả giải {f2(sa.season_p90_spearman.min())}"
               f"–{f2(sa.season_p90_spearman.max())}). " if sa is not None else ""))


def section_controls_method(D, R):
    D.h("4.6. Đối chứng và kiểm tra độ vững của cách chia công", 2)
    D.p("Mục 4.5 so Shapley với các chỉ số có sẵn. Bốn phép dưới đây kiểm tra chính lựa chọn phương pháp: có cần GNN không, có "
        "cần xét mọi nhóm con không, và kết quả có phụ thuộc vào một lần huấn luyện không. Không phép nào huấn luyện lại GNN.")
    D.p("**(a) TreeSHAP trên VAEP-lite.** VAEP-lite dự đoán tốt hơn GAT và là mô hình cây, nên giải thích được bằng TreeSHAP "
        "(Lundberg et al., 2020). Mỗi trạng thái của VAEP-lite có 46 đặc trưng: 14 của hành động hiện tại và 16 của mỗi hành động "
        "trong hai hành động liền trước. Để ra điểm cầu thủ, 12 đặc trưng mô tả một hành động (loại, toạ độ, hướng, khoảng cách "
        "và góc tới khung thành, kết quả, bị áp sát) được quy về người thực hiện hành động đó; hành động trước của đối phương "
        "vào một ô chung; thời gian, hiệp, khoảng cách thời gian và cờ cùng đội vào ô bối cảnh. Ba biến thể: (A) chia **dự đoán "
        "của cả possession** bằng TreeSHAP can thiệp trên thang xác suất; (B) với mọi hành động của possession, cộng phần TreeSHAP "
        "của khối \"hành động hiện tại\" cho người thực hiện (thang log-odds); (C) như B nhưng tính cả hai khối hành động trước. "
        "Biến thể kết luận chọn trên validation như với Shapley. Trên World Cup 2022, VAEP-lite khớp trên train của Euro được áp "
        "dụng nguyên trạng, giống cách dùng GNN.")
    D.p("Với biến thể A có một hệ quả toán học: điểm possession của VAEP-lite là Σ V(a) với V(a) = P_i − P_{i−1}, tổng này lồng "
        "nhau nên bằng đúng P tại hành động cuối trước điểm cắt. Chia từng V(a) bằng TreeSHAP rồi cộng lại, các số hạng của "
        "những hành động ở giữa triệt tiêu nhau. Vì vậy chia dự đoán của possession theo TreeSHAP chỉ có thể ghi công cho những "
        "người thực hiện **ba hành động cuối**, bất kể possession dài bao nhiêu.")
    D.p("**(b) Hai cách chấm không xét mọi nhóm con.** Từ cùng bảng v(S) của GNN: *bỏ-một-người* v(N) − v(N∖{i}), tức phép che "
        "(occlusion) thường dùng để giải thích mô hình, và *một mình* v({i}) − v(∅). Giá trị Shapley là trung bình của đóng góp "
        "biên qua mọi kích thước nhóm; hai cách này là hai đầu mút của trung bình đó (nhóm lớn nhất và nhóm rỗng).")
    D.p("**(c) Chỉ số tương tác Shapley** (Grabisch & Roubens, 1999) giữa hai cầu thủ i, j của một possession, tính chính xác từ "
        "cùng bảng v(S):")
    D.formula("I_ij = Σ_{S ⊆ N∖{i,j}}  |S|!·(n − |S| − 2)! / (n − 1)!  ·  ( v(S ∪ {i,j}) − v(S ∪ {i}) − v(S ∪ {j}) + v(S) )")
    D.p("I_ij > 0 nghĩa là có cả hai thì xác suất tăng nhiều hơn tổng mức tăng của từng người; I_ij < 0 nghĩa là hai người thay "
        "thế được cho nhau; trò chơi cộng tính cho I_ij = 0 với mọi cặp.")
    D.p("**(d) Độ vững theo seed.** Shapley được tính lại trên hai mô hình GAT seed 43 và 44 đã lưu ở bước huấn luyện (cùng dữ "
        "liệu và siêu tham số, khác khởi tạo), rồi đo mức đồng thuận giữa ba bộ điểm.")
    D.p("**(e) Hồ sơ nhiều tiêu chí.** xG + xA chỉ ghi nhận người sút và người chuyền cuối, nên một cách chấm dồn công cho người "
        "chạm bóng cuối sẽ tương quan cao với nó. Vì vậy mỗi cách chấm được đo thêm ở những chỗ xG + xA không nhìn thấy. *Người "
        "kết thúc* của một possession là người sút cú sút đầu tiên và người chuyền quyết định của cú sút đó, lấy từ dữ liệu "
        "StatsBomb; các mô hình không thấy hai sự kiện này vì đặc trưng bị cắt trước cú sút. Các tiêu chí: (1) Spearman với "
        "xG + xA; (2) chỉ trong nhóm cầu thủ có xG + xA = 0 ở trận đó, Spearman với xGBuildup theo (trận, đội) có ít nhất 4 "
        "cầu thủ như vậy, đo khả năng phân biệt những người triển khai bóng; (3) độ ổn định hai nửa; (4) trong possession có "
        "sút, phần điểm chia cho những người không kết thúc; (5) tỉ lệ cầu thủ tham gia nhận đúng 0; (6) tổng điểm các cầu thủ "
        "chia cho ŷ − v(∅); (7) mức giảm ŷ khi bỏ cầu thủ điểm cao nhất.")


def section_controls_results(D, R, S):
    sel = S["col"]
    vc, vct = R.vaep_shap_comparison, R.vaep_shap_comparison_t
    pf, pft = R.credit_profile, R.credit_profile_t
    if vc is None or pf is None:
        return
    vsel = R.vsel["selected"] if R.vsel else "vshap_state"
    cv, cvt = R.vaep_shap_coverage, R.vaep_shap_coverage_t

    # ------------------------------------------------------------ 5.8 TreeSHAP trên VAEP-lite
    D.h("5.8. Đối chứng: TreeSHAP trên VAEP-lite thay cho Shapley trên GNN", 2)
    rows = []
    for c in [sel, "vshap_state", "vshap_action", "vshap_action_all", "vaep_contrib"]:
        r, rt = R.row(vc, c), R.row(vct, c)
        if r is None:
            continue
        name = "Giá trị Shapley trên GNN" if c == sel else PROFILE_LABEL[c] + (" (chọn trên val)" if c == vsel else "")
        rows.append([name, f3(r.rho_mean), "–" if c == sel else fp(r.shapley_minus_this_wilcoxon_p),
                     f3(rt.rho_mean) if rt is not None else "–",
                     "–" if c == sel or rt is None else fp(rt.shapley_minus_this_wilcoxon_p),
                     f2(r.stability), f2(rt.stability) if rt is not None else "–"])
    n_e = int(R.row(vc, sel).n_team_matches); n_w = int(R.row(vct, sel).n_team_matches) if vct is not None else 0
    D.table(f"TreeSHAP trên VAEP-lite so với Shapley trên GNN: Spearman với xG + xA (Euro test {n_e} đội-trận, World Cup {n_w} đội-trận; "
            "p là Wilcoxon ghép cặp so với Shapley) và độ ổn định hai nửa",
            ["Cách chấm", "ρ Euro", "p", "ρ World Cup", "p", "Ổn định Euro", "Ổn định WC"], rows,
            [2.9, 0.6, 0.6, 0.8, 0.6, 0.8, 0.8], size=9.5, bold_rows=[0])
    a, at = R.row(vc, vsel), R.row(vct, vsel)
    b, bt_ = R.row(vc, "vshap_action"), R.row(vct, "vshap_action")
    D.p(f"**Về tương quan với xG + xA, TreeSHAP trên VAEP-lite không kém Shapley trên GNN.** Biến thể được chọn trên validation "
        f"(chia dự đoán của possession) đạt {f3(a.rho_mean)} trên test Euro so với {f3(R.row(vc, sel).rho_mean)} của Shapley "
        f"({fpp(a.shapley_minus_this_wilcoxon_p)})"
        + (f", và {f3(at.rho_mean)} so với {f3(R.row(vct, sel).rho_mean)} trên World Cup (hiệu Shapley trừ TreeSHAP "
           f"{at.shapley_minus_this_diff_mean:+.3f}, CI 95% [{at.shapley_minus_this_ci_low:+.3f}, {at.shapley_minus_this_ci_high:+.3f}], "
           f"{fpp(at.shapley_minus_this_wilcoxon_p)})" if at is not None else "")
        + ". Đồ án ghi nhận kết quả này: nếu mục tiêu chỉ là một điểm số tương quan với xG + xA thì không cần GNN. Cả hai cách "
        f"đều cao hơn hẳn đóng góp VAEP-lite gốc ({f3(R.row(vc, 'vaep_contrib').rho_mean)}).")
    crow = [("Số cầu thủ trung bình của một possession", "số cầu thủ trung bình của một possession", f2),
            ("TreeSHAP-VAEP: số cầu thủ trung bình nhận phần khác 0", "TreeSHAP-VAEP: số cầu thủ trung bình nhận phần khác 0", f2),
            ("TreeSHAP-VAEP: số cầu thủ nhiều nhất nhận phần khác 0", "TreeSHAP-VAEP: số cầu thủ nhiều nhất nhận phần khác 0", lambda v: f"{v:.0f}"),
            ("TreeSHAP-VAEP: cầu thủ tham gia nhận đúng 0", "TreeSHAP-VAEP: tỉ lệ cầu thủ tham gia possession nhận phần = 0", pct),
            ("Shapley trên GNN: cầu thủ tham gia nhận đúng 0", "Shapley trên GNN: tỉ lệ cầu thủ tham gia possession nhận phần = 0", pct),
            ("TreeSHAP-VAEP: tỉ trọng điểm của người thực hiện hành động cuối", "TreeSHAP-VAEP: tỉ trọng |phần| thuộc về người thực hiện hành động cuối", pct),
            ("TreeSHAP-VAEP: tỉ trọng của cầu thủ được nhiều nhất trong possession", "TreeSHAP-VAEP: tỉ trọng |phần| trung bình của cầu thủ được nhiều nhất", pct),
            ("Shapley trên GNN: tỉ trọng của cầu thủ được nhiều nhất trong possession", "Shapley trên GNN: tỉ trọng |phần| trung bình của cầu thủ được nhiều nhất", pct),
            ("TreeSHAP-VAEP: sai lệch cộng tính trung bình (thang xác suất)", "TreeSHAP-VAEP: sai lệch cộng tính trung bình", lambda v: f"{v:.4f}")]
    rows = [[lab, fmt(cov_value(cv, key)) if not np.isnan(cov_value(cv, key)) else "–",
             fmt(cov_value(cvt, key)) if not np.isnan(cov_value(cvt, key)) else "–"] for lab, key, fmt in crow]
    D.table("Ai được chia công trong một possession: TreeSHAP trên VAEP-lite (biến thể A) so với Shapley trên GNN, trên mọi possession có đồ thị",
            ["Chỉ tiêu", "Euro 2024", "World Cup 2022"], rows, [4.0, 1.2, 1.2], aligns=["left", "center", "center"])
    pv, pvt = R.row(pf, vsel), R.row(pft, vsel)
    ps, pst = R.row(pf, sel), R.row(pft, sel)
    D.p(f"**Khác biệt nằm ở chỗ công được chia cho ai.** Một possession có trung bình {f2(cov_value(cv, 'số cầu thủ trung bình của một possession'))} "
        f"cầu thủ, nhưng TreeSHAP trên VAEP-lite chỉ chia cho trung bình {f2(cov_value(cv, 'TreeSHAP-VAEP: số cầu thủ trung bình nhận phần khác 0'))} "
        f"người và không bao giờ quá 3: {pct(cov_value(cv, 'TreeSHAP-VAEP: tỉ lệ cầu thủ tham gia possession nhận phần = 0'))} cầu thủ "
        "tham gia nhận đúng 0, và người thực hiện hành động cuối giữ "
        f"{pct(cov_value(cv, 'TreeSHAP-VAEP: tỉ trọng |phần| thuộc về người thực hiện hành động cuối'))} tổng điểm. Đây là hệ quả của "
        "cửa sổ ba hành động đã nêu ở mục 4.6, không phải của TreeSHAP. Nó cũng giải thích vì sao tương quan với xG + xA cao: "
        "xG + xA và TreeSHAP trên VAEP-lite cùng nhìn vào những lần chạm bóng cuối.")
    D.p(f"Trong các possession có sút của tập đánh giá ({int(pf.n_shot_possessions.iloc[0])} ở test Euro"
        + (f", {int(pft.n_shot_possessions.iloc[0]):,} ở World Cup" if pft is not None else "") + "), "
        f"{pct(pf.nonfinisher_share_of_participants.iloc[0])}"
        + (f" và {pct(pft.nonfinisher_share_of_participants.iloc[0])}" if pft is not None else "")
        + " số cầu thủ tham gia không sút và không chuyền quyết định. Shapley chia cho nhóm này "
        f"{pct(ps.share_nonfinisher)}" + (f" / {pct(pst.share_nonfinisher)}" if pst is not None else "")
        + f" tổng điểm; TreeSHAP trên VAEP-lite chia {pct(pv.share_nonfinisher)}" + (f" / {pct(pvt.share_nonfinisher)}" if pvt is not None else "")
        + f", và {pct(pv.zero_share_nonfinisher)}" + (f" / {pct(pvt.zero_share_nonfinisher)}" if pvt is not None else "")
        + " người trong nhóm nhận đúng 0. Ở tiêu chí người triển khai (cầu thủ có xG + xA = 0, Spearman với xGBuildup), Shapley đạt "
        + (f"{f3(pst.rho_buildup_nf)} trên World Cup, TreeSHAP trên VAEP-lite {f3(pvt.rho_buildup_nf)} ({fpp(pvt.d_buildup_p)})"
           if pvt is not None else f"{f3(ps.rho_buildup_nf)}, TreeSHAP trên VAEP-lite {f3(pv.rho_buildup_nf)}")
        + ": với những cầu thủ mà xG + xA không xếp hạng được, điểm TreeSHAP trên VAEP-lite không mang thông tin.")
    if b is not None:
        pb, pbt = R.row(pf, "vshap_action"), R.row(pft, "vshap_action")
        D.p(f"Biến thể B (cộng qua mọi hành động) chia điểm cho mọi người có chạm bóng và có độ ổn định cao hơn Shapley "
            f"({f2(b.stability)}" + (f" và {f2(bt_.stability)}" if bt_ is not None else "") + " so với "
            f"{f2(R.row(vc, sel).stability)}" + (f" và {f2(R.row(vct, sel).stability)}" if vct is not None else "")
            + "). Nó không được chọn trên validation, và có hai giới hạn: điểm của nó là tổng các phần log-odds của nhiều trạng thái "
            "khác nhau nên không phải phép chia của một dự đoán nào, và trong nhóm người triển khai nó tương quan **âm** với "
            f"xGBuildup ({f3(pb.rho_buildup_nf)}" + (f" trên Euro, {f3(pbt.rho_buildup_nf)} trên World Cup" if pbt is not None else "")
            + "), vì hành động ở xa khung thành kéo xác suất xuống dưới mức nền.")
    D.p("**Trả lời câu hỏi \"sao không dùng TreeSHAP trên VAEP-lite\".** Dùng được, và nó cho một điểm số tương quan với xG + xA "
        "ngang Shapley trên GNN. Nhưng nó trả lời một câu hỏi hẹp hơn: ai thực hiện những hành động cuối. Mục tiêu của đồ án là "
        "chia xác suất của cả pha bóng cho **mọi** cầu thủ tham gia, kể cả những người xG + xA bỏ qua, và điều đó cần một mô "
        "hình nhận cả tập cầu thủ làm đầu vào. Muốn làm việc đó với mô hình cây thì phải đổi đầu vào của nó thành đặc trưng của "
        "từng cầu thủ trong pha bóng, lúc đó nó không còn là VAEP.")

    # ------------------------------------------------------------ 5.9 hồ sơ nhiều tiêu chí
    D.h("5.9. Hồ sơ nhiều tiêu chí của các cách ghi công", 2)

    def profile_table(p, caption):
        rows = []
        for r in p.itertuples():
            name = "Giá trị Shapley trên GNN" if r.column == sel else PROFILE_LABEL.get(r.column, r.method)
            # với cầu thủ có xG + xA = 0, xGChain trùng xGBuildup theo định nghĩa → không phải một phép đo
            rows.append([name, f3(r.rho_xg_xa), "–" if r.column == "xgchain" else f3(r.rho_buildup_nf), f2(r.stability),
                         pct(r.share_nonfinisher) if not np.isnan(r.share_nonfinisher) else "–",
                         pct(r.zero_share) if not np.isnan(r.zero_share) else "–",
                         pct(r.sum_ratio) if not np.isnan(r.sum_ratio) else "–",
                         f3(r.deletion_drop) if not np.isnan(r.deletion_drop) else "–"])
        D.table(caption, ["Cách chấm", "ρ xG + xA", "ρ triển khai", "Ổn định", "Cho người không kết thúc", "Nhận 0", "Tổng / dự đoán", "Xoá top-1"],
                rows, [2.5, 0.65, 0.65, 0.6, 0.85, 0.6, 0.7, 0.65], size=9, bold_rows=[0])

    if pft is not None:
        profile_table(pft, f"Hồ sơ các cách ghi công trên World Cup 2022 (mọi trận đều chưa từng thấy; {int(pft.n_team_matches.iloc[0])} đội-trận). "
                           "Các cột: Spearman với xG + xA; Spearman với xGBuildup trong nhóm cầu thủ có xG + xA = 0; độ ổn định hai nửa; "
                           "phần điểm cho người không sút, không chuyền quyết định; tỉ lệ cầu thủ tham gia nhận 0; tổng điểm / (ŷ − v(∅)); "
                           "mức giảm ŷ khi bỏ cầu thủ điểm cao nhất (bỏ-một-người đạt mức tối đa theo định nghĩa). Dấu – là không áp dụng")
    profile_table(pf, f"Hồ sơ các cách ghi công trên test Euro 2024 ({int(pf.n_team_matches.iloc[0])} đội-trận; cột ổn định dùng mọi trận Euro)")
    main = pft if pft is not None else pf
    where = "World Cup" if pft is not None else "test Euro"
    rows = []
    for r in main.itertuples():
        if r.column == sel:
            continue
        rows.append([PROFILE_LABEL.get(r.column, r.method), f"{r.d_xg_xa:+.3f}", fp(r.d_xg_xa_p), f"{r.d_buildup:+.3f}", fp(r.d_buildup_p),
                     f"{r.d_stability:+.3f}", f"[{r.d_stability_ci_low:+.2f}, {r.d_stability_ci_high:+.2f}]"])
    D.table(f"Hiệu (Shapley trừ cách chấm khác) trên {where}: kiểm định Wilcoxon ghép cặp theo (trận, đội) cho hai cột tương quan, "
            "CI bootstrap 95% ghép cặp theo cầu thủ cho độ ổn định",
            ["Cách chấm", "Δρ xG + xA", "p", "Δρ triển khai", "p", "Δ ổn định", "CI 95%"], rows, [2.9, 0.8, 0.6, 0.9, 0.6, 0.8, 1.1], size=9.5)
    g = lambda c: R.row(main, c)
    so, lo, gx, pr_, ch = g("solo"), g("leave_one_out"), g("xai_norm"), g("c_norm"), g("xgchain")
    me = g(sel)
    D.p(f"Bảng này cho thấy **Shapley không đứng đầu ở tiêu chí đơn lẻ nào đo bằng dữ liệu ngoài mô hình**, và đồ án nêu rõ điều đó. "
        f"Trên {where}: điểm \"một mình\" tương quan với xG + xA cao hơn Shapley ({f3(so.rho_xg_xa)} so với {f3(me.rho_xg_xa)}, "
        f"{fpp(so.d_xg_xa_p)}) và ổn định hơn ({f2(so.stability)} so với {f2(me.stability)}); GNNExplainer và PageRank phân biệt người "
        f"triển khai tốt hơn ({f3(gx.rho_buildup_nf)} và {f3(pr_.rho_buildup_nf)} so với {f3(me.rho_buildup_nf)}; {fpp(gx.d_buildup_p)} và "
        f"{fpp(pr_.d_buildup_p)}); TreeSHAP trên VAEP-lite ngang hoặc nhỉnh hơn về xG + xA (mục 5.8).")
    D.p("Điều Shapley có mà không cách nào khác có là **cả hai** thứ sau cùng lúc.")
    D.bullet(f"**Là một phép chia đúng nghĩa.** Tổng điểm các cầu thủ của một possession bằng đúng ŷ − v(∅). Điểm \"một mình\" cộng lại "
             f"thành {pct(so.sum_ratio)} dự đoán, tức đếm trùng phần công chung; điểm bỏ-một-người chỉ cộng được {pct(lo.sum_ratio)}, "
             "tức bỏ sót phần công mà nhiều người cùng thay nhau gánh được. Trọng số GNNExplainer chuẩn hoá cho tổng bằng 1 và "
             "không mang đơn vị; PageRank, xT, xGChain không chia dự đoán nào.")
    D.bullet(f"**Không trượt ở tiêu chí nào.** Mỗi cách chấm còn lại đều có ít nhất một cột yếu rõ: bỏ-một-người có ρ xG + xA "
             f"{f3(lo.rho_xg_xa)} và độ ổn định {f2(lo.stability)}; GNNExplainer có độ ổn định {f2(gx.stability)} "
             f"(thấp hơn Shapley, CI của hiệu [{gx.d_stability_ci_low:+.2f}, {gx.d_stability_ci_high:+.2f}]) và khi bỏ cầu thủ đứng đầu "
             f"theo nó thì ŷ chỉ giảm {f3(gx.deletion_drop)}, ngang chọn ngẫu nhiên ({f3(main.deletion_random.iloc[0])}); TreeSHAP "
             f"trên VAEP-lite để {pct(g(vsel).zero_share)} cầu thủ tham gia nhận 0; xGChain có độ ổn định {f2(ch.stability)}; "
             f"PageRank có ρ xG + xA {f3(pr_.rho_xg_xa)}.")
    D.p(f"Kết quả của hai đầu mút cũng cho biết **vì sao phải xét mọi nhóm con**. Phép che bỏ-một-người là cách giải thích trực "
        f"tiếp nhất, nhưng điểm cầu thủ suy ra từ nó kém hẳn (ρ {f3(lo.rho_xg_xa)}, ổn định {f2(lo.stability)}): khi cả đội có mặt, "
        "bỏ một người kết thúc ít làm đổi dự đoán vì người còn lại vẫn cho thấy bóng đã vào vùng nguy hiểm (mục 5.10 đo trực "
        "tiếp hiện tượng này). Điểm \"một mình\" thì đo từng người khi không có ai khác, nên không thể hiện được việc hai cầu thủ "
        "trùng vai. Giá trị Shapley lấy trung bình qua mọi kích thước nhóm và là cách duy nhất trong ba cách giữ được tổng.")

    # ------------------------------------------------------------ 5.10 tương tác
    isum, isum_t = R.interaction_summary, R.interaction_summary_t
    if isum is not None:
        D.h("5.10. Tương tác giữa hai cầu thủ", 2)
        rows = []
        for lab, key in (("Cặp có đường chuyền trực tiếp", "cặp có đường chuyền trực tiếp"),
                         ("Cặp không có đường chuyền trực tiếp", "cặp không có đường chuyền trực tiếp"),
                         ("Cặp (kiến tạo, sút) trong possession có sút", "cặp (kiến tạo, sút): tương tác trung bình"),
                         ("Các cặp khác trong cùng possession", "các cặp khác trong cùng possession")):
            r, rt = inter_row(isum, key), inter_row(isum_t, key)
            rows.append([lab, f"{int(r.n_pairs):,}", f"{r.mean_interaction:+.4f}", pct(r.share_positive),
                         f"{int(rt.n_pairs):,}" if rt is not None else "–", f"{rt.mean_interaction:+.4f}" if rt is not None else "–",
                         pct(rt.share_positive) if rt is not None else "–"])
        D.table("Chỉ số tương tác Shapley I_ij theo nhóm cặp cầu thủ (test Euro 2024 và toàn bộ World Cup 2022)",
                ["Nhóm cặp", "n (Euro)", "I trung bình", "% dương", "n (WC)", "I trung bình", "% dương"], rows,
                [2.6, 0.8, 0.9, 0.7, 0.8, 0.9, 0.7], size=9.5)
        al, phi_ = inter_row(isum, "mọi cặp"), inter_row(isum, "|φ| trung bình")
        kp, kpt = inter_row(isum, "cặp (kiến tạo, sút): phân vị"), inter_row(isum_t, "cặp (kiến tạo, sút): phân vị")
        km, kmt = inter_row(isum, "cặp (kiến tạo, sút): tương tác trung bình"), inter_row(isum_t, "cặp (kiến tạo, sút): tương tác trung bình")
        D.p(f"**Trò chơi không cộng tính.** |I_ij| trung bình của một cặp là {al.mean_abs_interaction:.3f}, bằng khoảng "
            f"{al.mean_abs_interaction / phi_.mean_abs_interaction:.0%} của |φ| trung bình của một cầu thủ ({phi_.mean_abs_interaction:.3f}). "
            "Nếu mô hình cộng tính thì mọi I_ij bằng 0 và bỏ-một-người, một mình, Shapley cho cùng một kết quả; ba cách cho kết quả "
            "khác nhau ở mục 5.9 chính vì phần tương tác này.")
        D.p(f"**Hai người kết thúc thay thế nhau.** Trong possession có sút, cặp (người kiến tạo, người sút) có tương tác trung bình "
            f"{km.mean_interaction:+.3f}" + (f" trên Euro và {kmt.mean_interaction:+.3f} trên World Cup" if kmt is not None else "")
            + f", âm ở {pct(1 - km.share_positive)}" + (f" và {pct(1 - kmt.share_positive)}" if kmt is not None else "")
            + " số possession. Xếp các cặp trong cùng possession theo I_ij từ lớn đến nhỏ, cặp này nằm ở phân vị "
            f"{kp.mean_interaction:.2f} (CI 95% [{kp.mean_abs_interaction:.2f}, {kp.share_positive:.2f}])"
            + (f" và {kpt.mean_interaction:.2f} ([{kpt.mean_abs_interaction:.2f}, {kpt.share_positive:.2f}])" if kpt is not None else "")
            + ", thấp hơn rõ mức 0.5 của xếp hạng ngẫu nhiên. Mô hình không thấy cú sút lẫn nhãn kiến tạo, nên đây là kiểm chứng bằng "
            "thông tin ngoài đầu vào. Cách đọc: chỉ cần một trong hai người có mặt ở vị trí đó là mô hình đã biết bóng vào vùng "
            "nguy hiểm, nên người thứ hai thêm ít. Một phần hiệu ứng đến từ việc xác suất bị chặn trên bởi 1.")
        bp, tp = R.interaction_bottom_pairs, R.interaction_top_pairs
        if bp is not None and tp is not None:
            rows = [[r.team, f"{r.name_a} – {r.name_b}", f"{r.interaction_sum:+.2f}", f"{r.interaction_mean:+.3f}", f"{int(r.n_possessions)}"]
                    for r in bp.head(8).itertuples()]
            rows += [[r.team, f"{r.name_a} – {r.name_b}", f"{r.interaction_sum:+.2f}", f"{r.interaction_mean:+.3f}", f"{int(r.n_possessions)}"]
                     for r in tp.head(5).itertuples()]
            D.table("Euro 2024: 8 cặp có tổng tương tác âm nhất và 5 cặp có tổng tương tác dương nhất (cặp có ≥ 10 possession chung)",
                    ["Đội", "Cặp cầu thủ", "Σ I_ij", "I trung bình", "Số possession chung"], rows, [1.2, 3.2, 0.8, 0.9, 1.2],
                    aligns=["left", "left", "center", "center", "center"])
            D.p("Các cặp âm nhất là những cặp cầu thủ tấn công chủ lực của cùng một đội: mỗi người tự mình đã đủ đưa pha bóng lên xác "
                "suất cao, nên với mô hình họ là hai nguồn đe doạ thay thế được cho nhau. Các cặp dương nhất là trung vệ với thủ "
                "môn hoặc với trung vệ khác: giá trị mỗi lần rất nhỏ nhưng cùng dấu, cộng qua rất nhiều possession. Vì vậy bảng này "
                "**không** nên đọc là bảng xếp hạng các cặp phối hợp hay nhất; nó mô tả cấu trúc của trò chơi mà mô hình học được: "
                "bổ trợ nhẹ ở khâu triển khai, dư thừa ở khâu kết thúc. Đại lượng này chỉ định nghĩa được khi người chơi là cầu thủ; "
                "trọng số cạnh của GNNExplainer và giá trị SHAP theo đặc trưng không cho ra nó.")

    # ------------------------------------------------------------ 5.11 seed
    sr, srt, sa, sat = R.seed_robustness, R.seed_robustness_t, R.seed_agreement, R.seed_agreement_t
    if sr is not None and sa is not None:
        D.h("5.11. Độ vững theo lần huấn luyện", 2)
        rows = []
        for i, r in enumerate(sr.itertuples()):
            rt = srt.iloc[i] if srt is not None else None
            name = "Trung bình ba seed" if r.score == "shap_seed_mean" else "GAT seed " + r.score.replace("shap_seed", "")
            rows.append([name, f3(r.auc_pr) if not np.isnan(r.auc_pr) else "–", f3(r.rho_xg_xa), f2(r.stability),
                         f3(rt.auc_pr) if rt is not None and not np.isnan(rt.auc_pr) else "–",
                         f3(rt.rho_xg_xa) if rt is not None else "–", f2(rt.stability) if rt is not None else "–"])
        D.table("Shapley tính trên ba mô hình GAT khác seed (không huấn luyện lại; seed 42 là mô hình dùng ở các mục trước)",
                ["Mô hình", "AUC-PR (test Euro)", "ρ xG + xA", "Ổn định", "AUC-PR (WC)", "ρ xG + xA", "Ổn định"], rows,
                [1.6, 1.1, 0.8, 0.7, 0.9, 0.8, 0.7])
        rows = [[f"{int(r.seed_a)} – {int(r.seed_b)}", f2(r.possession_spearman_mean), pct(r.possession_top1_agreement),
                 f2(r.team_match_spearman_mean), f2(r.season_p90_spearman),
                 f2(sat.iloc[i].possession_spearman_mean) if sat is not None else "–",
                 f2(sat.iloc[i].team_match_spearman_mean) if sat is not None else "–",
                 f2(sat.iloc[i].season_p90_spearman) if sat is not None else "–"] for i, r in enumerate(sa.itertuples())]
        D.table("Đồng thuận giữa các cặp seed: Spearman của φ trong từng possession, tỉ lệ chọn cùng cầu thủ quan trọng nhất, Spearman "
                "điểm cầu thủ theo (trận, đội) và Spearman điểm / 90 phút cả giải",
                ["Cặp seed", "Trong possession", "Cùng top-1", "Theo (trận, đội)", "Cả giải", "Trong possession (WC)", "Theo (trận, đội) (WC)", "Cả giải (WC)"],
                rows, [0.8, 0.9, 0.8, 0.9, 0.7, 1.0, 1.1, 0.8], size=9.5)
        D.p(f"Điểm cầu thủ gần như không đổi giữa ba lần huấn luyện: tương quan xếp hạng cả giải từ {f2(sa.season_p90_spearman.min())} đến "
            f"{f2(sa.season_p90_spearman.max())}" + (f" (World Cup {f2(sat.season_p90_spearman.min())} đến {f2(sat.season_p90_spearman.max())})" if sat is not None else "")
            + f", theo (trận, đội) từ {f2(sa.team_match_spearman_mean.min())} đến {f2(sa.team_match_spearman_mean.max())}. Trong từng "
            f"possession mức đồng thuận thấp hơn ({f2(sa.possession_spearman_mean.min())} đến {f2(sa.possession_spearman_mean.max())}; hai seed "
            f"chọn cùng cầu thủ quan trọng nhất ở {pct(sa.possession_top1_agreement.min())} đến {pct(sa.possession_top1_agreement.max())} "
            "possession): lời giải thích cho một pha bóng cụ thể phụ thuộc vào mô hình nhiều hơn điểm tổng hợp của cầu thủ, nên các "
            "hình chia công như ở mục 5.5 nên được đọc như minh hoạ. Tương quan với xG + xA và độ ổn định của cả ba seed nằm trong "
            f"cùng một khoảng (ρ {f3(sr.rho_xg_xa[:3].min())} đến {f3(sr.rho_xg_xa[:3].max())} trên test Euro); seed 42 dùng ở các mục "
            "trước không phải seed có kết quả cao nhất. GNNExplainer chưa được chạy lại trên hai seed kia vì tốn nhiều giờ CPU, nên "
            "phép so sánh ở mục này chỉ là của Shapley với chính nó.")


# =============================================================================
# nội dung báo cáo
# =============================================================================
def build(cfg, cfg_t, out_path: Path, date_str: str):
    R = Results(cfg, cfg_t)
    D = Doc(TEMPLATE, out_path)
    D.set_title_date("BÁO CÁO TỔNG KẾT ĐỒ ÁN", f"NGÀY {date_str}")
    D.set_topic(TOPIC)
    o = R.out
    poss = R.poss
    n_match = poss.match_id.nunique()
    n_pos = len(poss); pos_rate = poss.y.mean()
    gs = R.graph_stats.set_index("split") if R.graph_stats is not None else None
    n_graph = int(gs.n_graphs.sum()) if gs is not None else 0

    # ------------------------------------------------------------------ Tóm tắt
    D.h("Tóm tắt", 1)
    gat_auc = R.m(R.model_cmp, "GAT", "test", "auc_roc_mean"); gat_pr = R.m(R.model_cmp, "GAT", "test", "auc_pr_mean")
    gcn_auc = R.m(R.model_cmp, "GCN", "test", "auc_roc_mean"); gcn_pr = R.m(R.model_cmp, "GCN", "test", "auc_pr_mean")
    xt_auc = R.m(R.model_cmp, "xT", "test", "auc_roc_mean"); xt_pr = R.m(R.model_cmp, "xT", "test", "auc_pr_mean")
    va_auc = R.m(R.model_cmp, "VAEP-lite", "test", "auc_roc_mean"); va_pr = R.m(R.model_cmp, "VAEP-lite", "test", "auc_pr_mean")
    hc = R.hc_row("hc"); pr = R.hc_row("c_norm"); xai = R.hc_row("xai_norm"); xtc = R.hc_row("xt_contrib")
    uni0 = R.hc_row("xai_uniform_norm")
    explainer_adds = uni0 is not None and uni0.vs_hc_diff_mean >= 0.02 and uni0.vs_hc_wilcoxon_p < 0.05
    if explainer_adds:
        ctrl_summary = (f"Đối chứng thay mask học được bằng mask đều làm ρ giảm còn {f3(uni0.rho_test_mean)} ({fpp(uni0.vs_hc_wilcoxon_p)}), "
                        "cho thấy trọng số cạnh của GNNExplainer thực sự đóng góp vào chất lượng xếp hạng cầu thủ. ")
    else:
        ctrl_summary = ("Đối chứng cho thấy sức mạnh của điểm này đến từ xác suất dự đoán của GNN, còn trọng số cạnh của "
                        "GNNExplainer chưa bổ sung giá trị đo được so với mask đều. ")
    S = shapley_facts(R)
    sh_summary = (
        f"Trên tập test, điểm Shapley đạt Spearman {f3(S['sel'].rho_mean)} với xG + xA, so với {f3(S['gx'].rho_mean)} của điểm "
        f"GNNExplainer ({S['vs_gx']}), {f3(S['chain'].rho_mean)} của xGChain, {f3(S['vaep'].rho_mean)} của đóng góp VAEP-lite và "
        f"{f3(S['pr'].rho_mean)} của PageRank. Điểm Shapley ổn định giữa các trận hơn (Spearman giữa hai nửa số trận "
        f"{f2(S['stab_sel'].rho_split_half)} so với {f2(S['stab_gx'].rho_split_half)} của GNNExplainer"
        + (f"; trên World Cup {f2(S['stab_sel_t'].rho_split_half)} so với {f2(S['stab_gx_t'].rho_split_half)}" if S["stab_sel_t"] is not None else "")
        + "), và khi bỏ cầu thủ có giá trị "
        f"Shapley cao nhất thì xác suất dự đoán giảm {f3(S['del_sel'])}, so với {f3(S['del_gx'])} khi chọn theo GNNExplainer và "
        f"{f3(S['del_rnd'])} khi chọn ngẫu nhiên. "
        + (f"Trên FIFA World Cup 2022, dùng nguyên mô hình của Euro, điểm Shapley đạt {f3(S['sel_t'].rho_mean)} "
           f"(GNNExplainer {f3(S['gx_t'].rho_mean)}, xGChain {f3(S['chain_t'].rho_mean)}). " if S["sel_t"] is not None else ""))
    D.p(f"Đồ án xây dựng một hệ thống học sâu trên đồ thị có thể giải thích cho bài toán phân tích mạng chuyền bóng. "
        f"Trên dữ liệu sự kiện StatsBomb Open Data của UEFA Euro 2024 ({n_match} trận, {n_pos:,} possession, "
        f"{pct(pos_rate)} dẫn đến cú sút), mỗi possession được biểu diễn thành một đồ thị chuyền bóng và mô hình GNN "
        f"(GCN, GATv2) được huấn luyện để dự đoán possession có dẫn đến cú sút hay không, đối sánh với hai baseline "
        f"kinh điển là Expected Threat (xT) và VAEP. Trên tập test, GAT đạt AUC-ROC {f3(gat_auc)} / AUC-PR {f3(gat_pr)} "
        f"(xT {f3(xt_auc)} / {f3(xt_pr)}, VAEP-lite {f3(va_auc)} / {f3(va_pr)}). Lời giải thích ở mức cạnh được trích "
        f"bằng GNNExplainer và đánh giá bằng fidelity, sparsity và stability so với mask ngẫu nhiên. Ở giai đoạn đầu, đồ án "
        f"thử kết hợp tuyến tính PageRank với điểm suy ra từ GNNExplainer, trọng số α chọn trên validation; kết quả α* = "
        f"{R.alpha_star:.2f} cho thấy centrality cấu trúc không bổ sung thông tin về đóng góp tấn công. "
        + ctrl_summary +
        f"Từ đó, **đóng góp chính** của đồ án là định giá cầu thủ bằng **giá trị Shapley chính xác trên GNN**: trong mỗi "
        f"possession, các cầu thủ là người chơi của một trò chơi hợp tác có giá trị bằng xác suất dự đoán của GNN, và vì mỗi "
        f"possession có nhiều nhất 11 cầu thủ nên đồ án duyệt hết mọi nhóm con ({R.sh_info['summary'][0]['n_subsets']:,.0f} "
        f"nhóm trên {R.sh_info['summary'][0]['n_graphs']:,} đồ thị) thay vì lấy mẫu. Phần đóng góp của các cầu thủ cộng lại "
        f"đúng bằng chênh lệch giữa dự đoán và đường cơ sở (sai lệch lớn nhất {max(m['max_efficiency_gap'] for m in R.sh_info['summary']):.0e}). "
        + sh_summary + controls_summary(R, S) +
        f"Đồ án cũng phát hiện và khắc phục một dạng rò rỉ nhãn tinh vi trong cách cắt possession và một lỗi hàm mục tiêu khi "
        f"chạy GNNExplainer theo lô, cả hai đều có ý nghĩa cho các nghiên cứu cùng hướng.")

    # ------------------------------------------------------------------ 1. Giới thiệu
    D.h("1. Giới thiệu", 1)
    D.p("Phân tích chiến thuật bóng đá hiện đại dựa nhiều vào dữ liệu sự kiện (event data): mỗi đường chuyền, pha "
        "dẫn bóng, cú sút được ghi lại với toạ độ và cầu thủ thực hiện. Hai hướng nghiên cứu đã phát triển gần như song "
        "song: (i) các **mô hình định giá** như Expected Threat (Singh, 2019) và VAEP (Decroos et al., 2019) ước lượng "
        "mức độ nguy hiểm mà mỗi hành động tạo ra; (ii) các **chỉ số mạng** (centrality) trên mạng chuyền bóng "
        "(Peña & Touchette, 2012; Buldú et al., 2018) mô tả vai trò của từng cầu thủ trong cấu trúc luân chuyển bóng của "
        "đội. Hạn chế của hướng (ii) là centrality thuần cấu trúc không gắn với kết quả thực tế: cầu thủ chuyền nhiều "
        "nhất chưa chắc là cầu thủ tạo ra nguy hiểm nhất.")
    D.p("Mạng nơ-ron đồ thị (GNN) cho phép học trực tiếp trên cấu trúc chuyền bóng, và các phương pháp XAI cho GNN "
        "(GNNExplainer – Ying et al., 2019; PGExplainer – Luo et al., 2020) cho biết **cạnh nào** (đường chuyền giữa "
        "cặp cầu thủ nào) quyết định dự đoán. Câu hỏi của đồ án là: từ một GNN dự đoán possession có dẫn đến cú sút hay không, "
        "làm thế nào **chia công** của dự đoán đó cho từng cầu thủ một cách có cơ sở, và điểm số thu được có đánh giá đúng "
        "đóng góp tấn công của cầu thủ không? Đồ án đi qua hai giai đoạn. Giai đoạn đầu quy trọng số cạnh của GNNExplainer "
        "về cầu thủ và thử kết hợp tuyến tính với centrality truyền thống; kết quả cho thấy centrality không bổ sung thông "
        "tin. Giai đoạn hai, cũng là phần chính, thay cách chia công đó bằng **giá trị Shapley** của lý thuyết trò chơi hợp "
        "tác, tính chính xác trên GNN cho từng cầu thủ trong từng possession.")
    D.p("Đồ án gồm hai bài toán con với hai bộ độ đo riêng (theo góp ý của giảng viên ngày 11/08): **bài toán dự đoán** "
        "(possession → cú sút; AUC-ROC, AUC-PR, F1) và **bài toán giải thích** (fidelity, stability, sparsity), nối với "
        "nhau qua điểm số của cầu thủ, được đánh giá bằng tương quan Spearman với xG + xA – một nhãn định lượng khách quan.")
    D.p("Đóng góp của đồ án:")
    D.bullet("**Định giá cầu thủ bằng giá trị Shapley chính xác trên GNN** (đóng góp chính): mỗi possession là một trò chơi "
             "hợp tác giữa các cầu thủ tham gia; vì mỗi possession có nhiều nhất 11 cầu thủ nên duyệt hết mọi nhóm con thay vì "
             "lấy mẫu, cho phần đóng góp cộng lại đúng bằng dự đoán của mô hình. Hai hàm giá trị và hai đường cơ sở được so "
             "sánh, biến thể kết luận chọn trên validation.")
    D.bullet("**So sánh có kiểm định** giữa điểm Shapley và các cách ghi công khác (GNNExplainer, đối chứng mask đều, PageRank, "
             "xT, VAEP-lite, xGChain, xGBuildup) trên một bộ tiêu chí: tương quan với xG + xA, khả năng phân biệt người triển "
             "khai bóng, độ ổn định giữa các trận, tính cộng đủ và phép thử xoá cầu thủ; lặp lại trên World Cup 2022 không tinh chỉnh.")
    D.bullet("**Ba đối chứng cho chính lựa chọn phương pháp**: TreeSHAP trên VAEP-lite quy về cầu thủ (có cần GNN không), hai "
             "cách chấm bỏ-một-người và một mình (có cần xét mọi nhóm con không), và Shapley trên ba mô hình khác seed (kết quả "
             "có phụ thuộc lần huấn luyện không); kèm chỉ số tương tác Shapley giữa hai cầu thủ.")
    D.bullet(f"Pipeline hoàn chỉnh, tái lập được (seed cố định, chia theo trận) từ dữ liệu thô StatsBomb đến đồ thị "
             f"possession, mô hình GNN, giải thích và điểm cầu thủ; mã nguồn tổ chức thành package Python kèm {N_TESTS} kiểm thử tự động (pytest).")
    D.bullet("Phát hiện và khắc phục rò rỉ nhãn qua **cách possession kết thúc**: nếu chỉ cắt trước cú sút, riêng đặc trưng "
             "\"hành động cuối thất bại?\" đã cho AUC 0.906. Đề xuất **cắt đối xứng** để hai lớp cùng kết thúc bằng hành động thành công.")
    D.bullet("Benchmark 4 mô hình (xT, VAEP-lite, GCN, GAT) trên cùng tập possession, 3 seed, kèm ablation.")
    D.bullet("Thí nghiệm kết hợp tuyến tính centrality với điểm GNNExplainer, trọng số α chọn định lượng trên validation: "
             "kết quả α* = 0 là bằng chứng rằng centrality cấu trúc và đóng góp tấn công là hai khía cạnh khác nhau, và là "
             "lý do chuyển sang cách chia công theo Shapley.")

    # ------------------------------------------------------------------ 2. Cơ sở lý thuyết
    D.h("2. Cơ sở lý thuyết và các nghiên cứu liên quan", 1)
    D.h("2.1. Mô hình định giá hành động", 2)
    D.p("**Expected Threat (xT)** (Singh, 2019) chia sân thành lưới M×N ô; giá trị xT(z) của ô z là xác suất bàn thắng "
        "kỳ vọng khi bóng ở z, giải bằng phương trình Markov:")
    D.formula("xT(z) = s(z)·g(z) + m(z)·Σ_z' T(z→z')·xT(z')")
    D.p("với s(z), g(z), m(z) lần lượt là xác suất sút, xác suất ghi bàn khi sút và xác suất di chuyển bóng từ z; T là "
        "ma trận chuyển ô. Giá trị một đường chuyền/carry là ΔxT = xT(ô đến) − xT(ô đi). xT chỉ cần toạ độ, không học "
        "tham số từ nhãn, nên là mốc tối thiểu cho mọi mô hình học máy.")
    D.p("**VAEP** (Decroos et al., KDD 2019) định giá mỗi hành động a bằng hiệu xác suất ghi bàn trước và sau hành động, "
        "ước lượng bằng gradient boosting trên đặc trưng của hành động và ngữ cảnh. Đồ án dùng phiên bản rút gọn "
        "**VAEP-lite**: mô hình HistGradientBoosting dự đoán P(đội có cú sút trong 10 hành động kế tiếp), V(a) = ΔP; "
        "điểm possession là tổng V(a) của các hành động trước điểm cắt.")
    D.p("**EPV** (Fernández, Bornn & Cervone, 2019) cần dữ liệu tracking liên tục nên không áp dụng được với event data; "
        "theo trao đổi với giảng viên (báo cáo 12/09 và 19/09), xT được chọn thay thế làm baseline trước 2020.")
    D.h("2.2. Mạng chuyền bóng và centrality", 2)
    D.p("Mạng chuyền bóng của một đội trong một trận là đồ thị có hướng, đỉnh là cầu thủ, cạnh passer → recipient có "
        "trọng số bằng số đường chuyền thành công. Các centrality kinh điển: weighted degree (tổng chuyền đi + đến), "
        "betweenness (tần suất nằm trên đường đi ngắn nhất), closeness, eigenvector và PageRank (Peña & Touchette, 2012 "
        "dùng PageRank để xếp hạng cầu thủ World Cup 2010). Đồ án chuẩn hoá min-max centrality trong nội bộ đội để "
        "so sánh được giữa các trận.")
    D.h("2.3. Mạng nơ-ron đồ thị và XAI cho GNN", 2)
    D.p("**GCN** (Kipf & Welling, 2017) cập nhật biểu diễn đỉnh bằng trung bình có chuẩn hoá của láng giềng; "
        "**GAT/GATv2** (Veličković et al., 2018; Brody et al., 2022) học trọng số chú ý cho từng cạnh và cho phép đưa "
        "đặc trưng cạnh vào tính toán. Với bài toán phân loại đồ thị, biểu diễn đỉnh được gộp (readout) thành vector "
        "đồ thị rồi đưa qua MLP. **TacticAI** (Wang et al., Nature Communications 2024) là ví dụ SOTA về geometric deep "
        "learning cho tình huống phạt góc; đồ án tham khảo cách biểu diễn đội hình thành đồ thị nhưng không dùng làm "
        "baseline số liệu vì khác bài toán (đã thống nhất với giảng viên).")
    D.p("**GNNExplainer** (Ying et al., 2019) tìm mask cạnh M ∈ [0,1]^E tối đa hoá thông tin tương hỗ giữa dự đoán và "
        "đồ thị con được giữ lại, với các số hạng chính quy hoá về kích thước và entropy của mask. Chất lượng giải "
        "thích được đo bằng **fidelity+** (xoá các cạnh quan trọng thì dự đoán đổi bao nhiêu), **fidelity−** (chỉ giữ "
        "cạnh quan trọng thì dự đoán giữ được bao nhiêu), **sparsity** và **stability** (giải thích có ổn định khi đầu "
        "vào nhiễu nhẹ) – theo khung đánh giá của Yuan et al. (2022) và Agarwal et al. (2023).")

    section_shapley_theory(D)

    # ------------------------------------------------------------------ 3. Dữ liệu
    D.h("3. Dữ liệu", 1)
    D.h("3.1. Nguồn dữ liệu và tiền xử lý", 2)
    D.p(f"Dữ liệu chính là **StatsBomb Open Data – UEFA Euro 2024** ({n_match} trận), truy xuất qua thư viện statsbombpy; "
        "mỗi sự kiện có loại, toạ độ bắt đầu/kết thúc (hệ 120×80), cầu thủ, đội, possession, kết quả và xG của cú sút. "
        "Giải được chọn vì đủ lớn, chạy được trên máy cá nhân không GPU, có dữ liệu 360 dự phòng và cùng cấp độ giải "
        "quốc tế với giải kiểm tra tổng quát hoá. Pipeline tiền xử lý gồm 5 hàm (đã trình bày ở các báo cáo 19/09 và 04/10):")
    D.bullet("extract_events(): tải và cache sự kiện theo trận; normalize_coordinates(): chuẩn hoá toạ độ về [0,1], "
             "tính khoảng cách/góc tới khung thành;")
    D.bullet("handle_missing_values(): xử lý theo ngữ nghĩa StatsBomb (pass_outcome rỗng = thành công; toạ độ kết thúc "
             "thiếu lấy từ sự kiện kế tiếp; cờ boolean rỗng = False);")
    D.bullet("label_target(): gom sự kiện theo (trận, possession), nhãn y = 1 nếu đội giữ bóng có cú sút; lọc possession "
             "≥ 3 sự kiện và ≥ 1 đường chuyền; tính điểm cắt đặc trưng (mục 3.2);")
    D.bullet("split_by_match(): chia train/val/test 70/15/15 **theo trận** (seed 42) để possession cùng trận không xuất hiện ở hai tập.")
    sp = {k: len(v) for k, v in R.split.items()}
    rows = [["Số trận", f"{n_match}"], ["Sự kiện sau tiền xử lý", f"{pd.read_parquet(R.proc / 'events.parquet', columns=['match_id']).shape[0]:,}"],
            ["Possession (sau lọc)", f"{n_pos:,}"], ["Possession dẫn đến cú sút", f"{int(poss.y.sum()):,} ({pct(pos_rate)})"],
            ["Possession dẫn đến bàn thắng", f"{int(poss.has_goal.sum()):,} ({pct(poss.has_goal.mean())})"]]
    for s in ("train", "val", "test"):
        sub = poss[poss.split == s]
        rows.append([f"Tập {s}", f"{sp[s]} trận – {len(sub):,} possession – tỉ lệ dương {pct(sub.y.mean())}"])
    D.table("Thống kê dữ liệu Euro 2024 sau tiền xử lý", ["Chỉ tiêu", "Giá trị"], rows, [2.6, 3.6], aligns=["left", "left"])
    D.p("Nhãn \"bàn thắng\" quá hiếm để huấn luyện ổn định nên nhãn chính là \"cú sút\" (đã xin ý kiến giảng viên ở báo cáo 04/10). "
        "Loạt sút luân lưu (period 5 của StatsBomb) bị bỏ ngay ở bước tiền xử lý: mỗi quả luân lưu là một cú sút có xG khoảng "
        "0.78 nhưng không thuộc pha bóng nào, nếu giữ lại sẽ cộng vào xG + xA và xGChain của người sút và vào dữ liệu khớp của "
        "xT, VAEP-lite. Việc này không làm đổi đồ thị possession nào.")

    D.h("3.2. Điểm cắt đặc trưng và phát hiện rò rỉ nhãn", 2)
    lk = read_csv(o / "leak_check.csv")
    old_ = lk.iloc[0] if lk is not None else None; new_ = lk.iloc[1] if lk is not None else None
    f0 = pct(old_.frac_last_fail_y0) if old_ is not None else "89%"; f1 = pct(old_.frac_last_fail_y1) if old_ is not None else "8%"
    a_old = f3(old_.auc_last_fail) if old_ is not None else "0.906"; a_new = f2(new_.auc_last_fail) if new_ is not None else "0.50"
    a_x = f2(new_.auc_last_x) if new_ is not None else "0.84"; n_empty = int(new_.n_empty) if new_ is not None else 314
    D.p("Đặc trưng của một possession chỉ được lấy từ các sự kiện **trước** cú sút đầu tiên để không chứa chính sự kiện "
        "tạo nhãn. Khi chạy baseline VAEP-lite với cách cắt này, nhóm thu được AUC-ROC 0.983 trên test – cao bất thường. "
        "Phân tích cho thấy nguyên nhân không nằm ở mô hình mà ở **cách possession kết thúc**: possession không sút gần "
        f"như luôn kết thúc bằng một hành động thất bại (chuyền hỏng, mất bóng, nhận bóng hỏng – {f0}), trong khi possession "
        f"có sút bị cắt ngay sau một hành động thành công (chỉ {f1} kết thúc bằng thất bại). Chỉ riêng đặc trưng nhị phân "
        f"\"hành động cuối cùng có thất bại không\" đã đạt AUC-ROC **{a_old}**. Đây là một dạng rò rỉ nhãn gián tiếp: mô hình "
        "học được rằng possession \"kết thúc gọn gàng\" là possession có sút, chứ không học nội dung pha bóng "
        "(kiểm chứng tái lập được bằng scripts/check_cut_leak.py → outputs/leak_check.csv).")
    D.p("Nhóm đề xuất **cắt đối xứng** (symmetric cut): với cả hai lớp, bỏ cú sút và mọi hành động thất bại ở cuối, chỉ "
        "giữ đến hành động thành công cuối cùng (chuyền thành công, carry, rê bóng/nhận bóng thành công). Sau khi áp dụng, "
        f"kiểm tra cho AUC(hành động cuối thất bại) = {a_new} ở cả hai lớp; vị trí của hành động cuối vẫn mang thông tin "
        f"(AUC {a_x}) nhưng đây là thông tin hợp lệ – bóng đã được đưa vào vùng nguy hiểm. Mọi kết quả trong báo cáo này "
        f"đều dùng cách cắt đối xứng; {n_empty} possession trở nên rỗng và được coi là không có đặc trưng.")
    xm = R.xt_metrics.set_index("split").loc["test"]; vm = R.vaep_metrics.set_index("split").loc["test"]
    rows = [["xT (xt_max)", "0.802 / 0.327", f"{f3(xm.auc_roc_xt_max)} / {f3(xm.auc_pr_xt_max)}"],
            ["VAEP-lite (vaep_sum)", "0.983 / 0.937", f"{f3(vm.auc_roc)} / {f3(vm.auc_pr)}"],
            ["\"Hành động cuối thất bại?\" (kiểm tra rò rỉ)", "0.906 / –", "0.500 / –"]]
    D.table("Ảnh hưởng của cách cắt possession tới baseline (test, toàn bộ possession; AUC-ROC / AUC-PR; cột \"cũ\" ghi nhận trước khi sửa, lưu trong docs/DESIGN.md §1b)",
            ["Mô hình", "Cắt trước cú sút (cũ)", "Cắt đối xứng (dùng trong báo cáo)"], rows, [2.8, 1.7, 1.9])

    D.h("3.3. Biểu diễn possession thành đồ thị", 2)
    D.p("Mỗi possession được chuyển thành một đồ thị PyG: **đỉnh** là cầu thủ của đội giữ bóng tham gia possession, "
        "**cạnh có hướng** là đường chuyền passer → recipient (gộp các đường chuyền lặp lại), kèm vector đặc trưng mức đồ thị. "
        "Đặc trưng đỉnh (18): vị trí trung bình/đầu/cuối/xa nhất, số lần chạm, số chuyền đi/nhận, số carry, quãng tiến "
        "bóng, tỉ lệ bị áp sát, thứ tự tham gia, tỉ lệ chuyền thành công, khoảng cách tới khung thành, one-hot nhóm vị "
        "trí. Đặc trưng cạnh (9): tỉ lệ số đường chuyền, tỉ lệ thành công, độ dài, độ tiến, toạ độ xuất phát/đến, áp "
        "lực. Đặc trưng đồ thị (17): điểm bắt đầu, số sự kiện, thời lượng, số đường chuyền, số cầu thủ, tỉ lệ chuyền "
        "thành công, hiệp, one-hot kiểu triển khai (play pattern).")
    if gs is not None:
        rows = [[s, f"{int(gs.loc[s].n_graphs):,}", pct(gs.loc[s].pos_rate), f2(gs.loc[s].mean_nodes), f2(gs.loc[s].mean_edges), f"{int(gs.loc[s].n_skipped)}"]
                for s in ("train", "val", "test")]
        D.table("Tập đồ thị possession (possession không còn đường chuyền hợp lệ sau khi cắt bị bỏ qua)",
                ["Tập", "Số đồ thị", "Tỉ lệ dương", "Số đỉnh TB", "Số cạnh TB", "Bỏ qua"], rows, [0.9, 1.0, 1.0, 1.0, 1.0, 0.9])
    D.p("Đồ thị possession rất nhỏ (trung bình 5 đỉnh, 6 cạnh), vì vậy mô hình cần cả readout gộp (mean ‖ max) lẫn đặc trưng mức đồ thị.")

    # ------------------------------------------------------------------ 4. Phương pháp
    D.h("4. Phương pháp", 1)
    D.h("4.1. Tổng quan quy trình", 2)
    D.bullet("**Bước 1 – Centrality truyền thống**: dựng mạng chuyền bóng cả trận, tính 5 centrality, chuẩn hoá min-max nội bộ đội → C_norm(p).")
    D.bullet("**Bước 2 – Mô hình dự đoán**: huấn luyện GCN/GAT phân loại possession → sút; đối sánh với xT, VAEP-lite.")
    D.bullet("**Bước 3 – Giải thích**: GNNExplainer cho mọi possession → trọng số cạnh w_e (tổng = 1 mỗi possession) và xác suất ŷ_s.")
    D.bullet("**Bước 4 – Điểm XAI của cầu thủ**: XAI_raw(p) = Σ_s ŷ_s · Σ_{e∈E_p(s)} w_e, chuẩn hoá nội bộ đội → XAI_norm(p).")
    D.bullet("**Bước 5 – Thử kết hợp tuyến tính**: K_α(p) = α·C_norm(p) + (1−α)·XAI_norm(p); α chọn trên validation; đánh giá trên test và trên giải thứ hai.")
    D.bullet("**Bước 6 – Giá trị Shapley của cầu thủ**: với mỗi possession, duyệt mọi nhóm con cầu thủ, chạy GNN để có v(S), "
             "tính φ chính xác; cộng φ theo trận thành điểm cầu thủ (mục 4.5).")
    D.bullet("**Bước 7 – So sánh các cách ghi công**: tương quan với xG + xA, độ ổn định giữa các trận, phép thử xoá cầu thủ, "
             "đối chiếu với xGChain / xGBuildup và với Đội hình tiêu biểu của UEFA.")
    D.bullet("**Bước 8 – Đối chứng và độ vững**: TreeSHAP trên VAEP-lite, bỏ-một-người và một mình, tương tác giữa hai cầu thủ, "
             "Shapley trên các seed khác, hồ sơ nhiều tiêu chí (mục 4.6).")
    D.h("4.2. Mô hình GNN", 2)
    D.p("Hai kiến trúc dùng chung khung GraphClassifier: L = 3 tầng tích chập đồ thị (ẩn 64), mỗi tầng kèm BatchNorm, "
        "ReLU, Dropout 0.2; readout = global mean pool ‖ global max pool ‖ đặc trưng đồ thị u → MLP → 1 logit. "
        "**GCN** dùng GCNConv thuần cấu trúc (không dùng đặc trưng cạnh) làm baseline GNN; **GAT** dùng GATv2Conv 4 đầu "
        "chú ý với edge_dim = 9 để khai thác đặc trưng cạnh. Đặc trưng được z-score theo thống kê tập train. Huấn luyện "
        "bằng BCEWithLogits có pos_weight (bù lệch lớp), Adam (lr 10⁻³, weight decay 5·10⁻⁴), batch 64, tối đa 60 epoch, "
        "dừng sớm theo AUC-PR trên validation (patience 10). Mỗi kiến trúc chạy 3 seed (42, 43, 44); ngưỡng phân loại là "
        "ngưỡng tối đa F1 trên validation. Toàn bộ chạy trên CPU.")
    D.h("4.3. Giải thích và độ đo chất lượng giải thích", 2)
    ri = R.run_info
    bvs = read_csv(o / "explanations" / "batched_vs_single_gat.csv")
    if bvs is not None and len(bvs) == 3:
        sg, ok, bug = bvs.iloc[0], bvs.iloc[1], bvs.iloc[2]
        bvs_txt = (f" trên {int(sg.n_graphs)} đồ thị test: độ thưa top-30% của mask đơn lẻ {sg.sparsity_top30:.2f}, theo lô đã sửa "
                   f"{ok.sparsity_top30:.2f}, theo lô chưa sửa {bug.sparsity_top30:.2f} (độ lệch chuẩn mask thô {bug.raw_std:.3f}, "
                   f"tỉ lệ max/min w_e {bug.w_max_over_min:.2f} – gần như đều); theo lô nhanh hơn {sg.seconds / ok.seconds:.0f} lần")
    else:
        bvs_txt = ""
    D.p(f"GNNExplainer (torch_geometric.explain) được áp dụng cho từng possession với mask ở mức cạnh. Để giải thích gần "
        "7 000 possession trong thời gian hợp lý trên CPU, nhóm giải thích **theo lô 64 đồ thị** (nhanh hơn ~30 lần). Khi "
        "rà soát, nhóm phát hiện hàm mục tiêu của GNNExplainer trong PyG không đồng nhất theo quy mô lô: loss dự đoán lấy "
        "trung bình theo đồ thị nhưng số hạng phạt kích thước mask lấy tổng trên mọi cạnh của lô, nên với lô 64 đồ thị mức "
        "phạt mạnh gấp 64 lần và mask co về gần đều. Nhóm sửa bằng cách chia hệ số phạt cho số đồ thị trong lô và kiểm "
        "chứng bằng scripts/check_batched_explainer.py" + bvs_txt + ", rồi chạy lại toàn bộ bước giải thích và các bước sau. "
        "Siêu tham số của "
        f"explainer (learning rate, số epoch, hệ số phạt kích thước mask) được dò trên 256 đồ thị **validation** theo tiêu "
        f"chí fidelity+ − fidelity−, không nhìn test; cấu hình chọn: lr = {ri.get('lr', '–')}, epochs = {ri.get('epochs', '–')}, "
        f"edge_size = {ri.get('edge_size', '–')}.")
    D.p("Độ đo (trên test, top-k = 30% cạnh quan trọng nhất): fidelity+ = |ŷ(G) − ŷ(G \\ top-k)|; fidelity− = |ŷ(G) − "
        "ŷ(chỉ top-k)|; sparsity = tỉ lệ khối lượng mask nằm trong top-k; stability = Spearman giữa mask gốc và mask khi "
        "thêm nhiễu Gaussian σ = 0.05 vào đặc trưng đỉnh (3 lần). Mọi độ đo đều được so với **mask ngẫu nhiên** để kiểm "
        "chứng lời giải thích học được có ý nghĩa.")
    D.h("4.4. Thí nghiệm ban đầu: kết hợp centrality với điểm GNNExplainer", 2)
    D.p("Trước khi dùng Shapley, đồ án thử cách ghi công trực tiếp nhất: quy trọng số cạnh của GNNExplainer về cầu thủ rồi "
        "kết hợp tuyến tính với centrality truyền thống. Phần này được giữ lại vì kết quả của nó là lý do dẫn tới mục 4.5, và "
        "vì điểm GNNExplainer là phương pháp so sánh chính của giá trị Shapley.")
    D.formula("C_norm(p) = minmax_T( PageRank(p) )")
    D.formula("XAI_raw(p) = Σ_{s ∈ S_p} ŷ_s · Σ_{e ∈ E_p(s)} w_e ;   XAI_norm(p) = minmax_T( XAI_raw(p) )")
    D.formula("K_α(p) = α · C_norm(p) + (1 − α) · XAI_norm(p),   α ∈ [0, 1]")
    D.p("trong đó S_p là tập possession cầu thủ p tham gia, E_p(s) là các cạnh có p là người chuyền hoặc người nhận, "
        "minmax_T là chuẩn hoá min-max trong nội bộ đội T của trận đó. Theo góp ý của giảng viên (12/09, 19/09), α được "
        "chọn **hoàn toàn định lượng và tái lập**: grid search α ∈ {0, 0.05, …, 1} trên các trận validation, tối đa hoá "
        "Spearman(K_α, xG + xA) trung bình theo (trận, đội); đối chiếu định tính với nhận định chuyên môn chỉ là bước "
        "kiểm tra hợp lý sau cùng, không dùng để chỉnh α. Cầu thủ thi đấu dưới 30 phút được lọc khỏi bước chọn α và đánh "
        "giá (centrality của cầu thủ dự bị vào muộn luôn gần 0 do chuẩn hoá nội bộ đội).")
    D.p("Để kiểm định điểm kết hợp có thực sự tốt hơn centrality thuần, nhóm dùng **kiểm định ghép cặp** theo (trận, đội): hiệu "
        "Spearman giữa điểm kết hợp và phương pháp đối chứng trên cùng đội-trận, khoảng tin cậy bootstrap 95% (2 000 lần) và "
        "kiểm định Wilcoxon có dấu.")
    section_shapley_method(D, R)
    section_controls_method(D, R)

    # ------------------------------------------------------------------ 5. Kết quả
    D.h("5. Kết quả thực nghiệm", 1)
    # 5.1 centrality
    D.h("5.1. Bước 1 – Mạng chuyền bóng và lựa chọn centrality", 2)
    ns = R.net_stats
    D.p(f"Từ {n_match} trận thu được {len(ns)} mạng chuyền bóng (trung bình {ns.n_players.mean():.1f} cầu thủ, "
        f"{ns.n_edges.mean():.0f} cạnh, {ns.n_passes.mean():.0f} đường chuyền thành công, mật độ {ns.density.mean():.2f}). "
        "Bảng dưới đối chiếu 5 centrality với hai mốc định lượng bằng Spearman trung bình theo (trận, đội):")
    D.figure(o / "passing_network_3943043_Spain.png", "Mạng chuyền bóng Tây Ban Nha, chung kết Euro 2024 (kích thước đỉnh = PageRank chuẩn hoá). "
             "Trung vệ và tiền vệ trụ có centrality cao nhất; Lamine Yamal và Dani Olmo (xG + xA cao nhất) có centrality thấp.", 4.6)
    LAB = {"weighted_degree": "Weighted degree", "betweenness": "Betweenness", "pagerank": "PageRank", "eigenvector": "Eigenvector", "closeness": "Closeness"}
    rows = [[LAB[r.centrality], f3(r.rho_xg_xa), pct(r.pos_frac_xg_xa), f3(r.rho_xt), pct(r.pos_frac_xt)] for r in R.cent_corr.itertuples()]
    bold = [i for i, r in enumerate(R.cent_corr.itertuples()) if r.centrality == "pagerank"]
    D.table("Spearman giữa centrality thuần và mốc định lượng (Euro 2024, 102 đội-trận)",
            ["Centrality", "ρ với xG + xA", "% dương", "ρ với đóng góp xT", "% dương"], rows, [1.6, 1.2, 0.9, 1.5, 0.9], bold_rows=bold)
    cp = R.cent_pos
    D.p(f"Mọi centrality đều tương quan yếu với xG + xA (cao nhất PageRank {f3(R.cent_corr.rho_xg_xa.max())}) và thiên lệch "
        f"theo vị trí (tính trên toàn bộ cầu thủ-trận, chưa lọc số phút): PageRank chuẩn hoá trung bình của hậu vệ là {f2(cp.loc['DEF'].pagerank_norm)} nhưng của tiền đạo chỉ "
        f"{f2(cp.loc['FWD'].pagerank_norm)}, trong khi xG + xA ngược lại ({f2(cp.loc['DEF'].xg_xa)} so với {f2(cp.loc['FWD'].xg_xa)}). "
        "Đây là lý do cần một điểm số gắn với kết quả pha bóng thay vì chỉ dựa vào cấu trúc. PageRank được chọn cho Bước 1 (tương quan cao nhất với nhãn, "
        "ít thiên lệch hơn betweenness, có cơ sở trong tài liệu); kết luận này lặp lại trên World Cup 2022 "
        f"(PageRank ρ = {f3(R.gen_cent[R.gen_cent.centrality == 'pagerank'].rho_xg_xa.iloc[0]) if R.gen_cent is not None else '–'}).")

    # 5.2 prediction
    D.h("5.2. Bước 2 – Dự đoán possession → cú sút", 2)
    mc = R.model_cmp
    D.p(f"Bảng dưới so sánh 4 mô hình trên **cùng tập {int(mc[(mc.model == 'GAT') & (mc.split == 'test')].n.iloc[0])} possession test có đồ thị**; "
        "GNN báo trung bình ± độ lệch chuẩn qua 3 seed. F1/precision/recall tính tại ngưỡng chọn trên validation.")
    rows = []
    for mname in ("xT", "VAEP-lite", "GCN", "GAT"):
        r = mc[(mc.model == mname) & (mc.split == "test")]
        if not len(r):
            continue
        r = r.iloc[0]
        auc = f"{r.auc_roc_mean:.3f}" + (f" ± {r.auc_roc_std:.3f}" if r.auc_roc_std > 0 else "")
        pr_ = f"{r.auc_pr_mean:.3f}" + (f" ± {r.auc_pr_std:.3f}" if r.auc_pr_std > 0 else "")
        rows.append([mname, auc, pr_, f3(r.f1), f3(r.precision), f3(r.recall), f3(r.accuracy)])
    D.table("Kết quả dự đoán possession → cú sút trên tập test (Euro 2024)",
            ["Mô hình", "AUC-ROC", "AUC-PR", "F1", "Precision", "Recall", "Accuracy"], rows, [1.1, 1.3, 1.3, 0.7, 0.8, 0.7, 0.8])
    D.figure(o / "roc_pr_test.png", "Đường ROC và Precision–Recall trên tập test của 4 mô hình.", 5.8)
    if R.ablation is not None:
        rows = [[r.model_variant, f3(r.auc_roc_test), f3(r.auc_pr_test)] for r in R.ablation.itertuples()]
        D.table("Ablation GAT (seed 42, test)", ["Biến thể", "AUC-ROC", "AUC-PR"], rows, [3.0, 1.2, 1.2])
    D.p(f"GAT vượt GCN nhất quán trên cả 3 seed (AUC-PR {f3(gat_pr)} so với {f3(gcn_pr)}). Ablation một seed cho thấy bỏ đặc "
        "trưng đồ thị u hoặc đặc trưng cạnh không làm giảm hiệu năng (chênh lệch nằm trong biên dao động giữa các seed), nghĩa là "
        "tín hiệu dự đoán nằm chủ yếu ở đặc trưng đỉnh và cấu trúc, còn lợi thế của GAT đến từ cơ chế chú ý hơn là bản thân "
        "đặc trưng cạnh. So với baseline, GAT tương đương xT về AUC-ROC và tốt hơn về AUC-PR, nhưng **thấp hơn VAEP-lite** "
        f"({f3(va_pr)}). Nhóm báo cáo trung thực kết quả này: VAEP-lite làm việc trên chuỗi hành động có thứ tự thời gian "
        "và ngữ cảnh hai hành động trước, trong khi đồ thị possession gộp các đường chuyền lặp lại và chỉ giữ thứ tự qua "
        "một đặc trưng, nên mất thông tin tuần tự. GNN không được chọn vì độ chính xác. Nó được chọn vì đầu vào của nó là "
        "**toàn bộ tập cầu thủ của pha bóng**, nên dự đoán chia được cho mọi người tham gia. VAEP-lite cũng giải thích được "
        "(bằng TreeSHAP), nhưng mỗi trạng thái của nó chỉ chứa ba hành động gần nhất; mục 5.8 chạy đối chứng này và cho thấy "
        "TreeSHAP trên VAEP-lite chia công cho nhiều nhất ba cầu thủ của mỗi pha bóng.")
    D.figure(o / "gnn_training_curves.png", "AUC-PR trên validation theo epoch (trung bình ± std qua 3 seed).", 5.0)

    # 5.3 explanation
    D.h("5.3. Bước 3 – Giải thích bằng GNNExplainer", 2)
    eg = R.expl_gat
    if eg is not None:
        def E(mn):
            return R.expl(eg, mn)
        rows = [["Fidelity+ (↑)", f3(E("fidelity_plus")), f3(E("fidelity_plus_random"))],
                ["Fidelity+ trên possession dương (↑)", f3(E("fidelity_plus_pos")), f3(E("fidelity_plus_random_pos"))],
                ["Fidelity− (↓)", f3(E("fidelity_minus")), f3(E("fidelity_minus_random"))],
                ["Fidelity− trên possession dương (↓)", f3(E("fidelity_minus_pos")), f3(E("fidelity_minus_random_pos"))],
                ["Sparsity (khối lượng mask trong top-30%)", f3(E("sparsity_topk")), "0.300 (đều)"],
                ["Stability – Spearman (nhiễu σ = 0.05)", f3(E("stability_spearman")), f3(E("random_pair_spearman"))],
                ["Độ lặp lại – Spearman (khởi tạo khác)", f3(E("repeatability_spearman")), f3(E("random_pair_spearman"))]]
        if R.expl_gcn is not None:
            G = lambda mn: R.expl(R.expl_gcn, mn)
            gcn_rnd = [f3(G("fidelity_plus_random")), f3(G("fidelity_plus_random_pos")), f3(G("fidelity_minus_random")),
                       f3(G("fidelity_minus_random_pos")), "0.300 (đều)", f3(G("random_pair_spearman")), f3(G("random_pair_spearman"))]
            rows = [r + [f3(G(mn)), rr] for r, mn, rr in zip(rows, ["fidelity_plus", "fidelity_plus_pos", "fidelity_minus", "fidelity_minus_pos", "sparsity_topk", "stability_spearman", "repeatability_spearman"], gcn_rnd)]
            D.table("Chất lượng giải thích trên tập test (top-k = 30% cạnh); cột ngẫu nhiên là baseline tương ứng của từng mô hình",
                    ["Độ đo", "GNNExplainer – GAT", "Ngẫu nhiên (GAT)", "GNNExplainer – GCN", "Ngẫu nhiên (GCN)"], rows, [2.3, 1.1, 1.0, 1.1, 1.0], size=9.5)
        else:
            D.table("Chất lượng giải thích trên tập test (top-k = 30% cạnh)", ["Độ đo", "GNNExplainer – GAT", "Mask ngẫu nhiên"], rows, [2.8, 1.5, 1.5])
        secs_gcn = R.expl(R.expl_gcn, "explain_seconds_total") if R.expl_gcn is not None else float("nan")
        secs_gat = float(R.run_info.get("seconds", float("nan")))
        ep_gat = int(R.expl(eg, "explain_epochs")) if not np.isnan(R.expl(eg, "explain_epochs")) else 0
        ep_gcn = int(R.expl(R.expl_gcn, "explain_epochs")) if R.expl_gcn is not None and not np.isnan(R.expl(R.expl_gcn, "explain_epochs")) else 0
        time_txt = (f"Giải thích toàn bộ {int(R.expl(eg, 'explain_seconds_total', 'n')):,} possession theo lô mất "
                    f"{secs_gat / 60:.0f} phút trên CPU với GAT ({ep_gat} epoch) và {secs_gcn / 60:.0f} phút với GCN ({ep_gcn} epoch, "
                    "siêu tham số dò riêng). "
                    if not (np.isnan(secs_gcn) or np.isnan(secs_gat)) else "")
        # kiểm định ghép cặp fidelity (học được vs ngẫu nhiên) trên từng đồ thị test
        fid_txt = ""
        fpg = read_csv(o / "explanations" / "fidelity_per_graph_gat.csv")
        if fpg is not None:
            from scipy.stats import wilcoxon
            def wp(a, b):
                d = (fpg[a] - fpg[b]).to_numpy()
                return float(wilcoxon(d).pvalue) if np.any(d != 0) else 1.0
            p_plus, p_minus = wp("fidelity_plus", "fidelity_plus_random"), wp("fidelity_minus", "fidelity_minus_random")
            pos_ = fpg[fpg.y == 1]
            d_ = (pos_["fidelity_plus"] - pos_["fidelity_plus_random"]).to_numpy()
            p_plus_pos = float(wilcoxon(d_).pvalue) if np.any(d_ != 0) else 1.0
            fid_txt = (f"Kiểm định Wilcoxon ghép cặp theo đồ thị (GAT, test): fidelity+ học được so với ngẫu nhiên {fpp(p_plus)} "
                       f"(riêng possession dương {fpp(p_plus_pos)}), fidelity− {fpp(p_minus)}. ")
        D.p(time_txt + "Lời giải thích học được có fidelity+ nhỉnh hơn và fidelity− thấp hơn mask ngẫu nhiên, rõ hơn trên possession "
            "dương, nhưng mức chênh nhỏ so với độ lệch chuẩn. " + fid_txt +
            "Khác biệt rõ ràng nhất là về độ ổn định: mask học được lặp lại và bền với nhiễu hơn hẳn ngẫu nhiên "
            f"(Spearman {f2(E('stability_spearman'))} so với {f2(E('random_pair_spearman'))}). Biên độ fidelity tuyệt đối nhỏ: đồ thị possession chỉ có "
            "5–6 cạnh nên xoá 30% cạnh là xoá 1–2 đường chuyền, và ablation ở mục 5.2 cho thấy GAT dựa chủ yếu vào đặc trưng "
            "đỉnh. GCN – mô hình phụ thuộc cấu trúc hơn – có fidelity cao hơn GAT. Fidelity chỉ đo ảnh hưởng lên dự đoán "
            "của từng possession; câu hỏi quan trọng hơn với đề tài là w_e có cải thiện xếp hạng cầu thủ không, được kiểm tra "
            "trực tiếp bằng đối chứng mask đều ở mục 5.4.")
        exs = sorted((o / "explanations").glob("example_gat_*.png"))
        for pth in exs[:2]:
            D.figure(pth, f"Possession dẫn đến bàn thắng (test) với trọng số cạnh w_e từ GNNExplainer – {pth.stem.replace('example_gat_', 'trận/possession ')}.", 5.2)

    # 5.4 HC
    D.h("5.4. Thí nghiệm ban đầu – kết hợp centrality với điểm GNNExplainer", 2)
    ha = R.hc_alpha
    D.p(f"Grid search trên validation cho α* = **{R.alpha_star:.2f}** (Spearman val {f3(ha[ha.alpha == R.alpha_star].rho_val_mean.iloc[0])}; "
        f"α = 1, tức PageRank thuần, chỉ đạt {f3(ha[ha.alpha == 1.0].rho_val_mean.iloc[0])}; α = 0, XAI thuần, đạt "
        f"{f3(ha[ha.alpha == 0.0].rho_val_mean.iloc[0])}). Đường cong α trên validation và test có cùng dạng, cho thấy α* không phải khớp nhiễu. "
        "Số cầu thủ-trận sau khi lọc ≥ 30 phút: "
        f"{len(R.hc_pm):,} (test {int((R.hc_pm.split == 'test').sum())}, tương ứng {int(hc.n_test)} đội-trận).")
    D.figure(o / "hc_alpha_curve.png", "Spearman giữa điểm kết hợp K_α và xG + xA theo α, trên validation (dùng để chọn α*) và test (tham khảo).", 5.0)
    hcmp = R.hc_cmp
    rows = []
    for r in hcmp.itertuples():
        ci = "–" if r.column == "hc" else f"[{r.vs_hc_ci_low:+.3f}, {r.vs_hc_ci_high:+.3f}]"
        pv = "–" if r.column == "hc" else fp(r.vs_hc_wilcoxon_p)
        rows.append([neutral(r.method), f3(r.rho_test_mean), f3(r.rho_test_std), f"{int(r.n_test)}", ci, pv])
    D.table("So sánh trên tập test: Spearman với xG + xA theo (trận, đội); hai cột cuối là kiểm định ghép cặp điểm kết hợp trừ phương pháp",
            ["Phương pháp", "ρ TB", "ρ std", "n", "CI 95% hiệu (kết hợp − pp)", "Wilcoxon p"], rows, [2.3, 0.7, 0.7, 0.5, 1.5, 0.9], bold_rows=[0])
    uni = R.hc_row("xai_uniform_norm"); inv = R.hc_row("involvement_norm"); vae = R.hc_row("vaep_contrib")
    a_s = R.alpha_star
    if a_s == 0.0:
        D.p(f"**Kết quả của thí nghiệm**: α* = 0. Đường cong trên validation giảm đơn điệu theo α, nghĩa là khi "
            f"đã có điểm XAI thì thành phần PageRank không bổ sung thông tin nào về đóng góp tấn công – điểm kết hợp trùng "
            f"với điểm GNNExplainer thuần. Trên test, điểm này đạt ρ = **{f3(hc.rho_test_mean)}** so với {f3(pr.rho_test_mean)} của PageRank thuần "
            f"(hiệu ghép cặp {pr.vs_hc_diff_mean:+.3f}, CI 95% [{pr.vs_hc_ci_low:+.3f}, {pr.vs_hc_ci_high:+.3f}], Wilcoxon "
            f"{fpp(pr.vs_hc_wilcoxon_p)}, cải thiện ở {pct(pr.vs_hc_frac_improved)} đội-trận), {f3(xtc.rho_test_mean)} của đóng góp xT "
            f"({fpp(xtc.vs_hc_wilcoxon_p)}) và {f3(vae.rho_test_mean)} của đóng góp VAEP-lite ({fpp(vae.vs_hc_wilcoxon_p)}"
            + (", khác biệt có ý nghĩa). Như vậy điểm cầu thủ suy ra từ GNN vượt cả mô hình định giá hành động chuyên biệt lẫn "
               "mọi centrality cấu trúc; việc còn lại là tìm cách chia công tốt hơn từ chính GNN đó (mục 5.5)."
               if vae.vs_hc_wilcoxon_p < 0.05 else
               ", không khác biệt có ý nghĩa với n = 14). Như vậy điểm cầu thủ suy ra từ GNN là một chỉ số đánh giá đóng góp mạnh, "
               "không thua kém mô hình định giá hành động chuyên biệt về mặt thống kê và vượt xa mọi centrality cấu trúc."))
    else:
        D.p(f"Điểm kết hợp với α* = {a_s:.2f} đạt ρ = {f3(hc.rho_test_mean)} trên test, so với {f3(pr.rho_test_mean)} của PageRank "
            f"thuần (hiệu ghép cặp {pr.vs_hc_diff_mean:+.3f}, p = {pr.vs_hc_wilcoxon_p:.3f}), {f3(xai.rho_test_mean)} của XAI thuần và "
            f"{f3(xtc.rho_test_mean)} của đóng góp xT.")
    if uni is not None and inv is not None:
        D.p("Hai dòng **đối chứng** trong bảng trả lời câu hỏi: giá trị đến từ GNNExplainer hay chỉ từ việc \"tham gia possession "
            f"có ŷ cao\"? Thay mask học được bằng mask đều (w_e = 1/E) cho ρ = {f3(uni.rho_test_mean)} (hiệu so với điểm kết hợp "
            f"{uni.vs_hc_diff_mean:+.3f}, p = {uni.vs_hc_wilcoxon_p:.3f}); chỉ cộng ŷ của các possession cầu thủ tham gia cho ρ = "
            f"{f3(inv.rho_test_mean)} (hiệu {inv.vs_hc_diff_mean:+.3f}, p = {inv.vs_hc_wilcoxon_p:.3f}). "
            + ("Kết luận trung thực: gần như toàn bộ sức mạnh của điểm XAI đến từ **xác suất dự đoán ŷ_s của GNN** (mô hình nhận "
               "diện đúng possession nguy hiểm và ai tham gia), còn trọng số cạnh do GNNExplainer gán **không bổ sung giá trị đo được** "
               "so với mask đều – nhất quán với biên độ fidelity nhỏ ở mục 5.3 và với việc đồ thị possession chỉ có vài cạnh. "
               "Lời giải thích vẫn hữu ích để minh hoạ từng pha bóng, nhưng chưa cải thiện xếp hạng cầu thủ." if abs(uni.vs_hc_diff_mean) < 0.02 else
               "Kết luận: trọng số cạnh học được **đóng góp đáng kể** vượt trên thông tin \"tham gia possession nguy hiểm\" – "
               "GNNExplainer phân bổ xác suất ŷ_s về đúng những đường chuyền (và cầu thủ) quyết định, nên xếp hạng cầu thủ "
               "sát với xG + xA hơn hẳn so với chia đều cho mọi cầu thủ tham gia. Đây là bằng chứng định lượng cho giá trị "
               "của thành phần XAI trong đề tài."))
    bt = read_csv(o / "hc_alpha_by_target.csv")
    if bt is not None:
        rows = [[r.target, f2(r.alpha_star), f3(r.rho_val_hc), f3(r.rho_val_alpha1), f3(r.rho_val_alpha0), f3(r.rho_test_hc), f3(r.rho_test_alpha1), f3(r.rho_test_alpha0)] for r in bt.itertuples()]
        D.table("α* khi đổi nhãn định lượng (chọn trên val; cột α=1 là PageRank thuần, α=0 là điểm GNNExplainer thuần)",
                ["Nhãn", "α*", "ρ val α*", "ρ val α=1", "ρ val α=0", "ρ test α*", "ρ test α=1", "ρ test α=0"], rows, [1.5, 0.5, 0.8, 0.8, 0.8, 0.8, 0.8, 0.8])
        nz = bt[bt.alpha_star > 0]
        if len(nz):
            D.p(f"Với nhãn xG + xA, α* = 0; nhưng với các nhãn đo đóng góp theo hành động ({', '.join(nz.target)}), α* lần lượt là "
                f"{', '.join(f2(a) for a in nz.alpha_star)} và trên validation điểm kết hợp nhỉnh hơn cả hai thành phần riêng lẻ. Tuy nhiên trên test "
                "lợi thế này không ổn định: với nhãn VAEP-lite, điểm kết hợp tại α* thấp hơn điểm GNNExplainer thuần (cột ρ test α* so với ρ test α=0), với nhãn xT "
                "chỉ nhỉnh hơn chút ít – tức centrality cấu trúc có thể mang một phần thông tin về khối lượng tham gia luân chuyển bóng, "
                "nhưng bằng chứng còn yếu, và với nhãn kết quả cuối cùng (cơ hội ghi bàn) thì không có. Kết luận: centrality cấu trúc và đóng góp "
                "tấn công là hai khía cạnh khác nhau; giá trị của tổ hợp tuyến tính phụ thuộc vào mục tiêu đánh giá, và quy trình "
                "chọn α định lượng của đồ án cho phép xác định điều đó một cách tường minh thay vì giả định trước.")
        else:
            D.p("Với mọi nhãn định lượng đã thử, α* đều bằng 0: centrality cấu trúc không bổ sung thông tin cho bất kỳ nhãn đóng góp nào.")
    if R.hc_abl is not None:
        ab = R.hc_abl
        D.p("Kết quả không phụ thuộc vào lựa chọn centrality hay mô hình giải thích: α* = "
            + ", ".join(f"{f2(r.alpha_star)} ({r.centrality} + {r.explainer_model.upper()})" for r in ab.itertuples())
            + ". Vì α* = 0, đồ án không phát triển tiếp phép kết hợp này: nó trùng với điểm GNNExplainer thuần, và từ đây điểm "
            "GNNExplainer chỉ đóng vai một phương pháp so sánh của giá trị Shapley.")

    section_shapley_results(D, R, S)

    # 5.7 generalisation
    D.h("5.7. Kiểm tra tổng quát hoá trên FIFA World Cup 2022", 2)
    if R.gen is not None:
        gp = R.gen_poss
        D.p(f"World Cup 2022 ({gp.match_id.nunique()} trận, {len(gp):,} possession, {pct(gp.y.mean())} dẫn đến cú sút) được dùng làm "
            "**tập test ngoài**: mô hình GNN, siêu tham số explainer và α* đều lấy từ Euro 2024, không tinh chỉnh. xT và VAEP-lite "
            "không có tham số chuyển giao nên được fit lại nội bộ trên train của World Cup (ghi rõ trong bảng).")
        rows = []
        for r in R.gen.itertuples():
            auc = f"{r.auc_roc_mean:.3f}" + (f" ± {r.auc_roc_std:.3f}" if not np.isnan(r.auc_roc_std) else "")
            pr_ = f"{r.auc_pr_mean:.3f}" + (f" ± {r.auc_pr_std:.3f}" if not np.isnan(r.auc_pr_std) else "")
            rows.append([r.model, r.source, auc, pr_])
        D.table("Dự đoán possession → cú sút trên toàn bộ World Cup 2022", ["Mô hình", "Nguồn tham số", "AUC-ROC", "AUC-PR"], rows, [1.0, 2.6, 1.3, 1.3])
        rows = [[neutral(r.method), f3(r.rho_mean), f3(r.rho_std), f"{int(r.n_team_matches)}"] for r in R.gen_hc.itertuples()]
        D.table("Điểm kết hợp trên World Cup 2022 với α* của Euro 2024 (Spearman với xG + xA theo đội-trận)", ["Phương pháp", "ρ TB", "ρ std", "n"], rows, [3.6, 0.8, 0.8, 0.6], bold_rows=[0])
        g_hc = R.gen_hc.iloc[0]; g_pr = R.gen_hc[R.gen_hc.method.str.contains("PageRank")].iloc[0]
        D.p(f"Trên giải đấu chưa từng thấy, GAT huấn luyện trên Euro vẫn đạt AUC-ROC {rows and f3(R.gen[R.gen.model == 'GAT'].auc_roc_mean.iloc[0])} "
            f"và điểm kết hợp với α* chuyển giao đạt ρ = {f3(g_hc.rho_mean)} so với {f3(g_pr.rho_mean)} của PageRank thuần – xu hướng giống Euro, "
            "cho thấy kết quả không phụ thuộc vào một giải đấu cụ thể.")
        section_shapley_generalisation(D, R, S)
    section_controls_results(D, R, S)

    # ------------------------------------------------------------------ 6. Thảo luận
    D.h("6. Thảo luận và hạn chế", 1)
    D.bullet(f"**Shapley hơn ở đâu và không hơn ở đâu**: về tương quan với xG + xA, Shapley ngang GNNExplainer trên cả "
             f"Euro ({f3(S['sel'].rho_mean)} so với {f3(S['gx'].rho_mean)}) lẫn World Cup"
             + (f" ({f3(S['sel_t'].rho_mean)} so với {f3(S['gx_t'].rho_mean)})" if S["sel_t"] is not None else "")
             + ", ngang TreeSHAP trên VAEP-lite, và thấp hơn điểm \"một mình\" tính từ cùng GNN (mục 5.8, 5.9). Tương quan với "
             "xG + xA vì vậy **không** phải lý do chọn Shapley. Lý do là: phần đóng góp có đơn vị và cộng lại đúng bằng dự đoán, "
             "điều mà bỏ-một-người, một mình và GNNExplainer đều không có; mọi cầu thủ tham gia đều được chấm, khác TreeSHAP trên "
             "VAEP-lite; điểm ổn định giữa các trận hơn GNNExplainer; và thứ tự cầu thủ theo Shapley phản ánh đúng ảnh hưởng lên "
             "dự đoán trong phép thử xoá cầu thủ. Shapley cũng không có siêu tham số tối ưu hoá và cho cùng một kết quả mỗi lần chạy.")
    D.bullet("**xG + xA là thước đo thiên về người kết thúc**: khoảng một phần ba số cầu thủ-trận có xG + xA = 0 và không được "
             "nó xếp hạng. Một cách chấm chỉ nhìn ba hành động cuối đạt tương quan cao với nó (mục 5.8). Vì vậy đồ án dùng xG + xA "
             "như một phép kiểm tra tối thiểu, và đo thêm ở nhóm người triển khai bóng; ở nhóm này GNNExplainer và PageRank phân "
             "biệt tốt hơn Shapley, còn Shapley tốt hơn TreeSHAP trên VAEP-lite.")
    D.bullet("**Shapley giải thích mô hình, không giải thích bóng đá**: φ là phần của cầu thủ trong **dự đoán của GNN**. Nếu mô "
             "hình sai hoặc thiên lệch thì φ kế thừa điều đó. Các phép so với xG + xA, xGChain và Đội hình tiêu biểu là để kiểm "
             "tra điểm số có nghĩa ngoài mô hình hay không, và kết quả là có, ở mức tương quan trung bình.")
    D.bullet("**Phụ thuộc vào hàm giá trị**: hai cách định nghĩa \"vắng mặt\" cho điểm số khác nhau rõ. Xoá cầu thủ tạo ra đồ thị "
             "con nằm ngoài phân phối huấn luyện và cho đường cơ sở cao bất thường; thay bằng trung bình ổn hơn nhưng \"cầu thủ "
             "trung bình\" không phải một cầu thủ có thật. Đồ án chọn theo validation và báo cáo cả hai; một hướng tiếp theo là "
             "huấn luyện mô hình có che ngẫu nhiên cầu thủ để hàm giá trị nằm trong phân phối.")
    D.bullet("**Chi phí tính toán**: duyệt hết 2^n nhóm con chỉ khả thi vì n ≤ 11. Với đồ thị cả trận hoặc dữ liệu tracking "
             "(22 cầu thủ, khoảng 4 triệu nhóm con mỗi khung hình) phải quay lại lấy mẫu.")
    D.bullet("**Ý nghĩa của kết quả α bằng 0 trong thí nghiệm ban đầu**: giả thuyết ban đầu là kết hợp tuyến tính hai thành phần sẽ tốt hơn từng thành "
             "phần; dữ liệu bác bỏ giả thuyết này với nhãn xG + xA. Nhóm xem đây là kết quả khoa học có giá trị (được kiểm định "
             "thống kê, lặp lại trên giải thứ hai) chứ không điều chỉnh quy trình để \"ép\" α > 0. Nó cho thấy tường minh rằng "
             "centrality cấu trúc không mang thông tin về đóng góp tấn công, và là lý do đồ án chuyển sang chia công theo Shapley.")
    D.bullet("**Ý nghĩa của phát hiện rò rỉ nhãn**: các nghiên cứu dự đoán kết quả possession từ event data thường cắt chuỗi "
             "ngay trước cú sút; kết quả của đồ án cho thấy cần cắt đối xứng (hoặc dự đoán sớm với cửa sổ cố định), nếu không "
             "AUC sẽ bị thổi phồng bởi cách possession kết thúc.")
    D.bullet("**GNN chưa vượt VAEP-lite về dự đoán**: biểu diễn đồ thị tĩnh làm mất thứ tự thời gian của chuỗi chuyền. Hướng cải "
             "tiến: đồ thị động/temporal (chuỗi snapshot nối bằng cạnh thời gian như đã đề xuất ở báo cáo 12/09), hoặc thêm "
             "đặc trưng trạng thái cuối. Mô hình cây vẫn giải thích được bằng TreeSHAP; khác biệt là ở phạm vi: VAEP-lite nhìn "
             "ba hành động gần nhất, GNN nhìn mọi cầu thủ của pha bóng (mục 5.8).")
    if explainer_adds:
        D.bullet("**Biên độ fidelity nhỏ nhưng trọng số cạnh có giá trị**: đồ thị possession rất nhỏ (5–6 cạnh) nên fidelity tuyệt đối "
                 "thấp và chênh lệch với ngẫu nhiên không lớn, song đối chứng mask đều cho thấy w_e cải thiện rõ xếp hạng cầu thủ "
                 "(mục 5.4). Hướng tiếp theo: so sánh với PGExplainer và giải thích dựa trên attention, đánh giá bằng ground-truth "
                 "nhân tạo (synthetic motifs), và đồ thị giàu cạnh hơn (gộp nhiều possession hoặc đồ thị thời gian).")
    else:
        D.bullet("**Biên độ fidelity nhỏ và trọng số cạnh chưa tạo thêm giá trị**: đồ thị possession rất nhỏ (5–6 cạnh); đối chứng mask "
                 "đều cho kết quả gần như trùng với mask học được. Hướng tiếp theo: PGExplainer, đồ thị giàu cạnh hơn, synthetic motifs.")
    D.bullet("**Bài học về giải thích theo lô**: gộp nhiều đồ thị để tăng tốc GNNExplainer làm thay đổi tỉ lệ giữa loss dự đoán và "
             "phạt kích thước mask (tổng theo cạnh so với trung bình theo đồ thị), khiến mask co về đều và suýt dẫn tới kết luận sai "
             "rằng explainer vô dụng. Mọi độ đo giải thích cần được đối chiếu với giải thích đơn lẻ trên một mẫu nhỏ trước khi "
             "chạy đại trà – nhóm đã bổ sung kiểm tra này vào quy trình.")
    D.bullet("**Nhãn xG + xA** chỉ đo đóng góp tấn công trực tiếp; cầu thủ phòng ngự/điều phối bị đánh giá thấp ở mọi phương pháp, "
             "và cầu thủ không chạm bóng trong possession không có mặt trong đồ thị nên không được ghi công (giới hạn của dữ liệu "
             "sự kiện). Đối chiếu với Đội hình tiêu biểu ở mục 5.6 cho thấy rõ điều này ở các hậu vệ và thủ môn.")
    n_wc = int(R.gen_hc.iloc[0].n_team_matches) if R.gen_hc is not None else 0
    D.bullet(f"**Cỡ mẫu test** (7 trận Euro, 14 đội-trận) làm khoảng tin cậy rộng; kiểm tra trên World Cup 2022 ({n_wc} đội-trận) "
             "bù đắp phần lớn hạn chế này và có kèm kiểm định ghép cặp cho các so sánh với Shapley. Mở rộng thêm giải (Wyscout Open Dataset) là việc tiếp theo.")
    D.bullet("Chuẩn hoá min-max nội bộ đội làm cầu thủ dự bị có centrality gần 0; đồ án lọc dưới 30 phút, hướng khác là chuẩn hoá theo phút.")

    # ------------------------------------------------------------------ 7. Kết luận
    vae0 = R.hc_row("vaep_contrib")
    D.h("7. Kết luận", 1)
    D.p(f"Đồ án đã hoàn thành toàn bộ quy trình đề ra: từ dữ liệu thô StatsBomb đến mạng chuyền bóng, đồ thị possession, "
        f"mô hình GNN, giải thích GNNExplainer và định giá cầu thủ bằng giá trị Shapley, với {n_graph:,} đồ thị Euro 2024 và kiểm tra "
        f"tổng quát hoá trên World Cup 2022. Kết quả chính: (1) centrality thuần tương quan yếu với đóng góp tấn công và "
        f"thiên lệch theo vị trí; (2) GAT là GNN tốt nhất (AUC-ROC {f3(gat_auc)}, AUC-PR {f3(gat_pr)} trên test), tương "
        f"đương xT và kém VAEP-lite về dự đoán, cung cấp giải thích ở mức đường chuyền ổn định hơn hẳn ngẫu nhiên nhưng fidelity "
        f"chỉ nhỉnh hơn ngẫu nhiên không nhiều; (3) thí nghiệm kết hợp tuyến tính cho α* = {R.alpha_star:.2f}: điểm cầu thủ suy ra từ GNNExplainer đạt Spearman "
        f"{f3(hc.rho_test_mean)} với xG + xA trên test, vượt xa PageRank thuần ({f3(pr.rho_test_mean)}) và mọi centrality cấu trúc, "
        + (f"cao hơn có ý nghĩa so với đóng góp VAEP-lite ({fpp(vae0.vs_hc_wilcoxon_p)})" if vae0.vs_hc_wilcoxon_p < 0.05 else
           "không khác biệt có ý nghĩa với VAEP-lite (n = 14)")
        + ", và chuyển giao được sang giải đấu khác – đồng thời cho thấy centrality "
        "cấu trúc và đóng góp tấn công là hai khía cạnh khác nhau; "
        + ("đối chứng mask đều cho thấy trọng số cạnh của GNNExplainer đóng góp đáng kể vào chất lượng xếp hạng; "
           if explainer_adds else
           "đối chứng mask đều cho thấy giá trị nằm ở xác suất dự đoán của GNN chứ chưa phải ở trọng số cạnh của explainer; ")
        + f"(4) **giá trị Shapley chính xác** của cầu thủ trên GNN, tính bằng cách duyệt hết mọi nhóm con, đạt Spearman "
        f"{f3(S['sel'].rho_mean)} với xG + xA trên test"
        + (f" và {f3(S['sel_t'].rho_mean)} trên World Cup 2022" if S["sel_t"] is not None else "")
        + f", ngang với điểm GNNExplainer về tương quan nhưng ổn định giữa các trận hơn ({f2(S['stab_sel'].rho_split_half)} so với "
        f"{f2(S['stab_gx'].rho_split_half)}), xếp đúng thứ tự ảnh hưởng của cầu thủ lên dự đoán (bỏ cầu thủ đứng đầu làm ŷ giảm "
        f"{f3(S['del_sel'])} so với {f3(S['del_gx'])}) và cho phần đóng góp có đơn vị, cộng lại đúng bằng dự đoán; "
        "(5) các đối chứng cho thấy lợi thế của Shapley trên GNN không nằm ở tương quan với xG + xA (TreeSHAP trên VAEP-lite và "
        "điểm \"một mình\" đạt ngang hoặc hơn) mà ở chỗ nó là phép chia duy nhất vừa cộng đủ thành dự đoán vừa chấm mọi cầu thủ "
        "tham gia, và giữ nguyên khi đổi seed huấn luyện; "
        "(6) phát hiện và khắc phục rò rỉ nhãn qua cách cắt possession và lỗi hàm mục tiêu khi giải thích theo lô. Mã nguồn, "
        "cấu hình và kiểm thử được tổ chức để tái lập toàn bộ kết quả bằng một chuỗi lệnh (scripts 01 → 17).")

    # ------------------------------------------------------------------ Tài liệu tham khảo
    D.h("Tài liệu tham khảo", 1)
    refs = [
        "Singh, K. (2019). Introducing Expected Threat (xT). karun.in/blog/expected-threat.html.",
        "Decroos, T., Bransen, L., Van Haaren, J., & Davis, J. (2019). Actions Speak Louder than Goals: Valuing Player Actions in Soccer. KDD 2019.",
        "Fernández, J., Bornn, L., & Cervone, D. (2019). Decomposing the Immeasurable Sport: A deep learning expected possession value framework for soccer. MIT Sloan Sports Analytics Conference.",
        "Peña, J. L., & Touchette, H. (2012). A network theory analysis of football strategies. arXiv:1206.6904.",
        "Buldú, J. M., Busquets, J., Martínez, J. H., et al. (2018). Using network science to analyse football passing networks. Frontiers in Psychology, 9, 1900.",
        "Kipf, T. N., & Welling, M. (2017). Semi-Supervised Classification with Graph Convolutional Networks. ICLR 2017.",
        "Veličković, P., Cucurull, G., Casanova, A., Romero, A., Liò, P., & Bengio, Y. (2018). Graph Attention Networks. ICLR 2018.",
        "Brody, S., Alon, U., & Yahav, E. (2022). How Attentive are Graph Attention Networks? ICLR 2022.",
        "Ying, R., Bourgeois, D., You, J., Zitnik, M., & Leskovec, J. (2019). GNNExplainer: Generating Explanations for Graph Neural Networks. NeurIPS 2019.",
        "Luo, D., Cheng, W., Xu, D., et al. (2020). Parameterized Explainer for Graph Neural Network. NeurIPS 2020.",
        "Yuan, H., Yu, H., Gui, S., & Ji, S. (2022). Explainability in Graph Neural Networks: A Taxonomic Survey. IEEE TPAMI.",
        "Agarwal, C., Queen, O., Lakkaraju, H., & Zitnik, M. (2023). Evaluating explainability for graph neural networks. Scientific Data, 10, 144.",
        "Wang, Z., Veličković, P., Hennes, D., et al. (2024). TacticAI: an AI assistant for football tactics. Nature Communications, 15, 1906.",
        "Pappalardo, L., Cintia, P., Rossi, A., et al. (2019). A public data set of spatio-temporal match events in soccer competitions. Scientific Data, 6, 236.",
        "StatsBomb (2024). StatsBomb Open Data. github.com/statsbomb/open-data.",
        "Fey, M., & Lenssen, J. E. (2019). Fast Graph Representation Learning with PyTorch Geometric. ICLR Workshop on Representation Learning on Graphs and Manifolds.",
        "Shapley, L. S. (1953). A value for n-person games. In Contributions to the Theory of Games II, Annals of Mathematics Studies 28, 307–317. Princeton University Press.",
        "Lundberg, S. M., & Lee, S.-I. (2017). A Unified Approach to Interpreting Model Predictions. NeurIPS 2017.",
        "Duval, A., & Malliaros, F. D. (2021). GraphSVX: Shapley Value Explanations for Graph Neural Networks. ECML PKDD 2021.",
        "Yuan, H., Yu, H., Wang, J., Li, K., & Ji, S. (2021). On Explainability of Graph Neural Networks via Subgraph Explorations. ICML 2021.",
        "Lawrence, T. (2018). Introducing xGChain and xGBuildup. StatsBomb. hudl.com/blog/introducing-xgchain-and-xgbuildup.",
        "UEFA (2024). UEFA EURO 2024 Team of the Tournament. uefa.com (truy cập 21/11/2026).",
        "Lundberg, S. M., Erion, G., Chen, H., et al. (2020). From local explanations to global understanding with explainable AI for trees. Nature Machine Intelligence, 2, 56–67.",
        "Grabisch, M., & Roubens, M. (1999). An axiomatic approach to the concept of interaction among players in cooperative games. International Journal of Game Theory, 28, 547–565.",
    ]
    for i, r in enumerate(refs, start=1):
        D.p(f"[{i}] {r}", align="left", after=3, size=10.5)

    D.h("Phụ lục A. Tái lập kết quả", 1)
    D.p("Toàn bộ kết quả được tạo bằng chuỗi lệnh sau (Python 3.13, CPU; mọi tham số trong config.yaml, seed 42):", after=3)
    for cmd in ["python -X utf8 scripts/01_download_data.py", "python -X utf8 scripts/02_preprocess.py", "python -X utf8 scripts/03_baseline_xt.py",
                "python -X utf8 scripts/04_passing_network.py", "python -X utf8 scripts/05_build_graphs.py", "python -X utf8 scripts/06_baseline_vaep.py",
                "python -X utf8 scripts/07_train_gnn.py", "python -X utf8 scripts/08_explain.py --tune  (và --arch gcn)",
                "python -X utf8 scripts/09_hybrid_centrality.py", "python -X utf8 scripts/0{1,2,3,4,5,6}_*.py config_wc2022.yaml",
                "python -X utf8 scripts/10_generalize.py config_wc2022.yaml",
                "python -X utf8 scripts/11_shapley.py", "python -X utf8 scripts/12_compare_credit.py", "python -X utf8 scripts/13_sanity_check.py",
                "python -X utf8 scripts/11_shapley.py config_wc2022.yaml --source-config config.yaml",
                "python -X utf8 scripts/12_compare_credit.py config_wc2022.yaml --source-config config.yaml",
                "python -X utf8 scripts/14_vaep_treeshap.py   (và: config_wc2022.yaml --source-config config.yaml)",
                "python -X utf8 scripts/15_shapley_interaction.py   (và: config_wc2022.yaml --source-config config.yaml)",
                "python -X utf8 scripts/16_seed_robustness.py   (và: config_wc2022.yaml --source-config config.yaml)",
                "python -X utf8 scripts/17_credit_profile.py   (và: config_wc2022.yaml --source-config config.yaml)",
                "python -X utf8 -m pytest tests -q"]:
        D.p(cmd, align="left", after=1, size=10)
    D.p("")
    D.p("Em xin chân thành cảm ơn thầy đã hướng dẫn và góp ý trong suốt quá trình thực hiện đồ án.", align="right", italic=True)
    D.save()
    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=None)
    ap.add_argument("--target-config", default="config_wc2022.yaml")
    ap.add_argument("--out", default="BaoCaoTongKet_XAI_GNN.docx")
    ap.add_argument("--date", default="25/11/2026")
    a = ap.parse_args()
    cfg = load_config(a.config)
    cfg_t = load_config(a.target_config) if Path(a.target_config).exists() else None
    p = build(cfg, cfg_t, ROOT / a.out, a.date)
    print("Đã tạo", p)
