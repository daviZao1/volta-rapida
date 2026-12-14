"""
Clipe lado a lado da MESMA curva em duas voltas (3–6 s), como um GIF que repete.

As duas metades começam no mesmo ponto da pista (antes da frenagem) e andam no tempo real de cada
volta: a mais lenta vai ficando para trás e dá para ver onde. Em cima de cada metade: volta, velocidade
ao vivo, aviso de FREIO e, no ápice, a velocidade mínima. Embaixo: a diferença acumulada na curva.
Gera MP4 H.264 (toca em qualquer navegador e no celular) com o ffmpeg do sistema.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

H_OUT = 432                  # altura de cada metade
FPS = 25
LIME, CYAN, RED, WHITE = (29, 243, 200), (224, 166, 34), (63, 78, 239), (240, 240, 240)   # BGR


def available() -> bool:
    return shutil.which("ffmpeg") is not None


def window(comp, corner, lead_m: float = 12.0, tail_m: float = 10.0, max_s: float = 6.0, start_m: float | None = None):
    """Trecho da pista do clipe (m) e a duração: do pouco antes da frenagem até a saída."""
    d = comp.data
    a0 = float(corner.start_m) - lead_m if start_m is None else min(float(corner.start_m) - lead_m, start_m - 8.0)
    a = max(a0, float(d["dist_m"].iloc[0]))
    end = corner.turn_out_m if corner.turn_out_m is not None else corner.end_m
    b = min(float(end) + tail_m, float(d["dist_m"].iloc[-1]))
    dist = d["dist_m"].to_numpy()
    tr = np.interp([a, b], dist, d["t_ref"].to_numpy())
    tc = np.interp([a, b], dist, d["t_cmp"].to_numpy())
    dur = max(tr[1] - tr[0], tc[1] - tc[0])
    if dur > max_s + 1.5:                             # curva longa: corta no tempo, mantendo a entrada
        b = float(np.interp(tr[0] + max_s + 1.5, d["t_ref"].to_numpy(), dist))
        tr = np.interp([a, b], dist, d["t_ref"].to_numpy())
        tc = np.interp([a, b], dist, d["t_cmp"].to_numpy())
    return a, b, (float(tr[0]), float(tr[1])), (float(tc[0]), float(tc[1]))


def _frames(path, t0, n, fps_out):
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_MSEC, max(t0, 0) * 1000.0)
    out, t_next, t = [], t0, None
    last = None
    while len(out) < n:
        ok, fr = cap.read()
        if not ok:
            break
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0 - 1.0 / fps
        last = fr
        while t >= t_next - 0.5 / fps_out and len(out) < n:
            out.append(fr)
            t_next += 1.0 / fps_out
    while len(out) < n and last is not None:
        out.append(last)
    cap.release()
    return out


def _fit(fr, h):
    s = h / fr.shape[0]
    return cv2.resize(fr, (int(round(fr.shape[1] * s / 2)) * 2, h), interpolation=cv2.INTER_AREA)


def _text(img, txt, org, color, scale=0.8, thick=2):
    cv2.putText(img, txt, org, cv2.FONT_HERSHEY_DUPLEX, scale, (0, 0, 0), thick + 3, cv2.LINE_AA)
    cv2.putText(img, txt, org, cv2.FONT_HERSHEY_DUPLEX, scale, color, thick, cv2.LINE_AA)


def side_by_side(video_ref, video_cmp, comp, corner, label_ref: str, label_cmp: str,
                 lap_ref_start: float, lap_cmp_start: float, out_path: str | Path | None = None) -> Path:
    """
    video_*: caminho do vídeo de cada volta (pode ser o mesmo). lap_*_start: tempo do VÍDEO em que a
    volta começa (s). Devolve o caminho do MP4.
    """
    a, b, (r0, r1), (c0, c1) = window(comp, corner)
    d = comp.data
    dist = d["dist_m"].to_numpy()
    dur = max(r1 - r0, c1 - c0) + 0.6                 # um respiro no fim antes de repetir
    n = int(round(dur * FPS))
    fa = _frames(video_ref, lap_ref_start + r0, n, FPS)
    fb = _frames(video_cmp, lap_cmp_start + c0, n, FPS)
    if not fa or not fb:
        raise RuntimeError("Não consegui ler o vídeo nesse trecho.")

    def series(tcol, vcol, t0):
        t = d[tcol].to_numpy() - t0
        return t, d[vcol].to_numpy()

    tr, vr = series("t_ref", "speed_ref", r0)
    tc, vc = series("t_cmp", "speed_cmp", c0)
    out_path = Path(out_path or tempfile.mktemp(suffix=".mp4", prefix="vr_clip_"))
    first = np.hstack([_fit(fa[0], H_OUT), _fit(fb[0], H_OUT)])
    TOP, BOT = 46, 40
    W, H = first.shape[1], first.shape[0] + TOP + BOT
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path)],
        stdin=subprocess.PIPE)
    for k in range(n):
        t = k / FPS
        A, B = _fit(fa[min(k, len(fa) - 1)], H_OUT), _fit(fb[min(k, len(fb) - 1)], H_OUT)
        canvas = np.zeros((H, W, 3), np.uint8)
        canvas[TOP:TOP + H_OUT, :A.shape[1]] = A
        canvas[TOP:TOP + H_OUT, A.shape[1]:A.shape[1] + B.shape[1]] = B
        cv2.line(canvas, (A.shape[1], 0), (A.shape[1], H), (40, 40, 40), 3)
        for (lab, col, tt, vv, x0, w, tend) in ((label_ref, LIME, tr, vr, 0, A.shape[1], r1 - r0),
                                                (label_cmp, CYAN, tc, vc, A.shape[1], B.shape[1], c1 - c0)):
            done = t > tend
            tq = min(t, tend)
            v = float(np.interp(tq, tt, vv))
            dv = (float(np.interp(tq + 0.2, tt, vv)) - float(np.interp(tq - 0.2, tt, vv))) / 0.4
            _text(canvas, lab, (x0 + 12, 32), col, 0.8)
            _text(canvas, f"{v:.0f} km/h", (x0 + 12 + 16 * len(lab) + 10, 32), WHITE, 0.8)
            pos = float(np.interp(tq, tt, dist))
            if abs(pos - corner.apex_m) < 3:
                _text(canvas, "APICE", (x0 + w - 110, 32), (34, 164, 240), 0.8)
            elif dv < -6 and not done:                       # desacelerando forte = frenagem
                _text(canvas, "FREIO", (x0 + w - 110, 32), RED, 0.8)
        # diferença acumulada no mesmo ponto da pista (pela volta da referência)
        pos_r = float(np.interp(min(t, r1 - r0), tr, dist))
        gap = float(np.interp(pos_r, dist, d["t_cmp"].to_numpy() - c0)) - float(np.interp(pos_r, dist, tr))
        _text(canvas, f"{corner.label}  {corner.kind}", (12, H - 14), WHITE, 0.65, 1)
        gtxt = f"{label_cmp} {'+' if gap >= 0 else '-'}{abs(gap):.2f} s"
        _text(canvas, gtxt, (W - 12 - 14 * len(gtxt), H - 14), RED if gap > 0.02 else LIME, 0.65, 1)
        proc.stdin.write(canvas.tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0 or not out_path.exists():
        raise RuntimeError("Falha ao gerar o clipe.")
    return out_path
