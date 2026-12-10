"""Leitura de arquivos com cache (compartilhado pelo app e pelas telas)."""
import io
from pathlib import Path

import streamlit as st

from core.importer import load_session
from core.laps import best_lap, build_laps


@st.cache_data(show_spinner="Lendo arquivo…")
def load_csv(src, name, mapping_items=None):
    mapping = dict(mapping_items) if mapping_items else None
    buf = src if isinstance(src, Path) else io.BytesIO(src)
    return load_session(buf, mapping=mapping, source_name=name)


@st.cache_data(show_spinner="Separando as voltas…")
def session_with_laps(src, name):
    """Sessão + voltas + melhor volta (para comparar com outro arquivo)."""
    s = load_csv(src, name)
    laps = build_laps(s)
    return s, laps, best_lap(laps)
