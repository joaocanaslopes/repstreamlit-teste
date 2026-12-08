"""O esquema híbrido tem de dar exatamente o mesmo que o predict() do app.py original, para todas as respostas."""
import itertools
import random

import pytest

from eucanutri_web.ia.hibrido import (CLASSES, PERGUNTAS, aplicar_regras, diagnosticar, filtros_por_omissao,
                                      regras_aplicadas)


def predict_original(confidences, localizacao_ramo, cor_folha, necrose_vshape, stress_hidrico, presenca_insetos,
                     geada, estado_folha):
    """Corpo de regras do predict() do app.py, copiado tal como foi entregue (a partir de 'confidences = ...')."""
    confidences = dict(confidences)
    if estado_folha == "Tecido Assintomático (Sem lesões ou manchas)":
        confidences['normal'] = 0.95
        for k in confidences:
            if k != 'normal':
                confidences[k] = 0.01 / (len(CLASSES) - 1)
    else:
        if localizacao_ramo == "Ramo Jovem / Topo":
            if confidences.get('K', 0) > 0.15 or confidences.get('B', 0) > 0.15:
                if confidences.get('N', 0) < max(confidences.get('K', 0), confidences.get('B', 0)):
                    confidences['B'] *= 1.7
        elif localizacao_ramo == "Ramo Velho / Base / Indiferente":
            if cor_folha == "Amarelecimento uniforme":
                confidences['N'] *= 1.5
            elif cor_folha == "Coloração arroxeada / avermelhada":
                confidences['P'] *= 1.5
        if necrose_vshape == "Sim (Presença de necrose marginal / V-shape)":
            confidences['K'] *= 1.5
        if stress_hidrico == "Sim (Presente)":
            confidences['K'] *= 1.2
        if presenca_insetos == "Sim":
            confidences['não nutricional'] *= 1.5
        if geada == "Sim":
            confidences['não nutricional'] *= 1.5
        total = sum(confidences.values())
        if total > 0:
            confidences = {k: v/total for k, v in confidences.items()}
    return confidences


def _aleatorias(semente):
    rng = random.Random(semente)
    valores = [rng.random() ** 3 for _ in CLASSES]
    total = sum(valores)
    return {c: v / total for c, v in zip(CLASSES, valores)}


def test_classes_e_opcoes_iguais_ao_app_py():
    assert CLASSES == ['B', 'K', 'N', 'P', 'normal', 'não nutricional']
    assert filtros_por_omissao() == {
        "localizacao_ramo": "Ramo Velho / Base / Indiferente",
        "cor_folha": "Outro / Sem padrão específico",
        "necrose_vshape": "Não",
        "stress_hidrico": "Não conclusivo / Irrelevante (Desativar)",
        "presenca_insetos": "Não",
        "geada": "Desativar / Não relevante",
        "estado_folha": "Presença de Sintomas / Danos Visíveis",
    }


@pytest.mark.parametrize("semente", range(25))
def test_todas_as_combinacoes_dao_o_mesmo_que_o_original(semente):
    base = _aleatorias(semente)
    for combinacao in itertools.product(*[p.opcoes for p in PERGUNTAS]):
        filtros = dict(zip([p.chave for p in PERGUNTAS], combinacao))
        esperado = predict_original(base, **filtros)
        obtido = aplicar_regras(base, **filtros)
        assert obtido.keys() == esperado.keys()
        for c in CLASSES:
            assert obtido[c] == pytest.approx(esperado[c], abs=1e-12)


def test_regra_boro_dispara_com_k_alto_e_n_baixo():
    base = {'B': 0.1, 'K': 0.4, 'N': 0.1, 'P': 0.1, 'normal': 0.2, 'não nutricional': 0.1}
    filtros = {**filtros_por_omissao(), "localizacao_ramo": "Ramo Jovem / Topo"}
    r = diagnosticar(base, "ResNet50", "teste", filtros)
    assert r.probabilidades_originais == base  # a previsão original fica intacta
    assert r.probabilidades_ajustadas['B'] == pytest.approx(0.17 / 1.07)
    assert r.regras == ["Bloco 1: ramo jovem, regra Boro → B × 1.7"]
    assert r.classe_original == 'K' and r.classe == 'K'


def test_geada_e_insetos_somam_boosts_em_nao_nutricional():
    base = {c: 1 / 6 for c in CLASSES}
    filtros = {**filtros_por_omissao(), "geada": "Sim", "presenca_insetos": "Sim"}
    r = diagnosticar(base, "EfficientNet-B0", "teste", filtros)
    assert r.classe == 'não nutricional'
    assert r.probabilidades_ajustadas['não nutricional'] == pytest.approx((2.25 / 6) / (5 / 6 + 2.25 / 6))
    assert len(r.regras) == 2


def test_assintomatico_fixa_normal():
    r = diagnosticar(_aleatorias(1), "ResNet50", "t",
                     {**filtros_por_omissao(), "estado_folha": "Tecido Assintomático (Sem lesões ou manchas)"})
    assert r.classe == 'normal' and r.confianca == pytest.approx(0.95)


def test_regras_aplicadas_coincidem_com_alteracoes():
    for semente in range(10):
        base = _aleatorias(semente)
        for combinacao in itertools.product(*[p.opcoes for p in PERGUNTAS]):
            filtros = dict(zip([p.chave for p in PERGUNTAS], combinacao))
            ajustadas = aplicar_regras(base, **filtros)
            mudou = any(abs(ajustadas[c] - base[c]) > 1e-12 for c in CLASSES)
            assert bool(regras_aplicadas(base, **filtros)) == mudou
