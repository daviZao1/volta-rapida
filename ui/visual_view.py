"""
Telas da análise SÓ PELA IMAGEM (vídeo sem GPS). Tempos de volta, onde cada volta ganha/perde
(curva a curva, entrada e saída) e o vídeo lado a lado — sem velocidade (a imagem não dá km/h confiável).
"""
from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from config import settings as cfg
from core import visual_laps as V
from ui import theme as T
from ui.clip_player import clip_player
from ui.components import fmt_lap, html, kpi, kpi_row, n, section


@st.cache_data(show_spinner=False, max_entries=3)
def _analyze(stamp, payload_json: str):
    import json
    p = json.loads(payload_json)
    vs = V.analyze(p)
    _, fr, _ = V.decode(p)
    F = V.features(fr)
    top = sorted([l for l in vs.laps if l.status in ("valida", "lenta")], key=lambda l: l.time_s)[:cfg.TOP_LAPS_VIDEO]
    al = {}
    for l in top:
        if l.number != vs.best.number:
            al[(vs.best.number, l.number)] = V.align(F, vs.best, l, vs.t[0])
    return vs, F, top, al


def _pair(vs, F, al, a, b):
    k = (a.number, b.number)
    if k not in al:
        al[k] = V.align(F, a, b, vs.t[0])
    return al[k]


def _coach(row) -> str:
    c, tot, e, s = row["corner"], row["total"], row["entrada"], row["saida"]
    if abs(tot) < 0.05:
        return "Passagem igual à da referência."
    if tot < 0:
        return ("Essa passagem foi mais rápida — principalmente na " + ("entrada" if e < s else "saída")
                + ". Veja no vídeo o que mudou e repita.")
    if e >= s:
        return ("A perda está na <b>entrada</b> (da frenagem até o ápice): normalmente é frenagem antes da hora "
                "ou forte demais, ou tomada de curva cedo. No vídeo, compare onde cada volta começa a frear e por "
                "onde passa no ápice; tente frear mais perto da curva e soltar o freio progressivamente (trail braking).")
    return ("A perda está na <b>saída</b> (do ápice até a reta): normalmente é ápice cedo demais, linha que abre "
            "e obriga a aliviar, ou acelerador tarde. Mire o ápice um pouco mais tarde e volte a acelerar assim "
            "que o volante começar a abrir.")


def _clip(vs, a, b, ta, tb, row, key):
    T_ = ta[-1]
    t0, t1 = max(row["t0_a"], 0.0), min(row["t1_a"], T_)
    if t1 - t0 > 6:
        t1 = t0 + 6
    m = (ta >= t0) & (ta <= t1)
    xa = ta[m]
    xb = tb[m]
    if len(xa) < 3:
        return
    spec = {"a": {"label": f"V{a.number}" + (" melhor" if a.number == vs.best.number else ""), "color": "#C8F31D", "t0": round(a.start_s + xa[0], 3),
                  "dur": round(xa[-1] - xa[0], 3), "t": [round(float(x - xa[0]), 3) for x in xa], "v": [],
                  "d": [round(float(x), 3) for x in xa]},
            "b": {"label": f"V{b.number}", "color": "#22A6E0", "t0": round(b.start_s + xb[0], 3),
                  "dur": round(xb[-1] - xb[0], 3), "t": [round(float(x - xb[0]), 3) for x in xb], "v": [],
                  "d": [round(float(x), 3) for x in xa]},
            "apex": float(row["t_apex_a"]), "apex_tol": 0.25,
            "title": f"{row['corner'].label} · {row['corner'].kind}",
            "files": vs.files, "starts": vs.starts}
    clip_player(spec, key=key)


def render(payload: dict, payload_json: str):
    import os
    if os.environ.get("VR_DEBUG"):
        open("/tmp/last_vis.json", "w").write(payload_json)
    try:
        vs, F, top, al = _analyze(payload.get("stamp"), payload_json)
    except ValueError as e:
        st.error(f"Não consegui achar as voltas nesse vídeo ({e}). O vídeo precisa ter pelo menos 2 voltas "
                 "completas com a câmera presa no kart.")
        st.stop()
    if vs.best is None:
        st.error("Não encontrei voltas completas no vídeo.")
        st.stop()
    best = vs.best
    name = (vs.files or ["vídeo"])[0]

    html(f"""<div class="vr-strip"><div><div class="vr-title">{name}</div>
      <div class="vr-sub">🎞 Análise pela imagem · sem GPS no arquivo · tempos ±0,1 s</div></div>
      <div class="vr-chips"><span class="vr-tag">MELHOR <b>{fmt_lap(best.time_s)}</b></span>
      <span class="vr-tag">VOLTAS <b>{len(top)}/{len(vs.laps)}</b></span></div></div>""")
    html('<div class="vr-sub" style="margin:6px 0 12px">Esse vídeo não tem o GPS da câmera (normal em vídeo exportado '
         'do Quik/GoPro Player ou editado). A análise foi feita reconhecendo a pista pela imagem: tempos de volta, '
         'onde você ganha e perde tempo e o vídeo lado a lado. Para ver <b>velocidade, ponto de frenagem e traçado</b>, '
         'use o arquivo original do cartão (GX01….MP4) ou, se o vídeo mostra velocímetro na tela, a opção '
         '<i>Vídeo com velocímetro na tela</i>.</div>')

    rows = {}
    for l in top:
        if l.number == best.number:
            continue
        ta, tb = _pair(vs, F, al, best, l)
        rows[l.number] = V.corner_deltas(vs.corners, ta, tb)

    tab1, tab2, tab3 = st.tabs(["RESUMO", "CURVA A CURVA", "COMPARAR VOLTAS"])
    with tab1:
        times = [l.time_s for l in top]
        loss = {c.number: [r[i]["total"] for r in rows.values()] for i, c in enumerate(vs.corners)} if rows else {}
        ideal = best.time_s + sum(min(0.0, min(v)) for v in loss.values()) if loss else best.time_s
        worst = max(loss.items(), key=lambda kv: np.mean(kv[1]))[0] if loss else None
        kpi_row([kpi("Melhor volta", fmt_lap(best.time_s), f"V{best.number}"),
                 kpi("Volta ideal", fmt_lap(ideal), "melhor passagem em cada curva"),
                 kpi("Variação", f"±{n(float(np.std(times)), 2)} s", f"entre as {len(top)} melhores"),
                 kpi("Onde mais perde", f"C{worst}" if worst else "—",
                     f"+{n(float(np.mean(loss[worst])), 2)} s por volta" if worst else "")])
        section("As voltas analisadas", f"As {len(top)} voltas mais rápidas de {len(vs.laps)} encontradas no vídeo.")
        out = []
        for i, l in enumerate(top, 1):
            if l.number == best.number:
                note = "Referência: a volta mais rápida."
            else:
                rr = sorted(rows[l.number], key=lambda r: -r["total"])
                w = [f"<b>{r['corner'].label}</b> +{n(r['total'], 2)} s" for r in rr[:2] if r["total"] > 0.05]
                note = ("Perdeu em " + " e ".join(w) if w else "Perda espalhada pela volta") + "."
            out.append(f'<div style="display:flex;gap:12px;padding:8px 0;border-bottom:1px solid #1E232B">'
                       f'<span class="mono" style="width:22px;color:{T.MUTED}">{i}º</span><b style="width:38px">V{l.number}</b>'
                       f'<span class="mono" style="width:86px;color:{T.LIME if i == 1 else T.TEXT};font-weight:700">'
                       f'{fmt_lap(l.time_s)}</span><span class="mono" style="width:70px;color:{T.MUTED}">'
                       f'{"" if i == 1 else "+" + n(l.time_s - best.time_s, 2)}</span>'
                       f'<span style="flex:1;font-size:14px">{note}</span></div>')
        html('<div class="vr-card">' + "".join(out) + "</div>")
        fora = [l for l in vs.laps if l not in top]
        if fora:
            html('<div class="vr-sub" style="margin-top:6px">Fora da análise: ' + ", ".join(
                f"V{l.number} {fmt_lap(l.time_s)}" + (" (incompleta)" if l.status == "parcial" else "") for l in fora) + "</div>")

    with tab2:
        if not vs.corners or not rows:
            st.info("Preciso de pelo menos 2 voltas completas para comparar curva a curva.")
        else:
            cn = st.radio("Curva", [c.number for c in vs.corners], horizontal=True, key="vis_curva",
                          format_func=lambda k: f"C{k}")
            i = cn - 1
            c = vs.corners[i]
            section(f"{c.label} · {c.kind}", "Cada volta contra a melhor volta (V%d). Entrada = até o ápice · saída = do "
                    "ápice até metade da reta seguinte." % best.number)
            for ln, rr in sorted(rows.items(), key=lambda kv: -kv[1][i]["total"]):
                r = rr[i]
                cor = T.RED if r["total"] > 0.05 else (T.LIME if r["total"] < -0.05 else T.AMBER)
                with st.expander(f"V{ln}  ·  {'+' if r['total'] >= 0 else '−'}{n(abs(r['total']), 2)} s nesta curva"):
                    html(f'<div class="vr-card" style="border-left:3px solid {cor}">'
                         f'<div><span class="vr-eyebrow" style="color:{T.CYAN}">ENTRADA</span> '
                         f'{"perdeu" if r["entrada"] > 0 else "ganhou"} {n(abs(r["entrada"]), 2)} s</div>'
                         f'<div><span class="vr-eyebrow" style="color:{T.LIME}">SAÍDA</span> '
                         f'{"perdeu" if r["saida"] > 0 else "ganhou"} {n(abs(r["saida"]), 2)} s</div>'
                         f'<div style="margin-top:6px">→ {_coach(r)}</div></div>')
                    lap = next(l for l in vs.laps if l.number == ln)
                    ta, tb = _pair(vs, F, al, best, lap)
                    _clip(vs, best, lap, ta, tb, r, key=f"visc_{cn}_{ln}")

    with tab3:
        nums = [l.number for l in top]
        c1, c2 = st.columns(2)
        an = c1.selectbox("Volta de referência", nums, key="vis_a", format_func=lambda k: f"V{k} · {fmt_lap(next(l for l in top if l.number == k).time_s)}")
        bn = c2.selectbox("Comparar com", [k for k in nums if k != an], key="vis_b",
                          format_func=lambda k: f"V{k} · {fmt_lap(next(l for l in top if l.number == k).time_s)}")
        if bn is None:
            return
        a = next(l for l in top if l.number == an)
        b = next(l for l in top if l.number == bn)
        ta, tb = _pair(vs, F, al, a, b)
        d = tb - ta
        fig = go.Figure(go.Scatter(x=ta, y=d, mode="lines", line=dict(color=T.CYAN, width=2),
                                   hovertemplate="%{x:.1f} s da volta · %{y:+.2f} s<extra></extra>"))
        for c in vs.corners:
            fig.add_vrect(x0=c.start * ta[-1], x1=c.end * ta[-1], fillcolor="#ffffff", opacity=0.05, line_width=0)
            fig.add_annotation(x=c.apex * ta[-1], y=1.02, yref="paper", text=c.label, showarrow=False,
                               font=dict(size=11, color=T.MUTED))
        fig.add_hline(y=0, line=dict(color="#3a404b", width=1))
        fig.update_layout(height=260, margin=dict(l=10, r=10, t=24, b=10), paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", font=dict(color=T.TEXT),
                          xaxis=dict(title=f"tempo na V{an} (s)", gridcolor="#1E232B"),
                          yaxis=dict(title=f"V{bn} atrás (+) / à frente (−) s", gridcolor="#1E232B"))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        rr = V.corner_deltas(vs.corners, ta, tb)
        for r in sorted(rr, key=lambda r: -abs(r["total"])):
            if abs(r["total"]) < 0.05:
                continue
            cor = T.RED if r["total"] > 0 else T.LIME
            html(f'<div class="vr-card" style="margin-bottom:8px;border-left:3px solid {cor}">'
                 f'<b>{r["corner"].label}</b> · {r["corner"].kind} · V{bn} {"perdeu" if r["total"] > 0 else "ganhou"} '
                 f'<b class="mono">{n(abs(r["total"]), 2)} s</b> (entrada {n(r["entrada"], 2, True)} · saída '
                 f'{n(r["saida"], 2, True)})<div style="margin-top:6px;font-size:14px">→ {_coach(r)}</div></div>')
        cc = st.selectbox("Ver no vídeo, lado a lado", [r["corner"].number for r in rr], key="vis_clip",
                          format_func=lambda k: f"C{k}")
        r = rr[cc - 1]
        _clip(vs, a, b, ta, tb, r, key=f"vis_cmp_{an}_{bn}_{cc}")
