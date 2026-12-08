"""
Testes da Etapa 2. Rodar:  python -m pytest -q
"""
from pathlib import Path

import pytest

from core.importer import load_session
from core.laps import best_lap, build_laps
from core.notes import LapNote, apply_notes, load_notes, save_notes
import core.notes as notes_mod

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "samples" / "guapimirim_k2_2026-10-31.csv"
pytestmark = pytest.mark.skipif(not SAMPLE.exists(), reason="CSV de exemplo ausente")


@pytest.fixture(scope="module")
def session():
    return load_session(SAMPLE, use_saved_mapping=False)


def test_laps_from_beacons(session):
    laps = build_laps(session)
    assert len(laps) == 25
    best = best_lap(laps)
    assert best.number == 17 and best.lap_time_s == pytest.approx(56.851, abs=1e-3)
    status = {l.number: l.status for l in laps}
    assert status[1] == "saida_box"
    assert status[22] == "box"          # parou ~30 s
    assert status[25] == "entrada_box"
    assert status[19] == "anomalia"     # quase parou + distância menor
    assert status[12] == "anormal"      # 59,9 s: +1 s da melhor
    assert status[10] == "anormal"      # 57,889: passou 0,038 s da janela de 1 s
    comparable = [l.number for l in laps if l.include]
    assert comparable == [7, 8, 9, 16, 17, 18, 20, 21, 23, 24]


def test_notes_create_new_stint(session, tmp_path, monkeypatch):
    monkeypatch.setattr(notes_mod, "NOTES_DIR", tmp_path)
    laps = build_laps(session)
    notes = {22: LapNote(22, ["Ajuste no kart (box)", "Calibragem de pneus"], ["Banco amolecido"],
                         "Todos os pneus", 15, 13, "")}
    save_notes("teste.csv", notes)
    apply_notes(laps, load_notes("teste.csv"))
    assert laps[21].stint == 1      # volta 22 ainda é do acerto antigo
    assert laps[22].stint == 2      # volta 23 em diante: acerto novo
    assert not laps[21].include


def test_pilot_can_include_abnormal_but_not_setup_lap(session):
    laps = build_laps(session)
    notes = {12: LapNote(12, ["Tráfego"], incluir_na_analise=True),
             22: LapNote(22, ["Ajuste no kart (box)"], incluir_na_analise=True)}
    apply_notes(laps, notes)
    assert laps[11].include          # volta 12 (anormal) entra se o piloto disser que foi limpa
    assert not laps[21].include      # volta 22 (box) nunca entra
