"""RESUMO — a sessão em poucos segundos: quanto dá para ganhar e onde."""
import streamlit as st

from config import settings as cfg
from core import insights
from core.report import build_report
from ui import theme as T
from ui.components import fmt_lap, html, n, section
from viz.track_map import corner_highlight_map


def go_to_corner(cn: int):
    st.session_state["nav"] = "curvas"
    st.session_state["zona_curva"] = cn


def render(ctx):
    if not ctx.ready:
        st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor volta para analisar.")
        return
    best, stats = ctx.best, ctx.stats
    ideal = stats.ideal_lap_s()
    rep = build_report(ctx)
    summ = stats.summary()

    # ---------- números principais ----------
    html(f"""<div class="vr-hero vr-hero-home">
      <div><div class="lbl0">Sua melhor volta</div><span class="big">{fmt_lap(best.lap_time_s)}</span></div>
      <div><div class="lbl0">Sua volta ideal</div><span class="mid">{fmt_lap(ideal)}</span></div>
      <div><div class="lbl0">Dá para ganhar</div><span class="mid c-amber">{n(best.lap_time_s - ideal, 2)} s</span></div>
    </div>
    <div class="vr-sub">Volta ideal = a sua melhor passagem em cada curva, somadas. Você já fez cada pedaço;
    falta juntar tudo na mesma volta.</div>""")

    # ---------- foco ----------
    top = rep.top[0]
    html(f"""<div class="vr-focus"><div>
      <div class="vr-eyebrow" style="color:{T.LIME}">Seu foco para a próxima sessão</div>
      <div style="margin-top:6px"><span class="tag">{top.label}</span><span class="loss">+{n(top.loss)} s por volta</span></div>
      <div class="txt"><b>{top.diagnosis}.</b> {top.advice[0]}</div>
    </div></div>""")

    # ---------- 3 coisas ----------
    section("Faça estas 3 coisas", "Toque numa curva para ver o que está acontecendo.")
    cols = st.columns(3)
    items = insights.plan(summ, ctx.braking.repeatability() if ctx.braking else None)
    advice = {c.label: c for c in rep.top}
    for col, (i, it) in zip(cols, enumerate(items, 1)):
        with col.container(key=f"card_home{i}"):
            if it["kind"] == "work":
                c = advice.get(it["label"])
                html(f'<div class="vr-todo" style="border:none;padding:0"><div class="n">{i}</div>'
                     f'<div class="gain">+{n(it["gain"], 2)}s</div><div><div class="what">{it["label"]}</div>'
                     f'<div class="why">{it["diag"]}</div></div></div>'
                     f'<div class="vr-sub" style="margin-top:8px">{(c.advice[0] if c else "").split(". ")[0]}.</div>')
            else:
                html(f'<div class="vr-todo" style="border:none;padding:0"><div class="n">{i}</div>'
                     f'<div class="keep">manter</div><div><div class="what">{it["label"]}</div>'
                     f'<div class="why">Sua curva mais regular</div></div></div>'
                     f'<div class="vr-sub" style="margin-top:8px">Continue fazendo igual: aqui você quase não perde tempo.</div>')
            st.button(f"Ver {it['label']} →", key=f"go_home{i}", on_click=go_to_corner, args=(it["corner"],),
                      width="stretch")

    # ---------- mapa ----------
    if ctx.gps:
        section("Onde está o tempo na pista")
        t3 = summ.head(3)
        colors = {int(r.corner): [T.RED, T.AMBER, "#E8C547"][i] for i, r in enumerate(t3.itertuples())}
        notes = {int(r.corner): f"{i + 1}º · +{n(r.perda_media_s, 2)} s" for i, r in enumerate(t3.itertuples())}
        st.plotly_chart(corner_highlight_map(ctx.best_profile, ctx.corners, colors, 420, notes),
                        width="stretch", theme=None, config={"displayModeBar": False})
