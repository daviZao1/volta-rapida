"""
Etapa 1 — Importação de CSV exportado pelo Race Studio (AiM / MyChron).

Formato esperado (Race Studio 3, "AiM CSV File"):
    1) Cabeçalho de metadados: "Chave","valor1","valor2",...
       (Session, Racer, Sample Rate, Beacon Markers, Segment Times...)
    2) Linha em branco
    3) Linha com nomes dos canais  (começa com "Time")
    4) Linha com unidades           (começa com "s")
    5) Linha em branco
    6) Dados

Uso:
    from core.importer import load_session
    s = load_session("data/samples/arquivo.csv")
    s.data      # DataFrame padronizado
    s.issues    # relatório de validação
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

import numpy as np
import pandas as pd

from core.column_map import (
    SPEC_BY_KEY,
    STANDARD_CHANNELS,
    UNIT_CONVERSIONS,
    load_confirmed_map,
)
from core.models import Issue, Session, SessionMetadata

# ---------------------------------------------------------------------------
# 1. Leitura bruta do arquivo
# ---------------------------------------------------------------------------
def _read_text(path_or_buffer) -> str:
    """Lê o arquivo como texto, tentando UTF-8 e caindo para Latin-1 (Windows antigo)."""
    if hasattr(path_or_buffer, "read"):  # upload do Streamlit / arquivo aberto
        raw = path_or_buffer.read()
    else:
        raw = Path(path_or_buffer).read_bytes()
    if isinstance(raw, str):
        return raw
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("Não foi possível decodificar o arquivo (nem UTF-8 nem Latin-1).")


def _detect_delimiter(lines: list[str]) -> str:
    """Detecta ',' ou ';' pela linha mais longa do início do arquivo."""
    sample = max(lines[:40], key=len)
    return ";" if sample.count(";") > sample.count(",") else ","


def _find_header_row(lines: list[str], delim: str) -> int:
    """
    Acha a linha com os nomes dos canais: primeiro campo == "Time" e com muitas colunas.
    (Cuidado: o metadado "Time","2:13 PM" também começa com "Time", mas só tem 2 campos.)
    """
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        fields = next(csv.reader([line], delimiter=delim))
        if fields and fields[0].strip().lower() == "time" and len(fields) >= 5:
            return i
    raise ValueError("Linha de cabeçalho dos canais (começando com 'Time') não encontrada.")


def _parse_lap_time(txt: str) -> float | None:
    """Converte '1:13.975' ou '0:58.622' ou '58.6' em segundos."""
    txt = txt.strip()
    m = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)", txt)
    if not m:
        return None
    minutes = int(m.group(1)) if m.group(1) else 0
    return minutes * 60 + float(m.group(2))


def _to_float(txt: str | None) -> float | None:
    try:
        return float(str(txt).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _parse_metadata(lines: list[str], delim: str) -> SessionMetadata:
    raw: dict[str, list[str]] = {}
    for line in lines:
        if not line.strip():
            continue
        fields = next(csv.reader([line], delimiter=delim))
        if fields:
            raw[fields[0].strip()] = [f.strip() for f in fields[1:]]

    def first(key):
        v = raw.get(key)
        return v[0] if v and v[0] != "" else None

    beacons = [x for x in (_to_float(v) for v in raw.get("Beacon Markers", [])) if x is not None]
    segments = [x for x in (_parse_lap_time(v) for v in raw.get("Segment Times", [])) if x is not None]
    return SessionMetadata(
        raw=raw,
        session=first("Session"),
        racer=first("Racer"),
        vehicle=first("Vehicle"),
        date=first("Date"),
        time=first("Time"),
        sample_rate_hz=_to_float(first("Sample Rate")),
        duration_s=_to_float(first("Duration")),
        beacon_markers_s=beacons,
        segment_times_s=segments,
    )


def _unique_names(names: list[str]) -> tuple[list[str], dict[str, str]]:
    """
    O Race Studio repete canais (ex.: um 2º bloco "GPS Speed", "GPS Latitude"...).
    Mantemos o 1º com o nome original e renomeamos os seguintes para "Nome [2]", "Nome [3]".
    Retorna (nomes_únicos, {nome_duplicado: nome_original}).
    """
    seen: dict[str, int] = {}
    out, dups = [], {}
    for n in names:
        n = n.strip()
        if n in seen:
            seen[n] += 1
            new = f"{n} [{seen[n]}]"
            out.append(new)
            dups[new] = n
        else:
            seen[n] = 1
            out.append(n)
    return out, dups


# ---------------------------------------------------------------------------
# 2. Mapeamento de colunas
# ---------------------------------------------------------------------------
def _has_data(s: pd.Series) -> bool:
    """Canal 'com dados' = tem algum valor não nulo e diferente de zero."""
    s = pd.to_numeric(s, errors="coerce")
    return bool(s.notna().any() and (s.fillna(0) != 0).any())


def suggest_mapping(raw: pd.DataFrame) -> dict[str, str | None]:
    """
    Sugere canal_padrão -> coluna_original.
    Escolhe o 1º candidato que existe no arquivo E tem dados (canais zerados = sensor ausente).
    """
    mapping: dict[str, str | None] = {}
    for spec in STANDARD_CHANNELS:
        chosen = None
        for cand in spec.candidates:
            if cand in raw.columns and _has_data(raw[cand]):
                chosen = cand
                break
        mapping[spec.key] = chosen
    return mapping


# ---------------------------------------------------------------------------
# 3. Construção do DataFrame padronizado
# ---------------------------------------------------------------------------
def _standardize(raw: pd.DataFrame, mapping: dict, units: dict, issues: list[Issue]) -> pd.DataFrame:
    data = pd.DataFrame(index=raw.index)
    for key, col in mapping.items():
        if not col:
            continue
        spec = SPEC_BY_KEY[key]
        s = pd.to_numeric(raw[col], errors="coerce").astype(float)
        file_unit = units.get(col, "").strip()
        conv = UNIT_CONVERSIONS.get((file_unit, spec.unit))
        if conv:
            s = conv(s)
            issues.append(Issue("info", f"'{col}' convertido de {file_unit} para {spec.unit}.", key))
        elif file_unit and spec.unit not in ("raw", "") and file_unit != spec.unit:
            issues.append(Issue(
                "aviso",
                f"'{col}' está em '{file_unit}', esperado '{spec.unit}', e não há conversão conhecida. "
                "Valores mantidos como estão — confirme a unidade.",
                key,
            ))
        data[key] = s
    return data


# ---------------------------------------------------------------------------
# 4. Validação
# ---------------------------------------------------------------------------
def validate(session: Session) -> list[Issue]:
    issues: list[Issue] = []
    d, raw, meta, mapping = session.data, session.raw, session.metadata, session.mapping

    # --- Canais obrigatórios / opcionais ---
    for spec in STANDARD_CHANNELS:
        if mapping.get(spec.key) is None:
            if spec.required:
                issues.append(Issue("erro", f"Canal obrigatório ausente: {spec.label}.", spec.key))
            else:
                issues.append(Issue("aviso", f"{spec.label}: não encontrado ou sem dados (todo zero).", spec.key))

    if any(i.level == "erro" for i in issues):
        return issues  # sem os obrigatórios não dá pra validar o resto

    # --- Tempo e taxa de amostragem ---
    t = d["time_s"].to_numpy()
    dt = np.diff(t)
    if np.any(dt <= 0):
        issues.append(Issue("erro", f"Tempo não é crescente em {int(np.sum(dt <= 0))} ponto(s).", "time_s"))
    med_dt = float(np.median(dt))
    rate = 1 / med_dt if med_dt > 0 else float("nan")
    issues.append(Issue("info", f"Taxa de amostragem medida: {rate:.1f} Hz ({len(d)} amostras, {t[-1]-t[0]:.1f} s)."))
    if meta.sample_rate_hz and abs(rate - meta.sample_rate_hz) > 0.5:
        issues.append(Issue("aviso", f"Taxa medida ({rate:.1f} Hz) difere da declarada ({meta.sample_rate_hz} Hz)."))
    gaps = int(np.sum(dt > 1.5 * med_dt))
    if gaps:
        issues.append(Issue("aviso", f"{gaps} buraco(s) na amostragem (intervalo > 1,5× o normal).", "time_s"))

    # --- Valores nulos e fora da faixa ---
    for key in d.columns:
        spec = SPEC_BY_KEY[key]
        s = d[key]
        n_nan = int(s.isna().sum())
        if n_nan:
            issues.append(Issue("aviso", f"{spec.label}: {n_nan} valor(es) vazio(s)/não numérico(s).", key))
        if spec.valid_range:
            lo, hi = spec.valid_range
            out = int(((s < lo) | (s > hi)).sum())
            if out:
                issues.append(Issue(
                    "aviso",
                    f"{spec.label}: {out} amostra(s) fora da faixa plausível [{lo}, {hi}] {spec.unit} "
                    f"(mín {s.min():.2f}, máx {s.max():.2f}).",
                    key,
                ))

    # --- Distância ---
    # Coerência: distância do canal vs. distância calculada integrando a velocidade.
    # Pega erro de unidade (ex.: m/s rotulado como km/h).
    if "dist_m" in d:
        dist = d["dist_m"].to_numpy()
        if np.any(np.diff(dist) < -1):
            issues.append(Issue("aviso", "Distância diminui em algum ponto (deveria só crescer).", "dist_m"))
        integ = float(np.nansum(d["speed_kmh"].to_numpy()[1:] / 3.6 * dt))
        total = float(dist[-1] - dist[0])
        if total > 100:
            ratio = integ / total
            if abs(ratio - 1) > 0.05:
                issues.append(Issue("aviso", f"Velocidade integrada dá {ratio:.2f}× a distância do canal. "
                                    "Possível unidade errada.", "speed_kmh"))
            else:
                issues.append(Issue("info", f"Velocidade e distância coerentes (razão {ratio:.2f}). "
                                    f"Distância total: {total/1000:.2f} km."))
    else:
        issues.append(Issue("info", "Sem canal de distância: será calculada integrando a velocidade."))

    # --- GPS (só para o mapa) ---
    if "lat" in d and "lon" in d:
        lat, lon = d["lat"].to_numpy(), d["lon"].to_numpy()
        zeros = int(np.sum((lat == 0) | (lon == 0)))
        if zeros:
            issues.append(Issue("aviso", f"{zeros} amostra(s) com GPS zerado (sem sinal): o mapa terá falhas.", "lat"))
        la, lo = np.radians(lat), np.radians(lon)
        step = 6_371_000 * np.hypot(np.diff(la), np.diff(lo) * np.cos(la[:-1]))
        jumps = int(np.sum(step / np.where(dt > 0, dt, np.nan) * 3.6 > 200))
        if jumps:
            issues.append(Issue("aviso", f"{jumps} salto(s) de posição GPS: o mapa pode ter riscos.", "lat"))
    else:
        issues.append(Issue("info", "Sem latitude/longitude: o mapa da pista não estará disponível."))

    parado = float((d["speed_kmh"] < 5).mean())
    issues.append(Issue("info", f"{parado:.1%} da sessão com o kart parado (< 5 km/h)."))

    # --- Canais duplicados com escala diferente ---
    used_cols = {c for c in mapping.values() if c}
    for dup_name, orig in session_dup_map(raw).items():
        if orig not in used_cols:
            continue  # só interessa duplicado de canal que o app usa
        a = pd.to_numeric(raw[orig], errors="coerce")
        b = pd.to_numeric(raw[dup_name], errors="coerce")
        m = a.abs() > 1e-3
        if m.sum() >= 5:
            r = float(np.median(b[m] / a[m]))
            # Diferença pequena = filtragem diferente (normal). Grande = escala/unidade diferente.
            if abs(r - 1) > 0.2:
                issues.append(Issue(
                    "aviso",
                    f"Canal duplicado '{dup_name}' vale {r:.3g}× '{orig}' apesar da mesma unidade "
                    f"('{session.units.get(dup_name, '')}'). Usando o primeiro bloco e ignorando o duplicado.",
                ))

    # --- Beacon markers ---
    if meta.beacon_markers_s:
        n = len(meta.beacon_markers_s)
        issues.append(Issue("info", f"Cabeçalho traz {n} marcadores de volta (Beacon Markers)."))
        if meta.duration_s and abs(meta.beacon_markers_s[-1] - meta.duration_s) > 1:
            issues.append(Issue("aviso", "Último marcador de volta não coincide com a duração da sessão."))
        if meta.segment_times_s and len(meta.segment_times_s) != n:
            issues.append(Issue("aviso", "Quantidade de Segment Times diferente de Beacon Markers."))
    else:
        issues.append(Issue("erro", "Sem Beacon Markers no cabeçalho: não dá para separar as voltas. "
                            "Exporte a sessão com os tempos de volta pelo Race Studio."))

    # --- Canais sem dados (sensores não instalados) ---
    empty = [c for c in raw.columns if c != "Time" and not _has_data(raw[c])]
    if empty:
        issues.append(Issue("info", f"{len(empty)} canal(is) do arquivo estão vazios (todo zero) e foram ignorados."))

    return issues


def session_dup_map(raw: pd.DataFrame) -> dict[str, str]:
    """Recupera {duplicado: original} a partir dos nomes 'Nome [n]'."""
    out = {}
    for c in raw.columns:
        m = re.fullmatch(r"(.+) \[(\d+)\]", c)
        if m and m.group(1) in raw.columns:
            out[c] = m.group(1)
    return out


# ---------------------------------------------------------------------------
# 5. Função principal
# ---------------------------------------------------------------------------
def load_session(path_or_buffer, mapping: dict[str, str | None] | None = None,
                 use_saved_mapping: bool = True, source_name: str | None = None) -> Session:
    """
    Lê o CSV, sugere/aplica o mapeamento de colunas, padroniza unidades e valida.

    mapping            -> mapeamento explícito (ex.: vindo da tela de confirmação)
    use_saved_mapping  -> se True e não houver mapping explícito, usa config/column_map.json
    """
    text = _read_text(path_or_buffer)
    lines = text.splitlines()
    delim = _detect_delimiter(lines)
    h = _find_header_row(lines, delim)

    names = next(csv.reader([lines[h]], delimiter=delim))
    unit_row = next(csv.reader([lines[h + 1]], delimiter=delim)) if h + 1 < len(lines) else []
    has_units = bool(unit_row) and unit_row[0].strip().lower() in ("s", "sec", "ms")
    data_start = h + 2 if has_units else h + 1

    unique, _ = _unique_names(names)
    units = {n: (unit_row[i].strip() if has_units and i < len(unit_row) else "") for i, n in enumerate(unique)}

    # Decimal com vírgula só é possível quando o separador é ';'
    decimal = "," if delim == ";" and re.search(r"\d,\d", "\n".join(lines[data_start:data_start + 20])) else "."
    raw = pd.read_csv(
        io.StringIO("\n".join(lines[data_start:])),
        sep=delim, decimal=decimal, header=None, names=unique,
        skip_blank_lines=True, low_memory=False,
    )
    raw = raw.apply(pd.to_numeric, errors="coerce")

    metadata = _parse_metadata(lines[:h], delim)

    issues: list[Issue] = []
    if mapping is None and use_saved_mapping:
        saved = load_confirmed_map()
        if saved:
            mapping = saved
            issues.append(Issue("info", "Usando mapeamento de colunas confirmado anteriormente (config/column_map.json)."))
    if mapping is None:
        mapping = suggest_mapping(raw)
    # Ignora canais que o app não usa mais (ex.: mapeamento salvo numa versão antiga)
    suggested = suggest_mapping(raw)
    mapping = {spec.key: mapping.get(spec.key, suggested[spec.key]) for spec in STANDARD_CHANNELS}
    # Coluna mapeada que não existe neste arquivo -> descarta e avisa
    for k, col in list(mapping.items()):
        if col and col not in raw.columns:
            issues.append(Issue("aviso", f"Coluna '{col}' (mapeada para {k}) não existe neste arquivo.", k))
            mapping[k] = None

    data = _standardize(raw, mapping, units, issues)
    session = Session(
        source_file=source_name or (str(path_or_buffer) if isinstance(path_or_buffer, (str, Path)) else "upload"),
        metadata=metadata, data=data, raw=raw, mapping=mapping, units=units,
    )
    session.issues = issues + validate(session)
    return session


def issues_frame(session: Session) -> pd.DataFrame:
    """Relatório de validação em tabela (útil para Streamlit/print)."""
    order = {"erro": 0, "aviso": 1, "info": 2}
    rows = [{"nível": i.level, "canal": i.channel or "", "mensagem": i.message} for i in session.issues]
    df = pd.DataFrame(rows, columns=["nível", "canal", "mensagem"])
    return df.sort_values("nível", key=lambda s: s.map(order), kind="stable").reset_index(drop=True)


def mapping_frame(session: Session) -> pd.DataFrame:
    """Tabela canal padrão -> coluna original -> unidade, para confirmação."""
    rows = []
    for spec in STANDARD_CHANNELS:
        col = session.mapping.get(spec.key)
        rows.append({
            "canal_padrao": spec.key,
            "descricao": spec.label,
            "coluna_no_csv": col or "",
            "unidade_no_csv": session.units.get(col, "") if col else "",
            "unidade_app": spec.unit,
            "obrigatorio": "sim" if spec.required else "",
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":  # teste rápido via terminal: python -m core.importer arquivo.csv
    import sys
    s = load_session(sys.argv[1], use_saved_mapping=False)
    pd.set_option("display.width", 200, "display.max_colwidth", 140)
    print(mapping_frame(s).to_string(index=False))
    print()
    print(issues_frame(s).to_string(index=False))
