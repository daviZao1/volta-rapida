"""
Replay sobreposto: as duas voltas andando juntas no mapa, no tempo real de cada uma.
Barra de play, velocidade de reprodução e leituras ao vivo (velocidade, RPM, diferença).
HTML + canvas puro (leve, funciona no celular, sem internet).
"""
from __future__ import annotations

import json

import numpy as np

from core.distance import to_local_xy
from ui import theme as T

_TEMPLATE = r"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box} body{margin:0;background:__BG__;color:#ECEFF3;font-family:'Barlow','Segoe UI',sans-serif}
.wrap{display:flex;gap:14px;flex-wrap:wrap}
.cv{flex:1 1 420px;min-width:0;background:#12151A;border:1px solid #252A33;border-radius:12px;position:relative}
canvas{width:100%;height:100%;display:block}
.side{flex:0 1 260px;display:flex;flex-direction:column;gap:10px;min-width:220px}
.card{background:#12151A;border:1px solid #252A33;border-radius:12px;padding:10px 12px}
.lbl{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:#8A93A2;font-weight:600}
.big{font-family:'JetBrains Mono',Consolas,monospace;font-size:26px;font-weight:700}
.row{display:flex;justify-content:space-between;align-items:baseline;font-family:'JetBrains Mono',Consolas,monospace;font-size:15px;margin-top:4px}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
.ctl{display:flex;gap:8px;align-items:center;margin-top:10px}
button{background:__LIME__;color:#0B0D10;border:0;border-radius:10px;font-weight:700;font-size:15px;padding:10px 16px;min-height:44px;cursor:pointer}
button.sec{background:#181C23;color:#ECEFF3;border:1px solid #252A33}
input[type=range]{flex:1;accent-color:__LIME__;height:32px}
@media (max-width:700px){.side{flex:1 1 100%;display:grid;grid-template-columns:1fr 1fr;gap:8px;min-width:0}.card{padding:8px 10px}.big{font-size:20px}.row{font-size:13px}}
</style></head><body>
<div class="wrap">
  <div class="cv" id="cvbox"><canvas id="cv"></canvas></div>
  <div class="side">
    <div class="card"><div class="lbl">Diferença agora</div><div class="big" id="gap">0,000 s</div>
      <div style="font-size:12.5px;color:#8A93A2" id="gaptxt">—</div></div>
    <div class="card"><div class="lbl"><span class="dot" style="background:__REFC__"></span>__REFL__</div>
      <div class="row"><span id="vr">—</span><span id="rr" style="color:#8A93A2"></span></div></div>
    <div class="card"><div class="lbl"><span class="dot" style="background:__CMPC__"></span>__CMPL__</div>
      <div class="row"><span id="vc">—</span><span id="rc" style="color:#8A93A2"></span></div></div>
    <div class="card"><div class="lbl">Tempo</div><div class="row"><span id="tt">0,0 s</span><span id="cur" style="color:#8A93A2"></span></div></div>
  </div>
</div>
<div class="ctl">
  <button id="play">▶ Play</button>
  <button class="sec" id="spd">1×</button>
  <input type="range" id="sl" min="0" max="1000" value="0">
</div>
<script>
const D = __DATA__;
const cv = document.getElementById('cv'), box = document.getElementById('cvbox'), ctx = cv.getContext('2d');
let W = 0, H = 0, scale = 1, ox = 0, oy = 0;
const xs = D.xr.concat(D.xc), ys = D.yr.concat(D.yc);
const minx = Math.min(...xs), maxx = Math.max(...xs), miny = Math.min(...ys), maxy = Math.max(...ys);
function size(){
  const w = box.clientWidth; const h = Math.max(260, Math.min(w * 0.72, 460));
  box.style.height = h + 'px';
  const r = window.devicePixelRatio || 1; cv.width = w * r; cv.height = h * r; ctx.setTransform(r,0,0,r,0,0);
  W = w; H = h; const pad = 22;
  scale = Math.min((W - 2*pad) / (maxx - minx || 1), (H - 2*pad) / (maxy - miny || 1));
  ox = (W - (maxx - minx) * scale) / 2; oy = (H - (maxy - miny) * scale) / 2; draw();
}
const P = (x, y) => [ox + (x - minx) * scale, H - (oy + (y - miny) * scale)];
function interp(arr, xp, x){ // arr: valores, xp: crescente
  if (x <= xp[0]) return arr[0]; const n = xp.length; if (x >= xp[n-1]) return arr[n-1];
  let lo = 0, hi = n - 1; while (hi - lo > 1){ const m = (lo + hi) >> 1; if (xp[m] <= x) lo = m; else hi = m; }
  const f = (x - xp[lo]) / (xp[hi] - xp[lo]); return arr[lo] + f * (arr[hi] - arr[lo]);
}
const fmt = (v, d) => v.toFixed(d).replace('.', ',');
let t = 0, playing = false, speed = 1, last = null;
const T = Math.max(D.tr[D.tr.length-1], D.tc[D.tc.length-1]);
function draw(){
  ctx.clearRect(0, 0, W, H);
  // traçado: cor = diferença (vermelho perdendo, verde ganhando)
  ctx.lineWidth = 7; ctx.lineCap = 'round';
  const K = 8, N = D.xr.length;   // tendência da diferença em ~30 m (sem "pisca-pisca")
  for (let i = 1; i < N; i++){
    const a0 = Math.max(0, i - K), b0 = Math.min(N - 1, i + K);
    const g = (D.dd[b0] - D.dd[a0]) / (b0 - a0);
    ctx.strokeStyle = g > 0.0003 ? 'rgba(239,78,63,.85)' : (g < -0.0003 ? 'rgba(163,204,28,.85)' : '#4a515e');
    const a = P(D.xr[i-1], D.yr[i-1]), b = P(D.xr[i], D.yr[i]);
    ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
  }
  const s0 = P(D.xr[0], D.yr[0]); ctx.font = '16px sans-serif'; ctx.fillText('🏁', s0[0] - 8, s0[1] - 8);
  // corner labels
  ctx.fillStyle = '#8A93A2'; ctx.font = '11px JetBrains Mono, monospace';
  D.corners.forEach(c => { const p = P(c.x, c.y); ctx.fillText(c.t, p[0] + 8, p[1] - 8); });
  // posições
  const dr = interp(D.dist, D.tr, t), dc = interp(D.dist, D.tc, t);
  const pr = P(interp(D.xr, D.dist, dr), interp(D.yr, D.dist, dr));
  const pc = P(interp(D.xc, D.dist, dc), interp(D.yc, D.dist, dc));
  [[pr, D.refc, 10], [pc, D.cmpc, 7]].forEach(([p, c, rad]) => { ctx.beginPath(); ctx.arc(p[0], p[1], rad, 0, 7);
    ctx.fillStyle = c; ctx.fill(); ctx.lineWidth = 2.5; ctx.strokeStyle = '#0B0D10'; ctx.stroke(); });
  // leituras
  const gap = interp(D.dd, D.dist, Math.min(dr, dc));
  const ge = document.getElementById('gap');
  ge.textContent = (gap > 0 ? '+' : '') + fmt(gap, 3) + ' s';
  ge.style.color = gap > 0.005 ? '#EF4E3F' : (gap < -0.005 ? '#C8F31D' : '#ECEFF3');
  document.getElementById('gaptxt').textContent = gap > 0.005 ? D.cmpl + ' atrás' : (gap < -0.005 ? D.cmpl + ' na frente' : 'empatados');
  document.getElementById('vr').textContent = fmt(interp(D.vr, D.tr, t), 0) + ' km/h';
  document.getElementById('vc').textContent = fmt(interp(D.vc, D.tc, t), 0) + ' km/h';
  if (D.rr) { document.getElementById('rr').textContent = Math.round(interp(D.rr, D.tr, t)) + ' rpm';
              document.getElementById('rc').textContent = Math.round(interp(D.rc, D.tc, t)) + ' rpm'; }
  document.getElementById('tt').textContent = fmt(t, 1) + ' s';
  let cur = ''; D.corners.forEach(c => { if (dr >= c.a && dr <= c.b) cur = c.t; });
  document.getElementById('cur').textContent = cur;
  document.getElementById('sl').value = Math.round(t / T * 1000);
}
function tick(ts){
  if (!playing) { last = null; return; }
  if (last !== null) t += (ts - last) / 1000 * speed;
  last = ts;
  if (t >= T) { t = T; playing = false; document.getElementById('play').textContent = '↺ De novo'; }
  draw(); if (playing) requestAnimationFrame(tick);
}
document.getElementById('play').onclick = () => {
  if (t >= T) t = 0;
  playing = !playing; document.getElementById('play').textContent = playing ? '❚❚ Pausar' : '▶ Play';
  if (playing) requestAnimationFrame(tick);
};
const speeds = [1, 2, 4, 0.5]; let si = 0;
document.getElementById('spd').onclick = (e) => { si = (si + 1) % speeds.length; speed = speeds[si];
  e.target.textContent = (speed === 0.5 ? '½' : speed) + '×'; };
document.getElementById('sl').oninput = (e) => { t = e.target.value / 1000 * T; draw(); };
new ResizeObserver(size).observe(box); size();
</script></body></html>"""


def replay_html(d, corners, ref_label: str, cmp_label: str, step_m: float = 2.0) -> tuple[str, int]:
    """d = LapComparison.data (precisa de lat/lon das duas voltas)."""
    d = d.iloc[:: max(int(step_m), 1)].copy() if len(d) > 2 else d
    lat0, lon0 = float(d["lat_ref"].mean()), float(d["lon_ref"].mean())
    xr, yr = to_local_xy(d["lat_ref"].to_numpy(), d["lon_ref"].to_numpy(), lat0, lon0)
    xc, yc = to_local_xy(d["lat_cmp"].to_numpy(), d["lon_cmp"].to_numpy(), lat0, lon0)
    dist = d["dist_m"].to_numpy()
    cs = []
    for c in corners:
        i = int(np.argmin(np.abs(dist - c.apex_m)))
        cs.append({"t": f"C{c.number}", "x": round(float(xr[i]), 1), "y": round(float(yr[i]), 1),
                   "a": float(c.start_m), "b": float(c.end_m)})

    def r(a, k=2):
        return [round(float(v), k) for v in a]
    data = {"dist": r(dist, 1), "tr": r(d["t_ref"], 3), "tc": r(d["t_cmp"], 3), "dd": r(d["delta_s"], 4),
            "xr": r(xr, 1), "yr": r(yr, 1), "xc": r(xc, 1), "yc": r(yc, 1),
            "vr": r(d["speed_ref"], 1), "vc": r(d["speed_cmp"], 1),
            "rr": r(d["rpm_ref"], 0) if "rpm_ref" in d else None, "rc": r(d["rpm_cmp"], 0) if "rpm_cmp" in d else None,
            "corners": cs, "refc": T.LIME, "cmpc": T.CYAN, "refl": ref_label, "cmpl": cmp_label}
    html = (_TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False))
            .replace("__BG__", T.BG).replace("__LIME__", T.LIME)
            .replace("__REFC__", T.LIME).replace("__CMPC__", T.CYAN)
            .replace("__REFL__", ref_label).replace("__CMPL__", cmp_label))
    return html, 540
