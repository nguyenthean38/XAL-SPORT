"""Báo cáo ngày 30/11/2026: trả lời ba điểm còn dở ở buổi vấn đáp (đồ thị có làm mất thông tin không, vì sao GNN dự đoán kém
VAEP-lite, đã có công bố quốc tế nào làm bài toán này chưa).
Mọi số liệu đọc từ outputs/ qua lớp Results của scripts/make_report.py (cần đã chạy bước 20 và mọi giai đoạn của bước 21)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import make_report as M  # noqa: E402
from xai_football.config import load_config  # noqa: E402

f2, f3, pct, ci = M.f2, M.f3, M.pct, M.ci
OUT = ROOT / "BaoCaoTienDo_30-11-2026.docx"
UMBRELLA = "Hệ thống trí tuệ nhân tạo có thể giải thích (XAI) trong bài toán đánh giá và khám phá tri thức thể thao"
WC, EU = M.WC_ALL, M.EU_TEST

cfg = load_config(str(ROOT / "config.yaml"))
cfg_t = load_config(str(ROOT / "config_wc2022.yaml"))
R = M.Results(cfg, cfg_t)
F = M.seq_facts(R)
assert F is not None and R.il_sum is not None and R.il_diag is not None, "chưa chạy bước 20 / 21"
D = M.Doc(M.TEMPLATE, OUT)
D.set_title_date("BÁO CÁO TIẾN ĐỘ ĐỒ ÁN", "PHẢN HỒI BUỔI VẤN ĐÁP – NGÀY 30/11/2026")
paras = D.d.paragraphs
assert paras[7].text.startswith("Đề tài:") and paras[8].text.startswith("Hướng nghiên cứu")
for i, text in ((7, f"Đề tài đăng ký: {UMBRELLA}"), (8, f"Tên đề tài cụ thể: {M.TOPIC}")):
    for r in paras[i].runs[1:]:
        r._r.getparent().remove(r._r)
    paras[i].runs[0].text = text

S_ = R.il_sum.set_index("dataset")
e, w = S_.loc["Euro 2024 (mọi split)"], S_.loc["World Cup 2022"]
T = R.il_tests["World Cup 2022"]
dg = R.il_diag[(R.il_diag.dataset == "World Cup 2022") & (R.il_diag.n_passes_bin == "tất cả")].set_index("model")
A, B = "A. Đặc trưng của đồ thị gộp (không cấu trúc)", "B. A + trạng thái cuối của chuỗi"
cm, lg, q, cc, pair = F["cmp"], F["long"], F["qual"], F["conc"], F["pair"]
agg, end, seq, multi, vaep = (cm[(WC, v)] for v in ("agg", "end", "seq", "multi", "vaep"))
seeds_w = F["seeds"][WC]
n_models = len(F["variants"]) * len(F["sel"]["seeds"])

# =========================================================================== 1
D.h("1. Ba điểm còn dở ở buổi vấn đáp và câu trả lời ngắn", 1)
D.p("Em nghe lại bản ghi âm buổi vấn đáp và ghi ra ba điểm mà hôm đó em trả lời chưa đủ, chưa có số liệu: hai câu hỏi của thầy và "
    f"một nhận định của chính em. Em đã chạy thêm thực nghiệm để trả lời. Phần này **có huấn luyện thêm** {n_models} mô hình GAT trên các biến thể đồ thị ({len(F['variants'])} biến thể × "
    f"{len(F['sel']['seeds'])} seed) và một mô hình đối chứng; mô hình chính và mọi số liệu đã báo cáo trước đây giữ nguyên.")
D.p("**Điểm 1 (câu hỏi của thầy).** Nếu hai, ba cầu thủ chuyền qua lại nhiều lần thì đồ thị chỉ còn một, hai cạnh trong khi thực tế có mười mấy đường "
    "chuyền. A chuyền cho B, B chuyền lại cho A, rồi A chuyền cho B lần nữa thì là mấy cạnh? Đồ thị như vậy có làm mất thông tin không?")
D.p(f"Trả lời ngắn: A→B, B→A, A→B cho **2 cạnh** (em đã viết thành kiểm thử tự động), thứ tự ba đường chuyền không còn. Việc gộp có "
    f"thật: {pct(w.share_poss_level2)} pha bóng của World Cup có cạnh bị gộp và {pct(w.share_passes_merged)} đường chuyền không còn cạnh "
    f"riêng. Nhưng trường hợp thầy nêu không xuất hiện trong dữ liệu: pha bóng chỉ có 2 cầu thủ có nhiều nhất "
    f"{int(max(e.max_passes_two_player_graph, w.max_passes_two_player_graph))} đường chuyền, pha bóng từ 10 đường chuyền luôn có ít nhất "
    f"{int(min(e.min_players_when_ge10_passes, w.min_players_when_ge10_passes))} cầu thủ. Và khi em dựng lại đồ thị không gộp, có thứ tự, "
    f"rồi huấn luyện lại thì AUC-ROC không đổi ({f3(seq.auc_roc)} so với {f3(agg.auc_roc)} trên World Cup), giá trị Shapley của cầu thủ "
    "cũng gần như không đổi (mục 2, mục 3).")
D.p("**Điểm 2 (nhận định của em hôm đó).** Khi trả lời câu trên, em nói VAEP-lite dự đoán cao hơn GAT vì nó nhìn từng hành động.")
D.p(f"Trả lời ngắn: nhận định đó chưa trúng. Thứ đồ thị làm mất và có ảnh hưởng không phải thứ tự từng hành động mà là **trạng "
    f"thái cuối của chuỗi**: bóng đang ở đâu, trong chân ai ngay trước điểm cắt. Một mô hình cây trên đúng các đặc trưng của đồ thị gộp "
    f"đạt AUC-ROC {f3(dg.loc[A].auc_roc)}; thêm ba con số về vị trí bóng cuối cùng thì lên {f3(dg.loc[B].auc_roc)}, ngang VAEP-lite "
    f"({f3(vaep.auc_roc)}). Đưa trạng thái cuối vào đồ thị thì GAT lên {f3(end.auc_roc)} (từ {f3(agg.auc_roc)}).")
ke, k0, qe = cc[(WC, "end")], cc[(WC, "agg")], q[(WC, "end")]
D.p(f"Nhưng có một đánh đổi em cần trình thầy: trên mô hình biết trạng thái cuối, {pct(ke.last_player_share_of_abs_phi)} điểm Shapley của "
    f"một pha bóng dồn vào người giữ bóng cuối (mô hình hiện tại: {pct(k0.last_player_share_of_abs_phi)}), tương quan của điểm cầu thủ với "
    f"xG + xA giảm từ {f3(qe.rho_xg_xa_old)} xuống {f3(qe.rho_xg_xa_new)}, độ ổn định giảm từ {f2(qe.stability_old)} xuống {f2(qe.stability_new)}. "
    "Vì mục tiêu của đồ án là chia công cho mọi cầu thủ tham gia, em đề nghị giữ đồ thị hiện tại và ghi rõ đánh đổi này (mục 3).")
D.p("**Điểm 3 (câu hỏi của thầy).** Đã có công bố quốc tế nào làm bài toán như của em chưa? Hôm đó em chỉ trả lời được là từng thành phần đã có.")
D.p("Trả lời ngắn: em đã tra và đọc lại. Bài gần nhất là Cefis, Metulini & Carpita (2026, Computational Statistics): chia công của một pha "
    "dứt điểm cho cầu thủ bằng giá trị Shapley, hàm giá trị lấy từ một mô hình XGBoost, các nhóm con bị giới hạn theo mạng chuyền bóng. "
    "Trong các bài em đọc được, chưa có bài nào dùng GNN trên đồ thị chuyền bóng của từng pha bóng, lấy chính dự đoán của GNN làm hàm "
    "giá trị và tính Shapley chính xác cho mọi cầu thủ. Bảng đối chiếu ở mục 4.")

# =========================================================================== 2, 3, 4
M.section_info_loss(D, R, heading="2. Trả lời điểm 1 và điểm 2: đồ thị possession làm mất thông tin gì", who="Em", level=1)
M.section_sequence(D, R, heading="3. Thử giữ lại thông tin bị mất: bốn biến thể đồ thị", who="Em", level=1)
D.h("4. Trả lời điểm 3: các công bố gần với đề tài", 1)
M.section_related_work(D, heading=None, who="Em")

# =========================================================================== 5
M.section_sources(D, R, heading="5. Căn cứ tài liệu cho từng lập luận và từng tiêu chí", who="Em", level=1)

D.h("6. Những điều em phải ghi nhận", 1)
qs_ = q[(WC, "seq")]
D.bullet("**Mô hình được giải thích không phải mô hình dự đoán tốt nhất.** GAT trên đồ thị gộp thua VAEP-lite và thua chính nó khi có "
         f"thêm trạng thái cuối ({f3(agg.auc_roc)} so với {f3(vaep.auc_roc)} và {f3(end.auc_roc)}). Giá trị Shapley giải thích trung thành "
         "mô hình đang dùng, và mô hình đó không nhìn vị trí bóng lúc kết thúc. Em đã viết rõ điều này trong báo cáo tổng kết "
         "(mục 5.12, 5.13 và mục Thảo luận).")
D.bullet("**Nhận định của em ở buổi vấn đáp về VAEP-lite chưa chính xác.** VAEP-lite hơn không phải vì nó nhìn từng hành động theo thứ "
         "tự, mà vì điểm possession của nó là xác suất tại hành động cuối trước điểm cắt, tức nó gần như chỉ nhìn trạng thái cuối.")
D.bullet(f"**Biến thể giữ thứ tự không phải một cải tiến.** Dự đoán ngang đồ thị gộp, còn điểm cầu thủ tương quan với xG + xA thấp hơn "
         f"một chút ({f3(qs_.rho_xg_xa_new)} so với {f3(qs_.rho_xg_xa_old)}, CI 95% của hiệu {ci(qs_.d_rho_ci_low, qs_.d_rho_ci_high)}). "
         "Em báo cáo nó như một phép kiểm tra, không đề nghị đổi sang.")
D.bullet("**Giới hạn của thực nghiệm mới.** Giá trị Shapley trên hai biến thể chỉ tính với seed 42 (dự đoán thì đủ ba seed). Trạng thái "
         "cuối được gắn vào đỉnh của người giữ bóng cuối; em chưa thử đưa nó vào đặc trưng mức đồ thị, nơi nó là bối cảnh chung và không "
         "thuộc về cầu thủ nào. Kiến trúc GATv2 chỉ dùng đặc trưng cạnh để tính hệ số chú ý, nên kết luận \"thứ tự trên cạnh không giúp "
         "gì\" là kết luận cho kiến trúc này; vì vậy em đã thử thêm thứ tự trên đỉnh, và nó cũng chỉ giúp rất ít "
         f"({cm[(WC, 'seqn')].d_auc_roc:+.3f} AUC-ROC).")
D.bullet("**Giới hạn của phần tra cứu công bố.** Em tìm bằng công cụ tìm kiếm trên web trong ngày 30/11/2026, không phải một tổng quan "
         "hệ thống. Hai bài năm 2025 và 2026 em chỉ đọc được tóm tắt; hai bài của Hiller (2015) em đọc qua tóm tắt và qua mô tả lại "
         "trong Cefis et al. (2026). Em phát biểu điểm khác của đồ án là \"trong các bài em đọc được\", không phát biểu là chưa ai làm.")

# =========================================================================== 6
D.h("7. Việc đã thêm vào mã nguồn và báo cáo", 1)
D.bullet("scripts/20_graph_info_loss.py: đếm mức gộp, AUC theo mức gộp và theo số đường chuyền, mô hình cây chẩn đoán (không huấn luyện GNN).")
D.bullet("scripts/21_sequence_variant.py: dựng bốn biến thể đồ thị, huấn luyện GAT, so dự đoán, tính và so giá trị Shapley. Mô hình "
         "mới lưu tên riêng (gat_<biến thể>_seed*.pt), không ghi đè gì của các bước trước.")
D.bullet(f"Kiểm thử tự động cho đúng ví dụ A→B, B→A, A→B (2 cạnh khi gộp, 3 cạnh có thứ tự khi không gộp) và cho việc đồ thị mặc định "
         f"không đổi sau khi sửa mã; toàn bộ bộ kiểm thử hiện có {M.N_TESTS} hàm.")
D.bullet("Báo cáo tổng kết: thêm mục 2.5 (công bố gần với đề tài), 4.7 (căn cứ tài liệu của các tiêu chí), 5.12, 5.13, một ý trong "
         "mục Thảo luận và 17 tài liệu tham khảo mới.")

D.h("8. Nội dung xin ý kiến", 1)
qs = [
    ("Về mô hình chính.", "Em đề nghị giữ đồ thị gộp làm đầu vào của mô hình được giải thích, và trình bày biến thể có trạng thái cuối "
     "như một phân tích đánh đổi giữa độ chính xác của dự đoán và chất lượng của phép chia công. Thầy thấy lập luận này đã đủ chưa ạ, "
     "hay thầy muốn mô hình chính phải là mô hình dự đoán tốt nhất?"),
    ("Về trạng thái cuối.", "Em có nên thử thêm cách đưa trạng thái cuối vào đặc trưng mức đồ thị (bối cảnh chung, không gắn cho cầu thủ "
     "nào) trước hạn nộp không ạ? Khi đó phần của trạng thái cuối sẽ nằm trong đường cơ sở v(∅), còn giá trị Shapley chia phần còn lại."),
    ("Về điểm mới của đồ án.", "Bảng ở mục 4 và câu phát biểu \"trong các bài em đọc được, chưa có bài nào kết hợp cả ba điều\" đã đủ chặt "
     "chưa ạ? Thầy có biết công bố nào gần hơn mà em nên đọc không ạ?"),
]
for i, (head, body) in enumerate(qs, start=1):
    D.p(f"**Câu {i}. {head}** {body}", after=5)

D.p("")
D.p("Em xin chân thành cảm ơn thầy đã đọc và góp ý cho em", align="right", italic=True)
D.save()
print("Đã tạo", OUT)
