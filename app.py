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
from core.gopro_session import load_gopro_session, session_from_telemetry, telemetry_from_browser
from core.laps import best_lap, build_laps
from ui.gopro_reader import gopro_reader
from core.importer import load_session
from ui import theme as T
from ui.components import brand, fmt_date, fmt_lap, html, n
from core import library
from core.access import file_hash as access_file_hash, telemetry_hash
from ui import account
from ui.context import build_ctx
from ui.loaders import load_csv
from ui.pages import coach, compare_simple, extras, file_page, home, laps_simple
from ui.video_server import ensure_server, video_sources
from viz.track_map import ensure_plotly_js

st.set_page_config(page_title="Volta Rápida", page_icon="⏱️", layout="wide", initial_sidebar_state="auto")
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
    stamp = (tel.get("stamp") or tel.get("utc"), tel.get("video_duration_s"), track_name)
    cache = st.session_state.get("_gopro_cache")
    if cache and cache[0] == stamp:
        return cache[1], cache[2]
    files = tel.get("files") or ["GoPro"]
    name = files[0] if len(files) == 1 else f"{Path(files[0]).stem} (+{len(files) - 1})"
    if tel.get("exemplo"):
        name = "Exemplo GoPro (simulado)"
    with st.spinner("Montando as voltas pelo GPS…"):
        session = session_from_telemetry(telemetry_from_browser(tel), name, track_name or None)
    st.session_state["_gopro_cache"] = (stamp, session, name)
    return session, name


def _video_files() -> list[Path]:
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted([p for p in VIDEOS_DIR.iterdir() if p.suffix.lower() in (".mp4", ".mov")],
                  key=lambda p: chapter_order(str(p)))


# ---------------------------------------------------------------- barra lateral
with st.sidebar:
    html(brand())
    kinds = (["GoPro (vídeo)"] if cfg.ENABLE_GOPRO else []) + ["MyChron (CSV)", "Minhas sessões"]
    kind = st.radio("Fonte dos dados", kinds, horizontal=True, key="fonte")
    account.account_box()

source, name, chapters = None, None, None
tel_in = None          # telemetria GoPro (para o hash da análise e a biblioteca)
free_example = False   # exemplos nunca gastam análise
if kind == "Minhas sessões":
    with st.sidebar:
        lib = library.entries(account.owner_id() if account.store() else None)
        if account.store() and not account.user():
            st.caption("Entre na sua conta para ver as suas sessões.")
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
elif kind == "MyChron (CSV)":
    with st.sidebar:
        upload = st.file_uploader("CSV do Race Studio", type=["csv"])
        sample = st.selectbox("…ou um arquivo de exemplo", ["—"] + [p.name for p in SAMPLES],
                              index=1 if SAMPLES else 0)
    if upload is not None:
        source, name = upload.getvalue(), upload.name
    elif sample != "—":
        source, name = Path("data/samples") / sample, sample
        free_example = True
else:  # GoPro: a telemetria é lida no navegador; o vídeo não é enviado
    with st.sidebar:
        tel = gopro_reader(key="gopro_reader")
        if tel is not None and tel.get("stamp") != st.session_state.get("_gopro_seen"):
            st.session_state["_gopro_seen"] = tel.get("stamp")
            st.session_state["gopro_demo"] = False      # arquivo novo: sai do exemplo
        st.session_state.setdefault("gopro_demo", tel is None)
        demo = st.checkbox("…ou ver o exemplo GoPro (simulado)", key="gopro_demo",
                           help="3 voltas em Guapimirim geradas a partir de um MyChron, no formato de uma HERO10.")
        track_in = st.text_input("Nome da pista (opcional)", key="pista_nome",
                                 help="Em branco: reconhece a pista pelo GPS, se ela já foi analisada antes.")
    if tel is not None and not demo:
        session, name = _gopro_from_browser(tel, track_in.strip())
        source, tel_in = "gopro", tel
    elif demo:
        session, name = _gopro_from_browser(_gopro_demo(), track_in.strip())
        source, free_example = "gopro", True

if source is None:
    st.info("Abra o menu (botão » no canto superior esquerdo) e escolha o vídeo da GoPro ou o CSV do MyChron.")
    st.stop()

if source != "gopro":
    override = st.session_state.get("mapping_override")
    session = _load(source, name, tuple(override.items()) if override else None)
meta = session.metadata

with st.sidebar:
    html(f"""<div class="vr-card" style="margin-top:8px">
      <div class="vr-eyebrow">Sessão</div>
      <div style="font-family:{T.FONT_HEAD};font-size:22px;font-weight:700;font-style:italic">{meta.session or name}</div>
      <div class="mono c-muted" style="font-size:12px">{fmt_date(meta.date, meta.time)}</div>
      <div class="mono c-muted" style="font-size:12px;margin-top:6px">{meta.racer or ''}</div></div>""")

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
if chapters:
    ctx.extras["video"] = {"port": ensure_server(), "sources": video_sources(chapters)}
elif best and cfg.ENABLE_CAMERA:
    # MyChron + vídeo de câmera (sem telemetria): sincroniza pelo instante em que uma volta cruza a linha
    with st.sidebar.expander("🎥 Vídeo onboard (opcional)"):
        vids = _video_files()
        upv = st.file_uploader("Vídeo da volta", type=["mp4", "mov"], key="onboard_up")
        if upv is not None:
            dest = VIDEOS_DIR / upv.name
            if not dest.exists() or dest.stat().st_size != upv.size:
                with open(dest, "wb") as f:
                    f.write(upv.getbuffer())
            vids = _video_files()
        vname = st.selectbox("Vídeo", ["—"] + [p.name for p in vids], key="onboard_video")
        if vname != "—":
            lap_opts = [l.number for l in ctx.laps if l.status not in ("saida_box", "parcial")]
            lap_n = st.selectbox("Volta que aparece no vídeo", lap_opts, key="onboard_lap",
                                 index=lap_opts.index(best.number) if best.number in lap_opts else 0)
            vsec = st.number_input("Segundo do vídeo em que essa volta cruza a linha", min_value=0.0,
                                   step=0.1, value=0.0, key="onboard_sec",
                                   help="Abra o vídeo, pause quando o kart passar na linha de chegada e digite o tempo.")
            lap = next(l for l in ctx.laps if l.number == lap_n)
            ctx.extras["video"] = {"port": ensure_server(),
                                   "sources": [{"path": video_sources([(str(VIDEOS_DIR / vname), 0.0)])[0]["path"],
                                                "start": lap.start_s - vsec}]}
            st.caption("O vídeo aparece nas telas Pista e Telemetria, acompanhando o mouse.")

with st.sidebar:
    if best:
        html(f"""<div class="vr-card" style="margin-top:10px">
          <div class="vr-eyebrow">Melhor volta</div>
          <div class="mono c-lime" style="font-size:30px;font-weight:700">{fmt_lap(best.lap_time_s)}</div>
          <div class="mono c-muted" style="font-size:12px">V{best.number} · {len(ctx.comparable)} comparáveis de {len(ctx.laps)}</div>
        </div>""")
    st.caption(f"Comparáveis = até {cfg.COMPARE_WINDOW_S:g} s da melhor volta.")
    st.button("⚙ Arquivo e validação", width="stretch",
              on_click=lambda: st.session_state.update(nav="extras", zona_extras="Arquivo e validação"))

# ---------------------------------------------------------------- navegação
# Telas principais: só o que o piloto precisa. O resto fica guardado em EXTRAS.
sub = {"resumo": "—", "curvas": "—", "comparar": "—"}
if ctx.ready:
    summ = ctx.stats.summary()
    sub["resumo"] = f"dá para ganhar {n(best.lap_time_s - ctx.stats.ideal_lap_s(), 2)}s"
    sub["curvas"] = f"pior: {summ.iloc[0]['curva']}"
    sub["comparar"] = "volta x melhor"
sub["voltas"] = f"{len(ctx.laps)} voltas"
sub["extras"] = "detalhes"

PAGES = {
    "resumo": ("RESUMO", home.render),
    "curvas": ("CURVAS", coach.render),
    "voltas": ("VOLTAS", laps_simple.render),
    "comparar": ("COMPARAR", compare_simple.render),
    "extras": ("EXTRAS", extras.render),
}
if st.session_state.get("nav") not in PAGES:
    st.session_state["nav"] = "resumo"
page = st.radio("Navegação", list(PAGES), horizontal=True, label_visibility="collapsed", key="nav",
                format_func=lambda k: f"**{PAGES[k][0]}**  \n{sub[k]}")
PAGES[page][1](ctx)
