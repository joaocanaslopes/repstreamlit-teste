"""Visitas: lista (app e QField), ficha da visita com fotografias, previsões da IA e estado de validação."""
import pandas as pd
import streamlit as st

from eucanutri_web import estado, navegacao, previsoes
from eucanutri_web.supabase_online import mensagem_erro
from eucanutri_web.ui import tema
from eucanutri_web.ui.componentes import nome_talhao, tabela_probabilidades_guardadas
from eucanutri_app.chave.campos import SECOES

base = estado.base()
tema.barra_pagina("Registos", "Visitas")

parcelas = {p["id_parcela"]: p for p in base.linhas("parcelas_talhoes")}
visitas = sorted(base.linhas("visitas_verif_carencia"), key=lambda v: str(v.get("dt_visita")), reverse=True)
meu_id = estado.sessao().user_id

f1, f2 = st.columns([1, 2])
quais = f1.segmented_control("Mostrar", ["Todas", "As minhas", "QField"], default="Todas", key="vis_quais")
procura = f2.text_input("Procurar (talhão, técnico, hipótese)", key="vis_procura")
if quais == "As minhas":
    visitas = [v for v in visitas if v.get("created_by") == meu_id]
elif quais == "QField":
    visitas = [v for v in visitas if not v.get("created_by")]
if procura:
    termo = procura.lower()
    visitas = [v for v in visitas if termo in " ".join(str(x) for x in (
        nome_talhao(parcelas.get(v.get("id_parcela"))), v.get("responsavel_registo"), v.get("hipotese_tecnico"))).lower()]

tabela = pd.DataFrame([{
    "Data": str(v.get("dt_visita") or "")[:16].replace("T", " "),
    "Talhão": nome_talhao(parcelas.get(v.get("id_parcela"))),
    "Técnico": v.get("responsavel_registo") or "—",
    "Hipótese": v.get("hipotese_tecnico") or "—",
    "Origem": "App" if v.get("created_by") else "QField",
    "id": v["id_visita_verif_carencia"],
} for v in visitas])

with tema.cartao("lista_visitas"):
    tema.titulo_cartao("Lista", f"{len(visitas)} visita(s)")
    if tabela.empty:
        st.info("Sem visitas para estes filtros.")
        st.stop()
    escolha = st.dataframe(tabela, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                           column_config={"id": None}, key="vis_tabela", height=min(38 * len(tabela) + 40, 360))
    linhas = escolha.selection.rows if escolha else []
    if linhas:
        st.session_state[navegacao.VISITA] = tabela.iloc[linhas[0]]["id"]

id_visita = navegacao.visita_atual()
visita = next((v for v in visitas if v["id_visita_verif_carencia"] == id_visita), None)
if not visita:
    st.caption("Selecione uma visita na lista.")
    st.stop()

with tema.cartao("ficha_visita"):
    parcela = parcelas.get(visita.get("id_parcela"))
    tema.titulo_cartao("Visita", f"{nome_talhao(parcela)} · {str(visita.get('dt_visita'))[:10]}")
    st.markdown(tema.badge("App", "azul") if visita.get("created_by") else tema.badge("QField · só leitura"),
                unsafe_allow_html=True)
    b1, b2, b3 = st.columns(3)
    if b1.button("📷 Analisar fotografia", type="primary", width="stretch"):
        navegacao.ir("analise", talhao=visita["id_parcela"], visita=id_visita)
    if b2.button("📄 Relatório / PDF", width="stretch"):
        navegacao.ir("relatorios", visita=id_visita)
    if b3.button("🗺️ Ver talhão", width="stretch"):
        navegacao.ir("talhoes", talhao=visita["id_parcela"])

    for secao in SECOES:
        preenchidos = [(c.rotulo, visita.get(c.coluna)) for c in secao.campos if visita.get(c.coluna) not in (None, "")]
        if preenchidos:
            with st.expander(f"{secao.titulo} ({len(preenchidos)})", expanded=secao.titulo == "Conclusão do técnico"):
                st.dataframe(pd.DataFrame(preenchidos, columns=["Campo", "Valor"]), hide_index=True, width="stretch")

    st.markdown("**Fotografias e previsões da IA**")
    chave = f"vis_dados_{id_visita}"
    if chave not in st.session_state or st.button("↻ Recarregar fotografias e previsões"):
        try:
            fotos = estado.executar(previsoes.fotos_da_visita, id_visita)
            prevs = estado.executar(previsoes.previsoes_das_fotos, [f["id_foto"] for f in fotos])
            ids = [p["id_previsao"] for p in prevs]
            vals = estado.executar(lambda c, s: c.consultar(
                "validacoes_previsao", s, filtros=[("id_previsao", f"in.({','.join(ids)})")],
                ordem="validado_em.desc")) if ids else []
            st.session_state[chave] = (fotos, prevs, vals)
        except Exception as erro:
            st.session_state[chave] = ([], [], [])
            st.warning(f"Não foi possível ler fotografias/previsões. {mensagem_erro(erro)}")
    fotos, prevs, vals = st.session_state[chave]
    if not fotos:
        st.caption("Sem fotografias registadas nesta visita.")
    ultima_val = {}
    for v in vals:
        ultima_val.setdefault(v["id_previsao"], v)
    for f in fotos:
        with st.container(border=True):
            c1, c2 = st.columns([1, 2])
            with c1:
                if f.get("photo_path"):
                    chave_img = f"vis_img_{f['id_foto']}"
                    if chave_img in st.session_state:
                        st.image(st.session_state[chave_img], width="stretch")
                    elif st.button("Ver imagem", key=f"btn_{chave_img}"):
                        try:
                            st.session_state[chave_img] = estado.executar(previsoes.descarregar_foto, f["photo_path"])
                            st.rerun()
                        except Exception as erro:
                            st.error(mensagem_erro(erro))
                st.caption(f.get("filename") or f["id_foto"])
            with c2:
                das_fotos = [p for p in prevs if p["id_foto"] == f["id_foto"]]
                if not das_fotos:
                    st.caption("Sem previsões gravadas.")
                for p in das_fotos:
                    v = ultima_val.get(p["id_previsao"])
                    estado_val = (tema.badge(f"{v['decisao']}: {v.get('classe_validada') or '—'}", "bem") if v
                                  else tema.badge("por validar", "pendente"))
                    st.markdown(f"**{p['classe_prevista']}** ({float(p['confianca']):.0%}) · original "
                                f"{p['classe_prevista_original']} · {p['modelo']} · {str(p['criado_em'])[:16].replace('T', ' ')} "
                                f"{estado_val}", unsafe_allow_html=True)
                    with st.expander("Probabilidades"):
                        tabela_probabilidades_guardadas(p.get("probabilidades_originais"), p.get("probabilidades_ajustadas"))
