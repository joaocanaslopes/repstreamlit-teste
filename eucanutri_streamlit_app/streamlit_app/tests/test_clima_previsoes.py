from datetime import date

import pytest

from eucanutri_web import previsoes
from eucanutri_web.clima import geo, ipma, supabase_clima
from eucanutri_web.clima.servico import contexto_climatico, resumo_para_gravar, sugestoes
from eucanutri_web.ia.hibrido import diagnosticar, filtros_por_omissao
from tests import fakes


def test_haversine_lisboa_porto():
    assert geo.haversine_km(38.7223, -9.1393, 41.1579, -8.6291) == pytest.approx(274, abs=3)


def test_centroide_do_talhao_em_wgs84():
    lat, lon = geo.centroide_wgs84({"geom": fakes.QUADRADO})
    assert 39.5 < lat < 40.9 and -8.9 < lon < -7.6


def test_ipma_salta_estacao_sem_dados_e_resume_24h():
    obs = ipma.observacao_mais_proxima(40.2, -8.4, ipma.ler_estacoes(fakes.ESTACOES_IPMA), fakes.OBS_IPMA)
    assert obs["estacao"] == "Coimbra, Bencanta"
    assert obs["temp_min_c"] == -0.5 and obs["temp_max_c"] == 5.0
    assert obs["precipitacao_mm"] == 0.2  # -99 ignorado
    assert obs["n_horas"] == 2


def test_ipma_previsao_e_locais():
    distancia, local = ipma.local_previsao_mais_proximo(40.2, -8.4, ipma.ler_locais(fakes.LOCAIS_IPMA))
    assert local["globalIdLocal"] == 1060300 and distancia < 5
    dia = ipma.ler_previsao(fakes.PREVISAO_IPMA)[0]
    assert dia == {"data": "2026-12-08", "tmin_c": 2.1, "tmax_c": 14.5, "prob_precipitacao_pct": 0.0,
                   "vento_dir": "NW", "tempo": "Pouco nublado"}


def test_contexto_climatico_ipma_primeiro_e_supabase_em_complemento(monkeypatch):
    monkeypatch.setattr(ipma, "_get", fakes.ipma_falso)
    for f in (ipma.obter_estacoes, ipma.obter_observacoes, ipma.obter_locais_previsao, ipma.obter_previsao):
        f.clear()
    c = contexto_climatico(40.2, -8.4, date.today(), "P1", fakes.FakeCliente(), object(), "dispositivo")
    assert c["prioridade"] == "IPMA"
    assert c["ipma"]["observacao"]["estacao_id"] == "1"
    assert c["ipma"]["previsao"]["local"] == "Coimbra"
    assert c["supabase"]["localizacao"]["metodo"] == "clima_parcelas_associacao"
    assert c["supabase"]["resumo"]["dias_geada_tmin_le_0"] == 2
    dicas = sugestoes(c)
    assert any("IPMA" in d and "geada" in d for d in dicas) and any("Supabase" in d for d in dicas)
    compacto = resumo_para_gravar(c)
    assert "diarias" not in compacto["supabase"] and compacto["supabase"]["resumo"]


def test_ipma_em_falha_nao_rebenta(monkeypatch):
    def falha(caminho):
        raise ConnectionError("sem rede")
    monkeypatch.setattr(ipma, "_get", falha)
    for f in (ipma.obter_estacoes, ipma.obter_observacoes, ipma.obter_locais_previsao, ipma.obter_previsao):
        f.clear()
    r = ipma.meteorologia_ipma(40.2, -8.4)
    assert r["observacao"] is None and len(r["erros"]) == 2


def test_supabase_coordenadas_sem_parcela_usa_haversine():
    cliente = fakes.FakeCliente()
    cliente.consultas["clima_localizacoes"] = [
        {"localizacao_id": 1, "lat_original": 40.5, "lon_original": -8.4},
        {"localizacao_id": 2, "lat_original": 40.21, "lon_original": -8.41}]
    r = supabase_clima.clima_supabase(cliente, object(), 40.2, -8.4, date.today(), None)
    assert r["localizacao"]["localizacao_id"] == 2 and r["localizacao"]["metodo"].startswith("haversine")


def _resultado():
    base = {"B": 0.1, "K": 0.4, "N": 0.1, "P": 0.1, "normal": 0.2, "não nutricional": 0.1}
    return diagnosticar(base, "ResNet50", "repo@abc:r.pth", {**filtros_por_omissao(), "geada": "Sim"})


def test_linha_previsao_guarda_original_e_ajustada():
    linha = previsoes.linha_previsao(_resultado(), "foto_x", {"lat": 1}, {"ipma": None}, "Ana")
    assert linha["classe_prevista_original"] == "K" and linha["probabilidades_originais"]["K"] == 0.4
    assert linha["probabilidades_ajustadas"]["não nutricional"] > 0.1
    assert linha["contexto"]["geada"] == "Sim" and linha["regras_aplicadas"]
    assert "criado_por" not in linha  # vem de auth.uid() na base de dados


def test_plano_com_visita_e_foto_novas_grava_por_ordem():
    cliente = fakes.FakeCliente()
    sessao = cliente.entrar("a", "certa")
    visita = {"id_visita_verif_carencia": "visita_carencia_{n}", "id_parcela": "P1"}
    foto = {"id_foto": "foto_visita_{abc-1}", "id_visita_verif_carencia": "visita_carencia_{n}", "filename": "F.JPG"}
    plano = previsoes.PlanoPrevisao(previsoes.linha_previsao(_resultado(), foto["id_foto"], None, None, "Ana"),
                                    visita_nova=visita, foto_nova=foto, foto_bytes=b"x")
    assert len(plano.descrever()) == 3
    gravada = previsoes.executar_plano_previsao(cliente, sessao, plano)
    assert [(e[0], e[1]) for e in cliente.escritas] == [
        ("upsert", "visitas_verif_carencia"), ("storage", "fotos"), ("upsert", "fotos_visitas"),
        ("inserir", "previsoes_modelo")]
    assert cliente.escritas[1][2] == f"visitas/{fakes.UID}/foto_visita_abc-1.jpg"
    assert cliente.escritas[2][2][0]["photo_path"] == cliente.escritas[1][2]
    assert gravada["id_previsao"]


@pytest.mark.parametrize("decisao,classe,fund,apta,ok", [
    ("confirmada", "K", "", True, True),
    ("confirmada", "N", "", False, False),
    ("corrigida", "K", "x", False, False),
    ("corrigida", "N", "", False, False),
    ("corrigida", "N", "manchas de geada", True, True),
    ("rejeitada", "K", "", True, False),
    ("inconclusiva", "K", "", False, True),
])
def test_regras_de_validacao_iguais_as_da_base(decisao, classe, fund, apta, ok):
    assert (previsoes.erros_validacao(decisao, classe, "K", fund, apta, "Ana") == []) is ok


def test_linha_validacao_sem_classe_quando_rejeitada():
    linha = previsoes.linha_validacao("id", "rejeitada", "K", "  ", True, " Ana ")
    assert linha == {"id_previsao": "id", "decisao": "rejeitada", "classe_validada": None, "fundamento": None,
                     "apta_treino": False, "tecnico_nome": "Ana"}
