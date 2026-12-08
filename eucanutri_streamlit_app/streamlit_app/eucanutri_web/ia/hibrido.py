"""Diagnóstico híbrido: Deep Learning (ResNet50 / EfficientNet-B0) + regras agronómicas.

As classes, as opções das perguntas e as regras são as do app.py original, sem alterações de valores ou de ordem.
A única diferença é estrutural: a probabilidade base do modelo é guardada antes das regras (previsão original,
para comparação) e as regras aplicadas ficam listadas para o técnico que valida.
"""
from dataclasses import dataclass, field

# Ordem alfabética exata do ImageFolder do PyTorch
CLASSES = ['B', 'K', 'N', 'P', 'normal', 'não nutricional']
MODELOS = ["ResNet50", "EfficientNet-B0"]
VERSAO_REGRAS = "regras-hibridas-app.py-v1"

# --- Perguntas (texto exato das opções do app.py; o índice é o valor por omissão do app.py) ---
DESATIVAR = "Desativar este filtro (Teste)"
RAMO_JOVEM = "Ramo Jovem / Topo"
RAMO_VELHO = "Ramo Velho / Base / Indiferente"
AMARELECIMENTO = "Amarelecimento uniforme"
ARROXEADA = "Coloração arroxeada / avermelhada"
NECROSE_SIM = "Sim (Presença de necrose marginal / V-shape)"
STRESS_SIM = "Sim (Presente)"
ASSINTOMATICO = "Tecido Assintomático (Sem lesões ou manchas)"


@dataclass(frozen=True)
class Pergunta:
    chave: str
    rotulo: str
    opcoes: list[str]
    indice: int
    ajuda: str


PERGUNTAS: list[Pergunta] = [
    Pergunta("localizacao_ramo", "1. Zona do Ramo:", [DESATIVAR, RAMO_JOVEM, RAMO_VELHO], 2,
             "Localização principal do sintoma na planta."),
    Pergunta("cor_folha", "2. Cor / Sintoma Foliar:",
             [DESATIVAR, AMARELECIMENTO, ARROXEADA, "Outro / Sem padrão específico"], 3,
             "Cruza com folhas velhas para Azoto (N) ou Fósforo (P)."),
    Pergunta("necrose_vshape", "3. Necrose Marginal / V-shape (Potássio):", [DESATIVAR, NECROSE_SIM, "Não"], 2,
             "Indica carência de Potássio (K) agravada."),
    Pergunta("stress_hidrico", "4. Condições Externas (Défice Hídrico / Salinidade):",
             ["Não conclusivo / Irrelevante (Desativar)", STRESS_SIM, "Não"], 0,
             "CE02 (Défice hídrico) ou CE12 (Salinidade) - Boost em K (*1.2)."),
    Pergunta("presenca_insetos", "5. Presença de Insetos / Pragas:", [DESATIVAR, "Sim", "Não"], 2,
             "Dano biótico (desvia o diagnóstico para Não Nutricional)."),
    Pergunta("geada", "5b. Geada:", ["Desativar / Não relevante", "Sim", "Não"], 0,
             "Dano abiótico por geada (boost de 1.5 em Não Nutricional)."),
    Pergunta("estado_folha", "6. Integridade Foliar (Geral):",
             ["Presença de Sintomas / Danos Visíveis", ASSINTOMATICO], 0,
             "Filtro rápido para tecido totalmente saudável."),
]
CHAVES_FILTROS = [p.chave for p in PERGUNTAS]


def filtros_por_omissao() -> dict[str, str]:
    return {p.chave: p.opcoes[p.indice] for p in PERGUNTAS}


def aplicar_regras(confidences_base: dict[str, float], localizacao_ramo, cor_folha, necrose_vshape, stress_hidrico,
                   presenca_insetos, geada, estado_folha) -> dict[str, float]:
    """Regras de pós-processamento agronómico do app.py, copiadas sem alterações. Não altera o dicionário recebido."""
    confidences = dict(confidences_base)

    # --- REGRAS DE PÓS-PROCESSAMENTO AGRONÓMICO (Lógica Híbrida) ---

    # Bloco 6: Filtro de Tecido Assintomático (Normal vs Não Nutricional)
    if estado_folha == "Tecido Assintomático (Sem lesões ou manchas)":
        confidences['normal'] = 0.95
        for k in confidences:
            if k != 'normal':
                confidences[k] = 0.01 / (len(CLASSES) - 1)

    else:
        # Bloco 1 & 2: Zona do Ramo + Cor da Folha (Linha 1, 2 e 3 da Matriz)
        if localizacao_ramo == "Ramo Jovem / Topo":
            # Regra Boro (Linha 1)
            if confidences.get('K', 0) > 0.15 or confidences.get('B', 0) > 0.15:
                if confidences.get('N', 0) < max(confidences.get('K', 0), confidences.get('B', 0)):
                    confidences['B'] *= 1.7

        elif localizacao_ramo == "Ramo Velho / Base / Indiferente":
            # Regra Azoto - N (Linha 2: Folhas velhas + Amarelecimento uniforme)
            if cor_folha == "Amarelecimento uniforme":
                confidences['N'] *= 1.5

            # Regra Fósforo - P (Linha 3: Folhas velhas + Coloração arroxeada/avermelhada)
            elif cor_folha == "Coloração arroxeada / avermelhada":
                confidences['P'] *= 1.5

        # Bloco 3: Necrose em V-shape / Marginal (Linha 4: Potássio - K)
        if necrose_vshape == "Sim (Presença de necrose marginal / V-shape)":
            confidences['K'] *= 1.5

        # Bloco 4: Condições Externas - Défice Hídrico / Salinidade (Linha 5)
        if stress_hidrico == "Sim (Presente)":
            confidences['K'] *= 1.2

        # Bloco 5: Presença de Insetos / Pragas (Boost em Não Nutricional)
        if presenca_insetos == "Sim":
            confidences['não nutricional'] *= 1.5

        # Bloco 5b: Geada (Boost em Não Nutricional)
        if geada == "Sim":
            confidences['não nutricional'] *= 1.5

        # Normalizar probabilidades finais para somar 1.0 se algum boost foi aplicado
        total = sum(confidences.values())
        if total > 0:
            confidences = {k: v/total for k, v in confidences.items()}

    return confidences


def regras_aplicadas(confidences_base: dict[str, float], localizacao_ramo, cor_folha, necrose_vshape, stress_hidrico,
                     presenca_insetos, geada, estado_folha) -> list[str]:
    """Que regras de aplicar_regras dispararam (as mesmas condições), para registo e revisão. Não altera valores."""
    c = confidences_base
    if estado_folha == ASSINTOMATICO:
        return ["Bloco 6: tecido assintomático → normal = 0.95"]
    regras = []
    if localizacao_ramo == RAMO_JOVEM:
        if (c.get('K', 0) > 0.15 or c.get('B', 0) > 0.15) and c.get('N', 0) < max(c.get('K', 0), c.get('B', 0)):
            regras.append("Bloco 1: ramo jovem, regra Boro → B × 1.7")
    elif localizacao_ramo == RAMO_VELHO:
        if cor_folha == AMARELECIMENTO:
            regras.append("Bloco 2: ramo velho + amarelecimento uniforme → N × 1.5")
        elif cor_folha == ARROXEADA:
            regras.append("Bloco 2: ramo velho + coloração arroxeada → P × 1.5")
    if necrose_vshape == NECROSE_SIM:
        regras.append("Bloco 3: necrose marginal / V-shape → K × 1.5")
    if stress_hidrico == STRESS_SIM:
        regras.append("Bloco 4: défice hídrico / salinidade → K × 1.2")
    if presenca_insetos == "Sim":
        regras.append("Bloco 5: insetos / pragas → não nutricional × 1.5")
    if geada == "Sim":
        regras.append("Bloco 5b: geada → não nutricional × 1.5")
    return regras


@dataclass
class ResultadoDiagnostico:
    modelo: str
    versao_modelo: str
    filtros: dict[str, str]
    probabilidades_originais: dict[str, float]
    probabilidades_ajustadas: dict[str, float]
    regras: list[str] = field(default_factory=list)

    @property
    def classe_original(self) -> str:
        return max(self.probabilidades_originais, key=self.probabilidades_originais.get)

    @property
    def classe(self) -> str:
        return max(self.probabilidades_ajustadas, key=self.probabilidades_ajustadas.get)

    @property
    def confianca(self) -> float:
        return self.probabilidades_ajustadas[self.classe]

    @property
    def confianca_original(self) -> float:
        return self.probabilidades_originais[self.classe_original]

    def ordenadas(self) -> list[tuple[str, float]]:
        return sorted(self.probabilidades_ajustadas.items(), key=lambda item: item[1], reverse=True)


def diagnosticar(probabilidades_base: dict[str, float], modelo: str, versao_modelo: str,
                 filtros: dict[str, str]) -> ResultadoDiagnostico:
    argumentos = {k: filtros[k] for k in CHAVES_FILTROS}
    return ResultadoDiagnostico(
        modelo=modelo, versao_modelo=versao_modelo, filtros=argumentos,
        probabilidades_originais=dict(probabilidades_base),
        probabilidades_ajustadas=aplicar_regras(probabilidades_base, **argumentos),
        regras=regras_aplicadas(probabilidades_base, **argumentos),
    )


def tipo_resultado(classe: str) -> str:
    """'carencia' | 'normal' | 'nao_nutricional' (para o destaque visual, como no app.py)."""
    if classe in ['B', 'K', 'N', 'P']:
        return "carencia"
    return "normal" if classe == 'normal' else "nao_nutricional"
