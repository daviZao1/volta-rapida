"""Testes da análise curva a curva."""
from pathlib import Path

import pytest

from core.compare import compare_laps
from core.importer import load_session
from core.laps import build_laps
from core.sections import corner_comparison, headline

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "samples" / "guapimirim_k2_2026-10-31.csv"
pytestmark = pytest.mark.skipif(not SAMPLE.exists(), reason="CSV de exemplo ausente")


@pytest.fixture(scope="module")
def comp():
    s = load_session(SAMPLE, use_saved_mapping=False)
    laps = build_laps(s)
    return compare_laps(s, laps[16], laps[23])   # V17 x V24


def test_corners_and_balance(comp):
    corners, t = corner_comparison(comp)
    assert len(corners) == 8                      # Guapimirim K2: 8 quedas de velocidade
    assert t["saldo"].sum() == pytest.approx(comp.final_delta_s, abs=0.02)   # curvas somam a diferença
    worst = t.loc[t["saldo"].idxmax()]
    assert worst["curva"] == "C5"                 # curva dos ~650 m
    assert "matou" in worst["leitura"]


def test_headline(comp):
    _, t = corner_comparison(comp)
    lines = headline(comp, t)
    assert "0,299" in lines[0] and "C5" in lines[2]
