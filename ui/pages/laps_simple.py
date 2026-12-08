"""VOLTAS — tempos da sessão e o que aconteceu nas voltas fora do padrão."""
import pandas as pd
import streamlit as st

from config import settings as cfg
from core.models import STATUS_LABEL
from ui.components import fmt_lap, html, n
from ui.pages.laps_page import _note_form
from viz.charts import lap_times_chart


def render(ctx):
    laps, best = ctx.laps, ctx.best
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
                     "situação": STATUS_LABEL[l.status],
                     "anotação": ctx.notes[l.number].summary() if l.number in ctx.notes else ""})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 height=min(40 + 35 * len(rows), 640))

    pending = [l for l in laps if l.needs_note]
    with st.expander(f"📝 Anotar o que aconteceu ({len(pending)} voltas fora do padrão)"):
        st.caption("Box, ajuste no kart, calibragem, tráfego, rodada… Ajustes abrem um novo stint.")
        for lap in pending:
            _note_form(ctx, lap, setup_mode=lap.setup_only)
