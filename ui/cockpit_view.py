"""
Cockpit: as DUAS VOLTAS INTEIRAS em vídeo, lado a lado, sincronizadas pelo ponto da pista.

Enquanto o vídeo roda, aparece o comentário da curva em que o kart está (quem ganhou ali, como e o que
fazer), os avisos de FREIA / ÁPICE / ACELERA de cada volta, o mapa com as duas posições e o delta ao vivo.
O vídeo é tocado no aparelho do piloto (arquivo escolhido no navegador) ou pelo servidor local de vídeo.
"""
from __future__ import annotations

import re

import numpy as np

from core.coach_text import gain_story
from ui.cockpit_player import cockpit_player
from ui.components import html

_TAG = re.compile(r"<[^>]+>")


def _plain(s: str) -> str:
    return _TAG.sub("", s)


def _r(x, k=2):
    return [round(float(v), k) for v in x]


def build_spec(comp, corners, ctab, ref_lap, cmp_lap, ref_label, cmp_label) -> dict:
    d = comp.data
    step = max(1, int(len(d) / 900))                  # ~900 pontos na volta: leve e suave
    s = d.iloc[::step]
    spec = {
        "ref": {"label": ref_label, "color": "#C8F31D", "t0": round(float(ref_lap.start_s), 3),
                "time": round(float(ref_lap.lap_time_s), 3)},
        "cmp": {"label": cmp_label, "color": "#22A6E0", "t0": round(float(cmp_lap.start_s), 3),
                "time": round(float(cmp_lap.lap_time_s), 3)},
        "d": _r(s["dist_m"], 1), "tr": _r(s["t_ref"], 3), "tc": _r(s["t_cmp"], 3),
        "vr": _r(s["speed_ref"], 1), "vc": _r(s["speed_cmp"], 1), "delta": _r(s["delta_s"], 3),
    }
    if "lat_ref" in s and float(s["lat_ref"].abs().sum()) > 0:
        lat, lon = s["lat_ref"].to_numpy(), s["lon_ref"].to_numpy()
        x = (lon - lon.mean()) * np.cos(np.radians(lat.mean())) * 111_320
        y = (lat - lat.mean()) * 111_320
        spec["x"], spec["y"] = _r(x, 1), _r(y, 1)

    rows = {r.curva: r for r in ctab.itertuples()}
    cs = []
    for c in corners:
        r = rows.get(c.label)
        if r is None:
            continue
        stry = gain_story(r.m_ref, r.m_cmp, r.entrada, r.saida, r.linha_m, ref_label, cmp_label)
        a = float(c.turn_in_m if c.turn_in_m is not None else c.start_m)
        b = float(c.turn_out_m if c.turn_out_m is not None else c.end_m)
        ev = stry["events"]
        cs.append({
            "label": c.label, "kind": c.kind if c.direction else "", "start": round(min(a, ev["ref"]["brake_m"],
                                                                                         ev["cmp"]["brake_m"]) - 5, 1),
            "apex": round(float(c.apex_m), 1), "end": round(b + 8, 1),
            "seg_a": round(a, 1), "seg_b": round(b, 1),
            "saldo": round(float(r.saldo), 3), "fast": stry["fast"], "slow": stry["slow"],
            "title": stry["title"] if abs(r.saldo) >= 0.03 else "Passagem praticamente igual",
            "reasons": [_plain(x) for x in stry["reasons"]], "tips": [_plain(x) for x in stry["tips"]],
            "callouts": stry["callouts"],
            "ev": {k: {e: round(float(v), 1) for e, v in ev[k].items()} for k in ("ref", "cmp")},
        })
    spec["corners"] = cs
    return spec


def cockpit(ctx, comp, corners, ctab, ref_lap, cmp_lap, ref_label, cmp_label, key="cockpit"):
    src = ctx.extras.get("clip")
    if not src:
        html('<div class="vr-sub">O cockpit precisa do vídeo da sessão.</div>')
        return
    spec = build_spec(comp, corners, ctab, ref_lap, cmp_lap, ref_label, cmp_label)
    if src["mode"] == "browser":
        spec["files"], spec["starts"] = list(src["names"]), [float(x) for x in src["starts"]]
    else:
        vid = ctx.extras.get("video")
        if not vid:
            html('<div class="vr-sub">O cockpit precisa do vídeo da sessão.</div>')
            return
        spec["server"] = {"port": vid["port"], "sources": vid["sources"]}
    cockpit_player(spec, key=f"{key}_{ref_lap.number}_{cmp_lap.number}")
