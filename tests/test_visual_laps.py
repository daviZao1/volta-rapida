"""Análise pela imagem: um 'vídeo' sintético de 6 voltas de 20 s com paisagem que se repete."""
import base64

import numpy as np

from core import visual_laps as V


def _payload(lap_times):
    rng = np.random.default_rng(0)
    from scipy.ndimage import gaussian_filter1d
    track = rng.integers(0, 255, (400, 45, 80)).astype(np.float32)   # 400 "lugares" da pista
    track = gaussian_filter1d(track, 12, axis=0, mode="wrap")         # paisagem muda aos poucos
    track = (track - track.mean()) * 12 + 128
    t, fr, bd, now = [], [], [], 0.0
    for L in lap_times:
        for k in np.arange(0, L, 0.2):
            x = k / L * 400
            i0 = int(x) % 400
            f = x - int(x)
            img = (1 - f) * track[i0] + f * track[(i0 + 1) % 400] + rng.normal(0, 8, (45, 80))
            t.append(round(now + k, 3))
            fr.append(np.clip(img, 0, 255).astype(np.uint8))
            bd.append(np.zeros((27, 128), np.uint8))
        now += L
    return {"w": 80, "h": 45, "t": t, "frames": base64.b64encode(np.stack(fr).tobytes()).decode(),
            "bw": 128, "bh": 27, "bands": base64.b64encode(np.stack(bd).tobytes()).decode(),
            "files": ["x.mp4"], "file_starts": [0.0]}


def test_laps_found():
    laps = [20.0, 20.4, 19.8, 21.0, 20.2, 20.0]
    vs = V.analyze(_payload(laps))
    got = [round(l.time_s, 1) for l in vs.laps]
    assert len(got) >= 4
    # cada tempo achado bate com um tempo real (±0,25 s)
    for g in got:
        assert min(abs(g - x) for x in laps) < 0.25
    assert abs(vs.best.time_s - 19.8) < 0.25


def test_parse_official():
    from core.laps import parse_official
    assert parse_official("V.19 0:37.212\nV.18 0:38,192\n17 36.728") == {19: 37.212, 18: 38.192, 17: 36.728}
    assert parse_official("36.728 / 38.192") == {1: 36.728, 2: 38.192}
