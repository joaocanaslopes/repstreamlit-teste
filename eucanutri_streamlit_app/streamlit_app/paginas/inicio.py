"""Início: lista de trabalho com a gravidade à vista (como a página inicial da desktop_app)."""
import streamlit as st

from eucanutri_web import estado, navegacao, previsoes
from eucanutri_web.ui import tema
from eucanutri_web.ui.componentes import nome_talhao
from eucanutri_app.dominio.meus_talhoes import talhoes_do_tecnico
from eucanutri_app.dominio.talhao import folha_por_talhao

base = estado.base()
tema.barra_pagina(f"Olá, {estado.nome_tecnico() or 'técnico'}", "Início", "Online")

inicio = talhoes_do_tecnico(base)
folhas = folha_por_talhao(base)
visitas = base.linhas("visitas_verif_carencia")
em_carencia = [p for p in inicio.talhoes if folhas.get(p["id_parcela"], ([], []))[1]]
try:
    n_pendentes = len(estado.executar(previsoes.pendentes))
except Exception:
    n_pendentes = None  # migração 20 ainda não aplicada, ou sem rede

k1, k2, k3, k4 = st.columns(4)
for coluna, chave, rotulo, valor, nota in (
        (k1, "k1", "Talhões", len(inicio.talhoes), "todos os talhões" if inicio.todos else "atribuídos e marcados"),
        (k2, "k2", "Em carência (folha)", len(em_carencia), "classe Baixa ou Muito baixa"),
        (k3, "k3", "Visitas registadas", len(visitas), "app + QField"),
        (k4, "k4", "Previsões por validar", "—" if n_pendentes is None else n_pendentes, "fila de validação")):
    with coluna, tema.cartao(f"kpi_{chave}"):
        st.markdown(f'<div class="eu-rotulo">{rotulo}</div><div class="eu-kpi">{valor}</div>'
                    f'<div class="eu-nota">{nota}</div>', unsafe_allow_html=True)

a1, a2, a3 = st.columns(3)
if a1.button("📝 Nova visita", type="primary", width="stretch"):
    navegacao.ir("nova_visita")
if a2.button("📷 Analisar fotografia com IA", width="stretch"):
    navegacao.ir("analise", visita=navegacao.NOVA_VISITA)
if a3.button(f"✅ Validar previsões{'' if not n_pendentes else f' ({n_pendentes})'}", width="stretch"):
    navegacao.ir("validacao")

with tema.cartao("lista"):
    tema.titulo_cartao("Lista de trabalho", "Talhões com carência primeiro")
    filtro = st.segmented_control("Mostrar", ["Em carência", "Todos"], default="Em carência", key="inicio_filtro")
    lista = em_carencia if filtro == "Em carência" else inicio.talhoes
    lista = sorted(lista, key=lambda p: (-len(folhas.get(p["id_parcela"], ([], []))[1]), nome_talhao(p)))
    if not lista:
        st.info("Sem talhões em carência na última análise foliar.")
    for p in lista[:60]:
        folha, carencias = folhas.get(p["id_parcela"], ([], []))
        datas = [m.data for m in folha if m.data]
        badges = "".join(tema.badge(f"{n} em carência", "aviso") for n in carencias) or tema.badge("sem carências", "bem")
        if not folha or all(m.classe is None for m in folha):
            badges = tema.badge("sem análise")
        if p["id_parcela"] in inicio.atribuidos:
            badges += tema.badge("atribuído", "azul")
        c1, c2 = st.columns([4, 1], vertical_alignment="center")
        c1.markdown(f"**{nome_talhao(p)}**  \n{badges} <span class='eu-nota'>"
                    f"{'última análise ' + max(datas).strftime('%d/%m/%Y') if datas else ''}</span>",
                    unsafe_allow_html=True)
        if c2.button("Abrir", key=f"abrir_{p['id_parcela']}", width="stretch"):
            navegacao.ir("talhoes", talhao=p["id_parcela"])
    if len(lista) > 60:
        st.caption(f"+{len(lista) - 60} talhões: use a página Talhões para procurar.")
