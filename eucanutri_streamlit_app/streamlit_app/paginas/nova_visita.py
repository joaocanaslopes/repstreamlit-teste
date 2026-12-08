"""Nova visita: assistente por passos com os campos de eucanutri.visitas_verif_carencia (chave/campos.py da desktop_app).
O rascunho vive só nesta sessão; a visita só é gravada no Supabase no último passo, com o botão de commit."""
from datetime import date, datetime, time

import pandas as pd
import streamlit as st

from eucanutri_web import estado, navegacao, previsoes
from eucanutri_web.supabase_online import mensagem_erro
from eucanutri_web.ui import tema
from eucanutri_web.ui.componentes import nome_talhao, seletor_talhao
from eucanutri_app.chave.campos import SECOES, rotulo
from eucanutri_app.dominio.fotos import nova_visita

RASCUNHO, PASSO, GRAVADA = "rascunho_visita", "passo_visita", "visita_gravada"
NOMES = ["Identificação", *[s.titulo for s in SECOES], "Rever e gravar"]
VAZIO = "—"

base = estado.base()
tema.barra_pagina("Diagnóstico", "Nova visita", "Rascunho local até gravar")

if GRAVADA in st.session_state:
    id_gravada = st.session_state[GRAVADA]
    st.success(f"Visita gravada no Supabase: {id_gravada}")
    c1, c2, c3 = st.columns(3)
    if c1.button("📷 Analisar fotografias desta visita", type="primary", width="stretch"):
        st.session_state.pop(GRAVADA)
        navegacao.ir("analise", visita=id_gravada)
    if c2.button("📋 Ver a visita", width="stretch"):
        st.session_state.pop(GRAVADA)
        navegacao.ir("visitas", visita=id_gravada)
    if c3.button("📝 Outra visita", width="stretch"):
        st.session_state.pop(GRAVADA)
        st.rerun()
    st.stop()

passo = st.session_state.setdefault(PASSO, 0)
rascunho: dict = st.session_state.setdefault(RASCUNHO, {})
tema.passos(NOMES, passo)


def _campo(c, chave):
    atual = rascunho.get(c.coluna)
    if c.tipo == "sim_nao":
        opcoes = [VAZIO, *c.opcoes]
        valor = st.radio(c.rotulo, opcoes, index=opcoes.index(atual) if atual in opcoes else 0, horizontal=True,
                         key=chave)
        return None if valor == VAZIO else valor
    if c.tipo == "escolha":
        opcoes = [VAZIO, *c.opcoes]
        valor = st.selectbox(c.rotulo, opcoes, index=opcoes.index(atual) if atual in opcoes else 0, key=chave)
        return None if valor == VAZIO else valor
    if c.tipo == "data":
        valor = st.date_input(c.rotulo, value=date.fromisoformat(atual) if atual else None, format="DD/MM/YYYY",
                              key=chave)
        return valor.isoformat() if valor else None
    valor = st.text_area(c.rotulo, value=atual or "", key=chave, height=68) if c.coluna in (
        "observacoes", "conclusao_tecnica", "descricao_factores", "contexto_obervacoes") else \
        st.text_input(c.rotulo, value=atual or "", key=chave)
    return valor.strip() or None


with tema.cartao("passo"):
    if passo == 0:
        tema.titulo_cartao("Passo 1", "Identificação")
        parcela = seletor_talhao(base, "nv", rascunho.get("id_parcela") or navegacao.talhao_atual())
        c1, c2 = st.columns(2)
        dia = c1.date_input("Data da visita", value=date.fromisoformat(rascunho.get("_dia", date.today().isoformat())),
                            format="DD/MM/YYYY", key="nv_dia")
        hora = c2.time_input("Hora", value=time.fromisoformat(rascunho.get("_hora", datetime.now().strftime("%H:%M"))),
                             key="nv_hora")
        tecnico = st.text_input("Responsável pelo registo", value=rascunho.get("responsavel_registo") or estado.nome_tecnico(),
                                key="nv_tecnico")
        if parcela:
            if rascunho.get("id_parcela") != parcela["id_parcela"]:
                # Novo talhão: nova identificação (id, clone, idade) a partir do domínio da desktop_app.
                id_antigo = rascunho.get("id_visita_verif_carencia")
                rascunho.update(nova_visita(parcela["id_parcela"], parcela, tecnico))
                if id_antigo:
                    rascunho["id_visita_verif_carencia"] = id_antigo
            rascunho.update({"_dia": dia.isoformat(), "_hora": hora.strftime("%H:%M"), "responsavel_registo": tecnico,
                             "dt_visita": datetime.combine(dia, hora).isoformat()})
            st.caption(f"Clone {rascunho.get('clone') or '—'} · idade {rascunho.get('idade') or '—'}")
    elif passo <= len(SECOES):
        secao = SECOES[passo - 1]
        tema.titulo_cartao(f"Passo {passo + 1}", secao.titulo)
        if secao.titulo == "Sintomas":
            st.caption("Guia RAIZ 2019: clorose uniforme em folhas velhas (N), arroxeamento (P), necrose marginal em V "
                       "invertido (K), deformação de folhas jovens e morte do gomo apical (B).")
        colunas = st.columns(2)
        for i, c in enumerate(secao.campos):
            with colunas[i % 2]:
                rascunho[c.coluna] = _campo(c, f"nv_{c.coluna}")
    else:
        tema.titulo_cartao("Último passo", "Rever e gravar no Supabase")
        parcela = next(iter(base.linhas("parcelas_talhoes", id_parcela=rascunho.get("id_parcela"))), None)
        linha = {k: v for k, v in rascunho.items() if not k.startswith("_")}
        preenchidos = [(rotulo(k), v) for k, v in linha.items() if v not in (None, "")]
        st.markdown(f"**{nome_talhao(parcela)}** · {linha.get('dt_visita', '')[:16].replace('T', ' ')} · "
                    f"{linha.get('responsavel_registo') or '—'}")
        st.dataframe(pd.DataFrame(preenchidos, columns=["Campo", "Valor"]), hide_index=True, width="stretch")
        st.caption("A chave dicotómica ainda não está integrada (como na desktop_app): ramo_chave, padrao_* e "
                   "resultado_chave ficam vazios.")
        with st.expander("Dados exatos a gravar (eucanutri.visitas_verif_carencia)"):
            st.json(linha)
        confirmo = st.checkbox("Revi os dados e quero gravar esta visita no Supabase", key="nv_confirmo")
        if st.button("💾 Gravar visita (commit)", type="primary", disabled=not confirmo or not linha.get("id_parcela"),
                     width="stretch"):
            try:
                with st.spinner("A gravar…"):
                    estado.executar(previsoes.gravar_visita, linha)
            except Exception as erro:
                st.error(f"A visita não foi gravada. {mensagem_erro(erro)}")
            else:
                try:  # só leitura: a visita nova passa a aparecer nas listas
                    linhas = estado.executar(lambda c, s: c.selecionar("visitas_verif_carencia", s))
                    base.substituir_tabela("visitas_verif_carencia", linhas, "id_visita_verif_carencia")
                except Exception:
                    pass
                st.session_state[GRAVADA] = linha["id_visita_verif_carencia"]
                st.session_state[navegacao.TALHAO] = linha["id_parcela"]
                for chave in (RASCUNHO, PASSO, "nv_confirmo"):
                    st.session_state.pop(chave, None)
                st.toast("Visita gravada.", icon="✅")
                st.rerun()

c1, c2, c3 = st.columns([1, 1, 1])
if passo > 0 and c1.button("← Anterior", width="stretch"):
    st.session_state[PASSO] = passo - 1
    st.rerun()
if passo < len(NOMES) - 1 and c3.button("Seguinte →", type="primary", width="stretch",
                                         disabled=passo == 0 and not rascunho.get("id_parcela")):
    st.session_state[PASSO] = passo + 1
    st.rerun()
if c2.button("Descartar rascunho", width="stretch"):
    for chave in [k for k in st.session_state if k.startswith("nv_")] + [RASCUNHO, PASSO]:
        st.session_state.pop(chave, None)
    st.rerun()
