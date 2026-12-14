"""
Canais — várias voltas sobrepostas por distância: velocidade, RPM, G lateral, G longitudinal
e a diferença para a melhor. Para quem quer ver a telemetria "crua".
"""
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from core.compare import compare_laps
from ui import theme as T
from ui.components import fmt_lap, html, n
from viz.charts import _base_layout

PALETTE = [T.LIME_DATA, T.CYAN, "#E8C547", "#C77DFF", "#FF8FA3", "#5EEAD4", "#F0A422", "#94A3B8"]
CHANNELS = {"Diferença p/ melhor (s)": "delta_s", "Velocidade (km/h)": "speed", "RPM": "rpm",
            "G lateral": "g_lat", "G longitudinal (freio −)": "g_lon"}


def render(ctx):
    laps = sorted([l for l in ctx.laps if not l.setup_only], key=lambda l: l.lap_time_s)
    if len(laps) < 1:
        st.info("Sem voltas completas.")
        return
    best = ctx.best
    html('<div class="vr-sub">Escolha as voltas (até 8) e os canais. Tudo alinhado pela distância a partir da '
         'linha de chegada, com a melhor volta como régua. ★ = melhor volta.</div>')
    default = [best.number] + [l.number for l in laps if l is not best][:2]
    sel = st.multiselect("Voltas", [l.number for l in laps], default=default, max_selections=8, key="ch_laps", placeholder="Escolher voltas",
                         format_func=lambda k: next(("★ " if l is best else "") + f"V{l.number} · {fmt_lap(l.lap_time_s)}"
                                                    for l in laps if l.number == k))
    sample = compare_laps(ctx.session, best, best).data
    avail = [k for k, c in CHANNELS.items() if c == "delta_s" or f"{c}_cmp" in sample]
    chans = st.multiselect("Canais", avail, default=avail[:2] + (["G lateral"] if "G lateral" in avail else []),
                           key="ch_chans", placeholder="Escolher canais")
    if not sel or not chans:
        return
    fig = make_subplots(rows=len(chans), cols=1, shared_xaxes=True, vertical_spacing=0.04,
                        subplot_titles=chans)
    for i, k in enumerate(sel):
        lap = next(l for l in laps if l.number == k)
        d = compare_laps(ctx.session, best, lap).data
        color = PALETTE[i % len(PALETTE)]
        for r, ch in enumerate(chans, 1):
            col = CHANNELS[ch]
            y = d["delta_s"] if col == "delta_s" else d[f"{col}_cmp"]
            fig.add_scatter(x=d["dist_m"], y=y, mode="lines", name=f"V{k}", legendgroup=f"V{k}",
                            showlegend=r == 1, line=dict(color=color, width=2.6 if lap is best else 1.6),
                            hovertemplate=f"V{k}: %{{y:.2f}}<extra></extra>", row=r, col=1)
    for c in ctx.corners:
        fig.add_vline(x=c.apex_m, line=dict(color="rgba(255,255,255,0.10)", width=1, dash="dot"))
    fig.update_xaxes(title_text="Distância na volta (m)", row=len(chans), col=1)
    fig = _base_layout(fig, 220 * len(chans) + 80)
    fig.update_layout(hovermode="x unified", legend=dict(orientation="h", y=1.06, x=0),
                      margin=dict(l=56, r=12, t=60, b=48))
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})
