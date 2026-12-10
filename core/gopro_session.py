"""
Transforma a telemetria da GoPro numa Session do app (o mesmo formato do MyChron),
para que todas as telas funcionem igual.

Diferenças em relação ao MyChron e como tratamos:
  - Sem marcadores de volta  -> linha de chegada virtual pelo GPS:
        1) a linha salva da pista (vinda de uma sessão MyChron na mesma pista), ou
        2) automática: ponto de maior velocidade (reta principal).
  - GPS a 18 Hz (HERO5–10) ou 10 Hz (HERO11/13), mais ruidoso -> filtro de qualidade
    (fix 3D, DOP), remoção de saltos e reamostragem para 20 Hz.
  - Sem RPM e sem temperaturas.
  - Acelerômetro/giroscópio no eixo da câmera (montagem desconhecida):
        G longitudinal = variação da velocidade do GPS (não depende da montagem);
        G lateral      = velocidade × taxa de giro em torno do eixo vertical. O eixo vertical
                         é achado pela gravidade no acelerômetro, então funciona com a
                         câmera inclinada ou de lado.
  - O tempo da sessão = o tempo do vídeo (0 s = início da gravação) -> vídeo sincronizado.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from core.gopro import GoProTelemetry, read_gopro_chapters
from core.laps import auto_finish_line, crossings_from_gps
from core.models import Issue, Session, SessionMetadata
from core.track import find_track_near, load_track_meta

RATE_HZ = 20.0
MIN_FIX = 3            # só posições com fix 3D
MAX_DOP = 5.0          # diluição de precisão máxima aceita


def _smooth(y: np.ndarray, n: int) -> np.ndarray:
    if n <= 1:
        return y
    k = np.ones(n) / n
    return np.convolve(np.pad(y, n // 2, mode="edge"), k, mode="valid")[: len(y)]


def clean_gps(gps: pd.DataFrame) -> tuple[pd.DataFrame, list[Issue]]:
    issues = []
    n0 = len(gps)
    g = gps[(gps["lat"] != 0) & (gps["lon"] != 0)]
    if "fix" in g:
        g = g[g["fix"].fillna(3) >= MIN_FIX]
    if "dop" in g and g["dop"].notna().any() and (g["dop"] > 0).any():
        g = g[(g["dop"] <= MAX_DOP) | (g["dop"] == 0)]
    # pontos fora da trajetória: distância a uma mediana móvel (~0,5 s) maior que 8 m
    # (o ruído normal do GPS da câmera é de 1–2 m; salto de multipercurso passa de 10 m)
    g = g.sort_values("time_s").reset_index(drop=True)
    if len(g) > 20:
        lat0 = float(g["lat"].median())
        x = np.radians(g["lon"].to_numpy()) * 6_371_000 * np.cos(np.radians(lat0))
        y = np.radians(g["lat"].to_numpy()) * 6_371_000
        xm = pd.Series(x).rolling(9, center=True, min_periods=1).median().to_numpy()
        ym = pd.Series(y).rolling(9, center=True, min_periods=1).median().to_numpy()
        g = g[np.hypot(x - xm, y - ym) <= 8.0].reset_index(drop=True)
    kept = len(g) / n0 if n0 else 0
    if n0:
        lvl = "info" if kept > 0.9 else ("aviso" if kept > 0.5 else "erro")
        issues.append(Issue(lvl, f"GPS da câmera: {kept:.0%} das posições aproveitadas (fix 3D, DOP ≤ {MAX_DOP:g})."))
    return g, issues


def gps_quality(gps: pd.DataFrame) -> dict:
    """
    Nota 0–100 da qualidade do GPS da câmera, para o piloto saber quanto confiar na análise.
    Pesa: taxa (Hz), % de posições aproveitadas (fix 3D, DOP baixo, sem saltos) e precisão (DOP).
    """
    if gps is None or len(gps) < 10:
        return {"score": 0, "label": "sem GPS", "hz": 0.0, "kept": 0.0, "dop": None}
    dur = float(gps["time_s"].iloc[-1] - gps["time_s"].iloc[0]) or 1.0
    hz = len(gps) / dur
    kept_df, _ = clean_gps(gps)
    kept = len(kept_df) / len(gps)
    dops = gps["dop"][gps["dop"] > 0] if "dop" in gps else pd.Series(dtype=float)
    dop = float(dops.median()) if len(dops) else None
    s_rate = min(hz / 18.0, 1.0)
    s_dop = 1.0 if dop is None else float(np.clip((5.0 - dop) / 4.0, 0, 1))   # DOP 1 = ótimo, 5 = limite
    score = int(round(100 * (0.25 * s_rate + 0.45 * kept + 0.30 * s_dop)))
    label = "ótima" if score >= 85 else ("boa" if score >= 70 else ("regular" if score >= 50 else "ruim"))
    return {"score": score, "label": label, "hz": round(hz, 1), "kept": round(kept, 3),
            "dop": None if dop is None else round(dop, 2)}


def build_frame(tel: GoProTelemetry) -> tuple[pd.DataFrame, list[Issue]]:
    """Telemetria da câmera -> DataFrame padronizado a 20 Hz (time_s, speed_kmh, dist_m, lat, lon, g_lon, g_lat)."""
    gps, issues = clean_gps(tel.gps)
    if len(gps) < 50:
        issues.append(Issue("erro", "GPS insuficiente para análise: o vídeo tem GPS? (HERO12 não tem; ligue o GPS e "
                                    "espere o sinal antes de sair do box)."))
        return pd.DataFrame(), issues

    t = np.arange(gps["time_s"].iloc[0], gps["time_s"].iloc[-1], 1 / RATE_HZ)
    df = pd.DataFrame({"time_s": t})
    for col in ("lat", "lon"):
        # posição: média móvel de ~0,45 s tira o "serrilhado" do GPS da câmera (ruído de 1–2 m)
        df[col] = _smooth(np.interp(t, gps["time_s"], gps[col]), 9)
    # velocidade do GPS (Doppler) é bem melhor que derivar das posições; filtro leve contra ruído
    v = np.interp(t, gps["time_s"], gps["speed_kmh"])
    v = pd.Series(v).rolling(3, center=True, min_periods=1).median().to_numpy()
    df["speed_kmh"] = _smooth(v, 3)
    # distância: integra a velocidade
    df["dist_m"] = np.concatenate([[0], np.cumsum(df["speed_kmh"].to_numpy()[1:] / 3.6 / RATE_HZ)])
    # G longitudinal pela velocidade (positivo = acelerando)
    vs = _smooth(df["speed_kmh"].to_numpy() / 3.6, 5)
    df["g_lon"] = _smooth(np.gradient(vs, t) / 9.80665, 5)

    # G lateral pelo giroscópio projetado no eixo vertical (achado pela gravidade)
    if len(tel.accl) > 100 and len(tel.gyro) > 100:
        a = tel.accl[["x", "y", "z"]].to_numpy()
        gvec = a.mean(axis=0)
        gnorm = np.linalg.norm(gvec)
        if 7 < gnorm < 12:
            up = gvec / gnorm
            w = tel.gyro[["x", "y", "z"]].to_numpy() @ up                     # rad/s em torno da vertical
            w = _smooth(w, max(int(len(w) / max(tel.gyro["time_s"].iloc[-1], 1) * 0.25), 1))  # ~0,25 s
            yaw = np.interp(t, tel.gyro["time_s"], w)
            # sinal: compara com a mudança de rumo do GPS
            x, y = np.radians(df["lon"]) * np.cos(np.radians(df["lat"].mean())), np.radians(df["lat"])
            hdg = np.unwrap(np.arctan2(np.gradient(x), np.gradient(y)))
            dh = np.gradient(hdg, t)
            moving = df["speed_kmh"].to_numpy() > 15
            if moving.sum() > 50 and np.corrcoef(yaw[moving], dh[moving])[0, 1] < 0:
                yaw = -yaw
            df["g_lat"] = df["speed_kmh"].to_numpy() / 3.6 * yaw / 9.80665
            issues.append(Issue("info", "G lateral calculado pelo giroscópio da câmera (independe da posição de montagem)."))
        else:
            issues.append(Issue("aviso", "Acelerômetro sem gravidade clara: G lateral indisponível."))
    rate = len(tel.gps) / max(tel.gps["time_s"].iloc[-1] - tel.gps["time_s"].iloc[0], 1)
    issues.append(Issue("info", f"GPS {tel.gps_kind} a {rate:.0f} Hz, reamostrado para {RATE_HZ:.0f} Hz."))
    return df, issues


def load_gopro_session(paths: list[str | Path], track_name: str | None = None,
                       finish: dict | None = None) -> tuple[Session, list[tuple[str, float]]]:
    """
    Lê um ou mais capítulos de vídeo GoPro e monta a Session.
    track_name -> nome da pista (se None, tenta reconhecer uma pista salva pela posição).
    finish     -> linha de chegada a usar (se None: a salva da pista, senão automática).
    Devolve (sessão, [(arquivo de vídeo, início em s)]).
    """
    tel, chapters = read_gopro_chapters(paths)
    name = Path(chapters[0][0]).name if len(chapters) == 1 else f"{Path(chapters[0][0]).stem} (+{len(chapters) - 1})"
    return session_from_telemetry(tel, name, track_name, finish), chapters


def telemetry_from_browser(d: dict) -> GoProTelemetry:
    """Telemetria lida pelo navegador (ui/gopro_reader/gpmf.js) -> mesmo objeto do leitor Python."""
    g = d.get("gps") or {}
    gps = pd.DataFrame({"time_s": g.get("t", []), "lat": g.get("lat", []), "lon": g.get("lon", []),
                        "alt": g.get("alt", []), "speed_kmh": np.asarray(g.get("spd", []), float) * 3.6,
                        "fix": g.get("fix", []), "dop": g.get("dop", [])})

    def imu(k):
        x = d.get(k) or {}
        return pd.DataFrame({"time_s": x.get("t", []), "x": x.get("x", []), "y": x.get("y", []), "z": x.get("z", [])})
    notes = [] if len(gps) else ["Sem GPS neste vídeo (a HERO12 não tem GPS, ou o GPS estava desligado)."]
    return GoProTelemetry(source=", ".join(d.get("files", [])), device=d.get("device", ""),
                          video_duration_s=float(d.get("video_duration_s") or 0), gps=gps, accl=imu("accl"),
                          gyro=imu("gyro"), gps_kind=d.get("gps_kind", ""), notes=notes, utc=d.get("utc", ""))


def session_from_telemetry(tel: GoProTelemetry, name: str, track_name: str | None = None,
                           finish: dict | None = None) -> Session:
    """Telemetria da câmera -> Session do app (voltas pela linha de chegada virtual)."""
    df, issues = build_frame(tel)
    issues = [Issue("info", n) for n in tel.notes] + issues

    meta_raw = {"Source": ["GoPro"], "Device": [tel.device], "gps_quality": [gps_quality(tel.gps)]}
    beacons: list[float] = []
    key = track_name
    if len(df):
        if not key:
            key = find_track_near(float(df["lat"].median()), float(df["lon"].median()))
        if not key:
            # pista nova sem nome: chave pela posição (duas pistas sem nome nunca dividem as mesmas curvas)
            key = f"pista_{float(df['lat'].median()):.3f}_{float(df['lon'].median()):.3f}"
        line_src = "informada"
        if finish is None and key:
            finish = load_track_meta(key).get("finish")
            line_src = "salva da pista (MyChron)" if finish else line_src
        if finish is None:
            finish = auto_finish_line(df)
            line_src = "automática (ponto mais rápido da reta)"
        beacons = crossings_from_gps(df, finish)
        if beacons:
            beacons = beacons + [float(df["time_s"].iloc[-1])]
        issues.append(Issue("info", f"Linha de chegada {line_src}: {max(len(beacons) - 1, 0)} passagens detectadas."))
        if len(beacons) < 3:
            issues.append(Issue("aviso", "Poucas passagens pela linha: o vídeo precisa ter pelo menos 2 voltas completas."))
        meta_raw["finish"] = [json_finish(finish)]
    if key:
        meta_raw["track_key"] = [key]

    date, tm = _utc_to_date(tel.utc)
    metadata = SessionMetadata(
        raw=meta_raw, session=(track_name or ("Pista (GoPro)" if (key or "").startswith("pista_") else
                                              (key or "").replace("_", " ")) or "Pista (GoPro)"), racer=tel.device, vehicle=None,
        date=date, time=tm, sample_rate_hz=RATE_HZ,
        duration_s=float(df["time_s"].iloc[-1]) if len(df) else None,
        beacon_markers_s=beacons, segment_times_s=list(np.diff([float(df["time_s"].iloc[0])] + beacons)) if beacons else [])
    mapping = {"time_s": "GPS time", "speed_kmh": "GPS speed", "dist_m": "∫ speed", "rpm": None,
               "g_lat": "GYRO × speed" if "g_lat" in df else None, "g_lon": "d(speed)/dt",
               "lat": "GPS lat", "lon": "GPS lon"}
    units = {"GPS time": "s", "GPS speed": "km/h", "∫ speed": "m", "GPS lat": "deg", "GPS lon": "deg",
             "GYRO × speed": "g", "d(speed)/dt": "g"}
    session = Session(source_file=name, metadata=metadata, data=df, raw=tel.gps, mapping=mapping, units=units,
                      issues=issues)
    if not len(df):
        session.issues.append(Issue("erro", "Não foi possível montar a sessão a partir do vídeo."))
    elif not beacons:
        session.issues.append(Issue("erro", "Nenhuma volta completa detectada no vídeo."))
    return session


def json_finish(f: dict) -> str:
    return f"{f['lat']:.7f},{f['lon']:.7f},{f['heading']:.1f}"


def _utc_to_date(utc: str) -> tuple[str | None, str | None]:
    """'180124192758.674' -> ('01/24/2018', '19:27')  (formato que ui.components.fmt_date entende)."""
    s = (utc or "").strip()
    if len(s) < 10 or not s[:10].isdigit():
        return None, None          # vídeo sem hora do GPS: não inventa data
    yy, mm, dd, hh, mi = s[0:2], s[2:4], s[4:6], s[6:8], s[8:10]
    return f"{mm}/{dd}/20{yy}", f"{hh}:{mi}"
