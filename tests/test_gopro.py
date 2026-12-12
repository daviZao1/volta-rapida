"""Testes do caminho GoPro: leitor GPMF, sessão por GPS, capítulos, servidor de vídeo e relatório."""
import json
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import core.track as track_mod
from core.compare import lap_profile
from core.gopro import GoProError, GoProTelemetry, read_gopro
from core.gopro_session import load_gopro_session
from core.importer import load_session
from core.laps import best_lap, build_laps, finish_line_at
from tests.gopro_fixture import simulate_hero10

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "data" / "samples" / "guapimirim_k2_2026-10-31.csv"
pytestmark = pytest.mark.skipif(not SAMPLE.exists(), reason="CSV de exemplo ausente")


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("gopro")
    track_mod.TRACKS_DIR = tmp / "tracks"
    s = load_session(SAMPLE, use_saved_mapping=False)
    laps = build_laps(s)
    t0 = laps[15].start_s - 20          # 20 s antes da V16, 190 s de gravação (V16, V17, V18 inteiras)
    one = simulate_hero10(s, t0, 190, tmp / "GX010042.MP4")[0]
    two = simulate_hero10(s, t0, 190, tmp / "split" / "GX010043.MP4", chapters=2)
    return s, laps, one, two, tmp


def test_reader(env):
    _, _, one, _, _ = env
    g = read_gopro(one)
    assert g.device == "HERO10 Black" and g.gps_kind == "GPS5"
    hz = len(g.gps) / g.gps["time_s"].iloc[-1]
    assert 17 < hz < 19
    assert 9 < np.linalg.norm(g.accl[["x", "y", "z"]].mean()) < 11     # gravidade
    assert abs(g.video_duration_s - 190) < 2


def test_no_telemetry_message(tmp_path):
    f = tmp_path / "editado.mp4"
    f.write_bytes(b"\x00\x00\x00\x14ftypmp41\x00\x00\x00\x00mp41" + b"\x00\x00\x00\x08moov")
    with pytest.raises(GoProError, match="ORIGINAL"):
        read_gopro(f)


def test_laps_match_mychron_with_saved_line(env):
    s, laps, one, _, _ = env
    bp = lap_profile(s, best_lap(laps))
    track_mod.corners_for_profile(s, bp, bp)                       # grava curvas + centro da pista
    track_mod.save_finish("GuapimirimK2", finish_line_at(s.data, s.metadata.beacon_markers_s[0]))
    sess, chapters = load_gopro_session([one])
    assert sess.metadata.session == "GuapimirimK2"                  # pista reconhecida pelo GPS
    gl = build_laps(sess)
    full = [l for l in gl if l.status not in ("parcial", "saida_box")]
    assert [l.status for l in gl][0] == "parcial" and gl[-1].status == "parcial"
    ref = [laps[15].lap_time_s, laps[16].lap_time_s]                # V16, V17 do MyChron
    got = [l.lap_time_s for l in full][:2]
    assert np.max(np.abs(np.array(got) - np.array(ref))) < 0.25     # GPS de câmera: ~0,1–0,2 s
    assert "g_lat" in sess.data and sess.data["g_lat"].abs().max() > 1.0


def test_chapters_join(env):
    _, _, one, two, _ = env
    a, _ = load_gopro_session([one], track_name="GuapimirimK2")
    b, ch = load_gopro_session(two, track_name="GuapimirimK2")
    assert len(ch) == 2 and ch[1][1] > 90
    assert len(a.metadata.beacon_markers_s) == len(b.metadata.beacon_markers_s)


def test_video_server_range(env):
    _, _, one, _, _ = env
    from ui.video_server import ensure_server, register
    port = ensure_server()
    url = f"http://127.0.0.1:{port}{register(one)}"
    req = urllib.request.Request(url, headers={"Range": "bytes=10-19"})
    with urllib.request.urlopen(req, timeout=5) as r:
        assert r.status == 206 and r.read() == one.read_bytes()[10:20]


NODE_RUNNER = r"""
const fs = require("fs"); const G = require(process.argv[2]);
function reader(p) { const fd = fs.openSync(p, "r"); const size = fs.fstatSync(fd).size;
  return { size, read: async (o, n) => { n = Math.min(n, size - o); const b = Buffer.alloc(n);
    fs.readSync(fd, b, 0, n, o); return new Uint8Array(b.buffer, b.byteOffset, n); } }; }
G.readGoPro(process.argv.slice(3).map((p) => ({ name: require("path").basename(p), reader: reader(p) })))
  .then((r) => process.stdout.write(JSON.stringify(r)))
  .catch((e) => process.stdout.write(JSON.stringify({ error: e.message })));
"""


def test_browser_reader_matches_python(env, tmp_path):
    """O leitor do navegador (gpmf.js) dá as mesmas voltas que o leitor Python."""
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node não instalado")
    from core.gopro_session import session_from_telemetry, telemetry_from_browser
    runner = tmp_path / "run.js"
    runner.write_text(NODE_RUNNER)
    js = ROOT / "ui" / "gopro_reader" / "gpmf.js"
    _, _, _, two, _ = env
    files = [str(p) for p in two]          # dois capítulos (GX01…, GX02…)
    out = subprocess.run(["node", str(runner), str(js), *files], capture_output=True, text=True, timeout=120)
    d = json.loads(out.stdout)
    assert "error" not in d, d
    s_js = session_from_telemetry(telemetry_from_browser(d), "x")
    s_py, _ = load_gopro_session(files)
    t_js = [round(l.lap_time_s, 2) for l in build_laps(s_js)]
    t_py = [round(l.lap_time_s, 2) for l in build_laps(s_py)]
    assert t_js == t_py and len(t_js) >= 3


REAL = sorted(Path("/tmp/gpmf_src/gpmf-parser/samples").glob("*.mp4"))


@pytest.mark.skipif(not REAL, reason="amostras reais da GoPro (gpmf-parser) não baixadas")
def test_real_gopro_files_both_readers(tmp_path):
    """Vídeos REAIS da GoPro (HERO5–8, MAX, Fusion): o leitor Python e o do navegador batem ponto a ponto."""
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node não instalado")
    from core.gopro_session import telemetry_from_browser
    runner = tmp_path / "run.js"
    runner.write_text(NODE_RUNNER)
    js = ROOT / "ui" / "gopro_reader" / "gpmf.js"
    with_gps = 0
    for f in REAL:
        py = read_gopro(f)
        out = subprocess.run(["node", str(runner), str(js), str(f)], capture_output=True, text=True, timeout=120)
        d = json.loads(out.stdout)
        assert "error" not in d, (f.name, d)
        tj = telemetry_from_browser(d)
        assert len(tj.gps) == len(py.gps), f.name
        if len(py.gps):
            with_gps += 1
            assert np.allclose(tj.gps["lat"], py.gps["lat"]) and np.allclose(tj.gps["speed_kmh"], py.gps["speed_kmh"])
        assert abs(tj.video_duration_s - py.video_duration_s) < 0.2
    assert with_gps >= 5


def test_video_without_gps_time_has_no_fake_date():
    from core.gopro_session import _utc_to_date
    from ui.components import fmt_date
    assert _utc_to_date("") == (None, None) and _utc_to_date("abc") == (None, None)
    assert _utc_to_date("180124192758.674") == ("01/24/2018", "19:27")
    assert fmt_date(None, None) == "data não registrada"


def test_unnamed_tracks_do_not_share_corners():
    """Duas pistas sem nome, em lugares diferentes, ganham chaves diferentes (antes ambas viravam 'Pista_GoPro')."""
    from core.gopro_session import session_from_telemetry
    from core.track import track_key
    t = np.arange(0, 120, 0.05)
    keys = []
    for lat0 in (-10.0, -30.0):
        ang = t / 40 * 2 * np.pi
        gps = pd.DataFrame({"time_s": t, "lat": lat0 + 0.0005 * np.sin(ang), "lon": -50 + 0.0005 * np.cos(ang),
                            "alt": 0.0, "speed_kmh": 30.0, "fix": 3, "dop": 1.0})
        tel = GoProTelemetry(source="x", device="HERO", video_duration_s=120, gps=gps,
                             accl=pd.DataFrame(columns=["time_s", "x", "y", "z"]),
                             gyro=pd.DataFrame(columns=["time_s", "x", "y", "z"]), gps_kind="GPS5", notes=[], utc="")
        s = session_from_telemetry(tel, "x")
        keys.append(track_key(s))
        assert s.metadata.session == "Pista (GoPro)"
    assert keys[0] != keys[1] and all(k.startswith("pista_") for k in keys)
