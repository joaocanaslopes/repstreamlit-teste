-- EucaNutri Database
-- Migration 20: Previsões da IA e validação humana (app Streamlit EucaNutri Web)
--
--   visitas_verif_carencia (1) ─< fotos_visitas (1) ─< previsoes_modelo (1) ─< validacoes_previsao
--   v_previsoes_pendentes       = previsões ainda sem nenhuma revisão (fila do técnico)
--   v_exemplos_elegiveis_treino = fotografias cuja última revisão confirma/corrige a classe e as marca aptas para treino
--
-- Princípios:
--   * Uma linha de previsoes_modelo é uma execução do modelo sobre uma fotografia. Guarda a previsão ORIGINAL do
--     modelo (antes das regras agronómicas) e a AJUSTADA (depois das regras), o contexto e o clima usados.
--     Não é alterada nem apagada pelos técnicos (registo de auditoria).
--   * Uma linha de validacoes_previsao é uma revisão de um técnico. Também só se insere: uma nova revisão
--     substitui a anterior por ser mais recente (as vistas usam a última).
--   * Qualquer técnico autenticado lê as previsões e as fotografias por validar e regista revisões, mesmo de
--     visitas/fotos criadas por outro técnico (created_by) ou importadas do QField (created_by nulo).
--     O autor de cada linha é sempre auth.uid() (não pode gravar em nome de outro).
--   * A app só escreve nestas tabelas quando o técnico carrega num botão de commit.
--
-- Idempotente: pode ser corrido mais do que uma vez. Requer PostgreSQL 15+ (vistas security_invoker).

BEGIN;

-- Classes do modelo (ordem do ImageFolder) -----------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
                   WHERE n.nspname = 'eucanutri' AND t.typname = 'classe_ia') THEN
        CREATE DOMAIN eucanutri.classe_ia AS text
            CHECK (VALUE IN ('B', 'K', 'N', 'P', 'normal', 'não nutricional'));
    END IF;
END $$;
COMMENT ON DOMAIN eucanutri.classe_ia IS 'As 6 classes do classificador de folhas: B, K, N, P, normal, não nutricional.';

-- previsoes_modelo -----------------------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS eucanutri.previsoes_modelo (
    id_previsao              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    id_foto                  varchar NOT NULL
        REFERENCES eucanutri.fotos_visitas (id_foto) ON UPDATE CASCADE ON DELETE CASCADE,

    modelo                   text NOT NULL CHECK (modelo IN ('ResNet50', 'EfficientNet-B0')),
    versao_modelo            text NOT NULL,   -- p.ex. Rainozita/eucalipto-weights@<commit>:resnet50_eucalipto.pth
    versao_regras            text NOT NULL,   -- versão das regras agronómicas do esquema híbrido

    classe_prevista_original eucanutri.classe_ia NOT NULL,   -- só modelo
    confianca_original       numeric(6, 5) NOT NULL CHECK (confianca_original BETWEEN 0 AND 1),
    probabilidades_originais jsonb NOT NULL CHECK (jsonb_typeof(probabilidades_originais) = 'object'),

    classe_prevista          eucanutri.classe_ia NOT NULL,   -- modelo + regras (resultado mostrado)
    confianca                numeric(6, 5) NOT NULL CHECK (confianca BETWEEN 0 AND 1),
    probabilidades_ajustadas jsonb NOT NULL CHECK (jsonb_typeof(probabilidades_ajustadas) = 'object'),
    regras_aplicadas         text[] NOT NULL DEFAULT '{}',

    contexto                 jsonb NOT NULL DEFAULT '{}'::jsonb,  -- respostas às perguntas / filtros agronómicos
    localizacao              jsonb,                               -- lat, lon, precisão, origem (dispositivo/foto/talhão/manual)
    clima                    jsonb,                               -- IPMA (prioritário) + clima_* usados no momento

    criado_por               uuid DEFAULT auth.uid() REFERENCES auth.users (id) ON DELETE SET NULL,
    criado_por_nome          text,
    criado_em                timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS previsoes_modelo_id_foto_idx ON eucanutri.previsoes_modelo (id_foto);
CREATE INDEX IF NOT EXISTS previsoes_modelo_criado_em_idx ON eucanutri.previsoes_modelo (criado_em DESC);

COMMENT ON TABLE eucanutri.previsoes_modelo IS
    'Uma execução do classificador híbrido sobre uma fotografia de fotos_visitas. Guarda a previsão original do modelo e a ajustada pelas regras agronómicas. Só inserção.';

-- validacoes_previsao --------------------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS eucanutri.validacoes_previsao (
    id_validacao    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    id_previsao     uuid NOT NULL
        REFERENCES eucanutri.previsoes_modelo (id_previsao) ON DELETE CASCADE,
    decisao         text NOT NULL CHECK (decisao IN ('confirmada', 'corrigida', 'rejeitada', 'inconclusiva')),
    classe_validada eucanutri.classe_ia,
    fundamento      text,
    apta_treino     boolean NOT NULL DEFAULT false,
    tecnico_id      uuid DEFAULT auth.uid() REFERENCES auth.users (id) ON DELETE SET NULL,
    tecnico_nome    text NOT NULL CHECK (length(btrim(tecnico_nome)) > 0),
    validado_em     timestamptz NOT NULL DEFAULT now(),

    -- confirmada/corrigida indicam a classe final; rejeitada/inconclusiva não
    CONSTRAINT validacoes_classe_conforme_decisao
        CHECK ((decisao IN ('confirmada', 'corrigida')) = (classe_validada IS NOT NULL)),
    -- só um exemplo com classe conhecida pode ir para treino
    CONSTRAINT validacoes_treino_com_classe
        CHECK (NOT apta_treino OR decisao IN ('confirmada', 'corrigida')),
    -- uma correção tem de ser fundamentada
    CONSTRAINT validacoes_correcao_fundamentada
        CHECK (decisao <> 'corrigida' OR length(btrim(coalesce(fundamento, ''))) > 0)
);
CREATE INDEX IF NOT EXISTS validacoes_previsao_id_previsao_idx
    ON eucanutri.validacoes_previsao (id_previsao, validado_em DESC);

COMMENT ON TABLE eucanutri.validacoes_previsao IS
    'Uma revisão de uma previsão por um técnico: decisão, classe confirmada/corrigida, fundamento, técnico, data e aptidão da fotografia para treino. Só inserção; vale a mais recente.';

-- Coerência com a previsão: confirmada = mesma classe; corrigida = classe diferente. Data sempre do servidor.
CREATE OR REPLACE FUNCTION eucanutri.validacoes_previsao_verificar()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
DECLARE
    prevista text;
BEGIN
    SELECT p.classe_prevista INTO prevista FROM eucanutri.previsoes_modelo p WHERE p.id_previsao = NEW.id_previsao;
    IF prevista IS NULL THEN
        RAISE EXCEPTION 'Previsão % não existe ou não é visível', NEW.id_previsao;
    END IF;
    IF NEW.decisao = 'confirmada' AND NEW.classe_validada IS DISTINCT FROM prevista THEN
        RAISE EXCEPTION 'Decisão "confirmada" exige a classe prevista (%); use "corrigida" para outra classe', prevista;
    END IF;
    IF NEW.decisao = 'corrigida' AND NEW.classe_validada = prevista THEN
        RAISE EXCEPTION 'Decisão "corrigida" exige uma classe diferente da prevista (%)', prevista;
    END IF;
    NEW.validado_em := now();
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS validacoes_previsao_verificar ON eucanutri.validacoes_previsao;
CREATE TRIGGER validacoes_previsao_verificar
    BEFORE INSERT ON eucanutri.validacoes_previsao
    FOR EACH ROW EXECUTE FUNCTION eucanutri.validacoes_previsao_verificar();

-- Vistas (security_invoker: aplicam a RLS de quem consulta) ----------------------------------------------------
CREATE OR REPLACE VIEW eucanutri.v_previsoes_pendentes
WITH (security_invoker = true) AS
SELECT p.id_previsao,
       p.criado_em,
       p.criado_por,
       p.criado_por_nome,
       p.modelo,
       p.versao_modelo,
       p.versao_regras,
       p.classe_prevista_original,
       p.confianca_original,
       p.probabilidades_originais,
       p.classe_prevista,
       p.confianca,
       p.probabilidades_ajustadas,
       p.regras_aplicadas,
       p.contexto,
       p.localizacao,
       p.clima,
       f.id_foto,
       f.photo_path,
       f.filename,
       f.latitude  AS foto_latitude,
       f.longitude AS foto_longitude,
       v.id_visita_verif_carencia,
       v.id_parcela,
       v.dt_visita,
       v.responsavel_registo,
       v.hipotese_tecnico,
       t.cod_talhao,
       t.dcr_ext_14,
       t.regiao
FROM eucanutri.previsoes_modelo p
JOIN eucanutri.fotos_visitas f ON f.id_foto = p.id_foto
LEFT JOIN eucanutri.visitas_verif_carencia v ON v.id_visita_verif_carencia = f.id_visita_verif_carencia
LEFT JOIN eucanutri.parcelas_talhoes t ON t.id_parcela = v.id_parcela
WHERE NOT EXISTS (SELECT 1 FROM eucanutri.validacoes_previsao r WHERE r.id_previsao = p.id_previsao);

COMMENT ON VIEW eucanutri.v_previsoes_pendentes IS
    'Fila de validação: previsões de previsoes_modelo ainda sem nenhuma revisão em validacoes_previsao.';

-- Uma linha por fotografia: vale a última revisão de qualquer previsão dessa fotografia.
CREATE OR REPLACE VIEW eucanutri.v_exemplos_elegiveis_treino
WITH (security_invoker = true) AS
WITH ultima_por_foto AS (
    SELECT DISTINCT ON (p.id_foto)
           p.id_foto, r.id_validacao, r.id_previsao, r.decisao, r.classe_validada, r.fundamento,
           r.apta_treino, r.tecnico_id, r.tecnico_nome, r.validado_em
    FROM eucanutri.validacoes_previsao r
    JOIN eucanutri.previsoes_modelo p ON p.id_previsao = r.id_previsao
    ORDER BY p.id_foto, r.validado_em DESC, r.id_validacao DESC
)
SELECT u.id_foto,
       f.photo_path,
       f.filename,
       u.classe_validada AS classe_treino,
       u.decisao,
       u.fundamento,
       u.tecnico_id,
       u.tecnico_nome,
       u.validado_em,
       u.id_validacao,
       p.id_previsao,
       p.modelo,
       p.versao_modelo,
       p.classe_prevista_original,
       p.classe_prevista,
       p.contexto,
       v.id_visita_verif_carencia,
       v.id_parcela,
       v.dt_visita
FROM ultima_por_foto u
JOIN eucanutri.previsoes_modelo p ON p.id_previsao = u.id_previsao
JOIN eucanutri.fotos_visitas f ON f.id_foto = u.id_foto
LEFT JOIN eucanutri.visitas_verif_carencia v ON v.id_visita_verif_carencia = f.id_visita_verif_carencia
WHERE u.decisao IN ('confirmada', 'corrigida')
  AND u.apta_treino
  AND u.classe_validada IS NOT NULL
  AND f.photo_path IS NOT NULL;

COMMENT ON VIEW eucanutri.v_exemplos_elegiveis_treino IS
    'Fotografias cuja última revisão confirma ou corrige a classe e as indica aptas para treino (classe_treino = rótulo).';

-- Permissões e RLS -----------------------------------------------------------------------------------------------
ALTER TABLE eucanutri.previsoes_modelo ENABLE ROW LEVEL SECURITY;
ALTER TABLE eucanutri.validacoes_previsao ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON eucanutri.previsoes_modelo, eucanutri.validacoes_previsao FROM anon, authenticated;
REVOKE ALL ON eucanutri.v_previsoes_pendentes, eucanutri.v_exemplos_elegiveis_treino FROM anon, authenticated;
GRANT USAGE ON SCHEMA eucanutri TO authenticated;
GRANT SELECT, INSERT ON eucanutri.previsoes_modelo, eucanutri.validacoes_previsao TO authenticated;
GRANT SELECT ON eucanutri.v_previsoes_pendentes, eucanutri.v_exemplos_elegiveis_treino TO authenticated;

-- Qualquer técnico autenticado lê tudo o que está por validar e já validado.
DROP POLICY IF EXISTS tecnicos_ler ON eucanutri.previsoes_modelo;
CREATE POLICY tecnicos_ler ON eucanutri.previsoes_modelo
    FOR SELECT TO authenticated USING (true);
DROP POLICY IF EXISTS tecnicos_ler ON eucanutri.validacoes_previsao;
CREATE POLICY tecnicos_ler ON eucanutri.validacoes_previsao
    FOR SELECT TO authenticated USING (true);

-- Qualquer técnico autenticado insere, sobre a fotografia de qualquer visita (sua, de outro técnico ou do QField),
-- mas só em seu próprio nome. Sem UPDATE/DELETE: as linhas são um registo de auditoria.
DROP POLICY IF EXISTS tecnicos_inserir ON eucanutri.previsoes_modelo;
CREATE POLICY tecnicos_inserir ON eucanutri.previsoes_modelo
    FOR INSERT TO authenticated WITH CHECK (criado_por = auth.uid());
DROP POLICY IF EXISTS tecnicos_inserir ON eucanutri.validacoes_previsao;
CREATE POLICY tecnicos_inserir ON eucanutri.validacoes_previsao
    FOR INSERT TO authenticated WITH CHECK (tecnico_id = auth.uid());

-- Fotografias no Storage: para validar, qualquer técnico autenticado lê as fotos de visitas de todos os técnicos
-- (fotos/visitas/<uid>/...). Escrever continua limitado à própria pasta (políticas da migração 18).
DROP POLICY IF EXISTS tecnicos_fotos_ler_todas_visitas ON storage.objects;
CREATE POLICY tecnicos_fotos_ler_todas_visitas ON storage.objects FOR SELECT TO authenticated
    USING (bucket_id = 'fotos' AND (storage.foldername(name))[1] = 'visitas');

-- Meteorologia e contexto externo (leitura) ----------------------------------------------------------------------
-- A app lê estas tabelas para complementar o IPMA. Se a RLS estiver ativa numa delas, cria a política de leitura.
DO $$
DECLARE
    tabela text;
BEGIN
    FOREACH tabela IN ARRAY ARRAY['clima_localizacoes', 'clima_parcelas_associacao', 'clima_observacoes_diarias',
                                  'clima_estacoes_diarias', 'ce_catalogo', 'ce_contextos_visita'] LOOP
        IF to_regclass('public.' || tabela) IS NOT NULL THEN
            EXECUTE format('GRANT SELECT ON public.%I TO authenticated', tabela);
            EXECUTE format('DROP POLICY IF EXISTS tecnicos_ler ON public.%I', tabela);
            EXECUTE format('CREATE POLICY tecnicos_ler ON public.%I FOR SELECT TO authenticated USING (true)', tabela);
        END IF;
    END LOOP;
    IF to_regclass('public.v_ce_contexto_visitas_atual') IS NOT NULL THEN
        GRANT SELECT ON public.v_ce_contexto_visitas_atual TO authenticated;
    END IF;
END $$;

COMMIT;

-- Depois de aplicar: Settings → API → Exposed schemas deve incluir eucanutri (já incluído para a desktop_app).
-- Verificação rápida (como técnico autenticado, no SQL editor com "role authenticated"):
--   SELECT count(*) FROM eucanutri.v_previsoes_pendentes;
--   SELECT count(*) FROM eucanutri.v_exemplos_elegiveis_treino;
