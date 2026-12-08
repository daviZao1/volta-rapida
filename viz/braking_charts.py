"""Gráficos de frenagem e do DNA do piloto."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from ui import theme as T
from viz.charts import CHART_BG, EXCLUDED_COLOR, TEXT, TEXT_MUTED, _base_layout


def zone_chart(br, corner_number: int) -> go.Figure:
    """
    Zona de frenagem da melhor volta numa curva:
      em cima  velocidade (km/h) com início/fim da frenagem e ápice
      embaixo  desaceleração (g, área vermelha) e G lateral (linha ciano);
               faixa clara = frenagem combinada (freando e virando ao mesmo tempo)
    """
    z = br.best_zones[br.best_zones["corner"] == corner_number].iloc[0]
    tr = br.best_trace
    x0, x1 = z["brake_start_m"] - 45, z["apex_m"] + 35
    d = tr[(tr["dist_m"] >= x0) & (tr["dist_m"] <= x1)]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=[0.55, 0.45],
                        subplot_titles=["Velocidade (km/h)", "Desaceleração e G lateral (g)"])
    fig.add_scatter(x=d["dist_m"], y=d["speed"], row=1, col=1, mode="lines", line=dict(color=T.LIME_DATA, width=2.5),
                    name="Velocidade", hovertemplate="%{y:.1f} km/h<extra></extra>", showlegend=False)
    fig.add_scatter(x=[z["apex_m"]], y=[z["min_kmh"]], row=1, col=1, mode="markers+text", text=["ÁPICE"],
                    textposition="bottom center", textfont=dict(color=T.LIME, size=10),
                    marker=dict(size=10, color=T.LIME, line=dict(color=CHART_BG, width=2)),
                    hoverinfo="skip", showlegend=False)
    fig.add_scatter(x=d["dist_m"], y=d["decel"].clip(lower=0), row=2, col=1, mode="lines", fill="tozeroy",
                    line=dict(color=T.RED, width=1.8), fillcolor="rgba(239,78,63,0.28)", name="Desaceleração",
                    hovertemplate="Freio: %{y:.2f} g<extra></extra>")
    fig.add_scatter(x=d["dist_m"], y=d["glat"].abs(), row=2, col=1, mode="lines",
                    line=dict(color=T.CYAN, width=1.6, dash="dot"), name="G lateral",
                    hovertemplate="Lateral: %{y:.2f} g<extra></extra>")
    for xv, lbl in ((z["brake_start_m"], "início"), (z["brake_end_m"], "fim")):
        fig.add_vline(x=xv, line=dict(color="rgba(255,255,255,0.35)", width=1, dash="dash"))
        fig.add_annotation(x=xv, y=1, yref="y domain", text=lbl, showarrow=False, yanchor="bottom",
                           font=dict(size=10, color=TEXT_MUTED))
    fig.add_vrect(x0=z["brake_start_m"], x1=z["brake_end_m"], fillcolor="rgba(200,243,29,0.05)", line_width=0)
    fig.update_xaxes(title_text="Distância na volta (m)", row=2, col=1)
    fig.update_xaxes(showspikes=True, spikemode="across", spikethickness=1, spikecolor=TEXT_MUTED)
    fig.update_yaxes(rangemode="tozero", row=2, col=1)
    return _base_layout(fig, 470)


def repeat_dotplot(br, corners: list[int] | None = None) -> go.Figure:
    """
    Repetibilidade do ponto de frenagem: cada ponto é uma volta comparável, posição em
    relação à frenagem da melhor volta (0). Direita = freou mais tarde, esquerda = mais cedo.
    """
    rep = br.repeatability().set_index("corner")
    corners = corners or list(rep.index)
    fig = go.Figure()
    labels = []
    for k, cn in enumerate(corners):
        t = br.per_lap[br.per_lap["corner"] == cn]
        ref = float(br.best_zones.loc[br.best_zones["corner"] == cn, "brake_start_m"].iloc[0])
        off = t["brake_start_m"] - ref
        lbl = rep.loc[cn, "curva"]
        labels.append(lbl)
        fig.add_scatter(x=off, y=[lbl] * len(off), mode="markers",
                        marker=dict(size=11, color="rgba(0,0,0,0)", line=dict(color=T.LIME, width=1.6)),
                        customdata=t["lap"], hovertemplate="V%{customdata}: %{x:+.1f} m<extra></extra>",
                        showlegend=False)
        mean = rep.loc[cn, "media_vs_melhor_m"]
        side = "tarde" if mean > 0 else "cedo"
        fig.add_annotation(x=1.0, xref="paper", y=lbl, xanchor="left", showarrow=False, align="left",
                           text=f"<b>±{rep.loc[cn, 'dispersao_m']:.1f} m</b><br>"
                                f"<span style='color:{TEXT_MUTED}'>{mean:+.1f} m {side}</span>".replace(".", ","),
                           font=dict(size=11, color=TEXT))
    fig.add_vline(x=0, line=dict(color=TEXT_MUTED, width=1))
    fig.update_xaxes(title_text="m vs melhor volta · direita = mais tarde", zeroline=False)
    fig.update_yaxes(categoryorder="array", categoryarray=labels[::-1])
    fig = _base_layout(fig, 70 + 46 * len(corners))
    fig.update_layout(margin=dict(l=60, r=92, t=16, b=50), hovermode="closest")
    return fig


def bars_by_corner(df: pd.DataFrame, col: str, title_x: str, fmt: str, color=T.RED, height=260) -> go.Figure:
    """Barras horizontais simples por curva (força de frenagem, taxa de aplicação, dispersão...)."""
    d = df.sort_values("corner", ascending=False)
    fig = go.Figure(go.Bar(x=d[col], y=d["curva"], orientation="h",
                           marker=dict(color=color, line=dict(width=0), cornerradius=3),
                           text=[fmt.format(v).replace(".", ",") for v in d[col]], textposition="outside",
                           textfont=dict(color=TEXT, size=11),
                           hovertemplate="%{y}: %{x:.2f}<extra></extra>"))
    fig.update_xaxes(title_text=title_x, range=[0, float(d[col].max()) * 1.3])
    fig = _base_layout(fig, height)
    fig.update_layout(margin=dict(l=50, r=16, t=10, b=44), bargap=0.3, hovermode="closest")
    return fig


def trail_bars(zones: pd.DataFrame) -> go.Figure:
    """Fração de cada frenagem feita já virando (frenagem combinada / trail)."""
    colors = {"Trail forte": T.LIME_DATA, "Trail moderado": T.AMBER, "Freia reto": T.CYAN, "Só alívio": EXCLUDED_COLOR}
    d = zones.sort_values("corner", ascending=False)
    fig = go.Figure(go.Bar(
        x=d["trail_ratio"] * 100, y=d["curva"], orientation="h",
        marker=dict(color=[colors[c] for c in d["trail_class"]], line=dict(width=0), cornerradius=3),
        text=[f"{c} · {g:.2f} g combinado".replace(".", ",") for c, g in zip(d["trail_class"], d["peak_combined_g"])],
        textposition="outside", textfont=dict(color=TEXT, size=11),
        hovertemplate="%{y}: %{x:.0f}% da frenagem já virando<extra></extra>"))
    fig.update_xaxes(title_text="% da frenagem feita já virando (G lateral > 0,8 g)", range=[0, 175])
    fig = _base_layout(fig, 60 + 34 * len(d))
    fig.update_layout(margin=dict(l=50, r=16, t=10, b=44), bargap=0.3, hovermode="closest")
    return fig
