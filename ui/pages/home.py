"""RESUMO — a sessão em poucos segundos: quanto dá para ganhar e onde."""
import streamlit as st

from config import settings as cfg
from core import insights
from core.coach import (FOCUS_HELP, FOCUS_KEEP, FOCUS_LABEL, FOCUS_REPEAT, FOCUS_WORK,
                        build_coach)
from core.report import build_report
from viz.onepage import onepage_html
from ui import theme as T
from ui.components import fmt_lap, html, n, section
from viz.track_map import corner_highlight_map


def go_to_corner(cn: int):
    st.session_state["nav"] = "curvas"
    st.session_state["zona_curva"] = cn


def render(ctx):
    if not ctx.ready:
        st.warning(f"É preciso ter ao menos 2 voltas até {cfg.COMPARE_WINDOW_S:g} s da melhor volta para analisar.")
        return
    best, stats = ctx.best, ctx.stats
    ideal = stats.ideal_lap_s()
    rep = build_report(ctx)
    summ = stats.summary()
    coach = build_coach(ctx)

    # ---------- briefing para a próxima saída (o que o piloto lê ao descer do kart) ----------
    briefing(ctx, rep, coach, summ)

    # ---------- números principais ----------
    sc = coach.consistency
    sc_color = T.LIME if sc >= 70 else (T.AMBER if sc >= 55 else T.RED)
    html(f"""<div class="vr-tiles">
      <div class="vr-tile"><div class="lbl0">Melhor volta</div><div class="v big">{fmt_lap(best.lap_time_s)}</div>
        <div class="s">V{best.number}</div></div>
      <div class="vr-tile"><div class="lbl0">Volta ideal</div><div class="v">{fmt_lap(ideal)}</div>
        <div class="s">melhor passagem em cada curva</div></div>
      <div class="vr-tile"><div class="lbl0">Meta próxima sessão</div><div class="v c-amber">{fmt_lap(coach.target_s)}</div>
        <div class="s">−{n(best.lap_time_s - coach.target_s, 2)} s · metade do que já fez em pedaços</div></div>
      <div class="vr-tile"><div class="lbl0">Consistência</div>
        <div class="v" style="color:{sc_color}">{sc}<span style="font-size:15px;color:{T.MUTED}">/100</span></div>
        <div class="vr-meter"><i style="width:{sc}%;background:{sc_color}"></i></div>
        <div class="s">{coach.consistency_label}</div></div>
    </div>
    <div class="vr-sub">Volta teórica (melhores setores S1+S2+S3): <b class="mono">{fmt_lap(coach.theoretical_s)}</b>.
    Você já fez cada pedaço; falta juntar tudo na mesma volta.</div>""")

    # ---------- 3 coisas ----------
    section("Os 3 ajustes na pista", "Toque numa curva para ver o que está acontecendo nela.")
    cols = st.columns(3)
    items = insights.plan(summ, ctx.braking.repeatability() if ctx.braking else None)
    advice = {c.label: c for c in rep.top}
    for col, (i, it) in zip(cols, enumerate(items, 1)):
        with col.container(key=f"card_home{i}"):
            if it["kind"] == "work":
                c = advice.get(it["label"])
                html(f'<div class="vr-todo" style="border:none;padding:0"><div class="n">{i}</div>'
                     f'<div class="gain">+{n(it["gain"], 2)}s</div><div><div class="what">{it["label"]}</div>'
                     f'<div class="why">{it["diag"]}</div></div></div>'
                     f'<div class="vr-sub" style="margin-top:8px">{(c.advice[0] if c else "").split(". ")[0].rstrip(".")}.</div>')
            else:
                html(f'<div class="vr-todo" style="border:none;padding:0"><div class="n">{i}</div>'
                     f'<div class="keep">manter</div><div><div class="what">{it["label"]}</div>'
                     f'<div class="why">Sua curva mais regular</div></div></div>'
                     f'<div class="vr-sub" style="margin-top:8px">Continue fazendo igual: aqui você quase não perde tempo.</div>')
            st.button(f"Ver {it['label']} →", key=f"go_home{i}", on_click=go_to_corner, args=(it["corner"],),
                      width="stretch")

    # ---------- as voltas analisadas ----------
    laps_overview(ctx)

    # ---------- mapa de foco ----------
    if ctx.gps:
        section("Mapa de foco", "O papel de cada curva na próxima sessão.")
        st.plotly_chart(focus_map(ctx, coach.roles), width="stretch", theme=None,
                        config={"displayModeBar": False})
        html(focus_legend())

    # ---------- relatório de 1 página ----------
    st.write("")
    page = onepage_html(ctx, rep, coach)
    st.download_button("📄 Baixar relatório de 1 página", page.encode("utf-8"),
                       file_name=f"volta-rapida-{(ctx.session.metadata.session or 'sessao').replace(' ', '_')}.html",
                       mime="text/html", width="stretch", key="dl_onepage",
                       help="Abre em qualquer celular ou PC. Para PDF: abrir › Compartilhar/Imprimir › Salvar como PDF.")


def _next_label(ctx) -> str:
    video = ctx.session.metadata.raw.get("Source", [""])[0] == "GoPro"
    return "próxima bateria" if video else "próxima saída de pista"


_ACTIONS = (
    (("saída", "retomada", "acelera mais tarde"), "ápice um pouco mais tarde e acelerador cheio assim que o kart apontar para a reta"),
    (("inconsistente",), "escolha uma referência fixa (zebra, placa) e freie sempre nela"),
    (("cedo", "antes"), "atrase a frenagem 2–3 m por volta e solte o freio aos poucos até o ápice"),
    (("mínima", "v-mín", "meio"), "menos freio e volante mais suave para carregar velocidade no meio da curva"),
    (("varia",), "repita a mesma linha e o mesmo ponto de frenagem da sua melhor passagem"),
    (("tarde demais", "passou do ponto"), "freie um pouco antes, com o kart reto, e priorize a saída"),
)


def _short_action(diag: str, action: str) -> str:
    """Uma ação curta para o briefing (o texto completo continua em CURVAS)."""
    d = diag.lower()
    for keys, txt in _ACTIONS:
        if any(k in d for k in keys):
            return txt
    a = action.split(" — ")[0].split(": ")[0]
    return a if a else "repita a linha da sua melhor passagem"


def plan_lines(ctx, rep, summ):
    """As 3 ações da próxima sessão, em frases curtas (curva, o que fazer, quanto vale)."""
    items = insights.plan(summ, ctx.braking.repeatability() if ctx.braking else None)
    advice = {c.label: c for c in rep.top}
    out = []
    for it in items:
        if it["kind"] == "work":
            c = advice.get(it["label"])
            sents = [x.strip().rstrip(".") for x in (c.advice[0] if c else "").split(". ") if x.strip()]
            action = sents[1] if len(sents) > 1 else (sents[0] if sents else "")
            action = action[:1].lower() + action[1:] if action else ""
            diag = str(it["diag"]).rstrip(".")
            tip = f"{diag.replace(': ', ' (', 1) + (')' if ': ' in diag else '')} → {_short_action(diag, action)}"
            out.append((it["label"], tip[:1].upper() + tip[1:], it["gain"]))
        else:
            out.append((it["label"], "Mantenha → é sua curva mais regular, continue fazendo igual", 0.0))
    return out


def briefing(ctx, rep, coach, summ):
    """Cartão no topo: meta + 3 ajustes, pronto para mandar no WhatsApp (para você ou para o seu coach)."""
    import urllib.parse
    best = ctx.best
    lines = plan_lines(ctx, rep, summ)
    nxt = _next_label(ctx)
    items = "".join(
        f'<div style="display:flex;gap:10px;margin:6px 0;align-items:baseline">'
        f'<span class="mono" style="color:{T.LIME};font-weight:700;min-width:22px">{i}.</span>'
        f'<span><b>{lab}</b> — {tip}'
        + (f' <span class="mono" style="color:{T.AMBER}">(+{n(g, 2)} s)</span>' if g > 0 else "")
        + '</span></div>'
        for i, (lab, tip, g) in enumerate(lines, 1))
    html(f"""<div class="vr-card" style="border-left:4px solid {T.LIME};margin-bottom:14px">
      <div class="vr-eyebrow" style="color:{T.LIME}">Briefing para a {nxt}</div>
      <div style="font-size:19px;font-weight:700;margin:6px 0 4px">Meta: {fmt_lap(coach.target_s)}
        <span style="font-size:14px;color:{T.MUTED};font-weight:400"> · sua melhor foi {fmt_lap(best.lap_time_s)}</span></div>
      {items}
    </div>""")
    txt = (f"🏁 Volta Rápida — briefing para a {nxt}\n"
           f"Melhor volta: {fmt_lap(best.lap_time_s)} · meta: {fmt_lap(coach.target_s)}\n"
           + "\n".join(f"{i}. {lab}: {tip}" + (f" (+{n(g, 2)} s)" if g > 0 else "")
                       for i, (lab, tip, g) in enumerate(lines, 1)))
    st.link_button("📲 Mandar o briefing no WhatsApp", "https://wa.me/?text=" + urllib.parse.quote(txt),
                   width="stretch")


def laps_overview(ctx):
    """Ranking das voltas analisadas e, para cada uma, as 2 curvas onde mais perdeu para a melhor."""
    best = ctx.best
    laps = sorted([l for l in ctx.laps if l.include], key=lambda l: l.lap_time_s)
    out = [l for l in ctx.laps if not l.include]
    sub = (f"As {len(laps)} voltas mais rápidas entram na análise"
           + (f"; {len(out)} ficaram de fora (lentas, box ou incompletas)." if out else "."))
    section("As voltas analisadas", sub)
    loss = ctx.stats.loss_matrix()
    rows = []
    for i, l in enumerate(laps, 1):
        gap = l.lap_time_s - best.lap_time_s
        if l.number == best.number:
            note = "Referência: a volta mais rápida da sessão."
        elif l.number in loss.index:
            r = loss.loc[l.number].sort_values(ascending=False)
            worst = [f"<b>{k}</b> +{n(v, 2)} s" for k, v in r.head(2).items() if v > 0.03]
            gain = [f"{k} −{n(-v, 2)} s" for k, v in r.sort_values().head(1).items() if v < -0.03]
            note = ("Perdeu em " + " e ".join(worst) if worst else "Perda espalhada pela volta") + \
                   (f" · foi melhor em {gain[0]}" if gain else "") + "."
        else:
            note = ""
        col = T.LIME if i == 1 else (T.TEXT if gap < 0.5 else T.AMBER)
        rows.append(f'<div style="display:flex;gap:12px;align-items:baseline;padding:8px 0;border-bottom:1px solid #1E232B">'
                    f'<span class="mono" style="width:22px;color:{T.MUTED}">{i}º</span>'
                    f'<b style="width:38px">V{l.number}</b>'
                    f'<span class="mono" style="width:86px;color:{col};font-weight:700">{fmt_lap(l.lap_time_s)}</span>'
                    f'<span class="mono" style="width:70px;color:{T.MUTED}">{"" if i == 1 else "+" + n(gap, 2)}</span>'
                    f'<span style="flex:1;font-size:14px">{note}</span></div>')
    html('<div class="vr-card">' + "".join(rows) + "</div>")


ROLE_COLOR = {FOCUS_WORK: T.RED, FOCUS_REPEAT: T.AMBER, FOCUS_KEEP: T.LIME_DATA}


def focus_map(ctx, roles, height: int = 420):
    loss = ctx.stats.summary().set_index("corner")["perda_media_s"].to_dict()
    colors = {cn: ROLE_COLOR[r] for cn, r in roles.items()}
    notes = {cn: f"{FOCUS_LABEL[r]} +{n(loss[cn], 2)}s" for cn, r in roles.items() if r != FOCUS_KEEP}
    return corner_highlight_map(ctx.best_profile, ctx.corners, colors, height, notes)


def focus_legend() -> str:
    return '<div class="vr-legend">' + "".join(
        f'<span><i style="background:{ROLE_COLOR[k]}"></i><b>{FOCUS_LABEL[k]}</b> — {FOCUS_HELP[k]}</span>'
        for k in (FOCUS_WORK, FOCUS_REPEAT, FOCUS_KEEP)) + "</div>"
