"""
Testes da Etapa 1. Rodar:  python -m pytest -q
"""
from pathlib import Path

import pytest

from core.importer import load_session

SAMPLES = sorted(Path(__file__).resolve().parent.parent.joinpath("data", "samples").glob("*.csv"))

# CSV mínimo no formato AiM, com: canal duplicado em escala errada, canal zerado,
# velocidade em m/s (deve ser convertida) e um buraco de amostragem.
SYNTHETIC = '''"Format","AiM CSV File"
"Session","TesteK"
"Sample Rate","10"
"Duration","0.6"
"Beacon Markers","0.6"
"Segment Times","0:00.600"

"Time","GPS Speed","RPM","Temp TC 1","Distance on GPS Speed","GPS Speed"
"s","m/s","rpm","°C","m","m/s"

"0.0","10","8000","0","0","36"
"0.1","10","8100","0","1","36"
"0.2","10","8200","0","2","36"
"0.4","10","8300","0","4","36"
"0.5","10","8400","0","5","36"
"0.6","10","8500","0","6","36"
'''


def _msgs(s, level):
    return [i.message for i in s.issues if i.level == level]


def test_synthetic(tmp_path):
    f = tmp_path / "t.csv"
    f.write_text(SYNTHETIC, encoding="utf-8")
    s = load_session(f, use_saved_mapping=False)

    assert not s.has_errors
    assert s.metadata.session == "TesteK"
    assert s.metadata.beacon_markers_s == [0.6]
    assert s.mapping["speed_kmh"] == "GPS Speed"          # 1º bloco, não o duplicado
    assert s.data["speed_kmh"].iloc[0] == pytest.approx(36)  # 10 m/s -> 36 km/h
    assert s.mapping["dist_m"] == "Distance on GPS Speed"
    assert set(s.data.columns) == {"time_s", "speed_kmh", "dist_m", "rpm"}
    assert any("buraco" in m for m in _msgs(s, "aviso"))
    assert any("GPS Speed [2]" in m for m in _msgs(s, "aviso"))


def test_missing_required(tmp_path):
    """Sem canal de velocidade reconhecível -> erro."""
    txt = SYNTHETIC.replace('"GPS Speed"', '"Velocidade X"')
    f = tmp_path / "t.csv"
    f.write_text(txt, encoding="utf-8")
    s = load_session(f, use_saved_mapping=False)
    assert s.has_errors


@pytest.mark.skipif(not SAMPLES, reason="nenhum CSV real em data/samples")
@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.name)
def test_real_files(path):
    s = load_session(path, use_saved_mapping=False)
    assert not s.has_errors, [i.message for i in s.issues if i.level == "erro"]
    assert len(s.data) > 100
    assert s.data["speed_kmh"].max() < 160


def test_no_beacons_is_error(tmp_path):
    txt = SYNTHETIC.replace('"Beacon Markers","0.6"\n', "").replace('"Segment Times","0:00.600"\n', "")
    f = tmp_path / "t.csv"
    f.write_text(txt, encoding="utf-8")
    assert load_session(f, use_saved_mapping=False).has_errors
