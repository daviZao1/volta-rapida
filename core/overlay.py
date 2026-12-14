"""
Telemetria "desenhada" no vídeo (overlay de velocímetro + mapa da pista, comum em vídeos de
Instagram/TikTok/YouTube feitos com o GoPro Quik ou apps parecidos).

Quando o vídeo passou por rede social, a telemetria GPMF some, mas os números continuam na imagem.
Este módulo lê, quadro a quadro:
  - a VELOCIDADE no velocímetro (OCR dos dígitos), e
  - a POSIÇÃO do kart no minimapa (o ponto que anda pela pista),
e devolve um dict no mesmo formato do leitor GoPro do navegador (ui/gopro_reader/gpmf.js),
para a sessão seguir pelo mesmo caminho de análise (core.gopro_session.session_from_telemetry).

Resultado é APROXIMADO: velocidade em km/h inteiros e posição na resolução do mapa desenhado.
Ler um dígito: o Tesseract lê uma amostra de quadros e "ensina" o formato de cada dígito daquele
overlay; o resto do vídeo é lido por comparação com esses modelos (rápido, sem OCR em todo quadro).
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import pandas as pd


class OverlayError(Exception):
    pass


@dataclass
class Regions:
    """Regiões em FRAÇÃO da largura/altura do vídeo (x0, y0, x1, y1): servem em qualquer resolução."""
    speed: tuple = (0.186, 0.222, 0.256, 0.299)
    map: tuple = (0.078, 0.608, 0.273, 1.0)

    def px(self, which: str, w: int, h: int) -> tuple[int, int, int, int]:
        x0, y0, x1, y1 = getattr(self, which)
        return int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)


PRESETS = {
    "Mapa embaixo à esquerda": Regions(),
    "Mapa embaixo à direita": Regions(map=(0.70, 0.60, 0.95, 1.0)),
}


@dataclass
class OverlayResult:
    frames: pd.DataFrame                 # t, kmh (bruto), x, y (px no mapa)
    fps_read: float
    duration_s: float
    notes: list[str] = field(default_factory=list)


# ----------------------------------------------------------------------------- vídeo
def video_info(path: str | Path) -> dict:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise OverlayError("Não foi possível abrir o vídeo.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    return {"fps": fps, "frames": n, "width": w, "height": h, "duration_s": n / fps if fps else 0}


def frame_at(path: str | Path, t: float) -> np.ndarray | None:
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, f = cap.read()
    cap.release()
    return f if ok else None


def preview(frame: np.ndarray, reg: Regions) -> np.ndarray:
    """Quadro com as duas regiões desenhadas (para o piloto conferir antes de ler)."""
    out = frame.copy()
    h, w = out.shape[:2]
    for which, color in (("speed", (29, 243, 200)), ("map", (34, 164, 240))):
        x0, y0, x1, y1 = reg.px(which, w, h)
        cv2.rectangle(out, (x0, y0), (x1, y1), color, 2)
    return cv2.cvtColor(out, cv2.COLOR_BGR2RGB)


# ----------------------------------------------------------------------------- velocímetro
def digit_mask(crop: np.ndarray) -> tuple[np.ndarray, list[tuple[int, int, int, int]]]:
    """Pixels brancos com altura de dígito (o fundo claro do vídeo fica de fora). Retorna máscara e caixas."""
    if crop.ndim == 2:                       # já é a máscara de branco (lida no navegador)
        return digit_boxes(crop.astype(np.uint8))
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    m = ((hsv[..., 1] < 50) & (hsv[..., 2] > 225)).astype(np.uint8)
    return digit_boxes(m)


def digit_boxes(m: np.ndarray) -> tuple[np.ndarray, list[tuple[int, int, int, int]]]:
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    hh = m.shape[0]
    keep = np.zeros_like(m)
    boxes = []
    for k in range(1, n):
        x, y, w, h, a = st[k]
        if 0.40 * hh <= h <= 0.80 * hh and 0.08 * hh <= w <= 0.62 * hh and y > 1 and y + h < hh - 1 and a > 20:
            keep[lab == k] = 1
            boxes.append((x, y, w, h))
    boxes.sort()
    return keep, boxes


def _glyph(mask, box):
    x, y, w, h = box
    g = mask[y:y + h, x:x + w].astype(np.float32)
    return cv2.resize(g, (16, 24), interpolation=cv2.INTER_AREA).ravel()


def _tesseract(mask) -> str:
    img = np.where(mask > 0, 0, 255).astype(np.uint8)
    img = cv2.resize(img, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
    img = cv2.copyMakeBorder(img, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        cv2.imwrite(f.name, img)
        out = subprocess.run(["tesseract", f.name, "-", "--psm", "7", "-c", "tessedit_char_whitelist=0123456789"],
                             capture_output=True, text=True, timeout=20).stdout.strip()
    return out


class DigitReader:
    """Aprende o formato dos dígitos do overlay com o Tesseract numa amostra e depois lê por semelhança."""

    def __init__(self):
        self.templates: dict[str, np.ndarray] = {}

    def calibrate(self, crops: list[np.ndarray]) -> int:
        if not shutil.which("tesseract"):
            raise OverlayError("Leitor de números (Tesseract) não instalado no servidor.")
        samples: dict[str, list[np.ndarray]] = {}
        for c in crops:
            mask, boxes = digit_mask(c)
            if not boxes:
                continue
            txt = _tesseract(mask)
            if txt.isdigit() and len(txt) == len(boxes):
                for ch, b in zip(txt, boxes):
                    samples.setdefault(ch, []).append(_glyph(mask, b))
        self.templates = {d: np.median(np.vstack(v), axis=0) for d, v in samples.items() if len(v) >= 2}
        return len(self.templates)

    def read(self, crop: np.ndarray) -> int | None:
        mask, boxes = digit_mask(crop)
        if not boxes or len(boxes) > 3 or not self.templates:
            return None
        digits = []
        for b in boxes:
            g = _glyph(mask, b)
            d, err = min(((k, float(np.mean((g - t) ** 2))) for k, t in self.templates.items()), key=lambda z: z[1])
            if err > 0.08:                 # não parece nenhum dígito conhecido
                return None
            digits.append(d)
        return int("".join(digits))


# ----------------------------------------------------------------------------- mapa
def map_dot(crop: np.ndarray) -> tuple[float, float] | None:
    """Ponto branco e redondo (com contorno colorido) dentro do minimapa."""
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    white = ((hsv[..., 1] < 60) & (hsv[..., 2] > 215)).astype(np.uint8)
    n, _, st, cen = cv2.connectedComponentsWithStats(white)
    best = None
    for k in range(1, n):
        x, y, w, h, a = st[k]
        if 12 <= a <= 160 and 0.6 <= w / max(h, 1) <= 1.6 and a / (w * h) > 0.55 and max(w, h) <= 16:
            x0, y0 = max(x - 4, 0), max(y - 4, 0)
            ring = hsv[y0:y + h + 4, x0:x + w + 4]
            colored = (ring[..., 1] > 120).mean()      # halo colorido em volta (azul no Quik)
            score = colored + a / (w * h)
            if best is None or score > best[0]:
                best = (score, float(cen[k][0]), float(cen[k][1]))
    return None if best is None else (best[1], best[2])


# ----------------------------------------------------------------------------- leitura
def read_overlay(path: str | Path, reg: Regions | None = None, fps_read: float = 10.0,
                 progress=None) -> OverlayResult:
    reg = reg or Regions()
    info = video_info(path)
    if info["frames"] <= 0:
        raise OverlayError("Vídeo sem quadros.")
    W, H = info["width"], info["height"]
    sx0, sy0, sx1, sy1 = reg.px("speed", W, H)
    mx0, my0, mx1, my1 = reg.px("map", W, H)
    step = max(int(round(info["fps"] / fps_read)), 1)
    cap = cv2.VideoCapture(str(path))
    speed_crops, rows, i = [], [], 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if i % step == 0:
            ok, f = cap.retrieve()
            if not ok:
                break
            t = i / info["fps"]
            speed_crops.append(f[sy0:sy1, sx0:sx1].copy())
            d = map_dot(f[my0:my1, mx0:mx1])
            rows.append({"t": t, "x": d[0] if d else np.nan, "y": d[1] if d else np.nan})
            if progress and len(rows) % 50 == 0:
                progress(min(0.8 * i / info["frames"], 0.8), "Lendo o vídeo…")
        i += 1
    cap.release()
    if not rows:
        raise OverlayError("Nenhum quadro lido.")
    reader = DigitReader()
    idx = np.linspace(0, len(speed_crops) - 1, min(160, len(speed_crops))).astype(int)
    if progress:
        progress(0.82, "Aprendendo os números do velocímetro…")
    if reader.calibrate([speed_crops[k] for k in idx]) < 6:
        raise OverlayError("Não consegui ler o velocímetro. Ajuste a região da velocidade para cobrir só os números.")
    for r, c in zip(rows, speed_crops):
        r["kmh"] = reader.read(c)
    if progress:
        progress(0.95, "Juntando velocidade e posição…")
    df = pd.DataFrame(rows)
    notes = [f"Velocidade lida em {df['kmh'].notna().mean():.0%} dos quadros; ponto do mapa em "
             f"{df['x'].notna().mean():.0%}."]
    if df["x"].notna().mean() < 0.5:
        raise OverlayError("Não achei o ponto do kart no mapa. Ajuste a região do mapa.")
    return OverlayResult(df, fps_read, info["duration_s"], notes)


def from_browser(p: dict) -> OverlayResult:
    """Leitura feita no aparelho (ui/overlay_reader): máscaras do velocímetro + ponto do mapa por quadro."""
    import base64
    sw, sh = int(p["sw"]), int(p["sh"])
    bpf = (sw * sh + 7) // 8
    raw = np.frombuffer(base64.b64decode(p["speed"]), np.uint8)
    n = min(len(raw) // bpf, len(p["t"]))
    if n < 20:
        raise OverlayError("Vídeo curto demais.")
    bits = np.unpackbits(raw[:n * bpf].reshape(n, bpf), axis=1)[:, :sw * sh]
    masks = bits.reshape(n, sh, sw)
    reader = DigitReader()
    idx = np.linspace(0, n - 1, min(160, n)).astype(int)
    if reader.calibrate([masks[k] for k in idx]) < 6:
        raise OverlayError("Não consegui ler o velocímetro. Ajuste a caixa verde para cobrir só os números.")
    rows = [{"t": float(p["t"][i]), "x": np.nan if p["x"][i] is None else float(p["x"][i]),
             "y": np.nan if p["y"][i] is None else float(p["y"][i]), "kmh": reader.read(masks[i])} for i in range(n)]
    df = pd.DataFrame(rows)
    if df["x"].notna().mean() < 0.5:
        raise OverlayError("Não achei o ponto do kart no mapa. Ajuste a caixa laranja para cobrir o mapa.")
    notes = [f"Velocidade lida em {df['kmh'].notna().mean():.0%} dos quadros; ponto do mapa em "
             f"{df['x'].notna().mean():.0%}."]
    return OverlayResult(df, 10.0, float(sum(p.get("durations") or [df["t"].iloc[-1]])), notes)


def _savgol(y: np.ndarray, win: int) -> np.ndarray:
    from scipy.signal import savgol_filter
    win = min(win, len(y) - (1 - len(y) % 2))
    return savgol_filter(y, win, 2) if win >= 5 else y


def to_telemetry(res: OverlayResult, name: str = "video.mp4") -> dict:
    """Overlay lido -> dict no formato do leitor GoPro (lat/lon fictícios na escala certa)."""
    df = res.frames.copy()
    v = pd.to_numeric(df["kmh"], errors="coerce").astype(float)
    v[(v > 160) | (v < 0)] = np.nan
    for win in (9, 15, 25):                                    # leituras que fogem da vizinhança
        med = v.rolling(win, center=True, min_periods=3).median()
        v[(v - med).abs() > 5] = np.nan
    dropped = int((v.isna() & pd.to_numeric(df["kmh"], errors="coerce").notna()).sum())
    v = v.interpolate(limit=20).bfill().ffill()
    for c in ("x", "y"):
        s = df[c].interpolate(limit=20).bfill().ffill()
        df[c] = _savgol(s.rolling(5, center=True, min_periods=1).median().to_numpy(), 9)
    t = df["t"].to_numpy()
    moving = v.to_numpy() > 8
    dist_v = float(np.sum((v.to_numpy()[:-1] / 3.6 * np.diff(t))[moving[:-1]]))
    dpix = float(np.sum(np.hypot(np.diff(df["x"]), np.diff(df["y"]))[moving[:-1]]))
    if dpix < 1 or dist_v < 1:
        raise OverlayError("O kart não andou no vídeo (velocidade ou mapa parados).")
    mpp = dist_v / dpix
    # posição fictícia no meio do Atlântico: o mapa desenhado não tem coordenadas reais, e assim nunca
    # coincide com uma pista de verdade salva no app
    lat0, lon0 = 0.0, -30.0
    east = (df["x"] - df["x"].mean()) * mpp
    north = -(df["y"] - df["y"].mean()) * mpp
    lat = lat0 + north / 111_320.0
    lon = lon0 + east / (111_320.0 * np.cos(np.radians(lat0)))
    tt = np.arange(t[0], t[-1], 0.05)                           # 20 Hz
    spd = np.interp(tt, t, _savgol(v.to_numpy(), 7)) / 3.6
    return {
        "device": "Vídeo com telemetria na tela", "gps_kind": "overlay", "utc": "",
        "video_duration_s": float(res.duration_s), "files": [name],
        "gps": {"t": [round(x, 3) for x in tt], "lat": [round(x, 8) for x in np.interp(tt, t, lat)],
                "lon": [round(x, 8) for x in np.interp(tt, t, lon)], "alt": [0.0] * len(tt),
                "spd": [round(max(x, 0.0), 3) for x in spd], "fix": [3] * len(tt), "dop": [1.0] * len(tt)},
        "accl": {"t": [], "x": [], "y": [], "z": []}, "gyro": {"t": [], "x": [], "y": [], "z": []},
        "overlay": {"m_por_px": round(mpp, 4), "leituras_descartadas": dropped, "notas": res.notes},
    }
