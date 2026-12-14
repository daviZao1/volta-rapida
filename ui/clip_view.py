"""
"Ver a curva lado a lado": as duas voltas na MESMA curva, em vídeo, repetindo (3–6 s).
- vídeo no servidor (vídeo com velocímetro na tela, ou GoPro aberta do computador): gera um MP4 pronto;
- GoPro lida no navegador (o vídeo não sai do aparelho): toca os dois trechos direto do arquivo do
  piloto, sincronizados, com velocidade e FREIO/ÁPICE por cima.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import streamlit as st

from core import clips
from ui.clip_player import clip_player
from ui.components import html


def _locate(chapters, t):
    """(arquivo, tempo dentro do arquivo) de um tempo da sessão."""
    f, t0 = chapters[0]
    for p, s in chapters:
        if t >= s:
            f, t0 = p, s
    return f, t - t0


def _spec(comp, corner, ref_lap, cmp_lap, ref_label, cmp_label, story=None):
    ev = (story or {}).get("events")
    first_brake = min(ev["ref"]["brake_m"], ev["cmp"]["brake_m"]) if ev else None
    a, b, (r0, r1), (c0, c1) = clips.window(comp, corner, start_m=first_brake)
    d = comp.data
    m = (d["dist_m"] >= a) & (d["dist_m"] <= b)
    dd = d[m].iloc[::2]

    def side(lab, color, lap, tcol, vcol, t0, t1):
        return {"label": lab, "color": color, "t0": round(lap.start_s + t0, 3), "dur": round(t1 - t0, 3),
                "t": [round(float(x) - t0, 3) for x in dd[tcol]], "v": [round(float(x), 1) for x in dd[vcol]],
                "d": [round(float(x), 1) for x in dd["dist_m"]]}
    out = {"a": side(ref_label, "#C8F31D", ref_lap, "t_ref", "speed_ref", r0, r1),
           "b": side(cmp_label, "#22A6E0", cmp_lap, "t_cmp", "speed_cmp", c0, c1),
           "apex": float(corner.apex_m), "title": corner.label + (f" · {corner.kind}" if corner.kind else "")}
    if ev:
        for k, who in (("a", "ref"), ("b", "cmp")):
            e = ev[who]
            out[k]["events"] = [{"d": round(float(e["brake_m"]), 1), "kind": "brake", "txt": "FREIA"},
                                {"d": round(float(e["apex_m"]), 1), "kind": "apex", "txt": "ÁPICE"},
                                {"d": round(float(e["accel_m"]), 1), "kind": "gas", "txt": "ACELERA"}]
        out["callouts"] = story.get("callouts", [])
        out["range"] = [round(float(a), 1), round(float(b), 1)]
    return out


def corner_clip(ctx, comp, corner, ref_lap, cmp_lap, ref_label, cmp_label, key: str, story=None):
    src = ctx.extras.get("clip")
    if not src:
        return
    if src["mode"] == "server":
        if not clips.available():
            return
        ck = (key, corner.number, ref_lap.number, cmp_lap.number, ref_label, cmp_label)
        cache = st.session_state.setdefault("_clips", {})
        if ck not in cache:
            if not st.button(f"🎬 Ver {corner.label} lado a lado em vídeo", key=f"clipbtn_{key}_{corner.number}",
                             width="stretch"):
                return
            with st.spinner("Montando o vídeo da curva…"):
                try:
                    fa, ta = _locate(src["chapters"], ref_lap.start_s)
                    fb, tb = _locate(src["chapters"], cmp_lap.start_s)
                    p = clips.side_by_side(fa, fb, comp, corner, ref_label, cmp_label, ta, tb)
                    cache[ck] = Path(p).read_bytes()
                    Path(p).unlink(missing_ok=True)
                except Exception as e:  # vídeo fora do trecho, arquivo removido…
                    st.warning(f"Não deu para montar o vídeo dessa curva ({e}).")
                    return
        st.video(cache[ck], autoplay=True, loop=True, muted=True)
        html('<div class="vr-sub">As duas voltas saem do mesmo ponto da pista, cada uma no seu tempo real. '
             'Veja onde cada uma freia, por onde passa no ápice e quem sai mais rápido.</div>')
    else:
        spec = _spec(comp, corner, ref_lap, cmp_lap, ref_label, cmp_label, story)
        spec["files"], spec["starts"] = src["names"], src["starts"]
        clip_player(spec, key=f"clipp_{key}_{corner.number}")
