"""
Painel de comparação estilo Race Studio: canais empilhados com UM cursor que anda em todos
(mouse ou dedo), valores de cada volta no cursor, mapa com a posição de cada volta e zoom por curva.
"""
from pathlib import Path

import numpy as np
import streamlit.components.v1 as components

from core.distance import to_local_xy

_component = components.declare_component("telemetry_panel", path=str(Path(__file__).parent))


def _r(a, k):
    return [round(float(v), k) if np.isfinite(v) else None for v in np.asarray(a, float)]


def panel_data(ref_name: str, ref_color: str, comps: list, names: list, colors: list, corners, step: int = 1) -> dict:
    """comps: LapComparison com a MESMA volta de referência (mesmo grid de distância)."""
    d0 = comps[0].data.iloc[::step]
    gps = "lat_ref" in d0 and float(d0["lat_ref"].abs().sum()) > 0
    lat0 = float(d0["lat_ref"].mean()) if gps else 0
    lon0 = float(d0["lon_ref"].mean()) if gps else 0

    def lap(d, side, name, color, delta):
        out = {"name": name, "color": color, "speed": _r(d[f"speed_{side}"], 1), "delta": _r(delta, 3)}
        for key, col, k in (("rpm", "rpm", 0), ("glat", "g_lat", 2), ("glon", "g_lon", 2)):
            if f"{col}_{side}" in d and d[f"{col}_{side}"].notna().any():
                out[key] = _r(d[f"{col}_{side}"], k)
        if gps:
            x, y = to_local_xy(d[f"lat_{side}"].to_numpy(), d[f"lon_{side}"].to_numpy(), lat0, lon0)
            out["x"], out["y"] = _r(x, 1), _r(y, 1)
        return out

    laps = [lap(d0, "ref", ref_name, ref_color, np.zeros(len(d0)))]
    for comp, name, color in zip(comps, names, colors):
        d = comp.data.iloc[::step]
        laps.append(lap(d, "cmp", name, color, d["delta_s"]))
    # canais que nem todas as voltas têm saem de todas
    for key in ("rpm", "glat", "glon"):
        if not all(key in lp for lp in laps):
            for lp in laps:
                lp.pop(key, None)
    return {"dist": _r(d0["dist_m"], 1), "laps": laps,
            "corners": [{"t": f"C{c.number}", "a": float(c.start_m), "b": float(c.end_m), "apex": float(c.apex_m)}
                        for c in corners]}


def telemetry_panel(data: dict, key: str = "tpanel"):
    return _component(data=data, key=key, default=None)
