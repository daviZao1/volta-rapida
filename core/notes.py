"""
Anotações do piloto sobre voltas fora do padrão (paradas no box, voltas lentas, anomalias).

Exemplo: "Volta 22 — entrei no box, amoleci o banco e calibrei os pneus de 15 para 13 psi."

As anotações ficam em data/notes/<nome-do-arquivo>.json, uma por sessão, e servem para:
  - explicar por que a volta saiu da análise;
  - dividir a sessão em STINTS (antes/depois de cada ajuste) para comparar acertos;
  - alimentar a IA de coaching na fase futura.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from core.models import Lap

NOTES_DIR = Path(__file__).resolve().parent.parent / "data" / "notes"

MOTIVOS = [
    "Ajuste no kart (box)",
    "Calibragem de pneus",
    "Corte de pista",
    "Rodada / saída de pista",
    "Erro de pilotagem",
    "Tráfego",
    "Bandeira amarela / vermelha",
    "Pneus frios / aquecimento",
    "Volta de saída",
    "Volta de entrada",
    "Problema mecânico",
    "Outro",
]

AJUSTES = [
    "Banco amolecido",
    "Banco endurecido",
    "Barra do chassi removida",
    "Barra do chassi colocada",
    "Bitola dianteira",
    "Bitola traseira",
    "Altura do eixo / cubo",
    "Relação (coroa / pinhão)",
    "Carburação",
    "Outro",
]

EIXOS = ["Todos os pneus", "Dianteiros", "Traseiros"]


@dataclass
class LapNote:
    lap: int
    motivos: list[str] = field(default_factory=list)
    ajustes: list[str] = field(default_factory=list)
    pressao_eixo: str = "Todos os pneus"
    pressao_antes_psi: float | None = None   # ex.: 15
    pressao_depois_psi: float | None = None  # ex.: 13
    texto: str = ""
    incluir_na_analise: bool = False         # piloto pode forçar a volta para dentro da análise

    @property
    def changed_setup(self) -> bool:
        """Houve mudança de acerto? (abre um novo stint)"""
        pressure = (self.pressao_antes_psi is not None and self.pressao_depois_psi is not None
                    and self.pressao_antes_psi != self.pressao_depois_psi)
        return bool(self.ajustes) or pressure

    def summary(self) -> str:
        parts = list(self.motivos)
        if self.ajustes:
            parts.append("ajustes: " + ", ".join(self.ajustes))
        if self.pressao_antes_psi is not None and self.pressao_depois_psi is not None:
            parts.append(f"pressão {self.pressao_eixo.lower()}: {self.pressao_antes_psi:g} → {self.pressao_depois_psi:g} psi")
        if self.texto:
            parts.append(self.texto)
        return " · ".join(parts)


def notes_path(source_name: str) -> Path:
    return NOTES_DIR / f"{Path(source_name).stem}.json"


def load_notes(source_name: str) -> dict[int, LapNote]:
    p = notes_path(source_name)
    if not p.exists():
        return {}
    raw = json.loads(p.read_text(encoding="utf-8"))
    return {int(k): LapNote(**v) for k, v in raw.items()}


def save_notes(source_name: str, notes: dict[int, LapNote]) -> Path:
    p = notes_path(source_name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({str(k): asdict(v) for k, v in sorted(notes.items())},
                            indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def apply_notes(laps: list[Lap], notes: dict[int, LapNote]) -> None:
    """
    Aplica as anotações às voltas:
      - 'incluir_na_analise' marcado -> volta entra na análise mesmo fora do padrão;
      - mudança de acerto na volta N -> voltas seguintes ganham novo número de stint.
    """
    stint = 1
    for lap in laps:
        lap.stint = stint
        note = notes.get(lap.number)
        if note:
            # voltas 'só ajuste' (box, corte, muito lenta) nunca entram na análise
            lap.include = lap.status == "valida" or (note.incluir_na_analise and not lap.setup_only)
            if note.changed_setup:
                stint += 1  # a partir da próxima volta, acerto novo
