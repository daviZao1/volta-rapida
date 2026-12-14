"""
Fonte "Vídeo com velocímetro na tela": vídeos sem a telemetria da câmera (Quik com medidores,
Instagram, TikTok, WhatsApp) mas com velocímetro e mapa desenhados na imagem.
O vídeo é lido NO APARELHO do piloto (ui/overlay_reader): só as máscaras dos números e a posição
do ponto no mapa vêm para o servidor, então não há limite de tamanho do vídeo.
"""
import streamlit as st

from core.overlay import PRESETS, OverlayError, from_browser, to_telemetry
from ui.components import html
from ui.overlay_reader import overlay_reader


def overlay_source():
    """Retorna (telemetria, nome da pista) quando o vídeo já foi lido; senão (None, "")."""
    html('<div class="vr-sub">Para vídeo que <b>mostra velocímetro e mapa da pista desenhados na imagem</b> '
         '(ex.: exportado do Quik com medidores, ou baixado de rede social). Vídeo de qualquer tamanho: ele é lido '
         'no seu aparelho e não é enviado. Resultado aproximado (km/h inteiros).</div>')
    track = st.text_input("Nome da pista (opcional)", key="ov_track")
    presets = {k: {"speed": list(r.speed), "map": list(r.map)} for k, r in PRESETS.items()}
    val = overlay_reader(presets, key="ov_reader")
    if not val or val.get("kind") != "overlay_raw":
        return None, ""
    cache = st.session_state.get("_ov_cache")
    if cache and cache[0] == val["stamp"]:
        return cache[1], track.strip()
    with st.spinner("Lendo os números do velocímetro…"):
        try:
            res = from_browser(val)
            tel = to_telemetry(res, (val.get("files") or ["video.mp4"])[0])
        except OverlayError as e:
            st.error(str(e))
            return None, ""
    tel["files"] = list(val.get("files") or [])
    tel["file_starts"] = list(val.get("file_starts") or [0.0])
    st.session_state["_ov_cache"] = (val["stamp"], tel)
    return tel, track.strip()
