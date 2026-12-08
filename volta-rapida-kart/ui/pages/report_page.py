"""RELATÓRIO — onde errei, onde posso melhorar (texto pronto para ler ou enviar ao piloto)."""
import streamlit as st

from config import settings as cfg
from core.report import build_report
from ui import theme as T
from ui.components import html, n, section


def render(ctx):
    if not ctx.ready:
        st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor para o relatório.")
        return
    r = build_report(ctx)

    c1, c2 = st.columns([3, 1])
    with c1:
        html(f'<div class="vr-section" style="margin-top:0">{r.title}</div>'
             f'<div class="vr-sub">Análise automática a partir dos dados da sessão. A referência é sempre você: '
             f'a sua melhor passagem em cada curva.</div>')
    with c2:
        st.download_button("Baixar relatório (.md)", r.to_markdown().encode("utf-8"),
                           file_name=f"relatorio_{ctx.name.rsplit('.', 1)[0]}.md", mime="text/markdown",
                           width="stretch")

    with st.container(key="card_rep_resumo"):
        html('<div class="vr-eyebrow">Resumo</div>')
        for s in r.summary:
            st.markdown("- " + s)

    section("Onde você mais perde tempo", "As 3 curvas com maior perda média por volta, com o que fazer.")
    cols = st.columns(3)
    for col, (i, c) in zip(cols, enumerate(r.top, 1)):
        with col.container(key=f"card_rep_top{i}"):
            html(f'<div style="display:flex;justify-content:space-between;align-items:baseline">'
                 f'<div style="font-family:{T.FONT_HEAD};font-size:28px;font-weight:700;font-style:italic">'
                 f'{i}º · <span class="c-lime">{c.label}</span></div>'
                 f'<div class="mono c-amber" style="font-size:20px;font-weight:700">+{n(c.loss, 3)}s</div></div>'
                 f'<div class="vr-eyebrow" style="margin:6px 0 4px">{c.diagnosis}</div>')
            for f in c.facts:
                st.markdown("- " + f)
            html('<div class="vr-eyebrow" style="color:#C8F31D;margin-top:8px">Como melhorar</div>')
            for a in c.advice:
                st.markdown("- " + a)

    section("Curva a curva")
    st.dataframe(r.corners, hide_index=True, width="stretch")

    a, b = st.columns(2)
    with a.container(key="card_rep_freio"):
        html('<div class="vr-eyebrow">Frenagem</div>')
        for s in r.braking:
            st.markdown("- " + s)
    with b.container(key="card_rep_cons"):
        html('<div class="vr-eyebrow">Consistência</div>')
        for s in r.consistency:
            st.markdown("- " + s)

    a, b = st.columns(2)
    with a.container(key="card_rep_fortes"):
        html('<div class="vr-eyebrow" style="color:#C8F31D">Pontos fortes</div>')
        for s in r.strengths:
            st.markdown("- " + s)
    with b.container(key="card_rep_plano"):
        html('<div class="vr-eyebrow" style="color:#C8F31D">Plano para a próxima sessão</div>')
        for i, p in enumerate(r.plan, 1):
            st.markdown(f"{i}. {p}")
    if r.notes:
        st.caption(" ".join(r.notes))
