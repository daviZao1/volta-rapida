"""
COMPARAR — uma volta contra outra: onde ganhou e onde perdeu tempo.
  · Na mesma sessão: qualquer volta contra a sua melhor.
  · Com outra sessão: outro dia, outro piloto, o seu coach (mesma pista).
"""
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from config import settings as cfg
from core import library
from ui import account
from core.compare import combined_best, compare_laps
from core.sections import corner_comparison, headline
from core.coach_text import gain_story
from ui.clip_view import corner_clip
from ui.cockpit_view import cockpit
from core.track import corners_for_profile, track_key
from ui import theme as T
from ui.components import fmt_date, fmt_lap, html, n
from ui.loaders import session_with_laps
from viz.charts import _base_layout
from viz.replay import replay_html
from ui.telemetry_panel import panel_data, telemetry_panel

SAMPLES = sorted(Path("data/samples").glob("*.csv"))


def _lap_label(l, best):
    return f"V{l.number} · {fmt_lap(l.lap_time_s)}" + ("  🏆" if l is best else f"  +{n(l.lap_time_s - best.lap_time_s)}")


def _other_session(ctx):
    """Escolhe o outro arquivo (biblioteca, exemplo ou upload). Retorna (sessão, voltas, melhor, nome) ou None."""
    opts = {}
    for e in library.entries(account.owner_id() if account.store() else None):
        if e["fonte"] == "MyChron" and e["arquivo"] != ctx.name:
            opts[f"lib:{e['id']}"] = (f"{e['piloto']} · {e['pista']} · {e['data']} · "
                                      f"{fmt_lap(e['melhor_s']) if e['melhor_s'] else '—'}")
    for p in SAMPLES:
        opts[f"smp:{p.name}"] = f"Exemplo · {p.stem}"
    opts["up"] = "📤 Enviar outro arquivo…"
    key = st.selectbox("Outra sessão", list(opts), format_func=opts.get, key="cmp_other_src")
    if key == "up":
        up = st.file_uploader("CSV do Race Studio da outra sessão (ex.: do seu coach)", type=["csv"], key="cmp_up")
        if up is None:
            return None
        src, name = up.getvalue(), up.name
    elif key.startswith("lib:"):
        p = library.path_of(key[4:])
        if not p or not p.exists():
            return None
        src, name = p.read_bytes(), opts[key]
    else:
        src, name = Path("data/samples") / key[4:], key[4:]
    s, laps, best = session_with_laps(src, name)
    if best is None:
        st.warning("Esse arquivo não tem voltas completas.")
        return None
    return s, laps, best, name


def _same_track(sa, sb) -> bool:
    if track_key(sa) == track_key(sb):
        return True
    try:
        a, b = sa.data, sb.data
        la, lo = float(a["lat"].median()), float(a["lon"].median())
        lb, lob = float(b["lat"].median()), float(b["lon"].median())
        return abs(la - lb) * 111_000 < 800 and abs(lo - lob) * 111_000 * np.cos(np.radians(la)) < 800
    except Exception:
        return False


def loss_bars(ctab, cmp_label):
    t = ctab.sort_values("saldo")
    colors = [T.RED if v > 0 else T.LIME_DATA for v in t["saldo"]]
    fig = go.Figure(go.Bar(x=t["saldo"], y=t["curva"], orientation="h", marker_color=colors,
                           text=[f"{'+' if v > 0 else ''}{v:.3f}".replace(".", ",") for v in t["saldo"]],
                           textposition="outside", hovertemplate="%{y}: %{x:+.3f} s<extra></extra>"))
    fig.add_vline(x=0, line_color="#4a515e")
    fig.update_xaxes(title_text=f"s · à direita = {cmp_label} perde")
    fig = _base_layout(fig, max(220, 34 * len(t) + 80))
    fig.update_layout(margin=dict(l=52, r=40, t=16, b=48), showlegend=False)
    return fig


def _is_video(ctx) -> bool:
    return ctx.session.metadata.raw.get("Source", [""])[0] == "GoPro"


def _stories(ctab, ref_label, cmp_label):
    out = {}
    for r in ctab.itertuples():
        out[r.curva] = gain_story(r.m_ref, r.m_cmp, r.entrada, r.saida, r.linha_m, ref_label, cmp_label)
    return out


def corner_focus(ctx, comp, ctab, corners, ref_lap, cmp_lap, ref_label, cmp_label, same_session):
    """
    O coração da análise de vídeo: UMA curva por vez — quem ganhou, como ganhou, o que fazer — e o vídeo
    das duas voltas lado a lado, com os avisos de FREIA / ÁPICE / ACELERA aparecendo em cima de cada uma.
    """
    st_ = _stories(ctab, ref_label, cmp_label)
    gap = comp.final_delta_s
    fast, slow = (ref_label, cmp_label) if gap > 0 else (cmp_label, ref_label)
    wins = ctab.assign(a=ctab["saldo"].abs()).sort_values("a", ascending=False)
    big = [r for r in wins.itertuples() if r.a >= 0.05][:3]
    if abs(gap) < 0.02:
        verdict = f"As duas voltas ficaram praticamente iguais."
    else:
        where = " e ".join(f"<b>{r.curva}</b>" for r in big[:2]) if big else "pequenos pedaços da volta"
        verdict = (f"A <b>{fast}</b> foi <b>{n(abs(gap), 2)} s</b> mais rápida que a {slow}. "
                   f"A diferença está principalmente na {where}.")
    html(f'<div class="vr-card" style="font-size:18px;line-height:1.45">{verdict}</div>')

    names = [c.label for c in corners]
    saldo = dict(zip(ctab["curva"], ctab["saldo"]))
    default = big[0].curva if big else names[0]
    if st.session_state.get("cmp_focus") not in names:
        st.session_state["cmp_focus"] = default

    def lab(k):
        v = saldo.get(k, 0.0)
        dot = "🔴" if v > 0.05 else ("🟢" if v < -0.05 else "⚪")
        return f"{dot} {k}"

    html('<div class="vr-sub" style="margin-top:10px">Escolha a curva · 🔴 a ' + cmp_label + ' perdeu tempo · '
         '🟢 a ' + cmp_label + ' ganhou · ⚪ igual</div>')
    cname = st.radio("Curva", names, horizontal=True, label_visibility="collapsed", key="cmp_focus",
                     format_func=lab)
    corner = next(c for c in corners if c.label == cname)
    stry = st_[cname]
    v = saldo.get(cname, 0.0)
    kind = f' <span style="color:#AEB6C2;font-size:18px">· {corner.kind}</span>' if corner.direction else ""
    head = (f"Passagem igual nas duas voltas" if abs(v) < 0.03 else stry["title"])
    col = T.LIME if abs(v) < 0.03 else (T.LIME if stry["fast"] == cmp_label else T.RED)
    html(f"""<div class="vr-card" style="border-left:4px solid {col}">
      <div style="font-family:{T.FONT_HEAD};font-size:28px;font-weight:700;font-style:italic">{cname}{kind}</div>
      <div style="font-size:20px;font-weight:700;margin:2px 0 10px;color:{col}">{head}</div>
      <div class="vr-eyebrow" style="margin-bottom:4px">Como a {stry['fast']} fez a diferença</div>
      {''.join(f'<div style="font-size:16px;margin:3px 0">✔ {x[0].upper() + x[1:]}.</div>' for x in stry['reasons'])}
      <div class="vr-eyebrow" style="margin:12px 0 4px;color:{T.LIME}">O que fazer na {stry['slow']}</div>
      {''.join(f'<div style="font-size:16px;margin:3px 0">→ {x}</div>' for x in stry['tips'])}
    </div>""")
    if same_session:
        corner_clip(ctx, comp, corner, ref_lap, cmp_lap, ref_label, cmp_label, key="focus", story=stry)

    others = [r for r in wins.itertuples() if r.curva != cname and r.a >= 0.05]
    if others:
        html('<div class="vr-section" style="font-size:20px">As outras curvas</div>')
        lines = []
        for r in others:
            sr = st_[r.curva]
            lines.append(f'<div style="padding:7px 0;border-bottom:1px solid #1E232B;font-size:15px">'
                         f'<b>{r.curva}</b> — {sr["title"]}: {sr["reasons"][0]}.</div>')
        html('<div class="vr-card">' + "".join(lines) + "</div>")


def render(ctx):
    full, best = ctx.comparable, ctx.best
    if best is None:
        st.warning("Sem voltas completas para comparar.")
        return
    mode = st.radio("Comparar com", ["Mesma sessão", "Outra sessão ou coach"],
                    horizontal=True, key="zona_cmp_mode")
    ref_s, cmp_s = ctx.session, None
    extra_n = []

    if mode == "Mesma sessão":
        if len(full) < 2:
            st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor.")
            return
        allv = sorted(full, key=lambda l: l.lap_time_s)
        c1, c2 = st.columns(2)
        ref_n = c1.selectbox("Volta de referência", [l.number for l in allv], key="cmp_ref",
                             format_func=lambda k: _lap_label(next(l for l in allv if l.number == k), best))
        ref_lap = next(l for l in allv if l.number == ref_n)
        others = [l for l in allv if l.number != ref_n]
        if st.session_state.get("cmp_simple") not in [l.number for l in others]:
            st.session_state.pop("cmp_simple", None)
        cmp_n = c2.selectbox("Comparar com", [l.number for l in others], format_func=lambda k: _lap_label(
                                 next(l for l in others if l.number == k), best), key="cmp_simple")
        cmp_lap = next(l for l in full if l.number == cmp_n)
        ref_label = f"V{ref_n} (melhor)" if ref_n == best.number else f"V{ref_n}"
        cmp_label = f"V{cmp_n}"
        rest = [l for l in others if l.number != cmp_n]
        extra_n = st.multiselect("Mais voltas no gráfico (opcional)", [l.number for l in rest], max_selections=2, placeholder="Escolher voltas",
                                 key="cmp_extra", format_func=lambda k: _lap_label(
                                     next(l for l in rest if l.number == k), best))
    else:
        other = _other_session(ctx)
        if other is None:
            st.info("Escolha ou envie a outra sessão. Funciona com qualquer arquivo da mesma pista — "
                    "o ideal é comparar com alguém mais rápido (seu coach, um colega).")
            return
        sb, laps_b, best_b, name_b = other
        if not _same_track(ctx.session, sb):
            st.error("As duas sessões parecem ser de pistas diferentes.")
            return
        who_a = ctx.session.metadata.racer or "Você"
        who_b = sb.metadata.racer or "Outra sessão"
        if who_a == who_b:
            da = fmt_date(ctx.session.metadata.date, ctx.session.metadata.time) or "A"
            db = fmt_date(sb.metadata.date, sb.metadata.time) or "B"
            if da == db:
                da, db = "A", "B"
            who_a, who_b = f"{who_a} · {da}", f"{who_b} · {db}"
        c1, c2, c3 = st.columns([1, 1, 0.35])
        valid_a = sorted([l for l in ctx.laps if l.include or not l.setup_only], key=lambda l: l.lap_time_s)
        valid_b = sorted([l for l in laps_b if not l.setup_only], key=lambda l: l.lap_time_s)
        na = c1.selectbox(f"Volta de {who_a}", [l.number for l in valid_a], key="cmpA",
                          format_func=lambda k: _lap_label(next(l for l in valid_a if l.number == k), best))
        nb = c2.selectbox(f"Volta de {who_b}", [l.number for l in valid_b], key="cmpB",
                          format_func=lambda k: _lap_label(next(l for l in valid_b if l.number == k), best_b))
        c3.write("")
        swap = c3.toggle("⇄ Inverter", key="cmp_swap", help="Troca quem é a referência.")
        lap_a = next(l for l in valid_a if l.number == na)
        lap_b = next(l for l in valid_b if l.number == nb)
        if not swap:   # referência = a mais rápida por padrão? não: referência = B (quem você quer copiar)
            ref_s, ref_lap, ref_label, cmp_s, cmp_lap, cmp_label = sb, lap_b, who_b, ctx.session, lap_a, who_a
        else:
            ref_s, ref_lap, ref_label, cmp_s, cmp_lap, cmp_label = ctx.session, lap_a, who_a, sb, lap_b, who_b

    comp = compare_laps(ref_s, ref_lap, cmp_lap, cmp_session=cmp_s)
    corners = corners_for_profile(ref_s, comp.data, None, save=False) if cmp_s is not None else \
        corners_for_profile(ctx.session, comp.data, ctx.best_profile)
    _, ctab = corner_comparison(comp, corners)
    comb = combined_best(comp, corners)
    gps = "lat_ref" in comp.data and "lat_cmp" in comp.data and comp.data["lat_ref"].abs().sum() > 0

    # ---------- resumo ----------
    gap = comp.final_delta_s
    gcol = T.RED if gap > 0 else T.LIME
    if not _is_video(ctx):
      html(f"""<div class="vr-tiles">
      <div class="vr-tile"><div class="lbl0" style="color:{T.LIME}">● {ref_label}</div><div class="v">{fmt_lap(ref_lap.lap_time_s)}</div>
        <div class="s">referência</div></div>
      <div class="vr-tile"><div class="lbl0" style="color:{T.CYAN}">● {cmp_label}</div><div class="v">{fmt_lap(cmp_lap.lap_time_s)}</div>
        <div class="s">comparada</div></div>
      <div class="vr-tile"><div class="lbl0">Diferença</div><div class="v" style="color:{gcol}">{'+' if gap > 0 else ''}{n(gap, 3)} s</div>
        <div class="s">{cmp_label} {'mais lenta' if gap > 0 else 'mais rápida'}</div></div>
      <div class="vr-tile"><div class="lbl0">Volta combinada</div><div class="v c-amber">{fmt_lap(comb['tempo_s'])}</div>
        <div class="s">o melhor trecho de cada uma</div></div>
    </div>""")
    same = cmp_s is None
    for line in ([] if _is_video(ctx) else headline(comp, ctab, None if same else f"A volta de {cmp_label}",
                         None if same else f"a de {ref_label}")):
        st.markdown("- " + line)

    video = _is_video(ctx)
    cock = video and cmp_s is None and bool(ctx.extras.get("clip"))
    names_t = (["Curva a curva"] + (["Cockpit ao vivo"] if cock else []) + ["Replay", "Telemetria"]) if video \
        else ["Telemetria", "Replay", "Curva a curva"]
    tabs_l = st.tabs(names_t)
    tabs = [tabs_l[names_t.index(k)] for k in ("Telemetria", "Replay", "Curva a curva")]
    if cock:
        with tabs_l[names_t.index("Cockpit ao vivo")]:
            html('<div class="vr-sub">As duas voltas inteiras, lado a lado. No modo <b>Mesmo ponto da pista</b>, '
                 f'o vídeo da {cmp_label} acompanha a {ref_label} metro a metro: dá para ver exatamente onde cada '
                 'uma freia, por onde passa e quando acelera. O comentário muda sozinho a cada curva.</div>')
            cockpit(ctx, comp, corners, ctab, ref_lap, cmp_lap, ref_label, cmp_label)
    cfg_plot = {"displayModeBar": False}
    with tabs[0]:
        comps, names, colors = [comp], [cmp_label], [T.CYAN]
        for k, color in zip(extra_n, ("#F0A422", "#C77DFF")):
            lap = next(l for l in ctx.laps if l.number == k)
            comps.append(compare_laps(ctx.session, ref_lap, lap))
            names.append(f"V{k}")
            colors.append(color)
        telemetry_panel(panel_data(ref_label, T.LIME, comps, names, colors, corners), key="tpanel")
    with tabs[1]:
        if gps:
            page, h = replay_html(comp.data, corners, ref_label, cmp_label)
            st.iframe(page, height=h)
            st.caption("As duas voltas andando juntas, cada uma no seu tempo real. ½× para ver os detalhes.")
        else:
            st.info("O replay precisa de GPS nas duas voltas.")
    with tabs[2]:
      if video:
        corner_focus(ctx, comp, ctab, corners, ref_lap, cmp_lap, ref_label, cmp_label, cmp_s is None)
      else:
        html('<div class="vr-sub">Curvas ordenadas pelo tempo que a volta comparada perdeu.</div>')
        st.plotly_chart(loss_bars(ctab, cmp_label), width="stretch", theme=None, config=cfg_plot)
        same_session = cmp_s is None
        for r in ctab.sort_values("saldo", ascending=False).itertuples():
            if abs(r.saldo) < 0.03:
                continue
            cor = T.RED if r.saldo > 0 else T.LIME
            verb = "perdeu" if r.saldo > 0 else "ganhou"
            c = r.coach
            tipo = f' <span style="color:#AEB6C2">· {r.tipo}</span>' if isinstance(r.tipo, str) and "à" in r.tipo else ""
            html(f'<div class="vr-card" style="margin-bottom:8px;border-left:3px solid {cor}">'
                 f'<b style="font-family:{T.FONT_HEAD};font-size:20px;font-style:italic">{r.curva}</b>{tipo} '
                 f'<span class="mono" style="color:{cor};font-weight:700">{cmp_label} {verb} {n(abs(r.saldo))} s</span>'
                 f'<div style="margin-top:6px"><span class="vr-eyebrow" style="color:{T.CYAN}">ENTRADA</span> {c["entrada"]}</div>'
                 f'<div><span class="vr-eyebrow" style="color:{T.AMBER}">ÁPICE</span> {c["apice"]}</div>'
                 f'<div><span class="vr-eyebrow" style="color:{T.LIME}">SAÍDA</span> {c["saida"]}</div>'
                 f'<div style="margin-top:6px;font-weight:600">→ {c["acao"]}</div></div>')
            if same_session:
                corner_clip(ctx, comp, next(k for k in corners if k.label == r.curva), ref_lap, cmp_lap,
                            ref_label, cmp_label, key="cmp")
