"""
Leitura de coach, curva a curva, comparando duas voltas na MESMA curva.

Divide a curva em três fases, como um coach faz na beira da pista:
  ENTRADA  ponto de frenagem, velocidade de chegada, quanto tempo perdeu/ganhou até o ápice
  ÁPICE    velocidade mínima (V-mín), onde ela acontece (ápice precoce/tardio) e a linha (aberta/fechada)
  SAÍDA    retomada do acelerador e velocidade de saída (que se arrasta pela reta seguinte)
e fecha com UMA ação objetiva para a próxima volta.
Números pequenos demais para o GPS medir com segurança não viram frase.
"""
from __future__ import annotations

import numpy as np

BRAKE_M = 3.0        # diferença de ponto de frenagem que vale comentar
SPEED_KMH = 1.5      # diferença de velocidade que vale comentar
APEX_M = 4.0         # ápice deslocado
LINE_M = 0.8         # linha mais aberta/fechada (precisão do GPS da câmera ~1 m)
ACCEL_M = 4.0        # retomada do acelerador


def _n(x: float, d: int = 1) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def _b(t: str) -> str:
    """**negrito** -> <b> (os textos vão dentro de HTML)."""
    import re
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)


def line_offset(d, apex_m: float, direction: str) -> float | None:
    """
    Distância lateral (m) entre as duas trajetórias no ápice. > 0 = a comparada passou MAIS ABERTA
    (mais longe da parte de dentro da curva); < 0 = mais fechada.
    """
    if not direction or "lat_cmp" not in d or not float(d["lat_cmp"].abs().sum()):
        return None
    i = int(np.argmin(np.abs(d["dist_m"].to_numpy() - apex_m)))
    j0, j1 = max(i - 2, 0), min(i + 2, len(d) - 1)
    lat0 = float(d["lat_ref"].iloc[i])
    kx = 111_320.0 * np.cos(np.radians(lat0))
    tx = (d["lon_ref"].iloc[j1] - d["lon_ref"].iloc[j0]) * kx
    ty = (d["lat_ref"].iloc[j1] - d["lat_ref"].iloc[j0]) * 111_320.0
    ox = (d["lon_cmp"].iloc[i] - d["lon_ref"].iloc[i]) * kx
    oy = (d["lat_cmp"].iloc[i] - d["lat_ref"].iloc[i]) * 111_320.0
    nrm = float(np.hypot(tx, ty)) or 1.0
    left = float((tx * oy - ty * ox) / nrm)          # > 0: comparada à esquerda da referência
    # curva à direita: o lado de dentro é a direita -> estar à esquerda = mais aberto
    return left if direction == "direita" else -left


def coach_corner(corner, ref: dict, cmp: dict, entrada_s: float, saida_s: float,
                 offset_m: float | None, ref_label: str = "volta de referência") -> dict:
    """Frases de coach por fase + ação. ref/cmp = métricas de core.sections.corner_metrics."""
    saldo = entrada_s + saida_s
    b = cmp["brake_m"] - ref["brake_m"]                  # > 0 freou depois
    v_in = cmp["entry_kmh"] - ref["entry_kmh"]
    v_min = cmp["min_kmh"] - ref["min_kmh"]
    apex = cmp["apex_m"] - ref["apex_m"]                 # > 0 ápice mais tarde
    acc = cmp["accel_m"] - ref["accel_m"]                # > 0 voltou a acelerar mais tarde
    v_out = cmp["exit_kmh"] - ref["exit_kmh"]

    ent = []
    if abs(b) >= BRAKE_M:
        ent.append(f"freou **{abs(b):.0f} m {'antes' if b < 0 else 'depois'}** do que na {ref_label}")
    if abs(v_in) >= SPEED_KMH:
        ent.append(f"chegou {_n(abs(v_in))} km/h {'mais rápido' if v_in > 0 else 'mais lento'} na freada")
    ent_txt = ("; ".join(ent) + f" — {'perdeu' if entrada_s > 0 else 'ganhou'} {_n(abs(entrada_s), 2)} s até o ápice."
               if ent else f"Mesma referência de frenagem; {'perdeu' if entrada_s > 0 else 'ganhou'} "
                           f"{_n(abs(entrada_s), 2)} s até o ápice.")

    mid = []
    if abs(v_min) >= SPEED_KMH:
        mid.append(f"V-mín de **{_n(cmp['min_kmh'])} km/h** contra {_n(ref['min_kmh'])} km/h")
    if APEX_M <= abs(apex) <= 15:      # mais que isso é o "outro ápice" de uma curva longa, não um erro
        mid.append(f"ápice {abs(apex):.0f} m {'mais tarde (ápice tardio)' if apex > 0 else 'mais cedo (ápice precoce)'}")
    if offset_m is not None and abs(offset_m) >= LINE_M:
        mid.append(f"linha {_n(abs(offset_m))} m {'mais aberta' if offset_m > 0 else 'mais fechada'} no ápice")
    mid_txt = ("; ".join(mid) + ".") if mid else "Mesma velocidade mínima e mesmo ápice."

    out = []
    if ACCEL_M <= abs(acc) <= 15:
        out.append(f"retomou o acelerador {abs(acc):.0f} m {'mais tarde' if acc > 0 else 'mais cedo'}")
    if abs(v_out) >= SPEED_KMH:
        out.append(f"saiu **{_n(abs(v_out))} km/h {'mais rápido' if v_out > 0 else 'mais lento'}**")
    out_txt = ("; ".join(out) + f" — {'perdeu' if saida_s > 0 else 'ganhou'} {_n(abs(saida_s), 2)} s da saída até a reta."
               if out else f"Saída igual; {'perdeu' if saida_s > 0 else 'ganhou'} {_n(abs(saida_s), 2)} s depois do ápice.")

    # ---- ação: o que mais pesou
    if abs(saldo) < 0.03:
        action = "Curva praticamente igual: mantenha essa referência."
    elif saldo < 0:
        action = "Essa passagem foi melhor: guarde essa referência e repita."
        if b < -BRAKE_M and v_min > SPEED_KMH:
            action = ("Freou antes, mas carregou mais V-mín e saiu mais forte: aqui vale 'entrar devagar para sair "
                      "rápido'. Repita esse ponto de frenagem.")
        elif b > BRAKE_M and v_min >= 0:
            action = "Frenagem mais tarde sem perder V-mín: esse é o novo ponto de referência dessa curva."
    elif b < -BRAKE_M and v_min <= SPEED_KMH:
        action = (f"Leve a frenagem para frente: comece a frear uns {max(2, min(abs(b) / 2, 5)):.0f} m mais perto da "
                  "curva, solte o freio progressivamente até o ápice (trail braking) e carregue mais velocidade "
                  "para a retomada.")
    elif b > BRAKE_M and v_min < -SPEED_KMH:
        action = ("Você freou tarde demais e 'matou' a curva: freie um pouco antes, com o kart reto, e deixe ele "
                  "rolar até o ápice. Entrar devagar para sair rápido rende mais que frear no limite.")
    elif v_min < -SPEED_KMH and APEX_M < apex <= 15:
        action = ("Ápice tardio com V-mín baixa: tome a curva um pouco antes e mire o ápice mais cedo, para "
                  "abrir a saída e acelerar antes.")
    elif v_min < -SPEED_KMH and -15 <= apex < -APEX_M:
        action = ("Ápice precoce: você vira cedo, a trajetória abre na saída e precisa aliviar. Segure a tomada "
                  "de curva um pouco mais e mire o ápice mais para dentro e mais tarde.")
    elif ACCEL_M < acc <= 15 or v_out < -SPEED_KMH:
        action = ("A perda está na saída: retome o acelerador mais cedo, assim que o volante começar a abrir, "
                  "usando toda a largura da pista na saída.")
    elif v_min < -SPEED_KMH:
        action = ("Carregue mais velocidade no meio da curva: menos freio na entrada e volante mais suave "
                  "(menos esterço = menos arrasto dos pneus).")
    elif offset_m is not None and offset_m > LINE_M:
        action = "Linha aberta: aproxime o kart da zebra de dentro no ápice para encurtar a curva."
    else:
        action = "Pequena perda espalhada pela curva: repita a linha da melhor passagem com o mesmo ponto de frenagem."
    ent_txt, mid_txt, out_txt = (_b(x) for x in (ent_txt, mid_txt, out_txt))
    return {"entrada": ent_txt[0].upper() + ent_txt[1:], "apice": mid_txt[0].upper() + mid_txt[1:],
            "saida": out_txt[0].upper() + out_txt[1:], "acao": action}


def gain_story(ref: dict, cmp: dict, entrada_s: float, saida_s: float, offset_m: float | None,
               ref_label: str, cmp_label: str) -> dict:
    """
    A curva contada do jeito de um coach: QUEM foi mais rápido aqui, COMO ganhou (2–3 motivos, cada um
    com o número que prova) e O QUE a outra volta tem que fazer. Os números aparecem só como prova.
    ref/cmp = métricas de corner_metrics; entrada_s/saida_s = tempo que a comparada perdeu (+) ou ganhou (−).
    """
    saldo = entrada_s + saida_s
    fast_is_ref = saldo >= 0
    F, S = (ref, cmp) if fast_is_ref else (cmp, ref)          # F = passagem mais rápida, S = mais lenta
    fl, sl = (ref_label, cmp_label) if fast_is_ref else (cmp_label, ref_label)
    sign = 1 if fast_is_ref else -1
    e, s = sign * entrada_s, sign * saida_s                    # quanto a mais rápida ganhou em cada fase
    b = F["brake_m"] - S["brake_m"]                            # > 0: a mais rápida freou depois
    vin = F["entry_kmh"] - S["entry_kmh"]
    vmin = F["min_kmh"] - S["min_kmh"]
    acc = S["accel_m"] - F["accel_m"]                          # > 0: a mais rápida acelerou antes
    vout = F["exit_kmh"] - S["exit_kmh"]
    off = (offset_m * (-sign)) if offset_m is not None else None  # > 0: a mais LENTA passou mais aberta

    why = []      # (peso, frase)
    if b >= BRAKE_M:
        why.append((e, f"freou <b>{b:.0f} m mais tarde</b>, ficando mais tempo acelerado na reta"))
    elif b <= -BRAKE_M and vmin >= SPEED_KMH:
        why.append((e, f"freou {abs(b):.0f} m antes, mas entrou com calma e levou <b>{_n(vmin)} km/h a mais</b> "
                       "no meio da curva — entrou devagar para sair rápido"))
    if vin >= SPEED_KMH and b < BRAKE_M:
        why.append((e * 0.6, f"chegou na freada <b>{_n(vin)} km/h mais rápido</b>"))
    if vmin >= SPEED_KMH and not (b <= -BRAKE_M):
        why.append((e + s * 0.5, f"carregou <b>{_n(vmin)} km/h a mais</b> no meio da curva"))
    if ACCEL_M <= acc <= 15:
        why.append((s, f"voltou a acelerar <b>{acc:.0f} m antes</b>"))
    if vout >= SPEED_KMH:
        why.append((s, f"saiu <b>{_n(vout)} km/h mais rápido</b> para a reta"))
    if off is not None and off >= LINE_M:
        why.append((0.03, f"fez a curva mais fechada, {_n(off)} m mais perto da zebra no ápice (caminho mais curto)"))
    explained_e = any(k in w[1] for w in why for k in ("freou", "chegou na freada"))
    explained_s = any(k in w[1] for w in why for k in ("acelerar", "saiu"))
    if e >= 0.06 and not explained_e:
        why.append((e, f"foi mais rápida <b>da freada até o ápice</b> (ganhou {_n(e, 2)} s só nesse pedaço): "
                       "freada mais curta e kart rolando mais solto na tomada de curva"))
    if s >= 0.06 and not explained_s:
        why.append((s, f"foi mais rápida <b>do ápice até a reta</b> (ganhou {_n(s, 2)} s nesse pedaço): "
                       "retomada mais limpa, sem aliviar o acelerador"))
    why.sort(key=lambda w: -w[0])
    reasons = [w[1] for w in why[:3]]
    phase = "na entrada" if e >= s else "na saída"
    if not reasons:
        reasons = [f"a diferença foi pequena e espalhada pela curva, um pouco mais {phase}"]

    # o que a volta mais lenta precisa fazer
    tips = []
    if b >= BRAKE_M:
        tips.append(f"Leve o ponto de frenagem {max(2, min(round(b), 8)):.0f} m para frente e solte o freio "
                    "aos poucos até o ápice (trail braking).")
    if vmin >= SPEED_KMH and b > -BRAKE_M:
        tips.append("Use menos freio e menos volante no meio da curva para o kart rolar mais solto.")
    if b <= -BRAKE_M and vmin >= SPEED_KMH:
        tips.append("Você está chegando forte demais: freie um pouco antes, com o kart reto, e priorize a saída.")
    if ACCEL_M <= acc <= 15 or vout >= SPEED_KMH:
        tips.append("Pense na saída: ápice um pouco mais tarde e acelerador cheio assim que o volante começar a abrir.")
    if off is not None and off >= LINE_M and len(tips) < 2:
        tips.append("Feche mais a linha: mire a zebra de dentro no ápice.")
    if not tips and e >= 0.06 and e >= s:
        tips.append("Na entrada: freie mais curto e mais forte, com o kart reto, e vá soltando o freio enquanto "
                    "vira o volante. Assista no vídeo onde a outra volta começa a virar.")
    if not tips and s >= 0.06:
        tips.append("Na saída: evite aliviar o acelerador depois do ápice — abra o volante e use a pista toda.")
    if not tips:
        tips.append(f"Repita a passagem da {fl}: mesma referência de frenagem e mesma linha.")
    return {"fast": fl, "slow": sl, "gain": abs(saldo), "phase": phase,
            "title": f"{fl} ganhou {_n(abs(saldo), 2)} s aqui",
            "reasons": reasons, "tips": tips[:2],
            "events": {"ref": {"brake_m": ref["brake_m"], "apex_m": ref["apex_m"], "accel_m": ref["accel_m"]},
                       "cmp": {"brake_m": cmp["brake_m"], "apex_m": cmp["apex_m"], "accel_m": cmp["accel_m"]}},
            "callouts": _callouts(b, vmin, acc, vout, fl, sl)}


def _callouts(b, vmin, acc, vout, fl, sl) -> list[str]:
    """Frases curtas para aparecer EM CIMA do vídeo."""
    out = []
    if b >= BRAKE_M:
        out.append(f"{sl} freia {b:.0f} m antes")
    if vmin >= SPEED_KMH:
        out.append(f"{fl} +{_n(vmin, 0)} km/h no meio")
    if ACCEL_M <= acc <= 15:
        out.append(f"{fl} acelera {acc:.0f} m antes")
    if vout >= SPEED_KMH:
        out.append(f"{fl} sai +{_n(vout, 0)} km/h")
    return out
