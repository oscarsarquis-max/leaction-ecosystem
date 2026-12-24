"""Constantes e contrato do Motor de Decisão Tática legado (Transformação Digital)."""

from __future__ import annotations

# Domínios oficiais restritos — é estritamente proibido inventar outros.
TD_OFFICIAL_DOMAINS: tuple[str, ...] = (
    "Estratégia",
    "Cultura",
    "Processos",
    "Tecnologia",
    "Dados",
    "Clientes",
)

TD_OFFICIAL_DOMAINS_SET = frozenset(TD_OFFICIAL_DOMAINS)

# Planos gravados antes do prompt 78 usam o nome antigo deste campo.
LEGACY_AREA_FIELD = "paneldx_domain"


def read_area_tematica(payload, default: str = "") -> str:
    """Lê a área temática. Aceita o nome antigo em planos já gravados."""
    if not isinstance(payload, dict):
        return str(default or "").strip()
    for key in ("area_tematica", LEGACY_AREA_FIELD):
        value = payload.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return str(default or "").strip()

# Mapeamento dos domínios de avaliação legado (9) → taxonomia TD (6).
ASSESSMENT_DOMAIN_TO_TD: dict[str, str] = {
    "ds": "Estratégia",
    "bm": "Processos",
    "ic": "Cultura",
    "dc": "Dados",
    "cc": "Cultura",
    "dg": "Estratégia",
    "dp": "Tecnologia",
    "cap": "Tecnologia",
    "dm": "Tecnologia",
    # Aliases por nome
    "estratégia digital": "Estratégia",
    "estrategia digital": "Estratégia",
    "estratégia": "Estratégia",
    "estrategia": "Estratégia",
    "modelos de negócio": "Processos",
    "modelo de negócio digital": "Processos",
    "processos": "Processos",
    "inovação": "Cultura",
    "cultura de inovação": "Cultura",
    "cultura": "Cultura",
    "cultura de dados": "Dados",
    "dados": "Dados",
    "colaboração": "Cultura",
    "clientes": "Clientes",
    "governança": "Estratégia",
    "plataformas": "Tecnologia",
    "capacidades": "Tecnologia",
    "métricas": "Tecnologia",
    "tecnologia": "Tecnologia",
}

# Materialização no estilo Gênese legado (sprint_governance)
TD_GENESE_MAX_SPRINTS = 12
TD_GENESE_ONDA1_ATIVAS = 3
TD_BOARD_SLOT_COUNT = 5
TD_FOCUS_ALERT_LIMIT = 12

TD_AI_MAX_TOKENS = 16384

# Schema de sprint (prompt CoT) — campos _analise_* são raciocínio obrigatório antes da justificativa.
TD_SPRINT_SCHEMA: dict = {
    "type": "object",
    "required": [
        "id_bloc",
        "nome_sprint",
        "area_tematica",
        "_analise_gap",
        "_analise_gemba",
        "_analise_contexto",
        "justificativa_baseada_no_relatorio",
    ],
    "properties": {
        "id_bloc": {
            "type": "string",
            "description": "UUID do bloco metodológico (obrigatório — use id_bloc do catálogo)",
        },
        "nome_sprint": {"type": "string", "description": "Título pelo valor que a iniciativa cria, sem nome de tecnologia."},
        "como_poderiamos": {"type": "string", "description": "Pergunta que começa com Como poderíamos."},
        "metrica_de_sucesso": {"type": "string", "description": "Métrica de sucesso da iniciativa."},
        "area_tematica": {
            "type": "string",
            "enum": list(TD_OFFICIAL_DOMAINS),
        },
        "origin_type": {
            "type": "string",
            "enum": ["baseline", "kaizen_emergent"],
        },
        "objetivo": {"type": "string"},
        "descricao": {"type": "string"},
        "_analise_gap": {
            "type": "string",
            "description": (
                "PASSO 1: Descreva qual foi a fragilidade exata identificada no Survey "
                "do diagnóstico para este bloco."
            ),
        },
        "_analise_gemba": {
            "type": "string",
            "description": (
                "PASSO 2: Identifique e descreva qual falha, gargalo ou impeditivo real "
                "relatado nos IMPEDITIVOS_DO_GEMBA tem relação direta com essa fragilidade. "
                "Se os impeditivos estiverem vazios ou não tiverem relação, escreva: "
                "'Não há correlação direta com os registros recentes do Gemba'."
            ),
        },
        "_analise_contexto": {
            "type": "string",
            "description": (
                "PASSO 3: Descreva como a falta deste bloco afeta os objetivos estratégicos "
                "descritos no CONTEXTO_INSTITUCIONAL."
            ),
        },
        "justificativa_baseada_no_relatorio": {
            "type": "string",
            "description": (
                "PASSO FINAL: Sintetize obrigatoriamente as três análises anteriores "
                "(_analise_gap, _analise_gemba e _analise_contexto) num ÚNICO parágrafo "
                "fluido, com tom consultivo e maduro. Não use tópicos."
            ),
        },
        "derv_defi": {"type": "string", "description": "definição do entregável"},
        "derv_comp": {"type": "string", "description": "competências necessárias"},
        "criteria_dod": {
            "type": "object",
            "properties": {
                "required": {"type": "array", "items": {"type": "string"}},
                "context_education": {"type": "array", "items": {"type": "string"}},
            },
        },
        "atividades_taticas": {"type": "array", "items": {"type": "string"}},
        "swot_type": {"type": "string"},
        "swot_justification": {"type": "string"},
        "week_sprn": {"type": "integer"},
        "targv_sprn": {"type": "integer"},
        "priority_rank": {"type": "integer"},
        "gemba_driven": {"type": "boolean"},
        "onda": {"type": "string"},
    },
}

TD_GENESIS_OUTPUT_SCHEMA: dict = {
    "type": "object",
    "required": ["sprints"],
    "properties": {
        "sprints": {
            "type": "array",
            "items": TD_SPRINT_SCHEMA,
        }
    },
}

TD_GENESIS_SYSTEM_CONTRACT = """Você atua como o motor de decisão do roadmap. Sua única função é ler o diagnóstico e as ocorrências reais do gemba e devolver um backlog de sprints do framework.

REGRAS:
1. A prioridade segue os pares de dimensão e domínio do próprio framework, na ordem do catálogo. Não reordene por uma lista genérica de áreas.
2. O campo area_tematica só classifica a sprint em Estratégia, Cultura, Processos, Tecnologia, Dados ou Clientes. Ele não define a ordem e não aparece como título.
3. Não invente ocorrência de gemba. Se o resumo disser que não há ocorrências, não crie sprint de gemba.
4. A justificativa é um parágrafo só. Ela junta a distância do diagnóstico, o que acontece na operação (só se houver ocorrência real) e o contexto da organização. Não escreva a justificativa só com a nota.
5. Preencha primeiro _analise_gap, _analise_gemba e _analise_contexto. Eles sustentam o parágrafo de justificativa_baseada_no_relatorio.
6. A resposta é um único objeto JSON válido. Sem saudação, sem markdown e sem texto fora do JSON.
7. Responda em português do Brasil, na língua de quem gere a organização. Use o glossário do setor. Não copie nome de método em inglês.
8. O que vem do diagnóstico, das justificativas da escola e do contexto é fato. Consequência e risco são possibilidade: use "tende a", "pode" ou "costuma". Não invente acontecimentos, números ou falas da escola.
9. Cada iniciativa é de crescimento: o título diz o valor que ela cria, não a ferramenta. Não use portal, painel, aplicativo, sistema ou plataforma no título. Escreva também como_poderiamos (começa com Como poderíamos) e metrica_de_sucesso.
10. Cada frase começa com letra maiúscula. A justificativa não começa em minúscula.
"""
