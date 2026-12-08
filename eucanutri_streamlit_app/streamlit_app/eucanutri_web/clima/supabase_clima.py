"""Complemento/fallback às observações do IPMA: tabelas clima_* do Supabase (schema public), só leitura.

- Talhão conhecido: clima_parcelas_associacao (id_parcela → localizacao_id, principal, distancia_m).
- Só coordenadas: clima_localizacoes (lat_original, lon_original) dentro de uma caixa, e a mais próxima por Haversine.
- Diárias: clima_observacoes_diarias (localizacao_id, data) na janela antes da data de observação.
- Grelha: clima_estacoes_diarias (latitude_grelha, longitude_grelha) → ponto de grelha mais próximo.
"""
from datetime import date, timedelta
from statistics import mean

from eucanutri_web.clima.geo import mais_proximos

JANELA_DIAS = 30
CAIXA_GRAUS = 0.3  # ~33 km em latitude; a distância final é sempre Haversine


def _caixa(lat: float, lon: float, col_lat: str, col_lon: str) -> list[tuple[str, str]]:
    return [(col_lat, f"gte.{lat - CAIXA_GRAUS}"), (col_lat, f"lte.{lat + CAIXA_GRAUS}"),
            (col_lon, f"gte.{lon - CAIXA_GRAUS}"), (col_lon, f"lte.{lon + CAIXA_GRAUS}")]


def _janela(data_obs: date, dias: int) -> list[tuple[str, str]]:
    return [("data", f"gte.{(data_obs - timedelta(days=dias)).isoformat()}"), ("data", f"lte.{data_obs.isoformat()}")]


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def resumir_diarias(linhas: list[dict]) -> dict | None:
    if not linhas:
        return None

    def coluna(nome):
        return [x for l in linhas if (x := _num(l.get(nome))) is not None]

    tmin, tmax, tmed = coluna("temp_min_c"), coluna("temp_max_c"), coluna("temp_media_c")
    prec, hr, et = coluna("precipitacao_mm"), coluna("humidade_relativa_pct"), coluna("evapotranspiracao_mm")
    solo1 = coluna("humidade_solo_l1")
    datas = sorted(str(l.get("data")) for l in linhas if l.get("data"))
    return {
        "periodo": [datas[0], datas[-1]] if datas else None,
        "n_dias": len(linhas),
        "temp_min_c": min(tmin) if tmin else None,
        "temp_max_c": max(tmax) if tmax else None,
        "temp_media_c": round(mean(tmed), 1) if tmed else None,
        "dias_geada_tmin_le_0": sum(1 for t in tmin if t <= 0) if tmin else None,
        "precipitacao_total_mm": round(sum(prec), 1) if prec else None,
        "humidade_relativa_media_pct": round(mean(hr), 0) if hr else None,
        "evapotranspiracao_total_mm": round(sum(et), 1) if et else None,
        "balanco_hidrico_mm": round(sum(prec) - sum(et), 1) if prec and et else None,
        "humidade_solo_l1_media": round(mean(solo1), 3) if solo1 else None,
    }


def localizacao_da_parcela(cliente, sessao, id_parcela: str) -> dict | None:
    linhas = cliente.consultar("clima_parcelas_associacao", sessao, esquema="public",
                               filtros=[("id_parcela", f"eq.{id_parcela}")],
                               ordem="principal.desc.nullslast,distancia_m.asc.nullslast", limite=1)
    return linhas[0] if linhas else None


def localizacao_mais_proxima(cliente, sessao, lat: float, lon: float) -> dict | None:
    linhas = cliente.consultar("clima_localizacoes", sessao, esquema="public",
                               colunas="localizacao_id,lat_original,lon_original",
                               filtros=_caixa(lat, lon, "lat_original", "lon_original"), limite=5000)
    candidatos = mais_proximos(lat, lon, linhas, "lat_original", "lon_original", n=1)
    if not candidatos:
        return None
    distancia, linha = candidatos[0]
    return {**linha, "distancia_m": round(distancia * 1000)}


def observacoes_diarias(cliente, sessao, localizacao_id, data_obs: date, dias: int = JANELA_DIAS) -> list[dict]:
    return cliente.consultar("clima_observacoes_diarias", sessao, esquema="public",
                             colunas="data,fonte,natureza,temp_min_c,temp_max_c,temp_media_c,precipitacao_mm,"
                                     "humidade_relativa_pct,evapotranspiracao_mm,humidade_solo_l1,humidade_solo_l2,"
                                     "estado_validacao",
                             filtros=[("localizacao_id", f"eq.{localizacao_id}"), *_janela(data_obs, dias)],
                             ordem="data.asc")


def grelha_mais_proxima(cliente, sessao, lat: float, lon: float, data_obs: date, dias: int = JANELA_DIAS) -> dict | None:
    linhas = cliente.consultar("clima_estacoes_diarias", sessao, esquema="public",
                               filtros=[*_caixa(lat, lon, "latitude_grelha", "longitude_grelha"),
                                        *_janela(data_obs, dias)],
                               ordem="data.asc", limite=20000)
    candidatos = mais_proximos(lat, lon, linhas, "latitude_grelha", "longitude_grelha", n=1)
    if not candidatos:
        return None
    distancia, perto = candidatos[0]
    ponto = (perto.get("latitude_grelha"), perto.get("longitude_grelha"))
    do_ponto = [l for l in linhas if (l.get("latitude_grelha"), l.get("longitude_grelha")) == ponto]
    return {"estacao_id": perto.get("estacao_id"), "latitude_grelha": ponto[0], "longitude_grelha": ponto[1],
            "distancia_km": round(distancia, 1), "fonte": perto.get("fonte"),
            "resumo": resumir_diarias(do_ponto)}


def clima_supabase(cliente, sessao, lat: float | None, lon: float | None, data_obs: date,
                   id_parcela: str | None = None, dias: int = JANELA_DIAS) -> dict:
    """Nunca lança exceção: erros (p.ex. falta de permissão RLS) ficam em 'erros'."""
    resultado: dict = {"fonte": "Supabase clima_*", "janela_dias": dias, "data_referencia": data_obs.isoformat(),
                       "localizacao": None, "resumo": None, "diarias": [], "grelha": None, "erros": []}
    try:
        local = None
        if id_parcela:
            assoc = localizacao_da_parcela(cliente, sessao, id_parcela)
            if assoc:
                local = {"localizacao_id": assoc["localizacao_id"], "metodo": "clima_parcelas_associacao",
                         "metodo_associacao": assoc.get("metodo_associacao"), "distancia_m": assoc.get("distancia_m")}
        if local is None and lat is not None and lon is not None:
            perto = localizacao_mais_proxima(cliente, sessao, lat, lon)
            if perto:
                local = {"localizacao_id": perto["localizacao_id"], "metodo": "haversine clima_localizacoes",
                         "distancia_m": perto["distancia_m"]}
        if local:
            resultado["localizacao"] = local
            resultado["diarias"] = observacoes_diarias(cliente, sessao, local["localizacao_id"], data_obs, dias)
            resultado["resumo"] = resumir_diarias(resultado["diarias"])
    except Exception as erro:
        resultado["erros"].append(f"clima_observacoes_diarias: {erro}")
    if lat is not None and lon is not None:
        try:
            resultado["grelha"] = grelha_mais_proxima(cliente, sessao, lat, lon, data_obs, dias)
        except Exception as erro:
            resultado["erros"].append(f"clima_estacoes_diarias: {erro}")
    return resultado
