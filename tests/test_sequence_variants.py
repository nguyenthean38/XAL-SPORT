"""Kiểm thử cho bước 20–21: đếm mức gộp và các biến thể đồ thị giữ trình tự.

Ca chính là đúng ví dụ nêu ở buổi vấn đáp: A chuyền cho B, B chuyền lại cho A, A chuyền cho B lần nữa.
"""
import sys
from collections import namedtuple
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

torch = pytest.importorskip("torch")
pytest.importorskip("torch_geometric")

from xai_football.graphs.info_loss import collapse_stats, pass_pairs  # noqa: E402
from xai_football.graphs.possession_graph import (  # noqa: E402
    EDGE_FEATURES, EDGE_FEATURES_SEQ, NODE_FEATURES, iter_possessions_fast, possession_to_graph)
from xai_football.graphs.sequence_variants import NODE_FEATURES_SEQN, last_order, to_variant  # noqa: E402

A, B, C = 11, 22, 33
Row = namedtuple("Row", "match_id possession team y play_pattern period")
ROW = Row(1, 1, "Đội thử", 0, "Regular Play", 1)


def make_events(passes: list[tuple[int, int, float, float]]) -> pd.DataFrame:
    """Chuỗi đường chuyền (người chuyền, người nhận, x đầu, x cuối) → bảng sự kiện tối thiểu, đã sắp theo thời gian."""
    rows = []
    for a, b, x0, x1 in passes:
        rows.append(dict(player_id=float(a), type="Pass", x=x0, y=0.5, end_x=x1, end_y=0.4, pass_recipient_id=float(b),
                         under_pressure=False, pass_outcome="Complete", pass_length=abs(x1 - x0) * 120.0,
                         dist_goal=1.0 - x0, position="Center Midfield", duration=1.0, period=1))
    return pd.DataFrame(rows)


ABA = make_events([(A, B, 0.30, 0.40), (B, A, 0.40, 0.35), (A, B, 0.35, 0.70)])


def test_merged_graph_gives_two_edges_for_a_b_a_b():
    """A→B, B→A, A→B: bản gộp có 2 cạnh (không phải 1, không phải 3); A→B mang tỉ trọng 2/3 và đặc trưng trung bình."""
    d = possession_to_graph(ROW, ABA)
    assert d.player_ids.tolist() == [A, B]
    assert d.edge_index.t().tolist() == [[0, 1], [1, 0]]
    assert d.edge_attr.shape == (2, len(EDGE_FEATURES))
    np.testing.assert_allclose(d.edge_attr[:, 0].numpy(), [2 / 3, 1 / 3], rtol=1e-6)
    end_x = EDGE_FEATURES.index("mean_end_x")
    assert d.edge_attr[0, end_x].item() == pytest.approx((0.40 + 0.70) / 2)       # hai đường chuyền A→B bị lấy trung bình


def test_sequential_graph_keeps_three_ordered_edges():
    """Biến thể giữ trình tự: 3 cạnh theo đúng thứ tự, mỗi cạnh giữ đặc trưng riêng, cột 0 là thứ tự thời gian."""
    d = possession_to_graph(ROW, ABA, aggregate=False)
    assert d.edge_index.t().tolist() == [[0, 1], [1, 0], [0, 1]]
    assert d.edge_attr.shape == (3, len(EDGE_FEATURES_SEQ)) and len(EDGE_FEATURES_SEQ) == len(EDGE_FEATURES)
    np.testing.assert_allclose(d.edge_attr[:, 0].numpy(), [1 / 3, 2 / 3, 1.0], rtol=1e-6)
    end_x = EDGE_FEATURES.index("mean_end_x")
    np.testing.assert_allclose(d.edge_attr[:, end_x].numpy(), [0.40, 0.35, 0.70], rtol=1e-6)
    # đỉnh, đặc trưng đỉnh, đặc trưng mức đồ thị và nhãn giống hệt bản gộp
    d0 = possession_to_graph(ROW, ABA)
    assert torch.equal(d.x, d0.x) and torch.equal(d.u, d0.u) and torch.equal(d.y, d0.y)


def test_variants():
    multi, seq, seqn = (to_variant(ROW, ABA, v) for v in ("multi", "seq", "seqn"))
    np.testing.assert_allclose(multi.edge_attr[:, 0].numpy(), [1 / 3] * 3, rtol=1e-6)      # không có thông tin thứ tự
    assert torch.equal(multi.edge_attr[:, 1:], seq.edge_attr[:, 1:])
    assert seqn.x.shape[1] == len(NODE_FEATURES) + 1 == len(NODE_FEATURES_SEQN)
    assert torch.equal(seqn.x[:, :-1], seq.x) and torch.equal(seqn.edge_attr, seq.edge_attr)
    # A xuất hiện lần cuối ở sự kiện thứ 3 (chỉ số 2 trên 3 sự kiện), B ở sự kiện thứ 2 (chỉ số 1)
    np.testing.assert_allclose(seqn.x[:, -1].numpy(), [2 / 3, 1 / 3], rtol=1e-6)
    with pytest.raises(ValueError):
        to_variant(ROW, ABA, "agg")


def test_end_state_variant():
    """Biến thể ``end``: trạng thái cuối nằm trên đỉnh của người đang có bóng, các đỉnh khác bằng 0."""
    from xai_football.graphs.sequence_variants import NODE_FEATURES_END, end_state
    # A→B, B→A, A→B: đường chuyền cuối tới B, kết thúc ở (0.70, 0.40) → B đang có bóng
    assert end_state(ABA) == (B, 0.70, 0.40)
    d = to_variant(ROW, ABA, "end")
    assert d.x.shape[1] == len(NODE_FEATURES_END) == len(NODE_FEATURES) + 5
    i = NODE_FEATURES_END.index("is_last")
    assert d.x[:, i].tolist() == [0.0, 1.0]                                   # thứ tự đỉnh: A, B
    assert d.x[0, i:].abs().sum().item() == 0.0
    np.testing.assert_allclose(d.x[1, i + 1:i + 3].numpy(), [0.70, 0.40], rtol=1e-6)
    dist = float(np.hypot((1 - 0.70) * 120, (0.40 - 0.5) * 80) / 120)
    assert d.x[1, i + 3].item() == pytest.approx(dist, rel=1e-5)
    assert torch.equal(d.x[:, :i], to_variant(ROW, ABA, "seqn").x)             # phần còn lại giống hệt ``seqn``
    # sự kiện cuối là một pha dẫn bóng của A tới (0.80, 0.50) → A đang có bóng ở điểm đến
    carry = dict(player_id=float(A), type="Carry", x=0.6, y=0.5, end_x=0.80, end_y=0.50, pass_recipient_id=np.nan,
                 under_pressure=False, pass_outcome=None, pass_length=np.nan, dist_goal=0.4, position="Center Midfield",
                 duration=1.0, period=1)
    ev = pd.concat([make_events([(A, B, 0.3, 0.4), (B, A, 0.4, 0.6)]), pd.DataFrame([carry])], ignore_index=True)
    assert end_state(ev) == (A, 0.80, 0.50)


def test_last_order_receiver_only():
    """Cầu thủ chỉ nhận bóng (không có sự kiện riêng) nhận giá trị 1, cùng quy ước với đặc trưng ``order``."""
    ev = make_events([(A, B, 0.2, 0.3), (B, C, 0.3, 0.5)])
    np.testing.assert_allclose(last_order(ev, [A, B, C]), [0.0, 0.5, 1.0])


def test_collapse_stats_levels():
    s = collapse_stats(pass_pairs(ABA))
    assert (s["n_passes"], s["n_edges"], s["merged_passes"], s["max_multiplicity"], s["n_merged_edges"]) == (3, 2, 1, 2, 1)
    assert s["compression"] == pytest.approx(1.5) and s["has_reciprocal"] and s["level"] == 2
    # mỗi cầu thủ chuyền một lần → không lặp
    assert collapse_stats([(A, B), (B, C)])["level"] == 0
    # A chuyền hai lần cho hai người khác nhau → không cạnh nào bị gộp nhưng thứ tự giữa hai cạnh của A không còn
    s1 = collapse_stats([(A, B), (B, A), (A, C)])
    assert s1["level"] == 1 and s1["merged_passes"] == 0 and s1["compression"] == 1.0
    assert collapse_stats([])["n_passes"] == 0


def test_two_players_many_passes_is_the_extreme_case():
    """Trường hợp cực đoan của câu hỏi: 2 cầu thủ chuyền qua lại 12 lần → bản gộp 2 cạnh, biến thể giữ trình tự 12 cạnh."""
    ev = make_events([(A, B, 0.3, 0.4) if k % 2 == 0 else (B, A, 0.4, 0.3) for k in range(12)])
    s = collapse_stats(pass_pairs(ev))
    assert (s["n_passes"], s["n_edges"], s["compression"]) == (12, 2, 6.0)
    assert possession_to_graph(ROW, ev).edge_index.size(1) == 2
    assert possession_to_graph(ROW, ev, aggregate=False).edge_index.size(1) == 12


def test_default_graphs_unchanged_on_real_data():
    """Tham số ``aggregate`` mới không được làm đổi đồ thị mặc định: dựng lại phải trùng từng số với đồ thị đã lưu."""
    proc = ROOT / "data" / "processed"
    if not (proc / "graphs" / "test.pt").exists():
        pytest.skip("Chưa có data/processed/graphs")
    saved = torch.load(proc / "graphs" / "test.pt", weights_only=False)[:150]
    keys = {(int(g.match_id), int(g.possession)): g for g in saved}
    events, poss = pd.read_parquet(proc / "events.parquet"), pd.read_parquet(proc / "possessions.parquet")
    poss = poss[[k in keys for k in zip(poss.match_id, poss.possession)]]
    n = 0
    for row, g in iter_possessions_fast(events, poss):
        d, d0 = possession_to_graph(row, g), keys[(int(row.match_id), int(row.possession))]
        assert torch.equal(d.x, d0.x) and torch.equal(d.edge_index, d0.edge_index)
        assert torch.equal(d.edge_attr, d0.edge_attr) and torch.equal(d.u, d0.u)
        seq = possession_to_graph(row, g, aggregate=False)
        assert seq.edge_index.size(1) == collapse_stats(pass_pairs(g))["n_passes"] >= d.edge_index.size(1)
        n += 1
    assert n == len(saved)
