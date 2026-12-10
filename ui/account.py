"""
Conta, planos e a trava de análises na interface.

- account_box(): no menu lateral (entrar / criar conta / saldo de análises).
- gate(hash, label): chamado antes de analisar um arquivo NOVO. Sem conta -> pede cadastro;
  sem saldo -> mostra os planos. Exemplos nunca passam por aqui (são livres).
- account_page(): Minha conta (plano, histórico, sair, apagar conta).
"""
from __future__ import annotations

import streamlit as st

from config import settings as cfg
from config.plans import FREE_CREDITS, PLANS
from core.access import AccessError, make_store
from ui import theme as T
from ui.components import html


def _secrets() -> dict:
    try:
        return dict(st.secrets)
    except Exception:
        return {}


def mode() -> str:
    return str(_secrets().get("ACCESS_MODE", cfg.ACCESS_MODE)).lower()


@st.cache_resource
def _store(m: str):
    return make_store(m, _secrets())


def store():
    return _store(mode()) if mode() != "off" else None


def user() -> dict | None:
    return st.session_state.get("user")


def owner_id() -> str:
    u = user()
    return u["id"] if u else ""


def _money(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _status_line(acc: dict) -> str:
    if acc["unlimited"]:
        plan = PLANS.get(acc["plan"], {}).get("name", acc["plan"])
        return f"Plano <b>{plan}</b> · ilimitado até {acc['expires_at'].strftime('%d/%m/%Y')}"
    c = acc["credits"]
    return f"<b>{c}</b> análise{'s' if c != 1 else ''} restante{'s' if c != 1 else ''}"


def login_form(key: str, compact: bool = False, signup_first: bool = False):
    s = store()
    if signup_first:
        tab_up, tab_in = st.tabs(["Criar conta grátis", "Já tenho conta"])
    else:
        tab_in, tab_up = st.tabs(["Entrar", "Criar conta grátis"])
    with tab_in:
        with st.form(f"in_{key}", border=False):
            e = st.text_input("E-mail", key=f"in_e_{key}")
            p = st.text_input("Senha", type="password", key=f"in_p_{key}")
            if st.form_submit_button("Entrar", width="stretch", type="primary"):
                try:
                    st.session_state["user"] = s.sign_in(e, p)
                    st.rerun()
                except AccessError as err:
                    st.error(str(err))
    with tab_up:
        with st.form(f"up_{key}", border=False):
            nm = st.text_input("Seu nome", key=f"up_n_{key}")
            e = st.text_input("E-mail", key=f"up_e_{key}")
            p = st.text_input("Senha (mínimo 8 caracteres)", type="password", key=f"up_p_{key}")
            ok = st.checkbox("Li e aceito os termos de uso e a política de privacidade", key=f"up_t_{key}")
            if st.form_submit_button(f"Criar conta e ganhar {FREE_CREDITS} análises", width="stretch",
                                     type="primary"):
                if not ok:
                    st.error("Para criar a conta, aceite os termos.")
                else:
                    try:
                        st.session_state["user"] = s.sign_up(e, p, nm)
                        st.rerun()
                    except AccessError as err:
                        st.error(str(err))


def button_label() -> str:
    if store() is None:
        return "👤 Conta"
    u = user()
    if u is None:
        return "👤 Entrar"
    try:
        acc = store().access(u)
        left = "ilimitado" if acc["unlimited"] else f"{acc['credits']} análise{'s' if acc['credits'] != 1 else ''}"
    except AccessError:
        left = ""
    first = (u.get("name") or u["email"]).split()[0].split("@")[0]
    return f"👤 {first} · {left}" if left else f"👤 {first}"


def account_box():
    """Conteúdo do botão de conta (canto superior direito)."""
    if store() is None:
        st.caption("Contas desligadas neste servidor.")
        return
    u = user()
    if u is None:
        st.caption(f"Conta grátis com {FREE_CREDITS} análises. Os exemplos são livres, sem conta.")
        login_form("side", compact=True)
    else:
        try:
            acc = store().access(u)
        except AccessError:
            st.session_state.pop("user", None)
            st.rerun()
        html(f"""<div class="vr-card" style="margin-top:8px">
          <div class="vr-eyebrow">Conta</div>
          <div style="font-size:14px;margin-top:2px">{u.get('name') or u['email']}</div>
          <div style="font-size:13px;color:#C9CFD8;margin-top:4px">{_status_line(acc)}</div></div>""")
        c1, c2 = st.columns(2)
        c1.button("Planos", width="stretch", key="side_plans",
                  on_click=lambda: st.session_state.update(nav="extras", zona_extras="Minha conta"))
        if c2.button("Sair", width="stretch", key="side_out"):
            st.session_state.pop("user", None)
            st.rerun()
    if mode() == "local":
        st.caption("🧪 Contas em modo de teste: ficam neste servidor e podem ser apagadas ao reiniciar.")


def _plan_card(key: str, pid: str, p: dict):
    with st.container(key=f"card_plan_{key}_{pid}"):
        per = (f"{_money(p['price_brl'] / p['credits'])} por análise · não vencem" if p["kind"] == "credits"
               else f"análises ilimitadas por {p['days']} dias")
        badge = (f'<div class="vr-eyebrow" style="color:{T.LIME}">{p["badge"]}</div>' if p["badge"]
                 else '<div class="vr-eyebrow">&nbsp;</div>')
        html(f"""{badge}<div style="font-family:{T.FONT_HEAD};font-size:24px;font-weight:700;font-style:italic;line-height:1.1">{p['name']}</div>
          <div class="mono" style="font-size:24px;font-weight:700;color:{T.LIME};margin:6px 0 2px">{_money(p['price_brl'])}</div>
          <div style="font-size:13px;color:#C9CFD8;min-height:20px">{per}</div>""")
        link = _secrets().get(f"PAYMENT_LINK_{pid.upper()}")
        if mode() == "local":
            if st.button("Ativar (teste)", key=f"buy_{key}_{pid}", width="stretch", disabled=user() is None):
                store().grant(user(), pid, provider="teste", ref="")
                st.rerun()
        elif link and user():
            st.link_button("Comprar", f"{link}?client_reference_id={user()['id']}", width="stretch")
        else:
            st.button("Em breve", key=f"buy_{key}_{pid}", width="stretch", disabled=True)


def plans_grid(key: str):
    """Pacotes (avulsos) em cima, planos ilimitados embaixo."""
    for title, kind in (("Pacotes de análises", "credits"), ("Planos ilimitados", "time")):
        html(f'<div class="vr-eyebrow" style="margin:10px 0 6px">{title}</div>')
        items = [(pid, p) for pid, p in PLANS.items() if p["kind"] == kind]
        for col, (pid, p) in zip(st.columns(len(items)), items):
            with col:
                _plan_card(key, pid, p)
    st.caption("Valores em teste. No app do celular a compra será feita pela App Store / Google Play; "
               "no site, por Pix ou cartão.")


def gate(file_hash: str, label: str) -> bool:
    """True = pode analisar (e já descontou, se era arquivo novo). False = mostrou login/planos."""
    s = store()
    if s is None:
        return True
    u = user()
    if u is None:
        html(f"""<div class="vr-focus"><div><div class="vr-eyebrow" style="color:{T.LIME}">Falta só criar a conta</div>
          <div class="txt" style="margin-top:6px"><b>Crie sua conta grátis e ganhe {FREE_CREDITS} análises.</b>
          Os exemplos continuam livres, sem conta.</div></div></div>""")
        login_form("gate", signup_first=True)
        return False
    try:
        r = s.consume(u, file_hash, label)
    except AccessError as err:
        st.error(f"Não foi possível conferir seu plano: {err}")
        return False
    if r.get("ok"):
        if not r.get("free"):
            st.toast(f"Análise liberada · {label}")
        return True
    html(f"""<div class="vr-focus"><div><div class="vr-eyebrow" style="color:{T.AMBER}">Suas análises grátis acabaram</div>
      <div class="txt" style="margin-top:6px"><b>Escolha um plano para analisar esta sessão.</b> As sessões que você
      já analisou continuam abertas em <b>Minhas sessões</b>, sem custo.</div></div></div>""")
    plans_grid("gate")
    return False


def account_page(ctx=None):
    s = store()
    if s is None:
        st.info("Contas desligadas neste servidor (ACCESS_MODE=off).")
        return
    u = user()
    if u is None:
        login_form("page")
        return
    acc = s.access(u)
    html(f"""<div class="vr-tiles">
      <div class="vr-tile"><div class="lbl0">Conta</div><div style="font-size:15px;margin-top:8px">{u.get('name') or '—'}</div>
        <div class="s">{u['email']}</div></div>
      <div class="vr-tile"><div class="lbl0">Plano</div><div class="v" style="font-size:22px">{PLANS.get(acc['plan'], {}).get('name', acc['plan'].capitalize())}</div>
        <div class="s">{'até ' + acc['expires_at'].strftime('%d/%m/%Y') if acc['unlimited'] else 'sem prazo'}</div></div>
      <div class="vr-tile"><div class="lbl0">Análises restantes</div><div class="v">{'∞' if acc['unlimited'] else acc['credits']}</div>
        <div class="s">{acc['used']} feitas até hoje</div></div>
      <div class="vr-tile"><div class="lbl0">Grátis ao criar a conta</div><div class="v">{FREE_CREDITS}</div>
        <div class="s">reabrir uma sessão não gasta</div></div>
    </div>""")
    html('<div class="vr-section" style="font-size:20px">Planos</div>')
    plans_grid("page")
    hist = s.history(u)
    if hist:
        html('<div class="vr-section" style="font-size:20px">Análises feitas</div>')
        import pandas as pd
        st.dataframe(pd.DataFrame([{"quando": str(h.get("at") or h.get("created_at"))[:16].replace("T", " "),
                                    "sessão": h.get("label") or "—"} for h in hist]),
                     hide_index=True, width="stretch")
    with st.expander("Apagar minha conta"):
        st.caption("Apaga a conta, o plano e o histórico. Não dá para desfazer.")
        conf = st.text_input("Digite APAGAR para confirmar", key="del_conf")
        if st.button("Apagar minha conta", disabled=conf.strip().upper() != "APAGAR", key="del_btn"):
            s.delete_account(u)
            st.session_state.pop("user", None)
            st.rerun()
