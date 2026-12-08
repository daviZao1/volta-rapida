"""
Gera um arquivo MP4 de teste no formato da GoPro HERO10 (só a trilha de telemetria GPMF),
a partir de uma sessão real do MyChron. Serve para testar o caminho GoPro inteiro sem
precisar de um vídeo de verdade.

Simula o que a câmera grava de verdade:
  GPS5 a 18 Hz com ruído de posição (~1,5 m) e de velocidade (~0,4 km/h)
  ACCL e GYRO a 200 Hz, câmera montada inclinada 20° e girada 90°, com vibração do motor
"""
from __future__ import annotations

import struct
from pathlib import Path

import numpy as np
import pandas as pd


# ----------------------------------------------------------------- GPMF (chave-tipo-tamanho-repetição)
def klv(key: bytes, typ: str, size: int, repeat: int, data: bytes) -> bytes:
    pad = (-len(data)) % 4
    return key + struct.pack(">cBH", typ.encode() if typ != "\0" else b"\0", size, repeat) + data + b"\0" * pad


def nest(key: bytes, body: bytes) -> bytes:
    # contêiner: tipo 0, tamanho 1 byte, repetição = nº de bytes
    return key + struct.pack(">cBH", b"\0", 1, len(body)) + body


def gps_payload(rows: np.ndarray, utc: str) -> bytes:
    scal = [10_000_000, 10_000_000, 1000, 1000, 100]
    data = b"".join(struct.pack(">5l", *[int(round(v * s)) for v, s in zip(r, scal)]) for r in rows)
    body = (klv(b"STNM", "c", 25, 1, b"GPS (Lat., Long., Alt.)  ")
            + klv(b"GPSF", "L", 4, 1, struct.pack(">L", 3))
            + klv(b"GPSU", "U", 16, 1, utc.encode().ljust(16, b"0")[:16])
            + klv(b"GPSP", "S", 2, 1, struct.pack(">H", 120))
            + klv(b"SCAL", "l", 4, 5, struct.pack(">5l", *scal))
            + klv(b"GPS5", "l", 20, len(rows), data))
    return nest(b"STRM", body)


def imu_payload(key: bytes, rows: np.ndarray, scal: int) -> bytes:
    data = b"".join(struct.pack(">3h", *[int(np.clip(round(v * scal), -32768, 32767)) for v in r]) for r in rows)
    return nest(b"STRM", klv(b"SCAL", "s", 2, 1, struct.pack(">h", scal)) + klv(key, "s", 6, len(rows), data))


# ----------------------------------------------------------------- MP4 mínimo com trilha gpmd
def box(typ: bytes, body: bytes) -> bytes:
    return struct.pack(">I", 8 + len(body)) + typ + body


def full(typ: bytes, body: bytes, ver=0) -> bytes:
    return box(typ, struct.pack(">I", ver << 24) + body)


def write_mp4(path: Path, payloads: list[bytes], dur_ms: int = 1001):
    ftyp = box(b"ftyp", b"mp41" + struct.pack(">I", 0) + b"mp41")
    mdat_body = b"".join(payloads)
    mdat_off = len(ftyp) + 8
    offsets, o = [], mdat_off
    for p in payloads:
        offsets.append(o)
        o += len(p)
    n = len(payloads)
    stsd = full(b"stsd", struct.pack(">I", 1) + box(b"gpmd", b"\0" * 6 + struct.pack(">H", 1)))
    stts = full(b"stts", struct.pack(">III", 1, n, dur_ms))
    stsc = full(b"stsc", struct.pack(">IIII", 1, 1, 1, 1))
    stsz = full(b"stsz", struct.pack(">II", 0, n) + b"".join(struct.pack(">I", len(p)) for p in payloads))
    stco = full(b"stco", struct.pack(">I", n) + b"".join(struct.pack(">I", x) for x in offsets))
    stbl = box(b"stbl", stsd + stts + stsc + stsz + stco)
    minf = box(b"minf", stbl)
    mdhd = full(b"mdhd", struct.pack(">IIIIHH", 0, 0, 1000, n * dur_ms, 0, 0))
    hdlr = full(b"hdlr", struct.pack(">I", 0) + b"meta" + b"\0" * 12 + b"GoPro MET\0")
    trak = box(b"trak", box(b"mdia", mdhd + hdlr + minf))
    mvhd = full(b"mvhd", struct.pack(">IIII", 0, 0, 1000, n * dur_ms) + b"\0" * 80)
    moov = box(b"moov", mvhd + trak)
    path.write_bytes(ftyp + box(b"mdat", mdat_body) + moov)


# ----------------------------------------------------------------- simulação a partir do MyChron
def simulate_hero10(session, t0: float, seconds: float, out: Path, seed: int = 7,
                    chapters: int = 1) -> list[Path]:
    """Recorta [t0, t0+seconds] da sessão MyChron e grava como telemetria de uma HERO10."""
    rng = np.random.default_rng(seed)
    d = session.data
    d = d[(d["time_s"] >= t0) & (d["time_s"] <= t0 + seconds)].reset_index(drop=True)
    tt = d["time_s"].to_numpy() - t0
    lat0 = float(d["lat"].mean())
    # rumo e taxa de giro
    x = np.radians(d["lon"].to_numpy()) * 6_371_000 * np.cos(np.radians(lat0))
    y = np.radians(d["lat"].to_numpy()) * 6_371_000
    hdg = np.unwrap(np.arctan2(np.gradient(x), np.gradient(y)))
    v = d["speed_kmh"].to_numpy() / 3.6
    yaw = np.gradient(hdg, tt)
    a_lat = v * yaw
    a_lon = np.gradient(v, tt)

    # GPS 18 Hz
    tg = np.arange(0, seconds, 1 / 18.18)
    m_per_deg_lat = 111_320.0
    m_per_deg_lon = 111_320.0 * np.cos(np.radians(lat0))
    lat = np.interp(tg, tt, d["lat"]) + rng.normal(0, 1.2, len(tg)) / m_per_deg_lat
    lon = np.interp(tg, tt, d["lon"]) + rng.normal(0, 1.2, len(tg)) / m_per_deg_lon
    spd = np.clip(np.interp(tg, tt, v) + rng.normal(0, 0.11, len(tg)), 0, None)
    gps = np.column_stack([lat, lon, np.full(len(tg), 15.0), spd, spd])

    # IMU 200 Hz no referencial da câmera (inclinada 20°, girada 90°)
    ti = np.arange(0, seconds, 1 / 200)
    fwd = np.interp(ti, tt, a_lon)
    left = np.interp(ti, tt, a_lat)
    up = np.full(len(ti), 9.80665)
    yawi = np.interp(ti, tt, yaw)
    pitch, rot = np.radians(20), np.radians(90)
    Rz = np.array([[np.cos(rot), -np.sin(rot), 0], [np.sin(rot), np.cos(rot), 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, np.cos(pitch), -np.sin(pitch)], [0, np.sin(pitch), np.cos(pitch)]])
    R = Rx @ Rz
    acc = (R @ np.vstack([fwd, left, up])).T + rng.normal(0, 2.0, (len(ti), 3))  # vibração
    gyr = (R @ np.vstack([np.zeros_like(yawi), np.zeros_like(yawi), yawi])).T + rng.normal(0, 0.05, (len(ti), 3))

    # pedaços de ~1 s
    n_pay = int(np.ceil(seconds / 1.001))
    payloads = []
    for k in range(n_pay):
        a, b = k * 1.001, (k + 1) * 1.001
        gsel = (tg >= a) & (tg < b)
        isel = (ti >= a) & (ti < b)
        if not gsel.any():
            break
        utc = f"260318{14 + int((a + 600) // 3600):02d}{int(((a + 600) % 3600) // 60):02d}{(a + 600) % 60:06.3f}"
        body = (klv(b"DVNM", "c", 12, 1, b"HERO10 Black")
                + gps_payload(gps[gsel], utc)
                + imu_payload(b"ACCL", acc[isel], 418)
                + imu_payload(b"GYRO", gyr[isel], 939))
        payloads.append(nest(b"DEVC", body))

    out.parent.mkdir(parents=True, exist_ok=True)
    files = []
    per = int(np.ceil(len(payloads) / chapters))
    for c in range(chapters):
        name = out if chapters == 1 else out.with_name(f"GX{c + 1:02d}{out.stem[-4:]}.MP4")
        write_mp4(name, payloads[c * per:(c + 1) * per])
        files.append(name)
    return files


# ----------------------------------------------------------------- juntar telemetria a um vídeo real
def _children(b: bytes, start: int, end: int):
    p = start
    while p + 8 <= end:
        sz, t = struct.unpack(">I4s", b[p:p + 8])
        yield t, p, sz
        p += sz


def _shift_chunk_offsets(moov: bytearray, start: int, end: int, delta: int):
    """Soma delta a todos os stco/co64 (posições dos pedaços de vídeo) dentro do moov."""
    for t, p, sz in list(_children(moov, start, end)):
        if t in (b"trak", b"mdia", b"minf", b"stbl"):
            _shift_chunk_offsets(moov, p + 8, p + sz, delta)
        elif t == b"stco":
            n = struct.unpack(">I", moov[p + 12:p + 16])[0]
            for i in range(n):
                q = p + 16 + 4 * i
                moov[q:q + 4] = struct.pack(">I", struct.unpack(">I", moov[q:q + 4])[0] + delta)
        elif t == b"co64":
            n = struct.unpack(">I", moov[p + 12:p + 16])[0]
            for i in range(n):
                q = p + 16 + 8 * i
                moov[q:q + 8] = struct.pack(">Q", struct.unpack(">Q", moov[q:q + 8])[0] + delta)


def mux_with_video(video: Path, gpmd_mp4: Path, out: Path):
    """
    Cria um MP4 com o vídeo de `video` + a trilha de telemetria de `gpmd_mp4` (gerada por simulate_hero10).
    Resultado: arquivo que toca no navegador E tem a telemetria, como um vídeo GoPro de verdade.
    """
    vb = video.read_bytes()
    gb = gpmd_mp4.read_bytes()
    boxes = {t: (p, sz) for t, p, sz in _children(vb, 0, len(vb))}
    ftyp = vb[boxes[b"ftyp"][0]:boxes[b"ftyp"][0] + boxes[b"ftyp"][1]]
    mp, msz = boxes[b"mdat"]
    mdat_v = vb[mp:mp + msz]
    gboxes = {t: (p, sz) for t, p, sz in _children(gb, 0, len(gb))}
    gp, gsz = gboxes[b"mdat"]
    mdat_g = gb[gp:gp + gsz]
    # trak da telemetria (de dentro do moov do arquivo de telemetria)
    mvp, mvsz = gboxes[b"moov"]
    gtrak = next(gb[p:p + sz] for t, p, sz in _children(gb, mvp + 8, mvp + mvsz) if t == b"trak")
    gtrak = bytearray(gtrak)
    # novo layout: ftyp | mdat vídeo | mdat telemetria | moov
    new_mp = len(ftyp)
    new_gp = new_mp + len(mdat_v)
    _shift_chunk_offsets(gtrak, 8, len(gtrak), new_gp - gp)
    vmp, vmsz = boxes[b"moov"]
    vmoov = bytearray(vb[vmp:vmp + vmsz])
    _shift_chunk_offsets(vmoov, 8, len(vmoov), new_mp - mp)
    body = bytes(vmoov[8:]) + bytes(gtrak)
    moov = struct.pack(">I", 8 + len(body)) + b"moov" + body
    out.write_bytes(ftyp + mdat_v + mdat_g + moov)
