"""Carregamento dos modelos do repositório privado do Hugging Face (CPU, com cache) e inferência base.

Arquiteturas e pré-processamento exatamente como no app.py. HF_TOKEN vem de st.secrets (fallback: ambiente).
Em desenvolvimento, MODELOS_LOCAIS_DIR pode apontar para uma pasta com os mesmos .pth (sem Hugging Face).
"""
import hashlib
from dataclasses import dataclass
from pathlib import Path

import streamlit as st
import torch
import torch.nn as nn
from PIL import Image
from torchvision import models, transforms

from eucanutri_web import config
from eucanutri_web.ia.hibrido import CLASSES

FICHEIROS = {"ResNet50": "resnet50_eucalipto.pth", "EfficientNet-B0": "efficientnet_eucalipto.pth"}
DISPOSITIVO = torch.device("cpu")  # Forçamos CPU para o Streamlit Free Tier

# --- PRÉ-PROCESSAMENTO DA IMAGEM (igual ao app.py) ---
transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
])


@dataclass
class ModeloCarregado:
    nome: str
    rede: nn.Module
    versao: str  # repo@commit:ficheiro, ou local:ficheiro:sha256


def _resnet50() -> nn.Module:
    model_rn = models.resnet50(weights=None)
    in_features_rn = model_rn.fc.in_features
    model_rn.fc = nn.Sequential(
        nn.Linear(in_features_rn, 256),
        nn.ReLU(),
        nn.Dropout(0.3),
        nn.Linear(256, len(CLASSES))
    )
    return model_rn


def _efficientnet_b0() -> nn.Module:
    model_en = models.efficientnet_b0(weights=None)
    in_features_en = model_en.classifier[1].in_features
    model_en.classifier = nn.Sequential(
        nn.Dropout(p=0.2, inplace=True),
        nn.Linear(in_features_en, len(CLASSES))
    )
    return model_en


ARQUITETURAS = {"ResNet50": _resnet50, "EfficientNet-B0": _efficientnet_b0}


def construir(nome: str, caminho_pesos: str | Path) -> nn.Module:
    rede = ARQUITETURAS[nome]()
    rede.load_state_dict(torch.load(caminho_pesos, map_location=DISPOSITIVO))
    rede.eval()
    return rede


def _versao_hf(repo: str, caminho: str, ficheiro: str) -> str:
    # hf_hub_download devolve .../snapshots/<commit>/<ficheiro>
    commit = Path(caminho).parent.name
    return f"{repo}@{commit[:12]}:{ficheiro}"


def _versao_local(caminho: Path) -> str:
    resumo = hashlib.sha256(caminho.read_bytes()).hexdigest()[:12]
    return f"local:{caminho.name}:{resumo}"


@st.cache_resource(show_spinner=False)
def carregar_modelos(repo_id: str, pasta_local: str | None = None) -> tuple[dict[str, ModeloCarregado], dict[str, str]]:
    """Devolve (modelos carregados, erros por modelo). Um modelo em falha não impede o outro."""
    carregados, erros = {}, {}
    for nome, ficheiro in FICHEIROS.items():
        try:
            if pasta_local:
                caminho = Path(pasta_local) / ficheiro
                if not caminho.exists():
                    raise FileNotFoundError(f"{caminho} não existe")
                versao = _versao_local(caminho)
            else:
                from huggingface_hub import hf_hub_download

                caminho = hf_hub_download(repo_id=repo_id, filename=ficheiro, token=config.hf_token())
                versao = _versao_hf(repo_id, caminho, ficheiro)
            carregados[nome] = ModeloCarregado(nome, construir(nome, caminho), versao)
        except Exception as erro:  # token em falta, repo privado sem acesso, ficheiro em falta
            erros[nome] = f"{type(erro).__name__}: {erro}"
    return carregados, erros


def modelos_disponiveis() -> tuple[dict[str, ModeloCarregado], dict[str, str]]:
    return carregar_modelos(config.hf_repo(), config.pasta_modelos_local())


def probabilidades_base(rede: nn.Module, imagem: Image.Image) -> dict[str, float]:
    """Saída softmax do modelo, antes das regras (previsão original)."""
    img_tensor = transform(imagem.convert("RGB")).unsqueeze(0)
    with torch.no_grad():
        outputs = rede(img_tensor)
        probabilities = torch.nn.functional.softmax(outputs[0], dim=0)
    return {CLASSES[i]: float(probabilities[i]) for i in range(len(CLASSES))}
