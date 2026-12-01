"""So trùng giữa đồ án này (A) và đồ án tốt nghiệp (B, chỉ ĐỌC): mã nguồn, văn bản báo cáo, số liệu kết quả.

Dùng: python -X utf8 scripts/tools/check_overlap_datn.py D:/ai/XAI-sports-knowledge-discovery [thư mục khác ...]
"""
import difflib
import glob
import os
import re
import sys
from collections import Counter

A = "D:/dacntt--main"
SKIP = ("__pycache__", ".venv", "node_modules", "/.git/", "site-packages")
ok = lambda p: not any(k in p.replace("\\", "/") for k in SKIP)


def code_lines(p):
    out = []
    for line in open(p, encoding="utf-8", errors="ignore"):
        s = re.sub(r"\s+", " ", line.split("#")[0].strip())
        if len(s) >= 25 and not s.startswith(("import ", "from ", '"""', "'''")):
            out.append(s)
    return out


def toks(t):
    return re.findall(r"[\wÀ-ỹ]+", t.lower())


def grams(ts, n=8):
    return {tuple(ts[i:i + n]) for i in range(len(ts) - n + 1)}


def doc_text(p):
    try:
        if p.endswith(".docx"):
            import docx
            d = docx.Document(p)
            return "\n".join([x.text for x in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])
        if p.endswith(".pdf"):
            import fitz
            return "\n".join(pg.get_text() for pg in fitz.open(p))
        return open(p, encoding="utf-8", errors="ignore").read()
    except Exception as e:                      # file hỏng / đang mở: bỏ qua, có báo
        print("   (không đọc được)", p, type(e).__name__)
        return ""


def find(root, exts, skip_own=True):
    out = [p for e in exts for p in glob.glob(f"{root}/**/*{e}", recursive=True) if ok(p)]
    return [p for p in out if not os.path.basename(p).startswith("~$")]


mine_py = [p for d in ("src", "scripts", "tests") for p in find(f"{A}/{d}", [".py"])]
new_py = [p for p in mine_py if os.path.basename(p) in ("22_explainer_benchmark.py", "23_indicator_value.py", "benchmark.py", "advisor_questions.py",
                                                         "build_progress_01_12.py", "test_explainer_benchmark.py")]
mine_docs = [f"{A}/{n}" for n in ("BaoCaoTienDo_01-12-2026.docx", "BaoCaoTienDo_30-11-2026.docx", "BaoCaoTongKet_XAI_GNN.docx", "TaiLieuOnTap_DoAn.docx")]
Ttxt = {p: toks(doc_text(p)) for p in mine_docs}

for B in sys.argv[1:]:
    print("=" * 100, "\nB =", B)
    py_b = find(B, [".py"])
    py_b = [p for p in py_b if "dacntt--main" not in p.replace("\\", "/")]          # bản sao của chính A trong thư mục gộp
    lb = {p: code_lines(p) for p in py_b}
    cnt = Counter(x for v in lb.values() for x in set(v))
    for name, files in (("toàn bộ mã", mine_py), ("mã mới hôm nay (bước 22, 23)", new_py)):
        la = {p: code_lines(p) for p in files}
        tot = sum(len(v) for v in la.values())
        sh = [x for v in la.values() for x in v if x in cnt]
        print(f"[MÃ] {name}: {len(files)} file, {tot} dòng dài; trùng y hệt với B ({len(py_b)} file): {len(sh)} = {100 * len(sh) / max(tot, 1):.1f}%")
        for x in sorted(set(sh))[:12]:
            print("      =", x[:130])
    best = []
    for p in mine_py:
        v = code_lines(p)
        if len(v) >= 10:
            r, q = max(((difflib.SequenceMatcher(None, v, w, autojunk=False).ratio(), q) for q, w in lb.items() if len(w) >= 10), default=(0, ""))
            best.append((r, os.path.relpath(p, A), os.path.relpath(q, B) if q else "-"))
    print("[MÃ] cặp file giống nhất:", *[f"{r:.2f} {a} <-> {b}" for r, a, b in sorted(best, reverse=True)[:4]], sep="\n      ")
    docs_b = [p for p in find(B, [".docx", ".md", ".tex", ".pdf"]) if "dacntt--main" not in p.replace("\\", "/")]
    gb = {}
    for q in docs_b:
        for g in grams(toks(doc_text(q))):
            gb.setdefault(g, q)
    print(f"[VĂN BẢN] B có {len(docs_b)} tài liệu")
    for p, t in Ttxt.items():
        ga = grams(t)
        sh = [g for g in ga if g in gb]
        print(f"   {os.path.basename(p):36s} cụm 8 chữ trùng: {len(sh):4d}/{len(ga):6d} = {100 * len(sh) / max(len(ga), 1):.2f}%")
        i, runs = 0, []
        S = set(sh)
        while i < len(t) - 7:
            if tuple(t[i:i + 8]) in S:
                j = i
                while j < len(t) - 7 and tuple(t[j:j + 8]) in S:
                    j += 1
                runs.append((j - i + 7, i))
                i = j
            else:
                i += 1
        for n, i in sorted(runs, reverse=True)[:5]:
            print(f"        » ({n} chữ; {os.path.basename(gb[tuple(t[i:i + 8])])[:50]})", " ".join(t[i:i + n])[:200])
    txtb = "\n".join(doc_text(q) for q in docs_b if q.endswith((".md", ".docx", ".tex")))
    code_b = "\n".join(open(q, encoding="utf-8", errors="ignore").read() for q in py_b)
    print("[CHỦ ĐỀ] số lần xuất hiện (tài liệu B / mã B):")
    for k in ("shapley", "integrated gradient", "insertion", "deletion", "aopc", "gnnexplainer", "pgexplainer", "hybrid centrality", "world cup", "euro 2024", "xgchain",
              "meta-analytics|franks", "discrimination", "doshi|nauta|graphframex|amara", "cefis"):
        print(f"      {k:32s} {len(re.findall(k, txtb, re.I)):5d} / {len(re.findall(k, code_b, re.I)):5d}")
