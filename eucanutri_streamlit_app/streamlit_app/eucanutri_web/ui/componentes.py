"""Componentes partilhados pelas páginas: escolher talhão, localização (com permissão), clima, probabilidades."""
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from eucanutri_web import ponte  # noqa: F401
from eucanutri_app.dominio.talhao import procurar_talhoes
from eucanutri_app.relatorio.montar import _titulo
from eucanutri_web.clima.geo import centroide_wgs84
from eucanutri_web.ia.hibrido import CLASSES, ResultadoDiagnostico

ORIGEM_DISPOSITIVO = "Dispositivo (GPS, com permissão)"
ORIGEM_FOTO = "Fotografia (GPS da imagem)"
ORIGEM_TALHAO = "Talhão (centro)"
ORIGEM_MANUAL = "Introduzir manualmente"
PORTUGAL_CENTRO = (39.6, -8.0)


def nome_talhao(p: dict | None) -> str:
    if not p:
        return "—"
    nome = f"{_titulo(p.get('dcr_ext_14'))} {p.get('cod_talhao') or ''}".strip()
    return f"{nome} · {p.get('regiao')}" if p.get("regiao") else nome


def seletor_talhao(base, chave: str, id_inicial: str | None = None, rotulo: str = "Talhão") -> dict | None:
    procura = st.text_input("Procurar talhão (nome, código ou região)", key=f"{chave}_procura",
                            placeholder="p.ex. Vale das Eiras")
    parcelas = sorted(procurar_talhoes(base, procura or ""),
                      key=lambda p: (str(p.get("dcr_ext_14")), str(p.get("cod_talhao"))))
    if not parcelas:
        st.warning("Nenhum talhão encontrado.")
        return None
    ids = [p["id_parcela"] for p in parcelas]
    por_id = {p["id_parcela"]: p for p in parcelas}
    indice = ids.index(id_inicial) if id_inicial in ids else 0
    escolhido = st.selectbox(rotulo, ids, index=indice, key=f"{chave}_talhao",
                             format_func=lambda i: nome_talhao(por_id[i]))
    return por_id.get(escolhido)


def _numero(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def seletor_localizacao(chave: str, parcela: dict | None = None, foto: dict | None = None) -> dict | None:
    """Localização para a meteorologia. O GPS do dispositivo só é pedido depois de o técnico o autorizar
    explicitamente; o próprio browser pede depois a permissão. Nada é gravado aqui."""
    foto_lat, foto_lon = _numero((foto or {}).get("latitude")), _numero((foto or {}).get("longitude"))
    centro = centroide_wgs84(parcela) if parcela else None
    opcoes = []
    if foto_lat is not None and foto_lon is not None:
        opcoes.append(ORIGEM_FOTO)
    if centro:
        opcoes.append(ORIGEM_TALHAO)
    opcoes += [ORIGEM_DISPOSITIVO, ORIGEM_MANUAL]
    # A chave muda quando as origens disponíveis mudam (p.ex. aparece o GPS da foto): volta à melhor origem.
    origem = st.radio("Origem da localização", opcoes, key=f"{chave}_origem_{len(opcoes)}")

    if origem == ORIGEM_FOTO:
        return {"lat": foto_lat, "lon": foto_lon, "origem": "fotografia", "altitude_m": _numero((foto or {}).get("altitude"))}
    if origem == ORIGEM_TALHAO:
        return {"lat": round(centro[0], 6), "lon": round(centro[1], 6), "origem": "talhao",
                "id_parcela": parcela.get("id_parcela")}
    if origem == ORIGEM_DISPOSITIVO:
        chave_gps = f"{chave}_gps"
        autorizo = st.checkbox("Autorizo usar a localização deste dispositivo nesta análise", key=f"{chave}_consent",
                               help="O browser pede depois a permissão. A localização só fica na base de dados se "
                                    "gravar a previsão.")
        if not autorizo:
            st.session_state.pop(chave_gps, None)
            st.caption("Sem autorização: escolha outra origem ou marque a caixa acima.")
            return None
        from streamlit_geolocation import streamlit_geolocation

        st.caption("Carregue no ícone de localização para partilhar a posição:")
        lido = streamlit_geolocation()
        if lido and lido.get("latitude") is not None and lido.get("longitude") is not None:
            anterior = st.session_state.get(chave_gps)
            if not anterior or (anterior["lat"], anterior["lon"]) != (lido["latitude"], lido["longitude"]):
                st.session_state[chave_gps] = {
                    "lat": round(float(lido["latitude"]), 6), "lon": round(float(lido["longitude"]), 6),
                    "precisao_m": _numero(lido.get("accuracy")), "altitude_m": _numero(lido.get("altitude")),
                    "obtido_em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "origem": "dispositivo"}
        gps = st.session_state.get(chave_gps)
        if gps:
            precisao = f" · precisão ±{gps['precisao_m']:.0f} m" if gps.get("precisao_m") else ""
            st.success(f"📍 {gps['lat']:.5f}, {gps['lon']:.5f}{precisao}")
        else:
            st.info("A aguardar a localização (se negou a permissão, escolha outra origem).")
        return gps
    lat0, lon0 = centro or PORTUGAL_CENTRO
    c1, c2 = st.columns(2)
    lat = c1.number_input("Latitude", -90.0, 90.0, float(round(lat0, 5)), step=0.0001, format="%.5f", key=f"{chave}_lat")
    lon = c2.number_input("Longitude", -180.0, 180.0, float(round(lon0, 5)), step=0.0001, format="%.5f", key=f"{chave}_lon")
    return {"lat": lat, "lon": lon, "origem": "manual"}


def tabela_probabilidades(resultado: ResultadoDiagnostico) -> None:
    tabela = pd.DataFrame({
        "Classe": CLASSES,
        "Modelo": [resultado.probabilidades_originais[c] for c in CLASSES],
        "Híbrido": [resultado.probabilidades_ajustadas[c] for c in CLASSES],
    }).sort_values("Híbrido", ascending=False)
    st.dataframe(tabela, hide_index=True, width="stretch", column_config={
        "Modelo": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
        "Híbrido": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
    })


def tabela_probabilidades_guardadas(originais: dict, ajustadas: dict) -> None:
    tabela = pd.DataFrame({"Classe": CLASSES,
                           "Modelo": [float((originais or {}).get(c, 0)) for c in CLASSES],
                           "Híbrido": [float((ajustadas or {}).get(c, 0)) for c in CLASSES]})
    st.dataframe(tabela.sort_values("Híbrido", ascending=False), hide_index=True, width="stretch",
                 column_config={c: st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)
                                for c in ("Modelo", "Híbrido")})


def _fmt(v, unidade="", casas=1):
    return "—" if v is None else f"{v:.{casas}f}{unidade}".replace(".", ",")


def _metricas(pares: list[tuple[str, str]]) -> None:
    """Valores compactos em grelha (cabem numa coluna estreita e no telemóvel, ao contrário de st.metric)."""
    celulas = "".join(f'<div><div class="eu-nota">{rotulo}</div><div style="font-weight:700;font-size:1.05rem">'
                      f'{valor}</div></div>' for rotulo, valor in pares)
    st.markdown(f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:.4rem .8rem;'
                f'margin:.2rem 0 .5rem 0">{celulas}</div>', unsafe_allow_html=True)


def mostrar_clima(contexto: dict | None) -> None:
    if not contexto:
        st.caption("Sem localização: meteorologia não consultada.")
        return
    ipma = contexto.get("ipma") or {}
    obs = ipma.get("observacao")
    st.markdown("**IPMA** · fonte prioritária")
    if obs:
        st.caption(f"Estação {obs['estacao']} a {_fmt(obs['distancia_km'], ' km')} · últimas {obs['n_horas']} h "
                   f"(até {obs['periodo_utc'][1].replace('T', ' ')} UTC)")
        _metricas([("T mín / máx", f"{_fmt(obs['temp_min_c'])} / {_fmt(obs['temp_max_c'])} °C"),
                   ("Precipitação 24 h", _fmt(obs["precipitacao_mm"], " mm")),
                   ("Humidade média", _fmt(obs["humidade_media_pct"], " %", 0)),
                   ("Vento médio", _fmt(obs["vento_medio_kmh"], " km/h"))])
        if ipma.get("representa_data_observacao") is False:
            st.caption("⚠️ Observações IPMA são das últimas 24 h (condições atuais), não da data da observação.")
    for erro in ipma.get("erros", []):
        st.caption(f"⚠️ {erro}")
    previsao = ipma.get("previsao")
    if previsao and previsao.get("dias"):
        with st.expander(f"Previsão IPMA 5 dias · {previsao['local']} ({_fmt(previsao['distancia_km'], ' km')})"):
            st.dataframe(pd.DataFrame(previsao["dias"]).rename(columns={
                "data": "Data", "tmin_c": "T mín", "tmax_c": "T máx", "prob_precipitacao_pct": "Prob. chuva %",
                "vento_dir": "Vento", "tempo": "Tempo"}), hide_index=True, width="stretch")

    sb = contexto.get("supabase")
    if sb is None:
        return
    st.markdown(f"**Supabase clima_*** · complemento ({sb['janela_dias']} dias até {sb['data_referencia']})")
    resumo, local = sb.get("resumo"), sb.get("localizacao")
    if resumo:
        distancia = f", {local['distancia_m']} m" if local and local.get("distancia_m") is not None else ""
        st.caption(f"Localização clima {local['localizacao_id']} ({local['metodo']}{distancia}) · {resumo['n_dias']} dias")
        _metricas([("T mín / máx", f"{_fmt(resumo['temp_min_c'])} / {_fmt(resumo['temp_max_c'])} °C"),
                   ("Precipitação", _fmt(resumo["precipitacao_total_mm"], " mm")),
                   ("Evapotranspiração", _fmt(resumo["evapotranspiracao_total_mm"], " mm")),
                   ("Dias com geada", "—" if resumo["dias_geada_tmin_le_0"] is None
                    else str(resumo["dias_geada_tmin_le_0"]))])
    else:
        st.caption("Sem observações diárias na janela.")
    grelha = sb.get("grelha")
    if grelha and grelha.get("resumo"):
        r = grelha["resumo"]
        st.caption(f"Grelha {grelha.get('fonte') or ''} a {_fmt(grelha['distancia_km'], ' km')}: HR média "
                   f"{_fmt(r['humidade_relativa_media_pct'], ' %', 0)}, ET {_fmt(r['evapotranspiracao_total_mm'], ' mm')}, "
                   f"humidade do solo (camada 1) {_fmt(r['humidade_solo_l1_media'], '', 3)}")
    for erro in sb.get("erros", []):
        st.caption(f"⚠️ {erro}")
