"""Pequenos blocos de interface em HTML (estilizados por ui/theme.py)."""
from __future__ import annotations

import base64
import html as _h

import numpy as np
import streamlit as st

from ui import theme as T


def fmt_lap(sec: float) -> str:
    m, s = divmod(sec, 60)
    return f"{int(m)}:{s:06.3f}"


def n(v: float, dec: int = 3, sign: bool = False) -> str:
    """Número com vírgula decimal."""
    return (f"{v:+.{dec}f}" if sign else f"{v:.{dec}f}").replace(".", ",")


def html(block: str) -> None:
    st.html(block)


def svg_img(svg: str, height: int | None = None, width: str = "100%") -> str:
    """SVG como <img> (data URI): o st.html remove <svg> embutido por segurança."""
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    h = f"height:{height}px;" if height else ""
    return f'<img src="data:image/svg+xml;base64,{b64}" style="width:{width};{h}display:block" alt="">'



def esc(s) -> str:
    return _h.escape(str(s))


def sparkline(values, width=220, height=34, color=T.LIME, highlight_min=False) -> str:
    """Mini gráfico de linha em SVG (para cartões)."""
    v = np.asarray([x for x in values if x is not None and np.isfinite(x)], dtype=float)
    if len(v) < 2:
        return ""
    lo, hi = float(v.min()), float(v.max())
    rng = hi - lo or 1.0
    xs = np.linspace(2, width - 2, len(v))
    ys = height - 3 - (v - lo) / rng * (height - 6)
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    dot = ""
    if highlight_min:
        i = int(np.argmin(v))
        dot = f'<circle cx="{xs[i]:.1f}" cy="{ys[i]:.1f}" r="3" fill="{T.LIME}"/>'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
           f'preserveAspectRatio="none"><polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.8" '
           f'stroke-linejoin="round"/>{dot}</svg>')
    return svg_img(svg, height)


def kpi(label: str, value: str, sub: str = "", spark: str = "") -> str:
    return (f'<div class="vr-kpi"><div class="k">{label}</div><div class="v">{value}</div>'
            f'{spark}<div class="s">{sub}</div></div>')


def kpi_row(cards: list[str]) -> None:
    cols = st.columns(len(cards))
    for c, card in zip(cols, cards):
        with c:
            html(card)


def section(title: str, sub: str = "", accent: str = "") -> None:
    a = f'<span class="accent">{accent}</span><br>' if accent else ""
    s = f'<div class="vr-sub">{sub}</div>' if sub else ""
    html(f'<div class="vr-section">{a}{title}</div>{s}')


def brand(session_name: str = "", date: str = "") -> str:
    meta = " · ".join(x for x in (session_name, date) if x)
    return (f'<div class="vr-brand">{svg_img(T.LOGO_SVG, 34, "34px")}<div><div class="name">VOLTA <b>RÁPIDA</b></div>'
            f'<div class="tag">{esc(meta) or "telemetria de kart"}</div></div></div>')


def exec_bar(segments: list[tuple[str, float]], total_ideal: float, best: float) -> str:
    """Barra de execução: volta ideal dividida por curva x melhor volta (como no 'Execution rate')."""
    shades = ["#7FA318", "#A3CC1C", "#B9DE3A", "#8FB51A", "#C8F31D", "#97BE1F", "#ADD52C", "#86AC17"]
    segs = "".join(
        f'<div style="flex:{t:.3f};background:{shades[i % len(shades)]};color:#0B0D10;font-family:{T.FONT_MONO};'
        f'font-size:10.5px;font-weight:700;display:flex;align-items:center;justify-content:center;'
        f'border-radius:3px">{esc(lbl)}</div>'
        for i, (lbl, t) in enumerate(segments))
    pct = total_ideal / best * 100
    gap = best - total_ideal
    return f"""
<div class="vr-card">
 <div style="display:flex;justify-content:space-between;align-items:baseline">
   <div class="vr-eyebrow">Taxa de execução <span class="vr-pill">esta sessão</span></div>
   <div class="mono c-lime" style="font-size:26px;font-weight:700">{n(pct, 1)}%</div></div>
 <div style="display:grid;grid-template-columns:110px 1fr 80px;gap:8px 12px;align-items:center;margin-top:10px">
   <div class="vr-eyebrow" style="font-size:11px">Volta ideal</div>
   <div style="display:flex;gap:2px;height:18px;width:{pct:.2f}%">{segs}</div>
   <div class="mono" style="font-size:12px;text-align:right">{fmt_lap(total_ideal)}</div>
   <div class="vr-eyebrow" style="font-size:11px">Sua melhor</div>
   <div style="display:flex;height:18px"><div style="flex:{total_ideal:.3f};background:{T.CYAN};border-radius:3px 0 0 3px"></div>
        <div style="flex:{gap:.3f};background:{T.AMBER};border-radius:0 3px 3px 0"></div></div>
   <div class="mono" style="font-size:12px;text-align:right">{fmt_lap(best)}</div>
 </div>
 <div class="vr-sub" style="margin-top:10px">Você montou <b class="c-lime">{n(pct, 1)}%</b> da sua volta ideal,
   deixando <b class="c-amber">+{n(gap)} s</b> na pista nesta sessão.</div>
</div>"""


_DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def fmt_date(date: str | None, time: str | None = None) -> str:
    """'Saturday, October 31, 2026' + '2:13 PM' -> 'sábado, 31/10/2026 · 14:13' (deixa como está se não reconhecer)."""
    from datetime import datetime
    out = date or ""
    for f in ("%A, %B %d, %Y", "%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            d = datetime.strptime(date or "", f)
            out = f"{_DIAS[d.weekday()]}, {d:%d/%m/%Y}"
            break
        except ValueError:
            continue
    if time and time.strip(" :"):
        for f in ("%I:%M %p", "%H:%M", "%H:%M:%S"):
            try:
                out += f" · {datetime.strptime(time, f):%H:%M}"
                break
            except ValueError:
                continue
        else:
            out += f" · {time}"
    return out or "data não registrada"
