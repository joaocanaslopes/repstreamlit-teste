"""Supabase online: o ClienteSupabase da desktop_app (Auth, PostgREST, Storage) com consultas filtradas e inserções
que devolvem as linhas criadas. Sessão do técnico guardada em st.session_state (nunca em disco).

Leituras: livres. Escritas: só as funções chamadas a partir de botões de commit (ver previsoes.py e visitas).
"""
from pathlib import Path

import httpx

from eucanutri_web import ponte  # noqa: F401
from eucanutri_app.config import Config
from eucanutri_app.dados.armazenamento import Armazenamento
from eucanutri_app.sync.cliente import ClienteSupabase, SemRede, Sessao, SessaoExpirada
from eucanutri_app.sync.descarregar import TABELAS_LEITURA, descarregar_tudo

__all__ = ["ClienteOnline", "Sessao", "SessaoExpirada", "SemRede", "mensagem_erro", "nova_base_local",
           "carregar_snapshot", "TABELAS_LEITURA"]


class ClienteOnline(ClienteSupabase):
    def consultar(self, tabela: str, sessao: Sessao, esquema: str = "eucanutri", colunas: str = "*",
                  filtros: list[tuple[str, str]] | None = None, ordem: str | None = None,
                  limite: int | None = None) -> list[dict]:
        """GET com filtros PostgREST, p.ex. [("id_parcela", "eq.X"), ("data", "gte.2026-01-01")]."""
        params: list[tuple[str, str]] = [("select", colunas), *(filtros or [])]
        if ordem:
            params.append(("order", ordem))
        if limite:
            params.append(("limit", str(limite)))
        resposta = self._pedido("GET", f"/rest/v1/{tabela}", sessao, params=params, headers={"Accept-Profile": esquema})
        return resposta.json()

    def inserir(self, tabela: str, linhas: list[dict], sessao: Sessao, esquema: str = "eucanutri") -> list[dict]:
        """INSERT simples (sem upsert): falha se a chave já existir. Devolve as linhas gravadas."""
        cabecalhos = {"Content-Profile": esquema, "Prefer": "return=representation"}
        resposta = self._pedido("POST", f"/rest/v1/{tabela}", sessao, json=linhas, headers=cabecalhos)
        return resposta.json() if resposta.content else []


def criar_cliente(url: str, chave_publica: str) -> ClienteOnline:
    return ClienteOnline(Config(url.rstrip("/"), chave_publica), httpx.Client(timeout=30))


def mensagem_erro(erro: Exception) -> str:
    """Texto legível de um erro do Supabase (PostgREST devolve JSON com message/details/hint)."""
    if isinstance(erro, SessaoExpirada):
        return "Sessão expirada: entre novamente."
    if isinstance(erro, SemRede):
        return "Sem ligação ao Supabase."
    if isinstance(erro, httpx.HTTPStatusError):
        try:
            dados = erro.response.json()
        except ValueError:
            return f"Erro {erro.response.status_code}: {erro.response.text[:300]}"
        partes = [dados.get(k) for k in ("message", "msg", "error_description", "details", "hint") if dados.get(k)]
        return f"Erro {erro.response.status_code}: " + " · ".join(str(p) for p in partes)
    return str(erro) or type(erro).__name__


def nova_base_local() -> Armazenamento:
    """Base SQLite em memória, uma por sessão do browser: guarda a cópia de leitura usada pelos módulos de domínio."""
    return Armazenamento(Path(":memory:"))


def carregar_snapshot(cliente: ClienteOnline, sessao: Sessao, base: Armazenamento) -> dict[str, int]:
    """Só leitura: as mesmas tabelas que a desktop_app descarrega (talhões, análises, visitas, fotos...)."""
    return descarregar_tudo(cliente, sessao, base)
