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
        p.paragraph_format.keep_with_next = True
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
        cap.paragraph_format.keep_together = True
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
        # ---- mất thông tin khi gộp (bước 20) và biến thể đồ thị giữ trình tự (bước 21) ----
        il, sq = o / "info_loss", o / "sequence"
        self.il_dir, self.sq_dir = il, sq
        self.il_sum = read_csv(il / "collapse_summary.csv")
        self.il_dist = read_csv(il / "collapse_distribution.csv")
        self.il_level = read_csv(il / "auc_by_level.csv")
        self.il_len = read_csv(il / "auc_by_length.csv")
        self.il_diag = read_csv(il / "end_state_diagnostic.csv")
        self.il_tests = json.load(open(il / "summary.json", encoding="utf-8"))["gap_tests"] if (il / "summary.json").exists() else None
        self.sq_cmp = read_csv(sq / "comparison.csv")
        self.sq_len = read_csv(sq / "comparison_by_length.csv")
        self.sq_agree = read_csv(sq / "shapley_agreement.csv")
        self.sq_qual = read_csv(sq / "shapley_quality.csv")
        self.sq_conc = read_csv(sq / "shapley_concentration.csv")
        self.sq_stats = read_csv(sq / "graph_stats.csv")
        self.sq_sel = json.load(open(sq / "selection.json", encoding="utf-8")) if (sq / "selection.json").exists() else None
        # ---- so sánh phương pháp giải thích (bước 22) và giá trị của điểm cầu thủ (bước 23), World Cup 2022 ----
        js = lambda q: json.load(open(q, encoding="utf-8")) if q.exists() else None
        xb, iv = (self.out_t / "explainer_benchmark", self.out_t / "indicator_value") if self.out_t else (o / "_", o / "_")
        self.xb = read_csv(xb / "benchmark.csv"); self.xb_edges = read_csv(xb / "benchmark_edges.csv")
        self.xb_stab = read_csv(xb / "benchmark_stability.csv"); self.xb_tune = read_csv(xb / "tune_node_mask.csv")
        self.xb_scores, self.xb_info, self.xb_stab_info = js(xb / "scores_info.json"), js(xb / "report_info.json"), js(xb / "stability_info.json")
        self.iv_disc = read_csv(iv / "discrimination.csv"); self.iv_ind = read_csv(iv / "independence.csv")
        self.iv_fc = read_csv(iv / "forecast.csv"); self.iv_info = js(iv / "info.json")
        xc = self.out_t / "extra_comparators" if self.out_t else o / "_"
        self.xc_pl, self.xc_rb = read_csv(xc / "player_level.csv"), read_csv(xc / "restricted_benchmark.csv")
        self.xc_same, self.xc_info = read_csv(xc / "gstarx_same_value_function.csv"), js(xc / "info.json")
        self.xb_seeds = {k: read_csv(self.out_t / f"explainer_benchmark_seed{k}" / "benchmark.csv") for k in (43, 44)} if self.out_t else {}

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


# Các công bố gần với đề tài (tra cứu và đọc ngày 30/11/2026). Cột: công bố, dữ liệu, mô hình và cách dựng đồ thị,
# cách ghi công cho cầu thủ, điểm khác với đồ án. Chỉ ghi những gì đọc được trong bài; hai dòng cuối là phương pháp
# Shapley cho GNN nói chung (không phải bóng đá).
RELATED_WORK = [
    ["Hiller (2015); Auer & Hiller (2015)", "Bundesliga 2012/13",
     "Không có mô hình dự đoán. Trò chơi đội (team games), giá trị của nhóm cầu thủ lấy từ kết quả trận",
     "Giá trị Shapley của cầu thủ, theo mùa",
     "Không ở mức pha bóng; không dùng mạng chuyền bóng hay GNN"],
    ["Cefis, Metulini & Carpita (2026)", "Serie A 2022/23, 8.421 pha dứt điểm (WhoScored, Understat)",
     "XGBoost dự đoán khả năng ghi bàn của pha bóng; không dựng đồ thị cho mô hình, mạng chuyền bóng chỉ dùng để chọn nhóm",
     "Shapley giới hạn (PRSV): chỉ xét các nhóm tương thích với nhóm đã quan sát; hàm giá trị là dự đoán của XGBoost",
     "Gần đề tài nhất về cách chia công. Bài ghi “global efficiency no longer holds in general”, tức các phần không còn chắc cộng đủ. Khác: mô hình bảng thay cho GNN; chỉ xét pha có sút; không duyệt mọi nhóm con; kiểm chứng bằng "
     "Spearman với xGChain (0,38 và 0,42, trang 15) và bootstrap cho sai số ước lượng; không có phép thử xoá, không so với phương pháp giải thích khác"],
    ["Dick, Tavakol & Brefeld (2021)", "Tracking của DFL, Bundesliga 2017/18, 54 trận",
     "Mạng đồ thị hồi quy: đỉnh là 22 cầu thủ và bóng, mỗi bước thời gian một đồ thị nên giữ được trình tự; dự đoán pha bóng có thành công không",
     "Điểm của một hành động là mức thay đổi của hàm giá trị trước và sau hành động",
     "Cần dữ liệu tracking; không chia dự đoán cho mọi cầu thủ tham gia; không dùng Shapley"],
    ["Wang et al. (2024), TacticAI", "7.176 quả phạt góc Premier League 2020/21 (Liverpool FC)",
     "GATv2 trên đồ thị 22 cầu thủ nối đầy đủ, dựng từ một khung hình lúc đá phạt góc; dự đoán người nhận bóng và có sút hay không",
     "Không ghi công cho cầu thủ",
     "Khác bài toán (phạt góc, tracking); không có bước giải thích định lượng"],
    ["Bekkers & Sahasrabudhe (2023)", "Tracking 632 trận MLS, NWSL và đội tuyển; 20.863 khung hình",
     "GNN, mỗi khung hình một đồ thị; dự đoán phản công có thành công không",
     "Permutation feature importance trên đặc trưng đỉnh",
     "Giải thích ở mức đặc trưng, không ở mức cầu thủ; cần tracking"],
    ["Jiang, Cai & Kyrillidis (2025), GoalNet", "StatsBomb Open Data, Premier League 2015/16, 380 trận",
     "GCN, GAT, Graph Transformer; mỗi sự kiện một đồ thị kèm các sự kiện liền trước; dự đoán ΔxT",
     "Chia ΔxT dự đoán theo độ lớn vector nhúng của từng đỉnh",
     "Cùng loại dữ liệu sự kiện. Khác: phép chia là quy ước, không có cơ sở tiên đề và không kiểm chứng bằng xoá cầu thủ"],
    ["Arcara, Baiocchi & Petrilli (2025), SoccerAI (trang dự án của ĐH Bologna, chưa bình duyệt)", "Tracking và sự kiện World Cup 2022 (PFF), 64 trận",
     "GNN (GCN, GATv2, GINE, GPS…) kết hợp mạng hồi quy trên chuỗi khung hình; đồ thị hai phía giữa cầu thủ hai đội; dự đoán có dẫn đến cú sút không",
     "GNNExplainer, mục tiêu ghi là “quantify each player's contribution”",
     "Gần nhất về bài toán và mô hình. Trên trang, phần giải thích chỉ có hình minh hoạ, không có độ đo nào chấm lời giải thích; không dùng Shapley; cần tracking"],
    ["Zúñiga-Leyton, Cornejo, Díaz et al. (2026), Scientific Reports 16:19808", "7 trận của Argentina ở World Cup 2022",
     "Không có mô hình học máy; mạng đường chuyền thành công của cả trận kết hợp điểm cá nhân",
     "Bốn độ đo dựa trên giá trị Shapley; giá trị của nhóm do tác giả định nghĩa từ đường chuyền và điểm cá nhân",
     "Shapley trên mạng chuyền bóng nhưng ở mức trận và không giải thích mô hình nào; không có phép thử xoá"],
    ["Schmid, Schöpf & Kolbinger (2025), Int. J. Computer Science in Sport 24(1)", "Tracking NBA (bóng rổ)",
     "GNN có chú ý, dự đoán chất lượng cú ném", "GNNExplainer cho độ quan trọng của đặc trưng đỉnh",
     "Bóng rổ; không chia công cho cầu thủ; không chấm lời giải thích bằng độ đo"],
    ["Zhang, Liu, Shah & Sun (2022), GStarX", "Bộ dữ liệu chuẩn về đồ thị (không phải bóng đá)", "GNN bất kỳ",
     "Giá trị HN (có xét cấu trúc đồ thị) thay cho Shapley: “the Shapley value is a non-ideal choice for graph data because it is by definition not structure-aware”",
     "Phản biện trực tiếp việc dùng Shapley cho đồ thị; đồ án cài lại để so (mục 5.14)"],
    ["Duval & Malliaros (2021), GraphSVX; Yuan et al. (2021), SubgraphX; Akkas & Azad (2024), GNNShap",
     "Bộ dữ liệu chuẩn về đồ thị (không phải bóng đá)", "GNN bất kỳ",
     "Shapley của đỉnh, cạnh hoặc đồ thị con, tính XẤP XỈ (lấy mẫu nhóm con, tìm kiếm cây Monte Carlo)",
     "Đồ thị lớn nên phải xấp xỉ; ở đồ án mỗi pha bóng có nhiều nhất 11 cầu thủ nên duyệt hết được"],
]


def section_related_work(D, heading: str | None = "2.5. Các công bố gần với đề tài và điểm khác của đồ án", who: str = "Đồ án"):
    """Bảng định vị so với công bố quốc tế. ``who``: chủ ngữ của câu văn ("Đồ án" trong báo cáo tổng kết, "Em" trong báo cáo tiến độ)."""
    if heading:
        D.h(heading, 2)
    D.p(f"{who} tra cứu các công bố quốc tế theo ba nhóm: (i) GNN trên dữ liệu bóng đá, (ii) giá trị Shapley để đánh giá cầu thủ bóng "
        "đá, (iii) giá trị Shapley để giải thích GNN nói chung. Bảng dưới chỉ ghi những bài đã đọc được nội dung (tra nhiều lượt trong các ngày 30/11 và 01/12/2026), "
        "và ghi theo đúng điều bài báo viết; riêng hai bài của Hiller chỉ đọc được phần tóm tắt và phần mô tả lại trong Cefis et al. (2026).")
    D.table("Các công bố gần với đề tài nhất và điểm khác của đồ án",
            ["Công bố", "Dữ liệu", "Mô hình và cách dựng đồ thị", "Ghi công cho cầu thủ", "Khác với đồ án"],
            RELATED_WORK + [["Đồ án này", "StatsBomb Open Data: Euro 2024 (huấn luyện), World Cup 2022 (kiểm thử ngoài)",
                             "GATv2 trên đồ thị chuyền bóng của từng pha bóng; dự đoán pha bóng có dẫn đến cú sút không",
                             "Shapley CHÍNH XÁC của mọi cầu thủ tham gia (duyệt hết 2^n nhóm con); hàm giá trị là dự đoán của chính GNN",
                             "–"]],
            [1.25, 1.15, 1.6, 1.45, 1.55], aligns=["left"] * 5, size=8.5, bold_rows=[len(RELATED_WORK)])
    D.p("Từng thành phần của đồ án đều đã có trong tài liệu: GNN trên dữ liệu bóng đá (TacticAI, Bekkers & Sahasrabudhe, GoalNet), "
        "giá trị Shapley cho cầu thủ bóng đá (Hiller; Cefis et al.; Zúñiga-Leyton et al.), GNNExplainer cho GNN trong thể thao (SoccerAI, Schmid et al.), và giá trị Shapley để giải thích GNN (GraphSVX, SubgraphX, "
        f"GNNShap). Trong các bài {who.lower()} tìm và đọc được, **chưa có bài nào kết hợp cả ba điều sau**: mô hình là GNN trên đồ thị "
        "chuyền bóng của từng pha bóng; hàm giá trị của trò chơi hợp tác là chính dự đoán của GNN đó (tức Shapley được dùng để giải "
        "thích mô hình); và giá trị Shapley được tính chính xác cho mọi cầu thủ tham gia, kèm kiểm chứng bằng phép thử xoá, độ ổn "
        "định và giải đấu ngoài. Bài gần nhất là Cefis et al. (2026): cùng ý tưởng chia công của một pha dứt điểm bằng Shapley với "
        "hàm giá trị lấy từ một mô hình học máy, nhưng mô hình là XGBoost trên đặc trưng bảng, và các nhóm con được giới hạn theo "
        "mạng chuyền bóng thay vì duyệt hết. Đây là nhận định trong phạm vi tra cứu được, không phải khẳng định rằng chưa ai làm; "
        "một bài năm 2025 dùng GAT trên mạng chuyền bóng để dự đoán kết quả trận chỉ đọc được phần tóm tắt nên không đưa vào bảng. Hai bài khác đã mở xem và thấy "
        "không trùng: khung học tăng cường với GNN của Scientific Reports (2026, s41598-026-50061-9) chỉ báo cáo đóng góp “Shapley-like” theo vai trò trên 7 trận; bài định giá "
        "phòng ngự bằng GNN (arXiv:2512.10355) chia công theo quy tắc, không dùng Shapley. Ngoài bóng đá, MVP-Shapley (Sun et al., 2025, arXiv:2506.04602) dùng mô hình thắng – thua đã học làm "
        "hàm giá trị Shapley cho bóng rổ; mô hình trên đặc trưng thống kê, không phải GNN.")
    D.p(f"**Nếu đã có bài làm thì chứng minh thế nào.** Không so được số trực tiếp với các công bố trên vì khác dữ liệu, khác nhãn và khác mục đích. {who} chứng minh bằng hai cách: "
        "(i) đặt phương pháp giải thích mà họ dùng (GNNExplainer, và ý tưởng giới hạn nhóm của Cefis et al., cùng GStarX) lên **cùng một GNN và cùng dữ liệu** rồi chấm bằng cùng độ đo "
        "(mục 5.14); (ii) chỉ ra tính chất mà họ không có: với Cefis et al. là tính cộng đủ.")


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
        f"khi đo bằng hàm \"xoá cầu thủ\" (ngẫu nhiên {f3(del_value(dl, 'random', 1, 'remove'))}). Hai điểm cần nói rõ: ở bảng này GNNExplainer "
        "được quy từ trọng số cạnh, và mức giảm đo trên xác suất có sút trong khi với ŷ < 0,5 GNNExplainer giải thích lớp \"không sút\"; mục 5.14 làm lại "
        "phép so với cả bản mặt nạ đỉnh, đúng lớp được dự đoán, trên toàn bộ đường cong và cả 64 trận World Cup.")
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
            f"{pct(v.share_nonfinisher)} tổng điểm (Shapley: {pct(me.share_nonfinisher)}). Trong ba cách chấm tính từ bảng v(S), chỉ Shapley "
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
    D.p("Trong các cách chấm của bảng này, Shapley là cách có **cả hai** điều sau cùng lúc. (Integrated Gradients, không có trong bảng, cũng cộng đủ; so sánh ở mục 5.14.)")
    D.bullet(f"**Là một phép chia đúng nghĩa.** Tổng điểm các cầu thủ của một possession bằng đúng ŷ − v(∅). Điểm \"một mình\" cộng lại "
             f"thành {pct(so.sum_ratio)} dự đoán, tức đếm trùng phần công chung; điểm bỏ-một-người chỉ cộng được {pct(lo.sum_ratio)}, "
             "tức bỏ sót phần công mà nhiều người cùng thay nhau gánh được. Trọng số GNNExplainer chuẩn hoá cho tổng bằng 1 và "
             "không mang đơn vị; PageRank, xT, xGChain không chia dự đoán nào.")
    D.bullet(f"**Không có cột nào xuống mức kém nhất.** Shapley vẫn thua ở cột triển khai bóng và không đứng đầu cột nào, nhưng mỗi cách chấm còn lại đều có ít nhất một cột yếu rõ: bỏ-một-người có ρ xG + xA "
             f"{f3(lo.rho_xg_xa)} và độ ổn định {f2(lo.stability)}; GNNExplainer có độ ổn định {f2(gx.stability)} "
             f"(thấp hơn Shapley, CI của hiệu [{gx.d_stability_ci_low:+.2f}, {gx.d_stability_ci_high:+.2f}]) và khi bỏ cầu thủ đứng đầu "
             f"theo trọng số cạnh quy về cầu thủ thì ŷ chỉ giảm {f3(gx.deletion_drop)}, ngang chọn ngẫu nhiên ({f3(main.deletion_random.iloc[0])}; bản mặt nạ đỉnh ở mục 5.14 tốt hơn hẳn); TreeSHAP "
             f"trên VAEP-lite để {pct(g(vsel).zero_share)} cầu thủ tham gia nhận 0; xGChain có độ ổn định {f2(ch.stability)}; "
             f"PageRank có ρ xG + xA {f3(pr_.rho_xg_xa)}.")
    D.p(f"Kết quả của hai đầu mút cũng cho biết **vì sao phải xét mọi nhóm con**. Phép che bỏ-một-người là cách giải thích trực "
        f"tiếp nhất, nhưng điểm cầu thủ suy ra từ nó kém hẳn (ρ {f3(lo.rho_xg_xa)}, ổn định {f2(lo.stability)}): khi cả đội có mặt, "
        "bỏ một người kết thúc ít làm đổi dự đoán vì người còn lại vẫn cho thấy bóng đã vào vùng nguy hiểm (mục 5.10 đo trực "
        "tiếp hiện tượng này). Điểm \"một mình\" thì đo từng người khi không có ai khác, nên không thể hiện được việc hai cầu thủ "
        "trùng vai. Giá trị Shapley lấy trung bình qua mọi kích thước nhóm; trong ba cách chấm từ cùng bảng v(S), chỉ nó giữ được tổng.")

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
# Mất thông tin khi gộp pha bóng thành đồ thị (bước 20) và biến thể đồ thị giữ trình tự (bước 21)
# =============================================================================
def ci0(lo, hi, d=3) -> str:
    """Khoảng tin cậy của một giá trị (không phải hiệu): không ghi dấu cộng."""
    return f"[{lo:.{d}f}; {hi:.{d}f}]"


def ci(lo, hi, d=3) -> str:
    return f"[{lo:+.{d}f}; {hi:+.{d}f}]"


def section_info_loss(D, R, heading="5.12. Đồ thị possession làm mất thông tin gì", who="Đồ án", level=2):
    """Bước 20. ``who``: chủ ngữ ("Đồ án" trong báo cáo tổng kết, "Em" trong báo cáo tiến độ)."""
    if R.il_sum is None:
        return
    if heading:
        D.h(heading, level)
    ref = (lambda x: f"mục {x}") if who == "Đồ án" else (lambda x: f"mục {x} của báo cáo tổng kết")
    S_ = R.il_sum.set_index("dataset")
    e, w = S_.loc["Euro 2024 (mọi split)"], S_.loc["World Cup 2022"]
    D.p("Đồ thị possession gộp các đường chuyền giữa cùng một cặp **có hướng** thành một cạnh. Với chuỗi A chuyền cho B, B chuyền "
        "lại cho A, A chuyền cho B lần nữa, đồ thị có **2 cạnh**: A→B (tỉ trọng 2/3, đặc trưng là trung bình của hai đường chuyền) "
        f"và B→A (tỉ trọng 1/3); thứ tự của ba đường chuyền không còn. {who} đếm lại trên chuỗi đường chuyền gốc của mọi possession "
        "(không huấn luyện gì) và chia thành ba mức loại trừ nhau: **không lặp** (mỗi cầu thủ chuyền nhiều nhất một lần, không có gì "
        "bị gộp); **lặp người chuyền** (có cầu thủ chuyền từ hai lần nhưng không cặp có hướng nào lặp lại: không cạnh nào bị gộp, "
        "nhưng thứ tự giữa các cạnh đi ra từ cùng một cầu thủ không còn); **có cạnh bị gộp** (có cặp có hướng lặp lại).")
    rows = [["Số possession dựng được đồ thị", f"{int(e.n_possessions):,}", f"{int(w.n_possessions):,}"],
            ["Số đường chuyền / số cạnh sau khi gộp", f"{int(e.n_passes):,} / {int(e.n_edges):,}", f"{int(w.n_passes):,} / {int(w.n_edges):,}"],
            ["Possession không lặp", pct(e.share_poss_level0), pct(w.share_poss_level0)],
            ["Possession lặp người chuyền, không gộp cạnh", pct(e.share_poss_level1), pct(w.share_poss_level1)],
            ["Possession có cạnh bị gộp", pct(e.share_poss_level2), pct(w.share_poss_level2)],
            ["Đường chuyền không còn cạnh riêng", pct(e.share_passes_merged), pct(w.share_passes_merged)],
            ["Tỉ lệ nén (số đường chuyền / số cạnh): trung vị, phân vị 90, lớn nhất",
             f"{f2(e.median_compression)}; {f2(e.p90_compression)}; {f2(e.max_compression)}",
             f"{f2(w.median_compression)}; {f2(w.p90_compression)}; {f2(w.max_compression)}"],
            ["Possession có tỉ lệ nén từ 1,5 trở lên", pct(e.share_poss_compression_ge_1_5), pct(w.share_poss_compression_ge_1_5)],
            ["Số đường chuyền nhiều nhất bị gộp vào một cạnh", f"{int(e.max_multiplicity)}", f"{int(w.max_multiplicity)}"],
            ["Số đường chuyền nhiều nhất của một possession chỉ có 2 cầu thủ", f"{int(e.max_passes_two_player_graph)}", f"{int(w.max_passes_two_player_graph)}"],
            ["Số cầu thủ ít nhất của một possession có từ 10 đường chuyền", f"{int(e.min_players_when_ge10_passes)}", f"{int(w.min_players_when_ge10_passes)}"],
            ["Possession có nhiều nhất 3 cầu thủ và từ 10 đường chuyền", f"{int(e.n_extreme_le3players_ge10passes)}", f"{int(w.n_extreme_le3players_ge10passes)}"]]
    D.table("Mức gộp của đồ thị possession, đếm trên chuỗi đường chuyền gốc", ["Chỉ tiêu", "Euro 2024 (mọi trận)", "World Cup 2022"],
            rows, [4.0, 1.5, 1.5], aligns=["left", "center", "center"], size=9.5)
    D.p(f"Việc gộp có thật và không hiếm: {pct(w.share_poss_level2)} possession của World Cup ({pct(e.share_poss_level2)} của Euro) có "
        f"ít nhất một cạnh bị gộp, và {pct(w.share_passes_merged)} số đường chuyền không còn cạnh riêng. Nhưng mức gộp nông: tỉ lệ "
        f"nén trung vị là {f2(w.median_compression)}, lớn nhất {f2(w.max_compression)}. Trường hợp cực đoan (hai, ba cầu thủ chuyền "
        "qua lại hơn mười lần để đồ thị chỉ còn một, hai cạnh) **không xuất hiện** trong cả hai giải: một possession chỉ có 2 cầu thủ "
        f"có nhiều nhất {int(max(e.max_passes_two_player_graph, w.max_passes_two_player_graph))} đường chuyền, còn mọi possession từ 10 "
        f"đường chuyền trở lên đều có ít nhất {int(min(e.min_players_when_ge10_passes, w.min_players_when_ge10_passes))} cầu thủ.")
    D.figure(R.il_dir / "info_loss.png", "Trái: tỉ lệ possession theo ba mức gộp. Giữa và phải: AUC-ROC của GAT (đồ thị gộp) và "
             "VAEP-lite (nhìn từng hành động theo thứ tự) trong từng mức; thanh sai số là khoảng tin cậy 95% bootstrap theo trận.", 6.3)

    # ---- AUC theo mức gộp ----
    lv = R.il_level
    rows = []
    for ds in ("Euro 2024 (test)", "World Cup 2022"):
        for r in lv[lv.dataset == ds].itertuples():
            rows.append([ds if r.level == -1 else "", "Tất cả" if r.level == -1 else r.group, f"{int(r.n):,}", f2(r.mean_passes),
                         f3(r.gat_auc_roc), f3(r.vaep_auc_roc), f"{r.gap_auc_roc:+.3f} {ci(r.gap_auc_roc_ci_low, r.gap_auc_roc_ci_high)}"])
    D.table("AUC-ROC theo mức gộp. Hiệu = VAEP-lite trừ GAT, khoảng tin cậy 95% bootstrap theo trận (2.000 lần). GAT: trung bình 3 seed",
            ["Giải", "Mức gộp", "n", "Số đường chuyền TB", "GAT", "VAEP-lite", "Hiệu"], rows, [1.1, 2.3, 0.6, 0.8, 0.6, 0.7, 1.5],
            aligns=["left", "left", "center", "center", "center", "center", "center"], size=9.5)
    T = R.il_tests["World Cup 2022"]
    TE = R.il_tests["Euro 2024 (test)"]
    a, b, c = T["gop_canh_tru_khong_lap"], T["dai_tru_ngan_trong_khong_gop"], T["gop_khi_cung_do_dai"]
    ce = TE["gop_khi_cung_do_dai"]
    wl = lv[(lv.dataset == "World Cup 2022")].set_index("level")
    D.p(f"Nhìn thô, GAT thua VAEP-lite nhiều hơn ở nơi gộp nhiều hơn: trên World Cup khoảng cách AUC-ROC là {wl.loc[0].gap_auc_roc:+.3f} ở "
        f"nhóm không lặp và {wl.loc[2].gap_auc_roc:+.3f} ở nhóm có cạnh bị gộp (chênh {a['diff']:+.3f}, CI 95% {ci(a['ci_low'], a['ci_high'])}). "
        "Tuy nhiên possession có cạnh bị gộp cũng là possession dài "
        f"(trung bình {f2(wl.loc[2].mean_passes)} đường chuyền so với {f2(wl.loc[0].mean_passes)}), nên phải tách hai yếu tố.")
    ln = R.il_len[R.il_len.dataset == "World Cup 2022"]
    rows = []
    for r in ln.itertuples():
        if r.n < 30 or np.isnan(r.gat_auc_roc):
            rows.append([r.n_passes_bin, r.merged, f"{int(r.n):,}", "–", "–", "–"])
        else:
            rows.append([r.n_passes_bin, r.merged, f"{int(r.n):,}", f3(r.gat_auc_roc), f3(r.vaep_auc_roc),
                         f"{r.gap_auc_roc:+.3f} {ci(r.gap_auc_roc_ci_low, r.gap_auc_roc_ci_high)}"])
    D.table("World Cup 2022: cùng số đường chuyền, possession có và không có cạnh bị gộp (ô trống: nhóm quá nhỏ để tính AUC)",
            ["Số đường chuyền", "Cạnh bị gộp", "n", "GAT", "VAEP-lite", "Hiệu VAEP-lite − GAT"], rows, [1.2, 1.1, 0.7, 0.8, 0.9, 1.9],
            aligns=["center"] * 6, size=9.5)
    D.p(f"Hai phép kiểm định cho cùng một kết luận. (i) Chỉ xét những possession **không có cạnh nào bị gộp**, khoảng cách ở nhóm từ 6 "
        f"đường chuyền trở lên vẫn lớn hơn nhóm 1–2 đường chuyền {b['diff']:+.3f} (CI 95% {ci(b['ci_low'], b['ci_high'])}): GAT đã thua "
        "nhiều hơn ở pha bóng dài ngay cả khi không gộp gì. (ii) Giữ nguyên số đường chuyền rồi so possession có gộp với không gộp "
        f"(trung bình có trọng số trên các nhóm {', '.join(c['bins'])} đường chuyền), phần thua thêm do gộp là {c['diff']:+.3f} "
        f"(CI 95% {ci(c['ci_low'], c['ci_high'])}) trên World Cup và {ce['diff']:+.3f} ({ci(ce['ci_low'], ce['ci_high'])}) trên test Euro: "
        "cả hai khoảng đều chứa 0. Như vậy điều làm GAT kém đi là **độ dài của chuỗi**, không phải riêng phép gộp cạnh.")

    # ---- thông tin nào bị mất ----
    dg = getattr(R, "il_diag", None)
    if dg is None:
        return
    bins = ["tất cả", "1–2", "3–5", "6–10", "≥ 11"]
    order = ["GAT trên đồ thị gộp (3 seed)", "A. Đặc trưng của đồ thị gộp (không cấu trúc)", "C. Chỉ trạng thái cuối (3 số)",
             "B. A + trạng thái cuối của chuỗi", "VAEP-lite"]
    names = {"GAT trên đồ thị gộp (3 seed)": "GAT trên đồ thị gộp (mô hình của đồ án)",
             "A. Đặc trưng của đồ thị gộp (không cấu trúc)": "Cây A: mọi đặc trưng của đồ thị gộp",
             "C. Chỉ trạng thái cuối (3 số)": "Cây C: chỉ vị trí bóng cuối cùng (3 số)",
             "B. A + trạng thái cuối của chuỗi": "Cây B: A + vị trí bóng cuối cùng", "VAEP-lite": "VAEP-lite"}
    d = dg[dg.dataset == "World Cup 2022"]
    get = lambda m, b_, col="auc_roc": float(d[(d.model == m) & (d.n_passes_bin == b_)][col].iloc[0])
    rows = [[names[m], *[f3(get(m, b_)) for b_ in bins], f3(get(m, "tất cả", "auc_pr"))] for m in order]
    D.table("World Cup 2022: mô hình cây chẩn đoán khớp trên train của Euro, có và không có trạng thái cuối của chuỗi. AUC-ROC theo "
            "số đường chuyền của possession; cột cuối là AUC-PR trên mọi possession",
            ["Mô hình", "Tất cả", "1–2", "3–5", "6–10", "≥ 11", "AUC-PR"], rows, [2.9, 0.7, 0.6, 0.6, 0.6, 0.6, 0.8], size=9.5)
    de_ = dg[dg.dataset == "Euro 2024 (test)"]
    ge = lambda m, col="auc_roc": float(de_[(de_.model == m) & (de_.n_passes_bin == "tất cả")][col].iloc[0])
    A, B, C, G, V = order[1], order[3], order[2], order[0], order[4]
    D.p("Để biết thông tin nào bị mất, " + who.lower() + " khớp một mô hình cây chẩn đoán (HistGradientBoosting, vài giây, không phải mô "
        "hình của đồ án) trên chính các con số của đồ thị gộp: 17 đặc trưng mức đồ thị, trung bình / lớn nhất / nhỏ nhất của 18 đặc "
        "trưng đỉnh, trung bình / lớn nhất của 9 đặc trưng cạnh. "
        f"Cây A đạt AUC-ROC {f3(get(A, 'tất cả'))} trên World Cup ({f3(ge(A))} trên test Euro), ngang GAT ({f3(get(G, 'tất cả'))}; "
        f"{f3(ge(G))}): những gì có trong đồ thị gộp thì GAT đã khai thác được. Thêm đúng ba con số mô tả **trạng thái cuối của "
        "chuỗi** (toạ độ bóng ngay trước điểm cắt và khoảng cách tới khung thành), cây B lên "
        f"{f3(get(B, 'tất cả'))} ({f3(ge(B))}), sát VAEP-lite ({f3(get(V, 'tất cả'))}; {f3(ge(V))}). Riêng ba con số đó (cây C) đã cho "
        f"{f3(get(C, 'tất cả'))} ({f3(ge(C))}). Ở nhóm từ 11 đường chuyền, cây A đạt {f3(get(A, '≥ 11'))} còn cây B đạt {f3(get(B, '≥ 11'))}: "
        "phần thua ở pha bóng dài gần như được lấy lại hết.")
    D.p("Vậy thông tin bị mất có ảnh hưởng không phải là số lần lặp của một cạnh, mà là **chuỗi kết thúc ở đâu**. Đồ thị gộp có vị trí "
        "trung bình, vị trí xa nhất và vị trí chạm bóng cuối của từng cầu thủ, nhưng không cho biết cầu thủ nào chạm bóng sau cùng; "
        "possession càng dài thì các giá trị đó càng xa vị trí bóng lúc kết thúc. VAEP-lite thì ngược lại: điểm possession của nó "
        f"chính là xác suất tại hành động cuối trước điểm cắt ({ref('4.6')}), tức nó gần như chỉ nhìn trạng thái cuối. Đây cũng là lời "
        f"giải thích cho việc VAEP-lite dự đoán tốt hơn GAT ở {ref('5.2')}.")


SEQ_WHAT = {"agg": "Đồ thị hiện dùng: gộp cạnh theo cặp có hướng",
            "multi": "Bỏ gộp: mỗi đường chuyền một cạnh, giữ đặc trưng riêng",
            "seq": "Bỏ gộp + thứ tự thời gian của đường chuyền trên cạnh",
            "seqn": "Như trên + thứ tự lần chạm bóng cuối trên đỉnh",
            "end": "Như trên + trạng thái cuối: ai đang có bóng, bóng ở đâu",
            "vaep": "VAEP-lite (không phải đồ thị; để đối chiếu)"}
SEQ_SHORT = {"agg": "Đồ thị gộp (mô hình chính)", "seq": "Bỏ gộp + thứ tự trên cạnh",
             "end": "Bỏ gộp + thứ tự trên cạnh và trên đỉnh + trạng thái cuối"}
WC_ALL, EU_TEST = "World Cup 2022 (mọi trận)", "Euro 2024 (test)"


def seq_facts(R) -> dict | None:
    """Số liệu bước 21 dùng chung cho bảng và câu văn (None nếu chưa chạy)."""
    if R.sq_cmp is None or R.sq_agree is None or R.sq_conc is None:
        return None
    c = R.sq_cmp[R.sq_cmp.subset == "tất cả"]
    cmp_ = {(r.dataset, r.variant): r for r in c.itertuples()}
    long_ = {(r.dataset, r.variant): r for r in R.sq_len[R.sq_len.n_passes_bin == "≥ 11"].itertuples()}
    ag = R.sq_agree
    seeds = {ds: ag[(ag.dataset == ds) & (ag.variant == "agg")] for ds in (EU_TEST, WC_ALL)}
    pair = {(r.dataset, r.variant): r for r in ag[ag.variant != "agg"].itertuples()}
    qual = {(r.dataset, r.variant): r for r in R.sq_qual.itertuples()}
    conc = {(r.dataset, r.model): r for r in R.sq_conc.itertuples()}
    variants = [v for v in ("multi", "seq", "seqn", "end") if (WC_ALL, v) in cmp_]
    return dict(cmp=cmp_, long=long_, seeds=seeds, pair=pair, qual=qual, conc=conc, variants=variants, sel=R.sq_sel)


def section_sequence(D, R, heading="5.13. Thử giữ lại thông tin bị mất: bốn biến thể đồ thị", who="Đồ án", level=2):
    """Bước 21. ``who``: chủ ngữ ("Đồ án" trong báo cáo tổng kết, "Em" trong báo cáo tiến độ)."""
    F = seq_facts(R)
    if F is None:
        return
    if heading:
        D.h(heading, level)
    ref = (lambda x: f"mục {x}") if who == "Đồ án" else (lambda x: f"mục {x} của báo cáo tổng kết")
    cm, lg = F["cmp"], F["long"]
    ctl = next(iter(F["sel"]["repro_control"].values())) if F["sel"]["repro_control"] else None
    D.p(f"Mục trước chỉ ra thông tin nào bị mất. Mục này thử trực tiếp: {who.lower()} dựng lại đồ thị theo bốn biến thể, mỗi biến thể giữ "
        "thêm đúng một loại thông tin so với biến thể trước, rồi huấn luyện lại GAT với cùng kiến trúc, cùng siêu tham số, cùng ba "
        "seed và cùng hàm huấn luyện của mô hình chính. Tập đỉnh, 18 đặc trưng đỉnh gốc, đặc trưng mức đồ thị và nhãn giữ nguyên. "
        "Trạng thái cuối chỉ dùng sự kiện trước điểm cắt đối xứng, tức đúng lượng thông tin VAEP-lite được thấy, nên không rò rỉ nhãn. "
        + (f"Để chắc rằng khác biệt đến từ cách dựng đồ thị, {who.lower()} huấn luyện lại mô hình trên đồ thị gộp (seed 42) bằng cùng đoạn "
           f"mã: dự đoán trùng với bản đã lưu, lệch lớn nhất {ctl['max_abs_diff_vs_step07']:.0e} trên {ctl['n']:,} possession."
           if ctl else ""))
    rows = []
    for v in ["agg", *F["variants"], "vaep"]:
        e, w, l_ = cm[(EU_TEST, v)], cm[(WC_ALL, v)], lg[(WC_ALL, v)]
        sd = lambda r, m: "" if v == "vaep" else f" ± {getattr(r, m + '_seed_std'):.3f}"
        d = "–" if v == "agg" else f"{w.d_auc_roc:+.3f} {ci(w.d_auc_roc_ci_low, w.d_auc_roc_ci_high)}"
        rows.append([SEQ_WHAT[v], f3(e.auc_roc) + sd(e, "auc_roc"), f3(e.auc_pr) + sd(e, "auc_pr"),
                     f3(w.auc_roc) + sd(w, "auc_roc"), d, f3(w.auc_pr) + sd(w, "auc_pr"), f3(l_.auc_roc)])
    D.table("GAT trên bốn biến thể đồ thị so với đồ thị gộp (trung bình ± độ lệch chuẩn qua 3 seed). Hiệu: biến thể trừ đồ thị gộp về "
            "AUC-ROC trên World Cup, khoảng tin cậy 95% bootstrap theo trận. Cột cuối: AUC-ROC trên các possession World Cup có từ 11 đường chuyền",
            ["Đồ thị", "AUC-ROC (test Euro)", "AUC-PR (test Euro)", "AUC-ROC (WC)", "Hiệu so với gộp (WC)", "AUC-PR (WC)", "WC, ≥ 11 đường chuyền"],
            rows, [2.25, 0.9, 0.9, 0.9, 1.2, 0.9, 0.75], size=9, bold_rows=[0])
    m_, s_, n_, e_ = (cm.get((WC_ALL, v)) for v in ("multi", "seq", "seqn", "end"))
    a_, vp = cm[(WC_ALL, "agg")], cm[(WC_ALL, "vaep")]
    closed = (e_.auc_roc - a_.auc_roc) / (vp.auc_roc - a_.auc_roc)
    D.p(f"**Bỏ gộp và giữ thứ tự không làm đổi dự đoán.** Trên World Cup, AUC-ROC của hai biến thể này lệch so với đồ thị gộp "
        f"{m_.d_auc_roc:+.3f} và {s_.d_auc_roc:+.3f}, nhỏ hơn hoặc bằng độ lệch giữa các seed ({a_.auc_roc_seed_std:.3f}); ở nhóm từ 11 "
        f"đường chuyền cũng vậy ({f3(lg[(WC_ALL, 'multi')].auc_roc)} và {f3(lg[(WC_ALL, 'seq')].auc_roc)} so với "
        f"{f3(lg[(WC_ALL, 'agg')].auc_roc)}). Thêm thứ tự trên đỉnh giúp rất ít ({n_.d_auc_roc:+.3f}; ở nhóm từ 11 đường chuyền "
        f"{lg[(WC_ALL, 'seqn')].d_auc_roc:+.3f}, CI 95% {ci(lg[(WC_ALL, 'seqn')].d_auc_roc_ci_low, lg[(WC_ALL, 'seqn')].d_auc_roc_ci_high)}). "
        f"**Thêm trạng thái cuối thì khác hẳn**: AUC-ROC từ {f3(a_.auc_roc)} lên {f3(e_.auc_roc)} "
        f"({e_.d_auc_roc:+.3f}, CI 95% {ci(e_.d_auc_roc_ci_low, e_.d_auc_roc_ci_high)}), AUC-PR từ {f3(a_.auc_pr)} lên {f3(e_.auc_pr)}, "
        f"lấy lại khoảng {closed:.0%} khoảng cách AUC-ROC tới VAEP-lite ({f3(vp.auc_roc)}); ở nhóm từ 11 đường chuyền từ "
        f"{f3(lg[(WC_ALL, 'agg')].auc_roc)} lên {f3(lg[(WC_ALL, 'end')].auc_roc)}. Kết quả trên test Euro cùng chiều. Điều này khớp với "
        "mô hình cây chẩn đoán ở mục trước.")

    # ---- lời giải thích có đổi không ----
    sd_w, sd_e = F["seeds"][WC_ALL], F["seeds"][EU_TEST]
    rng = lambda d, c, f=f2: f"{f(d[c].min())} đến {f(d[c].max())}"
    rows = [["Mốc: hai seed của cùng mô hình trên đồ thị gộp (3 cặp)", rng(sd_w, "possession_spearman_mean"),
             rng(sd_w, "possession_top1_agreement", pct), rng(sd_w, "team_match_spearman_mean"), rng(sd_w, "season_p90_spearman")]]
    for v in ("seq", "end"):
        if (WC_ALL, v) in F["pair"]:
            r = F["pair"][(WC_ALL, v)]
            rows.append([f"Đồ thị gộp so với: {SEQ_SHORT[v][0].lower() + SEQ_SHORT[v][1:]}", f2(r.possession_spearman_mean),
                         pct(r.possession_top1_agreement), f2(r.team_match_spearman_mean), f2(r.season_p90_spearman)])
    D.table(f"Giá trị Shapley có đổi khi đổi cách dựng đồ thị không (World Cup 2022, {int(sd_w.n_possessions.iloc[0]):,} possession có từ 3 "
            "cầu thủ; cùng seed 42, cùng hàm giá trị). Bốn cột: Spearman của φ trong từng possession, tỉ lệ chọn cùng cầu thủ quan trọng "
            "nhất, Spearman điểm cầu thủ theo (trận, đội), Spearman điểm / 90 phút cả giải",
            ["So sánh", "Trong possession", "Cùng top-1", "Theo (trận, đội)", "Cả giải"], rows, [3.4, 1.1, 1.0, 1.1, 0.9], size=9.5)
    q, cc = F["qual"], F["conc"]
    rows = []
    for v in ("agg", "seq", "end"):
        if v != "agg" and (WC_ALL, v) not in q:
            continue
        k = cc[(WC_ALL, v)]
        if v == "agg":
            r0 = q[(WC_ALL, "seq")] if (WC_ALL, "seq") in q else q[(WC_ALL, "end")]
            rho, stab, dr = f3(r0.rho_xg_xa_old), f2(r0.stability_old), "–"
        else:
            r0 = q[(WC_ALL, v)]
            rho, stab = f3(r0.rho_xg_xa_new), f2(r0.stability_new)
            dr = f"{r0.d_rho:+.3f} {ci(r0.d_rho_ci_low, r0.d_rho_ci_high)}"
        rows.append([SEQ_SHORT[v], rho, dr, stab, pct(k.last_player_share_of_abs_phi), pct(k.top1_share_of_abs_phi)])
    k0 = cc[(WC_ALL, "agg")]
    D.table("Điểm Shapley của cầu thủ trên ba mô hình (World Cup 2022). Hiệu ρ: so với đồ thị gộp, CI 95% bootstrap theo (trận, đội). Hai "
            f"cột cuối: phần |φ| của một possession thuộc về người đang có bóng lúc cuối và về người có |φ| lớn nhất (chia đều sẽ là {pct(k0.uniform_share)})",
            ["Đồ thị của mô hình", "ρ với xG + xA", "Hiệu ρ", "Ổn định", "Người giữ bóng cuối", "Người cao nhất"], rows,
            [2.7, 0.8, 1.4, 0.7, 1.0, 0.9], size=9.5, bold_rows=[0])
    ps, pe = F["pair"].get((WC_ALL, "seq")), F["pair"].get((WC_ALL, "end"))
    qs, qe = q.get((WC_ALL, "seq")), q.get((WC_ALL, "end"))
    ks, ke = cc.get((WC_ALL, "seq")), cc.get((WC_ALL, "end"))
    D.p(f"**Giữ thứ tự: lời giải thích gần như không đổi.** Giá trị Shapley trên mô hình \"bỏ gộp + thứ tự\" khớp với mô hình trên đồ thị "
        f"gộp ở mức {f2(ps.possession_spearman_mean)} trong từng possession và {f2(ps.season_p90_spearman)} cho xếp hạng cả giải, bằng hoặc "
        f"cao hơn mức hai seed của cùng một mô hình khớp nhau ({rng(sd_w, 'possession_spearman_mean')} và {rng(sd_w, 'season_p90_spearman')}). "
        "Tức là đổi cách dựng đồ thị theo hướng giữ trình tự làm điểm cầu thủ thay đổi ít hơn đổi seed huấn luyện. Điểm của biến thể này "
        f"tương quan với xG + xA thấp hơn một chút ({f3(qs.rho_xg_xa_new)} so với {f3(qs.rho_xg_xa_old)}, hiệu {qs.d_rho:+.3f}, "
        f"CI 95% {ci(qs.d_rho_ci_low, qs.d_rho_ci_high)}), nên nó không phải một cải tiến.")
    D.p(f"**Thêm trạng thái cuối: dự đoán tốt hơn nhưng phép chia công xấu đi.** Trên mô hình có trạng thái cuối, {pct(ke.last_player_share_of_abs_phi)} "
        f"tổng |φ| của một possession dồn vào người đang có bóng lúc cuối (mô hình trên đồ thị gộp: {pct(k0.last_player_share_of_abs_phi)}; "
        f"chia đều: {pct(k0.uniform_share)}). Điểm cầu thủ theo trận chỉ còn tương quan {f3(qe.rho_xg_xa_new)} với xG + xA "
        f"(trước là {f3(qe.rho_xg_xa_old)}; hiệu {qe.d_rho:+.3f}, CI 95% {ci(qe.d_rho_ci_low, qe.d_rho_ci_high)}), độ ổn định giữa hai nửa số "
        f"trận còn {f2(qe.stability_new)} (trước là {f2(qe.stability_old)}), và xếp hạng cả giải chỉ còn khớp {f2(pe.season_p90_spearman)} "
        "với mô hình cũ. Lý do đọc được từ số liệu: khi mô hình biết bóng kết thúc ở đâu, nó dự đoán chủ yếu bằng thông tin đó. Trong "
        f"các pha bóng không dẫn đến cú sút (phần lớn dữ liệu), người giữ bóng cuối nhận trung bình φ = {ke.last_player_mean_phi_no_shot:+.3f} "
        f"(mô hình trên đồ thị gộp: {k0.last_player_mean_phi_no_shot:+.3f}), còn mỗi cầu thủ khác chỉ nhận trung bình "
        f"{ke.others_mean_phi_no_shot:+.3f} ({k0.others_mean_phi_no_shot:+.3f}). Điểm theo trận của một cầu thủ vì vậy bị chi phối bởi số "
        f"lần bóng dừng lại ở chân người đó xa khung thành. Đây cũng là hành vi của TreeSHAP trên VAEP-lite ở {ref('5.8')}, mô hình chỉ nhìn "
        "ba hành động cuối.")
    D.p("**Kết luận của hai mục.** (1) Đồ thị gộp có làm mất thông tin, và phần mất có ảnh hưởng tới dự đoán là trạng thái cuối của "
        "chuỗi, không phải số lần lặp của một cạnh hay thứ tự của các đường chuyền. (2) Đó là lý do GAT dự đoán kém VAEP-lite; đưa thông "
        "tin đó vào thì GAT tiến sát VAEP-lite. (3) Nhưng mục tiêu của đồ án là chia công cho **mọi** cầu thủ tham gia pha bóng. Với mục "
        "tiêu đó, mô hình biết trạng thái cuối cho một phép chia dồn vào một người và kém hơn ở cả hai tiêu chí đã đo của điểm cầu "
        "thủ (tương quan với xG + xA và độ ổn định giữa các trận). Vì vậy đồ án giữ đồ thị gộp làm đầu vào của mô hình được giải thích, và ghi rõ đây là một lựa chọn có đánh đổi: mô hình "
        "trả lời câu hỏi \"với những cầu thủ này và cách họ phối hợp, pha bóng có thành cú sút không\", không trả lời câu hỏi \"bóng đã "
        "tới đâu\". Giá trị Shapley vì vậy vẫn là lời giải thích trung thành với mô hình đang dùng, nhưng mô hình đó không phải mô "
        "hình dự đoán tốt nhất có thể.")


# =============================================================================
# Bước 22: so sánh các phương pháp giải thích; mục đích → tuyên bố → độ đo
# =============================================================================
XB_ALL = "mọi pha bóng"
XB_NAME = {"shapley": "Shapley chính xác", "gnnexplainer": "GNNExplainer (cạnh → cầu thủ, tổng)", "gnnexplainer_max": "GNNExplainer (cạnh → cầu thủ, lớn nhất)",
           "gnnexplainer_mean": "GNNExplainer (cạnh → cầu thủ, trung bình)", "gnnexplainer_n": "GNNExplainer (mặt nạ đỉnh, dò tham số)",
           "ig": "Integrated Gradients", "solo": "Một mình v({i}) − v(∅)", "loo": "Bỏ-một-người v(N) − v(N∖i)",
           "random": "Thứ tự ngẫu nhiên", "best": "Thứ tự tốt nhất có thể"}
GX_ALL = ["gnnexplainer", "gnnexplainer_max", "gnnexplainer_mean", "gnnexplainer_n"]


class Bench:
    """Truy cập kết quả bước 22. g(độ đo, phương pháp): dòng của bảng benchmark.csv."""

    def __init__(self, R):
        self.ok = R.xb is not None and R.xb_stab is not None and R.xb_edges is not None and R.xb_info is not None
        if not self.ok:
            return
        self.t = R.xb.set_index(["subset", "mode", "target", "metric", "method"])
        self.e = R.xb_edges.set_index(["subset", "metric", "method"])
        self.st = R.xb_stab.set_index(["kind", "metric", "method"])
        self.subsets = list(R.xb.subset.unique())
        self.info, self.scores, self.stinfo, self.tune = R.xb_info, R.xb_scores, R.xb_stab_info, R.xb_tune

    def g(self, metric, method, mode="mean", target="pred", subset=XB_ALL):
        return self.t.loc[(subset, mode, target, metric, method)]

    def share(self, metric, method, mode="mean", target="pred", subset=XB_ALL) -> float:
        """Phần quãng đường từ ngẫu nhiên đến tốt nhất mà phương pháp đạt được."""
        m = lambda x: float(self.g(metric, x, mode, target, subset)["mean"])
        return (m(method) - m("random")) / (m("best") - m("random"))

    def all_gx_worse(self) -> tuple[int, int, int]:
        """(số so sánh Shapley hơn có ý nghĩa, số so sánh thua có ý nghĩa, tổng) với bốn biến thể GNNExplainer, Deletion và Insertion AUC,
        hai cách bỏ cầu thủ, hai đích, mọi nhóm pha bóng."""
        win = lose = n = 0
        for sub in self.subsets:
            for mode in ("mean", "remove"):
                for target in ("pred", "shot"):
                    for metric, sign in (("deletion_auc", -1), ("insertion_auc", 1)):
                        for m in GX_ALL:
                            r = self.g(metric, m, mode, target, sub)
                            lo, hi = sorted((sign * r.diff_ci_low, sign * r.diff_ci_high))
                            n += 1; win += lo > 0; lose += hi < 0
        return win, lose, n


def section_purpose(D, R, heading="1.1. Mục đích, tuyên bố và độ đo", who="Đồ án", level=2, with_table=True):
    """Trang "mục đích → tuyên bố → độ đo → kết quả" (câu 15–20 của buổi vấn đáp)."""
    B = Bench(R)
    if not B.ok:
        return
    pf = R.credit_profile_t if R.credit_profile_t is not None else R.credit_profile
    me, gx = R.row(pf, R.sh_sel), R.row(pf, "xai_norm")
    F = seq_facts(R)
    agg, vaep = (F["cmp"][(WC_ALL, k)] for k in ("agg", "vaep"))
    lw = who.lower()
    if heading:
        D.h(heading, level)
    D.p("Mục đích quyết định độ đo, nên phải nêu trước. Doshi-Velez & Kim (2017, mục 5): “The claim of the research should match the type of the "
        "evaluation.” Davis et al. (2024, trang 7002), viết riêng cho phân tích thể thao: “We encourage researchers to critically think about the end "
        "objective of their indicators and explicitly state and discuss their added benefit over existing ones.”")
    D.p(f"**Mục đích.** Đánh giá đóng góp tấn công của từng cầu thủ bằng cách **chia** xác suất \"pha bóng dẫn đến cú sút\" mà mô hình dự đoán cho những "
        "người tham gia pha bóng đó. Dự đoán chỉ là bước giữa: nó cho con số để chia. Lời giải thích là phép chia, và được dùng vào ba việc: cộng qua "
        "các pha bóng thành điểm cầu thủ theo trận và theo giải để xếp hạng; xem trong một pha bóng ai quan trọng; tìm cặp cầu thủ bổ trợ hay thay thế nhau.")
    D.p(f"**Tuyên bố.** Đóng góp nằm ở **phương pháp giải thích**, không ở mô hình dự đoán: trên cùng một GNN, giá trị Shapley chính xác của cầu thủ cho lời "
        "giải thích **trung thành với mô hình hơn GNNExplainer, và ổn định hơn GNNExplainer khi chạy lại và khi đầu vào bị nhiễu**. Theo phân loại của Amara et al. (2022, mục 4.1), đây là lời giải thích hướng "
        "mô hình (“model focus”: “they are interested in the GNN model behavior and try to explain the logic behind the model”), nên fidelity được đo so với "
        "đầu ra của mô hình, không so với nhãn. "
        f"{who} không tuyên bố kiến trúc mới, không tuyên bố dự đoán tốt hơn (GAT {f3(agg.auc_roc)}, VAEP-lite {f3(vaep.auc_roc)} AUC-ROC), và không tuyên bố "
        "tương quan với xG + xA cao hơn.")
    D.p("**Độ đo chính.** Deletion AUC và Insertion AUC (Petsiuk et al., 2018, mục 4.1) ở mức cầu thủ: bỏ dần (thêm dần) cầu thủ theo thứ tự mà lời giải thích "
        "cho là quan trọng, rồi đo diện tích dưới đường cong của xác suất lớp được dự đoán. Vì vậy mới phải **cắt bỏ cầu thủ ra khỏi pha bóng**: đó là cách "
        "kiểm tra lời giải thích có nói đúng điều mô hình dựa vào không. Nauta et al. (2023, mục 3.3) gọi tính chất này là Correctness: “Describes how faithful "
        "the explanation is w.r.t. the black box.”")
    if not with_table:
        return
    g = lambda met, m, mode="mean": f3(B.g(met, m, mode)["mean"])
    cols = ["shapley", "gnnexplainer", "gnnexplainer_n", "ig", "random", "best"]
    rows = []
    for met, lab in (("deletion_auc", "Deletion AUC (↓)"), ("insertion_auc", "Insertion AUC (↑)")):
        for mode, ml in (("mean", "thay bằng cầu thủ trung bình"), ("remove", "xoá hẳn cầu thủ")):
            rows.append([f"{lab}, {ml}"] + [g(met, c, mode) for c in cols])
    rows.append(["Giảm xác suất khi bỏ 1 người (↑)"] + [g("drop1", c) for c in cols])
    st = lambda kind, m: f3(B.st.loc[(kind, "spearman", m)]["mean"])
    rows.append(["Lặp lại khi khởi tạo lại (↑)"] + [st("restart", c) for c in cols[:4]] + ["–", "–"])
    rows.append(["Ổn định khi nhiễu đầu vào (↑)"] + [st("noise", c) for c in cols[:4]] + ["–", "–"])
    pl = R.xc_pl.set_index("column") if R.xc_pl is not None else None
    ps = lambda c: f3(pl.stability[c]) if pl is not None else "–"
    rows.append(["Ổn định giữa hai nửa số trận (↑)", f3(me.stability), f3(gx.stability), ps("gnnexplainer_n"), ps("ig"), "–", "–"])
    rows.append(["Tổng điểm / (dự đoán − mức nền)", pct(me.sum_ratio), "không có", "không có", pct(B.scores["ig_sum_ratio"]), "–", "–"])
    n = int(B.g("deletion_auc", "shapley").n)
    D.table(f"Kết quả chính: so sánh các phương pháp giải thích trên cùng một GAT, World Cup 2022 ({n:,} pha bóng từ 3 cầu thủ, 64 trận chưa từng thấy). ↓ thấp là "
            "tốt, ↑ cao là tốt. Hai cột cuối là mốc tính chính xác: kỳ vọng của thứ tự ngẫu nhiên và thứ tự tốt nhất có thể. Dòng ổn định hai nửa: điểm cầu thủ ở các trận lẻ và trận chẵn; "
            "hai dòng lặp lại và nhiễu đo trên mẫu pha bóng", ["Độ đo", "Shapley", "GNNExplainer (cạnh)", "GNNExplainer (đỉnh)", "Integrated Gradients", "Ngẫu nhiên", "Tốt nhất"],
            rows, [2.3, 0.75, 0.95, 0.95, 0.9, 0.75, 0.7], size=9)
    r, rn = B.g("deletion_auc", "gnnexplainer"), B.g("deletion_auc", "gnnexplainer_n")
    win, lose, tot = B.all_gx_worse()
    D.p(f"**Tốt hơn chỗ nào.** Deletion AUC của Shapley thấp hơn GNNExplainer (cạnh) {f3(-r.diff_ref_minus)}, CI 95% {ci(-r.diff_ci_high, -r.diff_ci_low)}, và thấp hơn "
        f"GNNExplainer (đỉnh) {f3(-rn.diff_ref_minus)}, CI 95% {ci(-rn.diff_ci_high, -rn.diff_ci_low)} (bootstrap theo trận). Theo từng pha bóng, Shapley tốt hơn "
        f"GNNExplainer (đỉnh) ở {pct(rn.share_ref_less)}, bằng ở {pct(rn.share_tie)} và kém ở {pct(rn.share_ref_greater)}. Quãng đường từ ngẫu nhiên đến tốt nhất: "
        f"Shapley đi được {pct(B.share('deletion_auc', 'shapley'))}, GNNExplainer (cạnh) {pct(B.share('deletion_auc', 'gnnexplainer'))}, GNNExplainer (đỉnh) "
        f"{pct(B.share('deletion_auc', 'gnnexplainer_n'))}. Khi đổi sang cách \"xoá hẳn\" mà Shapley **không** được tính trên đó, kết luận giữ nguyên "
        f"({pct(B.share('deletion_auc', 'shapley', 'remove'))} so với {pct(B.share('deletion_auc', 'gnnexplainer', 'remove'))} và "
        f"{pct(B.share('deletion_auc', 'gnnexplainer_n', 'remove'))}). Trên {tot} so sánh với bốn biến thể GNNExplainer (2 độ đo × 2 cách bỏ × 2 đích × "
        f"{len(B.subsets)} nhóm pha bóng × 4 biến thể), Shapley hơn có ý nghĩa ở {win}, kém có ý nghĩa ở {lose} (các so sánh này không độc lập với nhau).")
    e = lambda met, m: B.e.loc[(XB_ALL, met, m)]["mean"]
    fa = lambda met, m: B.g(met, m, "remove")["mean"]
    fx = R.iv_fc[R.iv_fc.target == "xG + xA"].set_index("column")
    D.p("**Chỗ không hơn hoặc thua, phải nói cùng lúc.**")
    D.bullet(f"Mức cạnh, sân nhà của GNNExplainer (xoá 30% cạnh): fidelity+ của GNNExplainer {f3(e('fidelity_plus', 'gnnexplainer'))}, Shapley quy ngược về cạnh "
             f"{f3(e('fidelity_plus', 'shapley'))}: **Shapley thua**; fidelity− thì Shapley tốt hơn ({f3(e('fidelity_minus', 'shapley'))} so với "
             f"{f3(e('fidelity_minus', 'gnnexplainer'))}, thấp là tốt).")
    D.bullet(f"Fidelity không dấu (Amara et al., phụ lục A.4) khi xoá hẳn 30% cầu thủ: GNNExplainer (đỉnh) tốt hơn Shapley ở cả fidelity+ "
             f"({f3(fa('fid_plus_abs', 'gnnexplainer_n'))} so với {f3(fa('fid_plus_abs', 'shapley'))}) và fidelity− ({f3(fa('fid_minus_abs', 'gnnexplainer_n'))} so với "
             f"{f3(fa('fid_minus_abs', 'shapley'))}); khi thay bằng cầu thủ trung bình thì ngược lại.")
    D.bullet(f"Integrated Gradients rất sát Shapley (Deletion AUC {g('deletion_auc', 'ig')} so với {g('deletion_auc', 'shapley')}) và cũng cộng đủ. \"Một mình\" ngang hoặc "
             f"hơn một chút khi xoá hẳn ({g('deletion_auc', 'solo', 'remove')} so với {g('deletion_auc', 'shapley', 'remove')}), nhưng không cộng đủ.")
    D.bullet(f"Tương quan với xG + xA ngang GNNExplainer ({f3(me.rho_xg_xa)} so với {f3(gx.rho_xg_xa)}, {fpp(gx.d_xg_xa_p)}); phân biệt người triển khai bóng thì "
             f"GNNExplainer tốt hơn ({f3(gx.rho_buildup_nf)} so với {f3(me.rho_buildup_nf)}, {fpp(gx.d_buildup_p)}); dự báo xG + xA ở các trận sau thì ngang nhau "
             f"({f3(fx.loc['shap'].rho)} và {f3(fx.loc['xai_raw'].rho)}).")
    if pl is not None:
        gn, ig_ = pl.loc["gnnexplainer_n"], pl.loc["ig"]
        D.bullet(f"Ổn định giữa hai nửa số trận: Shapley hơn GNNExplainer quy từ cạnh ({f3(me.stability)} so với {f3(gx.stability)}) nhưng **chưa hơn có ý nghĩa** bản mặt nạ đỉnh "
                 f"({f3(gn.stability)}; hiệu {gn.d_stability:+.3f}, CI 95% {ci(gn.d_stability_ci_low, gn.d_stability_ci_high)}), và Integrated Gradients cao hơn một chút ({f3(ig_.stability)}). "
                 f"Bản mặt nạ đỉnh còn phân biệt người triển khai bóng tốt hơn nữa ({f3(gn.rho_buildup_nf)} so với {f3(me.rho_buildup_nf)}, {fpp(gn.d_buildup_p)}).")
    if R.xc_rb is not None:
        rb = R.xc_rb.set_index(["mode", "target", "metric", "method"])["mean"]
        D.bullet(f"Khi chấm bằng cách xoá hẳn, GStarX (tính trên chính cách xoá đó) hơn Shapley của đồ án ({f3(rb[('remove', 'pred', 'deletion_auc', 'gstarx')])} so với "
                 f"{f3(rb[('remove', 'pred', 'deletion_auc', 'shapley')])}); nếu Shapley cũng tính trên cách xoá hẳn thì Shapley hơn "
                 f"({f3(rb[('remove', 'pred', 'deletion_auc', 'shapley_remove')])}).")
    D.bullet("Các độ đo trung thành chứng minh lời giải thích đúng với **mô hình**, không chứng minh đúng với **bóng đá**.")


def section_benchmark(D, R, heading="5.14. So sánh các phương pháp giải thích trên cùng một mô hình", who="Đồ án", level=2):
    B = Bench(R)
    if not B.ok:
        return
    if heading:
        D.h(heading, level)
    NP, sc = B.scores["node_mask_params"], B.scores
    D.p("Câu hỏi: giải thích bằng GNNExplainer và giải thích bằng Shapley thì cái nào tốt hơn, tốt hơn trên độ đo nào. Để câu trả lời không phụ thuộc cách chọn có lợi "
        "cho Shapley, phép so được thiết kế như sau, và đích đo chính được chốt trước khi chạy phép so này.")
    D.bullet("**Cùng một mô hình** (GAT seed 42 học trên Euro 2024), cùng 64 trận World Cup 2022; không huấn luyện GNN nào.")
    D.bullet("**Đích đo là xác suất của lớp được dự đoán**, đúng định nghĩa của Petsiuk et al. (“the probability of the predicted class”) và đúng đích mà GNNExplainer tối ưu "
             "(với ŷ < 0,5 nó giải thích lớp \"không sút\"). Khi đó điểm có dấu của Shapley và Integrated Gradients được đổi dấu. Bản đo theo xác suất có sút cũng được tính.")
    D.bullet("**Bốn biến thể GNNExplainer**: ba cách quy trọng số cạnh về cầu thủ (tổng, lớn nhất, trung bình) và một bản dùng **mặt nạ đỉnh**, điểm cầu thủ do chính phương pháp "
             f"sinh ra. Bản mặt nạ đỉnh được dò trên validation Euro theo đúng độ đo dùng để so sánh (hai lưới thô rồi lưới cuối {len(B.tune)} cấu hình; chọn {NP['epochs']} epoch, lr {NP['lr']:g}, hệ số "
             f"kích thước {NP['node_size']:g}); Shapley không có siêu tham số nào được dò theo độ đo này.")
    D.bullet("**Integrated Gradients** (Sundararajan et al., 2017, phương trình 1) làm đối chứng thứ hai, mốc là đỉnh và cạnh trung bình, tức đúng v(∅) của Shapley.")
    D.bullet("**Hai cách bỏ cầu thủ**: thay bằng cầu thủ trung bình (Shapley được tính trên cách này) và xoá hẳn đỉnh (Shapley không được tính trên cách này).")
    D.bullet("**Toàn bộ đường cong**, không chỉ một, hai người đứng đầu; hai mốc ngẫu nhiên và tốt nhất tính chính xác từ bảng v(S) đủ 2ⁿ nhóm con. AOPC theo Samek et al. "
             "(2017, phương trình 11). CI 95% bootstrap theo trận, 2.000 lần, hiệu ghép cặp.")
    order = ["shapley", "solo", "ig", "loo", "gnnexplainer_n", "gnnexplainer_mean", "gnnexplainer", "gnnexplainer_max", "random", "best"]
    for mode, ml in (("mean", "thay bằng cầu thủ trung bình"), ("remove", "xoá hẳn cầu thủ (không phải cách Shapley được tính)")):
        rows = []
        for m in order:
            r = lambda met: B.g(met, m, mode)
            d = r("deletion_auc")
            rows.append([XB_NAME[m], f3(d["mean"]), f3(r("insertion_auc")["mean"]), f3(r("aopc")["mean"]), f3(r("drop1")["mean"]), f3(r("drop2")["mean"]),
                         pct(B.share("deletion_auc", m, mode)) if m not in ("random", "best") else "–",
                         "–" if m in ("shapley", "random", "best") else f"{-d.diff_ref_minus:+.3f} {ci(-d.diff_ci_high, -d.diff_ci_low)}"])
        D.table(f"Cách bỏ: {ml}; đích: lớp được dự đoán; {int(B.g('deletion_auc', 'shapley', mode).n):,} pha bóng. \"% quãng đường\": từ ngẫu nhiên (0%) đến tốt nhất (100%) theo "
                "Deletion AUC. Cột cuối: Deletion AUC của phương pháp trừ của Shapley (dương là Shapley tốt hơn), CI 95%",
                ["Phương pháp", "Deletion AUC ↓", "Insertion AUC ↑", "AOPC ↑", "Bỏ 1 ↑", "Bỏ 2 ↑", "% quãng đường", "Trừ Shapley, CI 95%"], rows,
                [2.1, 0.75, 0.75, 0.65, 0.6, 0.6, 0.75, 1.5], size=8.5, bold_rows=[0])
    win, lose, tot = B.all_gx_worse()
    rows = []
    for sub in B.subsets:
        for mode, ml in (("mean", "thay trung bình"), ("remove", "xoá hẳn")):
            g = lambda m: B.g("deletion_auc", m, mode, "pred", sub)
            rn = g("gnnexplainer_n")
            rows.append([sub, ml, f"{int(rn.n):,}", f3(g("shapley")["mean"]), f3(g("gnnexplainer")["mean"]), f3(rn["mean"]), f3(g("ig")["mean"]), f3(g("random")["mean"]),
                         f"{-rn.diff_ref_minus:+.3f} {ci(-rn.diff_ci_high, -rn.diff_ci_low)}"])
    D.table("Deletion AUC (↓) theo nhóm pha bóng. Cột cuối: GNNExplainer mặt nạ đỉnh trừ Shapley (dương là Shapley tốt hơn)",
            ["Nhóm pha bóng", "Cách bỏ", "n", "Shapley", "GNNExp. cạnh", "GNNExp. đỉnh", "IG", "Ngẫu nhiên", "Đỉnh − Shapley, CI 95%"], rows,
            [1.7, 0.85, 0.55, 0.65, 0.7, 0.7, 0.55, 0.7, 1.4], size=8.5)
    D.p(f"**Kết luận so với GNNExplainer.** Trên Deletion AUC và Insertion AUC, Shapley hơn có ý nghĩa ở {win} trên {tot} so sánh (bốn biến thể, hai cách bỏ, hai đích, "
        f"{len(B.subsets)} nhóm pha bóng) và kém có ý nghĩa ở {lose}. Khoảng cách phụ thuộc nhiều vào cách dùng GNNExplainer: quy trọng số cạnh về cầu thủ thì gần như "
        f"ngẫu nhiên (bỏ một người: {f3(B.g('drop1', 'gnnexplainer')['mean'])} so với {f3(B.g('drop1', 'random')['mean'])}), còn mặt nạ đỉnh thì tốt hơn hẳn "
        f"({f3(B.g('drop1', 'gnnexplainer_n')['mean'])}; Shapley {f3(B.g('drop1', 'shapley')['mean'])}). Nhận định ở các báo cáo trước rằng GNNExplainer xếp cầu thủ ngang "
        "chọn ngẫu nhiên vì vậy chỉ đúng cho cách quy từ cạnh, không đúng cho GNNExplainer nói chung.")
    ig, so = B.g("deletion_auc", "ig"), B.g("deletion_auc", "solo", "remove")
    D.p(f"**So với các phương pháp khác.** Integrated Gradients kém Shapley một khoảng nhỏ nhưng có ý nghĩa ({-ig.diff_ref_minus:+.4f}, CI 95% {ci(-ig.diff_ci_high, -ig.diff_ci_low, 4)}) "
        f"và cũng cộng đủ (tổng điểm bằng {pct(sc['ig_sum_ratio'])} mức chênh, sai lệch lớn nhất {sc['ig_completeness_gap_max_abs']:.3f} do xấp xỉ tích phân {sc['ig_steps']} bước; "
        "Shapley đúng tới sai số làm tròn). Tính cộng đủ vì vậy **không phải** đặc điểm chỉ Shapley có. Điều phân biệt là: Integrated Gradients đi qua các đồ thị trung gian "
        "(đặc trưng nhân hệ số α) không tương ứng với nhóm cầu thủ nào, còn v(S) của Shapley là dự đoán cho một nhóm cầu thủ cụ thể. \"Một mình\" hơn Shapley một chút khi xoá hẳn "
        f"(hiệu {so.diff_ref_minus:+.4f}, CI 95% {ci(so.diff_ci_low, so.diff_ci_high, 4)}) nhưng cộng thành 130% dự đoán; bỏ-một-người đạt mức tốt nhất khi bỏ đúng một người theo định nghĩa, "
        "và kém hẳn trên toàn đường cong.")
    rows = []
    for sub in (XB_ALL, "pha bóng thực sự có sút"):
        for met, lab in (("fidelity_plus", "Fidelity+ ↑"), ("fidelity_minus", "Fidelity− ↓")):
            g = lambda m: B.e.loc[(sub, met, m)]
            rows.append([sub, lab, f"{int(g('shapley').n):,}"] + [f3(g(m)["mean"]) for m in ("shapley", "gnnexplainer", "ig", "random")]
                        + [f"{g('gnnexplainer').diff_ref_minus:+.3f} {ci(g('gnnexplainer').diff_ci_low, g('gnnexplainer').diff_ci_high)}"])
    D.table("Sân nhà của GNNExplainer: xoá (giữ) 30% cạnh quan trọng nhất; điểm cầu thủ của Shapley và IG quy ngược về cạnh bằng trung bình hai đầu",
            ["Nhóm pha bóng", "Độ đo", "n", "Shapley", "GNNExplainer", "IG", "Ngẫu nhiên", "Shapley − GNNExplainer, CI 95%"], rows,
            [1.7, 0.9, 0.55, 0.7, 0.95, 0.55, 0.8, 1.5], size=9)
    D.p("Ở mức cạnh, GNNExplainer tốt hơn về fidelity+ và Shapley tốt hơn về fidelity−. Điều này hợp lý: GNNExplainer tối ưu trực tiếp trên cạnh, còn Shapley của cầu thủ không chấm "
        "cạnh. Hai phương pháp trả lời hai câu hỏi khác nhau; với mục đích chia công cho **cầu thủ** thì mức cầu thủ là mức cần đo.")
    si = B.stinfo
    rows = [[XB_NAME[m]] + [f"{f3(B.st.loc[(k, c, m)]['mean'])} {ci0(B.st.loc[(k, c, m)].ci_low, B.st.loc[(k, c, m)].ci_high, 2)}"
                            for k in ("restart", "noise") for c in ("spearman", "top1_same")] for m in ("shapley", "ig", "gnnexplainer", "gnnexplainer_n")]
    D.table(f"Độ lặp lại khi khởi tạo lại và độ ổn định khi thêm nhiễu N(0, {si['noise']:g}²) vào đặc trưng đỉnh đã chuẩn hoá; {si['n_graphs']} pha bóng từ {si['min_players']} cầu thủ, "
            f"{si['repeats']} lần. Spearman giữa hai lần giải thích và tỉ lệ cùng người đứng đầu, CI 95%",
            ["Phương pháp", "Lặp lại: Spearman", "Lặp lại: cùng top-1", "Nhiễu: Spearman", "Nhiễu: cùng top-1"], rows, [2.3, 1.35, 1.35, 1.35, 1.35], size=9, bold_rows=[0])
    D.p("Shapley và Integrated Gradients là tất định nên cho cùng kết quả mỗi lần chạy; GNNExplainer phụ thuộc khởi tạo ngẫu nhiên của mặt nạ. Nauta et al. (2023, mục 3.3) gọi đây là "
        "Consistency: “Describes how deterministic and implementation-invariant the explanation method is.” Bản mặt nạ đỉnh lặp lại kém vì cấu hình tốt nhất của nó theo độ đo chỉ dùng "
        f"{NP['epochs']} epoch; ở độ đo này nó chịu thiệt do được chọn để tốt nhất ở độ đo kia. Với nhiễu, Shapley và IG không khác nhau có ý nghĩa.")
    D.p(f"**Chi phí.** Trên 9.293 pha bóng: Shapley {sc['seconds']['shapley_coalitions_mean']:.0f} giây (chạy mô hình trên mọi nhóm con), GNNExplainer mặt nạ đỉnh "
        f"{sc['seconds']['gnnexplainer_n']:.0f} giây, Integrated Gradients {sc['seconds']['ig']:.0f} giây (cài đặt từng đồ thị một), đều trên CPU. Shapley tính chính xác được vì n ≤ 11; với đồ "
        "thị lớn hơn thì không.")
    section_benchmark_extra(D, R, B, who)
    D.p("**Giới hạn.** (i) Cả hai cách bỏ cầu thủ đều tạo ra đầu vào mô hình chưa từng gặp khi huấn luyện (Hooker et al., 2019). (ii) Ba mô hình được so đều là GAT cùng kiến trúc, "
        "khác lần huấn luyện. (iii) Shapley giới hạn là lấy ý tưởng của Cefis et al. đặt lên GNN của đồ án, không phải tái lập bài báo. (iv) Điểm GNNExplainer mặt nạ đỉnh của cầu thủ "
        "giải thích lớp được dự đoán, kể cả lớp \"không sút\".")


def section_benchmark_extra(D, R, B, who):
    """Ba phần bổ sung: mô hình seed khác, đối chứng có xét cấu trúc (Cefis, GStarX), điểm cầu thủ của GNNExplainer đỉnh và IG."""
    seeds = {42: R.xb, **{k: v for k, v in R.xb_seeds.items() if v is not None}}
    if len(seeds) > 1:
        rows, win, lose, tot = [], 0, 0, 0
        for sd, t in seeds.items():
            q = t[(t.subset == XB_ALL) & (t.target == "pred")].set_index(["mode", "metric", "method"])
            for mode, ml in (("mean", "thay trung bình"), ("remove", "xoá hẳn")):
                g = lambda m, met="deletion_auc": q.loc[(mode, met, m)]
                rn = g("gnnexplainer_n")
                rows.append([f"{sd}", ml] + [f3(g(m)["mean"]) for m in ("shapley", "ig", "gnnexplainer_n", "gnnexplainer", "random", "best")]
                            + [f"{-rn.diff_ref_minus:+.3f} {ci(-rn.diff_ci_high, -rn.diff_ci_low)}"])
            for (mode, met, m) in [(a, b, c) for a in ("mean", "remove") for b in ("deletion_auc", "insertion_auc") for c in GX_ALL]:
                r = q.loc[(mode, met, m)]
                sg = -1 if met == "deletion_auc" else 1
                lo, hi = sorted((sg * r.diff_ci_low, sg * r.diff_ci_high))
                tot += 1; win += lo > 0; lose += hi < 0
        D.table("Lặp lại trên các mô hình GAT huấn luyện với seed khác (đích: lớp được dự đoán, Deletion AUC, thấp là tốt). GNNExplainer mặt nạ đỉnh được dò lại siêu tham số riêng cho "
                "từng mô hình. Cột cuối: GNNExplainer mặt nạ đỉnh trừ Shapley, CI 95%",
                ["Seed", "Cách bỏ", "Shapley", "IG", "GNNExp. đỉnh", "GNNExp. cạnh", "Ngẫu nhiên", "Tốt nhất", "Đỉnh − Shapley, CI 95%"], rows,
                [0.45, 1.05, 0.65, 0.55, 0.75, 0.75, 0.75, 0.65, 1.5], size=8.5)
        D.p(f"**Kết luận có phụ thuộc lần huấn luyện không.** Trên {len(seeds)} mô hình, trong {tot} so sánh với bốn biến thể GNNExplainer (2 độ đo × 2 cách bỏ, mọi pha bóng), Shapley hơn có ý nghĩa ở "
            f"{win} và kém có ý nghĩa ở {lose}.")
    if R.xc_rb is not None and R.xc_info is not None:
        rb, inf = R.xc_rb.set_index(["mode", "target", "metric", "method"]), R.xc_info["restricted"]
        NM = {"shapley": "Shapley đầy đủ (đồ án; tính trên \"thay trung bình\")", "restricted": "Shapley giới hạn theo mạng chuyền (ý tưởng Cefis et al.)",
              "gstarx_mean": "Giá trị HN, tính trên \"thay trung bình\"", "shapley_remove": "Shapley đầy đủ, tính trên \"xoá hẳn\"",
              "gstarx": "GStarX (giá trị HN, tính trên \"xoá hẳn\" như bài)"}
        rows = []
        for m, nm in NM.items():
            row = [nm]
            for mode in ("mean", "remove"):
                for met in ("deletion_auc", "insertion_auc"):
                    row.append(f3(rb.loc[(mode, "pred", met, m)]["mean"]))
            r = rb.loc[("mean", "pred", "deletion_auc", m)]
            rows.append(row + ["–" if m == "shapley" else f"{-r.diff_ref_minus:+.4f} {ci(-r.diff_ci_high, -r.diff_ci_low, 4)}"])
        D.table("Đối chứng có xét cấu trúc đồ thị, cùng GNN và cùng pha bóng. Cột cuối: Deletion AUC (thay trung bình) trừ của Shapley đầy đủ, CI 95%; dương là Shapley đầy đủ tốt hơn",
                ["Phương pháp", "Deletion ↓, thay TB", "Insertion ↑, thay TB", "Deletion ↓, xoá hẳn", "Insertion ↑, xoá hẳn", "Trừ Shapley, CI 95%"], rows,
                [2.5, 0.85, 0.85, 0.85, 0.85, 1.5], size=8.5, bold_rows=[0])
        D.p(f"**So với ý tưởng của Cefis et al. (2026).** Chỉ xét các nhóm nối với nhau bằng đường chuyền (trung bình {pct(inf['mean_share_admissible'])} số nhóm) cho Deletion AUC gần như bằng Shapley đầy đủ "
            f"({rb.loc[('mean', 'pred', 'deletion_auc', 'restricted')]['mean']:.4f} so với {rb.loc[('mean', 'pred', 'deletion_auc', 'shapley')]['mean']:.4f}); duyệt hết nhóm con **không** làm lời giải thích "
            f"trung thành hơn một cách đáng kể. Khác biệt nằm ở tính cộng đủ: với pha bóng từ 3 cầu thủ, bản giới hạn chỉ cộng đúng ở {pct(inf['share_exact_restricted_ge3'])} số pha, sai lệch trung bình mỗi pha "
            f"{f3(inf['mean_abs_gap_restricted'])} trên mức chênh trung bình {f3(inf['mean_abs_delta'])}; Shapley đầy đủ cộng đúng ở mọi pha (sai lệch lớn nhất {inf['max_gap_shapley']:.0e}). Điều này khớp với câu của "
            "bài: “global efficiency no longer holds in general”.")
        sm = R.xc_same.set_index(["mode", "target", "metric", "method"]) if R.xc_same is not None else None
        x = sm.loc[("remove", "pred", "deletion_auc", "gstarx")] if sm is not None else None
        hm = rb.loc[("mean", "pred", "deletion_auc", "gstarx_mean")]
        D.p("**So với GStarX (2022).** Bài này cho rằng Shapley không phù hợp với đồ thị vì không xét cấu trúc. Khi hai phương pháp tính trên **cùng một hàm giá trị** thì Shapley trung thành hơn ở cả hai cách bỏ: "
            f"trên \"thay trung bình\" {f3(rb.loc[('mean', 'pred', 'deletion_auc', 'shapley')]['mean'])} so với {f3(hm['mean'])} (hiệu {-hm.diff_ref_minus:+.3f}, CI 95% {ci(-hm.diff_ci_high, -hm.diff_ci_low)})"
            + (f"; trên \"xoá hẳn\" {f3(rb.loc[('remove', 'pred', 'deletion_auc', 'shapley_remove')]['mean'])} so với {f3(x['mean'])} (hiệu {-x.diff_ref_minus:+.3f}, CI 95% "
               f"{ci(-x.diff_ci_high, -x.diff_ci_low)})" if x is not None else "")
            + f". Nhưng Shapley của đồ án, tính trên \"thay trung bình\", **thua** GStarX khi chấm bằng cách xoá hẳn ({f3(rb.loc[('remove', 'pred', 'deletion_auc', 'shapley')]['mean'])} so với "
            f"{f3(rb.loc[('remove', 'pred', 'deletion_auc', 'gstarx')]['mean'])}). Đồ thị pha bóng chỉ có khoảng năm đỉnh nên cấu trúc ít vai trò hơn ở các bộ dữ liệu trong bài đó; {who.lower()} không kết luận cho đồ thị lớn.")
    if R.xc_pl is not None:
        rows = []
        for r in R.xc_pl.itertuples():
            d = lambda a, lo, hi: "–" if r.column == "shap" else f"{a:+.3f} {ci(lo, hi, 2)}"
            rows.append([r.name, f3(r.rho_xg_xa), f3(r.rho_buildup_nf), f3(r.stability), d(r.d_stability, r.d_stability_ci_low, r.d_stability_ci_high), f3(r.discrimination),
                         f3(r.forecast_xg_xa)])
        D.table("Điểm cầu thủ cả giải của các phương pháp giải thích, World Cup 2022: Spearman với xG + xA, Spearman với xGBuildup trong nhóm xG + xA = 0, độ ổn định hai nửa số trận, hiệu ổn định (Shapley "
                "trừ phương pháp, CI 95%), độ phân biệt, dự báo xG + xA nửa sau",
                ["Phương pháp", "ρ xG + xA", "ρ triển khai", "Ổn định", "Δ ổn định, CI 95%", "Phân biệt", "Dự báo"], rows, [2.2, 0.7, 0.75, 0.65, 1.35, 0.7, 0.65], size=9, bold_rows=[0])
        g = R.xc_pl.set_index("column")
        a, b = g.loc["gnnexplainer_n"], g.loc["ig"]
        D.p(f"Ở mức điểm cầu thủ, lợi thế của Shapley so với GNNExplainer mặt nạ đỉnh **hẹp hơn** so với bản quy từ cạnh: độ ổn định {f3(g.stability['shap'])} so với {f3(a.stability)} chưa khác biệt có ý nghĩa "
            f"({fpp(a.d_stability_p)}); độ phân biệt cao hơn ({f3(g.discrimination['shap'])} so với {f3(a.discrimination)}, CI 95% của hiệu {ci(a.d_discrimination_ci_low, a.d_discrimination_ci_high)}); tương quan với xG + xA và dự báo "
            f"ngang nhau; phân biệt người triển khai bóng thì **kém rõ** ({f3(g.rho_buildup_nf['shap'])} so với {f3(a.rho_buildup_nf)}, {fpp(a.d_buildup_p)}). Integrated Gradients ngang hoặc nhỉnh hơn Shapley ở hầu hết các cột "
            f"(ổn định {f3(b.stability)}, phân biệt {f3(b.discrimination)}), không khác biệt có ý nghĩa. Lợi thế rõ của Shapley vì vậy nằm ở độ trung thành với mô hình, không nằm ở điểm cầu thủ cả giải.")


# =============================================================================
# Bước 23: điểm cầu thủ có mang thông tin mới và có ích không
# =============================================================================
IV_ORDER = ["shap", "xai_raw", "solo", "leave_one_out", "vshap_state", "xg_xa", "xgchain", "xgbuildup", "xt_contrib", "vaep_contrib", "c_norm"]


def section_indicator(D, R, heading="5.15. Điểm cầu thủ có mang thông tin mới và có ích không", who="Đồ án", level=2):
    """Độ phân biệt, tính độc lập (Franks et al., 2016) và khả năng dự báo. ``who``: "Đồ án" / "Em"."""
    if R.iv_disc is None or R.iv_fc is None:
        return
    d, info = R.iv_disc.set_index("column"), R.iv_info
    i1 = R.iv_ind[R.iv_ind.given == "xG + xA"].set_index("column")
    i5 = R.iv_ind[R.iv_ind.given != "xG + xA"].set_index("column")
    fx, fb = (R.iv_fc[R.iv_fc.target == t].set_index("column") for t in ("xG + xA", "xGBuildup"))
    if heading:
        D.h(heading, level)
    D.p("Mục này trả lời hai câu: đề xuất một điểm cầu thủ mới thì **lợi ích** của nó là gì khi đã có các chỉ số khác, và nếu nói một tiêu "
        "chí (ví dụ độ ổn định) là quan trọng thì **chứng minh** bằng cách nào. Tương quan cao với một chỉ số đã có không trả lời được câu "
        "thứ nhất. Davis et al. (2024, trang 6992) viết: “Arguably, an evaluation that strives for high correlations with existing indicators "
        "misses the point: the goal is to design indicators that provide insights that current ones do not.” Vì vậy "
        f"{who.lower()} đo bằng các đại lượng của Franks et al. (2016), vốn được đề xuất để đánh giá chính các chỉ số thể thao, và bằng khả năng "
        "dự báo. Không có mô hình nào được huấn luyện ở mục này.")
    D.formula("Độ phân biệt (phương trình 2):  D = 1 − E_p[Var(X_p)] / Var_p(X_p)")
    D.formula("Tính độc lập (phương trình 8):  I = Var[Z_m | Z_M] / Var[Z_m] = C_mm − C_mM · C_MM⁻¹ · C_Mm")
    D.p(f"D đo chênh lệch giữa các cầu thủ lớn hơn dao động may rủi của từng người bao nhiêu (phương sai lấy mẫu ước lượng bằng bootstrap các "
        f"trận của từng đội, {info['n_boot_games']} lần, {info['n_players_ge3']} cầu thủ đá từ 3 trận). I đo phần của chỉ số m không suy ra được từ "
        "tập chỉ số M. Dự báo: điểm ở nửa đầu số trận (theo ngày) so với xG + xA và xGBuildup mỗi 90 phút ở nửa sau, "
        f"{info['n_players_ge4']} cầu thủ đá từ 4 trận thuộc {info['n_teams_ge4']} đội.")
    rows = []
    for c in IV_ORDER:
        b = i5.loc[c] if c in i5.index else None
        rows.append(["**" + d.loc[c, "name"] + "**" if c == "shap" else d.loc[c, "name"],
                     f"{f3(d.loc[c].discrimination)} {ci0(d.loc[c].ci_low, d.loc[c].ci_high, 2)}",
                     f3(i1.loc[c].independence) if c in i1.index else "–",
                     f"{f3(b.independence)} {ci0(b.ci_low, b.ci_high, 2)}" if b is not None else "–", f3(fx.loc[c].rho), f3(fb.loc[c].rho)])
    rows = [[x.replace("**", "") for x in r] for r in rows]
    D.table("Các chỉ số cầu thủ trên World Cup 2022, CI 95% trong ngoặc. D: độ phân biệt; I: tính độc lập (phần thông tin không suy ra được từ "
            "các chỉ số cho trước); hai cột cuối: Spearman giữa điểm nửa đầu số trận và thành tích nửa sau. Với xGChain, xGBuildup, xT, VAEP-lite, "
            "\"năm chỉ số\" không tính chính nó",
            ["Chỉ số", "D", "I khi đã có xG + xA", "I khi đã có năm chỉ số", "Dự báo xG + xA", "Dự báo xGBuildup"], rows,
            [1.75, 1.35, 0.9, 1.35, 0.85, 0.9], size=9, bold_rows=[0])
    s_, g_, x_ = d.loc["shap"], d.loc["xai_raw"], d.loc["xg_xa"]
    D.bullet(f"**Có thông tin mới.** Khi đã biết năm chỉ số đã có (xG + xA, xGChain, xGBuildup, xT, VAEP-lite), điểm Shapley còn "
             f"I = {f3(i5.loc['shap'].independence)} {ci0(i5.loc['shap'].ci_low, i5.loc['shap'].ci_high)}, so với {f3(i5.loc['xai_raw'].independence)} của "
             f"GNNExplainer và {f3(i5.loc['xgchain'].independence)} của xGChain. I tính cả phần nhiễu, nên phải đọc cùng D: PageRank và "
             f"bỏ-một-người có I cao nhất ({f3(i5.loc['c_norm'].independence)} và {f3(i5.loc['leave_one_out'].independence)}) nhưng gần như không dự báo "
             f"được xG + xA ({f3(fx.loc['c_norm'].rho)}) hoặc dự báo kém ({f3(fx.loc['leave_one_out'].rho)}).")
    D.bullet(f"**Phân biệt cầu thủ tốt hơn các chỉ số quen dùng.** D của Shapley là {f3(s_.discrimination)}, cao hơn GNNExplainer "
             f"({f3(g_.discrimination)}, hiệu {g_.shap_minus:+.3f}, CI 95% {ci(g_.diff_ci_low, g_.diff_ci_high)}), xG + xA ({f3(x_.discrimination)}, hiệu "
             f"{x_.shap_minus:+.3f}, CI 95% {ci(x_.diff_ci_low, x_.diff_ci_high)}) và xGChain ({f3(d.loc['xgchain'].discrimination)}). \"Một mình\" cao hơn "
             f"Shapley ({f3(d.loc['solo'].discrimination)}, hiệu {d.loc['solo'].shap_minus:+.3f}, CI 95% "
             f"{ci(d.loc['solo'].diff_ci_low, d.loc['solo'].diff_ci_high)}); PageRank không khác biệt rõ ({f3(d.loc['c_norm'].discrimination)}).")
    q = lambda c: fx.loc[c]
    D.bullet(f"**Dự báo được thành tích sau đó, nhưng không hơn mọi cách.** Với xG + xA, điểm Shapley nửa đầu đạt ρ = {f3(q('shap').rho)} "
             f"{ci0(q('shap').rho_ci_low, q('shap').rho_ci_high)}; chính xG + xA nửa đầu đạt {f3(q('xg_xa').rho)} (hiệu {q('xg_xa').d_rho:+.3f}, CI 95% "
             f"{ci(q('xg_xa').d_rho_ci_low, q('xg_xa').d_rho_ci_high)}, chưa có ý nghĩa). Shapley hơn rõ bỏ-một-người, xGChain, xT, VAEP-lite, PageRank; "
             f"ngang GNNExplainer ({f3(q('xai_raw').rho)}, CI của hiệu {ci(q('xai_raw').d_rho_ci_low, q('xai_raw').d_rho_ci_high)}) và TreeSHAP trên "
             f"VAEP-lite ({f3(q('vshap_state').rho)}); **kém \"một mình\"** ({f3(q('solo').rho)}, hiệu {q('solo').d_rho:+.3f}, CI 95% "
             f"{ci(q('solo').d_rho_ci_low, q('solo').d_rho_ci_high)}). Với xGBuildup, Shapley đạt {f3(fb.loc['shap'].rho)}, không khác biệt có ý nghĩa với "
             "các cách khác.")
    D.bullet(f"**Phần bổ sung còn yếu.** Sau khi đã biết xG + xA nửa đầu và vị trí thi đấu, tương quan riêng phần của điểm Shapley với xG + xA nửa sau là "
             f"{f3(q('shap').partial)}, CI 95% {ci(q('shap').partial_ci_low, q('shap').partial_ci_high)}, còn chứa 0; của GNNExplainer là {f3(q('xai_raw').partial)} "
             f"{ci(q('xai_raw').partial_ci_low, q('xai_raw').partial_ci_high)} và của \"một mình\" là {f3(q('solo').partial)} "
             f"{ci(q('solo').partial_ci_low, q('solo').partial_ci_high)}. {who} vì vậy không tuyên bố điểm Shapley dự báo tốt hơn các cách khác.")
    lk = info["link"]
    D.p(f"**Tiêu chí ổn định có ích thật không.** Trên {lk['xG + xA']['n_methods']} cách chấm có đủ số liệu, cách nào ổn định hơn giữa các trận thì thường dự "
        f"báo tốt hơn: tương quan hạng giữa độ ổn định và khả năng dự báo là {f2(lk['xG + xA']['spearman_stability_vs_forecast'])} với xG + xA và "
        f"{f2(lk['xGBuildup']['spearman_stability_vs_forecast'])} với xGBuildup. Điều này khớp với Franks et al. (2016, mục 2.2) “For a stable metric, we "
        "have more confidence that this year's performance will be predictive of next year's performance.” Với chỉ chín điểm dữ liệu, đây là mô tả, "
        "chưa phải bằng chứng thống kê.")
    D.p(f"**Giới hạn.** Một giải đấu, mỗi cầu thủ trung bình {info['matches_past_mean']:.1f} trận \"quá khứ\" và {info['matches_future_mean']:.1f} trận \"tương "
        f"lai\"; {pct(info['share_fringe_past_group_stage'])} số lượt đấu quá khứ là vòng bảng còn tương lai phần lớn là vòng loại trực tiếp, đối thủ khác "
        "nhau. Khoảng tin cậy ghi ở trên lấy mẫu lại theo cầu thủ; lấy mẫu lại theo đội cho cùng kết luận có / không có ý nghĩa, trừ một so sánh (xGBuildup, Shapley với PageRank: theo đội thì CI không chứa 0). "
        "Ma trận tương quan của I ước lượng bằng điểm chuẩn theo hạng, còn bài gốc dùng rank-likelihood. Độ ổn định giữa các mùa (phương trình 4 của "
        "Franks et al.) không tính được vì chỉ có một giải.")


# =============================================================================
# Căn cứ tài liệu: mỗi lập luận của đồ án ↔ bài báo (vị trí, câu trích nguyên văn) ↔ số liệu của đồ án
# Các câu trích được đọc trực tiếp từ bài (bản arXiv / bản mở) ngày 30/11/2026; không trích theo trí nhớ.
# =============================================================================
def source_rows(R) -> list[list[str]] | None:
    """Các dòng [lập luận, bài báo và vị trí, câu trích nguyên văn, số liệu của đồ án] – dùng chung cho báo cáo tổng kết, báo cáo
    tiến độ và tài liệu ôn tập (None nếu thiếu bảng hồ sơ của bước 17)."""
    pf = R.credit_profile_t if R.credit_profile_t is not None else R.credit_profile
    if pf is None:
        return None
    sel, vsel = R.sh_sel, R.vsel["selected"]
    row = lambda c: R.row(pf, c)
    me, lo, so, gx, tv, ch = (row(c) for c in (sel, "leave_one_out", "solo", "xai_norm", vsel, "xgchain"))
    gap = max(m["max_efficiency_gap"] for m in (R.sh_info_t or R.sh_info)["summary"])
    var = R.sh_var.set_index("column").rho_val_mean
    E = lambda m: R.expl(R.expl_gat, m)
    sa = R.seed_agreement_t if R.seed_agreement_t is not None else R.seed_agreement
    F = seq_facts(R)
    pos_rate = float(R.gen_poss.y.mean()) if R.gen_poss is not None else float("nan")
    wc = F["cmp"][(WC_ALL, "agg")] if F else None
    lk = read_csv(R.out / "leak_check.csv")
    B = Bench(R)
    b3 = lambda met, m, mode="mean": f3(B.g(met, m, mode)["mean"]) if B.ok else "–"
    iv5 = R.iv_ind[R.iv_ind.given != "xG + xA"].set_index("column") if R.iv_ind is not None else None
    dsc = R.iv_disc.set_index("column") if R.iv_disc is not None else None
    fc = R.iv_fc[R.iv_fc.target == "xG + xA"].set_index("column") if R.iv_fc is not None else None
    return [
        ["Phải xác định mục đích trước, mục đích quyết định độ đo",
         "Doshi-Velez & Kim (2017), mục 3 và mục 5; Davis et al. (2024), trang 7002; Amara et al. (2022), mục 4.1",
         "“The claim of the research should match the type of the evaluation.”; “critically think about the end objective of their indicators and explicitly "
         "state and discuss their added benefit over existing ones”; “The choice of explanation focus determines the explanation objective and evaluation.”",
         "Mục đích: chia xác suất cho cầu thủ. Tuyên bố: giải thích trung thành với mô hình hơn GNNExplainer, ổn định hơn khi chạy lại và khi nhiễu. Độ đo chính: Deletion / Insertion AUC mức cầu thủ"],
        ["Lời giải thích phải được đánh giá bằng số, không chỉ bằng ví dụ",
         "Nauta et al. (2023), tóm tắt, mục 1, mục 3.3",
         "“1 in 3 papers evaluate exclusively with anecdotal evidence”; “relying on such anecdotal evidence alone is insufficient”; Correctness: “Describes how "
         "faithful the explanation is w.r.t. the black box.”",
         f"Deletion AUC: Shapley {b3('deletion_auc', 'shapley')}, GNNExplainer cạnh {b3('deletion_auc', 'gnnexplainer')}, đỉnh {b3('deletion_auc', 'gnnexplainer_n')}, "
         f"ngẫu nhiên {b3('deletion_auc', 'random')} (thấp là tốt)"],
        ["Insertion: thêm dần cầu thủ quan trọng thì xác suất phải tăng nhanh",
         "Petsiuk et al. (2018), mục 4.1; AOPC: Samek et al. (2017), phương trình 11",
         "“It measures the increase in probability as more and more pixels are introduced”, “with higher AUC indicative of a better explanation”",
         f"Insertion AUC: Shapley {b3('insertion_auc', 'shapley')}, GNNExplainer cạnh {b3('insertion_auc', 'gnnexplainer')}, đỉnh {b3('insertion_auc', 'gnnexplainer_n')}"],
        ["Tính cộng đủ không chỉ Shapley có",
         "Sundararajan, Taly & Yan (2017), mục 3, Mệnh đề 1",
         "“Integrated gradients satisfy an axiom called completeness that the attributions add up to the difference between the output of F at the input x and the baseline x′.”",
         f"IG cộng thành {pct(B.scores['ig_sum_ratio']) if B.ok else '–'}; Deletion AUC {b3('deletion_auc', 'ig')} so với Shapley {b3('deletion_auc', 'shapley')}"],
        ["Giới hạn nhóm cầu thủ theo mạng chuyền bóng thì mất tính cộng đủ",
         "Cefis, Metulini & Carpita (2026), mục 2",
         "“In this case, while global efficiency no longer holds in general, symmetry and marginality are preserved within the restricted support”",
         (f"Bản giới hạn cộng đúng ở {pct(R.xc_info['restricted']['share_exact_restricted_ge3'])} pha bóng từ 3 cầu thủ; Shapley đầy đủ: mọi pha" if R.xc_info else "–")],
        ["Có ý kiến cho rằng Shapley không phù hợp với đồ thị; phải so với phương pháp có xét cấu trúc",
         "Zhang, Liu, Shah & Sun (2022), GStarX, tóm tắt và mục 4.1",
         "“We claim that the Shapley value is a non-ideal choice for graph data because it is by definition not structure-aware.”",
         (lambda rb: f"Cùng hàm giá trị, Deletion AUC: Shapley {f3(rb[('mean', 'pred', 'deletion_auc', 'shapley')])} và HN {f3(rb[('mean', 'pred', 'deletion_auc', 'gstarx_mean')])}; "
          f"trên xoá hẳn {f3(rb[('remove', 'pred', 'deletion_auc', 'shapley_remove')])} và {f3(rb[('remove', 'pred', 'deletion_auc', 'gstarx')])}")(
             R.xc_rb.set_index(["mode", "target", "metric", "method"])["mean"]) if R.xc_rb is not None else "–"],
        ["Tương quan cao với chỉ số đã có không phải mục tiêu của một chỉ số mới",
         "Davis et al. (2024), mục 5.1, trang 6992; trang 7002",
         "“Arguably, an evaluation that strives for high correlations with existing indicators misses the point: the goal is to design indicators that provide insights that "
         "current ones do not.”; “we would like to caution against looking at correlations to other success metrics”",
         (f"Tính độc lập khi đã biết năm chỉ số: Shapley {f3(iv5.loc['shap'].independence)}, GNNExplainer {f3(iv5.loc['xai_raw'].independence)}, xGChain "
          f"{f3(iv5.loc['xgchain'].independence)}" if iv5 is not None else "–")],
        ["Một chỉ số mới phải phân biệt được cầu thủ và mang thông tin mới",
         "Franks et al. (2016), mục 1; phương trình 2 và 8; mục 2.3",
         "“Discrimination: Does the metric reliably differentiate between players?”; “Independence: Does the metric provide new information?”",
         (f"Độ phân biệt: Shapley {f3(dsc.loc['shap'].discrimination)}, GNNExplainer {f3(dsc.loc['xai_raw'].discrimination)}, xG + xA "
          f"{f3(dsc.loc['xg_xa'].discrimination)}, một mình {f3(dsc.loc['solo'].discrimination)}" if dsc is not None else "–")],
        ["Chỉ số cầu thủ có thể kiểm bằng khả năng dự báo và bằng độ tin cậy chia đôi dữ liệu",
         "Davis et al. (2024), mục 5.1, trang 6992 (dự báo) và mục 5.5, trang 6993 (chia đôi)",
         "“An alternative approach is to build a predictive model based on the indicators and see if it can be used to predict the outcomes of future matches”; “split the data set "
         "into two, and then compute the correlation between the indicators computed on each dataset”",
         (f"Dự báo xG + xA nửa sau: Shapley {f3(fc.loc['shap'].rho)}, một mình {f3(fc.loc['solo'].rho)}, GNNExplainer {f3(fc.loc['xai_raw'].rho)}, xG + xA nửa đầu "
          f"{f3(fc.loc['xg_xa'].rho)}" if fc is not None else "–")],
        ["Chỉ nhìn cú sút, bàn thắng thì bỏ sót phần lớn hành động (động cơ của tiêu chí độ phủ)",
         "Decroos et al. (2019), mục 1; Decroos et al. (2020, IJCAI), tóm tắt; Bransen & Van Haaren (2018), mục 1",
         "“these approaches largely ignore actions other than goals and shots”; “rare actions like shots and goals which account for less than 2% of all on-the-ball actions”; "
         "“shots only constitute a small portion of the on-the-ball actions that football players perform during games”",
         f"{pct(pf.zero_label_share.iloc[0])} cầu thủ-trận ở World Cup có xG + xA = 0; trong pha bóng có sút, người không sút và không chuyền quyết định nhận "
         f"{pct(me.share_nonfinisher)} điểm Shapley"],
        ["Một phép chia công phải cộng lại đúng bằng dự đoán của mô hình",
         "Lundberg & Lee (2017), mục 3, Tính chất 1 (local accuracy), phương trình (5); Định lý 1. Gốc: tiên đề hiệu quả của Shapley (1953)",
         "“local accuracy requires the explanation model to at least match the output of f for the simplified input”; "
         "“Only one possible explanation model g follows Definition 1 and satisfies Properties 1, 2, and 3”",
         f"Shapley: sai lệch lớn nhất {gap:.0e}. Bỏ-một-người cộng được {pct(lo.sum_ratio)}, \"một mình\" cộng thành {pct(so.sum_ratio)}"],
        ["Lời giải thích phải trung thành với mô hình: bỏ phần được chấm quan trọng nhất thì dự đoán phải giảm mạnh",
         "Samek et al. (2017), mục III-C (MoRF, AOPC, phương trình 10–11); Petsiuk et al. (2018), mục 1 và mục 4.1 (deletion); "
         "Yuan et al. (2022), mục 7.2.1 (Fidelity+)",
         "“The deletion metric measures the drop in the probability of a class as important pixels” [are removed]; "
         "“A sharp drop, and thus a small area under the probability curve, are indicative of a good explanation.”",
         f"Bỏ cầu thủ điểm cao nhất (xác suất có sút, phần test của World Cup): Shapley {f3(me.deletion_drop)}, tối đa có thể {f3(pf.deletion_max.iloc[0])}, GNNExplainer "
         f"quy từ cạnh {f3(gx.deletion_drop)}, ngẫu nhiên {f3(pf.deletion_random.iloc[0])}; đủ đường cong và 64 trận ở mục 5.14"],
        ["Phép thử xoá có giới hạn: đầu vào sau khi xoá nằm ngoài phân phối huấn luyện",
         "Hooker et al. (2019), mục 1",
         "“Samples where a subset of the features are removed come from a different distribution”",
         f"Hàm giá trị \"xoá hẳn cầu thủ\" kém trên validation (ρ {f3(var['shap_remove'])}) so với \"thay bằng cầu thủ trung bình\" "
         f"({f3(var['shap_mean'])}); đồ án chọn cách sau và ghi rõ phép thử xoá có lợi cho Shapley"],
        ["Giá trị Shapley phụ thuộc cách định nghĩa \"vắng mặt\"; phải nêu rõ lựa chọn",
         "Sundararajan & Najmi (2020), tóm tắt; Covert et al. (2021), mục 3.1, Định nghĩa 1 và mục 4.2",
         "“There are, however, a multiplicity of ways in which the Shapley value is operationalized in the attribution problem.” "
         "“These give very different results”. Ba lựa chọn: “How the method removes features from the model”, …",
         "Hai hàm giá trị × hai đường cơ sở được báo cáo đủ; biến thể kết luận chọn trên validation, không nhìn test"],
        ["Độ đo cho lời giải thích mức cạnh của GNN: fidelity+, fidelity−, sparsity, stability",
         "Yuan et al. (2022), mục 7.2.1–7.2.3; Agarwal et al. (2023), mục \"Performance metrics\" (faithfulness, stability)",
         "“Fidelity+ is defined as the difference of accuracy (or predicted probability) between the original predictions” [and the "
         "predictions after masking out important features]; “an explanation is defined to be stable if the explanation for a given "
         "graph and its perturbed counterpart” [are similar]",
         f"GNNExplainer (test Euro): fidelity+ {f3(E('fidelity_plus'))} so với ngẫu nhiên {f3(E('fidelity_plus_random'))}; fidelity− "
         f"{f3(E('fidelity_minus'))} so với {f3(E('fidelity_minus_random'))}; stability {f2(E('stability_spearman'))} so với "
         f"{f2(E('random_pair_spearman'))}"],
        ["Một chỉ số cầu thủ tốt phải ổn định theo thời gian và phân biệt được cầu thủ",
         "Franks et al. (2016), mục 1 và mục 2.2",
         "“Stability: Does the metric measure a quantity which is stable over time?” “For a stable metric, we have more confidence "
         "that this year's performance will be predictive of next year's performance.”",
         f"Spearman giữa hai nửa số trận: Shapley {f2(me.stability)}, GNNExplainer {f2(gx.stability)}, xGChain {f2(ch.stability)}"],
        ["Hai lời giải thích được so bằng độ đo đồng thuận về thứ hạng và về nhóm đứng đầu",
         "Krishna et al. (2022), tóm tắt và mục 3.2",
         "“state-of-the-art explanation methods often disagree in terms of the explanations they output”; “Rank correlation computes "
         "Spearman's rank correlation coefficient between feature rankings”",
         f"Giữa ba seed: Spearman cả giải {f2(sa.season_p90_spearman.min())}–{f2(sa.season_p90_spearman.max())}, cùng cầu thủ đứng đầu "
         f"ở {pct(sa.possession_top1_agreement.min())}–{pct(sa.possession_top1_agreement.max())} pha bóng"],
        ["GNNExplainer không cho một phép chia cộng đủ",
         "Ying et al. (2019), tóm tắt và mục 4.1–4.2",
         "“identifies a compact subgraph structure and a small subset of node features that have a crucial role”; “remove low values "
         "in M through thresholding”. Bài không nêu tính chất cộng tính nào của mask",
         "Trọng số cạnh được chuẩn hoá cho tổng bằng 1, không có đơn vị; đồ án chỉ so thứ hạng, không so độ lớn"],
        ["Không lấy trọng số chú ý của GAT làm lời giải thích",
         "Jain & Wallace (2019), tóm tắt (kết quả trên mô hình ngôn ngữ; áp sang GAT là suy rộng)",
         "“learned attention weights are frequently uncorrelated with gradient-based measures of feature importance”; “standard "
         "attention modules do not provide meaningful explanations”",
         "Đồ án giải thích bằng GNNExplainer và Shapley, không dùng hệ số chú ý"],
        ["VAEP chỉ nhìn ba hành động gần nhất, nên giải thích nó chỉ chia công cho người thực hiện các hành động cuối",
         "Decroos et al. (2019), mục 3.1, 4.1, 4.2",
         "“we only consider the previous three actions”; “we chose k=10 based on domain knowledge and preliminary experiments”",
         f"TreeSHAP trên VAEP-lite: {pct(tv.zero_share)} cầu thủ tham gia nhận đúng 0 điểm (Shapley {pct(me.zero_share)})"],
        ["Dữ liệu lệch lớp thì phải báo AUC-PR bên cạnh AUC-ROC",
         "Saito & Rehmsmeier (2015), tóm tắt và mục về PRC",
         "“the visual interpretability of ROC plots in the context of imbalanced datasets can be deceptive”; “the baseline of PRC is "
         "determined by the ratio of positives (P) and negatives (N) as y = P / (P + N)”",
         (f"{pct(pos_rate)} possession có sút; GAT đạt AUC-ROC {f3(wc.auc_roc)} nhưng AUC-PR {f3(wc.auc_pr)}" if wc is not None else "–")],
        ["Rò rỉ nhãn: đặc trưng chứa thông tin về nhãn mà lẽ ra không được có",
         "Kaufman, Rosset & Perlich (2011), tóm tắt",
         "“leakage is essentially the introduction of information about the data mining target, which should not be legitimately "
         "available to mine from”",
         (f"Cắt chuỗi ngay trước cú sút làm riêng đặc trưng \"hành động cuối có hỏng không\" đạt AUC {f3(lk.auc_last_fail.iloc[0])}; sau "
          f"khi cắt đối xứng còn {f2(lk.auc_last_fail.iloc[1])}" if lk is not None and len(lk) == 2 else "–")],
    ]


def section_sources(D, R, heading="4.7. Căn cứ tài liệu của các tiêu chí và lựa chọn phương pháp", who="Đồ án", level=2):
    """Bảng "lập luận – bài báo – câu trích – số liệu". ``who``: chủ ngữ ("Đồ án" / "Em")."""
    rows = source_rows(R)
    if rows is None:
        return
    pf = R.credit_profile_t if R.credit_profile_t is not None else R.credit_profile
    if heading:
        D.h(heading, level)
    D.p(f"Mỗi tiêu chí đánh giá và mỗi lựa chọn phương pháp của đồ án đều dựa trên một công bố cụ thể. Bảng dưới ghi, cho từng lập "
        f"luận: bài báo và vị trí trong bài, câu bài báo viết (trích nguyên văn, {who.lower()} đọc trực tiếp từ bài ngày 30/11 và 01/12/2026), và số "
        "liệu tương ứng của đồ án trên World Cup 2022. Bài báo cho thấy tiêu chí có gốc trong tài liệu; số liệu cho thấy tiêu chí có "
        "hậu quả đo được trên bài toán này.")
    D.table("Căn cứ tài liệu của từng lập luận. Câu trích giữ nguyên tiếng Anh; phần trong ngoặc vuông là phần nối cho đủ ý, không "
            "thuộc câu trích", ["Lập luận trong đồ án", "Bài báo và vị trí", "Bài báo viết", "Số liệu của đồ án"], rows,
            [1.5, 1.45, 2.35, 1.9], aligns=["left"] * 4, size=8.5)
    D.p("**Những chỗ cách tính của đồ án khác với bài gốc.** Đồ án dùng cùng khái niệm nhưng công thức cụ thể có khác, và cần nói rõ "
        "khi trích: (i) Samek et al. và Petsiuk et al. làm trên ảnh, xoá dần các vùng điểm ảnh; đồ án xoá dần cầu thủ, trên toàn bộ đường "
        "cong (mục 5.14), riêng bảng hồ sơ ở mục 5.9 chỉ xoá một cầu thủ. (ii) Yuan et al. định nghĩa stability là mức thay đổi của lời giải thích khi "
        "đầu vào bị nhiễu (thấp là tốt); đồ án đo Spearman giữa mask gốc và mask sau nhiễu (cao là tốt). (iii) Yuan et al. tính "
        "sparsity từ tỉ lệ đặc trưng được chọn là quan trọng; đồ án tính phần khối lượng mask nằm trong 30% cạnh đứng đầu. (iv) Franks "
        "et al. định nghĩa stability bằng tỉ lệ phương sai giữa các mùa; đồ án chỉ có một giải đấu nên đo Spearman giữa hai nửa số "
        "trận. (v) Davis et al. nêu dự báo kết quả các trận sau; đồ án dự báo thành tích của chính cầu thủ ở các trận sau. (vi) Độ phân biệt của Franks et al. tính trên cả mùa; "
        "đồ án tính trên một giải, mỗi đội 3 đến 7 trận. (vii) VAEP-lite của đồ án dự đoán \"có sút\" thay cho \"ghi bàn / thủng lưới\" và dùng HistGradientBoosting, nên số liệu "
        "của nó không so được với số trong Decroos et al.")
    D.p(f"**Tiêu chí chưa có bài báo đứng sau.** Tiêu chí độ phủ (không cầu thủ tham gia nào bị bỏ sót) là do {who.lower()} suy từ mục đích "
        "chia công cho mọi người tham gia; chưa tìm được công bố khoa học nào đặt tên tiêu chí này. **Động cơ** của nó thì có bài bình duyệt: "
        "Decroos et al. (2019; 2020) và Bransen & Van Haaren (2018) đều nêu rằng các chỉ số dựa trên cú sút và bàn thắng bỏ qua phần lớn hành động; "
        "bài giới thiệu xGChain và xGBuildup của Lawrence (2018) cũng xuất phát từ đó. Số liệu của đồ án: "
        f"{pct(pf.zero_label_share.iloc[0])} cầu thủ-trận ở World Cup có xG + xA = 0. Tiên đề hiệu quả của Shapley (1953) được ghi "
        "theo cách phát biểu lại trong Lundberg & Lee (2017); bản gốc năm 1953 chưa được đọc lại.")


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
    B_ = Bench(R)
    bench_summary = ""
    if B_.ok:
        b = lambda met, m, mode="mean": f3(B_.g(met, m, mode)["mean"])
        w_, l_, t_ = B_.all_gx_worse()
        bench_summary = (
            f"Mục đích của lời giải thích là chia công, nên nó được đánh giá trước hết bằng độ trung thành với mô hình. Trên 64 trận World Cup 2022, Shapley đạt "
            f"Deletion AUC {b('deletion_auc', 'shapley')} và Insertion AUC {b('insertion_auc', 'shapley')}, so với {b('deletion_auc', 'gnnexplainer')} và "
            f"{b('insertion_auc', 'gnnexplainer')} của GNNExplainer quy từ cạnh, {b('deletion_auc', 'gnnexplainer_n')} và {b('insertion_auc', 'gnnexplainer_n')} của "
            f"GNNExplainer mặt nạ đỉnh, {b('deletion_auc', 'ig')} và {b('insertion_auc', 'ig')} của Integrated Gradients (mốc ngẫu nhiên {b('deletion_auc', 'random')}, "
            f"tốt nhất có thể {b('deletion_auc', 'best')} và {b('insertion_auc', 'best')}); hơn có ý nghĩa ở {w_}/{t_} so sánh với các biến thể GNNExplainer, kể cả khi bỏ "
            "cầu thủ theo cách Shapley không được tính trên đó. Ở mức cạnh thì GNNExplainer có fidelity+ cao hơn. ")
    sh_summary = bench_summary + (
        f"Về tương quan với xG + xA trên tập test Euro, điểm Shapley đạt Spearman {f3(S['sel'].rho_mean)} với xG + xA, so với {f3(S['gx'].rho_mean)} của điểm "
        f"GNNExplainer (quy từ cạnh; {S['vs_gx']}), {f3(S['chain'].rho_mean)} của xGChain, {f3(S['vaep'].rho_mean)} của đóng góp VAEP-lite và "
        f"{f3(S['pr'].rho_mean)} của PageRank. Điểm Shapley ổn định giữa các trận hơn (Spearman giữa hai nửa số trận "
        f"{f2(S['stab_sel'].rho_split_half)} so với {f2(S['stab_gx'].rho_split_half)} của GNNExplainer"
        + (f"; trên World Cup {f2(S['stab_sel_t'].rho_split_half)} so với {f2(S['stab_gx_t'].rho_split_half)}" if S["stab_sel_t"] is not None else "")
        + "), và khi bỏ cầu thủ có giá trị "
        f"Shapley cao nhất thì xác suất dự đoán giảm {f3(S['del_sel'])}, so với {f3(S['del_gx'])} khi chọn theo GNNExplainer quy từ cạnh và "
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
        "(possession → cú sút; AUC-ROC, AUC-PR, F1) và **bài toán giải thích** (độ trung thành với mô hình, độ ổn định). Dự đoán là bước giữa; "
        "lời giải thích mới là đích, vì từ nó mới có điểm số của cầu thủ. Tương quan Spearman với xG + xA được dùng như một phép kiểm tra "
        "ngoài mô hình, không phải độ đo chính (mục 1.1).")
    section_purpose(D, R)
    D.h("1.2. Đóng góp của đồ án", 2)
    D.p("Đóng góp chính là bullet đầu; các bullet sau là phần kiểm chứng và các phát hiện đi kèm. Đồ án không đề xuất kiến trúc mạng mới hay thuật toán "
        "mới: GATv2, GNNExplainer, Shapley đều có sẵn; cái mới nằm ở cách dùng cho bài toán chia công ở mức cầu thủ và ở cách kiểm chứng.")
    D.bullet("**Định giá cầu thủ bằng giá trị Shapley chính xác trên GNN** (đóng góp chính): mỗi possession là một trò chơi "
             "hợp tác giữa các cầu thủ tham gia; vì mỗi possession có nhiều nhất 11 cầu thủ nên duyệt hết mọi nhóm con thay vì "
             "lấy mẫu, cho phần đóng góp cộng lại đúng bằng dự đoán của mô hình. Hai hàm giá trị và hai đường cơ sở được so "
             "sánh, biến thể kết luận chọn trên validation.")
    D.bullet("**So sánh có kiểm định** giữa điểm Shapley và các cách ghi công khác (GNNExplainer, đối chứng mask đều, PageRank, "
             "xT, VAEP-lite, xGChain, xGBuildup) trên một bộ tiêu chí: tương quan với xG + xA, khả năng phân biệt người triển "
             "khai bóng, độ ổn định giữa các trận, tính cộng đủ và phép thử xoá cầu thủ; lặp lại trên World Cup 2022 không tinh chỉnh.")
    D.bullet("**So sánh phương pháp giải thích trên cùng một mô hình** (mục 5.14): Deletion AUC, Insertion AUC, AOPC, độ lặp lại, độ ổn định, với bốn "
             "biến thể GNNExplainer, Integrated Gradients và hai mốc chính xác, đo bằng hai cách bỏ cầu thủ, trong đó một cách Shapley không được tính trên đó.")
    D.bullet("**Đo giá trị của điểm cầu thủ** bằng độ phân biệt, tính độc lập (Franks et al., 2016) và khả năng dự báo (mục 5.15).")
    D.bullet("**Ba đối chứng cho chính lựa chọn phương pháp**: TreeSHAP trên VAEP-lite quy về cầu thủ (có cần GNN không), hai "
             "cách chấm bỏ-một-người và một mình (có cần xét mọi nhóm con không), và Shapley trên ba mô hình khác seed (kết quả "
             "có phụ thuộc lần huấn luyện không); kèm chỉ số tương tác Shapley giữa hai cầu thủ.")
    D.bullet("**Kiểm tra cách biểu diễn pha bóng thành đồ thị**: đo mức mất thông tin do gộp cạnh, chỉ ra thông tin bị mất có ảnh "
             "hưởng là trạng thái cuối của chuỗi, và cho thấy bằng thực nghiệm rằng đưa nó vào làm dự đoán tốt hơn nhưng phép chia "
             "công cho cầu thủ xấu đi (mục 5.12, 5.13).")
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
    section_related_work(D)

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
        "**cạnh có hướng** là đường chuyền passer → recipient (gộp các đường chuyền lặp lại giữa cùng một cặp có hướng: A→B, B→A, "
        "A→B cho hai cạnh; mục 5.12 đo mức gộp này và ảnh hưởng của nó), kèm vector đặc trưng mức đồ thị. "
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
    D.bullet("**Bước 9 – Kiểm tra chính cách biểu diễn đồ thị**: đo mức gộp cạnh và ảnh hưởng của nó tới dự đoán; dựng lại đồ thị "
             "theo bốn biến thể giữ thêm thông tin (bỏ gộp, thứ tự trên cạnh, thứ tự trên đỉnh, trạng thái cuối), huấn luyện lại GAT "
             "cùng cấu hình và so cả dự đoán lẫn giá trị Shapley với mô hình chính (mục 5.12, 5.13).")
    D.bullet("**Bước 10 – Đánh giá theo mục đích**: so Shapley với bốn biến thể GNNExplainer và Integrated Gradients bằng Deletion / Insertion AUC, "
             "độ lặp lại và độ ổn định (mục 5.14); đo điểm cầu thủ có thông tin mới và có ích không (mục 5.15).")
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
    section_sources(D, R)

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
        "một đặc trưng. Mục 5.12 và 5.13 đo trực tiếp phần thông tin bị mất này: thứ làm GAT kém VAEP-lite không phải việc gộp "
        "cạnh hay thứ tự các đường chuyền mà là trạng thái cuối của chuỗi (bóng kết thúc ở đâu), và đưa nó vào đồ thị thì GAT "
        "tiến sát VAEP-lite nhưng phép chia công cho cầu thủ xấu đi. GNN không được chọn vì độ chính xác. Nó được chọn vì đầu vào của nó là "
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
    section_info_loss(D, R)
    section_sequence(D, R)
    section_benchmark(D, R)
    section_indicator(D, R)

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
    F21 = seq_facts(R)
    if F21 is not None:
        a21, e21, v21 = (F21["cmp"][(WC_ALL, k)] for k in ("agg", "end", "vaep"))
        q21, c21, c20 = F21["qual"][(WC_ALL, "end")], F21["conc"][(WC_ALL, "end")], F21["conc"][(WC_ALL, "agg")]
        D.bullet("**Đồ thị gộp làm mất thông tin, và đây là một đánh đổi có chủ ý** (mục 5.12, 5.13): gộp cạnh và mất thứ tự đường "
                 "chuyền không ảnh hưởng đo được tới dự đoán hay tới giá trị Shapley; thứ có ảnh hưởng là trạng thái cuối của chuỗi. "
                 f"Thêm nó vào đồ thị đưa AUC-ROC trên World Cup từ {f3(a21.auc_roc)} lên {f3(e21.auc_roc)} (VAEP-lite {f3(v21.auc_roc)}), "
                 f"nhưng {pct(c21.last_player_share_of_abs_phi)} điểm của một pha bóng dồn vào người giữ bóng cuối (đồ thị gộp: "
                 f"{pct(c20.last_player_share_of_abs_phi)}) và tương quan của điểm cầu thủ với xG + xA giảm từ {f3(q21.rho_xg_xa_old)} "
                 f"xuống {f3(q21.rho_xg_xa_new)}. Mô hình được giải thích trong đồ án vì vậy không phải mô hình dự đoán tốt nhất có thể; "
                 "một hướng tiếp theo là tìm cách đưa trạng thái cuối vào như bối cảnh chung của pha bóng thay vì gắn cho một cầu thủ, "
                 "rồi kiểm tra lại phép chia.")
    else:
        D.bullet("**GNN chưa vượt VAEP-lite về dự đoán**: biểu diễn đồ thị tĩnh làm mất thứ tự thời gian của chuỗi chuyền. Hướng cải "
                 "tiến: đồ thị động/temporal (chuỗi snapshot nối bằng cạnh thời gian như đã đề xuất ở báo cáo 12/09), hoặc thêm "
                 "đặc trưng trạng thái cuối.")
    D.bullet("Mô hình cây vẫn giải thích được bằng TreeSHAP; khác biệt là ở phạm vi: VAEP-lite nhìn ba hành động gần nhất, GNN nhìn "
             "mọi cầu thủ của pha bóng (mục 5.8).")
    if explainer_adds:
        D.bullet("**Biên độ fidelity nhỏ nhưng trọng số cạnh có giá trị**: đồ thị possession rất nhỏ (5–6 cạnh) nên fidelity tuyệt đối "
                 "thấp và chênh lệch với ngẫu nhiên không lớn, song đối chứng mask đều cho thấy w_e cải thiện rõ xếp hạng cầu thủ "
                 "(mục 5.4). Hướng tiếp theo: đánh giá bằng ground-truth nhân tạo (synthetic motifs) và nhờ người làm chuyên môn bóng đá đánh giá.")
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
        "(5) xét theo mục đích chia công, trên cùng một GNN và 64 trận World Cup chưa từng thấy, Shapley trung thành với mô hình hơn mọi biến thể GNNExplainer đã thử "
        + (f"(Deletion AUC {f3(B_.g('deletion_auc', 'shapley')['mean'])} so với {f3(B_.g('deletion_auc', 'gnnexplainer')['mean'])} khi quy từ cạnh và "
           f"{f3(B_.g('deletion_auc', 'gnnexplainer_n')['mean'])} khi dùng mặt nạ đỉnh, thấp là tốt; mục 5.14) " if B_.ok else "")
        + "và ổn định hơn khi chạy lại và khi đầu vào bị nhiễu; kết quả giữ trên ba mô hình khác seed; lợi thế đó không nằm ở tương quan với xG + xA (TreeSHAP trên VAEP-lite và điểm \"một mình\" đạt ngang hoặc hơn), không nằm ở mức cạnh "
        "(GNNExplainer có fidelity+ cao hơn), và Integrated Gradients bám rất sát; điểm cầu thủ thu được có độ phân biệt cao hơn xG + xA và GNNExplainer, mang thông "
        "tin không suy ra được từ các chỉ số đã có, nhưng không dự báo thành tích sau đó tốt hơn GNNExplainer (mục 5.15); "
        "(6) phát hiện và khắc phục rò rỉ nhãn qua cách cắt possession và lỗi hàm mục tiêu khi giải thích theo lô; "
        "(7) đồ thị gộp làm mất trạng thái cuối của chuỗi, đó là lý do GAT dự đoán kém VAEP-lite, nhưng giữ lại nó thì điểm "
        "dồn về người giữ bóng cuối và điểm cầu thủ kém đi, còn việc gộp cạnh hay mất thứ tự đường chuyền thì không ảnh hưởng đo "
        "được (mục 5.12, 5.13). Mã nguồn, "
        "cấu hình và kiểm thử được tổ chức để tái lập toàn bộ kết quả bằng một chuỗi lệnh (scripts 01 → 24).")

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
        "Cefis, M., Metulini, R., & Carpita, M. (2026). A model-based restricted Shapley value to measure the players' contribution to shot actions in football. Computational Statistics, 41, 106. doi:10.1007/s00180-026-01783-x.",
        "Hiller, T. (2015). The importance of players in teams of the German Bundesliga in the season 2012/2013 – a cooperative game theory approach. Applied Economics Letters, 22(4), 324–329.",
        "Auer, B. R., & Hiller, T. (2015). On the evaluation of soccer players: a comparison of a new game-theoretical approach to classic performance measures. Applied Economics Letters, 22(14), 1100–1107.",
        "Dick, U., Tavakol, M., & Brefeld, U. (2021). Rating Player Actions in Soccer. Frontiers in Sports and Active Living, 3, 682986.",
        "Bekkers, J., & Sahasrabudhe, A. (2023). A Graph Neural Network deep-dive into successful counterattacks. MIT Sloan Sports Analytics Conference 2023; arXiv:2411.17450.",
        "Jiang, J. H., Cai, J., & Kyrillidis, A. (2025). Unveiling Hidden Pivotal Players with GoalNet. arXiv:2503.09737.",
        "Akkas, S., & Azad, A. (2024). GNNShap: Scalable and Accurate GNN Explanation using Shapley Values. The Web Conference (WWW) 2024; arXiv:2401.04829.",
        "Samek, W., Binder, A., Montavon, G., Lapuschkin, S., & Müller, K.-R. (2017). Evaluating the visualization of what a deep neural network has learned. IEEE Transactions on Neural Networks and Learning Systems, 28(11). arXiv:1509.06321.",
        "Petsiuk, V., Das, A., & Saenko, K. (2018). RISE: Randomized Input Sampling for Explanation of Black-box Models. BMVC 2018. arXiv:1806.07421.",
        "Hooker, S., Erhan, D., Kindermans, P.-J., & Kim, B. (2019). A Benchmark for Interpretability Methods in Deep Neural Networks. NeurIPS 2019. arXiv:1806.10758.",
        "Sundararajan, M., & Najmi, A. (2020). The Many Shapley Values for Model Explanation. ICML 2020, PMLR 119, 9269–9278.",
        "Covert, I. C., Lundberg, S., & Lee, S.-I. (2021). Explaining by Removing: A Unified Framework for Model Explanation. Journal of Machine Learning Research, 22(209), 1–90.",
        "Krishna, S., Han, T., Gu, A., et al. (2022). The Disagreement Problem in Explainable Machine Learning: A Practitioner's Perspective. arXiv:2202.01602.",
        "Jain, S., & Wallace, B. C. (2019). Attention is not Explanation. NAACL-HLT 2019, 3543–3556.",
        "Franks, A. M., D'Amour, A., Cervone, D., & Bornn, L. (2016). Meta-analytics: tools for understanding the statistical properties of sports metrics. Journal of Quantitative Analysis in Sports, 12(4), 151–165.",
        "Saito, T., & Rehmsmeier, M. (2015). The Precision-Recall Plot Is More Informative than the ROC Plot When Evaluating Binary Classifiers on Imbalanced Datasets. PLoS ONE, 10(3), e0118432.",
        "Kaufman, S., Rosset, S., & Perlich, C. (2011). Leakage in Data Mining: Formulation, Detection, and Avoidance. KDD 2011.",
        "Doshi-Velez, F., & Kim, B. (2017). Towards A Rigorous Science of Interpretable Machine Learning. arXiv:1702.08608.",
        "Sundararajan, M., Taly, A., & Yan, Q. (2017). Axiomatic Attribution for Deep Networks. ICML 2017. arXiv:1703.01365.",
        "Amara, K., Ying, R., Zhang, Z., et al. (2022). GraphFramEx: Towards Systematic Evaluation of Explainability Methods for Graph Neural Networks. Learning on Graphs 2022. arXiv:2206.09677.",
        "Nauta, M., Trienes, J., Pathak, S., et al. (2023). From Anecdotal Evidence to Quantitative Evaluation Methods: A Systematic Review on Evaluating Explainable AI. ACM Computing Surveys. doi:10.1145/3583558.",
        "Davis, J., Bransen, L., Devos, L., Jaspers, A., Meert, W., Robberechts, P., Van Haaren, J., & Van Roy, M. (2024). Methodology and evaluation in sports analytics: challenges, approaches, and lessons learned. Machine Learning, 113, 6977–7010. doi:10.1007/s10994-024-06585-0.",
        "Decroos, T., Bransen, L., Van Haaren, J., & Davis, J. (2020). VAEP: An Objective Approach to Valuing On-the-Ball Actions in Soccer (Extended Abstract). IJCAI 2020, 4696–4700. doi:10.24963/ijcai.2020/648.",
        "Arcara, A., Baiocchi, F., & Petrilli, L. (2025). SoccerAI. University of Bologna, trang dự án: alessioarcara.github.io/SoccerAI (truy cập 01/12/2026).",
        "Zúñiga-Leyton, E., Cornejo, L., Díaz, V., Feres, F., & Márquez, R. (2026). Evaluating player relevance in football teams through cooperative game theory. Scientific Reports, 16, 19808. doi:10.1038/s41598-026-50405-5.",
        "Schmid, M., Schöpf, M., & Kolbinger, O. (2025). Getting NBA Shots in Context: Analysing Basketball Shots with Graph Embeddings. International Journal of Computer Science in Sport, 24(1). doi:10.2478/ijcss-2025-0005.",
        "Zhang, S., Liu, Y., Shah, N., & Sun, Y. (2022). GStarX: Explaining Graph Neural Networks with Structure-Aware Cooperative Games. NeurIPS 2022. arXiv:2201.12380.",
        "Sun, H., Xiong, Y., Wu, R., et al. (2025). MVP-Shapley: Feature-based Modeling for Evaluating the Most Valuable Player in Basketball. arXiv:2506.04602.",
        "Bransen, L., & Van Haaren, J. (2018). Measuring football players' on-the-ball contributions from passes during games. MLSA 2018. arXiv:1810.02252.",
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
                "python -X utf8 scripts/18_external_test.py config_wc2022.yaml --source-config config.yaml",
                "python -X utf8 scripts/20_graph_info_loss.py",
                "python -X utf8 scripts/21_sequence_variant.py --stage build | train --variant V --seed S | eval | shapley --variant V | agree",
                "python -X utf8 scripts/22_explainer_benchmark.py --stage values | tune | scores | metrics | edges | stability | report",
                "python -X utf8 scripts/22_explainer_benchmark.py --model-seed 43 --stage values | edgemask | tune | scores | metrics | report   (và 44)",
                "python -X utf8 scripts/23_indicator_value.py config_wc2022.yaml --source-config config.yaml",
                "python -X utf8 scripts/24_extra_comparators.py config_wc2022.yaml --source-config config.yaml",
                "python -X utf8 scripts/tools/verify_numbers.py   (kiểm số bằng đường tính độc lập)",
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
    ap.add_argument("--date", default="01/12/2026")
    a = ap.parse_args()
    cfg = load_config(a.config)
    cfg_t = load_config(a.target_config) if Path(a.target_config).exists() else None
    p = build(cfg, cfg_t, ROOT / a.out, a.date)
    print("Đã tạo", p)
