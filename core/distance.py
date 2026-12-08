"""
Distância percorrida.

Usamos a distância (não o tempo) como eixo X dos gráficos, para que as voltas
fiquem alinhadas pelo ponto da pista.

Fonte: canal de distância do MyChron ("Distance on GPS Speed").
Se ele não existir, calculamos integrando a velocidade no tempo.
"""
import numpy as np
import pandas as pd


def add_distance(data: pd.DataFrame) -> pd.DataFrame:
    """Garante a coluna 'dist_m' (distância acumulada na sessão, em metros)."""
    out = data.copy()
    if "dist_m" not in out or out["dist_m"].isna().all():
        dt = np.diff(out["time_s"].to_numpy(), prepend=out["time_s"].iloc[0])
        out["dist_m"] = np.cumsum(out["speed_kmh"].fillna(0).to_numpy() / 3.6 * dt)
    return out


EARTH_RADIUS_M = 6_371_000.0


def to_local_xy(lat: np.ndarray, lon: np.ndarray, lat0: float, lon0: float) -> tuple[np.ndarray, np.ndarray]:
    """Converte lat/lon em metros (x = leste, y = norte) em torno de um ponto de referência (mapa)."""
    x = np.radians(np.asarray(lon) - lon0) * EARTH_RADIUS_M * np.cos(np.radians(lat0))
    y = np.radians(np.asarray(lat) - lat0) * EARTH_RADIUS_M
    return x, y
