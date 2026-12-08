"""Identidade visual EucaNutri (a mesma paleta da desktop_app/ui/tema.py) adaptada a Streamlit, PC e telemóvel:
barra de topo verde, navegação lateral branca, cartões brancos com borda fina, badges com contorno."""
from html import escape

import streamlit as st

from eucanutri_web.ponte import tema_desktop as T

CSS = f"""
<style>
:root {{
  --eu-verde: {T.VERDE}; --eu-verde-escuro: {T.VERDE_ESCURO}; --eu-verde-tinta: {T.VERDE_TINTA};
  --eu-azul: {T.AZUL}; --eu-tinta: {T.TINTA}; --eu-suave: {T.COR_SUAVE}; --eu-fundo: {T.FUNDO};
  --eu-borda: {T.BORDA}; --eu-filete: {T.FILETE}; --eu-ambar: {T.AMBAR}; --eu-ambar-tinta: {T.AMBAR_TINTA};
}}
html, body, [class*="css"] {{ font-family: "Segoe UI", Inter, system-ui, -apple-system, sans-serif; }}

/* Barra de topo verde (o cabeçalho do Streamlit, que no telemóvel tem o botão do menu) */
header[data-testid="stHeader"] {{ background: var(--eu-verde); height: 3.25rem; }}
header[data-testid="stHeader"]::before {{
  content: "🌿 EucaNutri"; color: #fff; font-weight: 700; font-size: 1.15rem; position: absolute;
  left: 3.6rem; top: 0.8rem; letter-spacing: .2px; }}
header[data-testid="stHeader"] button, header[data-testid="stHeader"] svg {{ color: #fff !important; fill: #fff; }}

/* Navegação lateral branca, item ativo em verde */
section[data-testid="stSidebar"] {{ background: #fff; border-right: 1px solid var(--eu-borda); }}
[data-testid="stSidebarNav"] a {{ border-radius: 5px; }}
[data-testid="stSidebarNav"] a[aria-current="page"] {{ background: var(--eu-verde-tinta); border-left: 3px solid var(--eu-verde); }}
[data-testid="stSidebarNav"] a[aria-current="page"] span {{ color: var(--eu-verde) !important; font-weight: 700; }}

/* Página */
.block-container {{ padding-top: 4.2rem; padding-bottom: 3rem; max-width: 1400px; }}
.eu-pagina {{ background:#fff; border:1px solid var(--eu-borda); border-radius:7px; padding:.75rem 1rem;
  margin-bottom:1rem; display:flex; justify-content:space-between; align-items:center; gap:.75rem; flex-wrap:wrap; }}
.eu-ante {{ color: var(--eu-suave); font-size: .78rem; margin-bottom: .1rem; }}
.eu-titulo {{ color: #26352E; font-size: 1.35rem; font-weight: 700; line-height: 1.2; }}
.eu-ligacao {{ color:#237644; background:#EDF8F1; border-radius:12px; padding:4px 11px; font-size:.78rem; font-weight:600; }}

/* Cartões: st.container(border=True, key="cartao_…") */
[class*="st-key-cartao"] {{ background:#fff; border-color: var(--eu-borda) !important; border-radius:7px; }}
.eu-rotulo {{ color:#87938F; font-size:.72rem; font-weight:700; letter-spacing:1px; text-transform:uppercase; }}
.eu-titulo-cartao {{ color: var(--eu-verde-escuro); font-weight:700; font-size:1.05rem; margin:.1rem 0 .35rem 0; }}
.eu-kpi {{ font-size:1.8rem; font-weight:800; color: var(--eu-tinta); line-height:1.1; }}
.eu-nota {{ font-size:.8rem; color:#82908B; }}

/* Badges com contorno, como na desktop_app */
.eu-badge {{ display:inline-block; border-radius:10px; padding:1px 8px; font-size:.72rem; font-weight:700;
  border:1px solid #D9E0DC; color:#5D6D66; margin:0 .25rem .2rem 0; white-space:nowrap; }}
.eu-badge.aviso {{ color:#A85C23; border-color:#D9894F; }}
.eu-badge.bem {{ color:#287B48; border-color:#75B98C; }}
.eu-badge.azul {{ color:#3C667F; border-color:#9DC0DA; }}
.eu-badge.pendente {{ color:#A85C23; border-color:#E9B98A; background:#FFF4E3; }}
.eu-badge.rascunho {{ color:#6F6652; border-color:#D6CFBF; background:#F6F3EC; }}

/* Resultado do diagnóstico */
.eu-resultado {{ border-radius:7px; padding:.8rem 1rem; margin:.25rem 0 .6rem 0; border:1px solid; }}
.eu-resultado.carencia {{ background:#FFF7E9; border-color:#EED7AD; border-left:4px solid var(--eu-ambar); color:#7A4A15; }}
.eu-resultado.normal {{ background:#F1F8F3; border-color:#BFE2CB; border-left:4px solid var(--eu-verde); color:#1C5F35; }}
.eu-resultado.nao_nutricional {{ background:#E8F0F3; border-color:#C9DAE2; border-left:4px solid var(--eu-azul); color:#3B6373; }}
.eu-resultado .grande {{ font-size:1.35rem; font-weight:800; }}

/* Passos do assistente */
.eu-passos {{ display:flex; gap:.35rem; flex-wrap:wrap; margin-bottom:.75rem; }}
.eu-passo {{ padding:3px 10px; border-radius:13px; font-size:.78rem; background:#F0F3F1; color:#607069; }}
.eu-passo.ativo {{ background: var(--eu-verde); color:#fff; font-weight:700; }}
.eu-passo.feito {{ background: var(--eu-verde-tinta); color: var(--eu-verde-escuro); }}

/* Telemóvel */
@media (max-width: 640px) {{
  .block-container {{ padding-left: .7rem; padding-right: .7rem; padding-top: 3.9rem; }}
  .eu-titulo {{ font-size: 1.15rem; }}
  header[data-testid="stHeader"]::before {{ left: 3.2rem; font-size: 1.05rem; }}
}}
</style>
"""


def aplicar() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def badge(texto: str, tipo: str = "") -> str:
    return f'<span class="eu-badge {tipo}">{escape(str(texto))}</span>'


def barra_pagina(ante: str, titulo: str, ligacao: str | None = None) -> None:
    direita = f'<span class="eu-ligacao">{escape(ligacao)}</span>' if ligacao else ""
    st.markdown(f'<div class="eu-pagina"><div><div class="eu-ante">{escape(ante)}</div>'
                f'<div class="eu-titulo">{escape(titulo)}</div></div>{direita}</div>', unsafe_allow_html=True)


def titulo_cartao(rotulo: str, titulo: str | None = None) -> None:
    html = f'<div class="eu-rotulo">{escape(rotulo)}</div>'
    if titulo:
        html += f'<div class="eu-titulo-cartao">{escape(titulo)}</div>'
    st.markdown(html, unsafe_allow_html=True)


def cartao(chave: str):
    return st.container(border=True, key=f"cartao_{chave}")


def passos(nomes: list[str], atual: int) -> None:
    html = "".join(f'<span class="eu-passo {"ativo" if i == atual else "feito" if i < atual else ""}">'
                   f'{i + 1}. {escape(n)}</span>' for i, n in enumerate(nomes))
    st.markdown(f'<div class="eu-passos">{html}</div>', unsafe_allow_html=True)


def classe_badge(classe: str | None) -> str:
    """Badge da classe Fabres (Muito baixa … Muito alta) com as cores da desktop_app."""
    if not classe:
        return badge("sem classe")
    fundo, texto = T.TINTAS_CLASSE.get(classe, T.TINTA_SEM_DADOS)
    return (f'<span class="eu-badge" style="background:{fundo};color:{texto};border-color:{fundo}">'
            f'{escape(classe)}</span>')
