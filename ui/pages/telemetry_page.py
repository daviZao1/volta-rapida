"""TELEMETRIA — comparação de duas voltas: mapa sincronizado, delta e curva a curva."""
import streamlit as st

from config import settings as cfg
from core.compare import compare_laps
from core.sections import corner_comparison, headline
from core.track import corners_for_profile
from ui import theme as T
from ui.components import fmt_lap, html, n, section
from viz.charts import compare_chart
from viz.track_map import synced_panel_html


def render(ctx):
    full, best = ctx.comparable, ctx.best
    if len(full) < 2:
        st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor para comparar.")
        return
    lbl = {l.number: f"V{l.number} · {fmt_lap(l.lap_time_s)}"
                     + (" ★" if l.number == best.number else f" · +{n(l.lap_time_s - best.lap_time_s)}")
           for l in full}
    nums = [l.number for l in full]
    c1, c2, c3 = st.columns([2, 2, 1.3])
    cmp_default = sorted(nums, key=lambda k: abs(next(l for l in full if l.number == k).lap_time_s - best.lap_time_s))
    others0 = [k for k in cmp_default if k != best.number]
    # padrão: a volta mais próxima da melhor (é onde os décimos estão escondidos)
    cmp_n = c1.selectbox("Volta", nums, index=nums.index(others0[0]), format_func=lambda k: lbl[k])
    ref_opts = [k for k in nums if k != cmp_n]
    ref_n = c2.selectbox("contra", ref_opts, index=ref_opts.index(best.number) if best.number in ref_opts else 0,
                         format_func=lambda k: lbl[k], help="Referência — normalmente a melhor volta.")
    color_by = c3.radio("Cor do mapa", ["Ganho/perda", "Velocidade"], horizontal=True)

    ref_lap = next(l for l in ctx.laps if l.number == ref_n)
    cmp_lap = next(l for l in ctx.laps if l.number == cmp_n)
    comp = compare_laps(ctx.session, ref_lap, cmp_lap)
    corners = corners_for_profile(ctx.session, comp.data, ctx.best_profile)
    _, ctab = corner_comparison(comp, corners)

    worst = ctab.loc[ctab["saldo"].idxmax()] if not ctab.empty else None
    if worst is not None and worst["saldo"] > 0:
        html(f'<div class="vr-note"><span class="c-lime">▸</span> Pior trecho, <b>{worst["curva"]}</b>: a V{cmp_n} '
             f'perde <span class="c-red mono">+{n(worst["saldo"])}s</span> para a V{ref_n} ali.</div>')

    d = comp.final_delta_s
    html(f"""<div class="vr-hero" style="margin:8px 0 14px">
      <div><span class="mid c-cyan">V{cmp_n} {fmt_lap(cmp_lap.lap_time_s)}</span><span class="lbl">vs</span>
           <span class="mid c-lime" style="margin-left:8px">V{ref_n} {fmt_lap(ref_lap.lap_time_s)}</span>
           <span class="mid {'c-red' if d > 0 else 'c-lime'}" style="margin-left:14px">{n(d, 3, True)}</span></div>
    </div>""")

    for line in headline(comp, ctab):
        st.markdown("- " + line)

    if ctx.gps:
        vid = ctx.extras.get("video")
        video = dict(vid, ref_t0=ref_lap.start_s, cmp_t0=cmp_lap.start_s) if vid else None
        panel, h = synced_panel_html(comp.data, corners, compare_chart(comp, corners),
                                     "delta" if color_by == "Ganho/perda" else "speed",
                                     f"V{ref_n} (ref.)", f"V{cmp_n}", video=video)
        st.iframe(panel, height=h)
    else:
        st.plotly_chart(compare_chart(comp, corners), width="stretch", theme=None)
    st.caption("Mapa: vermelho = onde a volta comparada perde tempo, verde = onde ganha. "
               "Delta: onde a linha SOBE, perde tempo; onde DESCE, ganha.")

    section("Curva a curva")
    if ctab.empty:
        return
    view = ctab[["curva", "trecho (m)", "saldo", "entrada", "saida", "freada ref/cmp (m)",
                 "mínima ref/cmp (km/h)", "saída ref/cmp (km/h)"]].copy()
    view = view.rename(columns={"saldo": "saldo (s)", "entrada": "na entrada (s)", "saida": "na saída (s)"})

    def _color(v):
        if abs(v) < 0.03:
            return f"color: {T.DIM}"
        return f"color: {T.RED}; font-weight: 600" if v > 0 else f"color: {T.LIME}; font-weight: 600"

    st.dataframe(view.style.format({"saldo (s)": "{:+.3f}", "na entrada (s)": "{:+.3f}", "na saída (s)": "{:+.3f}"},
                                   decimal=",").map(_color, subset=["saldo (s)", "na entrada (s)", "na saída (s)"]),
                 hide_index=True, width="stretch")
    st.caption("Saldo positivo = a volta comparada perdeu tempo na curva. ref/cmp = referência / comparada.")
    for r in ctab.itertuples():
        dot = "🔴" if r.saldo > 0.03 else ("🟢" if r.saldo < -0.03 else "⚪")
        st.markdown(f"{dot} **{r.curva}** ({n(r.saldo, 3, True)} s) — {r.leitura}")
