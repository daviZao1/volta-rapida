"""FRENAGEM — zonas de frenagem, frenagem combinada (trail) e repetibilidade dos pontos."""
import pandas as pd
import streamlit as st

from config import settings as cfg
from ui import theme as T
from ui.components import html, n, section
from viz.braking_charts import repeat_dotplot, trail_bars, zone_chart


def _zone_sentence(z) -> str:
    """Leitura objetiva de uma zona (regras fixas)."""
    c = z["curva"]
    pct = round(z["trail_ratio"] * 100)
    if z["trail_class"] == "Só alívio":
        return f"<b>{c}</b> · quase sem frenagem (pico de {n(z['peak_decel_g'], 2)} g): é uma curva de alívio de pedal."
    if z["trail_class"] == "Trail forte":
        return (f"<b>{c}</b> · @{z['brake_start_m']:.0f} m. Você mantém o freio enquanto o kart vira "
                f"({pct}% da frenagem já virando). É uma frenagem combinada: mantenha esse padrão.")
    if z["trail_class"] == "Trail moderado":
        return (f"<b>{c}</b> · @{z['brake_start_m']:.0f} m. Parte da frenagem acontece virando ({pct}%). "
                f"O freio sai antes do kart carregar a curva.")
    return (f"<b>{c}</b> · @{z['brake_start_m']:.0f} m. Freia em linha reta e só depois vira ({pct}% combinada).")


def render(ctx):
    if not ctx.ready or ctx.braking is None:
        st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor.")
        return
    br, best = ctx.braking, ctx.best
    zones = br.best_zones
    t_zones, t_points = st.tabs(["Zonas e frenagem combinada", "Pontos de frenagem"])

    with t_zones:
        chip = {int(z.corner): f"{z.curva} · @{z.brake_start_m:.0f}m  {n(z.peak_decel_g, 2)}g · {z.trail_class}"
                for z in zones.itertuples()}
        cn = st.radio("Zona", list(chip), format_func=lambda k: chip[k], horizontal=True,
                      label_visibility="collapsed", key="zona_frenagem",
                      index=int(zones["brake_dist_m"].idxmax()))
        z = zones[zones["corner"] == cn].iloc[0]
        html(f'<div style="display:flex;justify-content:flex-end" class="mono c-lime">V{best.number} · '
             f'melhor volta</div>')
        st.plotly_chart(zone_chart(br, cn), width="stretch", theme=None, config={"displayModeBar": False})
        html(f'<div class="vr-note"><span class="c-lime">▸</span> {_zone_sentence(z)}</div>')

        html(f"""<div class="vr-stat-row" style="justify-content:space-between">
          <div class="vr-stat"><div class="v c-red">{n(z['peak_decel_g'], 2)}g</div><div class="l">Desaceleração máx.</div>
               <div class="s">pico do freio</div></div>
          <div class="vr-stat"><div class="v">{z['brake_dist_m']:.0f}m</div><div class="l">Distância de frenagem</div>
               <div class="s">{z['entry_kmh']:.0f} → {z['min_kmh']:.0f} km/h</div></div>
          <div class="vr-stat"><div class="v">{z['min_kmh']:.0f} km/h</div><div class="l">Velocidade mínima</div>
               <div class="s">ponto mais lento</div></div>
          <div class="vr-stat"><div class="v c-lime">{n(z['peak_combined_g'], 2)}g</div><div class="l">G combinado máx.</div>
               <div class="s">freio + lateral juntos</div></div>
          <div class="vr-stat"><div class="v c-cyan">{round(z['trail_ratio'] * 100)}%</div><div class="l">Frenagem combinada</div>
               <div class="s">da frenagem já virando</div></div>
          <div class="vr-stat"><div class="v">{n(z['rate_gs'], 1) if pd.notna(z['rate_gs']) else '—'} g/s</div>
               <div class="l">Aplicação</div><div class="s">{n(z['time_to_peak_s'], 2)} s até o pico</div></div>
        </div>""")

        section("Frenagem combinada por zona", "Trail forte = mais de 60% da frenagem com o kart já virando forte. "
                                               "Melhor volta.")
        st.plotly_chart(trail_bars(zones), width="stretch", theme=None, config={"displayModeBar": False})

        tbl = zones[["curva", "brake_start_m", "brake_dist_m", "entry_kmh", "min_kmh", "peak_decel_g",
                     "time_to_peak_s", "peak_combined_g", "trail_ratio", "trail_class"]].copy()
        tbl["trail_ratio"] *= 100
        tbl.columns = ["curva", "início (m)", "distância (m)", "entrada (km/h)", "mínima (km/h)", "pico (g)",
                       "até o pico (s)", "G combinado (g)", "combinada (%)", "tipo"]
        st.dataframe(tbl.style.format({"início (m)": "{:.0f}", "distância (m)": "{:.0f}", "entrada (km/h)": "{:.1f}",
                                       "mínima (km/h)": "{:.1f}", "pico (g)": "{:.2f}", "até o pico (s)": "{:.2f}",
                                       "G combinado (g)": "{:.2f}", "combinada (%)": "{:.0f}"}, decimal=","),
                     hide_index=True, width="stretch")
        st.caption("Desaceleração do canal de aceleração longitudinal do MyChron (GPS). G lateral do mesmo GPS. "
                   "Início da frenagem = desaceleração acima de 0,12 g.")

    with t_points:
        rep = br.repeatability()
        section("Repetibilidade do ponto de frenagem",
                f"Cada ponto é uma volta comparável. Zero = onde a V{best.number} (melhor volta) começou a frear. "
                "± = dispersão típica entre voltas.")
        st.plotly_chart(repeat_dotplot(br), width="stretch", theme=None, config={"displayModeBar": False})
        worst = rep.loc[rep["dispersao_m"].idxmax()]
        html(f'<div class="vr-note"><span class="c-lime">▸</span> A frenagem menos regular é a <b>{worst["curva"]}</b> '
             f'(±{n(worst["dispersao_m"], 1)} m). Na média, as outras voltas freiam '
             f'{n(abs(rep["media_vs_melhor_m"].mean()), 1)} m '
             f'{"antes" if rep["media_vs_melhor_m"].mean() < 0 else "depois"} da melhor volta.</div>')

        pl = br.per_lap.copy()
        ref = dict(zip(zones["corner"], zones["brake_start_m"]))
        pl["off"] = pl["brake_start_m"] - pl["corner"].map(ref)
        mat = pl.pivot(index="lap", columns="curva", values="off")[[c.label for c in br.corners]]
        mat.index = [f"V{i}" + (" 🏆" if i == best.number else "") for i in mat.index]

        def _cell(v):
            if abs(v) < 2:
                return f"color:{T.DIM}"
            return f"color:{T.CYAN}" if v > 0 else f"color:{T.AMBER}"

        section("Ponto de frenagem por volta", "Metros em relação à melhor volta: ciano = freou mais tarde, "
                                               "âmbar = mais cedo.")
        st.dataframe(mat.style.format("{:+.0f}", decimal=",").map(_cell), width="stretch")
