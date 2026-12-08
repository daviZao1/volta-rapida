"""Testes da Etapa 3 (os gráficos são montados sem erro e com os dados certos)."""
from pathlib import Path

import pytest

from core.importer import load_session
from core.laps import best_lap, build_laps, lap_data
from viz.charts import lap_channels_chart, lap_summary, lap_times_chart

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "samples" / "guapimirim_k2_2026-10-31.csv"
pytestmark = pytest.mark.skipif(not SAMPLE.exists(), reason="CSV de exemplo ausente")


def test_charts():
    s = load_session(SAMPLE, use_saved_mapping=False)
    laps = build_laps(s)
    df = lap_data(s, best_lap(laps))
    assert df["lap_dist_m"].iloc[0] == 0 and 1000 < df["lap_dist_m"].iloc[-1] < 1100
    fig = lap_channels_chart([("Volta 17", df)])
    assert len(fig.data) == 2                      # velocidade + RPM
    assert len(lap_times_chart(laps).data) == 4    # linha guia + comparável + anormal + só ajuste
    assert "Vel. máxima" in lap_summary(df)
