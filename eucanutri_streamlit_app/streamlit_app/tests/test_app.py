"""A app inteira com AppTest e um Supabase falso: todas as páginas abrem, e só os botões de commit escrevem."""
import shutil

import pytest
import torch
from streamlit.testing.v1 import AppTest

from eucanutri_web import estado
from eucanutri_web.clima import ipma
from eucanutri_web.ia import modelos
from tests import fakes

RAIZ = __import__("pathlib").Path(__file__).resolve().parents[1]
PTH_EFFNET = RAIZ.parent / "models" / "pesos-treino" / "pesos-treino-1" / "efficientnet_eucalipto.pth"


@pytest.fixture(scope="module")
def pasta_modelos(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("modelos")
    shutil.copy(PTH_EFFNET, pasta / "efficientnet_eucalipto.pth")  # pesos reais da equipa
    torch.manual_seed(0)
    torch.save(modelos._resnet50().state_dict(), pasta / "resnet50_eucalipto.pth")  # mesma arquitetura, pesos aleatórios
    return pasta


@pytest.fixture
def app(monkeypatch, pasta_modelos):
    cliente = fakes.FakeCliente()
    monkeypatch.setattr(estado, "cliente", lambda: cliente)
    monkeypatch.setattr(ipma, "_get", fakes.ipma_falso)
    monkeypatch.setenv("MODELOS_LOCAIS_DIR", str(pasta_modelos))
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=180)
    at.run()
    at.text_input[0].input("eucanutrigeral@gmail.com")
    at.text_input[1].input("certa")
    at.button[0].click()
    at.run()
    assert not at.exception, at.exception
    return at, cliente


def _botao(at, texto):
    return next(b for b in at.button if b.label.startswith(texto))


def test_login_errado_mostra_erro(monkeypatch):
    monkeypatch.setattr(estado, "cliente", lambda: fakes.FakeCliente())
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)
    at.run()
    at.text_input[0].input("x@y.z")
    at.text_input[1].input("errada")
    at.button[0].click()
    at.run()
    assert any("Não foi possível entrar" in e.value for e in at.error)


@pytest.mark.parametrize("pagina", ["inicio", "talhoes", "nova_visita", "analise_ia", "visitas", "validacao",
                                    "relatorios"])
def test_todas_as_paginas_abrem_sem_escrever(app, pagina):
    at, cliente = app
    at.switch_page(f"paginas/{pagina}.py")
    at.run()
    assert not at.exception, at.exception
    assert cliente.escritas == []


def test_analise_ia_so_grava_no_commit(app):
    at, cliente = app
    at.switch_page("paginas/analise_ia.py")
    at.run()
    # Coluna 1: talhão P1, visita existente, fotografia já registada (descarregada do Storage falso)
    at.selectbox(key="ia_talhao").set_value("P1")
    at.run()
    assert at.selectbox(key="ia_visita_P1").value == "visita_carencia_{v1}"
    at.radio(key="ia_fonte_foto").set_value(at.radio(key="ia_fonte_foto").options[1])
    at.run()
    assert not at.exception, at.exception
    assert at.radio(key="ia_loc_origem_4").value == "Fotografia (GPS da imagem)"
    # Coluna 2: mudar filtros e escolher modelo
    at.radio(key="ia_geada").set_value("Sim")
    at.radio(key="ia_modelo").set_value("EfficientNet-B0")
    at.run()
    _botao(at, "Executar Diagnóstico").click()
    at.run()
    assert not at.exception, at.exception
    assert cliente.escritas == [], "executar o diagnóstico não pode gravar"
    textos = " ".join(m.value for m in at.markdown)
    assert "Previsão original do modelo (EfficientNet-B0)" in textos
    assert "IPMA" in textos and "Supabase clima_*" in textos
    commit = _botao(at, "💾 Gravar previsão")
    assert commit.disabled  # sem confirmação explícita
    confirmar = next(c for c in at.checkbox if c.key and c.key.startswith("ia_confirmo_"))
    confirmar.check()
    at.run()
    _botao(at, "💾 Gravar previsão").click()
    at.run()
    assert not at.exception, at.exception
    assert [(e[0], e[1]) for e in cliente.escritas] == [("inserir", "previsoes_modelo")]
    linha = cliente.escritas[0][2][0]
    assert linha["id_foto"] == "foto_visita_{f1}" and linha["modelo"] == "EfficientNet-B0"
    assert linha["contexto"]["geada"] == "Sim"
    assert set(linha["probabilidades_originais"]) == {"B", "K", "N", "P", "normal", "não nutricional"}
    assert linha["clima"]["ipma"]["observacao"]["estacao"] == "Coimbra, Bencanta"
    assert linha["localizacao"]["origem"] == "fotografia"
    # Não volta a gravar a mesma previsão
    assert not any(b.label.startswith("💾 Gravar previsão") for b in at.button)


def test_validacao_prepara_e_so_grava_ao_confirmar(app):
    at, cliente = app
    at.switch_page("paginas/validacao.py")
    at.run()
    assert not at.exception, at.exception
    at.radio[0].set_value("corrigida")
    classe = next(s for s in at.selectbox if s.label.startswith("Classe final"))
    classe.set_value("N")
    at.text_area[0].input("Clorose uniforme em folhas velhas")
    at.checkbox[0].check()
    _botao(at, "Preparar validação").click()
    at.run()
    assert not at.exception, at.exception
    assert cliente.escritas == []
    _botao(at, "✅ Confirmar e gravar").click()
    at.run()
    assert not at.exception, at.exception
    assert [(e[0], e[1]) for e in cliente.escritas] == [("inserir", "validacoes_previsao")]
    assert cliente.escritas[0][2][0] == {"id_previsao": "11111111-1111-1111-1111-111111111111", "decisao": "corrigida",
                                         "classe_validada": "N", "fundamento": "Clorose uniforme em folhas velhas",
                                         "apta_treino": True, "tecnico_nome": "Ana Teste"}


def test_validacao_invalida_nao_grava(app):
    at, cliente = app
    at.switch_page("paginas/validacao.py")
    at.run()
    at.radio[0].set_value("corrigida")  # mesma classe (K) e sem fundamento
    _botao(at, "Preparar validação").click()
    at.run()
    assert len(at.error) >= 2 and cliente.escritas == []
    assert not any(b.label.startswith("✅ Confirmar") for b in at.button)


def test_nova_visita_grava_so_no_ultimo_passo(app):
    at, cliente = app
    at.switch_page("paginas/nova_visita.py")
    at.run()
    at.selectbox(key="nv_talhao").set_value("P1")
    at.run()
    for passo in range(4):
        if passo == 1:  # Contexto e despiste: a resposta tem de chegar ao último passo
            at.radio(key="nv_evid_seca").set_value("Sim")
            at.run()
        _botao(at, "Seguinte").click()
        at.run()
        assert not at.exception, at.exception
    assert cliente.escritas == []
    at.checkbox(key="nv_confirmo").check()
    at.run()
    _botao(at, "💾 Gravar visita").click()
    at.run()
    assert not at.exception, at.exception
    assert [(e[0], e[1]) for e in cliente.escritas] == [("upsert", "visitas_verif_carencia")]
    linha = cliente.escritas[0][2][0]
    assert linha["id_parcela"] == "P1" and linha["responsavel_registo"] == "Ana Teste"
    assert linha["evid_seca"] == "Sim"
    assert not any(k.startswith("_") for k in linha)


def test_relatorio_gera_pdf(app):
    at, cliente = app
    at.switch_page("paginas/relatorios.py")
    at.run()
    assert not at.exception, at.exception
    assert any("Exportar PDF" in str(getattr(e, "proto", "")) for e in at.get("download_button"))
