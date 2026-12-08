"""Segredos e configuração: primeiro st.secrets, depois variáveis de ambiente. Nunca valores reais no código."""
import os

REPO_HF_PADRAO = "Rainozita/eucalipto-weights"
IPMA_PADRAO = "https://api.ipma.pt/open-data"


def segredo(nome: str, padrao: str | None = None) -> str | None:
    valor = None
    try:
        import streamlit as st

        valor = st.secrets.get(nome)
    except Exception:  # sem secrets.toml, ou fora do Streamlit
        valor = None
    if valor in (None, ""):
        valor = os.getenv(nome, padrao)
    return valor


def supabase_url() -> str | None:
    url = segredo("SUPABASE_URL")
    return url.rstrip("/") if url else None


def supabase_chave_publica() -> str | None:
    # Só a chave publishable. A service key nunca deve ser configurada nesta app.
    return segredo("SUPABASE_PUBLISHABLE_KEY")


def hf_token() -> str | None:
    return segredo("HF_TOKEN")


def hf_repo() -> str:
    return segredo("HF_REPO_ID", REPO_HF_PADRAO) or REPO_HF_PADRAO


def pasta_modelos_local() -> str | None:
    """Opcional, só para desenvolvimento: pasta com os .pth (sem Hugging Face)."""
    return segredo("MODELOS_LOCAIS_DIR")


def ipma_base() -> str:
    return (segredo("IPMA_BASE_URL", IPMA_PADRAO) or IPMA_PADRAO).rstrip("/")
