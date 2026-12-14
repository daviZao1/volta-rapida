"""
EXTRAS — telas detalhadas guardadas para quem quer ir mais fundo (ou para voltarem ao menu depois).
Só a tela escolhida é montada (mais rápido, principalmente no celular).
"""
import streamlit as st

from ui import account

from ui.pages import (braking_page, channels_page, library_page, corners_page, dna, file_page, laps_page, overview, report_page,
                      telemetry_page, track_page)

SCREENS = {
    "Minha conta": lambda ctx: account.account_page(ctx),
    "Minhas sessões": lambda ctx: library_page.render(ctx),
    "Relatório completo": lambda ctx: report_page.render(ctx),
    "Telemetria detalhada": lambda ctx: telemetry_page.render(ctx),
    "Canais (várias voltas)": lambda ctx: channels_page.render(ctx),
    "Curvas — tabela": lambda ctx: corners_page.render(ctx),
    "Curvas — volta a volta": lambda ctx: _laps_by_corner(ctx),
    "Comparar — gráfico por curva": lambda ctx: _loss_chart(ctx),
    "Pista e replay": lambda ctx: track_page.render(ctx),
    "Voltas — completo": lambda ctx: laps_page.render(ctx),
    "Visão geral (antiga)": lambda ctx: overview.render(ctx),
    "Arquivo e validação": lambda ctx: file_page.render(ctx.session),
}


def _laps_by_corner(ctx):
    from ui.pages.coach import laps_by_corner_screen
    laps_by_corner_screen(ctx)


def _loss_chart(ctx):
    """Gráfico das curvas ordenadas pelo tempo perdido (melhor volta x a volta escolhida em COMPARAR)."""
    from core.compare import compare_laps
    from core.sections import corner_comparison
    from ui.pages.compare_simple import loss_bars
    if not ctx.ready or len(ctx.comparable) < 2:
        st.info("É preciso ter ao menos 2 voltas comparáveis.")
        return
    ref_n = st.session_state.get("cmp_ref", ctx.best.number)
    others = sorted([l for l in ctx.comparable if l.number != ref_n], key=lambda l: l.lap_time_s)
    cmp_n = st.session_state.get("cmp_simple", others[0].number)
    ref = next((l for l in ctx.laps if l.number == ref_n), ctx.best)
    cmp_ = next((l for l in ctx.laps if l.number == cmp_n), others[0])
    _, ctab = corner_comparison(compare_laps(ctx.session, ref, cmp_), ctx.corners)
    st.caption(f"V{cmp_.number} contra V{ref.number} (as voltas escolhidas em COMPARAR). À direita = V{cmp_.number} perde.")
    st.plotly_chart(loss_bars(ctab, f"V{cmp_.number}"), width="stretch", theme=None, config={"displayModeBar": False})


def render(ctx):
    choice = st.radio("Extras", list(SCREENS), horizontal=True, label_visibility="collapsed", key="zona_extras")
    st.write("")
    SCREENS[choice](ctx)
