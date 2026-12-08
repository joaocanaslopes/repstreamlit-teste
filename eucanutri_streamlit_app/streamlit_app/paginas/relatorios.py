"""Relatórios: o relatório de visita da desktop_app (relatorio/montar.py) no ecrã e em PDF (relatorio/pdf.py),
com a classificação da imagem tirada da previsão mais recente gravada para a visita."""
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from eucanutri_web import estado, navegacao, previsoes
from eucanutri_web.supabase_online import mensagem_erro
from eucanutri_web.ui import tema
from eucanutri_web.ui.componentes import nome_talhao
from eucanutri_app.chave.motor import motor_atual
from eucanutri_app.dominio.talhao import resumo_talhao
from eucanutri_app.relatorio.montar import TEXTO_CHAVE_PENDENTE, montar_relatorio
from eucanutri_app.relatorio.pdf import exportar_pdf
from eucanutri_app.sync.descarregar import atualizar_contexto

base = estado.base()
tema.barra_pagina("Registos", "Relatórios e PDF")

parcelas = {p["id_parcela"]: p for p in base.linhas("parcelas_talhoes")}
visitas = sorted(base.linhas("visitas_verif_carencia"), key=lambda v: str(v.get("dt_visita")), reverse=True)
if not visitas:
    st.info("Sem visitas registadas.")
    st.stop()
por_id = {v["id_visita_verif_carencia"]: v for v in visitas}
ids = list(por_id)
alvo = navegacao.visita_atual()
id_visita = st.selectbox("Visita", ids, index=ids.index(alvo) if alvo in ids else 0, key="rel_visita",
                         format_func=lambda i: f"{str(por_id[i].get('dt_visita'))[:10]} · "
                                               f"{nome_talhao(parcelas.get(por_id[i].get('id_parcela')))} · "
                                               f"{por_id[i].get('responsavel_registo') or '—'}")
st.session_state[navegacao.VISITA] = id_visita
visita = por_id[id_visita]
id_parcela = visita["id_parcela"]

c1, c2 = st.columns(2)
usar_ia = c1.toggle("Incluir a previsão da IA mais recente", value=True, key="rel_ia")
if c2.button("Obter contexto externo (CE01–CE12)", help="Lê public.contexto_parcela para o talhão e a data (só leitura)."):
    try:
        with st.spinner("A ler…"):
            estado.executar(atualizar_contexto, base, id_parcela, pd.Timestamp(str(visita.get("dt_visita"))[:10]).date())
    except Exception as erro:
        st.warning(f"Contexto externo indisponível: {mensagem_erro(erro)}")

imagem, origem_imagem = None, None
if usar_ia:
    chave = f"rel_prev_{id_visita}"
    if chave not in st.session_state:
        try:
            fotos = estado.executar(previsoes.fotos_da_visita, id_visita)
            st.session_state[chave] = estado.executar(previsoes.previsoes_das_fotos, [f["id_foto"] for f in fotos])
        except Exception:
            st.session_state[chave] = []
    if st.session_state[chave]:
        ultima = st.session_state[chave][0]  # ordenadas da mais recente para a mais antiga
        imagem = {k: float(v) for k, v in (ultima.get("probabilidades_ajustadas") or {}).items()}
        origem_imagem = f"{ultima['modelo']} · {str(ultima['criado_em'])[:16].replace('T', ' ')}"

# Reutiliza o domínio da desktop_app: resumo do talhão, chave (ainda indisponível) e o relatório.
resumo = resumo_talhao(base, id_parcela)
relatorio = montar_relatorio(visita, resumo, motor_atual().avaliar(visita), imagem,
                             "Supabase (contexto_parcela)" if resumo.contexto else "não consultado")

with tema.cartao("relatorio"):
    tema.titulo_cartao("Relatório de visita", relatorio.titulo)
    st.markdown(f"{relatorio.data_visita.strftime('%d/%m/%Y')} · {relatorio.tecnico or 'técnico não indicado'}")
    resultado = (f"Hipótese para confirmação: carência de {', '.join(relatorio.hipoteses)}" if relatorio.hipoteses
                 else "Sem hipótese de carência com os dados disponíveis")
    st.markdown(f'<div class="eu-resultado {"carencia" if relatorio.hipoteses else "normal"}">'
                f'<div class="grande">{resultado}</div></div>', unsafe_allow_html=True)
    st.dataframe(pd.DataFrame([{"Nutriente": e.nutriente, "A favor": "; ".join(e.a_favor) or "—",
                                "Contra": "; ".join(e.contra) or "—"} for e in relatorio.evidencias]),
                 hide_index=True, width="stretch")
    if relatorio.hipotese_tecnico:
        st.markdown(f"**Hipótese do técnico:** {relatorio.hipotese_tecnico}")
    st.caption(TEXTO_CHAVE_PENDENTE if not relatorio.chave.disponivel else (relatorio.chave.resultado or ""))
    if imagem:
        st.caption(f"Classificação da imagem: {origem_imagem} · "
                   + ", ".join(f"{c} {p:.0%}" for c, p in sorted(imagem.items(), key=lambda x: -x[1])[:3]))
    st.markdown("**Causas alternativas a descartar**")
    for causa in relatorio.causas_alternativas or ["Nenhuma registada."]:
        st.markdown(f"- {causa}")
    st.caption(relatorio.aviso_final)

    with tempfile.TemporaryDirectory() as pasta:
        nome = f"relatorio_{id_parcela}_{relatorio.data_visita.isoformat()}.pdf".replace("/", "-")
        pdf = exportar_pdf(relatorio, Path(pasta) / nome).read_bytes()
    st.download_button("⬇️ Exportar PDF", pdf, file_name=nome, mime="application/pdf", type="primary",
                       width="stretch")
