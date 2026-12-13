"""
Curvas pela GEOMETRIA da pista (o traçado do GPS), não pela velocidade.

Velocidade só mostra onde o kart freia; numa pista travada um kart de aluguel passa várias curvas
sem tirar o pé, e elas sumiam (viravam "setores"). Aqui cada mudança de direção vira uma curva:
  1. curvatura κ = dθ/ds (θ = direção do kart, s = distância), suavizada em ~8 m;
  2. trechos com |κ| acima do limite (raio < ~45 m) e o mesmo sentido formam uma curva;
     dois trechos do mesmo sentido quase colados (< 3 m) são UMA curva;
  3. curva precisa virar pelo menos 25°; sentido trocado = curva nova (é assim que um S vira 2 curvas);
  4. ápice geométrico = ponto de maior curvatura da curva.
As fronteiras entre curvas (para somar a volta ideal) ficam no ponto mais reto entre duas curvas.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

K_MIN = 0.022          # 1/m  -> raio de ~45 m: abaixo disso é reta / ondulação
MIN_ANGLE_DEG = 25.0
MERGE_GAP_M = 3.0      # só junta o que é praticamente a mesma curva (curva de dois ápices vira 2)
SMOOTH_M = 8.0


@dataclass
class GeoCorner:
    start_i: int      # entrada (tomada de curva / turn-in)
    apex_i: int       # ápice geométrico
    end_i: int        # saída (fim da curva)
    direction: str    # "direita" | "esquerda"
    angle_deg: float  # quanto a pista vira


def _smooth(y: np.ndarray, n: int, wrap: bool) -> np.ndarray:
    if n <= 1:
        return y
    k = np.ones(n) / n
    pad = n // 2
    yp = np.concatenate([y[-pad:], y, y[:pad]]) if wrap else np.pad(y, pad, mode="edge")
    return np.convolve(yp, k, mode="valid")[: len(y)]


def curvature(dist: np.ndarray, x: np.ndarray, y: np.ndarray, closed: bool = True) -> np.ndarray:
    """Curvatura com sinal (positivo = esquerda, negativo = direita), em 1/m."""
    step = float(np.median(np.diff(dist))) or 1.0
    n = max(int(round(SMOOTH_M / step)), 3)
    pad = 4 * n if closed and len(x) > 8 * n else 0
    if pad:  # volta fechada: emenda o fim antes do começo e o começo depois do fim
        x = np.concatenate([x[-pad:], x, x[:pad]])
        y = np.concatenate([y[-pad:], y, y[:pad]])
    xs, ys = _smooth(x, n, False), _smooth(y, n, False)
    hd = np.unwrap(np.arctan2(np.gradient(ys), np.gradient(xs)))
    k = _smooth(np.gradient(hd) / step, n, False)
    return k[pad:len(k) - pad] if pad else k


def detect(dist: np.ndarray, x: np.ndarray, y: np.ndarray) -> tuple[list[GeoCorner], np.ndarray]:
    k = curvature(dist, x, y)
    step = float(np.median(np.diff(dist))) or 1.0
    on = np.abs(k) > K_MIN
    sign = np.sign(k)
    # trechos contínuos com o mesmo sentido
    runs, i, n = [], 0, len(k)
    while i < n:
        if on[i]:
            j = i
            while j + 1 < n and on[j + 1] and sign[j + 1] == sign[i]:
                j += 1
            runs.append([i, j, sign[i]])
            i = j + 1
        else:
            i += 1
    # junta trechos do mesmo sentido separados por pouco (curva de raio duplo)
    merged = []
    for r in runs:
        if merged and r[2] == merged[-1][2] and (r[0] - merged[-1][1]) * step <= MERGE_GAP_M:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    out = []
    for a, b, s in merged:
        ang = float(np.degrees(np.sum(k[a:b + 1]) * step))
        if abs(ang) < MIN_ANGLE_DEG:
            continue
        apex = a + int(np.argmax(np.abs(k[a:b + 1])))
        out.append(GeoCorner(a, apex, b, "esquerda" if s > 0 else "direita", abs(ang)))
    return out, k


def boundaries(k: np.ndarray, apexes: list[int]) -> list[int]:
    """Ponto mais reto entre cada par de ápices (fronteira dos trechos da volta ideal)."""
    return [a + int(np.argmin(np.abs(k[a:b + 1]))) for a, b in zip(apexes, apexes[1:])]
