"""
Etapa 3 — Gráficos (Plotly).

Regras de visual usadas aqui:
  - Eixo X sempre em DISTÂNCIA (m), para alinhar voltas pelo ponto da pista.
  - Velocidade e RPM em gráficos separados, um embaixo do outro, com o mesmo eixo X
    (nunca dois eixos Y no mesmo gráfico: confunde a leitura).
  - Cor segue a volta, não a posição na lista: a mesma volta tem sempre a mesma cor
    (importante na Etapa 4, quando várias voltas forem sobrepostas).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config import settings as cfg
from core.models import Lap

# ---------------------------------------------------------------------------
# Tema escuro. Fundo do gráfico um pouco mais claro que o fundo do site
# (.streamlit/config.toml), e cores validadas para contraste no escuro
# e para daltonismo (ordem fixa, nunca reciclada).
# ---------------------------------------------------------------------------
from ui import theme as T

SITE_BG = T.BG
CHART_BG = T.SURFACE
TEXT = T.TEXT
TEXT_MUTED = T.MUTED
GRID_COLOR = "rgba(255,255,255,0.06)"
# ordem fixa: verde-limão (melhor/referência), ciano (comparada), depois apoio
SERIES_COLORS = [T.LIME_DATA, T.CYAN, "#00A888", T.AMBER, "#E24D8B", "#9887EF", "#D28E05", T.RED]
EXCLUDED_COLOR = "#4A515E"   # cinza: volta só para registro de ajuste (box, corte, muito lenta)
ABNORMAL_COLOR = T.AMBER     # âmbar: volta normal, mas +1 s da melhor (algo aconteceu)

CHANNEL_INFO = {
    "speed_kmh": ("Velocidade", "km/h", "{:.1f}"),
    "rpm": ("RPM", "rpm", "{:.0f}"),
}


def _fmt_lap(sec: float) -> str:
    m, s = divmod(sec, 60)
    return f"{int(m)}:{s:06.3f}"


def _base_layout(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=64, r=24, t=56, b=56),
        hovermode="x unified",          # passa o mouse: mostra todos os valores naquela distância
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=TEXT)),
        paper_bgcolor=CHART_BG,
        plot_bgcolor=CHART_BG,
        font=dict(color=TEXT, family="JetBrains Mono, Consolas, monospace", size=11.5),
        hoverlabel=dict(bgcolor="#1E232B", bordercolor="#323844", font=dict(color=TEXT, family="JetBrains Mono, monospace")),
        separators=",.",                # vírgula decimal, ponto de milhar (padrão brasileiro)
        dragmode=False,                 # no celular, arrastar o dedo rola a página (toque mostra o valor)
    )
    # títulos dos subgráficos (só os que ainda não têm cor própria)
    fig.update_annotations(selector=lambda a: a.font.color is None, font_color=TEXT)
    fig.update_xaxes(showgrid=True, gridcolor=GRID_COLOR, zeroline=False, linecolor="#2A303A",
                     tickfont=dict(color=TEXT_MUTED), title_font=dict(color=TEXT_MUTED),
                     automargin=True, title_standoff=10)
    fig.update_yaxes(showgrid=True, gridcolor=GRID_COLOR, zeroline=False, linecolor="#2A303A",
                     tickfont=dict(color=TEXT_MUTED), title_font=dict(color=TEXT_MUTED),
                     automargin=True, title_standoff=8)
    return fig


def lap_times_chart(laps: list[Lap]) -> go.Figure:
    """
    Tempo de cada volta da sessão (pontos — o eixo não começa em zero, por isso não usamos barras).
      azul  = comparável (até 1 s da melhor)
      âmbar = +1 s da melhor: algo anormal aconteceu
      cinza = box, corte de pista, muito lenta: só para registrar ajuste
    A faixa sombreada é a janela de comparação (melhor volta + 1 s).
    Voltas muito lentas ficam presas no topo, com o tempo real escrito ao lado.
    """
    shown = [l for l in laps if l.status not in ("saida_box", "parcial")]
    inc = [l for l in shown if l.include]
    best = min(inc, key=lambda l: l.lap_time_s) if inc else None
    limit = best.lap_time_s * cfg.SLOW_LAP_FACTOR if best else max(l.lap_time_s for l in shown)
    top = limit * 1.02  # teto do gráfico

    fig = go.Figure()
    if best:
        fig.add_hrect(y0=best.lap_time_s, y1=best.lap_time_s + cfg.COMPARE_WINDOW_S,
                      fillcolor="rgba(200,243,29,0.06)", line_width=0,
                      annotation_text=f"janela de comparação (+{cfg.COMPARE_WINDOW_S:g} s)",
                      annotation_position="bottom left", annotation_font=dict(size=10, color=TEXT_MUTED))
    fig.add_scatter(x=[l.number for l in shown], y=[min(l.lap_time_s, top) for l in shown],
                    mode="lines", line=dict(color="rgba(255,255,255,0.18)", width=1),
                    hoverinfo="skip", showlegend=False)

    def group_of(l: Lap) -> str:
        if l.include:
            return "comp"
        return "setup" if l.setup_only else "anormal"

    groups = (("comp", "Comparável", SERIES_COLORS[0]),
              ("anormal", "+1 s (anormal)", ABNORMAL_COLOR),
              ("setup", "Só ajuste (box, corte, lenta)", EXCLUDED_COLOR))
    for key, name, color in groups:
        group = [l for l in shown if group_of(l) == key]
        if not group:
            continue
        fig.add_scatter(
            x=[l.number for l in group],
            y=[min(l.lap_time_s, top) for l in group],
            mode="markers", name=name,
            marker=dict(color=color, size=11, line=dict(color=CHART_BG, width=2)),
            customdata=[[_fmt_lap(l.lap_time_s), l.reason or "—", l.stint] for l in group],
            hovertemplate="Volta %{x}<br>Tempo %{customdata[0]}<br>Stint %{customdata[2]}"
                          "<br>%{customdata[1]}<extra></extra>",
        )
        clipped = [l for l in group if l.lap_time_s > top]
        for k, l in enumerate(clipped):  # tempo real das voltas cortadas no topo
            near_prev = k > 0 and l.number - clipped[k - 1].number == 1
            fig.add_annotation(x=l.number, y=top, text=_fmt_lap(l.lap_time_s), showarrow=False,
                               yshift=-30 if near_prev else -16, font=dict(size=10, color=TEXT_MUTED))

    if best:
        fig.add_annotation(x=best.number, y=best.lap_time_s, text=f"🏆 {_fmt_lap(best.lap_time_s)}",
                           showarrow=False, yshift=-18, font=dict(size=12, color=TEXT))
        fig.update_yaxes(range=[best.lap_time_s - 1.2, top + 0.4])

    nums = [l.number for l in shown]
    fig.update_xaxes(title="Volta", dtick=1, range=[min(nums) - 0.5, max(nums) + 0.5])
    fig.update_yaxes(title="Tempo (s)")
    return _base_layout(fig, 340).update_layout(hovermode="closest")


def lap_channels_chart(
    laps_data: list[tuple[str, pd.DataFrame]],
    channels: tuple[str, ...] = ("speed_kmh", "rpm"),
    colors: list[str] | None = None,
) -> go.Figure:
    """
    Velocidade e RPM por distância, um gráfico por canal, eixo X compartilhado.

    laps_data -> lista de (rótulo, DataFrame da volta com 'lap_dist_m' e 'lap_time_s')
                 Uma volta na Etapa 3; várias sobrepostas na Etapa 4.
    """
    channels = tuple(c for c in channels if all(c in df for _, df in laps_data))
    colors = colors or SERIES_COLORS
    fig = make_subplots(
        rows=len(channels), cols=1, shared_xaxes=True, vertical_spacing=0.06,
        subplot_titles=[f"{CHANNEL_INFO[c][0]} ({CHANNEL_INFO[c][1]})" for c in channels],
    )
    for i, (label, df) in enumerate(laps_data):
        color = colors[i % len(colors)]
        for row, ch in enumerate(channels, start=1):
            name, unit, _ = CHANNEL_INFO[ch]
            fig.add_scatter(
                x=df["lap_dist_m"], y=df[ch], row=row, col=1,
                mode="lines", line=dict(color=color, width=2),
                name=label, legendgroup=label, showlegend=(row == 1 and len(laps_data) > 1),
                customdata=df["lap_time_s"],
                hovertemplate=f"{label}: %{{y:.0f}} {unit}<extra></extra>",
            )
    for row, ch in enumerate(channels, start=1):
        fig.update_yaxes(title_text=CHANNEL_INFO[ch][1], row=row, col=1)
    fig.update_xaxes(title_text="Distância na volta (m)", row=len(channels), col=1)
    fig.update_xaxes(showspikes=True, spikemode="across", spikethickness=1, spikecolor=TEXT_MUTED)
    return _base_layout(fig, 260 * len(channels) + 60)


def lap_summary(df: pd.DataFrame) -> dict[str, str]:
    """Números rápidos de uma volta (para os cartões acima do gráfico)."""
    out = {
        "Vel. máxima": f"{df['speed_kmh'].max():.1f} km/h",
        "Vel. mínima": f"{df['speed_kmh'].min():.1f} km/h",
        "Vel. média": f"{df['speed_kmh'].mean():.1f} km/h",
    }
    if "rpm" in df:
        out["RPM máx / mín"] = f"{df['rpm'].max():.0f} / {df['rpm'].min():.0f}"
    return out


# ---------------------------------------------------------------------------
# Etapa 4 — Comparação de voltas
# ---------------------------------------------------------------------------
REF_COLOR = T.LIME_DATA       # referência (melhor volta): verde-limão
CMP_COLOR = T.CYAN            # volta comparada: ciano
LOSS_FILL = "rgba(239,78,63,0.30)"    # delta: perdendo tempo (vermelho)
GAIN_FILL = "rgba(163,204,28,0.28)"   # delta: ganhando tempo (verde)


def compare_chart(comp, corners=None, show_rpm: bool = True) -> go.Figure:
    """
    3 gráficos alinhados pela distância:
      1) Delta acumulado (vermelho acima de zero = perdendo; azul abaixo = ganhando)
      2) Velocidade das duas voltas
      3) RPM das duas voltas
    """
    d = comp.data
    ref_lbl = f"Volta {comp.ref.number} (ref.)"
    cmp_lbl = f"Volta {comp.cmp.number}"
    has_rpm = "rpm_ref" in d and show_rpm
    rows = 3 if has_rpm else 2
    fig = make_subplots(
        rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.05,
        row_heights=[0.3, 0.4, 0.3][:rows],
        subplot_titles=["Diferença (s) · acima de 0 = perdendo", "Velocidade (km/h)", "RPM"][:rows],
    )
    x = d["dist_m"]

    # 1) delta: área vermelha (perda) e azul (ganho) + linha
    fig.add_scatter(x=x, y=d["delta_s"].clip(lower=0), row=1, col=1, mode="lines", line=dict(width=0),
                    fill="tozeroy", fillcolor=LOSS_FILL, hoverinfo="skip", showlegend=False)
    fig.add_scatter(x=x, y=d["delta_s"].clip(upper=0), row=1, col=1, mode="lines", line=dict(width=0),
                    fill="tozeroy", fillcolor=GAIN_FILL, hoverinfo="skip", showlegend=False)
    fig.add_scatter(x=x, y=d["delta_s"], row=1, col=1, mode="lines", name="Delta",
                    line=dict(color=TEXT, width=2), showlegend=False,
                    hovertemplate="Delta: %{y:+.3f} s<extra></extra>")
    fig.add_hline(y=0, line=dict(color=TEXT_MUTED, width=1), row=1, col=1)

    # 2) e 3) sobreposição das voltas
    pairs = [("speed", 2, "km/h", ".1f")] + ([("rpm", 3, "rpm", ".0f")] if has_rpm else [])
    for ch, row, unit, f in pairs:
        for col, lbl, color in ((f"{ch}_ref", ref_lbl, REF_COLOR), (f"{ch}_cmp", cmp_lbl, CMP_COLOR)):
            fig.add_scatter(x=x, y=d[col], row=row, col=1, mode="lines", line=dict(color=color, width=2),
                            name=lbl, legendgroup=lbl, showlegend=(row == 2),
                            hovertemplate=f"{lbl}: %{{y:{f}}} {unit}<extra></extra>")

    fig.update_xaxes(title_text="Distância na volta (m)", row=rows, col=1)
    fig.update_xaxes(showspikes=True, spikemode="across", spikethickness=1, spikecolor=TEXT_MUTED)

    # Curvas: linha pontilhada no início de cada trecho + rótulo C1, C2... no ápice
    for c in corners or []:
        if c.start_m > 0:
            fig.add_vline(x=c.start_m, line=dict(color="rgba(255,255,255,0.22)", width=1, dash="dot"))
        fig.add_annotation(x=c.apex_m, y=1.0, xref="x", yref="y domain", yanchor="top", text=f"C{c.number}",
                           showarrow=False, font=dict(size=12, color=TEXT_MUTED))
    return _base_layout(fig, 840 if has_rpm else 620)


def profile_chart(profile: pd.DataFrame, corners=None, label: str = "Volta") -> go.Figure:
    """
    Volta única (régua de 1 m de compare.lap_profile): velocidade e RPM por distância,
    com as curvas marcadas. Usado ao lado do mapa na aba de gráficos.
    """
    has_rpm = "rpm_ref" in profile
    rows = 2 if has_rpm else 1
    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.07,
                        subplot_titles=["Velocidade (km/h)", "RPM"][:rows])
    x = profile["dist_m"]
    fig.add_scatter(x=x, y=profile["speed_ref"], row=1, col=1, mode="lines", name=label,
                    line=dict(color=SERIES_COLORS[0], width=2), showlegend=False,
                    hovertemplate="%{y:.1f} km/h<extra></extra>")
    if has_rpm:
        fig.add_scatter(x=x, y=profile["rpm_ref"], row=2, col=1, mode="lines", name=label,
                        line=dict(color=SERIES_COLORS[0], width=2), showlegend=False,
                        hovertemplate="%{y:.0f} rpm<extra></extra>")
    for c in corners or []:
        if c.start_m > 0:
            fig.add_vline(x=c.start_m, line=dict(color="rgba(255,255,255,0.22)", width=1, dash="dot"))
        fig.add_annotation(x=c.apex_m, y=1.0, xref="x", yref="y domain", yanchor="top", text=f"C{c.number}",
                           showarrow=False, font=dict(size=12, color=TEXT_MUTED))
    fig.update_xaxes(title_text="Distância na volta (m)", row=rows, col=1)
    fig.update_xaxes(showspikes=True, spikemode="across", spikethickness=1, spikecolor=TEXT_MUTED)
    return _base_layout(fig, 620 if has_rpm else 400)


# ---------------------------------------------------------------------------
# Etapas 6 e 7 — Curvas
# ---------------------------------------------------------------------------
OTHER_LAP_COLOR = "rgba(154,160,168,0.45)"   # demais voltas: cinza translúcido


def corner_speed_chart(stats, corner_number: int) -> go.Figure:
    """
    Velocidade de TODAS as voltas comparáveis dentro de uma curva.
    Verde-água = melhor passagem nessa curva · laranja = melhor volta (se for outra) · cinza = demais.
    Pontos marcam frenagem (▼), mínima (●) e aceleração (▲) da melhor passagem.
    """
    c = next(c for c in stats.corners if c.number == corner_number)
    table = stats.corner_table(corner_number)
    best_pass = int(table.iloc[0]["lap"])
    x0, x1 = max(c.start_m - 30, 0.0), c.end_m + 10
    fig = go.Figure()
    order = [n for n in stats.comparisons if n not in (best_pass, stats.best.number)] + \
            ([stats.best.number] if stats.best.number != best_pass else []) + [best_pass]
    for n in order:
        d = stats.comparisons[n].data
        m = (d["dist_m"] >= x0) & (d["dist_m"] <= x1)
        t = float(table.loc[table["lap"] == n, "time_s"].iloc[0])
        if n == best_pass:
            color, width, name = REF_COLOR, 3, f"V{n} · melhor passagem ({t:.3f} s)".replace(".", ",")
        elif n == stats.best.number:
            color, width, name = CMP_COLOR, 2, f"V{n} · melhor volta ({t:.3f} s)".replace(".", ",")
        else:
            color, width, name = OTHER_LAP_COLOR, 1.3, f"V{n} ({t:.3f} s)".replace(".", ",")
        fig.add_scatter(x=d.loc[m, "dist_m"], y=d.loc[m, "speed_cmp"], mode="lines", name=name,
                        line=dict(color=color, width=width),
                        hovertemplate=f"V{n}: %{{y:.1f}} km/h<extra></extra>",
                        showlegend=n in (best_pass, stats.best.number))
    r = table.iloc[0]
    for key, sym, txt in (("brake_m", "triangle-down", "frenagem"), ("apex_m", "circle", "mínima"),
                          ("accel_m", "triangle-up", "aceleração")):
        d = stats.comparisons[best_pass].data
        yv = float(np.interp(r[key], d["dist_m"], d["speed_cmp"]))
        fig.add_scatter(x=[r[key]], y=[yv], mode="markers", marker=dict(symbol=sym, size=11, color=TEXT,
                        line=dict(color=CHART_BG, width=1)), name=txt, showlegend=False,
                        hovertemplate=f"{txt} (melhor passagem): %{{x:.0f}} m<extra></extra>")
    fig.add_vrect(x0=c.start_m, x1=c.end_m, fillcolor="rgba(255,255,255,0.03)", line_width=0)
    fig.update_xaxes(title="Distância na volta (m)", range=[x0, x1])
    fig.update_yaxes(title="km/h")
    return _base_layout(fig, 420)


def corner_loss_bars(summary: pd.DataFrame, top_n: int = 3) -> go.Figure:
    """Perda média por curva (vs a melhor passagem), da maior para a menor. Top N destacadas."""
    s = summary.sort_values("perda_media_s")  # barras horizontais: maior em cima
    colors = [SERIES_COLORS[7] if c in set(summary.head(top_n)["curva"]) else EXCLUDED_COLOR for c in s["curva"]]
    fig = go.Figure(go.Bar(
        x=s["perda_media_s"], y=s["curva"], orientation="h",
        marker=dict(color=colors, line=dict(width=0), cornerradius=4),
        text=[f"{v:.3f} s".replace(".", ",") for v in s["perda_media_s"]], textposition="outside",
        textfont=dict(color=TEXT),
        customdata=s[["melhor_passagem_volta", "perda_max_s"]].to_numpy(),
        hovertemplate="%{y}<br>Perda média: %{x:.3f} s<br>Pior volta: %{customdata[1]:.3f} s"
                      "<br>Melhor passagem: V%{customdata[0]}<extra></extra>",
    ))
    fig.update_xaxes(title="Tempo perdido em média por volta (s) vs a melhor passagem na curva",
                     range=[0, float(s["perda_media_s"].max()) * 1.25])
    fig.update_layout(bargap=0.25, showlegend=False)
    return _base_layout(fig, 60 + 42 * len(s)).update_layout(hovermode="closest")


# ---------------------------------------------------------------------------
# Tela CURVAS (simples): melhor passagem x volta típica
# ---------------------------------------------------------------------------
def corner_best_vs_typical(stats, corner_number: int) -> go.Figure:
    """
    Velocidade dentro de uma curva: a sua MELHOR passagem (verde) contra a sua passagem TÍPICA
    (mediana das outras voltas comparáveis, ciano). ▼ = começa a frear · ● = ponto mais lento.
    """
    c = next(c for c in stats.corners if c.number == corner_number)
    table = stats.corner_table(corner_number)
    best_pass = int(table.iloc[0]["lap"])
    x0, x1 = max(c.start_m - 30, 0.0), c.end_m + 10
    grid = np.arange(x0, x1, 1.0)
    traces = {}
    for nlap, comp in stats.comparisons.items():
        d = comp.data
        traces[nlap] = np.interp(grid, d["dist_m"], d["speed_cmp"])
    others = [traces[k] for k in traces if k != best_pass]
    typical = np.median(np.vstack(others), axis=0) if others else traces[best_pass]
    fig = go.Figure()
    fig.add_scatter(x=grid, y=typical, mode="lines", name="Sua passagem típica",
                    line=dict(color=T.CYAN, width=2.5), hovertemplate="típica: %{y:.1f} km/h<extra></extra>")
    fig.add_scatter(x=grid, y=traces[best_pass], mode="lines", name=f"Sua melhor passagem (V{best_pass})",
                    line=dict(color=T.LIME_DATA, width=3), hovertemplate="melhor: %{y:.1f} km/h<extra></extra>")
    rest = table.iloc[1:]
    for (bm, am, color) in ((table.iloc[0]["brake_m"], table.iloc[0]["apex_m"], T.LIME),
                            (float(rest["brake_m"].median()) if len(rest) else None,
                             float(rest["apex_m"].median()) if len(rest) else None, T.CYAN)):
        if bm is None:
            continue
        src = traces[best_pass] if color == T.LIME else typical
        for xv, sym in ((bm, "triangle-down"), (am, "circle")):
            fig.add_scatter(x=[xv], y=[float(np.interp(xv, grid, src))], mode="markers", showlegend=False,
                            marker=dict(symbol=sym, size=12, color=color, line=dict(color=CHART_BG, width=1.5)),
                            hoverinfo="skip")
    fig.add_vrect(x0=c.start_m, x1=c.end_m, fillcolor="rgba(255,255,255,0.03)", line_width=0)
    fig.update_xaxes(title_text="Distância na volta (m)", range=[x0, x1])
    fig.update_yaxes(title_text="km/h")
    fig = _base_layout(fig, 360)
    fig.update_layout(legend=dict(orientation="h", y=1.08, x=0), margin=dict(l=52, r=12, t=40, b=48))
    return fig
