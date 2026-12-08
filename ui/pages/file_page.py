"""ARQUIVO — dados da sessão, mapeamento de colunas e validação do CSV."""
import streamlit as st

from core.column_map import CONFIRMED_MAP_PATH, save_confirmed_map
from core.importer import issues_frame, mapping_frame
from ui.components import fmt_date, html, kpi, kpi_row, n, section


def render_gopro(session):
    meta = session.metadata
    gps = session.raw
    kpi_row([
        kpi("Câmera", meta.racer or "GoPro", "telemetria GPMF"),
        kpi("Pista", meta.session or "—", "reconhecida pelo GPS" if meta.raw.get("track_key") else "nova"),
        kpi("Data", fmt_date(meta.date).split(", ")[-1] if meta.date else "—", fmt_date(meta.date, meta.time).split(", ")[0]),
        kpi("Duração", f"{n(meta.duration_s / 60, 1)} min" if meta.duration_s else "—", "de vídeo com GPS"),
        kpi("Voltas detectadas", str(max(len(meta.beacon_markers_s) - 1, 0)), "passagens pela linha"),
    ])
    section("Qualidade do GPS da câmera", "Fix 3D e DOP baixo = posição confiável. A HERO12 não tem GPS.")
    if len(gps):
        rate = len(gps) / max(gps["time_s"].iloc[-1] - gps["time_s"].iloc[0], 1)
        kpi_row([
            kpi("Taxa", f"{rate:.0f} Hz", "amostras de GPS por segundo"),
            kpi("Fix 3D", f"{(gps['fix'] >= 3).mean():.0%}", "do tempo"),
            kpi("DOP mediano", n(float(gps['dop'].median()), 1), "quanto menor, melhor (< 2 ótimo)"),
            kpi("Linha de chegada", (meta.raw.get("finish") or ["—"])[0].split(",")[2] + "°" if meta.raw.get("finish") else "—",
                "rumo da linha"),
        ])
    section("Validação")
    st.dataframe(issues_frame(session), hide_index=True, width="stretch")
    section("Prévia dos dados (20 Hz)")
    st.dataframe(session.data.head(200), width="stretch")


def render(session):
    if session.metadata.raw.get("Source", [""])[0] == "GoPro":
        render_gopro(session)
        return
    meta = session.metadata
    kpi_row([
        kpi("Sessão / pista", meta.session or "—", meta.racer or ""),
        kpi("Data", fmt_date(meta.date).split(", ")[-1] if meta.date else "—", fmt_date(meta.date, meta.time).split(", ")[0]),
        kpi("Taxa", f"{meta.sample_rate_hz:.0f} Hz" if meta.sample_rate_hz else "—", "amostragem"),
        kpi("Duração", f"{n(meta.duration_s / 60, 1)} min" if meta.duration_s else "—", "da sessão"),
        kpi("Voltas no cabeçalho", str(len(meta.beacon_markers_s) or "—"), "marcadores do MyChron"),
    ])

    section("Mapeamento de colunas", "Confira se cada canal do app aponta para a coluna certa do seu CSV.")
    options = [""] + list(session.raw.columns)
    edited = st.data_editor(
        mapping_frame(session),
        column_config={"coluna_no_csv": st.column_config.SelectboxColumn("coluna_no_csv", options=options)},
        disabled=["canal_padrao", "descricao", "unidade_no_csv", "unidade_app", "obrigatorio"],
        hide_index=True, width="stretch")
    c1, c2 = st.columns(2)
    if c1.button("Aplicar mapeamento"):
        st.session_state["mapping_override"] = {r.canal_padrao: (r.coluna_no_csv or None) for r in edited.itertuples()}
        st.rerun()
    if c2.button("Confirmar e salvar mapeamento"):
        final = {r.canal_padrao: (r.coluna_no_csv or None) for r in edited.itertuples()}
        save_confirmed_map(final)
        st.session_state["mapping_override"] = final
        st.success(f"Mapeamento salvo em {CONFIRMED_MAP_PATH}. Será usado nas próximas importações.")

    section("Validação")
    rep = issues_frame(session)
    n_err = int((rep["nível"] == "erro").sum())
    n_warn = int((rep["nível"] == "aviso").sum())
    if n_err:
        st.error(f"{n_err} erro(s): a análise não pode continuar até corrigir.")
    elif n_warn:
        st.warning(f"Arquivo utilizável, com {n_warn} aviso(s).")
    else:
        st.success("Arquivo OK.")
    st.dataframe(rep, hide_index=True, width="stretch")
    section("Prévia dos dados padronizados")
    st.dataframe(session.data.head(200), width="stretch")
