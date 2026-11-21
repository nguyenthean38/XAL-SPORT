"""Kiểm thử độ đo giải thích trên đồ thị ngẫu nhiên."""
import torch
import pytest
from torch_geometric.data import Data

from xai_football.explain.metrics import (
    fidelity, mask_similarity, normalise_mask, random_fidelity, stability, topk_mask)
from xai_football.models.gnn import GraphClassifier


def _graph():
    g = torch.Generator().manual_seed(1)
    ei = torch.tensor([[0, 1, 2, 3, 1, 4], [1, 2, 3, 4, 3, 0]])
    return Data(x=torch.randn(5, 16, generator=g), edge_index=ei, edge_attr=torch.randn(6, 7, generator=g),
                u=torch.randn(1, 13, generator=g))


def test_topk_and_normalise():
    m = torch.tensor([0.1, 0.9, 0.3, 0.0, 0.5, 0.2])
    keep = topk_mask(m, 0.3)  # ceil(1.8) = 2 cạnh
    assert keep.sum() == 2 and keep[1] and keep[4]
    w = normalise_mask(m)
    assert w.sum() == pytest.approx(1.0)
    assert normalise_mask(torch.zeros(4)).sum() == pytest.approx(1.0)


@pytest.mark.parametrize("arch", ["gcn", "gat"])
def test_fidelity_and_stability_run(arch):
    model = GraphClassifier(arch, 16, 7, 13, hidden=32, layers=2, heads=4).eval()
    g = _graph()
    mask = torch.rand(6)
    r = fidelity(model, g, mask, 0.3)
    assert set(r) == {"y_hat", "fidelity_plus", "fidelity_minus", "sparsity", "n_edges"}
    assert 0 <= r["fidelity_plus"] <= 1 and 0 <= r["sparsity"] <= 1 and r["n_edges"] == 6
    rr = random_fidelity(model, g, 0.3, samples=2)
    assert 0 <= rr["fidelity_plus_random"] <= 1
    s = stability(lambda h: torch.rand(6), g, mask, noise=0.05, samples=2)
    assert -1 <= s["stability_cosine"] <= 1
    sim = mask_similarity(mask, mask)
    assert sim["spearman"] == pytest.approx(1.0) and sim["cosine"] == pytest.approx(1.0, abs=1e-6)
