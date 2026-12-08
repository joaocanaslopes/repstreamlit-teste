"""Supabase falso para os testes: responde às leituras com dados pequenos e regista todas as escritas."""
import io
import uuid
from datetime import date, timedelta

from PIL import Image

from eucanutri_web.supabase_online import Sessao

UID = "00000000-0000-0000-0000-0000000000aa"
QUADRADO = {"type": "Polygon", "coordinates": [[[-30000, 60000], [-29000, 60000], [-29000, 61000],
                                                [-30000, 61000], [-30000, 60000]]]}
HOJE = date.today()


def jpeg(cor=(90, 140, 60)) -> bytes:
    saida = io.BytesIO()
    Image.new("RGB", (64, 48), cor).save(saida, "JPEG")
    return saida.getvalue()


def previsao_pendente():
    probs = {"B": 0.05, "K": 0.6, "N": 0.1, "P": 0.05, "normal": 0.1, "não nutricional": 0.1}
    return {"id_previsao": "11111111-1111-1111-1111-111111111111", "criado_em": "2026-12-01T10:00:00+00:00",
            "criado_por": UID, "criado_por_nome": "Ana Teste", "modelo": "ResNet50", "versao_modelo": "repo@abc:r.pth",
            "versao_regras": "v1", "classe_prevista_original": "K", "confianca_original": 0.6,
            "probabilidades_originais": probs, "classe_prevista": "K", "confianca": 0.65,
            "probabilidades_ajustadas": probs, "regras_aplicadas": ["Bloco 3"], "contexto": {"geada": "Não"},
            "localizacao": {"lat": 40.2, "lon": -8.4, "origem": "talhao"}, "clima": {"ipma": None},
            "id_foto": "foto_visita_{f1}", "photo_path": "visitas/x/foto_visita_f1.jpg", "filename": "f1.jpg",
            "id_visita_verif_carencia": "visita_carencia_{v1}", "id_parcela": "P1", "dt_visita": "2026-11-30T09:00:00",
            "responsavel_registo": "Ana Teste", "hipotese_tecnico": "K", "cod_talhao": "T01",
            "dcr_ext_14": "VALE DAS EIRAS", "regiao": "Centro"}


class FakeCliente:
    def __init__(self):
        self.escritas: list[tuple] = []
        self.tabelas = {
            "parcelas_talhoes": [{"id_parcela": "P1", "dcr_ext_14": "VALE DAS EIRAS", "cod_talhao": "T01",
                                  "regiao": "Centro", "clone": "C1", "idade": 4, "area_ha": 12.5, "geom": QUADRADO},
                                 {"id_parcela": "P2", "dcr_ext_14": "MONTE ALTO", "cod_talhao": "T02",
                                  "regiao": "Tejo", "clone": "C2", "idade": 6, "area_ha": 8.0, "geom": None}],
            "analises_folhas": [{"id_amostra_folha": "A1", "id_parcela": "P1", "dt_recolha": "2026-05-01",
                                 "n_pct": 1.2, "n_classe": "Média", "p_pct": 0.08, "p_classe": "Alta",
                                 "k_pct": 0.3, "k_classe": "Baixa", "b_mg_kg": 20, "b_classe": "Média"}],
            "analises_solo": [], "diagnose_visual": [], "referencia_classes": [], "sintomas_nutrientes": [],
            "fotografias": [], "tecnicos_talhoes": [],
            "visitas_verif_carencia": [{"id_visita_verif_carencia": "visita_carencia_{v1}", "id_parcela": "P1",
                                        "dt_visita": "2026-11-30T09:00:00", "responsavel_registo": "Ana Teste",
                                        "hipotese_tecnico": "K", "evid_seca": "Sim", "created_by": UID}],
        }
        self.consultas = {
            "fotos_visitas": [{"id_foto": "foto_visita_{f1}", "id_visita_verif_carencia": "visita_carencia_{v1}",
                               "photo_path": "visitas/x/foto_visita_f1.jpg", "filename": "f1.jpg",
                               "latitude": "40.2", "longitude": "-8.4"}],
            "previsoes_modelo": [], "validacoes_previsao": [], "v_previsoes_pendentes": [previsao_pendente()],
            "v_exemplos_elegiveis_treino": [], "v_ce_contexto_visitas_atual": [],
            "clima_parcelas_associacao": [{"id_parcela": "P1", "localizacao_id": 7, "principal": True,
                                           "distancia_m": 850, "metodo_associacao": "mais_proxima"}],
            "clima_observacoes_diarias": [{"data": (HOJE - timedelta(days=d)).isoformat(), "temp_min_c": -1.0 + d,
                                           "temp_max_c": 14.0, "temp_media_c": 7.0, "precipitacao_mm": 0.5,
                                           "humidade_relativa_pct": 80, "evapotranspiracao_mm": 1.0}
                                          for d in range(5)],
            "clima_localizacoes": [], "clima_estacoes_diarias": [],
        }

    # Auth
    def entrar(self, email, senha):
        if senha != "certa":
            raise RuntimeError("Invalid login credentials")
        return Sessao("token", "refresh", UID, "Ana Teste", 0)

    def renovar(self, refresh):
        return Sessao("token2", "refresh", UID, "Ana Teste", 0)

    # Leituras
    def selecionar(self, tabela, sessao, esquema="eucanutri", colunas="*"):
        return [dict(l) for l in self.tabelas.get(tabela, [])]

    def consultar(self, tabela, sessao, esquema="eucanutri", colunas="*", filtros=None, ordem=None, limite=None):
        linhas = [dict(l) for l in self.consultas.get(tabela, [])]
        for coluna, condicao in filtros or []:
            if condicao.startswith("eq."):
                linhas = [l for l in linhas if coluna not in l or str(l[coluna]) == condicao[3:]]
        return linhas

    def baixar_ficheiro(self, bucket, caminho, sessao):
        return jpeg()

    def rpc(self, funcao, args, sessao, esquema="public"):
        assert funcao == "contexto_parcela", f"RPC inesperada: {funcao}"
        return []

    # Escritas (registadas)
    def inserir(self, tabela, linhas, sessao, esquema="eucanutri"):
        self.escritas.append(("inserir", tabela, linhas))
        if tabela == "previsoes_modelo":
            return [{**linhas[0], "id_previsao": str(uuid.uuid4())}]
        return [dict(linhas[0])]

    def inserir_ou_atualizar(self, tabela, linhas, sessao, chave):
        self.escritas.append(("upsert", tabela, linhas))

    def enviar_ficheiro(self, bucket, caminho, dados, tipo, sessao):
        self.escritas.append(("storage", bucket, caminho))


OBS_IPMA = {
    "2026-12-08T10:00": {"1": {"temperatura": 5.0, "humidade": 90.0, "precAcumulada": 0.2, "intensidadeVentoKM": 7.0,
                               "pressao": 1020.0}, "2": None},
    "2026-12-08T11:00": {"1": {"temperatura": -0.5, "humidade": 95.0, "precAcumulada": -99.0,
                               "intensidadeVentoKM": 3.0, "pressao": 1021.0}, "2": None},
}
ESTACOES_IPMA = [
    {"geometry": {"type": "Point", "coordinates": [-8.41, 40.21]}, "type": "Feature",
     "properties": {"idEstacao": 2, "localEstacao": "Sem dados"}},
    {"geometry": {"type": "Point", "coordinates": [-8.45, 40.25]}, "type": "Feature",
     "properties": {"idEstacao": 1, "localEstacao": "Coimbra, Bencanta"}},
]
LOCAIS_IPMA = {"owner": "IPMA", "country": "PT", "data": [
    {"idRegiao": 1, "idAreaAviso": "CBR", "idConcelho": 3, "globalIdLocal": 1060300, "latitude": "40.2111",
     "idDistrito": 6, "local": "Coimbra", "longitude": "-8.4291"}]}
PREVISAO_IPMA = {"owner": "IPMA", "country": "PT", "globalIdLocal": 1060300, "dataUpdate": "2026-12-08T10:31:02",
                 "data": [{"precipitaProb": "0.0", "tMin": "2.1", "tMax": "14.5", "predWindDir": "NW",
                           "idWeatherType": 2, "classWindSpeed": 1, "longitude": "-8.4291",
                           "forecastDate": "2026-12-08", "latitude": "40.2111"}]}


def ipma_falso(caminho: str):
    if caminho.endswith("stations.json"):
        return ESTACOES_IPMA
    if caminho.endswith("observations.json"):
        return OBS_IPMA
    if caminho.endswith("distrits-islands.json"):
        return LOCAIS_IPMA
    if "forecast" in caminho:
        return PREVISAO_IPMA
    raise AssertionError(caminho)
