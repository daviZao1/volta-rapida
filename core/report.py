"""
Relatório de pilotagem: "onde errei, onde posso melhorar", em português, a partir dos números.

Tudo sai de regras fixas sobre os dados da própria sessão. A referência de "como fazer melhor"
é sempre o próprio piloto: a sua melhor passagem em cada curva (ele já mostrou que consegue).
Funciona igual para MyChron e GoPro.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core import insights


def _n(v, dec=2, sign=False):
    s = f"{v:+.{dec}f}" if sign else f"{v:.{dec}f}"
    return s.replace(".", ",")


def _lap(sec):
    m, s = divmod(sec, 60)
    return f"{int(m)}:{s:06.3f}"


@dataclass
class Corner:
    label: str
    loss: float                 # perda média por volta vs melhor passagem (s)
    worst: float
    best_lap: int
    diagnosis: str
    facts: list[str]
    advice: list[str]
    vs_best_lap: float


@dataclass
class Report:
    title: str
    summary: list[str]
    top: list[Corner]
    corners: pd.DataFrame
    braking: list[str]
    consistency: list[str]
    strengths: list[str]
    plan: list[str]
    notes: list[str] = field(default_factory=list)

    def to_markdown(self) -> str:
        out = [f"# {self.title}", "", "## Resumo", ""] + [f"- {s}" for s in self.summary]
        out += ["", "## Onde você mais perde tempo", ""]
        for i, c in enumerate(self.top, 1):
            out += [f"### {i}. {c.label} — {_n(c.loss, 3)} s por volta", "", f"**Diagnóstico:** {c.diagnosis}", ""]
            out += [f"- {f}" for f in c.facts] + ["", "**Como melhorar:**", ""] + [f"- {a}" for a in c.advice] + [""]
        cols = list(self.corners.columns)
        table = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        table += ["| " + " | ".join(str(v) for v in row) + " |" for row in self.corners.itertuples(index=False)]
        out += ["## Curva a curva", ""] + table + [""]
        out += ["## Frenagem", ""] + [f"- {s}" for s in self.braking]
        out += ["", "## Consistência", ""] + [f"- {s}" for s in self.consistency]
        out += ["", "## Pontos fortes", ""] + [f"- {s}" for s in self.strengths]
        out += ["", "## Plano para a próxima sessão", ""] + [f"{i}. {p}" for i, p in enumerate(self.plan, 1)]
        if self.notes:
            out += ["", "## Observações sobre os dados", ""] + [f"- {s}" for s in self.notes]
        return "\n".join(out)


def _advice(row: pd.Series, spread: float | None, ct: pd.DataFrame) -> tuple[str, list[str], list[str]]:
    """Diagnóstico + fatos + conselhos de uma curva (comparando as voltas com a melhor passagem)."""
    diag, _ = insights.diagnose(row, spread)
    bp = ct.iloc[0]                      # melhor passagem
    rest = ct.iloc[1:]
    facts = [f"Melhor passagem: V{int(bp['lap'])} ({_n(bp['time_s'], 3)} s no trecho). "
             f"A passagem mais lenta foi {_n(ct['vs_ideal_s'].max(), 3)} s pior."]
    if len(rest):
        d_min = bp["min_kmh"] - rest["min_kmh"].mean()
        d_brk = bp["brake_m"] - rest["brake_m"].mean()
        d_acc = bp["accel_m"] - rest["accel_m"].mean()
        d_exit = bp["exit_kmh"] - rest["exit_kmh"].mean()
        facts.append(f"Na melhor passagem a velocidade mínima foi {_n(bp['min_kmh'], 1)} km/h, "
                     f"{_n(d_min, 1, True)} km/h em relação à média das outras voltas.")
        facts.append(f"Frenagem em ~{bp['brake_m']:.0f} m ({_n(d_brk, 1, True)} m vs a média: + = mais tarde); "
                     f"aceleração em ~{bp['accel_m']:.0f} m ({_n(d_acc, 1, True)} m: − = mais cedo); "
                     f"saída {_n(d_exit, 1, True)} km/h.")
    if spread is not None:
        facts.append(f"O ponto de frenagem variou ±{_n(spread, 1)} m entre as voltas.")

    advice = []
    d_acc_m = float(bp["accel_m"] - rest["accel_m"].mean()) if len(rest) else 0.0
    d_exit_k = float(bp["exit_kmh"] - rest["exit_kmh"].mean()) if len(rest) else 0.0
    if spread is not None and spread >= insights.BRAKE_SPREAD_M:
        advice.append(f"Ponto de frenagem inconsistente (varia ±{_n(spread, 1)} m entre as voltas). Escolha uma "
                      f"referência fixa — zebra, placa, mudança no asfalto — perto de {bp['brake_m']:.0f} m da volta "
                      "e freie sempre nela. Primeiro consistência; depois atrase 1–2 m por volta.")
    if row["dif_frenagem_m"] <= -insights.EARLY_BRAKE_M:
        advice.append(f"Você freia em média {_n(abs(row['dif_frenagem_m']), 1)} m antes da sua melhor passagem: "
                      "está deixando tempo na reta. Atrase a frenagem aos poucos (2–3 m por volta) e solte o freio "
                      "de forma progressiva até o ápice (trail braking), carregando mais velocidade na tomada de curva.")
    if row["dif_aceleracao_m"] >= insights.LATE_ACCEL_M or row["dif_saida_kmh"] <= -insights.EXIT_KMH:
        advice.append(f"Retomada tardia: na melhor passagem você volta ao acelerador {_n(abs(d_acc_m), 0)} m antes e "
                      f"sai {_n(abs(d_exit_k), 1)} km/h mais rápido. Priorize a saída — ápice um pouco mais tarde, "
                      "volante abrindo cedo e acelerador cheio assim que o kart apontar para a reta: essa velocidade "
                      "se carrega pela reta inteira.")
    if row["dif_minima_kmh"] <= -insights.MIN_SPEED_KMH:
        advice.append(f"V-mín baixa: na melhor passagem você contorna a {_n(bp['min_kmh'], 0)} km/h. Menos pressão "
                      "de freio na entrada, volante mais suave (menos esterço = menos arrasto dos pneus) e deixe o "
                      "kart rolar até o ápice.")
    if not advice:
        advice.append("A diferença está espalhada pela curva: repita a linha da sua melhor passagem — mesmo ponto "
                      "de frenagem, mesma tomada, mesmo ápice — e foque em fazer igual volta após volta.")
    return diag, facts, advice


def build_report(ctx) -> Report:
    st, br, best = ctx.stats, ctx.braking, ctx.best
    summ = st.summary()
    rep = br.repeatability() if br else None
    spread = dict(zip(rep["corner"], rep["dispersao_m"])) if rep is not None else {}
    ideal = st.ideal_lap_s()
    comp = ctx.comparable
    times = np.array([l.lap_time_s for l in comp])
    src = ctx.session.metadata.raw.get("Source", ["MyChron"])[0]
    track = ctx.session.metadata.session or "Pista"

    summary = [
        f"Pista: **{track}** · fonte: **{src}** · {len(ctx.laps)} trechos de volta, {len(comp)} comparáveis "
        "(até 1 s da melhor).",
        f"Melhor volta: **{_lap(best.lap_time_s)}** (V{best.number}). Volta típica (mediana): {_lap(float(np.median(times)))}.",
        f"Volta ideal (melhor passagem de cada curva somada): **{_lap(ideal)}** — "
        f"{_n(best.lap_time_s - ideal, 3)} s mais rápida que a sua melhor volta.",
        f"Consistência: desvio-padrão de {_n(float(np.std(times)), 3)} s entre as voltas comparáveis.",
        insights.lead_sentence(float(np.median(times)), ideal, summ).replace("<b>", "**").replace("</b>", "**"),
    ]

    top = []
    for _, r in summ.head(3).iterrows():
        ct = st.corner_table(int(r["corner"]))
        diag, facts, advice = _advice(r, spread.get(r["corner"]), ct)
        top.append(Corner(r["curva"], float(r["perda_media_s"]), float(r["perda_max_s"]),
                          int(r["melhor_passagem_volta"]), diag, facts, advice, float(r["perda_vs_melhor_s"])))

    rows = []
    for _, r in summ.sort_values("corner").iterrows():
        d, _ = insights.diagnose(r, spread.get(r["corner"]))
        rows.append({"curva": r["curva"], "perda média (s)": _n(r["perda_media_s"], 3),
                     "melhor passagem": f"V{int(r['melhor_passagem_volta'])}",
                     "frenagem ± (m)": _n(spread.get(r["corner"], float("nan")), 1),
                     "leitura": d})
    corners = pd.DataFrame(rows)

    braking = []
    if br is not None:
        z = br.best_zones
        worst = rep.loc[rep["dispersao_m"].idxmax()]
        braking.append(f"Pico de desaceleração na melhor volta: {_n(float(z['peak_decel_g'].max()), 2)} g "
                       f"(na {z.loc[z['peak_decel_g'].idxmax(), 'curva']}).")
        braking.append(f"Pontos de frenagem variaram em média ±{_n(float(rep['dispersao_m'].mean()), 1)} m por curva; "
                       f"o menos regular foi a {worst['curva']} (±{_n(worst['dispersao_m'], 1)} m).")
        strong = z[z["trail_class"] == "Trail forte"]["curva"].tolist()
        if strong:
            braking.append("Frenagem combinada (freando já virando) forte em: " + ", ".join(strong) + ".")
        longz = z.loc[z["brake_dist_m"].idxmax()]
        braking.append(f"Maior zona de frenagem: {longz['curva']}, {longz['brake_dist_m']:.0f} m "
                       f"({longz['entry_kmh']:.0f} → {longz['min_kmh']:.0f} km/h).")

    lit = sum(1 for l in comp if l.lap_time_s - best.lap_time_s <= 0.5)
    consistency = [f"{lit} de {len(comp)} voltas comparáveis ficaram a até 0,5 s da melhor.",
                   "Voltas comparáveis: " + ", ".join(f"V{l.number} {_lap(l.lap_time_s)}" for l in comp) + "."]
    others = [l for l in ctx.laps if not l.include and l.status not in ("saida_box", "parcial")]
    if others:
        consistency.append(f"{len(others)} volta(s) ficaram fora da análise (anormais, box ou lentas): "
                           + ", ".join(f"V{l.number}" for l in others) + ".")

    strengths = []
    best_c = summ.iloc[-1]
    strengths.append(f"{best_c['curva']}: a curva mais regular (perda média de só {_n(best_c['perda_media_s'], 3)} s).")
    if rep is not None:
        steady = rep.loc[rep["dispersao_m"].idxmin()]
        strengths.append(f"{steady['curva']}: ponto de frenagem muito repetível (±{_n(steady['dispersao_m'], 1)} m).")
    gains = summ[summ["perda_vs_melhor_s"] < -0.02]
    if len(gains):
        strengths.append("Nas voltas comparáveis você costuma ser mais rápido que a sua melhor volta em: "
                         + ", ".join(gains["curva"]) + ".")

    plan = []
    for c in top[:2]:
        plan.append(f"**{c.label}** ({c.diagnosis.lower()}): {c.advice[0].split('. ')[0].rstrip('.')}.")
    plan.append(f"Mantenha o que funciona na {best_c['curva']} e busque 5 voltas seguidas a até 0,5 s da melhor.")

    notes = []
    if src == "GoPro":
        notes.append("Dados do GPS da câmera (10–18 Hz, precisão de 1–3 m): ótimos para comparar curvas e voltas; "
                     "diferenças de traçado menores que 2 m não são confiáveis. Sem RPM.")
    return Report(title=f"Relatório de pilotagem — {track}", summary=summary, top=top, corners=corners,
                  braking=braking, consistency=consistency, strengths=strengths, plan=plan, notes=notes)
