"""Estado da sessão Streamlit: cliente Supabase, sessão Auth do técnico e cópia de leitura dos dados."""
from datetime import datetime, timezone

import streamlit as st

from eucanutri_web import config
from eucanutri_web.supabase_online import (ClienteOnline, SessaoExpirada, carregar_snapshot, criar_cliente,
                                            nova_base_local)

CHAVE_SESSAO = "sessao_auth"
CHAVE_BASE = "base_local"
CHAVE_ATUALIZADO = "dados_atualizados_em"


class ConfiguracaoEmFalta(Exception):
    pass


@st.cache_resource(show_spinner=False)
def _cliente(url: str, chave: str) -> ClienteOnline:
    return criar_cliente(url, chave)


def cliente() -> ClienteOnline:
    url, chave = config.supabase_url(), config.supabase_chave_publica()
    if not url or not chave:
        raise ConfiguracaoEmFalta("Defina SUPABASE_URL e SUPABASE_PUBLISHABLE_KEY em st.secrets ou no ambiente.")
    return _cliente(url, chave)


def sessao():
    return st.session_state.get(CHAVE_SESSAO)


def autenticado() -> bool:
    return sessao() is not None


def nome_tecnico() -> str:
    s = sessao()
    return s.nome if s else ""


def base():
    """Cópia de leitura (SQLite em memória) desta sessão do browser."""
    if CHAVE_BASE not in st.session_state:
        st.session_state[CHAVE_BASE] = nova_base_local()
    return st.session_state[CHAVE_BASE]


def executar(funcao, *args, **kwargs):
    """Chama funcao(cliente, sessao, ...). Se o token expirou, renova-o uma vez e repete."""
    c = cliente()
    try:
        return funcao(c, sessao(), *args, **kwargs)
    except SessaoExpirada:
        atual = sessao()
        if atual is None:
            raise
        try:
            st.session_state[CHAVE_SESSAO] = c.renovar(atual.refresh_token)
        except Exception:
            sair()
            raise SessaoExpirada()
        return funcao(c, sessao(), *args, **kwargs)


def entrar(email: str, senha: str) -> None:
    st.session_state[CHAVE_SESSAO] = cliente().entrar(email.strip(), senha)
    recarregar_dados()


def sair() -> None:
    for chave in list(st.session_state.keys()):
        del st.session_state[chave]


def recarregar_dados() -> dict[str, int]:
    """Só leitura. Chamado no login e pelo botão 'Atualizar dados'."""
    contagens = executar(carregar_snapshot, base())
    st.session_state[CHAVE_ATUALIZADO] = datetime.now(timezone.utc)
    return contagens


def atualizado_em() -> datetime | None:
    return st.session_state.get(CHAVE_ATUALIZADO)
