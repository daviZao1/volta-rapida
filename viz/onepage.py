"""
Relatório de 1 página (HTML autônomo): abre em qualquer celular/PC, imprime em PDF
(Compartilhar › Imprimir › Salvar PDF) e manda no WhatsApp.
Contém: números da sessão, mapa de foco, as 3 mudanças e os setores.
"""
from __future__ import annotations

import html as _h

import numpy as np

from core.coach import FOCUS_KEEP, FOCUS_LABEL, FOCUS_REPEAT, FOCUS_WORK
from core.distance import to_local_xy
from ui import theme as T
from ui.components import fmt_date

ROLE_COLOR = {FOCUS_WORK: T.RED, FOCUS_REPEAT: T.AMBER, FOCUS_KEEP: T.LIME_DATA}


def _lap(s: float) -> str:
    m, r = divmod(s, 60)
    return f"{int(m)}:{r:06.3f}"


def _n(v: float, d: int = 2) -> str:
    return f"{v:.{d}f}".replace(".", ",")


def _track_svg(profile, corners, roles, loss) -> str:
    if profile is None or "lat_ref" not in profile:
        return ""
    lat0, lon0 = float(profile["lat_ref"].mean()), float(profile["lon_ref"].mean())
    x, y = to_local_xy(profile["lat_ref"].to_numpy(), profile["lon_ref"].to_numpy(), lat0, lon0)
    dist = profile["dist_m"].to_numpy()
    W, H, pad = 520, 360, 34
    sx = (W - 2 * pad) / (np.ptp(x) or 1)
    sy = (H - 2 * pad) / (np.ptp(y) or 1)
    s = min(sx, sy)
    ox = (W - np.ptp(x) * s) / 2 - x.min() * s
    oy = (H - np.ptp(y) * s) / 2 - y.min() * s
    px, py = x * s + ox, H - (y * s + oy)

    def path(mask):
        pts = [f"{a:.1f},{b:.1f}" for a, b in zip(px[mask], py[mask])]
        return "M" + " L".join(pts) if pts else ""
    out = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto">',
           f'<path d="{path(np.ones(len(px), bool))}" fill="none" stroke="#3a404b" stroke-width="9" '
           f'stroke-linecap="round" stroke-linejoin="round"/>']
    cx, cy = px.mean(), py.mean()
    for c in corners:
        role = roles.get(c.number, FOCUS_KEEP)
        m = (dist >= c.start_m) & (dist <= c.end_m)
        out.append(f'<path d="{path(m)}" fill="none" stroke="{ROLE_COLOR[role]}" stroke-width="9" '
                   f'stroke-linecap="round" stroke-linejoin="round"/>')
    for c in corners:
        role = roles.get(c.number, FOCUS_KEEP)
        i = int(np.argmin(np.abs(dist - c.apex_m)))
        vx, vy = px[i] - cx, py[i] - cy
        nn = float(np.hypot(vx, vy)) or 1.0
        tx, ty = px[i] + vx / nn * 20, py[i] + vy / nn * 20
        txt = f"C{c.number}" + (f" +{_n(loss.get(c.number, 0))}" if role != FOCUS_KEEP else "")
        out.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="13" font-family="monospace" '
                   f'text-anchor="middle" fill="{ROLE_COLOR[role] if role != FOCUS_KEEP else "#8A93A2"}" '
                   f'font-weight="700" paint-order="stroke" stroke="{T.SURFACE}" stroke-width="5">{txt}</text>')
    out.append(f'<text x="{px[0]:.1f}" y="{py[0] - 12:.1f}" font-size="16" text-anchor="middle">🏁</text></svg>')
    return "".join(out)


def onepage_html(ctx, rep, coach) -> str:
    md = ctx.session.metadata
    summ = ctx.stats.summary()
    loss = summ.set_index("corner")["perda_media_s"].to_dict()
    e = _h.escape
    todo = "".join(
        f'<div class="todo"><div class="num">{i}</div><div><div class="t">{e(c.label)} '
        f'<span class="loss">+{_n(c.loss)} s/volta</span></div><div class="d"><b>{e(c.diagnosis)}.</b> '
        f'{e(c.advice[0])}</div></div></div>' for i, c in enumerate(rep.top[:3], 1))
    sec = coach.sectors
    srows = "".join(
        "<tr><td>V{}</td>{}<td>{}</td></tr>".format(
            int(r.lap),
            "".join(f'<td class="{"b" if abs(getattr(r, k) - coach.best_sectors[k]) < 1e-9 else ""}">'
                    f'{_n(getattr(r, k), 3)}</td>' for k in ("S1", "S2", "S3")),
            _lap(r.total)) for r in sec.itertuples())
    legend = "".join(f'<span><i style="background:{ROLE_COLOR[k]}"></i>{FOCUS_LABEL[k]}</span>'
                     for k in (FOCUS_WORK, FOCUS_REPEAT, FOCUS_KEEP))
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Volta Rápida · {e(md.session or '')}</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;background:{T.BG};color:#ECEFF3;font-family:'Segoe UI',Roboto,sans-serif}}
.pg{{max-width:900px;margin:0 auto;padding:22px}}
.hd{{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:2px solid {T.LIME};padding-bottom:10px;gap:10px;flex-wrap:wrap}}
.brand{{font-weight:800;font-style:italic;font-size:24px;color:{T.LIME};letter-spacing:.02em}}
.meta{{color:#8A93A2;font-size:13px;text-align:right}}
.tiles{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:16px 0}}
.tile{{background:{T.SURFACE};border:1px solid {T.BORDER};border-radius:10px;padding:10px 12px}}
.l{{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#8A93A2;font-weight:600}}
.v{{font-family:Consolas,monospace;font-size:24px;font-weight:700;margin-top:2px}}
.grid{{display:grid;grid-template-columns:1.1fr 1fr;gap:16px}}
h2{{font-style:italic;font-size:18px;margin:6px 0 8px;text-transform:uppercase;letter-spacing:.03em}}
.card{{background:{T.SURFACE};border:1px solid {T.BORDER};border-radius:10px;padding:12px}}
.todo{{display:flex;gap:10px;padding:8px 0;border-bottom:1px solid {T.BORDER}}} .todo:last-child{{border:0}}
.num{{font-family:Consolas,monospace;font-size:20px;color:#8A93A2;width:20px}}
.t{{font-weight:700;font-size:16px}} .loss{{color:{T.AMBER};font-family:Consolas,monospace;font-size:13px;margin-left:6px}}
.d{{font-size:13.5px;color:#C9CFD8;margin-top:2px;line-height:1.35}}
.lg{{display:flex;gap:14px;font-size:12px;color:#C9CFD8;margin-top:6px;flex-wrap:wrap}}
.lg i{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}}
table{{width:100%;border-collapse:collapse;font-family:Consolas,monospace;font-size:13px}}
th,td{{padding:4px 6px;text-align:right;border-bottom:1px solid {T.BORDER}}} th:first-child,td:first-child{{text-align:left}}
th{{color:#8A93A2;font-weight:600}} td.b{{color:{T.LIME};font-weight:700}}
.ft{{color:#5B6472;font-size:11px;margin-top:14px;text-align:center}}
@media (max-width:640px){{.tiles{{grid-template-columns:1fr 1fr}}.grid{{grid-template-columns:1fr}}.v{{font-size:20px}}}}
@media print{{body{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}.pg{{padding:8px}}}}
</style></head><body><div class="pg">
<div class="hd"><div><div class="brand">VOLTA RÁPIDA</div><div style="font-size:20px;font-weight:700">{e(md.session or 'Sessão')}</div></div>
<div class="meta">{e(md.racer or '')}<br>{e(fmt_date(md.date, md.time))}<br>{len(ctx.comparable)} voltas comparáveis de {len(ctx.laps)}</div></div>
<div class="tiles">
 <div class="tile"><div class="l">Melhor volta</div><div class="v" style="color:{T.LIME}">{_lap(coach.best_s)}</div></div>
 <div class="tile"><div class="l">Volta ideal</div><div class="v">{_lap(coach.ideal_s)}</div></div>
 <div class="tile"><div class="l">Meta</div><div class="v" style="color:{T.AMBER}">{_lap(coach.target_s)}</div></div>
 <div class="tile"><div class="l">Consistência</div><div class="v">{coach.consistency}/100</div></div>
</div>
<div class="grid">
 <div><h2>Mapa de foco</h2><div class="card">{_track_svg(ctx.best_profile, ctx.corners, coach.roles, loss)}
   <div class="lg">{legend}</div></div></div>
 <div><h2>As 3 mudanças</h2><div class="card">{todo}</div></div>
</div>
<h2 style="margin-top:16px">Setores volta a volta</h2>
<div class="card"><table><tr><th>Volta</th><th>S1</th><th>S2</th><th>S3</th><th>Tempo</th></tr>{srows}</table>
<div class="lg">Verde = melhor setor · volta teórica (melhores setores): {_lap(coach.theoretical_s)}</div></div>
<div class="ft">Gerado pelo Volta Rápida · análise automática dos dados da sessão</div>
</div></body></html>"""
