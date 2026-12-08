"""
Volta Rápida — telemetria de kart (MyChron / Race Studio).

Rodar:  python -m streamlit run app.py

Interface em ui/ (identidade em ui/theme.py, páginas em ui/pages/).
Cálculos em core/, gráficos em viz/. Nenhuma regra de negócio aqui.
"""
import io
from pathlib import Path

import numpy as np
import streamlit as st

from config import settings as cfg
from core.gopro import GoProError, chapter_order
from core.gopro_session import load_gopro_session
from core.importer import load_session
from ui import theme as T
from ui.components import brand, fmt_date, fmt_lap, html, n
from ui.context import build_ctx
from ui.pages import coach, compare_simple, extras, file_page, home, laps_simple
from ui.video_server import ensure_server, video_sources
from viz.track_map import ensure_plotly_js

st.set_page_config(page_title="Volta Rápida", page_icon="⏱️", layout="wide", initial_sidebar_state="auto")
html(T.css())
ensure_plotly_js()  # plotly.js local: o mapa funciona sem internet

SAMPLES = sorted(Path("data/samples").glob("*.csv"))
VIDEOS_DIR = Path("data/videos")


@st.cache_data(show_spinner="Lendo arquivo…")
def _load(src, name, mapping_items):
    mapping = dict(mapping_items) if mapping_items else None
    buf = src if isinstance(src, Path) else io.BytesIO(src)
    return load_session(buf, mapping=mapping, source_name=name)


@st.cache_data(show_spinner="Lendo a telemetria da GoPro (o vídeo não é carregado)…")
def _load_gopro(paths: tuple[str, ...], stamps: tuple[float, ...], track_name: str | None):
    return load_gopro_session(list(paths), track_name=track_name or None)


def _video_files() -> list[Path]:
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted([p for p in VIDEOS_DIR.iterdir() if p.suffix.lower() in (".mp4", ".mov")],
                  key=lambda p: chapter_order(str(p)))


# ---------------------------------------------------------------- barra lateral
with st.sidebar:
    html(brand())
    kind = (st.radio("Fonte dos dados", ["MyChron (CSV)", "GoPro (vídeo)"], horizontal=True, key="fonte")
            if cfg.ENABLE_CAMERA else "MyChron (CSV)")

source, name, chapters = None, None, None
if kind == "MyChron (CSV)":
    with st.sidebar:
        upload = st.file_uploader("CSV do Race Studio", type=["csv"])
        sample = st.selectbox("…ou um arquivo de exemplo", ["—"] + [p.name for p in SAMPLES],
                              index=1 if SAMPLES else 0)
    if upload is not None:
        source, name = upload.getvalue(), upload.name
    elif sample != "—":
        source, name = Path("data/samples") / sample, sample
else:
    with st.sidebar:
        vids = _video_files()
        up = st.file_uploader("Vídeo da GoPro (até 2 GB)", type=["mp4", "mov"], key="gopro_up",
                              help="Arquivos maiores: copie para a pasta data/videos do app.")
        if up is not None:
            dest = VIDEOS_DIR / up.name
            if not dest.exists() or dest.stat().st_size != up.size:
                with open(dest, "wb") as f:
                    f.write(up.getbuffer())
            vids = _video_files()
        chosen = st.multiselect("Vídeos (capítulos da mesma gravação)", [p.name for p in vids],
                                default=[vids[0].name] if vids else [],
                                help="A GoPro divide gravações longas em capítulos de ~4 GB (GX01…, GX02…). "
                                     "Selecione todos os da mesma gravação.")
        path_txt = st.text_input("…ou caminho de um vídeo no computador", placeholder=r"C:\Videos\GX010042.MP4")
        track_in = st.text_input("Nome da pista (opcional)", key="pista_nome",
                                 help="Em branco: reconhece a pista pelo GPS, se ela já foi analisada antes.")
    paths = [str(VIDEOS_DIR / c) for c in chosen]
    if path_txt.strip() and Path(path_txt.strip().strip('"')).is_file():
        paths = [path_txt.strip().strip('"')]
    if paths:
        try:
            session, chapters = _load_gopro(tuple(paths), tuple(Path(p).stat().st_mtime for p in paths),
                                            track_in.strip())
            source, name = "gopro", Path(paths[0]).name
        except GoProError as e:
            st.error(str(e))
            st.stop()

if source is None:
    st.info("Abra o menu (☰ / ›) e envie o CSV exportado do Race Studio (MyChron).")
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
