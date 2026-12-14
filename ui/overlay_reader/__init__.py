"""Leitor do velocímetro/mapa desenhados no vídeo, feito NO APARELHO do piloto (vídeo de qualquer tamanho)."""
from pathlib import Path

import streamlit.components.v1 as components

_component = components.declare_component("overlay_reader", path=str(Path(__file__).parent))


def overlay_reader(presets: dict, key: str = "overlay_reader"):
    return _component(presets=presets, key=key, default=None)
