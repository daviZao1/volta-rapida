"""VISÃO GERAL — o resumo que o piloto lê primeiro."""
import plotly.graph_objects as go
import streamlit as st

from config import settings as cfg
from core import insights
from ui import theme as T
from ui.components import fmt_lap, html, n, section
from viz.charts import CHART_BG, EXCLUDED_COLOR, TEXT, _base_layout
from viz.track_map import corner_highlight_map


def execution_chart(stats) -> go.Figure:
    """Quanto a MELHOR volta deixou em cada curva vs a melhor passagem do piloto ali."""
    pl = stats.per_lap
    best_rows = pl[pl["lap"] == stats.best.number].set_index("corner")
    ideal = pl.groupby("corner")["time_s"].min()
    loss = (best_rows["time_s"] - ideal).reindex([c.number for c in stats.corners])
    labels = [c.label for c in stats.corners]
    top = loss.idxmax()
    colors = [T.RED if cn == top else (T.AMBER if v > 0.03 else EXCLUDED_COLOR) for cn, v in loss.items()]
    fig = go.Figure(go.Bar(
        x=labels, y=loss.values, marker=dict(color=colors, line=dict(width=0), cornerradius=4),
        text=[f"+{v:.3f}s".replace(".", ",") for v in loss.values], textposition="outside",
        textfont=dict(color=TEXT, size=12, family="JetBrains Mono, monospace"),
        customdata=[[best_rows.loc[c.number, "time_s"], ideal.loc[c.number]] for c in stats.corners],
        hovertemplate="%{x}<br>Melhor volta: %{customdata[0]:.3f} s<br>Melhor passagem: %{customdata[1]:.3f} s"
                      "<extra></extra>"))
    fig.update_yaxes(visible=False, range=[0, float(loss.max()) * 1.3 + 0.005])
    fig.update_xaxes(tickvals=labels,
                     ticktext=[f"<b>{c.label}</b>  {best_rows.loc[c.number, 'time_s']:.3f}s".replace(".", ",")
                               for c in stats.corners], tickfont=dict(size=12, color=TEXT), showgrid=False)
    fig = _base_layout(fig, 330)
    fig.update_layout(margin=dict(l=10, r=10, t=10, b=40), bargap=0.12, hovermode="closest",
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
    return fig


def render(ctx):
    if not ctx.ready:
        st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor para a visão geral.")
        return
    stats, best, br = ctx.stats, ctx.best, ctx.braking
    summ = stats.summary()
    rep = br.repeatability() if br else None
    ideal = stats.ideal_lap_s()
    times = [l.lap_time_s for l in ctx.comparable]
    spread = max(times) - min(times)

    # ---------- banner ----------
    html(f"""<div class="vr-banner"><div class="eyebrow">FOCO DA PRÓXIMA SESSÃO</div>
      <p>{insights.focus_banner(summ, rep)}</p>
      <div class="meta">Melhor {fmt_lap(best.lap_time_s)} · Típica {fmt_lap(ctx.median_s)} · Dispersão {n(spread)} s ·
      {len(ctx.comparable)} voltas comparáveis</div></div>""")

    # ---------- seu foco ----------
    top = summ.iloc[0]
    diag, _ = insights.diagnose(top, dict(zip(rep["corner"], rep["dispersao_m"])).get(top["corner"]) if rep is not None else None)
    html(f"""<div class="vr-eyebrow" style="margin-top:6px">Seu foco</div>
    <div class="vr-focus"><div>
      <span class="tag">{top['curva']}</span><span class="loss">+{n(top['perda_media_s'])}s</span>
      <span class="range">{top['trecho (m)']} m</span>
      <div class="txt">Sua curva mais cara nesta sessão · diagnóstico: <b>{diag}</b>.
      Perda média por volta contra a sua melhor passagem nessa curva (V{int(top['melhor_passagem_volta'])}).</div>
    </div></div>""")

    # ---------- números principais ----------
    track = ctx.session.metadata.session or "Pista"
    html(f"""<div class="vr-eyebrow"><span class="c-lime">●</span> {track} · melhor volta V{best.number}
      <span class="vr-pill">{len(ctx.comparable)} voltas comparáveis</span></div>
    <div class="vr-hero">
      <div><span class="big">{fmt_lap(best.lap_time_s)}</span><span class="lbl">melhor volta · V{best.number}</span></div>
      <div><span class="mid c-amber">+{n(best.lap_time_s - ideal)}s</span><span class="lbl">da sua volta ideal</span>
           <span class="mid" style="margin-left:10px">{fmt_lap(ideal)}</span></div>
      <div><span class="mid">{fmt_lap(ctx.median_s)}</span><span class="lbl">volta típica · comparáveis</span></div>
      <div><span class="mid">{len(ctx.comparable)}</span><span class="lbl">voltas comparáveis · de {len(ctx.laps)}</span></div>
    </div>
    <div class="vr-lead">{insights.lead_sentence(ctx.median_s, ideal, summ)}</div>""")

    # ---------- execução + 3 coisas ----------
    left, right = st.columns([1.55, 1])
    with left:
        html(f"""<div class="vr-section" style="margin-top:4px"><span class="accent" style="font-size:18px">
             Trabalhe nisto</span><br>Execução da melhor volta
             <span class="mono c-lime" style="float:right;font-style:normal;font-size:22px">{n(ideal / best.lap_time_s * 100, 2)}%</span></div>
             <div class="vr-sub">Quanto a V{best.number} deixou em cada curva contra a sua melhor passagem ali.
             Embaixo, o tempo da V{best.number} em cada curva.</div>""")
        st.plotly_chart(execution_chart(stats), width="stretch", theme=None, config={"displayModeBar": False})
    with right:
        items = insights.plan(summ, rep)
        rows = ""
        for i, it in enumerate(items, 1):
            if it["kind"] == "work":
                rows += (f'<div class="vr-todo"><div class="n">{i}</div><div class="gain">+{n(it["gain"], 2)}s</div>'
                         f'<div><div class="what">{it["label"]}</div><div class="why">{it["diag"]}</div></div></div>')
            else:
                rows += (f'<div class="vr-todo"><div class="n">{i}</div><div class="keep">manter</div>'
                         f'<div><div class="what">{it["label"]}</div><div class="why">{it["diag"]}</div></div></div>')
        html(f'<div class="vr-section" style="margin-top:4px">Faça estas 3 coisas</div>'
             f'<div class="vr-sub">Ganho = perda média por volta contra a melhor passagem em cada curva.</div>'
             f'<div class="vr-card">{rows}</div>')

    # ---------- onde está o tempo (mapa) ----------
    if ctx.gps:
        section("Onde está o tempo", "As 3 curvas onde mais se perde tempo em média, destacadas na pista.")
        t3 = summ.head(3)
        colors = {int(r.corner): [T.RED, T.AMBER, "#E8C547"][i] for i, r in enumerate(t3.itertuples())}
        notes = {int(r.corner): f"{i + 1}º · +{n(r.perda_media_s, 2)} s" for i, r in enumerate(t3.itertuples())}
        st.plotly_chart(corner_highlight_map(ctx.best_profile, ctx.corners, colors, 430, notes),
                        width="stretch", theme=None, config={"displayModeBar": False})
