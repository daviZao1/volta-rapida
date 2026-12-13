"""Player lado a lado que toca a curva direto do vídeo do piloto (o arquivo não é enviado)."""
from pathlib import Path

import streamlit.components.v1 as components

_component = components.declare_component("clip_player", path=str(Path(__file__).parent))


def clip_player(spec: dict, key: str):
    return _component(spec=spec, key=key, default=None)
