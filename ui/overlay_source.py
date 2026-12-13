"""
Fonte "Vídeo com velocímetro na tela": para vídeos que perderam a telemetria (Instagram, TikTok,
WhatsApp) mas mostram velocímetro e mapa desenhados. O servidor lê os números da imagem.
"""
import hashlib
import tempfile
from pathlib import Path

import streamlit as st

from core.overlay import PRESETS, OverlayError, Regions, frame_at, preview, read_overlay, to_telemetry, video_info
from ui.components import html


def _regions_controls(base: Regions, info: dict) -> Regions:
    if not st.toggle("Ajustar as regiões", key="ov_adjust",
                     help="Se o velocímetro ou o mapa do seu vídeo ficam em outro lugar da tela."):
        return base
    out = {}
    for which, label in (("speed", "Velocímetro (só os números)"), ("map", "Mapa da pista")):
        x0, y0, x1, y1 = getattr(base, which)
        c1, c2 = st.columns(2)
        xs = c1.slider(f"{label} · horizontal (%)", 0, 100, (round(x0 * 100), round(x1 * 100)), key=f"ov_{which}_x")
        ys = c2.slider(f"{label} · vertical (%)", 0, 100, (round(y0 * 100), round(y1 * 100)), key=f"ov_{which}_y")
        out[which] = (xs[0] / 100, ys[0] / 100, xs[1] / 100, ys[1] / 100)
    return Regions(**out)


def overlay_source():
    """Retorna (telemetria, nome da pista) quando o vídeo já foi lido; senão (None, "")."""
    html('<div class="vr-sub">Para vídeo que passou por rede social ou WhatsApp e perdeu a telemetria, mas '
         'ainda mostra o <b>velocímetro</b> e o <b>mapa da pista</b> desenhados na imagem. O resultado é '
         'aproximado (velocidade em km/h inteiros). Se tiver o arquivo original da câmera, use a opção GoPro.</div>')
    up = st.file_uploader("Vídeo (MP4 ou MOV)", type=["mp4", "mov", "m4v"], key="ov_file")
    track = st.text_input("Nome da pista (opcional)", key="ov_track")
    if up is None:
        return None, ""
    data = up.getvalue()
    vid = hashlib.md5(data[:2_000_000] + str(len(data)).encode()).hexdigest()[:12]
    path = Path(tempfile.gettempdir()) / f"vr_overlay_{vid}{Path(up.name).suffix.lower()}"
    if not path.exists():
        path.write_bytes(data)
    info = video_info(path)
    preset = st.selectbox("Tipo de overlay", list(PRESETS), key="ov_preset")
    reg = _regions_controls(PRESETS[preset], info)
    frame = frame_at(path, info["duration_s"] * 0.5)
    if frame is not None:
        st.image(preview(frame, reg), caption="Verde: velocímetro · laranja: mapa. As caixas precisam cobrir "
                                              "os números e o mapa.", width="stretch")
    key = (vid, reg.speed, reg.map)
    cache = st.session_state.get("_ov_cache")
    if cache and cache[0] == key:
        return cache[1], track.strip()
    if st.button("Ler a telemetria do vídeo", type="primary", width="stretch", key="ov_go"):
        bar = st.progress(0.0, "Lendo o vídeo…")
        try:
            res = read_overlay(path, reg, progress=lambda p, msg: bar.progress(p, msg))
            tel = to_telemetry(res, up.name)
            tel["video_path"] = str(path)
        except OverlayError as e:
            bar.empty()
            st.error(str(e))
            return None, ""
        bar.progress(1.0, "Pronto")
        st.session_state["_ov_cache"] = (key, tel)
        st.rerun()
    return None, ""
