"""
Volta Rápida — telemetria de kart (MyChron / Race Studio).

Rodar:  python -m streamlit run app.py

Interface em ui/ (identidade em ui/theme.py, páginas em ui/pages/).
Cálculos em core/, gráficos em viz/. Nenhuma regra de negócio aqui.
"""
import gzip
import io
import json
from pathlib import Path

import numpy as np
import streamlit as st

from config import settings as cfg
from core.gopro import GoProError, chapter_order
from core.laps import fit_official, parse_official
from core.gopro_session import load_gopro_session, session_from_telemetry, telemetry_from_browser
from core.laps import best_lap, build_laps
from ui.gopro_reader import gopro_reader
from ui import visual_view
from ui.overlay_source import overlay_source
from core.importer import load_session
from ui import theme as T
from ui.components import brand, fmt_date, fmt_lap, html, n
from core import library
from core.access import file_hash as access_file_hash, telemetry_hash
from ui import account
from ui.context import build_ctx
from ui.loaders import load_csv
from ui.pages import braking_page, coach, compare_simple, dna, extras, file_page, home, laps_simple
from ui.video_server import ensure_server, video_sources
from viz.track_map import ensure_plotly_js

st.set_page_config(page_title="Volta Rápida", page_icon="⏱️", layout="wide", initial_sidebar_state="collapsed")
html(T.css())
ensure_plotly_js()  # plotly.js local: o mapa funciona sem internet

SAMPLES = sorted(Path("data/samples").glob("*.csv"))
VIDEOS_DIR = Path("data/videos")


_load = load_csv


@st.cache_data(show_spinner="Lendo a telemetria da GoPro (o vídeo não é carregado)…")
def _load_gopro(paths: tuple[str, ...], stamps: tuple[float, ...], track_name: str | None):
    return load_gopro_session(list(paths), track_name=track_name or None)


@st.cache_data(show_spinner=False)
def _gopro_demo() -> dict:
    return json.loads(gzip.decompress((Path("data/samples") / "gopro_exemplo.json.gz").read_bytes()))


def _gopro_from_browser(tel: dict, track_name: str):
    """Monta a sessão a partir da telemetria lida no navegador (guardada por 'stamp' para não refazer)."""
    if tel.get("gps_kind") == "overlay":
        # vídeo com telemetria desenhada: posição fictícia, então a pista nunca se mistura com uma real
        track_name = f"{track_name} (vídeo)" if track_name else f"Pista do vídeo {telemetry_hash(tel)[:6]}"
    official_txt = st.session_state.get("_official", {}).get(tel.get("stamp") or tel.get("utc") or "x", "")
    stamp = (tel.get("stamp") or tel.get("utc"), tel.get("video_duration_s"), track_name, official_txt)
    cache = st.session_state.get("_gopro_cache")
    if cache and cache[0] == stamp:
        return cache[1], cache[2]
    files = tel.get("files") or ["GoPro"]
    name = files[0] if len(files) == 1 else f"{Path(files[0]).stem} (+{len(files) - 1})"
    if tel.get("exemplo"):
        name = "Exemplo GoPro (simulado)"
    with st.spinner("Montando as voltas pelo GPS…"):
        gp = telemetry_from_browser(tel)
        session = session_from_telemetry(gp, name, track_name or None)
        official = parse_official(official_txt) if official_txt else {}
        if official:
            fit = fit_official(session.data, official)
            if fit:
                # linha de chegada onde fica a do cronômetro oficial; voltas com a numeração oficial
                session = session_from_telemetry(gp, name, track_name or None, fit["finish"])
                session.metadata.raw["OfficialLaps"] = [json.dumps(official)]
                session.metadata.raw["OfficialFit"] = [json.dumps({k: fit[k] for k in ("err_s", "first_lap", "line_m")})]
            else:
                session.metadata.raw["OfficialFit"] = [json.dumps({"erro": True})]
    session.metadata.raw["SessionKey"] = [str(tel.get("stamp") or tel.get("utc") or "x")]
    st.session_state["_gopro_cache"] = (stamp, session, name)
    return session, name


def _video_files() -> list[Path]:
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted([p for p in VIDEOS_DIR.iterdir() if p.suffix.lower() in (".mp4", ".mov")],
                  key=lambda p: chapter_order(str(p)))


# ---------------------------------------------------------------- topo
# Sem menu lateral: tudo na página (no celular o menu lateral fica escondido e ninguém acha).
with st.container(key="topbar"):
    top_l, top_r = st.columns([3, 1.3], vertical_alignment="center")
    with top_l:
        html(brand())
    with top_r:
        with st.popover(account.button_label(), width="stretch"):
            account.account_box()

if st.session_state.pop("_open_panel", False):
    st.session_state["painel"] = True          # nada carregado: o painel abre para o piloto escolher
panel = st.expander("➕  Nova sessão · vídeo da GoPro ou CSV do MyChron",
                    expanded=not st.session_state.get("_seen_session", False), key="painel",
                    on_change=lambda: None)
with panel:
    kinds = (["GoPro (vídeo)"] if cfg.ENABLE_GOPRO else []) + ["Vídeo com velocímetro na tela", "MyChron (CSV)",
                                                                "Minhas sessões"]
    kind = st.radio("Fonte dos dados", kinds, horizontal=True, key="fonte", label_visibility="collapsed")

source, name, chapters = None, None, None
tel_in = None          # telemetria GoPro (para o hash da análise e a biblioteca)
free_example = False   # exemplos nunca gastam análise
if kind == "Minhas sessões":
    with panel:
        lib = library.entries(account.owner_id() if account.store() else None)
        if account.store() and not account.user():
            st.caption("Entre na sua conta (botão no canto superior direito) para ver as suas sessões.")
        elif not lib:
            st.caption("Nenhuma sessão guardada ainda. Cada arquivo que você abrir fica guardado aqui.")
        else:
            def _lbl(fid):
                e = next(x for x in lib if x["id"] == fid)
                ico = "🎥" if e["fonte"] == "GoPro" else "⏱"
                return (f"{ico} {e['pista']} · {fmt_date(e['data'])} · {e['piloto']} · "
                        f"{fmt_lap(e['melhor_s']) if e['melhor_s'] else '—'}")
            fid = st.selectbox("Sessão guardada", [e["id"] for e in lib], format_func=_lbl, key="lib_sel")
            p = library.path_of(fid)
            if p and p.exists():
                e = next(x for x in lib if x["id"] == fid)
                if e["fonte"] == "GoPro":
                    tel_in = json.loads(p.read_bytes())
                    tel_in["stamp"] = f"lib:{fid}"
                    session, name = _gopro_from_browser(tel_in, "")
                    source = "gopro"
                else:
                    source, name = p.read_bytes(), e["arquivo"]
elif kind == "Vídeo com velocímetro na tela":
    with panel:
        tel_ov, track_ov = overlay_source()
    if tel_ov is not None:
        session, name = _gopro_from_browser(tel_ov, track_ov)
        source, tel_in = "gopro", tel_ov
elif kind == "MyChron (CSV)":
    with panel:
        c1, c2 = st.columns([1.4, 1])
        upload = c1.file_uploader("CSV exportado do Race Studio", type=["csv"])
        sample = c2.selectbox("…ou um exemplo", ["—"] + [p.name for p in SAMPLES], index=1 if SAMPLES else 0)
    if upload is not None:
        source, name = upload.getvalue(), upload.name
    elif sample != "—":
        source, name = Path("data/samples") / sample, sample
        free_example = True
else:  # GoPro: a telemetria é lida no navegador; o vídeo não é enviado
    with panel:
        c1, c2 = st.columns([1.4, 1])
        with c1:
            tel = gopro_reader(key="gopro_reader")
        if tel is not None and tel.get("stamp") != st.session_state.get("_gopro_seen"):
            st.session_state["_gopro_seen"] = tel.get("stamp")
            st.session_state["gopro_demo"] = False      # arquivo novo: sai do exemplo
        st.session_state.setdefault("gopro_demo", tel is None)
        with c2:
            demo = st.checkbox("Ver o exemplo GoPro (simulado)", key="gopro_demo",
                               help="9 voltas em Guapimirim geradas a partir de um MyChron, no formato de uma HERO10.")
            track_in = st.text_input("Nome da pista (opcional)", key="pista_nome",
                                     help="Em branco: reconhece a pista pelo GPS, se ela já foi analisada antes.")
            html('<div class="vr-sub">Como tirar o vídeo certo: cartão da câmera › pasta DCIM › arquivo '
                 '<b>GX01….MP4</b>. GPS ligado em Preferências › Regional › GPS.</div>')
    if tel is not None and not demo and tel.get("kind") == "visual":
        # vídeo sem GPS (Quik, GoPro Player, celular, editado): análise pela imagem
        vis_json = json.dumps(tel, separators=(",", ":"))
        vh = access_file_hash(tel["frames"].encode())
        if not account.gate(vh, f"{(tel.get('files') or ['vídeo'])[0]} · análise pela imagem"):
            st.stop()
        st.session_state["_seen_session"] = True
        with st.spinner("Reconhecendo a pista e as voltas pela imagem…"):
            visual_view.render(tel, vis_json)
        st.stop()
    if tel is not None and not demo:
        session, name = _gopro_from_browser(tel, track_in.strip())
        source, tel_in = "gopro", tel
    elif demo:
        session, name = _gopro_from_browser(_gopro_demo(), track_in.strip())
        source, free_example = "gopro", True

if source is None:
    if not st.session_state.get("painel"):
        st.session_state["_open_panel"] = True
        st.rerun()
    html(f"""<div class="vr-welcome"><div class="vr-eyebrow" style="color:{T.LIME}">Comece aqui</div>
      <div class="h">Descubra onde você perde tempo em cada curva</div>
      <div class="vr-steps"><div><b>1</b>Grave com a GoPro (GPS ligado) ou exporte o CSV do MyChron</div>
      <div><b>2</b>Envie em <i>Nova sessão</i>, acima</div>
      <div><b>3</b>Veja as 3 coisas que mais vão baixar o seu tempo</div></div></div>""")
    st.stop()

if source != "gopro":
    override = st.session_state.get("mapping_override")
    session = _load(source, name, tuple(override.items()) if override else None)
meta = session.metadata

if session.has_errors:
    st.error("O arquivo tem erros e não pode ser analisado. Veja os detalhes abaixo.")
    file_page.render(session)
    st.stop()

# ---------------------------------------------------------------- trava de análises
# Arquivo novo gasta 1 análise (reabrir não gasta). Exemplos são livres.
if not free_example:
    raw = (json.dumps(tel_in, separators=(",", ":")).encode() if tel_in is not None
           else (source if isinstance(source, bytes) else source.read_bytes()))
    fhash = telemetry_hash(tel_in) if tel_in is not None else access_file_hash(raw)
    label = f"{meta.session or name} · {fmt_date(meta.date, meta.time)}"
    if not account.gate(fhash, label):
        st.stop()
    if st.session_state.get("_lib_last") != (fhash, account.owner_id()):
        try:  # guarda em Minhas sessões (uma vez por arquivo e por conta)
            laps0 = build_laps(session)
            fname = Path(name).stem + ".gopro.json" if tel_in is not None else name
            library.add(raw, fname, session, laps0, best_lap(laps0),
                        source="GoPro" if tel_in is not None else "MyChron", owner=account.owner_id())
            st.session_state["_lib_last"] = (fhash, account.owner_id())
        except Exception:
            pass

ctx = build_ctx(session, name)
best = ctx.best
st.session_state["_seen_session"] = True

# ---------------------------------------------------------------- faixa da sessão
is_gopro = meta.raw.get("Source", [""])[0] == "GoPro"
is_overlay = is_gopro and meta.raw.get("Device", [""])[0] == "Vídeo com telemetria na tela"
chips = []
if best:
    chips.append(f'<span class="k">Melhor</span><span class="v c-lime">{fmt_lap(best.lap_time_s)}</span>')
chips.append(f'<span class="k">Voltas</span><span class="v">{len(ctx.comparable)}/{len(ctx.laps)}</span>')
if is_overlay:
    chips.append(f'<span class="k">Dados</span><span class="v" style="color:{T.AMBER}">lidos da imagem</span>')
elif is_gopro:
    q = (meta.raw.get("gps_quality") or [{}])[0] or {}
    qc = T.LIME if q.get("score", 0) >= 70 else (T.AMBER if q.get("score", 0) >= 50 else T.RED)
    chips.append(f'<span class="k">GPS</span><span class="v" style="color:{qc}">{q.get("label", "—")}'
                 f' · {q.get("score", 0)}</span>')
src_txt = ("📺 Vídeo com velocímetro na tela · valores aproximados" if is_overlay
           else (f"🎥 GoPro · {meta.raw.get('Device', [''])[0]}" if is_gopro else "⏱ MyChron"))
tag = '<span class="vr-tag">EXEMPLO</span>' if free_example else ""
html(f"""<div class="vr-strip"><div class="who"><div class="t">{meta.session or name} {tag}</div>
  <div class="s">{src_txt} · {fmt_date(meta.date, meta.time)}</div></div>
  <div class="chips">{''.join(f'<div class="c">{c}</div>' for c in chips)}</div></div>""")
if free_example:
    html('<div class="vr-sub" style="margin:-4px 0 8px">Você está vendo um exemplo. Para analisar a sua sessão, '
         'abra <b>Nova sessão</b> acima.</div>')
if chapters:
    ctx.extras["video"] = {"port": ensure_server(), "sources": video_sources(chapters)}
# vídeo para os clipes "curva lado a lado"
if tel_in is not None and tel_in.get("video_path") and Path(tel_in["video_path"]).exists():
    ctx.extras["clip"] = {"mode": "server", "chapters": [(tel_in["video_path"], 0.0)]}
elif chapters:
    ctx.extras["clip"] = {"mode": "server", "chapters": list(chapters)}
elif tel_in is not None and tel_in.get("files"):
    ctx.extras["clip"] = {"mode": "browser", "names": list(tel_in["files"]),
                          "starts": list(tel_in.get("file_starts") or [0.0])}

# ---------------------------------------------------------------- navegação
# Telas principais: só o que o piloto precisa. O resto fica guardado em EXTRAS.
sub = {"resumo": "—", "curvas": "—", "comparar": "—"}
if ctx.ready:
    summ = ctx.stats.summary()
    sub["resumo"] = f"dá para ganhar {n(best.lap_time_s - ctx.stats.ideal_lap_s(), 2)}s"
    sub["curvas"] = f"pior: {summ.iloc[0]['curva']}"
    sub["comparar"] = "volta x volta, curva a curva"
sub["voltas"] = f"{len(ctx.laps)} voltas"
sub["extras"] = "detalhes"
sub["dna"] = "seu estilo"
sub["frenagem"] = "onde e quanto freia"

PAGES = {
    "resumo": ("RESUMO", home.render),
    "curvas": ("CURVAS", coach.render),
    "voltas": ("VOLTAS", laps_simple.render),
    "comparar": ("COMPARAR", compare_simple.render),
    "dna": ("DNA", dna.render),
    "frenagem": ("FRENAGEM", braking_page.render),
    "extras": ("EXTRAS", extras.render),
}
if ctx.session.metadata.raw.get("Source", [""])[0] == "GoPro":
    # vídeo: o foco é comparar volta x volta, curva a curva; VOLTAS vai para o fim
    _order = ["resumo", "curvas", "comparar", "dna", "frenagem", "extras", "voltas"]
    PAGES = {k: PAGES[k] for k in _order}
if st.session_state.get("nav") not in PAGES:
    st.session_state["nav"] = "resumo"
page = st.radio("Navegação", list(PAGES), horizontal=True, label_visibility="collapsed", key="nav",
                format_func=lambda k: f"**{PAGES[k][0]}**  \n{sub[k]}")
PAGES[page][1](ctx)
