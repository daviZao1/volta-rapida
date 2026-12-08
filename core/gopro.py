"""
Leitor de telemetria da GoPro (formato GPMF, gravado dentro do MP4).

A GoPro grava, junto com o vídeo, uma trilha de metadados ("gpmd") com:
  GPS5  (HERO5–HERO10): latitude, longitude, altitude, velocidade 2D, velocidade 3D  ~18 Hz
  GPS9  (HERO11/HERO13): as mesmas + dia, segundos, DOP, fix                         ~10 Hz
  ACCL  acelerômetro 3 eixos (m/s²)   ~200 Hz
  GYRO  giroscópio 3 eixos (rad/s)    ~200 Hz
A HERO12 não tem GPS (só ACCL/GYRO) — sem GPS não dá para separar voltas nem desenhar a pista.

Este leitor NÃO carrega o vídeo: ele lê só a estrutura do MP4 (caixa "moov") e depois
pula direto para os pedaços de telemetria. Um arquivo de 5 GB é lido em segundos e usa
poucos MB de memória.

Referência do formato: https://github.com/gopro/gpmf-parser (documentação oficial da GoPro).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

# tipos de valor do GPMF -> (formato struct big-endian, tamanho)
_TYPES = {
    "b": ("b", 1), "B": ("B", 1), "c": ("c", 1), "d": ("d", 8), "f": ("f", 4), "F": ("4s", 4),
    "j": ("q", 8), "J": ("Q", 8), "l": ("l", 4), "L": ("L", 4), "s": ("h", 2), "S": ("H", 2),
    "q": ("l", 4), "Q": ("q", 8),   # ponto fixo Q15.16 / Q31.32 (convertidos abaixo)
}
_CONTAINERS = {b"DEVC", b"STRM"}


class GoProError(Exception):
    pass


# ---------------------------------------------------------------------------
# 1. MP4: achar a trilha "gpmd" e onde ficam os pedaços de telemetria
# ---------------------------------------------------------------------------
def _boxes(f, start: int, end: int):
    """Percorre caixas MP4 entre start e end, devolvendo (tipo, início do conteúdo, fim)."""
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        hdr = f.read(8)
        if len(hdr) < 8:
            return
        size, typ = struct.unpack(">I4s", hdr)
        head = 8
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
            head = 16
        elif size == 0:
            size = end - pos
        if size < head:
            return
        yield typ, pos + head, pos + size
        pos += size


def _find(f, start, end, path: list[bytes]):
    """Primeira caixa que segue o caminho (ex.: [b'mdia', b'hdlr'])."""
    for typ, s, e in _boxes(f, start, end):
        if typ == path[0]:
            return (s, e) if len(path) == 1 else _find(f, s, e, path[1:])
    return None


def _full_box(f, s):
    f.seek(s)
    vf = f.read(4)
    return vf[0]  # versão


@dataclass
class _Track:
    timescale: int
    offsets: list[int]
    sizes: list[int]
    durations: list[int]      # duração de cada pedaço (em unidades do timescale)
    video_duration_s: float = 0.0


def _read_gpmd_track(path: Path) -> _Track:
    with open(path, "rb") as f:
        f.seek(0, 2)
        fsize = f.tell()
        moov = _find(f, 0, fsize, [b"moov"])
        if not moov:
            raise GoProError("Arquivo MP4 sem estrutura 'moov' (vídeo incompleto ou corrompido?).")
        mvhd_dur = 0.0
        mv = _find(f, *moov, [b"mvhd"])
        if mv:
            ver = _full_box(f, mv[0])
            f.seek(mv[0] + 4)
            if ver == 1:
                _, _, ts, dur = struct.unpack(">QQIQ", f.read(28))
            else:
                _, _, ts, dur = struct.unpack(">IIII", f.read(16))
            mvhd_dur = dur / ts if ts else 0.0

        for typ, s, e in _boxes(f, *moov):
            if typ != b"trak":
                continue
            stsd = _find(f, s, e, [b"mdia", b"minf", b"stbl", b"stsd"])
            if not stsd:
                continue
            f.seek(stsd[0] + 8 + 4)  # versão/flags + contagem, depois tamanho da 1ª entrada
            fmt = f.read(4)
            if fmt != b"gpmd":
                continue
            mdhd = _find(f, s, e, [b"mdia", b"mdhd"])
            ver = _full_box(f, mdhd[0])
            f.seek(mdhd[0] + 4)
            if ver == 1:
                _, _, timescale, _ = struct.unpack(">QQIQ", f.read(28))
            else:
                _, _, timescale, _ = struct.unpack(">IIII", f.read(16))
            stbl = _find(f, s, e, [b"mdia", b"minf", b"stbl"])

            # tamanhos dos pedaços
            sz = _find(f, *stbl, [b"stsz"])
            f.seek(sz[0] + 4)
            fixed, count = struct.unpack(">II", f.read(8))
            sizes = [fixed] * count if fixed else list(struct.unpack(f">{count}I", f.read(4 * count)))
            # posições dos blocos (chunks)
            co = _find(f, *stbl, [b"stco"])
            if co:
                f.seek(co[0] + 4)
                n = struct.unpack(">I", f.read(4))[0]
                chunk_off = list(struct.unpack(f">{n}I", f.read(4 * n)))
            else:
                co = _find(f, *stbl, [b"co64"])
                f.seek(co[0] + 4)
                n = struct.unpack(">I", f.read(4))[0]
                chunk_off = list(struct.unpack(f">{n}Q", f.read(8 * n)))
            # quantos pedaços por bloco
            sc = _find(f, *stbl, [b"stsc"])
            f.seek(sc[0] + 4)
            n = struct.unpack(">I", f.read(4))[0]
            stsc = [struct.unpack(">III", f.read(12)) for _ in range(n)]
            offsets, k = [], 0
            for i, (first, per_chunk, _) in enumerate(stsc):
                last = stsc[i + 1][0] - 1 if i + 1 < len(stsc) else len(chunk_off)
                for chunk in range(first, last + 1):
                    off = chunk_off[chunk - 1]
                    for _ in range(per_chunk):
                        if k >= len(sizes):
                            break
                        offsets.append(off)
                        off += sizes[k]
                        k += 1
            # duração de cada pedaço
            st = _find(f, *stbl, [b"stts"])
            f.seek(st[0] + 4)
            n = struct.unpack(">I", f.read(4))[0]
            durations = []
            for _ in range(n):
                c, d = struct.unpack(">II", f.read(8))
                durations += [d] * c
            durations = (durations + [durations[-1] if durations else timescale] * len(sizes))[:len(sizes)]
            return _Track(timescale, offsets[:len(sizes)], sizes, durations, mvhd_dur)
    raise GoProError(
        "Este vídeo não tem a telemetria da GoPro (GPS e acelerômetro). Isso acontece quando o vídeo foi "
        "exportado ou editado por um app (CapCut, Quik, galeria do celular, WhatsApp) ou gravado por outra câmera. "
        "Use o arquivo ORIGINAL do cartão de memória da câmera (nome tipo GX010123.MP4). "
        "Se você tem MyChron, carregue o CSV e anexe este vídeo em 'Vídeo onboard' para ver os dois juntos.")


# ---------------------------------------------------------------------------
# 2. GPMF: decodificar os blocos chave-tipo-tamanho-repetição
# ---------------------------------------------------------------------------
def _decode_values(typ: str, size: int, repeat: int, data: bytes, complex_type: str | None):
    """Devolve lista de linhas (cada linha = lista de valores) de um item GPMF."""
    if typ == "c":
        return data[: size * repeat].decode("latin-1", "ignore").rstrip("\x00")
    if typ == "U":
        return data[:16].decode("latin-1", "ignore")
    if typ == "?":
        if not complex_type:
            return None
        fmts = [_TYPES[t][0] for t in complex_type]
        fmt = ">" + "".join(fmts)
        step = struct.calcsize(fmt)
        return [list(struct.unpack_from(fmt, data, i * size)) for i in range(repeat) if i * size + step <= len(data)]
    if typ not in _TYPES:
        return None
    sfmt, tsize = _TYPES[typ]
    per = size // tsize
    vals = struct.unpack(f">{per * repeat}{sfmt[-1] if sfmt != '4s' else 's'}", data[: per * repeat * tsize]) \
        if sfmt != "4s" else [data[i:i + 4] for i in range(0, per * repeat * 4, 4)]
    vals = list(vals)
    if typ == "q":
        vals = [v / 65536.0 for v in vals]
    elif typ == "Q":
        vals = [v / 4294967296.0 for v in vals]
    return [vals[i * per:(i + 1) * per] for i in range(repeat)]


def _walk(buf: bytes, start: int, end: int, out: dict, sticky: dict):
    """Percorre um trecho GPMF; acumula dados por fluxo (GPS5, GPS9, ACCL, GYRO)."""
    pos = start
    while pos + 8 <= end:
        key = buf[pos:pos + 4]
        typ = chr(buf[pos + 4]) if buf[pos + 4] else "\x00"
        size = buf[pos + 5]
        repeat = struct.unpack(">H", buf[pos + 6:pos + 8])[0]
        length = size * repeat
        dstart = pos + 8
        dend = dstart + length
        nxt = dstart + ((length + 3) & ~3)
        if key == b"\x00\x00\x00\x00":
            break
        if typ == "\x00" or key in _CONTAINERS:
            _walk(buf, dstart, dend, out, dict(sticky) if key == b"STRM" else sticky)
        else:
            k = key.decode("latin-1")
            vals = _decode_values(typ, size, repeat, buf[dstart:dend], sticky.get("TYPE"))
            if k in ("GPS5", "GPS9", "ACCL", "GYRO"):
                scal = sticky.get("SCAL", [[1]])
                scal = np.array([s[0] for s in scal] if len(scal) > 1 else scal[0], dtype=float)
                arr = np.asarray(vals, dtype=float)
                if arr.ndim == 2 and arr.size:
                    arr = arr / (scal if scal.size in (1, arr.shape[1]) else scal[0])
                    out.setdefault(k, []).append({"data": arr, "fix": sticky.get("GPSF"),
                                                  "dop": sticky.get("GPSP"), "orin": sticky.get("ORIN")})
            else:
                if k == "TYPE" and isinstance(vals, str):
                    sticky[k] = vals
                elif k in ("SCAL", "GPSF", "GPSP", "ORIN", "STNM", "SIUN"):
                    if k == "SCAL":
                        sticky[k] = vals if isinstance(vals, list) else [[1]]
                    elif k in ("GPSF", "GPSP"):
                        sticky[k] = float(vals[0][0]) if isinstance(vals, list) and vals else None
                    else:
                        sticky[k] = vals
                elif k == "DVNM" and isinstance(vals, str):
                    out.setdefault("_device", vals)
                elif k == "GPSU" and isinstance(vals, str):
                    out.setdefault("_gpsu", vals)   # data/hora UTC do GPS: "yymmddhhmmss.sss"
        pos = nxt


# ---------------------------------------------------------------------------
# 3. Função principal
# ---------------------------------------------------------------------------
@dataclass
class GoProTelemetry:
    source: str
    device: str
    video_duration_s: float
    gps: pd.DataFrame            # time_s, lat, lon, alt, speed_kmh, fix, dop
    accl: pd.DataFrame           # time_s, x, y, z (m/s²)
    gyro: pd.DataFrame           # time_s, x, y, z (rad/s)
    gps_kind: str = ""           # "GPS5" ou "GPS9"
    notes: list[str] = field(default_factory=list)
    utc: str = ""                # 1º horário UTC do GPS (yymmddhhmmss.sss), se houver


def _timeline(payload_times: list[tuple[float, float]], blocks: list[dict]) -> np.ndarray:
    """Distribui as amostras de cada pedaço (~1 s) igualmente dentro da duração do pedaço."""
    ts = []
    for (t0, dur), b in zip(payload_times, blocks):
        n = len(b["data"])
        ts.append(t0 + np.arange(n) * (dur / n))
    return np.concatenate(ts) if ts else np.array([])


def read_gopro(path: str | Path) -> GoProTelemetry:
    path = Path(path)
    tr = _read_gpmd_track(path)
    streams = {k: [] for k in ("GPS5", "GPS9", "ACCL", "GYRO")}
    times = {k: [] for k in streams}
    device = ""
    gpsu = ""
    t = 0.0
    with open(path, "rb") as f:
        for off, size, dur in zip(tr.offsets, tr.sizes, tr.durations):
            f.seek(off)
            buf = f.read(size)
            out: dict = {}
            _walk(buf, 0, len(buf), out, {})
            device = device or out.get("_device", "")
            gpsu = gpsu or out.get("_gpsu", "")
            d = dur / tr.timescale
            for k in streams:
                for blk in out.get(k, []):
                    streams[k].append(blk)
                    times[k].append((t, d))
            t += d

    notes = []
    gps_kind = "GPS9" if streams["GPS9"] else ("GPS5" if streams["GPS5"] else "")
    if gps_kind:
        tt = _timeline(times[gps_kind], streams[gps_kind])
        data = np.vstack([b["data"] for b in streams[gps_kind]])
        if gps_kind == "GPS9":
            fix = data[:, 8]
            dop = data[:, 7]
        else:
            fix = np.concatenate([[b["fix"] if b["fix"] is not None else 3] * len(b["data"]) for b in streams["GPS5"]])
            dop = np.concatenate([[(b["dop"] or 0) / 100.0] * len(b["data"]) for b in streams["GPS5"]])
        gps = pd.DataFrame({"time_s": tt, "lat": data[:, 0], "lon": data[:, 1], "alt": data[:, 2],
                            "speed_kmh": data[:, 3] * 3.6, "fix": fix, "dop": dop})
    else:
        gps = pd.DataFrame(columns=["time_s", "lat", "lon", "alt", "speed_kmh", "fix", "dop"])
        notes.append("Sem GPS neste vídeo (a HERO12 não tem GPS, ou o GPS estava desligado).")

    def imu(k):
        if not streams[k]:
            return pd.DataFrame(columns=["time_s", "x", "y", "z"])
        tt = _timeline(times[k], streams[k])
        data = np.vstack([b["data"] for b in streams[k]])[:, :3]
        return pd.DataFrame({"time_s": tt, "x": data[:, 0], "y": data[:, 1], "z": data[:, 2]})

    return GoProTelemetry(source=str(path), device=device, video_duration_s=tr.video_duration_s or t,
                          gps=gps, accl=imu("ACCL"), gyro=imu("GYRO"), gps_kind=gps_kind, notes=notes, utc=gpsu)


def read_gopro_chapters(paths: list[str | Path]) -> tuple[GoProTelemetry, list[tuple[str, float]]]:
    """
    A GoPro divide gravações longas em capítulos de ~4 GB (GX010123.MP4, GX020123.MP4...).
    Junta os capítulos numa telemetria só. Devolve também [(arquivo, início em s)] para o vídeo.
    """
    parts, offsets, t0 = [], [], 0.0
    for p in sorted(map(str, paths), key=chapter_order):
        g = read_gopro(p)
        for df in (g.gps, g.accl, g.gyro):
            if len(df):
                df["time_s"] = df["time_s"] + t0
        parts.append(g)
        offsets.append((p, t0))
        t0 += g.video_duration_s
    first = parts[0]
    cat = lambda attr: pd.concat([getattr(g, attr) for g in parts], ignore_index=True)
    return GoProTelemetry(source=first.source, device=first.device, video_duration_s=t0, gps=cat("gps"),
                          accl=cat("accl"), gyro=cat("gyro"), gps_kind=first.gps_kind,
                          notes=sum((g.notes for g in parts), []), utc=first.utc), offsets


def chapter_order(path: str) -> tuple:
    """GX010123 -> (0123, 01): mesma gravação em sequência de capítulos."""
    name = Path(path).stem.upper()
    if len(name) >= 8 and name[:2] in ("GX", "GH", "GP", "GL") and name[2:].isdigit():
        return (name[4:], name[2:4])
    return (name, "")
