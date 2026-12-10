"""
Componente que lê a telemetria da GoPro no navegador (o vídeo não sai do aparelho).
Devolve um dict (gps, accl, gyro, device…) ou None até o usuário escolher o arquivo.
"""
from pathlib import Path

import streamlit.components.v1 as components

_component = components.declare_component("gopro_reader", path=str(Path(__file__).parent))


def gopro_reader(key: str = "gopro_reader"):
    return _component(key=key, default=None)
