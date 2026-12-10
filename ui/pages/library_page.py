"""Minhas sessões — todos os arquivos já abertos, para reabrir ou comparar."""
import pandas as pd
import streamlit as st

from core import library
from ui import account
from ui.components import fmt_date, fmt_lap, html


def render(ctx=None):
    lib = library.entries(account.owner_id() if account.store() else None)
    html('<div class="vr-sub">Cada CSV que você abre fica guardado aqui. Para reabrir: menu lateral › '
         '<b>Minhas sessões</b>. Para comparar com outra sessão: aba <b>COMPARAR</b> › Outra sessão.</div>')
    if not lib:
        st.info("Nenhuma sessão guardada ainda.")
        return
    q = st.text_input("Buscar", placeholder="piloto, pista, data…", key="lib_q").strip().lower()
    rows = [e for e in lib if not q or q in " ".join(str(v) for v in e.values()).lower()]
    df = pd.DataFrame([{"piloto": e["piloto"], "pista": e["pista"], "data": fmt_date(e["data"], e["hora"]),
                        "melhor volta": fmt_lap(e["melhor_s"]) if e["melhor_s"] else "—", "voltas": e["voltas"],
                        "rótulo": e.get("rotulo", ""), "arquivo": e["arquivo"]} for e in rows])
    st.dataframe(df, hide_index=True, width="stretch", height=min(40 + 35 * len(df), 520))
    with st.expander("✏️ Editar ou apagar uma sessão"):
        fid = st.selectbox("Sessão", [e["id"] for e in rows], key="lib_edit",
                           format_func=lambda k: next(f"{e['piloto']} · {e['pista']} · {e['arquivo']}"
                                                      for e in rows if e["id"] == k))
        e = next(x for x in rows if x["id"] == fid)
        c1, c2 = st.columns(2)
        piloto = c1.text_input("Piloto", e["piloto"], key=f"lib_p_{fid}")
        rot = c2.text_input("Rótulo (ex.: treino livre, coach, chuva)", e.get("rotulo", ""), key=f"lib_r_{fid}")
        b1, b2 = st.columns(2)
        if b1.button("Salvar", key=f"lib_s_{fid}", width="stretch"):
            library.update(fid, piloto=piloto, rotulo=rot)
            st.rerun()
        if b2.button("🗑 Apagar sessão", key=f"lib_d_{fid}", width="stretch"):
            library.remove(fid)
            st.rerun()
