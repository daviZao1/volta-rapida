"""Cockpit: as duas voltas inteiras lado a lado, tocadas direto do vídeo do piloto."""
from pathlib import Path

import streamlit.components.v1 as components

_component = components.declare_component("cockpit_player", path=str(Path(__file__).parent))


def cockpit_player(spec: dict, key: str):
    return _component(spec=spec, key=key, default=None)
