"""EucaNutri Web: ponto de entrada Streamlit (PC e telemóvel).

Correr localmente:   streamlit run streamlit_app/app.py
Streamlit Cloud:     Main file path = streamlit_app/app.py ; segredos em Settings → Secrets.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="EucaNutri", page_icon="🌿", layout="wide", initial_sidebar_state="auto")

from eucanutri_web import estado  # noqa: E402
from eucanutri_web.supabase_online import mensagem_erro  # noqa: E402
from eucanutri_web.ui import tema  # noqa: E402

tema.aplicar()
PAGINAS = Path(__file__).resolve().parent / "paginas"


def pagina_login():
    tema.barra_pagina("Técnicos RAIZ / Navigator", "Entrar no EucaNutri")
    _, centro, _ = st.columns([1, 2, 1])
    with centro, tema.cartao("login"):
        tema.titulo_cartao("Supabase Auth", "Email e palavra-passe")
        try:
            estado.cliente()
        except estado.ConfiguracaoEmFalta as erro:
            st.error(str(erro))
            st.caption("Localmente: .streamlit/secrets.toml (ver secrets.toml.example). "
                       "No Streamlit Cloud: Settings → Secrets.")
            return
        with st.form("login"):
            email = st.text_input("Email", autocomplete="email")
            senha = st.text_input("Palavra-passe", type="password", autocomplete="current-password")
            entrar = st.form_submit_button("Entrar", type="primary", width="stretch")
        if entrar:
            if not email or not senha:
                st.warning("Indique o email e a palavra-passe.")
                return
            try:
                with st.spinner("A entrar e a carregar os talhões…"):
                    estado.entrar(email, senha)
            except Exception as erro:
                estado.sair()
                st.error(f"Não foi possível entrar. {mensagem_erro(erro)}")
                return
            st.rerun()
        st.caption("O relatório e a IA apresentam hipóteses para confirmação pelo técnico. Não substituem a avaliação "
                   "especializada.")


def barra_lateral():
    with st.sidebar:
        nome = estado.nome_tecnico()
        iniciais = "".join(p[0] for p in nome.split()[:2]).upper() or "?"
        st.markdown(f'<div style="display:flex;gap:.6rem;align-items:center;margin:.2rem 0 .6rem 0">'
                    f'<div style="width:34px;height:34px;border-radius:17px;background:#2E9E57;color:#fff;'
                    f'display:flex;align-items:center;justify-content:center;font-weight:700">{iniciais}</div>'
                    f'<div><div style="font-weight:700">{nome}</div>'
                    f'<div class="eu-nota">Técnico · online</div></div></div>', unsafe_allow_html=True)
        momento = estado.atualizado_em()
        if momento:
            st.caption(f"Dados lidos às {momento.astimezone().strftime('%H:%M')}")
        if st.button("↻ Atualizar dados", width="stretch", help="Volta a ler os talhões, análises e visitas (só leitura)."):
            try:
                with st.spinner("A ler…"):
                    estado.recarregar_dados()
                st.toast("Dados atualizados.")
            except Exception as erro:
                st.error(mensagem_erro(erro))
        if st.button("Sair", width="stretch"):
            estado.sair()
            st.rerun()


if not estado.autenticado():
    st.navigation([st.Page(pagina_login, title="Entrar", icon="🔐")], position="hidden").run()
else:
    barra_lateral()
    paginas = {
        "": [st.Page(PAGINAS / "inicio.py", title="Início", icon="🏠", default=True)],
        "Diagnóstico": [
            st.Page(PAGINAS / "nova_visita.py", title="Nova visita", icon="📝"),
            st.Page(PAGINAS / "analise_ia.py", title="Análise com IA", icon="📷"),
        ],
        "Registos": [
            st.Page(PAGINAS / "talhoes.py", title="Talhões", icon="🗺️"),
            st.Page(PAGINAS / "visitas.py", title="Visitas", icon="📋"),
            st.Page(PAGINAS / "validacao.py", title="Validação", icon="✅"),
            st.Page(PAGINAS / "relatorios.py", title="Relatórios", icon="📄"),
        ],
    }
    st.navigation(paginas).run()
