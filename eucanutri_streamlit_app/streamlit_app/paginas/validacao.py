"""Validação humana das previsões da IA. Qualquer técnico autenticado revê a fila (v_previsoes_pendentes) e regista a
decisão em validacoes_previsao, que alimenta v_exemplos_elegiveis_treino.

Dois passos explícitos: "Preparar validação" (revê o que vai ser gravado) → "Confirmar e gravar (commit)"."""
import pandas as pd
import streamlit as st

from eucanutri_web import estado, previsoes
from eucanutri_web.ia.hibrido import CLASSES
from eucanutri_web.supabase_online import mensagem_erro
from eucanutri_web.ui import tema
from eucanutri_web.ui.componentes import nome_talhao, tabela_probabilidades_guardadas

PREPARADA, MENSAGEM = "validacao_preparada", "validacao_mensagem"
tema.barra_pagina("Registos", "Validação de dados", "Qualquer técnico autenticado")

if MENSAGEM in st.session_state:
    st.success(st.session_state.pop(MENSAGEM))


def _ler(funcao, chave):
    if chave not in st.session_state:
        try:
            st.session_state[chave] = estado.executar(funcao)
        except Exception as erro:
            st.session_state[chave] = None
            st.error(f"Não foi possível ler {chave.removeprefix('val_')}: {mensagem_erro(erro)}. "
                     "Confirme que a migração 20_previsoes_validacao.sql foi aplicada.")
    return st.session_state[chave] or []


def _recarregar():
    for chave in ("val_pendentes", "val_elegiveis", "val_recentes"):
        st.session_state.pop(chave, None)


pendentes = _ler(previsoes.pendentes, "val_pendentes")
aba_fila, aba_treino, aba_hist = st.tabs([f"Por validar ({len(pendentes)})", "Elegíveis para treino", "Últimas validações"])

with aba_fila:
    if st.button("↻ Atualizar fila", key="val_atualizar"):
        _recarregar()
        st.rerun()
    if not pendentes:
        st.info("Não há previsões por validar.")
    else:
        por_id = {p["id_previsao"]: p for p in pendentes}
        id_prev = st.selectbox(
            "Previsão", list(por_id), key="val_escolha",
            format_func=lambda i: f"{nome_talhao(por_id[i]) if por_id[i].get('cod_talhao') else por_id[i].get('id_parcela') or '—'}"
                                  f" · {str(por_id[i].get('dt_visita') or por_id[i]['criado_em'])[:10]} · "
                                  f"{por_id[i]['classe_prevista']} ({float(por_id[i]['confianca']):.0%}) · {por_id[i]['modelo']}")
        p = por_id[id_prev]
        c_img, c_info = st.columns([1, 1.3], gap="medium")
        with c_img, tema.cartao("val_img"):
            tema.titulo_cartao("Fotografia", p.get("filename") or p["id_foto"])
            chave_img = f"val_img_{p['id_foto']}"
            if p.get("photo_path") and chave_img not in st.session_state:
                try:
                    st.session_state[chave_img] = estado.executar(previsoes.descarregar_foto, p["photo_path"])
                except Exception as erro:
                    st.session_state[chave_img] = None
                    st.warning(f"Imagem indisponível: {mensagem_erro(erro)}")
            if st.session_state.get(chave_img):
                st.image(st.session_state[chave_img], width="stretch")
            st.markdown(
                f"**Talhão** {p.get('id_parcela') or '—'} · {p.get('regiao') or ''}  \n"
                f"**Visita** {str(p.get('dt_visita') or '—')[:16].replace('T', ' ')} · {p.get('responsavel_registo') or '—'}  \n"
                f"**Hipótese do técnico na visita** {p.get('hipotese_tecnico') or '—'}  \n"
                f"**Previsão feita por** {p.get('criado_por_nome') or '—'} em {str(p['criado_em'])[:16].replace('T', ' ')}")
            loc = p.get("localizacao") or {}
            if loc.get("lat") is not None:
                st.caption(f"Localização ({loc.get('origem')}): {loc['lat']:.5f}, {loc['lon']:.5f}")
        with c_info, tema.cartao("val_info"):
            tema.titulo_cartao("Previsão da IA", f"{p['classe_prevista']} ({float(p['confianca']):.1%})")
            st.caption(f"Original do modelo: {p['classe_prevista_original']} ({float(p['confianca_original']):.1%}) · "
                       f"{p['versao_modelo']} · {p['versao_regras']}")
            tabela_probabilidades_guardadas(p.get("probabilidades_originais"), p.get("probabilidades_ajustadas"))
            if p.get("regras_aplicadas"):
                st.caption("Regras aplicadas: " + " · ".join(p["regras_aplicadas"]))
            with st.expander("Respostas de contexto / filtros"):
                st.dataframe(pd.DataFrame(list((p.get("contexto") or {}).items()), columns=["Filtro", "Resposta"]),
                             hide_index=True, width="stretch")
            clima = p.get("clima") or {}
            with st.expander("Contexto climático usado"):
                obs = ((clima.get("ipma") or {}).get("observacao") or {})
                if obs:
                    st.caption(f"IPMA {obs.get('estacao')} ({obs.get('distancia_km')} km): T {obs.get('temp_min_c')}–"
                               f"{obs.get('temp_max_c')} °C, precipitação 24 h {obs.get('precipitacao_mm')} mm, "
                               f"HR {obs.get('humidade_media_pct')} %")
                resumo = ((clima.get("supabase") or {}).get("resumo") or {})
                if resumo:
                    st.caption(f"Supabase clima_* ({resumo.get('n_dias')} dias): precipitação "
                               f"{resumo.get('precipitacao_total_mm')} mm, ET {resumo.get('evapotranspiracao_total_mm')} mm, "
                               f"dias com geada {resumo.get('dias_geada_tmin_le_0')}")
                st.json(clima, expanded=False)

        with tema.cartao("val_form"):
            tema.titulo_cartao("Decisão do técnico")
            with st.form(f"form_{id_prev}"):
                decisao = st.radio("Decisão", list(previsoes.DECISOES), format_func=previsoes.DECISOES.get,
                                   horizontal=True)
                classe = st.selectbox("Classe final (confirmada ou corrigida)", CLASSES,
                                      index=CLASSES.index(p["classe_prevista"]))
                fundamento = st.text_area("Fundamento / observações", placeholder="Obrigatório numa correção")
                c1, c2 = st.columns(2)
                tecnico = c1.text_input("Técnico", value=estado.nome_tecnico())
                apta = c2.checkbox("Fotografia adequada para treino do modelo")
                preparar = st.form_submit_button("Preparar validação", width="stretch")
            if preparar:
                erros = previsoes.erros_validacao(decisao, classe, p["classe_prevista"], fundamento, apta, tecnico)
                if erros:
                    st.session_state.pop(PREPARADA, None)
                    for e in erros:
                        st.error(e)
                else:
                    st.session_state[PREPARADA] = previsoes.linha_validacao(id_prev, decisao, classe, fundamento,
                                                                            apta, tecnico)

            linha = st.session_state.get(PREPARADA)
            if linha and linha["id_previsao"] == id_prev:
                st.markdown("**Vai ser gravado em eucanutri.validacoes_previsao:**")
                st.dataframe(pd.DataFrame([(k, "—" if v is None else str(v)) for k, v in linha.items()],
                                          columns=["Campo", "Valor"]), hide_index=True, width="stretch")
                st.caption("O técnico (auth.uid()) e a data são preenchidos pela base de dados.")
                b1, b2 = st.columns(2)
                if b1.button("✅ Confirmar e gravar (commit)", type="primary", width="stretch"):
                    try:
                        with st.spinner("A gravar…"):
                            gravada = estado.executar(previsoes.gravar_validacao, linha)
                    except Exception as erro:
                        st.error(f"A validação não foi gravada. {mensagem_erro(erro)}")
                    else:
                        st.session_state.pop(PREPARADA, None)
                        _recarregar()
                        st.session_state[MENSAGEM] = (f"Validação gravada ({gravada.get('decisao')}"
                                                      f"{', apta para treino' if gravada.get('apta_treino') else ''}).")
                        st.rerun()
                if b2.button("Cancelar", width="stretch"):
                    st.session_state.pop(PREPARADA, None)
                    st.rerun()

with aba_treino:
    elegiveis = _ler(previsoes.elegiveis_treino, "val_elegiveis")
    st.caption("Uma linha por fotografia: vale a última revisão. classe_treino é o rótulo para o próximo treino.")
    if elegiveis:
        tabela = pd.DataFrame(elegiveis)
        st.dataframe(tabela[[c for c in ("classe_treino", "decisao", "classe_prevista", "modelo", "id_parcela",
                                         "tecnico_nome", "validado_em", "photo_path") if c in tabela]],
                     hide_index=True, width="stretch")
        st.bar_chart(tabela["classe_treino"].value_counts())
        st.download_button("Descarregar lista (CSV)", tabela.to_csv(index=False).encode("utf-8"),
                           "exemplos_elegiveis_treino.csv", "text/csv")
    else:
        st.info("Ainda não há exemplos elegíveis para treino.")

with aba_hist:
    recentes = _ler(previsoes.validacoes_recentes, "val_recentes")
    if recentes:
        st.dataframe(pd.DataFrame(recentes)[["validado_em", "decisao", "classe_validada", "apta_treino", "tecnico_nome",
                                             "fundamento", "id_previsao"]], hide_index=True, width="stretch")
    else:
        st.info("Sem validações registadas.")
