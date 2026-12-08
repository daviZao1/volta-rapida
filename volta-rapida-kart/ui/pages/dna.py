"""DNA DO PILOTO — consistência, frenagem e regularidade da sessão."""
import numpy as np
import streamlit as st

from config import settings as cfg
from core import insights
from ui import theme as T
from ui.components import exec_bar, fmt_lap, html, kpi, kpi_row, n, sparkline
from viz.braking_charts import bars_by_corner, repeat_dotplot
from viz.track_map import corner_highlight_map


def pace_pills(laps, best, window=0.5) -> str:
    """Uma pílula por volta (em ordem): acesa = até `window` s da melhor."""
    pills = ""
    for l in laps:
        if l.status in ("saida_box", "parcial"):
            continue
        on = l.include and l.lap_time_s - best.lap_time_s <= window
        color = T.LIME if on else "#232830"
        pills += (f'<div title="V{l.number} · {fmt_lap(l.lap_time_s)}" style="flex:1;height:38px;border-radius:7px;'
                  f'background:{color};border:1px solid #2A303A"></div>')
    return f'<div style="display:flex;gap:5px;margin:14px 0 8px">{pills}</div>'


def render(ctx):
    if not ctx.ready:
        st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor.")
        return
    stats, best, br = ctx.stats, ctx.best, ctx.braking
    comp = ctx.comparable
    times = [l.lap_time_s for l in comp]
    order = sorted(comp, key=lambda l: l.number)
    vmax = [float(stats.comparisons[l.number].data["speed_cmp"].max()) for l in order]
    summ = stats.summary()
    rep = br.repeatability()

    html(f'<div class="vr-eyebrow" style="display:flex;justify-content:space-between">'
         f'<span>DNA da sessão · esta sessão</span><span style="letter-spacing:0;text-transform:none">'
         f'só voltas comparáveis · {len(comp)} de {len(ctx.laps)} voltas</span></div>')

    # ---------- cartões ----------
    cols = st.columns([1, 1, 1, 1, 1.15])
    cards = [
        kpi("Consistência · desvio-padrão", f"{n(float(np.std(times)))}s",
            f"entre {len(comp)} voltas comparáveis", sparkline([l.lap_time_s for l in order])),
        kpi("Velocidade máxima · média", f"{n(float(np.mean(vmax)), 1)}<span style='font-size:15px'> km/h</span>",
            "pico de cada volta comparável", sparkline(vmax, color=T.CYAN)),
        kpi("Melhor volta", fmt_lap(best.lap_time_s), f"V{best.number} · {len(comp)} comparáveis",
            sparkline([l.lap_time_s for l in order], highlight_min=True)),
        kpi("Volta típica (mediana)", fmt_lap(ctx.median_s), f"dispersão de {n(max(times) - min(times))} s",
            sparkline(sorted(times), color=T.AMBER)),
    ]
    for c, card in zip(cols[:4], cards):
        with c:
            html(card)
    with cols[4]:
        if ctx.gps:
            html(f'<div class="vr-kpi" style="padding-bottom:4px"><div class="k">Pista · curvas</div>'
                 f'<div class="s">{len(ctx.corners)} curvas numeradas</div></div>')
            st.plotly_chart(corner_highlight_map(ctx.best_profile, ctx.corners, {}, 150), width="stretch",
                            theme=None, config={"displayModeBar": False})
        else:
            html(kpi("Pista · curvas", str(len(ctx.corners)), "curvas detectadas"))

    # ---------- foco de pilotagem ----------
    html(f"""<div class="vr-focus" style="margin-top:14px"><div style="display:flex;gap:16px;align-items:center">
      <div style="font-size:26px;color:{T.LIME}">✦</div><div>
      <div class="vr-eyebrow" style="color:{T.LIME}">Seu foco de pilotagem <span class="vr-pill">desta sessão</span></div>
      <div style="font-size:17px;margin-top:6px">{insights.driving_focus(rep, summ)}</div></div></div></div>""")

    # ---------- taxa de execução ----------
    ideal_by_corner = stats.per_lap.groupby("corner")["time_s"].min()
    segs = [(c.label.split(" ")[0], float(ideal_by_corner.loc[c.number])) for c in stats.corners]
    html(exec_bar(segs, stats.ideal_lap_s(), best.lap_time_s))

    # ---------- grade de cartões ----------
    r1 = st.columns(3)
    with r1[0].container(key="card_dna1"):
        worst3 = rep.sort_values("dispersao_m", ascending=False).head(3)["corner"].tolist()
        html(f'<div style="display:flex;justify-content:space-between"><div class="vr-eyebrow">Repetibilidade da frenagem</div>'
             f'<div class="mono" style="font-size:22px;font-weight:700">±{n(float(rep["dispersao_m"].mean()), 1)}m</div></div>')
        st.plotly_chart(repeat_dotplot(br, sorted(worst3)), width="stretch", theme=None,
                        config={"displayModeBar": False})
        st.caption("Cada ponto é uma volta: posição da frenagem vs a melhor volta. As 3 curvas menos regulares.")
    with r1[1].container(key="card_dna2"):
        z = br.best_zones
        html(f'<div style="display:flex;justify-content:space-between"><div class="vr-eyebrow">Força de frenagem</div>'
             f'<div class="mono" style="font-size:22px;font-weight:700">{n(float(z["peak_decel_g"].max()), 2)}g</div></div>')
        st.plotly_chart(bars_by_corner(z, "peak_decel_g", "g · melhor volta", "{:.2f} g",
                                       color=T.RED, height=250), width="stretch", theme=None,
                        config={"displayModeBar": False})
    with r1[2].container(key="card_dna3"):
        zr = z.dropna(subset=["rate_gs"])
        html(f'<div style="display:flex;justify-content:space-between"><div class="vr-eyebrow">Aplicação do freio</div>'
             f'<div class="mono" style="font-size:22px;font-weight:700">{n(float(zr["rate_gs"].median()), 1)} g/s</div></div>')
        st.plotly_chart(bars_by_corner(zr, "rate_gs", "g/s até o pico", "{:.1f} g/s",
                                       color=T.AMBER, height=250), width="stretch", theme=None,
                        config={"displayModeBar": False})
        st.caption("Quanto mais alto, mais rápido o freio chega ao pico.")

    r2 = st.columns(3)
    with r2[0].container(key="card_dna4"):
        mins = stats.per_lap.groupby(["corner", "label"])["min_kmh"].agg(["mean", "std"]).reset_index()
        mins["cv"] = mins["std"] / mins["mean"] * 100
        mins = mins.rename(columns={"label": "curva"})
        html(f'<div style="display:flex;justify-content:space-between"><div class="vr-eyebrow">Dispersão da velocidade mínima</div>'
             f'<div class="mono" style="font-size:22px;font-weight:700">{n(float(mins["cv"].mean()), 1)}%</div></div>')
        st.plotly_chart(bars_by_corner(mins, "cv", "% da média", "{:.1f}%",
                                       color="#7D8696", height=250), width="stretch", theme=None,
                        config={"displayModeBar": False})
    with r2[1].container(key="card_dna5"):
        lit = sum(1 for l in ctx.laps if l.include and l.lap_time_s - best.lap_time_s <= 0.5)
        shown = sum(1 for l in ctx.laps if l.status not in ("saida_box", "parcial"))
        html(f'<div style="display:flex;justify-content:space-between"><div class="vr-eyebrow">Janela de ritmo</div>'
             f'<div class="mono" style="font-size:22px;font-weight:700">{round(lit / shown * 100)}%</div></div>'
             + pace_pills(ctx.laps, best)
             + f'<div class="vr-sub">Uma pílula por volta, em ordem. Acesa = até 0,5 s da melhor volta '
               f'({lit} de {shown}).</div>')
    with r2[2].container(key="card_dna6"):
        ls = ctx.extras.get("line_spread", {})
        val = f"±{n(float(np.median(list(ls.values()))), 2)}m" if ls else "—"
        html(f'<div style="display:flex;justify-content:space-between"><div class="vr-eyebrow">Repetibilidade de traçado</div>'
             f'<div class="mono" style="font-size:22px;font-weight:700;color:{T.CYAN}">{val}</div></div>')
        if ctx.gps:
            st.plotly_chart(corner_highlight_map(ctx.best_profile, ctx.corners, {}, 190), width="stretch",
                            theme=None, config={"displayModeBar": False})
        st.caption("Distância típica entre o traçado de cada volta e o da melhor (GPS; precisão de ~1–2 m).")
