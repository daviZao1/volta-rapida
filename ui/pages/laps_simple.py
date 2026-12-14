"""VOLTAS — tempos da sessão e o que aconteceu nas voltas fora do padrão."""
import pandas as pd
import streamlit as st

from config import settings as cfg
from core.coach import build_coach
from core.models import STATUS_LABEL
from ui import theme as T
from ui.components import fmt_lap, html, n
from ui.pages.laps_page import _note_form
from viz.charts import lap_times_chart


def _official_box(ctx):
    """Bater a análise com a cronometragem do kartódromo (LapTime etc.)."""
    import json
    raw = ctx.session.metadata.raw
    if raw.get("Source", [""])[0] != "GoPro" or not ctx.gps:
        return
    key = raw.get("SessionKey", ["x"])[0]
    fit = json.loads(raw["OfficialFit"][0]) if raw.get("OfficialFit") else None
    with st.expander("⏱  Bater com o cronômetro do kartódromo (LapTime, Mylaps…)", expanded=False):
        html('<div class="vr-sub">Cole os tempos oficiais de pelo menos 3 voltas que estão no vídeo (ex.: '
             '<span class="mono">V17 0:36.728</span>, uma por linha). O app acha onde fica a linha de chegada '
             'oficial e usa a mesma numeração das voltas.</div>')
        txt = st.text_area("Tempos oficiais", value=st.session_state.get("_official", {}).get(key, ""),
                           key="official_txt", height=140, label_visibility="collapsed",
                           placeholder="V16 0:37.929\nV17 0:36.728\nV18 0:38.192\nV19 0:37.212")
        if st.button("Ajustar à cronometragem oficial", key="official_go", type="primary"):
            st.session_state.setdefault("_official", {})[key] = txt
            st.session_state.pop("_gopro_cache", None)
            st.session_state.pop("_ctx_cache", None)
            st.rerun()
        if fit and fit.get("erro"):
            st.warning("Não consegui bater esses tempos com o vídeo. Confira se as voltas coladas estão no vídeo.")
        elif fit:
            html(f'<div class="vr-sub" style="color:{T.LIME}">✓ Linha de chegada ajustada à cronometragem oficial · '
                 f'diferença média {n(fit["err_s"], 3)} s por volta.</div>')


def render(ctx):
    laps, best = ctx.laps, ctx.best
    _official_box(ctx)
    html(f'<div class="vr-sub">Verde = voltas comparáveis (até {cfg.COMPARE_WINDOW_S:g} s da melhor) · '
         f'âmbar = algo aconteceu · cinza = box, corte ou volta muito lenta.</div>')
    st.plotly_chart(lap_times_chart(laps), width="stretch", theme=None, config={"displayModeBar": False})

    rows = []
    for l in laps:
        if l.status in ("saida_box", "parcial"):
            continue
        rows.append({"volta": f"V{l.number}" + (" 🏆" if l is best else ""),
                     "tempo": fmt_lap(l.lap_time_s),
                     "diferença": "—" if l is best else f"+{n(l.lap_time_s - best.lap_time_s)}",
                     **({"oficial": fmt_lap(l.official_s) if getattr(l, "official_s", None) else ""}
                        if any(getattr(x, "official_s", None) for x in laps) else {}),
                     "situação": STATUS_LABEL[l.status],
                     "anotação": ctx.notes[l.number].summary() if l.number in ctx.notes else ""})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 height=min(40 + 35 * len(rows), 640))

    coach = build_coach(ctx)
    if coach:
        html('<div class="vr-section" style="font-size:20px">Setores volta a volta</div>'
             f'<div class="vr-sub">S1 até {coach.bounds[0]:.0f} m · S2 até {coach.bounds[1]:.0f} m · S3 até a linha. '
             f'Verde = seu melhor setor. Somando os 3 melhores: <b class="mono">{fmt_lap(coach.theoretical_s)}</b>.</div>')
        sec = coach.sectors.copy()
        best_sec = coach.best_sectors

        def fmt(col):
            def f(v):
                return f"{v:.3f}".replace(".", ",")
            return sec[col].map(f)
        view = pd.DataFrame({"volta": sec["lap"].map(lambda k: f"V{k}"), "S1": fmt("S1"), "S2": fmt("S2"),
                             "S3": fmt("S3"), "volta (s)": sec["total"].map(fmt_lap)})

        def paint(row):
            i = row.name
            return ["", *[("color:#C8F31D;font-weight:700" if abs(sec.at[i, c] - best_sec[c]) < 1e-9 else "")
                          for c in ("S1", "S2", "S3")],
                    "color:#C8F31D;font-weight:700" if sec.at[i, "lap"] == best.number else ""]
        st.dataframe(view.style.apply(paint, axis=1), hide_index=True, width="stretch",
                     height=min(40 + 35 * len(view), 460))

    pending = [l for l in laps if l.needs_note]
    with st.expander(f"📝 Anotar o que aconteceu ({len(pending)} voltas fora do padrão)"):
        st.caption("Box, ajuste no kart, calibragem, tráfego, rodada… Ajustes abrem um novo stint.")
        for lap in pending:
            _note_form(ctx, lap, setup_mode=lap.setup_only)
