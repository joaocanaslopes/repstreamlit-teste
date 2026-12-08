"""Passar de um ecrã para outro com o talhão/visita já escolhidos (como os botões da desktop_app)."""
import streamlit as st

TALHAO = "talhao_atual"
VISITA = "visita_atual"
NOVA_VISITA = "nova"  # visita_atual = NOVA_VISITA: a análise cria a visita ao gravar

PAGINAS = {"inicio": "paginas/inicio.py", "talhoes": "paginas/talhoes.py", "nova_visita": "paginas/nova_visita.py",
           "analise": "paginas/analise_ia.py", "visitas": "paginas/visitas.py", "validacao": "paginas/validacao.py",
           "relatorios": "paginas/relatorios.py"}


def ir(pagina: str, talhao: str | None = None, visita: str | None = None) -> None:
    if talhao is not None:
        st.session_state[TALHAO] = talhao
    if visita is not None:
        st.session_state[VISITA] = visita
    if pagina == "analise":
        st.session_state.pop("ia_talhao_anterior", None)  # respeitar a visita pedida (também "nova")
    st.switch_page(PAGINAS[pagina])


def talhao_atual() -> str | None:
    return st.session_state.get(TALHAO)


def visita_atual() -> str | None:
    return st.session_state.get(VISITA)
