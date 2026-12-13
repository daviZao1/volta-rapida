"""Testes das Etapas 5 (curvas fixas + mapa), 6 (métricas por curva) e 7 (resumo)."""
from pathlib import Path

import pytest

import core.track as track_mod
from core.compare import compare_laps, lap_profile
from core.corner_stats import compute_corner_stats
from core.importer import load_session
from core.laps import best_lap, build_laps
from core.sections import corner_comparison
from viz.charts import compare_chart, corner_loss_bars, corner_speed_chart, profile_chart
from viz.track_map import corner_highlight_map, synced_panel_html

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "samples" / "guapimirim_k2_2026-10-31.csv"
pytestmark = pytest.mark.skipif(not SAMPLE.exists(), reason="CSV de exemplo ausente")


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    track_mod.TRACKS_DIR = tmp_path_factory.mktemp("tracks")
    s = load_session(SAMPLE, use_saved_mapping=False)
    laps = build_laps(s)
    best = best_lap(laps)
    bp = lap_profile(s, best)
    corners = track_mod.corners_for_profile(s, bp, bp)
    return s, laps, best, bp, corners


def test_track_saved_and_stable(base):
    s, laps, best, bp, corners = base
    assert len(corners) == 10                     # Guapimirim K2 pelo traçado: 10 curvas
    assert track_mod.load_track("GuapimirimK2") is not None          # gravou a pista
    # a mesma curva cai no mesmo lugar (±15 m) em outra volta
    p24 = lap_profile(s, laps[23])
    c24 = track_mod.corners_for_profile(s, p24, bp)
    assert [c.number for c in c24] == list(range(1, 11))
    assert all(abs(a.apex_m - b.apex_m) < 15 for a, b in zip(corners, c24))


def test_names_survive(base):
    s, laps, best, bp, corners = base
    tr = track_mod.load_track("GuapimirimK2")
    tr[4].name = "Grampo"
    track_mod.save_track("GuapimirimK2", tr)
    c = track_mod.corners_for_profile(s, bp, bp)
    assert c[4].label == "C5 · Grampo"
    tr[4].name = ""
    track_mod.save_track("GuapimirimK2", tr)


def test_synced_panel(base):
    s, laps, best, bp, corners = base
    comp = compare_laps(s, best, laps[23])
    cc = track_mod.corners_for_profile(s, comp.data, bp)
    html, h = synced_panel_html(comp.data, cc, compare_chart(comp, cc), "delta", "V17", "V24")
    assert "plotly_hover" in html and "/app/static/plotly.min.js" in html and h > 600
    html2, _ = synced_panel_html(bp, corners, profile_chart(bp, corners), "speed", "V17")
    assert '"hasCmp": false' in html2
    _, t = corner_comparison(comp, cc)
    assert t["saldo"].sum() == pytest.approx(comp.final_delta_s, abs=0.02)


def test_corner_stats(base):
    s, laps, best, bp, corners = base
    st = compute_corner_stats(s, laps, best, corners)
    # trechos cobrem a volta inteira: soma dos tempos = tempo de volta
    chk = st.per_lap.groupby("lap").agg(soma=("time_s", "sum"), volta=("lap_time_s", "first"))
    assert (chk["soma"] - chk["volta"]).abs().max() < 1e-6
    assert st.ideal_lap_s() < best.lap_time_s
    ct = st.corner_table(5)
    assert ct["time_s"].is_monotonic_increasing and ct.iloc[0]["vs_ideal_s"] == 0
    assert (st.per_lap.loc[st.per_lap["lap"] == best.number, "loss_s"].abs() < 1e-9).all()
    summ = st.summary()
    assert len(summ) == 10 and summ["perda_media_s"].is_monotonic_decreasing
    for fig in (corner_speed_chart(st, 5), corner_loss_bars(summ),
                corner_highlight_map(bp, corners, {7: "#eb6263"})):
        assert len(fig.data) > 0
