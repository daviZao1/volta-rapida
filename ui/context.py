"""
Tudo que as páginas precisam, calculado uma vez por arquivo/anotação/pista.
As páginas só leem daqui (nenhum cálculo pesado na interface).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import streamlit as st

from config import settings as cfg

from core.braking import BrakingStats, compute_braking
from core.compare import lap_profile
from core.corner_stats import CornerStats, compute_corner_stats
from core.distance import to_local_xy
from core.laps import best_lap, build_laps
from core.models import Lap, Session
from core.notes import LapNote, apply_notes, load_notes, notes_path
from core.laps import finish_line_at
from core.track import corners_for_profile, has_gps, load_track_meta, save_finish, track_key, track_path


@dataclass
class Ctx:
    session: Session
    name: str
    laps: list[Lap]
    notes: dict[int, LapNote]
    best: Lap | None
    comparable: list[Lap]
    best_profile: pd.DataFrame | None
    gps: bool
    corners: list
    stats: CornerStats | None
    braking: BrakingStats | None
    extras: dict = field(default_factory=dict)

    @property
    def ready(self) -> bool:
        return self.stats is not None

    @property
    def median_s(self) -> float:
        return float(np.median([l.lap_time_s for l in self.comparable])) if self.comparable else float("nan")


def _sig(session: Session, name: str) -> str:
    """Assinatura: muda quando o arquivo, as anotações ou as curvas salvas mudam."""
    parts = [name, str(len(session.data)), str(session.data["time_s"].iloc[-1])]
    for p in (notes_path(name), track_path(track_key(session))):
        parts.append(p.read_text(encoding="utf-8") if p.exists() else "")
    return hashlib.md5("|".join(parts).encode()).hexdigest()


def line_spread(stats: CornerStats) -> dict[int, float]:
    """Desvio médio de traçado (m) de cada volta em relação à melhor, pelo GPS."""
    out = {}
    for nlap, comp in stats.comparisons.items():
        d = comp.data
        if "lat_cmp" not in d or nlap == stats.best.number:
            continue
        lat0, lon0 = float(d["lat_ref"].mean()), float(d["lon_ref"].mean())
        xr, yr = to_local_xy(d["lat_ref"], d["lon_ref"], lat0, lon0)
        xc, yc = to_local_xy(d["lat_cmp"], d["lon_cmp"], lat0, lon0)
        out[nlap] = float(np.median(np.hypot(np.asarray(xr) - np.asarray(xc), np.asarray(yr) - np.asarray(yc))))
    return out


def remember_finish_line(session: Session) -> None:
    """
    Sessão do MyChron com GPS: grava a posição da linha de chegada (1º marcador) na pista.
    Vídeos GoPro na mesma pista passam a usar essa linha, e os tempos batem com o MyChron.
    """
    md = session.metadata
    if md.raw.get("Source", [""])[0] == "GoPro" or not md.beacon_markers_s or "lat" not in session.data:
        return
    key = track_key(session)
    if load_track_meta(key).get("finish"):
        return
    try:
        save_finish(key, finish_line_at(session.data, md.beacon_markers_s[0]))
    except Exception:
        pass


def select_top_laps(laps, n: int) -> None:
    """
    Vídeo (GoPro): analisa as N voltas mais rápidas, mesmo que não estejam todas a 1 s da melhor.
    Ficam de fora só saída/entrada de box, voltas incompletas e voltas com distância estranha.
    """
    ok = [l for l in laps if l.status in ("valida", "anormal", "lenta")]
    top = {l.number for l in sorted(ok, key=lambda l: l.lap_time_s)[:n]}
    for l in laps:
        l.include = l.number in top


def renumber_official(session, laps):
    """Com os tempos do cronômetro oficial, as voltas recebem a MESMA numeração do LapTime."""
    import json
    raw = session.metadata.raw.get("OfficialLaps")
    if not raw:
        return
    off = {int(k): float(v) for k, v in json.loads(raw[0]).items()}
    best = None
    for shift in range(-len(laps) - 5, max(off) + 5):
        e = [abs(l.lap_time_s - off[l.number + shift]) for l in laps if (l.number + shift) in off]
        if len(e) >= 3 and (best is None or np.mean(e) < best[0]):
            best = (float(np.mean(e)), shift)
    if best:
        for l in laps:
            l.number += best[1]
            l.official_s = off.get(l.number)


def build_ctx(session: Session, name: str) -> Ctx:
    key = _sig(session, name)
    cache = st.session_state.setdefault("_ctx_cache", {})
    if key in cache:
        return cache[key]

    laps = build_laps(session)
    renumber_official(session, laps)
    remember_finish_line(session)
    notes = load_notes(name)
    apply_notes(laps, notes)
    if session.metadata.raw.get("Source", [""])[0] == "GoPro":
        select_top_laps(laps, cfg.TOP_LAPS_VIDEO)
    best = best_lap(laps)
    comparable = [l for l in laps if l.include]
    bp = lap_profile(session, best) if best else None
    gps = bp is not None and has_gps(bp)
    corners = corners_for_profile(session, bp, bp) if best else []
    stats = compute_corner_stats(session, laps, best, corners) if best and len(comparable) >= 2 else None
    braking = compute_braking(session, laps, best, corners, stats.comparisons, bp) if stats else None
    ctx = Ctx(session, name, laps, notes, best, comparable, bp, gps, corners, stats, braking)
    if stats and gps:
        ctx.extras["line_spread"] = line_spread(stats)
    cache.clear()
    cache[key] = ctx
    return ctx
