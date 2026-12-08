"""CURVAS — detalhe de cada curva em todas as voltas comparáveis."""
import streamlit as st

from config import settings as cfg
from ui import theme as T
from ui.components import html, kpi, kpi_row, n, section
from viz.charts import corner_speed_chart
from viz.track_map import corner_highlight_map


def render(ctx):
    if not ctx.ready:
        st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor.")
        return
    stats, best = ctx.stats, ctx.best
    summ = stats.summary().set_index("corner")
    lab = {c.number: f"{c.label} · {n(summ.loc[c.number, 'perda_media_s'], 3)} s" for c in stats.corners}
    cnum = st.radio("Curva", [c.number for c in stats.corners], format_func=lambda k: lab[k], horizontal=True,
                    label_visibility="collapsed", key="zona_curva",
                    index=[c.number for c in stats.corners].index(int(summ["perda_media_s"].idxmax())))
    ct = stats.corner_table(cnum)
    r0, rl = ct.iloc[0], ct.iloc[-1]
    s = summ.loc[cnum]
    kpi_row([
        kpi("Melhor passagem", f"{n(r0['time_s'])}s", f"V{int(r0['lap'])} · tempo no trecho"),
        kpi("Passagem mais lenta", f"{n(rl['time_s'])}s",
            f"V{int(rl['lap'])} · <span class='c-red'>+{n(rl['vs_ideal_s'])} s</span> vs a melhor"),
        kpi("Perda média", f"{n(s['perda_media_s'])}s", "por volta, vs melhor passagem"),
        kpi("Variação da mínima", f"{n(ct['min_kmh'].max() - ct['min_kmh'].min(), 1)} km/h", "consistência no ápice"),
        kpi("Variação da frenagem", f"{ct['brake_m'].max() - ct['brake_m'].min():.0f} m", "mais cedo × mais tarde"),
    ])
    st.write("")
    if ctx.gps:
        g1, g2 = st.columns([1, 2.3])
        g1.plotly_chart(corner_highlight_map(ctx.best_profile, ctx.corners, {cnum: T.LIME}, 430),
                        width="stretch", theme=None, config={"displayModeBar": False})
        g2.plotly_chart(corner_speed_chart(stats, cnum), width="stretch", theme=None, config={"displayModeBar": False})
    else:
        st.plotly_chart(corner_speed_chart(stats, cnum), width="stretch", theme=None)
    st.caption("▼ frenagem · ● mínima · ▲ aceleração da melhor passagem. Faixa clara = trecho da curva.")

    section("Todas as passagens", "Da mais rápida para a mais lenta. Distâncias na régua da melhor volta.")
    show = ct[["lap", "time_s", "vs_ideal_s", "loss_s", "brake_m", "entry_kmh", "min_kmh", "apex_m",
               "accel_m", "exit_kmh"]].copy()
    show["lap"] = [f"V{k}" + (" 🏆" if k == best.number else "") for k in show["lap"]]
    show.columns = ["volta", "tempo na curva (s)", "vs melhor passagem (s)", "vs melhor volta (s)",
                    "frenagem (m)", "entrada (km/h)", "mínima (km/h)", "ápice (m)", "aceleração (m)", "saída (km/h)"]
    st.dataframe(show.style.format({"tempo na curva (s)": "{:.3f}", "vs melhor passagem (s)": "{:+.3f}",
                                    "vs melhor volta (s)": "{:+.3f}", "frenagem (m)": "{:.0f}",
                                    "entrada (km/h)": "{:.1f}", "mínima (km/h)": "{:.1f}", "ápice (m)": "{:.0f}",
                                    "aceleração (m)": "{:.0f}", "saída (km/h)": "{:.1f}"}, decimal=","),
                 hide_index=True, width="stretch")
