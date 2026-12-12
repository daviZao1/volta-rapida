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
    "DNA do piloto": lambda ctx: dna.render(ctx),
    "Frenagem": lambda ctx: braking_page.render(ctx),
    "Telemetria detalhada": lambda ctx: telemetry_page.render(ctx),
    "Canais (várias voltas)": lambda ctx: channels_page.render(ctx),
    "Curvas — tabela": lambda ctx: corners_page.render(ctx),
    "Pista e replay": lambda ctx: track_page.render(ctx),
    "Voltas — completo": lambda ctx: laps_page.render(ctx),
    "Visão geral (antiga)": lambda ctx: overview.render(ctx),
    "Arquivo e validação": lambda ctx: file_page.render(ctx.session),
}


def render(ctx):
    choice = st.radio("Extras", list(SCREENS), horizontal=True, label_visibility="collapsed", key="zona_extras")
    st.write("")
    SCREENS[choice](ctx)
