"""Testes da Etapa 4."""
from pathlib import Path

import pytest

from core.compare import compare_laps
from core.importer import load_session
from core.laps import build_laps
from viz.charts import compare_chart

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "samples" / "guapimirim_k2_2026-10-31.csv"
pytestmark = pytest.mark.skipif(not SAMPLE.exists(), reason="CSV de exemplo ausente")


def test_delta_ends_at_lap_time_difference():
    s = load_session(SAMPLE, use_saved_mapping=False)
    laps = build_laps(s)
    ref, cmp = laps[16], laps[11]   # volta 17 (melhor) x volta 12
    c = compare_laps(s, ref, cmp)
    assert c.final_delta_s == pytest.approx(cmp.lap_time_s - ref.lap_time_s, abs=1e-6)
    assert c.data["delta_s"].iloc[0] == pytest.approx(0, abs=0.05)
    assert c.data["dist_m"].is_monotonic_increasing
    assert not c.worst_stretches().empty
    assert len(compare_chart(c).data) == 7


def test_same_lap_has_zero_delta():
    s = load_session(SAMPLE, use_saved_mapping=False)
    laps = build_laps(s)
    c = compare_laps(s, laps[16], laps[16])
    assert c.data["delta_s"].abs().max() < 1e-9
