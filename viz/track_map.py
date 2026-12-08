"""
Etapa 5 — Mapa da pista sincronizado com os gráficos.

Monta um painel HTML com dois gráficos Plotly lado a lado:
  esquerda: mapa da pista (traçado pelo GPS), colorido por onde se ganha/perde tempo
            ou pela velocidade, com as curvas numeradas;
  direita : delta + velocidade + RPM por distância.

Os dois conversam por JavaScript:
  - passe o mouse no gráfico  -> um marcador anda no mapa mostrando ONDE é aquele ponto;
  - passe o mouse no mapa      -> uma linha vertical aparece no gráfico naquele ponto;
  - clique numa curva do mapa  -> o gráfico dá zoom nela; "Volta inteira" desfaz.

A biblioteca plotly.js é servida localmente pelo próprio Streamlit (pasta static/),
então funciona sem internet (ex.: no kartódromo).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from core.distance import to_local_xy
from viz.charts import CHART_BG, CMP_COLOR, REF_COLOR, TEXT, TEXT_MUTED, _base_layout

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
PLOTLY_LOCAL = "/app/static/plotly.min.js"
PLOTLY_CDN = "https://cdn.plot.ly/plotly-2.35.2.min.js"

# escala divergente (ganho azul · neutro cinza · perda vermelho) e sequencial (velocidade)
DELTA_SCALE = [[0.0, "#A3CC1C"], [0.5, "#5B6472"], [1.0, "#EF4E3F"]]   # ganha verde · perde vermelho
SPEED_SCALE = [[0.0, "#26300A"], [1.0, "#D8FF4F"]]                      # lento escuro → rápido limão


def ensure_plotly_js() -> None:
    """Copia o plotly.js do pacote Python para static/ (uma vez), para uso offline."""
    target = STATIC_DIR / "plotly.min.js"
    if not target.exists():
        from plotly.offline import get_plotlyjs
        STATIC_DIR.mkdir(exist_ok=True)
        target.write_text(get_plotlyjs(), encoding="utf-8")


def _loss_rate(dist: np.ndarray, delta: np.ndarray, window_m: float = 10.0) -> np.ndarray:
    """Tempo ganho/perdido a cada 10 m (s/10 m): inclinação do delta, suavizada."""
    step = float(np.median(np.diff(dist)))
    k = max(int(window_m / step), 1)
    rate = np.gradient(delta, dist) * window_m
    ker = np.ones(k) / k
    return np.convolve(np.pad(rate, k // 2, mode="edge"), ker, mode="valid")[: len(rate)]


def build_map_figure(d: pd.DataFrame, corners, color_by: str, ref_label: str, cmp_label: str | None):
    """
    d: régua de 1 m com dist_m, lat_ref, lon_ref, speed_ref [+ lat_cmp, lon_cmp, speed_cmp, delta_s].
    Retorna (figura, índices dos traços que o JavaScript move, coordenadas x/y).
    """
    lat0, lon0 = float(d["lat_ref"].mean()), float(d["lon_ref"].mean())
    x, y = to_local_xy(d["lat_ref"].to_numpy(), d["lon_ref"].to_numpy(), lat0, lon0)
    has_cmp = cmp_label is not None and "lat_cmp" in d
    if has_cmp:
        xc, yc = to_local_xy(d["lat_cmp"].to_numpy(), d["lon_cmp"].to_numpy(), lat0, lon0)
    else:
        xc, yc = x, y

    fig = go.Figure()
    # 0) traçado da volta comparada (linha fina laranja) — dá para ver diferença de trajetória
    fig.add_scatter(x=xc if has_cmp else [], y=yc if has_cmp else [], mode="lines",
                    line=dict(color=CMP_COLOR, width=1.5), opacity=0.7,
                    name=f"Traçado {cmp_label}" if has_cmp else "", hoverinfo="skip",
                    showlegend=has_cmp)

    # 1) traçado da referência colorido
    dist = d["dist_m"].to_numpy()
    if color_by == "delta" and "delta_s" in d:
        val = _loss_rate(dist, d["delta_s"].to_numpy())
        lim = float(np.nanpercentile(np.abs(val), 95)) or 0.01
        marker = dict(color=val, colorscale=DELTA_SCALE, cmin=-lim, cmax=lim, size=6,
                      colorbar=dict(title=dict(text="s / 10 m", font=dict(color=TEXT_MUTED, size=11)),
                                    tickfont=dict(color=TEXT_MUTED, size=10), thickness=10, len=0.6,
                                    tickvals=[-lim, 0, lim], ticktext=["ganha", "0", "perde"]))
    else:
        val = d["speed_ref"].to_numpy()
        marker = dict(color=val, colorscale=SPEED_SCALE, size=6,
                      colorbar=dict(title=dict(text="km/h", font=dict(color=TEXT_MUTED, size=11)),
                                    tickfont=dict(color=TEXT_MUTED, size=10), thickness=10, len=0.6))
    fig.add_scatter(x=x, y=y, mode="markers", marker=marker, name=ref_label, showlegend=False,
                    customdata=dist, hovertemplate="%{customdata:.0f} m<extra></extra>")

    # 2) curvas: rótulo deslocado para fora do traçado
    cx, cy = float(np.mean(x)), float(np.mean(y))
    lx, ly, txt, cd = [], [], [], []
    for c in corners:
        i = int(np.argmin(np.abs(dist - c.apex_m)))
        vx, vy = x[i] - cx, y[i] - cy
        norm = float(np.hypot(vx, vy)) or 1.0
        lx.append(x[i] + vx / norm * 14)
        ly.append(y[i] + vy / norm * 14)
        txt.append(f"C{c.number}")
        cd.append([c.start_m, c.end_m, c.label])
    fig.add_scatter(x=lx, y=ly, mode="markers+text", text=txt, textposition="middle center",
                    textfont=dict(color=TEXT, size=11),
                    marker=dict(size=24, color="#1E232B", line=dict(color="#4A515E", width=1)),
                    customdata=cd, hovertemplate="%{customdata[2]}<br>clique para dar zoom<extra></extra>",
                    showlegend=False)

    # 3) largada/chegada
    fig.add_scatter(x=[x[0]], y=[y[0]], mode="markers+text", text=["🏁"], textposition="top center",
                    marker=dict(size=9, color=TEXT, symbol="line-ew-open", line=dict(width=3, color=TEXT)),
                    hoverinfo="skip", showlegend=False)

    # 4) e 5) marcadores que andam com o mouse
    fig.add_scatter(x=[x[0]], y=[y[0]], mode="markers", name=ref_label,
                    marker=dict(size=20, color="rgba(0,0,0,0)", line=dict(color=REF_COLOR, width=3)),
                    hoverinfo="skip", showlegend=True)  # anel: não some atrás do marcador da outra volta
    fig.add_scatter(x=[xc[0]] if has_cmp else [], y=[yc[0]] if has_cmp else [], mode="markers",
                    name=cmp_label or "", marker=dict(size=11, color=CMP_COLOR, line=dict(color=CHART_BG, width=1)),
                    hoverinfo="skip", showlegend=has_cmp)

    _base_layout(fig, 560)
    fig.update_layout(hovermode="closest", margin=dict(l=8, r=8, t=40, b=8),
                      legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom"),
                      dragmode=False)
    fig.update_xaxes(visible=False, showgrid=False)
    fig.update_yaxes(visible=False, showgrid=False, scaleanchor="x", scaleratio=1)
    traces = {"track": 1, "labels": 2, "ref": 4, "cmp": 5}
    return fig, traces, (x, y, xc, yc)


def synced_panel_html(d: pd.DataFrame, corners, charts_fig: go.Figure, color_by: str,
                      ref_label: str, cmp_label: str | None = None, video: dict | None = None) -> tuple[str, int]:
    """
    HTML do painel mapa + gráficos sincronizados. Retorna (html, altura em px).
    video (opcional, sessões GoPro) = {"port", "sources": [{"path","start"}], "ref_t0", "cmp_t0"}:
      ref_t0/cmp_t0 = início da volta no vídeo (s). O vídeo acompanha o mouse e vice-versa.
    """
    map_fig, tr, (x, y, xc, yc) = build_map_figure(d, corners, color_by, ref_label, cmp_label)
    if video:
        map_fig.update_layout(height=430)
    # margens fixas e generosas: dentro do painel o Plotly não recalcula bem as margens automáticas
    charts_fig = go.Figure(charts_fig)
    charts_fig.update_layout(margin=dict(l=64, r=28, t=70, b=60))
    charts_fig.update_yaxes(automargin=True)
    charts_fig.update_xaxes(automargin=True, title_standoff=12)
    charts_h = int(charts_fig.layout.height or 800)
    payload = {
        "dist": np.round(d["dist_m"].to_numpy(), 2).tolist(),
        "x": np.round(x, 2).tolist(), "y": np.round(y, 2).tolist(),
        "xc": np.round(xc, 2).tolist(), "yc": np.round(yc, 2).tolist(),
        "vref": np.round(d["speed_ref"].to_numpy(), 1).tolist(),
        "vcmp": np.round(d["speed_cmp"].to_numpy(), 1).tolist() if "speed_cmp" in d else None,
        "delta": np.round(d["delta_s"].to_numpy(), 3).tolist() if "delta_s" in d else None,
        "corners": [[c.start_m, c.end_m, c.label] for c in corners],
        "tr": tr, "hasCmp": cmp_label is not None,
        "refLabel": ref_label, "cmpLabel": cmp_label or "",
        "video": None,
    }
    if video:
        payload["video"] = {
            "port": video["port"], "sources": video["sources"],
            "ref_t0": video["ref_t0"], "cmp_t0": video.get("cmp_t0"),
            "tref": np.round(d["t_ref"].to_numpy(), 3).tolist(),
            "tcmp": np.round(d["t_cmp"].to_numpy(), 3).tolist() if "t_cmp" in d else None,
        }
    html = _TEMPLATE.replace("__MAP__", map_fig.to_json()) \
                    .replace("__CHARTS__", charts_fig.to_json()) \
                    .replace("__DATA__", json.dumps(payload)) \
                    .replace("__LOCAL__", PLOTLY_LOCAL).replace("__CDN__", PLOTLY_CDN) \
                    .replace("__BG__", CHART_BG).replace("__TEXT__", TEXT).replace("__MUTED__", TEXT_MUTED) \
                    .replace("__REF__", REF_COLOR).replace("__CMP__", CMP_COLOR) \
                    .replace("__CH__", str(charts_h))
    left_h = 60 + 430 + 60 + ((140 if cmp_label else 270) if video else 0) + (0 if video else 130)
    return html, max(charts_h, left_h, 620) + 60


_TEMPLATE = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet">
<style>
  html, body { margin:0; padding:0; background:transparent; color:__TEXT__;
               font-family: "JetBrains Mono", Consolas, monospace; font-size:12.5px; }
  .wrap { display:flex; gap:12px; align-items:flex-start; }
  .left { flex: 0 0 40%; min-width:300px; position:sticky; top:0; }
  .right { flex: 1 1 60%; min-width:0; }
  .card { background:__BG__; border-radius:10px; }
  #info { background:__BG__; border-radius:10px; padding:10px 12px; margin-bottom:10px; line-height:1.6; }
  #info b { font-weight:600; }
  .muted { color:__MUTED__; }
  .ref { color:__REF__; } .cmp { color:__CMP__; }
  .vids { display:flex; gap:8px; margin-bottom:10px; }
  .vbox { flex:1; min-width:0; background:__BG__; border-radius:10px; overflow:hidden; position:relative; }
  .vbox video { width:100%; display:block; aspect-ratio:16/9; background:#000; }
  .vbox .tag { position:absolute; top:6px; left:8px; font-size:11px; padding:2px 7px; border-radius:6px;
               background:rgba(11,13,16,.75); }
  .vctl { margin:-4px 0 10px; display:flex; gap:8px; align-items:center; }
  .loss { color:#FF6B5C; font-weight:600; } .gain { color:#C8F31D; font-weight:600; }
  button { background:#1E232B; color:__TEXT__; border:1px solid #3a404b; border-radius:6px;
           padding:4px 10px; cursor:pointer; font-size:12px; margin-top:6px; }
  button:hover { border-color:__MUTED__; }
  @media (max-width: 900px) { .wrap { flex-direction:column; } .left { position:static; width:100%; min-width:0; flex:none; } .right { width:100%; } body { overflow:auto; } }
</style>
<script src="__LOCAL__"></script>
<script>if (!window.Plotly) { document.write('<script src="__CDN__"><\/script>'); }</script>
</head><body>
<div class="wrap">
  <div class="left">
    <div id="info"><span class="muted">Passe o mouse no gráfico ou no mapa.</span></div>
    <div id="vids" class="vids" style="display:none"></div>
    <div id="vctl" class="vctl" style="display:none"><button id="play">▶ Reproduzir volta</button>
      <span class="muted" style="font-size:11.5px">O vídeo segue o mouse; reproduzindo, o mapa e o gráfico seguem o vídeo.</span></div>
    <div id="map" class="card"></div>
    <button id="reset">↺ Volta inteira</button>
    <span class="muted" style="margin-left:8px;font-size:12px">Clique numa curva do mapa para dar zoom.</span>
  </div>
  <div class="right"><div id="charts" class="card"></div></div>
</div>
<script>
const MAPF = __MAP__;
const CHF = __CHARTS__;
const D = __DATA__;
const cfg = {displaylogo:false, responsive:true,
             modeBarButtonsToRemove:["select2d","lasso2d","autoScale2d","toggleSpikelines"]};
const mapDiv = document.getElementById("map"), chDiv = document.getElementById("charts");
const info = document.getElementById("info");
const baseShapes = (CHF.layout.shapes || []).slice();

function fmt(v, dec) { return v.toFixed(dec).replace(".", ","); }
function idxFromDist(d) {           // busca binária na régua de distância
  let lo = 0, hi = D.dist.length - 1;
  while (lo < hi) { const m = (lo + hi) >> 1; if (D.dist[m] < d) lo = m + 1; else hi = m; }
  return lo;
}
function cornerAt(d) {
  for (const c of D.corners) if (d >= c[0] && d <= c[1]) return c[2];
  return "reta";
}
// ---------- vídeo (GoPro) ----------
const V = D.video;
let vRef = null, vCmp = null, playing = false;
function srcFor(T) {                 // tempo global -> (url do capítulo, tempo local)
  let s = V.sources[0];
  for (const c of V.sources) if (c.start <= T) s = c;
  const base = new URL("/", document.baseURI);
  return [base.protocol + "//" + base.hostname + ":" + V.port + s.path, T - s.start];
}
function seek(v, T) {
  if (!v) return;
  const [url, t] = srcFor(T);
  if (v.dataset.url !== url) { v.dataset.url = url; v.src = url; }
  if (v.seeking) { v.dataset.pending = t; return; }
  v.currentTime = Math.max(t, 0);
}
function makeVideo(label, cls) {
  const box = document.createElement("div"); box.className = "vbox";
  const v = document.createElement("video"); v.muted = true; v.playsInline = true; v.preload = "metadata";
  v.addEventListener("seeked", () => { if (v.dataset.pending) { const t = +v.dataset.pending; delete v.dataset.pending; v.currentTime = t; } });
  const tag = document.createElement("div"); tag.className = "tag " + cls; tag.textContent = "● " + label;
  box.appendChild(v); box.appendChild(tag); document.getElementById("vids").appendChild(box);
  return v;
}
if (V) {
  document.getElementById("vids").style.display = "flex";
  document.getElementById("vctl").style.display = "flex";
  vRef = makeVideo(D.refLabel, "ref");
  if (D.hasCmp && V.tcmp) vCmp = makeVideo(D.cmpLabel, "cmp");
  seek(vRef, V.ref_t0); if (vCmp) seek(vCmp, V.cmp_t0);
  document.getElementById("play").onclick = () => {
    if (playing) { vRef.pause(); return; }
    seek(vRef, V.ref_t0); vRef.play(); playing = true;
    document.getElementById("play").textContent = "❚❚ Pausar";
  };
  vRef.addEventListener("pause", () => { playing = false; document.getElementById("play").textContent = "▶ Reproduzir volta"; });
  vRef.addEventListener("timeupdate", () => {
    if (!playing) return;
    const [, t0local] = srcFor(V.ref_t0);
    const tl = vRef.currentTime - t0local;           // tempo dentro da volta
    let lo = 0, hi = V.tref.length - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (V.tref[m] < tl) lo = m + 1; else hi = m; }
    if (tl > V.tref[V.tref.length - 1]) { vRef.pause(); return; }
    setCursor(lo, true, true);
  });
}

let pending = null;
function setCursor(i, fromMap, fromVideo) {
  if (!started) return;
  if (pending !== null) cancelAnimationFrame(pending);
  pending = requestAnimationFrame(() => {
    pending = null;
    const upd = {x: [[D.x[i]]], y: [[D.y[i]]]};
    Plotly.restyle(mapDiv, upd, [D.tr.ref]);
    if (D.hasCmp) Plotly.restyle(mapDiv, {x: [[D.xc[i]]], y: [[D.yc[i]]]}, [D.tr.cmp]);
    if (fromMap) {
      const cursor = {type:"line", xref:"x", yref:"paper", x0:D.dist[i], x1:D.dist[i], y0:0, y1:1,
                      line:{color:"__TEXT__", width:1}};
      Plotly.relayout(chDiv, {shapes: baseShapes.concat([cursor])});
    }
    if (V && !fromVideo) {
      seek(vRef, V.ref_t0 + V.tref[i]);
      if (vCmp) seek(vCmp, V.cmp_t0 + V.tcmp[i]);
    }
    let h = `<b>${fmt(D.dist[i],0)} m</b> · ${cornerAt(D.dist[i])}<br>` +
            `<span class="ref">● ${D.refLabel}: ${fmt(D.vref[i],1)} km/h</span>`;
    if (D.hasCmp) {
      h += `<br><span class="cmp">● ${D.cmpLabel}: ${fmt(D.vcmp[i],1)} km/h</span>`;
      const dl = D.delta[i];
      const cls = Math.abs(dl) < 0.005 ? "muted" : (dl > 0 ? "loss" : "gain");
      h += `<br>Delta acumulado: <span class="${cls}">${dl >= 0 ? "+" : ""}${fmt(dl,3)} s</span>`;
    }
    info.innerHTML = h;
  });
}

// O Streamlit monta todas as abas de uma vez, com as abas escondidas sem largura.
// Plotly mede os textos ao desenhar: desenhar escondido embaralha legendas e eixos.
// Por isso só desenhamos quando o painel fica visível (e redesenhamos ao redimensionar).
let started = false;
function whenVisible(fn) {
  const ok = () => document.body.clientWidth > 0 && mapDiv.clientWidth > 0;
  if (ok()) { fn(); return; }
  const ro = new ResizeObserver(() => { if (!started && ok()) { ro.disconnect(); fn(); } });
  ro.observe(document.body);
}
whenVisible(() => { started = true; init(); });
new ResizeObserver(() => {
  if (started && document.body.clientWidth > 0) { Plotly.Plots.resize(mapDiv); Plotly.Plots.resize(chDiv); }
}).observe(document.body);

// Celular: mapa menor, e o painel cresce para caber tudo (sem rolagem dentro de rolagem).
const NARROW = window.innerWidth < 900;
if (NARROW) { MAPF.layout.height = Math.min(MAPF.layout.height || 430, 300);
              CHF.layout.margin = {l: 48, r: 10, t: 60, b: 50}; }
function fitFrame() {
  if (!NARROW) return;
  try { const f = window.frameElement; if (f) f.style.height = (document.body.scrollHeight + 16) + "px"; } catch (e) {}
}
new ResizeObserver(fitFrame).observe(document.body);

function init() {
Promise.all([Plotly.newPlot(mapDiv, MAPF.data, MAPF.layout, cfg),
             Plotly.newPlot(chDiv, CHF.data, CHF.layout, cfg)]).then(() => {
  chDiv.on("plotly_hover", e => { if (e.points.length) setCursor(idxFromDist(e.points[0].x), false); });
  chDiv.on("plotly_unhover", () => {});
  mapDiv.on("plotly_hover", e => {
    const p = e.points[0];
    if (p.curveNumber === D.tr.track) setCursor(p.pointNumber, true);
  });
  mapDiv.on("plotly_unhover", () => Plotly.relayout(chDiv, {shapes: baseShapes}));
  mapDiv.on("plotly_click", e => {
    const p = e.points[0];
    if (p.curveNumber === D.tr.labels) {
      const [a, b] = p.customdata;
      Plotly.relayout(chDiv, {"xaxis.range": [a - 10, b + 10]});
    } else if (p.curveNumber === D.tr.track) {
      setCursor(p.pointNumber, true);
    }
  });
  document.getElementById("reset").onclick = () => Plotly.relayout(chDiv, {"xaxis.autorange": true});
  fitFrame();
});
}
</script>
</body></html>
"""


def corner_highlight_map(profile: pd.DataFrame, corners, highlight: dict[int, str], height: int = 420,
                         notes: dict[int, str] | None = None) -> go.Figure:
    """
    Mapa simples (sem sincronização) com trechos de curvas destacados.
    highlight -> {número da curva: cor}. notes -> texto extra no rótulo (ex.: "+0,13 s").
    """
    lat0, lon0 = float(profile["lat_ref"].mean()), float(profile["lon_ref"].mean())
    x, y = to_local_xy(profile["lat_ref"].to_numpy(), profile["lon_ref"].to_numpy(), lat0, lon0)
    dist = profile["dist_m"].to_numpy()
    fig = go.Figure()
    fig.add_scatter(x=x, y=y, mode="lines", line=dict(color="#4a515e", width=6), hoverinfo="skip", showlegend=False)
    for c in corners:
        if c.number in highlight:
            m = (dist >= c.start_m) & (dist <= c.end_m)
            fig.add_scatter(x=x[m], y=y[m], mode="lines", line=dict(color=highlight[c.number], width=7),
                            hoverinfo="skip", showlegend=False)
    cx, cy = float(np.mean(x)), float(np.mean(y))
    for c in corners:
        i = int(np.argmin(np.abs(dist - c.apex_m)))
        vx, vy = x[i] - cx, y[i] - cy
        n = float(np.hypot(vx, vy)) or 1.0
        hl = c.number in highlight
        txt = f"C{c.number}" + (f"  {notes[c.number]}" if notes and c.number in notes else "")
        fig.add_annotation(x=x[i] + vx / n * 16, y=y[i] + vy / n * 16, text=txt, showarrow=False,
                           font=dict(size=12 if hl else 10, color=TEXT if hl else TEXT_MUTED),
                           bgcolor="#262b34" if hl else "rgba(0,0,0,0)",
                           bordercolor=highlight.get(c.number, "rgba(0,0,0,0)"), borderwidth=1, borderpad=3)
    fig.add_scatter(x=[x[0]], y=[y[0]], mode="text", text=["🏁"], textposition="top center",
                    hoverinfo="skip", showlegend=False)
    _base_layout(fig, height)
    fig.update_layout(margin=dict(l=8, r=8, t=8, b=8), hovermode=False, dragmode=False)
    fig.update_xaxes(visible=False, showgrid=False)
    fig.update_yaxes(visible=False, showgrid=False, scaleanchor="x", scaleratio=1)
    return fig
