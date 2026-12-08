"""API aberta do IPMA (api.ipma.pt/open-data): fonte prioritária de meteorologia por localização.

- Estações: observation/meteorology/stations/stations.json (GeoJSON, coordenadas [lon, lat]).
- Observações horárias das últimas 24 h: observation/meteorology/stations/observations.json
  ({"AAAA-MM-DDTHH:MM": {"<idEstacao>": {temperatura, humidade, precAcumulada, intensidadeVentoKM, ...} | null}},
  -99.0 = sem dados; horas em UTC).
- Previsão diária a 5 dias por local: distrits-islands.json + forecast/meteorology/cities/daily/<globalIdLocal>.json.

As funções de leitura de JSON são puras (testáveis); só as funções `obter_*` fazem pedidos HTTP (com cache).
"""
from statistics import mean

import httpx
import streamlit as st

from eucanutri_web import config
from eucanutri_web.clima.geo import haversine_km, mais_proximos

SEM_DADOS = -99.0
MAX_KM_ESTACAO = 60
TIPOS_TEMPO = {1: "Céu limpo", 2: "Pouco nublado", 3: "Parcialmente nublado", 4: "Muito nublado", 5: "Nuvens altas",
               6: "Aguaceiros", 7: "Aguaceiros fracos", 8: "Aguaceiros fortes", 9: "Chuva", 10: "Chuva fraca",
               11: "Chuva forte", 12: "Períodos de chuva", 13: "Períodos de chuva fraca",
               14: "Períodos de chuva forte", 15: "Chuvisco", 16: "Neblina", 17: "Nevoeiro", 18: "Neve",
               19: "Trovoada", 20: "Aguaceiros e trovoada", 21: "Granizo", 22: "Geada", 23: "Chuva e trovoada",
               24: "Nebulosidade convectiva", 25: "Céu com períodos muito nublado", 26: "Nevoeiro",
               27: "Céu nublado", 28: "Aguaceiros de neve", 29: "Chuva e neve", 30: "Chuva e neve"}


def _get(caminho: str) -> dict | list:
    resposta = httpx.get(f"{config.ipma_base()}/{caminho}", timeout=15, follow_redirects=True)
    resposta.raise_for_status()
    return resposta.json()


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def obter_estacoes() -> list[dict]:
    return ler_estacoes(_get("observation/meteorology/stations/stations.json"))


@st.cache_data(ttl=15 * 60, show_spinner=False)
def obter_observacoes() -> dict:
    return _get("observation/meteorology/stations/observations.json")


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def obter_locais_previsao() -> list[dict]:
    return ler_locais(_get("distrits-islands.json"))


@st.cache_data(ttl=3600, show_spinner=False)
def obter_previsao(global_id_local: int) -> dict:
    return _get(f"forecast/meteorology/cities/daily/{global_id_local}.json")


# --- leitura (pura) ---------------------------------------------------------------------------------------------

def ler_estacoes(geojson: list | dict) -> list[dict]:
    elementos = geojson.get("features", []) if isinstance(geojson, dict) else geojson
    estacoes = []
    for f in elementos:
        try:
            lon, lat = f["geometry"]["coordinates"][:2]
            estacoes.append({"id": str(f["properties"]["idEstacao"]), "nome": f["properties"]["localEstacao"],
                             "lat": float(lat), "lon": float(lon)})
        except (KeyError, TypeError, ValueError):
            continue
    return estacoes


def ler_locais(dados: dict) -> list[dict]:
    locais = []
    for l in dados.get("data", []):
        try:
            locais.append({"globalIdLocal": int(l["globalIdLocal"]), "local": l["local"],
                           "lat": float(l["latitude"]), "lon": float(l["longitude"])})
        except (KeyError, TypeError, ValueError):
            continue
    return locais


def _valor(registo: dict, campo: str) -> float | None:
    v = registo.get(campo)
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if v <= SEM_DADOS else v


def resumir_estacao(observacoes: dict, id_estacao: str) -> dict | None:
    """Resumo das últimas 24 h de uma estação, ou None se não tiver nenhum registo válido."""
    registos = []
    for hora in sorted(observacoes):
        r = (observacoes.get(hora) or {}).get(id_estacao)
        if r:
            registos.append((hora, r))
    temperaturas = [t for _, r in registos if (t := _valor(r, "temperatura")) is not None]
    humidades = [h for _, r in registos if (h := _valor(r, "humidade")) is not None]
    precipitacao = [p for _, r in registos if (p := _valor(r, "precAcumulada")) is not None]
    vento = [v for _, r in registos if (v := _valor(r, "intensidadeVentoKM")) is not None]
    if not (temperaturas or humidades or precipitacao):
        return None
    hora_final, ultimo = registos[-1]
    return {
        "periodo_utc": [registos[0][0], hora_final],
        "n_horas": len(registos),
        "temp_min_c": min(temperaturas) if temperaturas else None,
        "temp_max_c": max(temperaturas) if temperaturas else None,
        "temp_media_c": round(mean(temperaturas), 1) if temperaturas else None,
        "precipitacao_mm": round(sum(precipitacao), 1) if precipitacao else None,
        "humidade_media_pct": round(mean(humidades), 0) if humidades else None,
        "vento_medio_kmh": round(mean(vento), 1) if vento else None,
        "ultima_observacao": {"hora_utc": hora_final, "temperatura_c": _valor(ultimo, "temperatura"),
                              "humidade_pct": _valor(ultimo, "humidade"),
                              "precipitacao_mm": _valor(ultimo, "precAcumulada"),
                              "vento_kmh": _valor(ultimo, "intensidadeVentoKM"),
                              "pressao_hpa": _valor(ultimo, "pressao")},
    }


def observacao_mais_proxima(lat: float, lon: float, estacoes: list[dict], observacoes: dict,
                            max_km: float = MAX_KM_ESTACAO, tentativas: int = 5) -> dict | None:
    """A estação mais próxima com dados válidos (salta estações sem registos)."""
    for distancia, estacao in mais_proximos(lat, lon, estacoes, "lat", "lon", n=tentativas, max_km=max_km):
        resumo = resumir_estacao(observacoes, estacao["id"])
        if resumo:
            return {"estacao_id": estacao["id"], "estacao": estacao["nome"], "distancia_km": round(distancia, 1),
                    "lat": estacao["lat"], "lon": estacao["lon"], **resumo}
    return None


def ler_previsao(dados: dict) -> list[dict]:
    dias = []
    for d in dados.get("data", []):
        tipo = d.get("idWeatherType")
        dias.append({"data": d.get("forecastDate"), "tmin_c": _valor(d, "tMin"), "tmax_c": _valor(d, "tMax"),
                     "prob_precipitacao_pct": _valor(d, "precipitaProb"), "vento_dir": d.get("predWindDir"),
                     "tempo": TIPOS_TEMPO.get(tipo, str(tipo) if tipo is not None else None)})
    return dias


def local_previsao_mais_proximo(lat: float, lon: float, locais: list[dict]) -> tuple[float, dict] | None:
    candidatos = mais_proximos(lat, lon, locais, "lat", "lon", n=1)
    return candidatos[0] if candidatos else None


# --- serviço -----------------------------------------------------------------------------------------------------

def meteorologia_ipma(lat: float, lon: float) -> dict:
    """Observações das últimas 24 h na estação válida mais próxima + previsão a 5 dias no local mais próximo.
    Nunca lança exceção: erros ficam no campo 'erros'."""
    resultado: dict = {"fonte": "IPMA (api.ipma.pt/open-data)", "observacao": None, "previsao": None, "erros": []}
    try:
        resultado["observacao"] = observacao_mais_proxima(lat, lon, obter_estacoes(), obter_observacoes())
        if resultado["observacao"] is None:
            resultado["erros"].append(f"Nenhuma estação IPMA com dados num raio de {MAX_KM_ESTACAO} km.")
    except Exception as erro:
        resultado["erros"].append(f"Observações IPMA indisponíveis: {erro}")
    try:
        mais_proximo = local_previsao_mais_proximo(lat, lon, obter_locais_previsao())
        if mais_proximo:
            distancia, local = mais_proximo
            resultado["previsao"] = {"local": local["local"], "globalIdLocal": local["globalIdLocal"],
                                     "distancia_km": round(distancia, 1),
                                     "dias": ler_previsao(obter_previsao(local["globalIdLocal"]))}
    except Exception as erro:
        resultado["erros"].append(f"Previsão IPMA indisponível: {erro}")
    return resultado


__all__ = ["meteorologia_ipma", "observacao_mais_proxima", "resumir_estacao", "ler_estacoes", "ler_locais",
           "ler_previsao", "haversine_km"]
