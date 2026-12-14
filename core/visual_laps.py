"""
Análise de volta SÓ PELA IMAGEM (vídeo sem GPS: exportado do Quik/GoPro Player, celular, editado).

Entrada: quadros pequenos em tons de cinza (80x45) a ~5 por segundo, lidos no navegador.
1. Voltas: o kart passa pela mesma paisagem a cada volta. Acha a "foto" que mais se repete
   (a passagem pela reta) e cada repetição é uma volta → tempos de volta (±0,1 s).
2. Curvas: a câmera gira junto com o kart; o deslocamento lateral da imagem entre quadros
   (correlação de fase) mede o quanto o kart está virando → curvas à direita/esquerda.
3. Comparação: alinha duas voltas quadro a quadro (DTW: "este ponto da pista na volta A é este
   quadro na volta B") → onde, curva a curva, uma volta ganhou ou perdeu tempo da outra.
Não há velocidade (sem GPS não dá para medir km/h pela imagem com segurança).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field

import cv2
import numpy as np
from scipy.signal import find_peaks

FPS = 5.0
CROP = (0.08, 0.62)          # faixa vertical usada para reconhecer o lugar (acima do volante)
MIN_LAP_S, MAX_LAP_S = 15.0, 240.0
YAW_MIN = 0.25               # px/quadro (faixa de 128 px) para considerar "virando"
MIN_CORNER_S = 0.8


@dataclass
class VLap:
    number: int
    start_s: float
    end_s: float
    status: str = "valida"   # valida | lenta | saida | parcial

    @property
    def time_s(self) -> float:
        return self.end_s - self.start_s


@dataclass
class VCorner:
    number: int
    start: float             # fração da volta (0–1) na volta de referência
    apex: float
    end: float
    direction: str

    @property
    def label(self) -> str:
        return f"C{self.number}"

    @property
    def kind(self) -> str:
        return f"curva à {self.direction}"


@dataclass
class VisualSession:
    t: np.ndarray
    frames: np.ndarray       # N x H x W uint8 (reamostrado a FPS)
    laps: list[VLap]
    best: VLap | None
    corners: list[VCorner] = field(default_factory=list)
    yaw: np.ndarray | None = None
    files: list = field(default_factory=list)
    starts: list = field(default_factory=list)
    period_s: float = 0.0

    def idx(self, t: float) -> int:
        return int(np.clip(round((t - self.t[0]) * FPS), 0, len(self.t) - 1))


# ---------------------------------------------------------------- leitura
def decode(payload: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    w, h = int(payload["w"]), int(payload["h"])
    raw = np.frombuffer(base64.b64decode(payload["frames"]), np.uint8)
    fr = raw.reshape(-1, h, w)
    bd = None
    if payload.get("bands"):
        bd = np.frombuffer(base64.b64decode(payload["bands"]), np.uint8).reshape(-1, int(payload["bh"]), int(payload["bw"]))
    t = np.asarray(payload["t"], float)
    n = min(len(t), len(fr), len(bd) if bd is not None else len(fr))
    t, fr = t[:n], fr[:n]
    o = np.argsort(t, kind="stable")
    t, fr = t[o], fr[o]
    if bd is not None:
        bd = bd[:n][o]
    # reamostra num passo fixo (o navegador entrega quadros irregulares)
    grid = np.arange(t[0], t[-1], 1 / FPS)
    j = np.clip(np.searchsorted(t, grid), 0, len(t) - 1)
    j0 = np.clip(j - 1, 0, len(t) - 1)
    j = np.where(np.abs(t[j0] - grid) < np.abs(t[j] - grid), j0, j)
    return grid, fr[j], (bd[j] if bd is not None else None)


def features(frames: np.ndarray) -> np.ndarray:
    h = frames.shape[1]
    a, b = int(CROP[0] * h), int(CROP[1] * h)
    x = frames[:, a:b, :].astype(np.float32)
    x = np.stack([cv2.GaussianBlur(f, (3, 3), 0) for f in x])
    x = x.reshape(len(x), -1)
    x -= x.mean(1, keepdims=True)
    x /= np.linalg.norm(x, axis=1, keepdims=True) + 1e-6
    return x


def yaw_rate(bands: np.ndarray) -> np.ndarray:
    """
    Giro do kart pela imagem: fluxo óptico horizontal mediano na faixa do horizonte (px/quadro em 128 px).
    Positivo = virando à DIREITA (a paisagem corre para a esquerda).
    """
    out = np.zeros(len(bands))
    for i in range(1, len(bands)):
        fl = cv2.calcOpticalFlowFarneback(bands[i - 1], bands[i], None, 0.5, 2, 11, 3, 5, 1.1, 0)
        out[i] = -float(np.median(fl[..., 0]))
    k = max(int(FPS * 0.6) | 1, 3)
    return np.convolve(np.pad(out, k // 2, mode="edge"), np.ones(k) / k, mode="valid")


# ---------------------------------------------------------------- voltas
def _context(F: np.ndarray, i0: int, i1: int, k: int = 2) -> np.ndarray:
    """Descritor com contexto: o quadro e os vizinhos (±k) — reconhece o lugar por uma sequência, não por 1 foto."""
    n = len(F)
    parts = [F[np.clip(np.arange(i0, i1 + 1) + o, 0, n - 1)] for o in range(-k, k + 1)]
    X = np.concatenate(parts, axis=1)
    return X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-6)


def lap_period(F: np.ndarray) -> float:
    n = len(F)
    lo, hi = int(MIN_LAP_S * FPS), min(int(MAX_LAP_S * FPS), n - 1)
    if hi <= lo:
        raise ValueError("Vídeo curto demais para ter duas voltas.")
    step = max(1, n // 600)
    idx = np.arange(0, n, step)
    m = np.zeros(hi + 1)
    for k in range(lo, hi + 1):
        a = idx[idx + k < n]
        if len(a) < 10:
            break
        m[k] = float(np.mean(np.sum(F[a] * F[a + k], axis=1)))
    top = float(np.max(m[lo:hi + 1]))
    # a 1ª repetição forte (o máximo absoluto pode ser 2, 3… voltas)
    p = lo + int(np.argmax(m[lo:hi + 1]))
    for k in range(lo + 1, hi):
        if m[k] >= m[k - 1] and m[k] >= m[k + 1] and m[k] > 0.85 * top:
            p = k
            break
    return p / FPS


def find_crossings(F: np.ndarray, period_s: float) -> np.ndarray:
    F = _context(F, 0, len(F) - 1)               # reconhece por uma sequência de quadros (±0,4 s)
    n = len(F)
    P = int(period_s * FPS)
    best, best_score = None, -1.0
    for i in range(0, n, max(1, int(FPS))):           # candidato a cada 1 s
        s = F @ F[i]
        pk, pr = find_peaks(s, distance=int(0.6 * P), prominence=0.15)
        if len(pk) < 3:
            continue
        good = s[pk] > 0.55
        gaps = np.diff(pk[good]) / FPS
        if len(gaps) < 2:
            continue
        regular = np.mean(np.abs(gaps / period_s - np.round(gaps / period_s)) < 0.25)
        score = float(np.sum(pr["prominences"][good])) * regular
        if score > best_score:
            best, best_score = i, score
    if best is None:
        raise ValueError("Não encontrei voltas repetidas no vídeo.")
    s = F @ F[best]
    pk, _ = find_peaks(s, distance=int(0.6 * P), prominence=0.12)
    pk = pk[s[pk] > 0.5]
    # refinamento: compara uma JANELA de ±2 s em volta da passagem (bem mais estável que 1 quadro)
    W = int(2 * FPS)
    lo_r, hi_r = max(best - W, 0), min(best + W, n - 1)
    ref = F[lo_r:hi_r + 1]
    out = []
    for k in pk:
        offs = np.arange(-int(1.5 * FPS), int(1.5 * FPS) + 1)
        sc = np.full(len(offs), -np.inf)
        for q, o in enumerate(offs):
            a = k + o - (best - lo_r)
            if a < 0 or a + len(ref) > n:
                continue
            sc[q] = float(np.mean(np.sum(ref * F[a:a + len(ref)], axis=1)))
        q = int(np.argmax(sc))
        off = 0.0
        if 0 < q < len(sc) - 1 and np.isfinite(sc[q - 1]) and np.isfinite(sc[q + 1]):
            den = sc[q - 1] - 2 * sc[q] + sc[q + 1]
            off = 0.5 * (sc[q - 1] - sc[q + 1]) / den if den < 0 else 0.0
        out.append(k + offs[q] + float(np.clip(off, -0.5, 0.5)) if np.isfinite(sc[q]) else float(k))
    out = np.array(sorted(out))
    # passagens perto demais (< 75% da volta típica) = falso positivo: fica a mais parecida
    keep = []
    for x in out:
        if keep and (x - keep[-1]) < 0.75 * P:
            if s[int(round(x))] > s[int(round(keep[-1]))]:
                keep[-1] = x
            continue
        keep.append(x)
    return np.array(keep)


def moving(frames: np.ndarray) -> np.ndarray:
    """True onde a imagem está mudando (kart andando). Parado no box a imagem quase não muda."""
    d = np.zeros(len(frames))
    d[1:] = np.mean(np.abs(frames[1:].astype(np.int16) - frames[:-1].astype(np.int16)), axis=(1, 2))
    k = int(2 * FPS) | 1
    d = np.convolve(np.pad(d, k // 2, mode="edge"), np.ones(k) / k, mode="valid")
    return d > 0.35 * np.median(d)


def build_laps(t: np.ndarray, cross: np.ndarray, period_s: float, mov: np.ndarray | None = None) -> list[VLap]:
    if mov is not None and len(cross):
        cross = np.array([c for c in cross if mov[int(round(min(c, len(mov) - 1)))]])
    tc = t[0] + cross / FPS
    laps = []
    for k in range(len(tc) - 1):
        laps.append(VLap(k + 1, float(tc[k]), float(tc[k + 1])))
    if not laps:
        return laps
    ok = [l for l in laps if 0.85 * period_s <= l.time_s <= 1.4 * period_s]
    best = min((l.time_s for l in ok), default=None)
    for l in laps:
        if not (0.85 * period_s <= l.time_s <= 1.4 * period_s):
            l.status = "parcial"
        elif best and l.time_s > best * 1.07:
            l.status = "lenta"
    return laps


# ---------------------------------------------------------------- curvas
def detect_corners(yaw: np.ndarray, lap: VLap, t: np.ndarray) -> list[VCorner]:
    a = int(round((lap.start_s - t[0]) * FPS))
    b = int(round((lap.end_s - t[0]) * FPS))
    y = yaw[a:b + 1]
    n = len(y)
    if n < 10:
        return []
    thr = max(YAW_MIN, 0.4 * np.percentile(np.abs(y), 90))
    sign = np.where(y > thr, 1, np.where(y < -thr, -1, 0))
    runs, i = [], 0
    while i < n:
        if sign[i] == 0:
            i += 1
            continue
        j = i
        while j + 1 < n and sign[j + 1] == sign[i]:
            j += 1
        runs.append([i, j, int(sign[i])])
        i = j + 1
    # junta pedaços do mesmo sentido separados por < 0,4 s
    merged = []
    for r in runs:
        if merged and merged[-1][2] == r[2] and r[0] - merged[-1][1] <= int(0.4 * FPS):
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    out = []
    for i0, i1, sg in merged:
        if (i1 - i0 + 1) / FPS < MIN_CORNER_S:
            continue
        ap = i0 + int(np.argmax(np.abs(y[i0:i1 + 1])))
        out.append(VCorner(len(out) + 1, i0 / n, ap / n, (i1 + 1) / n, "direita" if sg > 0 else "esquerda"))
    return out


# ---------------------------------------------------------------- alinhamento
STEP_PEN = 0.04              # custo extra para "parar" uma volta enquanto a outra anda (evita saltos)


def align(F: np.ndarray, a: VLap, b: VLap, t0: float) -> tuple[np.ndarray, np.ndarray]:
    """
    Para cada quadro da volta a (referência), o tempo da volta b no mesmo ponto da pista.
    Devolve (ta, tb) em segundos desde o início de cada volta.
    """
    ia0, ia1 = int(round((a.start_s - t0) * FPS)), int(round((a.end_s - t0) * FPS))
    ib0, ib1 = int(round((b.start_s - t0) * FPS)), int(round((b.end_s - t0) * FPS))
    A, B = _context(F, ia0, ia1), _context(F, ib0, ib1)
    na, nb = len(A), len(B)
    C = 1.0 - A @ B.T
    band = max(int(0.15 * max(na, nb)), int(2 * FPS))
    D = np.full((na + 1, nb + 1), np.inf, np.float32)
    D[0, 0] = 0
    for i in range(1, na + 1):
        c = i * nb / na
        lo, hi = max(1, int(c - band)), min(nb, int(c + band))
        for j in range(lo, hi + 1):
            D[i, j] = C[i - 1, j - 1] + min(D[i - 1, j - 1], D[i - 1, j] + STEP_PEN, D[i, j - 1] + STEP_PEN)
    i, j, path = na, nb, []
    while i > 0 and j > 0:
        path.append((i - 1, j - 1))
        k = int(np.argmin([D[i - 1, j - 1], D[i - 1, j] + STEP_PEN, D[i, j - 1] + STEP_PEN]))
        if k == 0:
            i, j = i - 1, j - 1
        elif k == 1:
            i -= 1
        else:
            j -= 1
    path.reverse()
    pa = np.array([p[0] for p in path], float)
    pb = np.array([p[1] for p in path], float)
    ta = np.arange(na) / FPS
    tb = np.array([pb[pa == k].mean() for k in range(na)]) / FPS
    tb = np.maximum.accumulate(tb)
    # escala para bater exatamente com os tempos de volta medidos
    tb = tb * (b.time_s / max(tb[-1], 1e-6)) if tb[-1] > 0 else tb
    ta = ta * (a.time_s / max(ta[-1], 1e-6))
    k = max(int(FPS * 0.6) | 1, 3)
    tb = np.convolve(np.pad(tb, k // 2, mode="edge"), np.ones(k) / k, mode="valid")
    return ta, tb


def corner_deltas(corners: list[VCorner], ta: np.ndarray, tb: np.ndarray) -> list[dict]:
    """Tempo ganho/perdido em cada curva (da entrada ao começo da próxima reta) e nas retas."""
    T = ta[-1]
    d = tb - ta
    out = []
    edges = []
    for c in corners:
        edges.append((c, c.start * T, c.end * T))
    for k, (c, s, e) in enumerate(edges):
        nxt = edges[k + 1][1] if k + 1 < len(edges) else T
        mid = e + 0.5 * (nxt - e)          # a saída vai até metade da reta seguinte
        prev_end = edges[k - 1][2] if k > 0 else 0.0
        ent0 = s - 0.4 * (s - prev_end)    # a entrada inclui a frenagem no fim da reta anterior
        f = lambda x: float(np.interp(x, ta, d))
        out.append({"corner": c, "entrada": f(c.apex * T) - f(ent0), "saida": f(mid) - f(c.apex * T),
                    "total": f(mid) - f(ent0), "t_apex_a": c.apex * T,
                    "t_apex_b": float(np.interp(c.apex * T, ta, tb)), "t0_a": ent0, "t1_a": mid})
    return out


# ---------------------------------------------------------------- tudo
def analyze(payload: dict) -> VisualSession:
    t, frames, bands = decode(payload)
    F = features(frames)
    period = lap_period(F)
    cross = find_crossings(F, period)
    laps = build_laps(t, cross, period, moving(frames))
    good = [l for l in laps if l.status == "valida"]
    best = min(good, key=lambda l: l.time_s) if good else None
    yaw = yaw_rate(bands) if bands is not None else np.zeros(len(t))
    corners = detect_corners(yaw, best, t) if best else []
    return VisualSession(t, frames, laps, best, corners, yaw, list(payload.get("files") or []),
                         list(payload.get("file_starts") or [0.0]), period)
