"""Contexto climático de uma localização: IPMA primeiro, clima_* do Supabase em complemento/fallback.
Só leitura: obter meteorologia nunca grava nada."""
from datetime import date, datetime, timezone

from eucanutri_web.clima.ipma import meteorologia_ipma
from eucanutri_web.clima.supabase_clima import clima_supabase


def contexto_climatico(lat: float | None, lon: float | None, data_obs: date, id_parcela: str | None,
                       cliente=None, sessao=None, origem_localizacao: str | None = None) -> dict:
    contexto = {
        "obtido_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "prioridade": "IPMA",
        "localizacao": {"lat": lat, "lon": lon, "origem": origem_localizacao},
        "data_observacao": data_obs.isoformat(),
        "ipma": None,
        "supabase": None,
    }
    if lat is not None and lon is not None:
        contexto["ipma"] = meteorologia_ipma(lat, lon)
        # As observações do IPMA cobrem só as últimas 24 h: para uma data antiga, são condições atuais.
        dias = (datetime.now(timezone.utc).date() - data_obs).days
        contexto["ipma"]["representa_data_observacao"] = dias <= 1
    if cliente is not None and sessao is not None:
        contexto["supabase"] = clima_supabase(cliente, sessao, lat, lon, data_obs, id_parcela)
    return contexto


def sugestoes(contexto: dict | None) -> list[str]:
    """Pistas para as perguntas de contexto (geada, défice hídrico). Nunca alteram respostas sozinhas."""
    if not contexto:
        return []
    dicas = []
    obs = ((contexto.get("ipma") or {}).get("observacao") or {})
    if obs.get("temp_min_c") is not None and obs["temp_min_c"] <= 0:
        dicas.append(f"IPMA: mínima de {obs['temp_min_c']:.1f} °C nas últimas 24 h em {obs.get('estacao')} (geada possível).")
    resumo = ((contexto.get("supabase") or {}).get("resumo") or {})
    if resumo.get("dias_geada_tmin_le_0"):
        dicas.append(f"Supabase: {resumo['dias_geada_tmin_le_0']} dia(s) com mínima ≤ 0 °C nos "
                     f"{contexto['supabase']['janela_dias']} dias anteriores (geada possível).")
    if resumo.get("balanco_hidrico_mm") is not None and resumo["balanco_hidrico_mm"] < -40:
        dicas.append(f"Supabase: balanço hídrico de {resumo['balanco_hidrico_mm']:.0f} mm na janela "
                     "(precipitação − evapotranspiração): possível défice hídrico.")
    return dicas


def resumo_para_gravar(contexto: dict | None) -> dict | None:
    """Versão compacta para previsoes_modelo.clima (sem as séries diárias completas)."""
    if not contexto:
        return None
    compacto = {k: v for k, v in contexto.items() if k != "supabase"}
    if contexto.get("supabase"):
        compacto["supabase"] = {k: v for k, v in contexto["supabase"].items() if k != "diarias"}
    return compacto
