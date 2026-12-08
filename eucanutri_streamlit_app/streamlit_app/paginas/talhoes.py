"""Talhões: mapa (satélite, como na desktop_app) e ficha do talhão com análises foliares/solo, diagnoses e visitas."""
import folium
import pandas as pd
import streamlit as st
from shapely.geometry import mapping
from streamlit_folium import st_folium

from eucanutri_web import estado, navegacao
from eucanutri_web.clima.geo import geometria_wgs84
from eucanutri_web.ponte import tema_desktop as T
from eucanutri_web.ui import tema
from eucanutri_web.ui.componentes import nome_talhao, seletor_talhao
from eucanutri_app.dominio.talhao import folha_por_talhao, resumo_talhao

base = estado.base()
tema.barra_pagina("Talhões", "Mapa e ficha do talhão")


def _geojson(parcelas: list[dict], estado_por_id: dict) -> dict:
    elementos = []
    for p in parcelas:
        try:
            geo = mapping(geometria_wgs84(p))
        except Exception:
            continue
        elementos.append({"type": "Feature", "geometry": geo,
                          "properties": {"id_parcela": p["id_parcela"], "nome": nome_talhao(p),
                                         "estado": estado_por_id.get(p["id_parcela"], "sem análise")}})
    return {"type": "FeatureCollection", "features": elementos}


parcelas = [p for p in base.linhas("parcelas_talhoes") if p.get("geom")]
folhas = folha_por_talhao(base)


def _estado(id_parcela):
    folha, carencias = folhas.get(id_parcela, ([], []))
    if not folha or all(m.classe is None for m in folha):
        return "sem análise"
    return "em carência" if carencias else "sem carências"


CORES = {"em carência": T.CLAREIRA, "sem carências": T.MATO, "sem análise": T.SEM_ANALISE_MAPA}
# Converter as geometrias para WGS84 uma vez por leitura de dados (não a cada clique).
if st.session_state.get("mapa_lido_em") != estado.atualizado_em():
    st.session_state["mapa_geojson"] = _geojson(parcelas, {p["id_parcela"]: _estado(p["id_parcela"]) for p in parcelas})
    st.session_state["mapa_lido_em"] = estado.atualizado_em()
dados_mapa = st.session_state["mapa_geojson"]

col_mapa, col_ficha = st.columns([3, 2])
with col_mapa, tema.cartao("mapa"):
    tema.titulo_cartao("Mapa", f"{len(dados_mapa['features'])} talhões")
    st.markdown(" ".join(f'<span class="eu-badge" style="border-color:{c};color:{c}">■ {n}</span>'
                         for n, c in CORES.items()), unsafe_allow_html=True)
    mapa = folium.Map(location=[39.6, -8.2], zoom_start=7, tiles=None, control_scale=True)
    folium.TileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                     attr="Esri World Imagery", name="Satélite").add_to(mapa)
    folium.TileLayer("OpenStreetMap", name="Mapa").add_to(mapa)
    camada = folium.GeoJson(
        dados_mapa, name="Talhões",
        style_function=lambda f: {"color": "#FFFFFF", "weight": 1.2, "fillOpacity": 0.65,
                                  "fillColor": CORES.get(f["properties"]["estado"], T.SEM_ANALISE_MAPA)},
        highlight_function=lambda f: {"weight": 3, "color": T.VERDE},
        tooltip=folium.GeoJsonTooltip(["nome", "estado"], aliases=["Talhão", "Estado"]))
    camada.add_to(mapa)
    selecionado = navegacao.talhao_atual()
    sel = next((f for f in dados_mapa["features"] if f["properties"]["id_parcela"] == selecionado), None)
    if sel:
        folium.GeoJson(sel, style_function=lambda f: {"color": "#FFEB3B", "weight": 3, "fillOpacity": 0}).add_to(mapa)
    if dados_mapa["features"]:
        mapa.fit_bounds(camada.get_bounds())
    folium.LayerControl(collapsed=True).add_to(mapa)
    saida = st_folium(mapa, height=520, use_container_width=True, returned_objects=["last_active_drawing"],
                      key="mapa_talhoes")
    clicado = ((saida or {}).get("last_active_drawing") or {}).get("properties", {}).get("id_parcela")
    if clicado and clicado != selecionado:
        st.session_state[navegacao.TALHAO] = clicado
        st.session_state.pop("ficha_talhao", None)
        st.rerun()

with col_ficha, tema.cartao("ficha"):
    parcela = seletor_talhao(base, "ficha", navegacao.talhao_atual())
    if parcela:
        st.session_state[navegacao.TALHAO] = parcela["id_parcela"]
        r = resumo_talhao(base, parcela["id_parcela"])
        p = r.parcela
        area = p.get("area_ha")
        st.markdown(
            " ".join([tema.badge(f"Clone {p.get('clone') or '—'}"), tema.badge(f"Idade {p.get('idade') or '—'}"),
                      tema.badge(f"{area:.1f} ha".replace('.', ',') if isinstance(area, (int, float)) else "área —"),
                      *(tema.badge(f"{n} em carência", "aviso") for n in r.carencias_folha)]),
            unsafe_allow_html=True)
        b1, b2 = st.columns(2)
        if b1.button("📝 Nova visita", type="primary", width="stretch"):
            navegacao.ir("nova_visita", talhao=parcela["id_parcela"])
        if b2.button("📷 Analisar foto", width="stretch"):
            navegacao.ir("analise", talhao=parcela["id_parcela"], visita=navegacao.NOVA_VISITA)

        for titulo, medicoes in (("Análise foliar (mais recente)", r.folha), ("Análise de solo (mais recente)", r.solo)):
            st.markdown(f"**{titulo}**")
            if not medicoes:
                st.caption("Sem dados.")
                continue
            linhas = "".join(
                f"<tr><td><b>{m.nutriente}</b></td><td>{'—' if m.valor is None else f'{m.valor:g} {m.unidade}'.replace('.', ',')}"
                f"</td><td>{tema.classe_badge(m.classe)}</td><td class='eu-nota'>{m.data.strftime('%d/%m/%Y') if m.data else ''}</td></tr>"
                for m in medicoes)
            st.markdown(f"<table style='width:100%'>{linhas}</table>", unsafe_allow_html=True)

        historico = [{"Data": m.data, "Nutriente": n, "Valor": m.valor} for n, ms in r.historico_folha.items()
                     for m in ms if m.data and m.valor is not None]
        if len({h["Data"] for h in historico}) > 1:
            with st.expander("Histórico foliar"):
                tabela = pd.DataFrame(historico).pivot_table(index="Data", columns="Nutriente", values="Valor")
                st.line_chart(tabela)
        st.markdown(f"**Visitas** ({len(r.visitas)}) · **Diagnoses visuais RAIZ** ({len(r.diagnoses)}) · "
                    f"**Fotografias históricas** ({len(r.fotos)})")
        for v in sorted(r.visitas, key=lambda v: str(v.get("dt_visita")), reverse=True)[:8]:
            c1, c2 = st.columns([3, 1], vertical_alignment="center")
            c1.markdown(f"{str(v.get('dt_visita'))[:10]} · {v.get('responsavel_registo') or '—'} "
                        f"{tema.badge(v.get('hipotese_tecnico') or 'sem hipótese', 'azul')}", unsafe_allow_html=True)
            if c2.button("Abrir", key=f"v_{v['id_visita_verif_carencia']}", width="stretch"):
                navegacao.ir("visitas", visita=v["id_visita_verif_carencia"])
