"""Tạo bản RÚT GỌN của bộ slide thuyết trình (khoảng 20 phút) từ bản đầy đủ, bằng cách giữ lại một số trang.

Không dựng lại nội dung: chỉ bỏ trang khỏi ThuyetTrinh_Shapley_XAI_GNN.pptx, nên hai bản luôn cùng số liệu.
Dùng: python -X utf8 scripts/slides/make_short_deck.py   (chạy sau build_slides_talk.js)
Đầu ra: ThuyetTrinh_Shapley_XAI_GNN_rutgon.pptx
"""
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "ThuyetTrinh_Shapley_XAI_GNN.pptx"
DST = ROOT / "ThuyetTrinh_Shapley_XAI_GNN_rutgon.pptx"
SKILL = Path("C:/Users/ADMIN/.claude/skills/synced/91521eb8-0312-457d-b875-96c5d14c1046_874e1fb0-1ed2-4a3f-a2b7-0e6e8219799e/pptx/scripts")
# Số trang (theo bản đầy đủ) được giữ: bìa, vấn đề, khoảng trống, câu hỏi, pipeline, dữ liệu, điểm cắt, rò rỉ nhãn, đồ thị,
# kiến trúc, kết quả World Cup, trò chơi hợp tác, trực giác, ví dụ, 5 kết quả, bảng tổng hợp, xếp hạng, kiểm chứng,
# hạn chế, kết luận, cảm ơn.
KEEP = [1, 4, 5, 6, 7, 9, 10, 11, 12, 15, 19, 24, 25, 27, 31, 32, 33, 34, 35, 36, 37, 38, 40, 41, 43]

if __name__ == "__main__":
    tmp = Path(tempfile.mkdtemp(prefix="deck_short_"))
    try:
        zipfile.ZipFile(SRC).extractall(tmp)
        pres = tmp / "ppt" / "presentation.xml"
        xml = pres.read_text(encoding="utf-8")
        lst = re.search(r"<p:sldIdLst>(.*?)</p:sldIdLst>", xml, re.S)
        entries = re.findall(r"<p:sldId [^>]*/>", lst.group(1))
        assert max(KEEP) <= len(entries), f"bản đầy đủ chỉ có {len(entries)} trang"
        kept = [e for i, e in enumerate(entries, start=1) if i in KEEP]
        dropped_ids = {re.search(r'\bid="(\d+)"', e).group(1) for i, e in enumerate(entries, start=1) if i not in KEEP}
        xml = xml.replace(lst.group(0), "<p:sldIdLst>" + "".join(kept) + "</p:sldIdLst>")
        for sid in dropped_ids:                                   # bỏ trang khỏi danh sách phần (section) nữa
            xml = re.sub(rf'<p14:sldId id="{sid}"\s*/>', "", xml)
        xml = re.sub(r'<p14:section [^>]*>\s*<p14:sldIdLst>\s*</p14:sldIdLst>\s*</p14:section>', "", xml)   # phần rỗng
        xml = re.sub(r'<p14:section [^>]*>\s*<p14:sldIdLst\s*/>\s*</p14:section>', "", xml)
        pres.write_text(xml, encoding="utf-8")
        subprocess.run([sys.executable, str(SKILL / "clean.py"), str(tmp)], check=True, capture_output=True)
        if DST.exists():
            DST.unlink()
        with zipfile.ZipFile(DST, "w", zipfile.ZIP_DEFLATED) as z:
            ct = tmp / "[Content_Types].xml"
            z.write(ct, "[Content_Types].xml")
            for f in sorted(tmp.rglob("*")):
                if f.is_file() and f != ct:
                    z.write(f, f.relative_to(tmp).as_posix())
        print(f"{DST.name}: giữ {len(kept)} / {len(entries)} trang")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
