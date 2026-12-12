"""Vídeo com telemetria desenhada (velocímetro + mapa): um vídeo sintético com voltas conhecidas."""
import shutil

import cv2
import numpy as np
import pytest

from core.gopro_session import session_from_telemetry, telemetry_from_browser
from core.laps import build_laps
from core.overlay import Regions, read_overlay, to_telemetry

pytestmark = pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract não instalado")
LAP_S, FPS, W, H = 20.0, 30, 640, 360


def _make_video(path, laps=5):
    """Pista oval de ~200 px; o kart freia em 2 curvas; velocímetro em cima à esquerda, mapa embaixo."""
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    reg = Regions()
    sx0, sy0, sx1, sy1 = reg.px("speed", W, H)
    mx0, my0, mx1, my1 = reg.px("map", W, H)
    cx, cy, rx, ry = (mx0 + mx1) / 2, (my0 + my1) / 2, (mx1 - mx0) * 0.38, (my1 - my0) * 0.36
    rng = np.random.default_rng(1)
    for i in range(int(LAP_S * laps * FPS)):
        t = i / FPS
        ph = (t % LAP_S) / LAP_S                      # fração da volta (velocidade angular constante)
        kmh = int(round(40 + 15 * np.cos(4 * np.pi * ph)))
        f = np.full((H, W, 3), (40, 60, 70), np.uint8)
        f[:, :, :] += rng.integers(0, 25, (H, W, 1), dtype=np.uint8)      # "imagem" de fundo
        cv2.ellipse(f, (int(cx), int(cy)), (int(rx), int(ry)), 0, 0, 360, (200, 120, 30), 4, cv2.LINE_AA)
        a = 2 * np.pi * ph
        px, py = int(cx + rx * np.cos(a)), int(cy + ry * np.sin(a))
        cv2.circle(f, (px, py), 6, (230, 150, 20), -1, cv2.LINE_AA)
        cv2.circle(f, (px, py), 3, (255, 255, 255), -1, cv2.LINE_AA)
        txt = str(kmh)
        (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.75, 2)
        cv2.putText(f, txt, (sx1 - tw - 4, sy1 - (sy1 - sy0 - th) // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.75,
                    (255, 255, 255), 2, cv2.LINE_AA)
        out.write(f)
    out.release()


def test_overlay_video_laps(tmp_path):
    p = tmp_path / "overlay.mp4"
    _make_video(p)
    res = read_overlay(p)
    assert res.frames["kmh"].notna().mean() > 0.85
    assert res.frames["x"].notna().mean() > 0.95
    tel = to_telemetry(res, "overlay.mp4")
    s = session_from_telemetry(telemetry_from_browser(tel), "overlay", "Oval de teste (vídeo)")
    full = [l for l in build_laps(s) if l.status not in ("saida_box", "parcial", "entrada_box")]
    assert len(full) >= 3
    assert all(abs(l.lap_time_s - LAP_S) < 0.25 for l in full), [l.lap_time_s for l in full]
