"""
Biblioteca de sessões: cada arquivo aberto fica guardado (data/library/) com um resumo
(piloto, pista, data, melhor volta, nº de voltas), para reabrir e comparar depois.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

LIB_DIR = Path(__file__).resolve().parent.parent / "data" / "library"
INDEX = LIB_DIR / "index.json"


def _load() -> dict:
    try:
        return json.loads(INDEX.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(idx: dict) -> None:
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")


def file_id(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()[:12]


def add(data: bytes, name: str, session, laps, best, source: str = "MyChron", owner: str = "") -> str:
    """Guarda o arquivo e o resumo. Retorna o id (o mesmo arquivo nunca é guardado duas vezes)."""
    fid = file_id(data) + (f"-{owner[:8]}" if owner else "")
    idx = _load()
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    path = LIB_DIR / f"{fid}{Path(name).suffix or '.csv'}"
    if not path.exists():
        path.write_bytes(data)
    md = session.metadata
    old = idx.get(fid, {})
    idx[fid] = {
        "id": fid, "arquivo": name, "caminho": path.name, "fonte": source,
        "piloto": old.get("piloto") or md.racer or "—",
        "pista": md.session or "—",
        "data": md.date or "", "hora": md.time or "",
        "melhor_s": best.lap_time_s if best else None,
        "voltas": len(laps),
        "adicionado": old.get("adicionado") or datetime.now().isoformat(timespec="seconds"),
        "rotulo": old.get("rotulo", ""),
        "dono": owner,
    }
    _save(idx)
    return fid


def add_path(src: Path, name: str, session, laps, best, source: str = "MyChron") -> str:
    return add(Path(src).read_bytes(), name, session, laps, best, source)


def entries(owner: str | None = None) -> list[dict]:
    """Mais recentes primeiro. owner -> só as sessões dessa conta (None = todas)."""
    es = [e for e in _load().values() if owner is None or e.get("dono", "") == owner]
    return sorted(es, key=lambda e: e.get("adicionado", ""), reverse=True)


def path_of(fid: str) -> Path | None:
    e = _load().get(fid)
    return LIB_DIR / e["caminho"] if e else None


def update(fid: str, **fields) -> None:
    idx = _load()
    if fid in idx:
        idx[fid].update({k: v for k, v in fields.items() if k in ("piloto", "rotulo")})
        _save(idx)


def remove(fid: str) -> None:
    idx = _load()
    e = idx.pop(fid, None)
    if e:
        (LIB_DIR / e["caminho"]).unlink(missing_ok=True)
        _save(idx)


def clear_all() -> None:
    shutil.rmtree(LIB_DIR, ignore_errors=True)
