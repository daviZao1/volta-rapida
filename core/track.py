"""
Etapa 5 — Curvas fixas da pista.

As curvas são detectadas UMA vez (na melhor volta) e gravadas por pista em
data/tracks/<pista>.json, com a posição GPS de cada ápice e o nome dado pelo piloto.
Assim a "C5" é sempre a mesma curva: em qualquer comparação, em qualquer volta
e nas próximas sessões na mesma pista.

Para usar as curvas numa volta qualquer, cada ápice gravado é "projetado" sobre
o traçado dessa volta (ponto mais próximo pelo GPS) e os trechos são remontados.
Sem GPS no arquivo, as curvas são detectadas pela velocidade a cada vez (numeração
pode variar).
"""
from __future__ import annotations

import json
import re
from dataclasses import replace, asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from core.distance import to_local_xy
from core.sections import Corner, corners_from_apexes, find_apex_indices

TRACKS_DIR = Path(__file__).resolve().parent.parent / "data" / "tracks"


@dataclass
class TrackCorner:
    number: int
    apex_lat: float
    apex_lon: float
    name: str = ""
    method: str = "speed"     # "geo" = detectada pelo traçado (curva a curva); "speed" = pelo vale de velocidade
    direction: str = ""
    angle_deg: float = 0.0


def track_key(session) -> str:
    """Identificador da pista: nome da sessão do MyChron (ex.: 'GuapimirimK2') ou o da pista reconhecida no vídeo."""
    raw = session.metadata.raw.get("track_key", [None])[0] or session.metadata.session or Path(session.source_file).stem
    return re.sub(r"[^\w\-]+", "_", raw).strip("_") or "pista"


def track_path(key: str) -> Path:
    return TRACKS_DIR / f"{key}.json"


def load_track(key: str) -> list[TrackCorner] | None:
    p = track_path(key)
    if not p.exists():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    return [TrackCorner(**c) for c in data.get("corners", [])]


def load_track_meta(key: str) -> dict:
    """Arquivo da pista inteiro (curvas, linha de chegada, centro)."""
    p = track_path(key)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_track(key: str, corners: list[TrackCorner], finish: dict | None = None) -> Path:
    """Grava as curvas (e mantém a linha de chegada e o centro já salvos, se houver)."""
    p = track_path(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    meta = load_track_meta(key)
    meta.update({"track": key, "corners": [asdict(c) for c in corners]})
    if finish:
        meta["finish"] = finish
    if corners:
        meta["center"] = [float(np.mean([c.apex_lat for c in corners])), float(np.mean([c.apex_lon for c in corners]))]
    p.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def save_finish(key: str, finish: dict) -> None:
    """Grava a linha de chegada {lat, lon, heading} da pista (vinda dos marcadores do MyChron)."""
    meta = load_track_meta(key)
    meta.setdefault("track", key)
    meta.setdefault("corners", [])
    meta["finish"] = finish
    p = track_path(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def find_track_near(lat: float, lon: float, max_m: float = 600.0) -> str | None:
    """Pista salva cujo centro está a menos de max_m metros (para reconhecer a pista num vídeo GoPro)."""
    best, best_d = None, max_m
    if not TRACKS_DIR.exists():
        return None
    for p in TRACKS_DIR.glob("*.json"):
        meta = json.loads(p.read_text(encoding="utf-8"))
        c = meta.get("center") or (meta.get("finish") and [meta["finish"]["lat"], meta["finish"]["lon"]])
        if not c:
            continue
        x, y = to_local_xy(np.array([lat]), np.array([lon]), c[0], c[1])
        d = float(np.hypot(x[0], y[0]))
        if d < best_d:
            best, best_d = meta.get("track", p.stem), d
    return best


def has_gps(profile: pd.DataFrame) -> bool:
    return "lat_ref" in profile and "lon_ref" in profile and bool((profile["lat_ref"] != 0).any())


def detect_track_corners(profile: pd.DataFrame) -> list[TrackCorner]:
    """
    Detecta as curvas numa volta (normalmente a melhor) e guarda a posição GPS dos ápices.
    Com GPS: pelo TRAÇADO (cada mudança de direção é uma curva, ver core/geometry.py).
    """
    dist, speed = profile["dist_m"].to_numpy(), profile["speed_ref"].to_numpy()
    if has_gps(profile):
        from core import geometry
        lat0, lon0 = float(profile["lat_ref"].mean()), float(profile["lon_ref"].mean())
        x, y = to_local_xy(profile["lat_ref"].to_numpy(), profile["lon_ref"].to_numpy(), lat0, lon0)
        geo, _ = geometry.detect(dist, x, y)
        if geo:
            return [TrackCorner(k + 1, float(profile["lat_ref"].iloc[g.apex_i]), float(profile["lon_ref"].iloc[g.apex_i]),
                                method="geo", direction=g.direction, angle_deg=round(g.angle_deg, 1))
                    for k, g in enumerate(geo)]
    apexes = find_apex_indices(dist, speed)
    return [TrackCorner(k + 1, float(profile["lat_ref"].iloc[i]), float(profile["lon_ref"].iloc[i]))
            for k, i in enumerate(apexes)]


def place_corners(track: list[TrackCorner], profile: pd.DataFrame) -> list[Corner]:
    """
    Projeta as curvas gravadas sobre uma volta (profile = régua de 1 m com lat_ref/lon_ref/speed_ref).
    Para cada ápice gravado, acha o ponto da volta mais próximo e ajusta para o vale de velocidade
    mais próximo (até 15 m), porque cada volta faz o ápice num lugar um pouco diferente.
    """
    dist = profile["dist_m"].to_numpy()
    speed = profile["speed_ref"].to_numpy()
    lat0, lon0 = float(profile["lat_ref"].mean()), float(profile["lon_ref"].mean())
    x, y = to_local_xy(profile["lat_ref"].to_numpy(), profile["lon_ref"].to_numpy(), lat0, lon0)

    geo = bool(track) and all(getattr(t, "method", "speed") == "geo" for t in track)
    if geo:
        from core import geometry
        kap = geometry.curvature(dist, x, y)
    # ordem das curvas a partir da linha de chegada DESTA sessão (a linha pode ter mudado, ex.: ajuste
    # ao cronômetro oficial): a 1ª curva depois da linha vira C1
    def _near(tc):
        ax, ay = to_local_xy(np.array([tc.apex_lat]), np.array([tc.apex_lon]), lat0, lon0)
        return int(np.argmin((x - ax[0]) ** 2 + (y - ay[0]) ** 2))
    ordered = sorted(track, key=_near)
    track = [replace(tc, number=k + 1) for k, tc in enumerate(ordered)]
    apexes, names, last = [], [], -1
    for tc in sorted(track, key=lambda c: c.number):
        ax, ay = to_local_xy(np.array([tc.apex_lat]), np.array([tc.apex_lon]), lat0, lon0)
        d2 = (x - ax[0]) ** 2 + (y - ay[0]) ** 2
        d2[: last + 1] = np.inf  # curvas em ordem: a próxima vem depois da anterior
        i = int(np.argmin(d2))
        if geo:   # refina para o ponto de maior curvatura no sentido da curva (±10 m)
            lo, hi = max(i - 10, last + 1), min(i + 11, len(kap))
            if hi <= lo:
                lo, hi = i, i + 1
            sgn = 1.0 if tc.direction == "esquerda" else -1.0
            i = lo + int(np.argmax(sgn * kap[lo:hi]))
            apexes.append(i)
            names.append(tc.name)
            last = i
            continue
        # refina para o vale de velocidade mais próximo (±15 m)
        lo, hi = max(i - 15, last + 1), min(i + 16, len(speed))
        if hi <= lo:
            lo, hi = i, i + 1
        i = lo + int(np.argmin(speed[lo:hi]))
        apexes.append(i)
        names.append(tc.name)
        last = i
    if geo:
        corners = _geo_corners(dist, kap, speed, apexes, names, sorted(track, key=lambda c: c.number))
    else:
        corners = corners_from_apexes(dist, speed, apexes, names)
    for c, tc in zip(corners, sorted(track, key=lambda c: c.number)):
        c.number = tc.number
    return corners


def _geo_corners(dist, kap, speed, apexes, names, track) -> list[Corner]:
    """
    Trechos contínuos (para somar a volta ideal). A fronteira entre duas curvas fica no pico de
    velocidade entre a saída de uma e a entrada da outra: a SAÍDA de uma curva vai até o fim da
    aceleração e a ENTRADA da próxima começa na frenagem (como um coach divide a volta).
    """
    from core import geometry
    lim = geometry.K_MIN * 0.6
    tin, tout = [], []
    for k, m in enumerate(apexes):
        lo = apexes[k - 1] + 1 if k > 0 else 0
        hi = apexes[k + 1] - 1 if k + 1 < len(apexes) else len(dist) - 1
        sgn = np.sign(kap[m]) or 1.0
        ti = m
        while ti - 1 > lo and sgn * kap[ti - 1] > lim:
            ti -= 1
        to = m
        while to + 1 < hi and sgn * kap[to + 1] > lim:
            to += 1
        tin.append(ti)
        tout.append(to)
    v = np.convolve(np.pad(speed, 2, mode="edge"), np.ones(5) / 5, mode="valid")
    cuts = []
    for k in range(len(apexes) - 1):
        a, b = tout[k], tin[k + 1]
        if b <= a:
            a, b = apexes[k], apexes[k + 1]
        cuts.append(a + int(np.argmax(v[a:b + 1])))
    starts = [0] + cuts
    ends = cuts + [len(dist) - 1]
    out = []
    for k, (a, m, b) in enumerate(zip(starts, apexes, ends)):
        ti, to = max(tin[k], a), min(tout[k], b)
        tc = track[k]
        out.append(Corner(k + 1, float(dist[a]), float(dist[m]), float(dist[b]), names[k],
                          direction=tc.direction, angle_deg=tc.angle_deg,
                          turn_in_m=float(dist[ti]), turn_out_m=float(dist[to])))
    return out


def corners_for_profile(session, profile: pd.DataFrame, best_profile: pd.DataFrame | None = None,
                        save: bool = True) -> list[Corner]:
    """
    Curvas da pista posicionadas numa volta.
      - se a pista já tem curvas gravadas -> usa elas;
      - senão detecta na melhor volta (best_profile) e grava;
      - sem GPS -> detecta pela velocidade da própria volta (sem gravar).
    """
    if not has_gps(profile):
        from core.sections import detect_corners
        return detect_corners(profile["dist_m"].to_numpy(), profile["speed_ref"].to_numpy())
    key = track_key(session)
    track = load_track(key)
    if not track:
        track = detect_track_corners(best_profile if best_profile is not None else profile)
        if save:
            save_track(key, track)
    return place_corners(track, profile)
