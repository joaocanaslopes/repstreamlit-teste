# EucaNutri Web (Streamlit, PC e telemóvel)

Versão online da `desktop_app` para os técnicos RAIZ: mesma identidade visual, mesma lógica de domínio, com o diagnóstico híbrido (ResNet50 / EfficientNet-B0 + regras agronómicas), validação humana no Supabase e meteorologia do IPMA por localização.

**Nada é gravado sem um botão de commit.** Carregar uma foto, mudar filtros, executar o diagnóstico ou ler localização e meteorologia não escreve na base de dados. Só três botões escrevem, sempre depois de mostrar o que vai ser gravado:

| Botão | Grava em |
|---|---|
| Nova visita → **Gravar visita (commit)** | `eucanutri.visitas_verif_carencia` |
| Análise com IA → **Gravar previsão (commit)** | visita (se nova) → Storage + `fotos_visitas` (se foto nova) → `previsoes_modelo` |
| Validação → **Preparar validação** → **Confirmar e gravar (commit)** | `validacoes_previsao` |

## Ecrãs

| Ecrã | O que faz |
|---|---|
| Início | Lista de trabalho (talhões em carência primeiro), contadores e atalhos |
| Talhões | Mapa satélite com o estado de cada talhão e ficha (análises foliar/solo com classes Fabres, histórico, visitas) |
| Nova visita | Assistente com os campos de `chave/campos.py` (identificação, contexto e despiste, sintomas, conclusão) |
| Análise com IA | 3 colunas: **1** foto e identificação (talhão, visita, data, localização), **2** modelo e perguntas de contexto, **3** previsão original vs ajustada, clima IPMA + `clima_*` e commit |
| Visitas | Lista (app e QField), ficha, fotografias, previsões e estado de validação |
| Validação | Fila `v_previsoes_pendentes`, decisão do técnico, exemplos em `v_exemplos_elegiveis_treino` (CSV) |
| Relatórios | Relatório da `desktop_app` no ecrã e em PDF, com a previsão da IA mais recente |

Ficaram de fora a Sincronização e o modo offline. Ao recarregar a página do browser, é preciso entrar de novo (a sessão vive só na memória do Streamlit).

## Instalar

1. **Supabase (uma vez):** correr `supabase/migrations/20_previsoes_validacao.sql` no SQL editor. Cria `previsoes_modelo`, `validacoes_previsao`, as duas vistas, a RLS para qualquer técnico autenticado, a leitura das fotos de todas as visitas no Storage e a leitura das tabelas `clima_*` / `ce_*`. Pode ser corrido mais do que uma vez.
2. **Segredos:** copiar `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` (local) ou colar em Streamlit Cloud → Settings → Secrets: `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` (nunca a service key), `HF_TOKEN`.
3. **Streamlit Community Cloud:** repositório `joaocanaslopes/hackthon_clone`, ramo `main`, *Main file path* `streamlit_app/app.py`. O `requirements.txt` desta pasta instala o PyTorch CPU.

Local:

```bash
pip install -r streamlit_app/requirements.txt
streamlit run streamlit_app/app.py
python -m pytest streamlit_app/tests      # 60 testes
```

## Como está construído

- `eucanutri_web/ponte.py` importa a lógica da `desktop_app` sem a alterar e sem Qt (`chave/`, `dominio/`, `relatorio/`, `sync/cliente.py`, `dados/armazenamento.py`). As cores do PDF vêm do próprio `ui/tema.py`, lido sem as linhas PySide6.
- No login, as mesmas tabelas que a desktop_app descarrega são lidas para uma base SQLite em memória por sessão, e os módulos de domínio funcionam sem alterações.
- `ia/hibrido.py` tem as classes, as opções e as regras do `app.py` original. Um teste compara todas as combinações de respostas com o código original. A previsão do modelo antes das regras é guardada para comparação.
- `ia/modelos.py` descarrega `resnet50_eucalipto.pth` e `efficientnet_eucalipto.pth` de `Rainozita/eucalipto-weights` com `HF_TOKEN` (CPU, `st.cache_resource`) e regista o commit dos pesos em `versao_modelo`.
- **Meteorologia:** primeiro o IPMA (estação válida mais próxima, últimas 24 h, e previsão a 5 dias do local mais próximo), depois as tabelas `clima_*` como complemento: `clima_parcelas_associacao` para o talhão, ou `clima_localizacoes` por Haversine, mais `clima_observacoes_diarias` nos 30 dias anteriores e o ponto mais próximo de `clima_estacoes_diarias`. As observações do IPMA só cobrem as últimas 24 h; numa visita antiga a app avisa que são condições atuais.
- **Localização:** fotografia (GPS EXIF), centro do talhão, dispositivo (só depois de marcar "Autorizo…"; o browser pede depois a permissão) ou manual.

## Limitações conhecidas

- A chave dicotómica continua por integrar (como na desktop_app): o relatório indica "pendente".
- A inferência usa a imagem tal como chega, sem corrigir a rotação EXIF, tal como o `app.py` original.
- O mapa usa Leaflet e mosaicos Esri carregados da internet.
