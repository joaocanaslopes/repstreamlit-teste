"""Análise com IA, em 3 colunas (no telemóvel ficam empilhadas pela mesma ordem):
  1. Foto e identificação (talhão / visita / data / localização / pré-visualização)
  2. Perguntas de contexto e filtros agronómicos (modelo + chave dicotómica) + Executar diagnóstico
  3. Previsão híbrida (original vs ajustada), contexto climático (IPMA primeiro) e ações de commit

Nada é gravado ao carregar a foto, mudar filtros, executar o diagnóstico ou ler localização/meteorologia.
Só o botão "Gravar previsão (commit)" escreve no Supabase, depois de o técnico rever o plano de gravação.
"""
import hashlib
import io
import tempfile
from datetime import date, datetime
from pathlib import Path

import streamlit as st
from PIL import Image, UnidentifiedImageError

from eucanutri_web import estado, navegacao, previsoes
from eucanutri_web.clima.servico import contexto_climatico, resumo_para_gravar, sugestoes
from eucanutri_web.ia.hibrido import MODELOS, PERGUNTAS, diagnosticar, tipo_resultado
from eucanutri_web.ia.modelos import modelos_disponiveis, probabilidades_base
from eucanutri_web.supabase_online import mensagem_erro
from eucanutri_web.ui import tema
from eucanutri_web.ui.componentes import (mostrar_clima, nome_talhao, seletor_localizacao, seletor_talhao,
                                          tabela_probabilidades)
from eucanutri_app.classificador.modelo import FormatoNaoSuportado
from eucanutri_app.dominio.fotos import importar_foto, nova_visita

NOVA = navegacao.NOVA_VISITA
ESTADO = st.session_state
ESTADO.setdefault("fotos_preparadas", {})     # hash → linha fotos_visitas (ainda não gravada)
ESTADO.setdefault("fotos_gravadas", {})       # hash → id_foto já gravado
ESTADO.setdefault("visitas_gravadas", set())  # ids de visitas criadas nesta sessão
ESTADO.setdefault("previsoes_gravadas", {})   # assinatura do diagnóstico → id_previsao
ESTADO.setdefault("clima_cache", {})
ESTADO.setdefault("bytes_fotos", {})          # photo_path → bytes (fotos já registadas)

base = estado.base()
tema.barra_pagina("Diagnóstico", "Análise com IA", "Híbrido: Deep Learning + regras agronómicas")


def _preparar_foto(conteudo: bytes, nome: str, id_visita: str) -> dict:
    """Linha fotos_visitas (id, GPS e data EXIF → EPSG:3763), com a lógica de importação da desktop_app."""
    resumo = hashlib.sha256(conteudo).hexdigest()
    if resumo not in ESTADO["fotos_preparadas"]:
        with tempfile.TemporaryDirectory() as pasta:
            origem = Path(pasta) / f"original{Path(nome).suffix.lower() or '.jpg'}"
            origem.write_bytes(conteudo)
            foto, _ = importar_foto(origem, id_visita, Path(pasta) / "fotos")
        foto["filename"] = nome
        ESTADO["fotos_preparadas"][resumo] = foto
    return {**ESTADO["fotos_preparadas"][resumo], "id_visita_verif_carencia": id_visita}


def _visita_inicial():
    alvo = navegacao.visita_atual()
    if alvo and alvo != NOVA:
        return next(iter(base.linhas("visitas_verif_carencia", id_visita_verif_carencia=alvo)), None)
    return None


col1, col2, col3 = st.columns([1.05, 1, 1.15], gap="medium")

# ------------------------------------------------------------------------------------------------ 1. Foto e ID
with col1, tema.cartao("col1"):
    tema.titulo_cartao("1 · Foto e identificação", "Talhão / visita")
    visita_inicial = _visita_inicial()
    parcela = seletor_talhao(base, "ia", (visita_inicial or {}).get("id_parcela") or navegacao.talhao_atual())
    imagem, conteudo, foto, foto_registada, visita, id_visita = None, None, None, False, None, None
    data_obs = date.today()
    if parcela:
        ESTADO[navegacao.TALHAO] = parcela["id_parcela"]
        visitas = sorted(base.linhas("visitas_verif_carencia", id_parcela=parcela["id_parcela"]),
                         key=lambda v: str(v.get("dt_visita")), reverse=True)
        por_id = {v["id_visita_verif_carencia"]: v for v in visitas}
        opcoes = [NOVA, *por_id]
        alvo = navegacao.visita_atual()
        # "Nova visita" só se mantém no mesmo talhão (ou vindo de um botão "Analisar foto");
        # noutro talhão, a visita por omissão é a mais recente.
        if alvo not in opcoes or (alvo == NOVA and ESTADO.get("ia_talhao_anterior") not in (None, parcela["id_parcela"])):
            alvo = opcoes[1] if len(opcoes) > 1 else NOVA
        ESTADO["ia_talhao_anterior"] = parcela["id_parcela"]
        escolha = st.selectbox(
            "Visita", opcoes, index=opcoes.index(alvo),
            key=f"ia_visita_{parcela['id_parcela']}",
            format_func=lambda i: "➕ Nova visita (criada só ao gravar)" if i == NOVA else
            f"{str(por_id[i].get('dt_visita'))[:16].replace('T', ' ')} · {por_id[i].get('responsavel_registo') or '—'}")
        ESTADO[navegacao.VISITA] = escolha
        if escolha == NOVA:
            chave_nova = f"ia_visita_nova_{parcela['id_parcela']}"
            if chave_nova not in ESTADO:
                ESTADO[chave_nova] = nova_visita(parcela["id_parcela"], parcela, estado.nome_tecnico())
            visita = ESTADO[chave_nova]
        else:
            visita = por_id[escolha]
        id_visita = visita["id_visita_verif_carencia"]
        dt = visita.get("dt_visita")
        data_obs = st.date_input("Data de observação", value=date.fromisoformat(str(dt)[:10]) if dt else date.today(),
                                 max_value=date.today(), format="DD/MM/YYYY", key=f"ia_data_{id_visita}")
        if escolha == NOVA:
            visita["dt_visita"] = datetime.combine(data_obs, datetime.now().time().replace(microsecond=0)).isoformat()

        fontes = ["Carregar ou tirar fotografia"]
        fotos_existentes = []
        if escolha != NOVA:
            chave_fotos = f"ia_fotos_{id_visita}"
            if chave_fotos not in ESTADO:
                try:
                    ESTADO[chave_fotos] = estado.executar(previsoes.fotos_da_visita, id_visita)
                except Exception as erro:
                    ESTADO[chave_fotos] = []
                    st.caption(f"⚠️ Fotografias da visita indisponíveis: {mensagem_erro(erro)}")
            fotos_existentes = [f for f in ESTADO[chave_fotos] if f.get("photo_path")]
            if fotos_existentes:
                fontes.append(f"Fotografia já registada na visita ({len(fotos_existentes)})")
        fonte = st.radio("Fotografia", fontes, horizontal=True, key="ia_fonte_foto")

        if fonte.startswith("Carregar"):
            usar_camara = st.toggle("Usar a câmara", key="ia_camara",
                                    help="No telemóvel, 'Browse files' também permite tirar uma fotografia.")
            ficheiro = (st.camera_input("Fotografia da folha", key="ia_cam") if usar_camara else
                        st.file_uploader("Foto de uma folha de eucalipto", type=["jpg", "jpeg", "png"], key="ia_upload"))
            if ficheiro is not None:
                conteudo = ficheiro.getvalue()
                try:
                    foto = _preparar_foto(conteudo, ficheiro.name or "camara.jpg", id_visita)
                except FormatoNaoSuportado as erro:
                    st.error(str(erro))
                    conteudo = None
                gravado = ESTADO["fotos_gravadas"].get(hashlib.sha256(conteudo).hexdigest()) if conteudo else None
                if gravado:
                    foto, foto_registada = {**foto, "id_foto": gravado}, True
        else:
            por_foto = {f["id_foto"]: f for f in fotos_existentes}
            id_foto = st.selectbox("Fotografia registada", list(por_foto), key=f"ia_foto_{id_visita}",
                                   format_func=lambda i: f"{por_foto[i].get('filename') or i} "
                                                         f"{str(por_foto[i].get('timestamp') or '')[:16]}")
            foto, foto_registada = por_foto[id_foto], True
            if foto["photo_path"] not in ESTADO["bytes_fotos"]:
                try:
                    with st.spinner("A descarregar a fotografia…"):
                        ESTADO["bytes_fotos"][foto["photo_path"]] = estado.executar(previsoes.descarregar_foto,
                                                                                     foto["photo_path"])
                except Exception as erro:
                    st.error(f"Não foi possível descarregar a fotografia. {mensagem_erro(erro)}")
            conteudo = ESTADO["bytes_fotos"].get(foto["photo_path"])

        if conteudo:
            try:
                imagem = Image.open(io.BytesIO(conteudo)).convert('RGB')  # como no app.py
            except (UnidentifiedImageError, OSError):
                st.error("Formato de imagem não suportado (use JPG ou PNG).")
                imagem = None
        if imagem is not None:
            st.image(imagem, caption="Folha carregada", width="stretch")
            if foto and foto.get("latitude"):
                st.caption(f"GPS da fotografia: {foto['latitude']}, {foto['longitude']}")

        st.markdown("**Localização** (para a meteorologia)")
        localizacao = seletor_localizacao("ia_loc", parcela, foto)
    else:
        localizacao = None

# Meteorologia (só leitura): IPMA primeiro, clima_* do Supabase em complemento. Com cache por local e data.
clima = None
if parcela and localizacao:
    chave_clima = (round(localizacao["lat"], 4), round(localizacao["lon"], 4), data_obs.isoformat(), parcela["id_parcela"])
    if chave_clima not in ESTADO["clima_cache"]:
        with st.spinner("A obter meteorologia (IPMA e Supabase)…"):
            try:
                ESTADO["clima_cache"][chave_clima] = estado.executar(
                    lambda c, s: contexto_climatico(localizacao["lat"], localizacao["lon"], data_obs,
                                                    parcela["id_parcela"], c, s, localizacao.get("origem")))
            except Exception as erro:
                ESTADO["clima_cache"][chave_clima] = contexto_climatico(localizacao["lat"], localizacao["lon"], data_obs,
                                                                        None, origem_localizacao=localizacao.get("origem"))
                ESTADO["clima_cache"][chave_clima]["supabase"] = {"erros": [mensagem_erro(erro)], "janela_dias": 0,
                                                                  "data_referencia": data_obs.isoformat()}
    clima = ESTADO["clima_cache"][chave_clima]

# ------------------------------------------------------------------------------------- 2. Contexto e filtros
with col2, tema.cartao("col2"):
    tema.titulo_cartao("2 · Perguntas de contexto", "Modelo e filtros agronómicos")
    with st.spinner("A inicializar o cérebro da IA… (demora um pouco na primeira vez)"):
        modelos, erros_modelos = modelos_disponiveis()
    for nome, erro in erros_modelos.items():
        st.error(f"{nome} indisponível. Verifica o HF_TOKEN e o acesso a Rainozita/eucalipto-weights. {erro}")
    disponiveis = [m for m in MODELOS if m in modelos]
    model_choice = st.radio("Escolher Modelo de IA:", disponiveis or MODELOS, index=0, key="ia_modelo",
                            disabled=not disponiveis, horizontal=True)

    dicas = sugestoes(clima)
    if parcela and id_visita and ESTADO.get(navegacao.VISITA) not in (None, NOVA):
        chave_ce = f"ia_ce_{id_visita}"
        if chave_ce not in ESTADO:
            try:
                ESTADO[chave_ce] = estado.executar(previsoes.contexto_externo_visita, id_visita)
            except Exception:
                ESTADO[chave_ce] = []
        for ce in ESTADO[chave_ce]:
            if ce.get("estado") not in (None, "dados_insuficientes", "ausente"):
                dicas.append(f"Contexto externo {ce.get('codigo')} ({ce.get('condicao')}): {ce.get('estado')}")
    if dicas:
        with st.container(border=True):
            st.markdown("**Pistas para as perguntas** (não alteram respostas)")
            for d in dicas:
                st.caption(f"• {d}")

    st.markdown("**Chave Dicotómica & Contexto de Campo**")
    filtros = {}
    for p in PERGUNTAS:
        if p.chave == "estado_folha":
            st.divider()
        filtros[p.chave] = st.radio(p.rotulo, p.opcoes, index=p.indice, help=p.ajuda, key=f"ia_{p.chave}")

    pronto = imagem is not None and model_choice in modelos
    executar = st.button("Executar Diagnóstico", type="primary", width="stretch", disabled=not pronto)
    if not pronto:
        st.caption("Carregue uma fotografia na coluna 1 para executar o diagnóstico.")

assinatura = None
if imagem is not None and conteudo:
    assinatura = (hashlib.sha256(conteudo).hexdigest(), model_choice, tuple(filtros[p.chave] for p in PERGUNTAS))
if executar and pronto:
    with st.spinner("A analisar…"):
        modelo = modelos[model_choice]
        base_prob = probabilidades_base(modelo.rede, imagem)
        ESTADO["diagnostico"] = {"assinatura": assinatura,
                                 "resultado": diagnosticar(base_prob, model_choice, modelo.versao, filtros)}

# --------------------------------------------------------------------------- 3. Previsão, clima e ações/commit
with col3, tema.cartao("col3"):
    tema.titulo_cartao("3 · Previsão, clima e ações", "Resultado do Diagnóstico Híbrido")
    diag = ESTADO.get("diagnostico")
    atual = diag is not None and diag["assinatura"] == assinatura
    if diag is None or assinatura is None:
        st.info("Por favor, carrega uma imagem e executa o diagnóstico.")
    elif not atual:
        st.warning("A fotografia, o modelo ou as respostas mudaram desde o último diagnóstico. "
                   "Execute de novo para ver e gravar o resultado.")
    if atual:
        r = diag["resultado"]
        tipo = tipo_resultado(r.classe)
        titulo = {"carencia": f"⚠️ Deficiência Detectada: {r.classe}", "normal": "✅ Folha Saudável / Normal",
                  "nao_nutricional": "⚪ Dano Não Nutricional"}[tipo]
        mudou = r.classe != r.classe_original
        st.markdown(
            f'<div class="eu-resultado {tipo}"><div class="grande">{titulo} ({r.confianca:.1%})</div>'
            f'<div>Previsão original do modelo ({r.modelo}): <b>{r.classe_original}</b> ({r.confianca_original:.1%})'
            f'{" → alterada pelas regras agronómicas" if mudou else ""}</div></div>', unsafe_allow_html=True)
        st.write("Detalhe das Probabilidades (original vs ajustada):")
        tabela_probabilidades(r)
        if r.regras:
            st.caption("Regras aplicadas: " + " · ".join(r.regras))
        else:
            st.caption("Nenhuma regra agronómica alterou as probabilidades.")
        st.caption(f"Modelo: {r.versao_modelo}")

    st.divider()
    st.markdown("**Contexto climático**")
    mostrar_clima(clima)

    if atual:
        st.divider()
        st.markdown("**Ações**")
        gravada = ESTADO["previsoes_gravadas"].get(assinatura)
        if gravada:
            st.success(f"Previsão gravada em previsoes_modelo (id {gravada}). Fica na fila de validação.")
            if st.button("✅ Ir para a validação", width="stretch"):
                navegacao.ir("validacao")
        elif not foto:
            st.warning("Sem dados da fotografia: não é possível gravar.")
        else:
            r = diag["resultado"]
            visita_nova = visita if (ESTADO[navegacao.VISITA] == NOVA and id_visita not in ESTADO["visitas_gravadas"]) else None
            plano = previsoes.PlanoPrevisao(
                linha_previsao=previsoes.linha_previsao(r, foto["id_foto"], localizacao, resumo_para_gravar(clima),
                                                        estado.nome_tecnico()),
                visita_nova=visita_nova,
                foto_nova=None if foto_registada else foto,
                foto_bytes=None if foto_registada else conteudo)
            with st.container(border=True):
                st.markdown(f"**Gravar no Supabase** · {nome_talhao(parcela)}")
                for i, passo in enumerate(plano.descrever(), 1):
                    st.markdown(f"{i}. {passo}")
                with st.expander("Ver os dados exatos a gravar"):
                    if plano.visita_nova:
                        st.caption("eucanutri.visitas_verif_carencia")
                        st.json(plano.visita_nova, expanded=False)
                    if plano.foto_nova:
                        st.caption("eucanutri.fotos_visitas (photo_path é preenchido no envio)")
                        st.json(plano.foto_nova, expanded=False)
                    st.caption("eucanutri.previsoes_modelo")
                    st.json(plano.linha_previsao, expanded=False)
                confirmo = st.checkbox("Revi os dados e quero gravar esta previsão", key=f"ia_confirmo_{hash(assinatura)}")
                if st.button("💾 Gravar previsão (commit)", type="primary", width="stretch", disabled=not confirmo):
                    try:
                        with st.spinner("A gravar no Supabase…"):
                            gravada = estado.executar(previsoes.executar_plano_previsao, plano)
                    except Exception as erro:
                        st.error(f"Nada foi dado como gravado. {mensagem_erro(erro)} "
                                 "Pode repetir: a visita e a fotografia não são duplicadas.")
                    else:
                        if plano.visita_nova:
                            ESTADO["visitas_gravadas"].add(id_visita)
                        if plano.foto_nova:
                            ESTADO["fotos_gravadas"][assinatura[0]] = foto["id_foto"]
                        ESTADO["previsoes_gravadas"][assinatura] = gravada.get("id_previsao", "?")
                        try:  # só leitura: atualizar listas de visitas
                            linhas = estado.executar(lambda c, s: c.selecionar("visitas_verif_carencia", s))
                            base.substituir_tabela("visitas_verif_carencia", linhas, "id_visita_verif_carencia")
                        except Exception:
                            pass
                        if plano.visita_nova:  # a visita passa a existir: selecioná-la
                            ESTADO[navegacao.VISITA] = id_visita
                            ESTADO.pop(f"ia_visita_nova_{parcela['id_parcela']}", None)
                            ESTADO.pop(f"ia_visita_{parcela['id_parcela']}", None)
                        ESTADO.pop(f"ia_fotos_{id_visita}", None)
                        st.toast("Previsão gravada.", icon="✅")
                        st.rerun()
        st.caption("Hipóteses para confirmação pelo técnico; não substituem a avaliação especializada.")
