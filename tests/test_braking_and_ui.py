"""Testes da frenagem, das leituras (insights) e de todas as páginas do app."""
from pathlib import Path

import pytest

import core.track as track_mod
from core import insights
from core.braking import compute_braking
from core.compare import lap_profile
from core.corner_stats import compute_corner_stats
from core.importer import load_session
from core.laps import best_lap, build_laps

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "data" / "samples" / "guapimirim_k2_2026-10-31.csv"
pytestmark = pytest.mark.skipif(not SAMPLE.exists(), reason="CSV de exemplo ausente")


@pytest.fixture(scope="module")
def stats(tmp_path_factory):
    track_mod.TRACKS_DIR = tmp_path_factory.mktemp("tracks")
    s = load_session(SAMPLE, use_saved_mapping=False)
    laps = build_laps(s)
    best = best_lap(laps)
    bp = lap_profile(s, best)
    corners = track_mod.corners_for_profile(s, bp, bp)
    st = compute_corner_stats(s, laps, best, corners)
    br = compute_braking(s, laps, best, corners, st.comparisons, bp)
    return st, br


def test_braking_zones(stats):
    st, br = stats
    z = br.best_zones.set_index("curva")
    assert len(z) == 10
    c2 = z.loc["C2"]                                 # curva mais lenta da pista
    assert 60 <= c2["brake_dist_m"] <= 75            # ~68 m de frenagem
    assert 85 <= c2["entry_kmh"] <= 90 and 37 <= c2["min_kmh"] <= 42
    assert 0.4 <= c2["peak_decel_g"] <= 0.7
    assert (z["trail_ratio"].between(0, 1)).all()
    assert (z["brake_start_m"] < z["apex_m"]).all()
    rep = br.repeatability()
    assert len(rep) == 10 and (rep["dispersao_m"] >= 0).all()


def test_insights(stats):
    st, br = stats
    summ = st.summary()
    rep = br.repeatability()
    items = insights.plan(summ, rep)
    assert [i["kind"] for i in items] == ["work", "work", "keep"]
    assert items[0]["label"] == summ.iloc[0]["curva"]
    assert "C" in insights.focus_banner(summ, rep)
    assert "potencial" in insights.lead_sentence(57.2, st.ideal_lap_s(), summ)


@pytest.mark.parametrize("fonte", ["MyChron (CSV)", "GoPro (vídeo)"])
def test_all_pages_render(fonte):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception
    at.radio(key="fonte").set_value(fonte).run()
    assert not at.exception, [e.value for e in at.exception]
    assert ("GoPro" in at.session_state["_gopro_cache"][2]) if fonte.startswith("GoPro") else True
    for page in ["resumo", "curvas", "voltas", "comparar", "extras"]:
        at.radio(key="nav").set_value(page).run()
        assert not at.exception, (page, [e.value for e in at.exception])
    # cada curva na tela CURVAS
    at.radio(key="nav").set_value("curvas").run()
    for c in at.radio(key="zona_curva").options:
        at.radio(key="zona_curva").set_value(int(c.split()[1][1:]) if not c.isdigit() else int(c)).run()
        assert not at.exception, (c, [e.value for e in at.exception])
    # todas as telas guardadas em EXTRAS continuam funcionando
    at.radio(key="nav").set_value("extras").run()
    for screen in at.radio(key="zona_extras").options:
        at.radio(key="zona_extras").set_value(screen).run()
        assert not at.exception, (screen, [e.value for e in at.exception])
    # comparar com outra sessão (o exemplo MyChron) e inverter
    at.radio(key="nav").set_value("comparar").run()
    at.radio(key="zona_cmp_mode").set_value("Outra sessão ou coach").run()
    assert not at.exception, [e.value for e in at.exception]
    if at.toggle:
        at.toggle(key="cmp_swap").set_value(True).run()
        assert not at.exception, [e.value for e in at.exception]
