"""VOLTAS — registro, anotações do piloto, mapa de calor e perda de tempo."""
import pandas as pd
import streamlit as st

from config import settings as cfg
from core.laps import lap_data, laps_frame
from core.models import STATUS_LABEL
from core.notes import AJUSTES, EIXOS, MOTIVOS, LapNote, save_notes
from ui import theme as T
from ui.components import fmt_lap, html, kpi, kpi_row, n, section
from viz.charts import corner_loss_bars, lap_times_chart


def _note_form(ctx, lap, setup_mode: bool):
    notes = ctx.notes
    note = notes.get(lap.number, LapNote(lap=lap.number))
    done = "✅ " if lap.number in notes else "📝 "
    with st.expander(f"{done}Volta {lap.number} · {fmt_lap(lap.lap_time_s)} · {STATUS_LABEL[lap.status]}",
                     expanded=lap.number not in notes):
        if lap.reason:
            st.caption(lap.reason)
        with st.form(f"note_{lap.number}"):
            motivos = st.multiselect("O que aconteceu", MOTIVOS, default=[m for m in note.motivos if m in MOTIVOS],
                                     placeholder="Escolher")
            ajustes, eixo, antes, depois, incluir = note.ajustes, note.pressao_eixo, None, None, False
            if setup_mode:
                ajustes = st.multiselect("Ajustes feitos no kart", AJUSTES, placeholder="Escolher",
                                         default=[a for a in note.ajustes if a in AJUSTES])
                c1, c2, c3 = st.columns(3)
                eixo = c1.selectbox("Pressão — quais pneus", EIXOS, index=EIXOS.index(note.pressao_eixo))
                antes = c2.number_input("Pressão antes (psi)", min_value=0.0, max_value=40.0, step=0.5,
                                        value=note.pressao_antes_psi, placeholder="ex.: 15")
                depois = c3.number_input("Pressão depois (psi)", min_value=0.0, max_value=40.0, step=0.5,
                                         value=note.pressao_depois_psi, placeholder="ex.: 13")
            texto = st.text_area("Detalhes", value=note.texto,
                                 placeholder="ex.: amoleci o banco e calibrei para 13 psi" if setup_mode
                                 else "ex.: peguei tráfego na curva 1")
            if not setup_mode:
                incluir = st.checkbox("Foi uma volta limpa: incluir na comparação", value=note.incluir_na_analise)
            if st.form_submit_button("Salvar"):
                notes[lap.number] = LapNote(lap.number, motivos, list(ajustes), eixo, antes, depois, texto, incluir)
                save_notes(ctx.name, notes)
                st.rerun()


def render(ctx):
    laps, best = ctx.laps, ctx.best
    abnormal = [l for l in laps if not l.include and not l.setup_only]
    setup = [l for l in laps if l.setup_only and l.status not in ("saida_box", "parcial")]

    t_log, t_notes, t_heat, t_loss = st.tabs(["Registro", f"Anotações ({len(abnormal) + len(setup)})",
                                              "Mapa de calor", "Perda de tempo"])

    # ---------------- registro ----------------
    with t_log:
        c1, c2, c3 = st.columns([1.2, 1.4, 1])
        with c1:
            html(f'<div class="vr-eyebrow">Sua volta ideal</div>'
                 f'<div class="mono c-lime" style="font-size:46px;font-weight:700">'
                 f'{fmt_lap(ctx.stats.ideal_lap_s()) if ctx.ready else "—"}</div>')
        with c2:
            html(f'<div class="vr-eyebrow">Melhor volta</div>'
                 f'<div class="mono" style="font-size:28px;font-weight:700">{fmt_lap(best.lap_time_s)} · V{best.number}</div>')
        with c3:
            if ctx.ready:
                html(f'<div class="vr-eyebrow" style="text-align:right">Diferença · por curvas</div>'
                     f'<div class="mono c-amber" style="font-size:28px;font-weight:700;text-align:right">'
                     f'+{n(best.lap_time_s - ctx.stats.ideal_lap_s())}s</div>')
        st.plotly_chart(lap_times_chart(laps), width="stretch", theme=None, config={"displayModeBar": False})

        rows = []
        for l in laps:
            d = lap_data(ctx.session, l)
            rows.append({"volta": f"V{l.number}" + (" 🏆" if l is best else ""),
                         "tempo": fmt_lap(l.lap_time_s),
                         "dif. melhor (s)": (l.lap_time_s - best.lap_time_s) if l.status not in ("saida_box", "parcial") else float("nan"),
                         "situação": STATUS_LABEL[l.status],
                         "vel. média (km/h)": float(d["speed_kmh"].mean()),
                         "RPM médio": float(d["rpm"].mean()) if "rpm" in d else None,
                         "stint": l.stint,
                         "anotação": ctx.notes[l.number].summary() if l.number in ctx.notes else ""})
        df = pd.DataFrame(rows)
        st.dataframe(df.style.format({"dif. melhor (s)": "{:+.3f}", "vel. média (km/h)": "{:.1f}",
                                      "RPM médio": "{:,.0f}"}, decimal=",", thousands=".", na_rep="—"),
                     hide_index=True, width="stretch", height=min(40 + 35 * len(df), 980))

    # ---------------- anotações ----------------
    with t_notes:
        section("Voltas +1 s da melhor — o que aconteceu?",
                f"Voltas normais, mas mais de {cfg.COMPARE_WINDOW_S:g} s acima da melhor. Ficam fora da comparação.")
        for lap in abnormal:
            _note_form(ctx, lap, setup_mode=False)
        if not abnormal:
            st.caption("Nenhuma.")
        section("Box, corte de pista e voltas muito lentas — registre ajustes",
                "Essas voltas nunca entram na análise. Servem para registrar ajustes e calibragem. "
                "Ajustes abrem um novo stint.")
        for lap in setup:
            _note_form(ctx, lap, setup_mode=True)

    # ---------------- mapa de calor ----------------
    with t_heat:
        if not ctx.ready:
            st.info("É preciso ter ao menos 2 voltas comparáveis.")
        else:
            section("Tempo perdido em cada curva, volta a volta",
                    f"Contra a melhor volta (V{best.number}). Vermelho = perdeu, verde = ganhou.")
            mat = ctx.stats.loss_matrix()
            lap_by_n = {l.number: l for l in laps}
            mat.index = [f"V{i}" + (" 🏆" if i == best.number else "") for i in mat.index]
            mat["volta"] = [fmt_lap(lap_by_n[int(i.split()[0][1:])].lap_time_s) for i in mat.index]
            cols = [c.label for c in ctx.stats.corners]

            def _cell(v):
                if not isinstance(v, float) or abs(v) < 0.03:
                    return f"color: {T.DIM}"
                a = min(abs(v) / 0.25, 1.0)
                return (f"background-color: rgba(239,78,63,{0.15 + 0.55 * a:.2f})" if v > 0
                        else f"background-color: rgba(163,204,28,{0.15 + 0.45 * a:.2f}); color:#0B0D10")

            st.dataframe(mat.style.format("{:+.2f}", subset=cols, decimal=",").map(_cell, subset=cols),
                         width="stretch")

    # ---------------- perda de tempo ----------------
    with t_loss:
        if ctx.ready:
            section("Perda média por curva", "Quanto cada volta comparável perde, em média, contra a melhor "
                                            "passagem do piloto em cada curva.")
            st.plotly_chart(corner_loss_bars(ctx.stats.summary()), width="stretch", theme=None,
                            config={"displayModeBar": False})
