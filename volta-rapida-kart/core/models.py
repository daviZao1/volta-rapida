"""
Modelos de dados centrais do Volta Rápida Kart.

Todas as etapas (voltas, métricas, interface e, no futuro, vídeo e IA de coaching)
conversam através destas estruturas. Assim, trocar a origem dos dados (outro
logger, outro formato) não quebra o resto do app.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd

Level = Literal["erro", "aviso", "info"]


@dataclass
class Issue:
    """Um problema (ou observação) encontrado durante importação/validação."""
    level: Level          # "erro" impede a análise; "aviso" exige atenção; "info" é só registro
    message: str
    channel: str | None = None  # canal padrão afetado (ex.: "speed_kmh"), se houver


@dataclass
class SessionMetadata:
    """Cabeçalho do arquivo AiM (antes da tabela de dados)."""
    raw: dict[str, list[str]]                      # tudo que veio no cabeçalho, sem interpretar
    session: str | None = None                     # ex.: "GuapimirimK2"
    racer: str | None = None
    vehicle: str | None = None
    date: str | None = None
    time: str | None = None
    sample_rate_hz: float | None = None
    duration_s: float | None = None
    beacon_markers_s: list[float] = field(default_factory=list)  # instantes de passagem pela linha
    segment_times_s: list[float] = field(default_factory=list)   # tempo de cada segmento/volta


@dataclass
class Session:
    """
    Uma sessão de pista importada.

    data      -> DataFrame PADRONIZADO (nomes e unidades fixos, ver column_map.STANDARD_CHANNELS)
    raw       -> DataFrame original, com as colunas como vieram do Race Studio
    mapping   -> canal_padrão -> coluna_original (None = não encontrado / sem dados)
    units     -> coluna_original -> unidade declarada no arquivo
    issues    -> relatório de validação
    """
    source_file: str
    metadata: SessionMetadata
    data: pd.DataFrame
    raw: pd.DataFrame
    mapping: dict[str, str | None]
    units: dict[str, str]
    issues: list[Issue] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(i.level == "erro" for i in self.issues)


LapStatus = Literal["valida", "anormal", "saida_box", "entrada_box", "box", "lenta", "anomalia", "parcial"]

STATUS_LABEL = {
    "valida": "✅ Comparável",
    "anormal": "⏱️ +1 s (anormal)",
    "saida_box": "🚪 Saída do box",
    "entrada_box": "🏁 Entrada do box",
    "box": "🔧 Parada no box",
    "lenta": "🐢 Lenta",
    "anomalia": "⚠️ Anomalia",
    "parcial": "✂️ Parcial",
}


@dataclass
class Lap:
    """Uma volta da sessão. Os dados ficam em Session.data entre start_s e end_s."""
    number: int
    start_s: float
    end_s: float
    lap_time_s: float
    distance_m: float
    min_speed_kmh: float
    max_stop_s: float          # maior tempo contínuo parado dentro da volta
    status: LapStatus = "valida"
    reason: str = ""           # explicação automática do status
    include: bool = True       # entra na análise? (o piloto pode mudar)
    stint: int = 1             # muda após cada volta com ajuste registrado

    @property
    def needs_note(self) -> bool:
        """Voltas fora do padrão: o app pede ao piloto o que aconteceu."""
        return self.status not in ("valida", "saida_box", "parcial")

    @property
    def setup_only(self) -> bool:
        """Volta muito diferente (box, corte de pista, muito lenta): só serve para registrar ajuste."""
        return self.status in ("box", "lenta", "anomalia", "entrada_box", "saida_box", "parcial")
