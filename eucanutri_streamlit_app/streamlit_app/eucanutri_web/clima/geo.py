"""Distâncias (Haversine) e coordenadas WGS84 dos talhões (geometrias em EPSG:3763 na base de dados)."""
import math

from pyproj import Transformer

from eucanutri_web import ponte  # noqa: F401
from eucanutri_app.dominio.talhao import geometria

RAIO_TERRA_KM = 6371.0088
_PARA_4326 = Transformer.from_crs(3763, 4326, always_xy=True)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RAIO_TERRA_KM * math.asin(math.sqrt(a))


def mais_proximos(lat: float, lon: float, pontos: list[dict], chave_lat: str, chave_lon: str,
                  n: int = 1, max_km: float | None = None) -> list[tuple[float, dict]]:
    """[(distância_km, ponto)] ordenados; ignora pontos sem coordenadas."""
    com_distancia = []
    for p in pontos:
        try:
            d = haversine_km(lat, lon, float(p[chave_lat]), float(p[chave_lon]))
        except (KeyError, TypeError, ValueError):
            continue
        if max_km is None or d <= max_km:
            com_distancia.append((d, p))
    return sorted(com_distancia, key=lambda x: x[0])[:n]


def centroide_wgs84(parcela: dict) -> tuple[float, float] | None:
    """(lat, lon) do centroide do talhão, ou None se não tiver geometria."""
    if not parcela or not parcela.get("geom"):
        return None
    c = geometria(parcela["geom"]).centroid
    lon, lat = _PARA_4326.transform(c.x, c.y)
    return lat, lon


def geometria_wgs84(parcela: dict):
    """Geometria shapely do talhão em WGS84 (para o mapa)."""
    import numpy as np
    import shapely

    def _converter(xy):
        lon, lat = _PARA_4326.transform(xy[:, 0], xy[:, 1])
        return np.column_stack([lon, lat])

    return shapely.transform(geometria(parcela["geom"]), _converter)
