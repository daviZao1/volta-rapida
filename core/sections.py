"""
Análise por curva entre duas voltas: onde e POR QUE uma volta ganha ou perde tempo.

1) Curvas = vales da velocidade da volta de referência (ponto mais lento = ápice).
   Um vale só conta se a velocidade cair pelo menos MIN_DROP_KMH em relação aos picos
   vizinhos (evita contar oscilação de reta como curva).
2) Cada curva vira um trecho: do pico de velocidade antes dela até o pico depois.
   Esse trecho tem 3 fases: frenagem -> ápice -> saída.
3) Para as duas voltas medimos, em cada trecho:
     ponto de frenagem   (onde a velocidade começa a cair)
     velocidade de entrada (no início da frenagem)
     velocidade mínima e onde ela acontece (ápice)
     velocidade de saída (no fim do trecho)
     tempo ganho/perdido (variação do delta no trecho, e separado em entrada e saída)
4) Regras objetivas transformam as diferenças em uma leitura em português.

Não é IA: são comparações de números com limiares fixos (ajustáveis abaixo).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.coach_text import coach_corner, line_offset

# --- limiares (ajuste fino) ---
SMOOTH_M = 9            # suavização da velocidade para achar vales (metros)
MIN_DROP_KMH = 4.0      # queda mínima para ser considerada curva
BRAKE_DIFF_M = 5.0      # diferença de ponto de frenagem que vale comentar
APEX_DIFF_M = 5.0       # diferença de posição do ápice que vale comentar
SPEED_DIFF_KMH = 1.0    # diferença de velocidade que vale comentar
NEUTRAL_S = 0.03        # saldo menor que isso = "igual"
BRAKE_LOOKBACK_M = 30.0 # busca o ponto de frenagem até 30 m antes do início do trecho


@dataclass
class Corner:
    number: int
    start_m: float
    apex_m: float      # ápice da referência
    end_m: float
    name: str = ""     # nome dado pelo piloto (ex.: "Grampo")
    direction: str = ""          # "direita" | "esquerda" (curvas pela geometria)
    angle_deg: float = 0.0       # quanto a pista vira
    turn_in_m: float | None = None   # onde a curva começa de fato (tomada de curva)
    turn_out_m: float | None = None  # onde termina (volta a ficar reto)

    @property
    def label(self) -> str:
        return f"C{self.number}" + (f" · {self.name}" if self.name else "")

    @property
    def kind(self) -> str:
        """'grampo à direita', 'curva de 90° à esquerda'…"""
        if not self.direction:
            return ""
        a = self.angle_deg
        what = "grampo" if a >= 150 else ("curva fechada" if a >= 100 else ("curva de 90°" if a >= 70 else
                                                                          "curva rápida" if a >= 40 else "tomada"))
        return f"{what} à {self.direction}"


def _smooth(y: np.ndarray, window: int) -> np.ndarray:
    if window <= 1:
        return y
    k = np.ones(window) / window
    pad = window // 2
    return np.convolve(np.pad(y, pad, mode="edge"), k, mode="valid")[: len(y)]


def find_apex_indices(dist: np.ndarray, speed: np.ndarray) -> list[int]:
    """Índices dos ápices (vales de velocidade com queda >= MIN_DROP_KMH)."""
    step = float(np.median(np.diff(dist)))
    v = _smooth(speed, max(int(SMOOTH_M / step), 1))
    n = len(v)

    # candidatos: mínimos locais
    mins = [i for i in range(1, n - 1) if v[i] <= v[i - 1] and v[i] < v[i + 1]]

    # remove o vale menos "fundo" até todos terem queda >= MIN_DROP_KMH
    def prominence(k: int, ms: list[int]) -> float:
        # A volta é um circuito fechado: antes da 1ª curva vem o fim da volta, e
        # depois da última vem o começo. Por isso as pontas "dão a volta".
        m = ms[k]
        if k > 0:
            left = v[ms[k - 1]:m + 1].max()
        else:
            left = max(v[:m + 1].max(), v[ms[-1]:].max() if len(ms) > 1 else 0)
        if k < len(ms) - 1:
            right = v[m:ms[k + 1] + 1].max()
        else:
            right = max(v[m:].max(), v[:ms[0] + 1].max() if len(ms) > 1 else 0)
        return min(left, right) - v[m]

    while mins:
        proms = [prominence(k, mins) for k in range(len(mins))]
        k = int(np.argmin(proms))
        if proms[k] >= MIN_DROP_KMH:
            break
        mins.pop(k)
    return mins


def corners_from_apexes(dist: np.ndarray, speed: np.ndarray, apexes: list[int],
                        names: list[str] | None = None) -> list[Corner]:
    """Monta os trechos de cada curva (de pico de velocidade a pico) a partir dos ápices."""
    step = float(np.median(np.diff(dist)))
    v = _smooth(speed, max(int(SMOOTH_M / step), 1))
    n = len(v)
    apexes = sorted(apexes)
    corners = []
    for k, m in enumerate(apexes):
        lo = apexes[k - 1] if k > 0 else 0
        hi = apexes[k + 1] if k < len(apexes) - 1 else n - 1
        start = lo + int(np.argmax(v[lo:m + 1])) if k > 0 else 0
        end = m + int(np.argmax(v[m:hi + 1])) if k < len(apexes) - 1 else n - 1
        name = names[k] if names and k < len(names) else ""
        corners.append(Corner(k + 1, float(dist[start]), float(dist[m]), float(dist[end]), name))
    # o fim de um trecho é o começo do próximo
    for a, b in zip(corners, corners[1:]):
        b.start_m = a.end_m
    return corners


def detect_corners(dist: np.ndarray, speed: np.ndarray) -> list[Corner]:
    """Encontra as curvas pelos vales de velocidade (grade de distância uniforme)."""
    return corners_from_apexes(dist, speed, find_apex_indices(dist, speed))


def corner_metrics(dist: np.ndarray, speed: np.ndarray, c: Corner,
                   time: np.ndarray | None = None) -> dict:
    """
    Métricas de UMA volta dentro do trecho da curva (arrays na régua de distância):
      brake_m     ponto de frenagem (onde a velocidade começa a cair)
      entry_kmh   velocidade no ponto de frenagem
      min_kmh     velocidade mínima
      apex_m      onde acontece a mínima
      accel_m     ponto de aceleração (a velocidade volta a subir de forma contínua)
      exit_kmh    velocidade no fim do trecho
      time_s      tempo gasto no trecho (se `time` for passado)
    """
    m = (dist >= c.start_m) & (dist <= c.end_m)
    x, sp = dist[m], speed[m]
    vs = _smooth(sp, 5)                     # suavização leve (5 m) contra ruído do GPS
    i_min = int(np.argmin(vs))
    # Frenagem: procura o pico de velocidade antes do ápice numa janela que começa
    # BRAKE_LOOKBACK_M antes do trecho (outra volta pode começar a frear antes do limite).
    mb = (dist >= c.start_m - BRAKE_LOOKBACK_M) & (dist <= x[i_min])
    xb, vb = dist[mb], _smooth(speed[mb], 5)
    i_brake_b = int(np.argmax(vb))
    # aceleração: 1º ponto após o ápice com 5 m seguidos de velocidade subindo
    i_acc = i_min
    rising = np.diff(vs[i_min:]) > 0
    for j in range(len(rising) - 4):
        if rising[j:j + 5].all():
            i_acc = i_min + j
            break
    # saída: 10 m depois do fim da curva (curvas pelo traçado) ou o fim do trecho
    exit_kmh = float(sp[-1])
    if c.turn_out_m is not None:
        exit_kmh = float(np.interp(min(c.turn_out_m + 10, c.end_m), dist, speed))
    out = {
        "brake_m": float(xb[i_brake_b]),
        "entry_kmh": float(vb[i_brake_b]),
        "min_kmh": float(vs[i_min]),
        "apex_m": float(x[i_min]),
        "accel_m": float(x[i_acc]),
        "exit_kmh": exit_kmh,
    }
    if time is not None:
        t = time[m]
        out["time_s"] = float(t[-1] - t[0])
    return out


def _phase_metrics(d: pd.DataFrame, c: Corner, side: str) -> dict:
    """Métricas de UMA volta (side = 'ref' ou 'cmp') dentro do trecho da curva."""
    return corner_metrics(d["dist_m"].to_numpy(), d[f"speed_{side}"].to_numpy(), c)


def _delta_at(d: pd.DataFrame, m: float) -> float:
    return float(np.interp(m, d["dist_m"], d["delta_s"]))


def _n(x: float, dec: int = 1) -> str:
    """Número com vírgula decimal (padrão brasileiro)."""
    return f"{x:.{dec}f}".replace(".", ",")


def _reading(r: dict, m: dict) -> str:
    """Transforma as diferenças em frases objetivas sobre a volta comparada."""
    if abs(r["saldo"]) < NEUTRAL_S:
        return "Praticamente igual."
    b = m["cmp"]["brake_m"] - m["ref"]["brake_m"]
    vmin = m["cmp"]["min_kmh"] - m["ref"]["min_kmh"]
    apex = m["cmp"]["apex_m"] - m["ref"]["apex_m"]
    vexit = m["cmp"]["exit_kmh"] - m["ref"]["exit_kmh"]
    ventry = m["cmp"]["entry_kmh"] - m["ref"]["entry_kmh"]

    facts = []
    if abs(ventry) >= SPEED_DIFF_KMH * 1.5:
        facts.append(f"chegou {_n(abs(ventry))} km/h {'mais rápido' if ventry > 0 else 'mais lento'}")
    if abs(b) >= BRAKE_DIFF_M:
        facts.append(f"freou {abs(b):.0f} m {'depois' if b > 0 else 'antes'}")
    if abs(vmin) >= SPEED_DIFF_KMH:
        facts.append(f"mínima de {_n(m['cmp']['min_kmh'])} contra {_n(m['ref']['min_kmh'])} km/h")
    if abs(apex) >= APEX_DIFF_M:
        facts.append(f"ponto mais lento {abs(apex):.0f} m {'depois' if apex > 0 else 'antes'}")
    if abs(vexit) >= SPEED_DIFF_KMH * 1.5:
        facts.append(f"saiu {_n(abs(vexit))} km/h {'mais rápido' if vexit > 0 else 'mais lento'}")

    # padrão principal (o primeiro que se encaixar)
    if vmin <= -SPEED_DIFF_KMH and apex >= APEX_DIFF_M and vexit < 0 and ventry > -SPEED_DIFF_KMH * 1.5:
        why = "Entrou forte demais e 'matou' a curva: ápice atrasado e saída mais lenta."
    elif b <= -BRAKE_DIFF_M and vmin >= SPEED_DIFF_KMH:
        why = "Freou antes e carregou mais velocidade no meio da curva."
    elif b >= BRAKE_DIFF_M and vmin <= -SPEED_DIFF_KMH:
        why = "Freou mais tarde, mas passou mais lento no ápice."
    elif b <= -BRAKE_DIFF_M and vmin <= -SPEED_DIFF_KMH:
        why = "Freou cedo e ainda passou mais lento."
    elif ventry <= -SPEED_DIFF_KMH * 1.5 and abs(vmin) < SPEED_DIFF_KMH:
        why = "Já chegou mais lento: perda herdada da curva anterior."
    elif abs(vmin) < SPEED_DIFF_KMH and vexit <= -SPEED_DIFF_KMH * 1.5:
        why = "Mesma curva, mas acelerou mais tarde ou com menos tração na saída."
    elif vmin <= -SPEED_DIFF_KMH:
        why = "Passou mais lento no meio da curva."
    elif vmin >= SPEED_DIFF_KMH:
        why = "Carregou mais velocidade no meio da curva."
    else:
        why = ""

    # padrão de PERDA numa curva onde a volta ganhou tempo confunde: descarta
    loss_patterns = ("matou", "ainda passou mais lento", "herdada", "acelerou mais tarde", "Passou mais lento")
    if r["saldo"] < 0 and any(k in why for k in loss_patterns):
        why = ""

    # onde o tempo foi: entrada (até o ápice) x saída (depois do ápice)
    e, x, sal = r["entrada"], r["saida"], r["saldo"]
    if e > 0.02 and x < -0.02:
        phase = "Perdeu na entrada, mas ganhou mais na saída." if sal < 0 else "Perdeu na entrada e recuperou parte na saída."
    elif e < -0.02 and x > 0.02:
        phase = "Ganhou na entrada, mas perdeu mais na saída." if sal > 0 else "Ganhou na entrada e devolveu parte na saída."
    elif abs(e) >= abs(x):
        phase = f"O tempo foi {'perdido' if sal > 0 else 'ganho'} principalmente na entrada (até o ápice)."
    else:
        phase = f"O tempo foi {'perdido' if sal > 0 else 'ganho'} principalmente na saída (depois do ápice)."

    text = (", ".join(facts)[0].upper() + ", ".join(facts)[1:] + ".") if facts else ""
    return " ".join(p for p in (text, why, phase) if p)


def corner_comparison(comp, corners: list[Corner] | None = None) -> tuple[list[Corner], pd.DataFrame]:
    """
    Compara as duas voltas curva a curva.
    corners -> curvas fixas da pista (core/track.py); se None, detecta pela volta de referência.
    Retorna (curvas, tabela). 'saldo' > 0 = a volta comparada perdeu tempo na curva.
    """
    d = comp.data
    if corners is None:
        corners = detect_corners(d["dist_m"].to_numpy(), d["speed_ref"].to_numpy())
    rows = []
    for c in corners:
        m = {s: _phase_metrics(d, c, s) for s in ("ref", "cmp")}
        d0, da, d1 = _delta_at(d, c.start_m), _delta_at(d, c.apex_m), _delta_at(d, c.end_m)
        r = {
            "curva": c.label,
            "trecho (m)": f"{c.start_m:.0f}–{c.end_m:.0f}",
            "ápice (m)": round(c.apex_m),
            "saldo": d1 - d0,
            "entrada": da - d0,
            "saida": d1 - da,
            "freada ref/cmp (m)": f"{m['ref']['brake_m']:.0f} / {m['cmp']['brake_m']:.0f}",
            "mínima ref/cmp (km/h)": f"{m['ref']['min_kmh']:.1f} / {m['cmp']['min_kmh']:.1f}",
            "saída ref/cmp (km/h)": f"{m['ref']['exit_kmh']:.1f} / {m['cmp']['exit_kmh']:.1f}",
            "delta_inicio": d0,
        }
        r["leitura"] = _reading(r, m)
        off = line_offset(d, c.apex_m, c.direction)
        r["linha_m"] = off
        r["coach"] = coach_corner(c, m["ref"], m["cmp"], r["entrada"], r["saida"], off)
        r["m_ref"], r["m_cmp"] = m["ref"], m["cmp"]
        r["tipo"] = c.kind
        rows.append(r)
    return corners, pd.DataFrame(rows)


def headline(comp, table: pd.DataFrame, cmp_label: str | None = None, ref_label: str | None = None) -> list[str]:
    """Resumo em 2–4 frases para o topo da análise."""
    if table.empty:
        return []
    a = cmp_label or f"A volta {comp.cmp.number}"
    b = ref_label or f"a volta {comp.ref.number}"
    total = comp.final_delta_s
    lines = [f"{a} foi **{_n(abs(total), 3)} s {'mais lenta' if total > 0 else 'mais rápida'}** que {b}."]

    # ficou à frente em algum momento?
    d = comp.data
    if total > 0 and d["delta_s"].min() < -0.03:
        i = d["delta_s"].idxmin()
        lines.append(f"Chegou a estar **{_n(abs(d.at[i, 'delta_s']), 2)} s à frente** aos {d.at[i, 'dist_m']:.0f} m.")

    loss = table[table["saldo"] > NEUTRAL_S].sort_values("saldo", ascending=False)
    gain = table[table["saldo"] < -NEUTRAL_S].sort_values("saldo")
    if not loss.empty:
        top = loss.head(2)
        parts = [f"**{r.curva}** (+{_n(r.saldo, 2)} s)" for r in top.itertuples()]
        share = top["saldo"].sum() / total if total > 0 else 0
        extra = f", que somam {share:.0%} da diferença" if 0 < share <= 1.0 and total > 0 else ""
        lines.append("Onde mais perdeu: " + " e ".join(parts) + extra + ".")
    if not gain.empty:
        parts = [f"**{r.curva}** (−{_n(abs(r.saldo), 2)} s)" for r in gain.head(2).itertuples()]
        lines.append("Onde ganhou: " + " e ".join(parts) + ".")
    return lines
