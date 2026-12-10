"""CURVAS — escolha uma curva e veja o que está acontecendo e como melhorar."""
import numpy as np
import streamlit as st

from config import settings as cfg
from core.coach import FOCUS_KEEP, FOCUS_LABEL, FOCUS_REPEAT, FOCUS_WORK, build_coach
from core.report import _advice
from ui import theme as T
from ui.components import html, kpi, kpi_row, n
from viz.charts import corner_best_vs_typical
from viz.track_map import corner_highlight_map


def render(ctx):
    if not ctx.ready:
        st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor volta.")
        return
    stats = ctx.stats
    summ = stats.summary().set_index("corner")
    rep = ctx.braking.repeatability().set_index("corner") if ctx.braking else None
    order = [c.number for c in stats.corners]
    worst = int(summ["perda_media_s"].idxmax())
    if st.session_state.get("zona_curva") not in order:
        st.session_state["zona_curva"] = worst

    roles = build_coach(ctx).roles
    dots = {FOCUS_WORK: "🔴", FOCUS_REPEAT: "🟡", FOCUS_KEEP: "🟢"}

    def label(k):
        return f"{dots[roles[k]]} C{k}  +{n(summ.loc[k, 'perda_media_s'], 2)}s"

    html('<div class="vr-sub">Escolha a curva. 🔴 trabalhar (onde está o tempo) · 🟡 repetir igual '
         '(já fez rápido, falta regularidade) · 🟢 manter.</div>')
    cn = st.radio("Curva", order, format_func=label, horizontal=True, label_visibility="collapsed",
                  key="zona_curva")
    row = summ.loc[cn]
    ct = stats.corner_table(cn)
    spread = float(rep.loc[cn, "dispersao_m"]) if rep is not None else None
    diag, facts, advice = _advice(row, spread, ct)
    bp, rest = ct.iloc[0], ct.iloc[1:]

    left, right = st.columns([1, 1.6])
    with left:
        if ctx.gps:
            st.plotly_chart(corner_highlight_map(ctx.best_profile, ctx.corners, {cn: T.LIME}, 330),
                            width="stretch", theme=None, config={"displayModeBar": False})
    with right:
        label_c = next(c.label for c in stats.corners if c.number == cn)
        html(f"""<div class="vr-card">
          <div style="display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap">
            <div style="font-family:{T.FONT_HEAD};font-size:30px;font-weight:700;font-style:italic">{label_c}</div>
            <div class="mono c-amber" style="font-size:20px;font-weight:700">+{n(row['perda_media_s'])} s por volta</div></div>
          <div class="vr-eyebrow" style="margin-top:4px">{dots[roles[cn]]} {FOCUS_LABEL[roles[cn]]}</div>
          <div class="vr-eyebrow" style="margin:6px 0 10px">O que está acontecendo</div>
          <div style="font-size:19px;font-weight:600">{diag}</div>
          <div class="vr-eyebrow" style="margin:16px 0 6px;color:{T.LIME}">Como melhorar</div>
          {''.join(f'<p style="margin:0 0 8px;font-size:15.5px">→ {a}</p>' for a in advice)}
        </div>""")

    typ_min = float(rest["min_kmh"].median()) if len(rest) else bp["min_kmh"]
    typ_brk = float(rest["brake_m"].median()) if len(rest) else bp["brake_m"]
    kpi_row([
        kpi("Velocidade no ponto mais lento", f"{n(bp['min_kmh'], 0)} <span style='font-size:14px'>km/h</span>",
            f"melhor · típica {n(typ_min, 0)} km/h"),
        kpi("Onde começa a frear", f"{bp['brake_m']:.0f} m",
            f"melhor · típica {typ_brk:.0f} m ({n(bp['brake_m'] - typ_brk, 0, True)} m)"),
        kpi("Regularidade da frenagem", f"±{n(spread, 1)} m" if spread is not None else "—",
            "quanto o ponto muda volta a volta"),
    ])
    html('<div class="vr-section" style="font-size:20px">Melhor passagem x passagem típica</div>'
         '<div class="vr-sub">▼ onde começa a frear · ● ponto mais lento. Onde a linha verde fica acima da ciano, '
         'é ali que está o tempo.</div>')
    st.plotly_chart(corner_best_vs_typical(stats, cn), width="stretch", theme=None,
                    config={"displayModeBar": False})
