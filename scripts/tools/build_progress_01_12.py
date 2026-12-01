"""Báo cáo ngày 01/12/2026: mục đích → tuyên bố → độ đo → kết quả, và trả lời 20 câu hỏi của thầy ở buổi vấn đáp.
Mọi số liệu đọc từ outputs/ qua scripts/make_report.py (cần đã chạy bước 20 – 23). Không ghi đè báo cáo 30/11."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src"), str(ROOT / "scripts" / "tools")]

import advisor_questions as A  # noqa: E402
import make_report as M  # noqa: E402
from xai_football.config import load_config  # noqa: E402

f2, f3, pct, ci = M.f2, M.f3, M.pct, M.ci
OUT = ROOT / "BaoCaoTienDo_01-12-2026.docx"
UMBRELLA = "Hệ thống trí tuệ nhân tạo có thể giải thích (XAI) trong bài toán đánh giá và khám phá tri thức thể thao"
R = M.Results(load_config(str(ROOT / "config.yaml")), load_config(str(ROOT / "config_wc2022.yaml")))
B = M.Bench(R)
assert B.ok and R.iv_fc is not None, "chưa chạy bước 22 / 23"
D = M.Doc(M.TEMPLATE, OUT)
D.set_title_date("BÁO CÁO TIẾN ĐỘ ĐỒ ÁN", "MỤC ĐÍCH, ĐỘ ĐO VÀ TRẢ LỜI 20 CÂU HỎI – NGÀY 01/12/2026")
paras = D.d.paragraphs
assert paras[7].text.startswith("Đề tài:") and paras[8].text.startswith("Hướng nghiên cứu")
for i, text in ((7, f"Đề tài đăng ký: {UMBRELLA}"), (8, f"Tên đề tài cụ thể: {M.TOPIC}")):
    for r in paras[i].runs[1:]:
        r._r.getparent().remove(r._r)
    paras[i].runs[0].text = text

D.p("Ở buổi vấn đáp thầy yêu cầu em xác định rõ mục đích, từ đó chọn độ đo, và nếu nói lời giải thích của em tốt hơn GNNExplainer thì phải chỉ ra tốt hơn ở tiêu chí nào. Báo cáo này trả lời "
    "theo đúng thứ tự đó. Mục 1 là phần chính; mục 2 trả lời lần lượt 20 câu; các mục sau là số liệu chi tiết và căn cứ tài liệu. Báo cáo này **không huấn luyện mô hình GNN nào**: mọi phép so chạy trên "
    "mô hình đã lưu, trên 64 trận World Cup 2022 mà mô hình chưa từng thấy. Trong dòng \"Căn cứ\" ở mục 2, các số mục 1.x, 2.5, 4.7, 5.x là của báo cáo tổng kết.")

M.section_purpose(D, R, heading="1. Mục đích, tuyên bố, độ đo và kết quả", who="Em", level=1)

D.h("2. Trả lời 20 câu hỏi", 1)
group = None
for g, n, q, a, src in A.answers(R, M):
    if g != group:
        D.h(f"2.{['Về đồ thị và đặc trưng', 'Về tính mới và đóng góp', 'Về giải thích và đánh giá lời giải thích'].index(g) + 1}. {g}", 2)
        group = g
    D.p(f"**Câu {n}. {q}**", after=2)
    D.d.paragraphs[-1].paragraph_format.keep_with_next = True
    D.p(a, after=2)
    D.p(f"Căn cứ: {src}.", after=7, italic=True, size=10)

M.section_benchmark(D, R, heading="3. So sánh các phương pháp giải thích trên cùng một mô hình", who="Em", level=1)
M.section_indicator(D, R, heading="4. Điểm cầu thủ có mang thông tin mới và có ích không", who="Em", level=1)
M.section_sources(D, R, heading="5. Căn cứ tài liệu cho từng lập luận và từng tiêu chí", who="Em", level=1)

D.h("6. Những điều em sửa so với các báo cáo trước", 1)
D.bullet("**\"GNNExplainer xếp cầu thủ ngang chọn ngẫu nhiên\" chỉ đúng khi quy trọng số cạnh về cầu thủ.** Dùng mặt nạ đỉnh và dò tham số theo đúng độ đo so sánh thì GNNExplainer tốt hơn ngẫu nhiên rõ rệt "
         f"(Deletion AUC {f3(B.g('deletion_auc', 'gnnexplainer_n')['mean'])} so với {f3(B.g('deletion_auc', 'random')['mean'])}). Shapley vẫn hơn, nhưng khoảng cách nhỏ hơn em đã báo cáo.")
D.bullet("**Đích đo.** Trước đây em đo mức giảm xác suất có sút, trong khi với pha bóng ŷ < 0,5 GNNExplainer giải thích lớp \"không sút\". Phép so mới đo theo lớp được dự đoán cho mọi phương pháp; bản cũ "
         "vẫn được tính và cho cùng kết luận.")
D.bullet("**\"Chỉ Shapley cộng đủ thành dự đoán\" là chưa đúng.** Integrated Gradients cũng cộng đủ; trong các cách chấm từ bảng v(S) thì mới chỉ có Shapley.")
D.bullet("**\"Shapley không yếu rõ ở tiêu chí nào\" là chưa đúng.** Nó thua GNNExplainer ở việc phân biệt người triển khai bóng và ở fidelity+ mức cạnh.")
pl = R.xc_pl.set_index("column")
D.bullet(f"**\"Shapley ổn định hơn GNNExplainer\" phải nói hẹp lại.** Đúng khi chạy lại và khi đầu vào bị nhiễu. Giữa hai nửa số trận thì Shapley hơn bản quy từ cạnh, nhưng chưa hơn có ý nghĩa bản mặt nạ đỉnh "
         f"({f3(pl.stability['shap'])} và {f3(pl.stability['gnnexplainer_n'])}).")
D.bullet("**\"Duyệt hết mọi nhóm con\" không làm lời giải thích trung thành hơn đáng kể.** Giới hạn nhóm theo mạng chuyền bóng (ý tưởng của Cefis et al., 2026) cho Deletion AUC gần như bằng; cái được của duyệt hết là tính cộng đủ.")
D.bullet("**\"Cần GNN, mô hình cây không thay được\" em chưa chứng minh được.** TreeSHAP trên VAEP-lite cho nhiều cầu thủ 0 điểm vì VAEP-lite chỉ nhìn ba hành động cuối, không phải vì nó là mô hình cây.")

D.h("7. Giới hạn", 1)
D.bullet("Độ trung thành chứng minh lời giải thích đúng với mô hình, chưa chứng minh đúng với bóng đá; chưa có người làm chuyên môn xác nhận.")
D.bullet("Chưa tái lập Cefis, Metulini & Carpita (2026) trên dữ liệu của họ; em mới đặt ý tưởng giới hạn nhóm của họ lên GNN của em để so (mục 3).")
D.bullet("Khi chấm bằng cách xoá hẳn cầu thủ, GStarX (2022) hơn Shapley của em; nếu Shapley cũng tính trên cách đó thì Shapley hơn (mục 3). Phần tra cứu công bố không phải tổng quan hệ thống.")
D.bullet("Điểm cầu thủ không dự báo thành tích các trận sau tốt hơn GNNExplainer và kém cách chấm \"một mình\" (mục 4).")
D.bullet("Tiêu chí độ phủ: động cơ có bài bình duyệt, tên và cách đo tiêu chí là của em.")
D.bullet("Ba mô hình được so cùng kiến trúc GAT; kiểm thử trên một giải đấu.")

D.h("8. Nội dung xin ý kiến", 1)
for i, (h, t) in enumerate([
    ("Về mục đích và tuyên bố.", "Em chọn mục đích là chia công cho cầu thủ theo mô hình và tuyên bố là phương pháp giải thích trung thành với mô hình hơn GNNExplainer, ổn định hơn khi chạy lại và khi nhiễu. Thầy thấy chọn như vậy đã đúng ý chưa ạ?"),
    ("Về độ đo.", "Deletion AUC và Insertion AUC mức cầu thủ làm độ đo chính đã đủ chưa, hay thầy muốn thêm độ đo nào khác ạ?"),
    ("Về phần chưa có.", "Trong hai việc: tái lập Cefis et al. (2026) trên dữ liệu của họ, và nhờ người làm chuyên môn bóng đá đánh giá, thầy thấy việc nào nên làm trước ạ?"),
], start=1):
    D.p(f"**Câu {i}. {h}** {t}", after=5)
D.p("")
D.p("Em xin chân thành cảm ơn thầy đã đọc và góp ý cho em", align="right", italic=True)
D.save()
print("Đã tạo", OUT)
