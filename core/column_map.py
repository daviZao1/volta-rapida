"""
Mapeamento entre os nomes de canais do Race Studio e os nomes padrão do app.

O app NUNCA usa o nome original da coluna fora do importador. Cada canal padrão
tem uma lista de nomes candidatos (em ordem de preferência), a unidade esperada
e uma faixa plausível de valores para validação.

O mapeamento sugerido é mostrado ao piloto, que confirma ou corrige. O mapeamento
confirmado fica salvo em config/column_map.json e é reaproveitado nas próximas
importações.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

CONFIRMED_MAP_PATH = Path(__file__).resolve().parent.parent / "config" / "column_map.json"


@dataclass(frozen=True)
class ChannelSpec:
    key: str                      # nome padrão usado no app
    label: str                    # descrição em português (para a interface)
    candidates: tuple[str, ...]   # nomes possíveis no CSV, em ordem de preferência
    unit: str                     # unidade padrão do app
    valid_range: tuple[float, float] | None  # faixa plausível (após conversão)
    required: bool = False        # se faltar, a análise não roda


STANDARD_CHANNELS: list[ChannelSpec] = [
    # Fase 1: tempo, velocidade, distância e RPM para a análise; latitude/longitude só para o MAPA.
    # (Acelerações e temperaturas podem voltar depois: basta acrescentar aqui.)
    ChannelSpec("time_s", "Tempo", ("Time",), "s", None, required=True),
    ChannelSpec("speed_kmh", "Velocidade", ("GPS Speed", "Speed GPS", "Speed", "WheelSpeed"), "km/h", (0, 160), required=True),
    ChannelSpec("dist_m", "Distância", ("Distance on GPS Speed", "Distance", "Distance on Vehicle Speed"), "m", (0, 1e6)),
    ChannelSpec("rpm", "RPM do motor", ("RPM", "Engine RPM", "RPM 1"), "rpm", (0, 22000)),
    ChannelSpec("g_lat", "Aceleração lateral (frenagem combinada)", ("GPS LatAcc", "LateralAcc", "AccelerometerY"), "g", (-4, 4)),
    ChannelSpec("g_lon", "Aceleração longitudinal (frenagem)", ("GPS LonAcc", "InlineAcc", "AccelerometerX"), "g", (-4, 4)),
    ChannelSpec("lat", "Latitude GPS (mapa)", ("GPS Latitude", "Latitude"), "deg", (-90, 90)),
    ChannelSpec("lon", "Longitude GPS (mapa)", ("GPS Longitude", "Longitude"), "deg", (-180, 180)),
]

SPEC_BY_KEY = {c.key: c for c in STANDARD_CHANNELS}

# Conversões de unidade -> unidade padrão. Chave: (unidade_do_arquivo, unidade_padrão)
UNIT_CONVERSIONS = {
    ("m/s", "km/h"): lambda s: s * 3.6,
    ("mph", "km/h"): lambda s: s * 1.609344,
    ("m/s2", "g"): lambda s: s / 9.80665,
    ("m/s^2", "g"): lambda s: s / 9.80665,
    ("°F", "°C"): lambda s: (s - 32) * 5 / 9,
    ("F", "°C"): lambda s: (s - 32) * 5 / 9,
    ("ft", "m"): lambda s: s * 0.3048,
}


def load_confirmed_map(path: Path = CONFIRMED_MAP_PATH) -> dict[str, str | None] | None:
    """Lê o mapeamento confirmado pelo piloto, se existir."""
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def save_confirmed_map(mapping: dict[str, str | None], path: Path = CONFIRMED_MAP_PATH) -> None:
    """Salva o mapeamento confirmado (usado nas próximas importações)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8")
