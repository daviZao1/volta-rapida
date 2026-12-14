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
from dataclasses import asdict, dataclass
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
    """Detecta as curvas numa volta (normalmente a melhor) e guarda a posição GPS dos ápices."""
    dist, speed = profile["dist_m"].to_numpy(), profile["speed_ref"].to_numpy()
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

    apexes, names, last = [], [], -1
    for tc in sorted(track, key=lambda c: c.number):
        ax, ay = to_local_xy(np.array([tc.apex_lat]), np.array([tc.apex_lon]), lat0, lon0)
        d2 = (x - ax[0]) ** 2 + (y - ay[0]) ** 2
        d2[: last + 1] = np.inf  # curvas em ordem: a próxima vem depois da anterior
        i = int(np.argmin(d2))
        # refina para o vale de velocidade mais próximo (±15 m)
        lo, hi = max(i - 15, last + 1), min(i + 16, len(speed))
        i = lo + int(np.argmin(speed[lo:hi]))
        apexes.append(i)
        names.append(tc.name)
        last = i
    corners = corners_from_apexes(dist, speed, apexes, names)
    for c, tc in zip(corners, sorted(track, key=lambda c: c.number)):
        c.number = tc.number
    return corners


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
