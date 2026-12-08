"""COMPARAR — uma volta contra a sua melhor: onde ganhou e onde perdeu tempo."""
import streamlit as st

from config import settings as cfg
from core.compare import compare_laps
from core.sections import corner_comparison, headline
from core.track import corners_for_profile
from ui import theme as T
from ui.components import fmt_lap, html, n
from viz.charts import compare_chart
from viz.track_map import build_map_figure


def render(ctx):
    full, best = ctx.comparable, ctx.best
    if len(full) < 2:
        st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor para comparar.")
        return
    others = sorted([l for l in full if l is not best], key=lambda l: l.lap_time_s)
    lbl = {l.number: f"V{l.number} · {fmt_lap(l.lap_time_s)} · +{n(l.lap_time_s - best.lap_time_s)}" for l in others}
    cmp_n = st.selectbox(f"Comparar com a sua melhor volta (V{best.number} · {fmt_lap(best.lap_time_s)})",
                         [l.number for l in others], format_func=lambda k: lbl[k], key="cmp_simple")
    cmp_lap = next(l for l in full if l.number == cmp_n)
    comp = compare_laps(ctx.session, best, cmp_lap)
    corners = corners_for_profile(ctx.session, comp.data, ctx.best_profile)
    _, ctab = corner_comparison(comp, corners)

    for line in headline(comp, ctab):
        st.markdown("- " + line)

    # Gráficos nativos (funcionam bem no celular). O painel sincronizado com o mouse fica em
    # EXTRAS › Telemetria detalhada.
    cfg_plot = {"displayModeBar": False}
    left, right = st.columns([1, 1.5])
    if ctx.gps:
        with left:
            html('<div class="vr-sub">Mapa: vermelho = onde a V%d perdeu tempo · verde = onde ganhou.</div>' % cmp_n)
            mfig, _, _ = build_map_figure(comp.data, corners, "delta", f"V{best.number} (melhor)", f"V{cmp_n}")
            mfig.update_layout(height=380, dragmode=False)
            st.plotly_chart(mfig, width="stretch", theme=None, config=cfg_plot)
    with (right if ctx.gps else st.container()):
        html('<div class="vr-sub">Linha de cima: diferença acumulada (subindo = perdendo). Embaixo: velocidade.</div>')
        cfig = compare_chart(comp, corners, show_rpm=False)
        cfig.update_layout(legend=dict(orientation="h", y=1.04, x=0), margin=dict(l=52, r=12, t=40, b=48))
        st.plotly_chart(cfig, width="stretch", theme=None, config=cfg_plot)

    html('<div class="vr-section" style="font-size:20px">O que mudou em cada curva</div>')
    shown = 0
    for r in ctab.sort_values("saldo", ascending=False).itertuples():
        if abs(r.saldo) < 0.03:
            continue
        shown += 1
        cor = T.RED if r.saldo > 0 else T.LIME
        verb = "perdeu" if r.saldo > 0 else "ganhou"
        html(f'<div class="vr-card" style="margin-bottom:8px;border-left:3px solid {cor}">'
             f'<b style="font-family:{T.FONT_HEAD};font-size:20px;font-style:italic">{r.curva}</b> '
             f'<span class="mono" style="color:{cor};font-weight:700">{verb} {n(abs(r.saldo))} s</span>'
             f'<div style="margin-top:4px;color:#C9CFD8">{r.leitura}</div></div>')
    if not shown:
        st.caption("As duas voltas foram praticamente iguais em todas as curvas.")
