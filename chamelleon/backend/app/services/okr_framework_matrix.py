"""Sugestão de OKR nascida do framework. Educação tem matriz própria; os demais setores ficam na canônica."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.sector_constants import (
    LEGACY_DIME_ID_TO_KEY,
    is_canonical_education_framework,
    is_canonical_education_sector,
)
from app.database.models import (
    FrameworkBlock,
    FrameworkDeliverable,
    FrameworkDimension,
    FrameworkDomain,
    db,
)
from app.models.okr_models import OkrDriver, OkrKeyResult, OkrKpi, OkrObjective
from app.services.okr_canonical import CANONICAL_OKR_MATRIX

logger = logging.getLogger(__name__)

SECTOR_DIMENSION_KEY = {"educacao": "LA", "educação": "LA"}

DIMENSION_ORDER = ("SV", "HC", "FS", "LA", "DA")

DOMAIN_ORDER = ("ds", "bm", "ic", "dc", "cc", "dg", "dp", "cap", "dm")

FALLBACK_DIMENSION_NAMES = {
    "SV": "Visão Compartilhada",
    "HC": "Coração e Conexão",
    "FS": "Estrutura Fluida",
    "LA": "Aprendizagem em Ação",
    "DA": "Arquitetura Digital",
}

KEY_TO_LEGACY = {key: str(legacy) for legacy, key in LEGACY_DIME_ID_TO_KEY.items()}

# Objetivos e KRs no texto pedido. O KR de maturidade é acrescentado na hora do seed.
EDUCATION_OKR_SUGGESTION: list[dict[str, Any]] = [
    {
        "key": "SV",
        "objective": (
            "Toda a comunidade escolar conhece e persegue a mesma visão digital da escola."
        ),
        "key_results": [
            {
                "description": "Equipe que sabe explicar a missão digital da escola",
                "kr_type": "pulso",
                "measurement_source": "pulso",
                "domain_key": "ds",
                "block_name": "Missão Digital",
                "target_value": 90.0,
                "metric_unit": "%",
            },
            {
                "description": "Reuniões da direção que decidem com cenários e dados",
                "kr_type": "entrega",
                "measurement_source": "roadmap",
                "domain_key": "dc",
                "block_name": "Analítica de Cenários",
                "target_value": 100.0,
                "metric_unit": "%",
            },
        ],
        "kpis": [
            {"name": "Iniciativas do roadmap ligadas ao diagnóstico", "metric_unit": "%"},
        ],
    },
    {
        "key": "HC",
        "objective": (
            "Professores e equipe ensinam e trabalham com fluência digital "
            "e se sentem parte da mudança."
        ),
        "key_results": [
            {
                "description": (
                    "Professores que concluíram o programa de excelência pedagógica e digital"
                ),
                "kr_type": "entrega",
                "measurement_source": "roadmap",
                "domain_key": "cap",
                "block_name": "Desenvolvimento Profissional de Docentes",
                "target_value": 80.0,
                "metric_unit": "%",
            },
            {
                "description": "Clima digital da equipe (pulso trimestral, 0 a 10)",
                "kr_type": "pulso",
                "measurement_source": "pulso",
                "domain_key": "ds",
                "block_name": "Cultura e Clima Digital",
                "target_value": 7.5,
                "metric_unit": "pts",
            },
        ],
        "kpis": [
            {"name": "Horas de formação digital por professor no mês", "metric_unit": "h"},
            {"name": "Famílias que abrem o comunicado semanal", "metric_unit": "%"},
        ],
    },
    {
        "key": "FS",
        "objective": (
            "A gestão da escola funciona por processos digitais simples, "
            "com responsáveis claros e decisão rápida."
        ),
        "key_results": [
            {
                "description": (
                    "Processos-chave mapeados e digitalizados "
                    "(matrícula, rematrícula, ocorrências, substituição, comunicação)"
                ),
                "kr_type": "entrega",
                "measurement_source": "roadmap",
                "domain_key": "dg",
                "block_name": "Mapa de Processo",
                "target_value": 5.0,
                "metric_unit": "processos",
            },
            {
                "description": "Ocorrências da sala de aula resolvidas em até 15 dias",
                "kr_type": "evidencia",
                "measurement_source": "kaizen",
                "metric_key": "ocorrencias_resolvidas_15d_pct",
                "domain_key": "dg",
                "block_name": "Sistemas de Governança",
                "target_value": 80.0,
                "metric_unit": "%",
            },
        ],
        "kpis": [
            {"name": "Prazo de atendimento da secretaria", "metric_unit": "dias"},
        ],
    },
    {
        "key": "LA",
        "objective": (
            "O digital está dentro da aula: metodologias ativas, avaliação contínua "
            "e acompanhamento de cada aluno."
        ),
        "key_results": [
            {
                "description": (
                    "Aulas com metodologia ativa ou recurso digital registradas no inove4us"
                ),
                "kr_type": "evidencia",
                "measurement_source": "inove4us",
                "metric_key": "aulas_metodologia_ativa_pct",
                "domain_key": "cap",
                "block_name": "Pedagogias Digitais",
                "target_value": 60.0,
                "metric_unit": "%",
            },
            {
                "description": "Turmas com avaliação formativa digital a cada quinzena",
                "kr_type": "evidencia",
                "measurement_source": "inove4us",
                "domain_key": "dm",
                "block_name": "Avaliação Formativa",
                "target_value": 100.0,
                "metric_unit": "%",
            },
            {
                "description": (
                    "Professores que acompanham o painel de aprendizagem da turma toda semana"
                ),
                "kr_type": "evidencia",
                "measurement_source": "inove4us",
                "domain_key": "dc",
                "block_name": "Analítica de Aprendizagem",
                "target_value": 80.0,
                "metric_unit": "%",
            },
        ],
        "kpis": [
            {"name": "Frequência média dos alunos", "metric_unit": "%"},
            {"name": "Aulas planejadas que aconteceram", "metric_unit": "%"},
        ],
    },
    {
        "key": "DA",
        "objective": (
            "A escola tem uma base tecnológica segura, integrada e que funciona na hora da aula."
        ),
        "key_results": [
            {
                "description": "Aulas sem interrupção por falha de equipamento ou internet",
                "kr_type": "evidencia",
                "measurement_source": "inove4us",
                "metric_key": "aulas_sem_interrupcao_pct",
                "domain_key": "dp",
                "block_name": "Conectividade e Nuvem",
                "target_value": 99.0,
                "metric_unit": "%",
            },
            {
                "description": (
                    "Itens do manual de privacidade (LGPD) atendidos para dados de alunos e famílias"
                ),
                "kr_type": "entrega",
                "measurement_source": "roadmap",
                "domain_key": "dg",
                "block_name": "Privacidade de Dados",
                "target_value": 100.0,
                "metric_unit": "%",
            },
        ],
        "kpis": [
            {"name": "Internet disponível nas salas", "metric_unit": "%"},
        ],
    },
]


def dimension_display_name(name_dime: str | None, dimension_key: str) -> str:
    """Nome da dimensão sem o sufixo entre parênteses, como na prancheta."""
    fallback = FALLBACK_DIMENSION_NAMES.get(dimension_key, dimension_key)
    raw = (name_dime or "").strip()
    if not raw:
        return fallback
    suffix = f" ({dimension_key})"
    if raw.endswith(suffix):
        return raw[: -len(suffix)].strip() or fallback
    return raw


def tenant_uses_education_matrix(tenant_id: uuid.UUID) -> bool:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    if framework is None:
        return False
    if is_canonical_education_framework(framework.id):
        return True
    metadata = framework.rules_metadata or {}
    sector = framework.industry or metadata.get("sector")
    return is_canonical_education_sector(str(sector) if sector else None)


def sector_dimension_key(tenant_id: uuid.UUID) -> str | None:
    if tenant_uses_education_matrix(tenant_id):
        return SECTOR_DIMENSION_KEY["educacao"]
    return None


def _active_framework_id(tenant_id: uuid.UUID) -> str | None:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    return framework.id if framework else None


def resolve_block_id(
    framework_id: str | None,
    dimension_key: str,
    domain_key: str,
    block_name: str,
) -> uuid.UUID | None:
    """Bloco do framework do tenant, na mesma dimensão e no mesmo domínio, pelo nome exato."""
    if not framework_id or not block_name:
        return None
    row = (
        db.session.query(FrameworkBlock.id)
        .join(FrameworkDimension, FrameworkBlock.dimension_id == FrameworkDimension.id)
        .join(FrameworkDomain, FrameworkBlock.domain_id == FrameworkDomain.id)
        .filter(
            FrameworkBlock.framework_id == framework_id,
            FrameworkDimension.dimension_key == dimension_key,
            FrameworkDomain.domain_key == domain_key,
            FrameworkBlock.name_bloc == block_name,
        )
        .order_by(FrameworkBlock.legacy_id_bloc.asc(), FrameworkBlock.name_bloc.asc())
        .first()
    )
    return row[0] if row else None


def seed_education_matrix(tenant_id: uuid.UUID) -> list[str]:
    """Grava a sugestão da educação. Devolve os nomes de bloco que não foram resolvidos."""
    framework_id = _active_framework_id(tenant_id)
    dimensions = {}
    if framework_id:
        for row in FrameworkDimension.query.filter_by(framework_id=framework_id).all():
            if row.dimension_key:
                dimensions[row.dimension_key] = row

    unresolved: list[str] = []
    stamp = datetime.now(timezone.utc)
    sequence = 0

    def next_stamp() -> datetime:
        nonlocal sequence
        sequence += 1
        return stamp + timedelta(milliseconds=sequence)

    for index, item in enumerate(EDUCATION_OKR_SUGGESTION, start=1):
        key = item["key"]
        dimension = dimensions.get(key)
        name = dimension_display_name(
            dimension.name_dime if dimension else None,
            key,
        )
        driver = OkrDriver(
            tenant_id=tenant_id,
            name=name[:255],
            dimension_key=key,
            origin="framework",
            customized=False,
            sort_order=index,
        )
        db.session.add(driver)
        db.session.flush()

        objective = OkrObjective(
            tenant_id=tenant_id,
            driver_id=driver.id,
            description=item["objective"],
            customized=False,
        )
        db.session.add(objective)
        db.session.flush()

        db.session.add(
            OkrKeyResult(
                tenant_id=tenant_id,
                objective_id=objective.id,
                description=f"Maturidade de {name} na rodada de diagnóstico",
                created_at=next_stamp(),
                kr_type="maturidade",
                measurement_source="diagnostico",
                domain_key=None,
                framework_block_id=None,
                start_value=None,
                target_value=0.0,
                current_value=0.0,
                metric_unit="nota",
                origin="framework",
                customized=False,
            )
        )

        for kr in item["key_results"]:
            block_id = resolve_block_id(
                framework_id, key, kr["domain_key"], kr["block_name"]
            )
            if block_id is None:
                unresolved.append(f"{key}/{kr['domain_key']}/{kr['block_name']}")
            db.session.add(
                OkrKeyResult(
                    tenant_id=tenant_id,
                    objective_id=objective.id,
                    description=kr["description"],
                    created_at=next_stamp(),
                    kr_type=kr["kr_type"],
                    measurement_source=kr["measurement_source"],
                    domain_key=kr["domain_key"],
                    framework_block_id=block_id,
                    start_value=None,
                    target_value=float(kr["target_value"]),
                    current_value=0.0,
                    metric_unit=kr["metric_unit"],
                    metric_key=kr.get("metric_key"),
                    origin="framework",
                    customized=False,
                )
            )

        for kpi in item["kpis"]:
            db.session.add(
                OkrKpi(
                    tenant_id=tenant_id,
                    driver_id=driver.id,
                    name=kpi["name"][:255],
                    target_value=0.0,
                    current_value=0.0,
                    is_financial=False,
                    metric_unit=kpi["metric_unit"],
                )
            )

    if unresolved:
        logger.info(
            "OKR educação do tenant %s: blocos não resolvidos: %s",
            tenant_id,
            ", ".join(unresolved),
        )
    return unresolved


def _canonical_signature() -> list[dict[str, Any]]:
    signature = []
    for item in CANONICAL_OKR_MATRIX:
        signature.append(
            {
                "name": item["name"],
                "objective": item["objective"],
                "key_results": [kr["description"] for kr in item["key_results"]],
                "kpis": [kpi["name"] for kpi in item["kpis"]],
            }
        )
    return signature


def _load_tree(tenant_id: uuid.UUID) -> list[OkrDriver]:
    return (
        OkrDriver.query.filter_by(tenant_id=tenant_id)
        .order_by(OkrDriver.sort_order.asc(), OkrDriver.name.asc())
        .all()
    )


def replace_untouched_canonical_okrs(tenant_id: uuid.UUID | str) -> dict[str, Any]:
    """Troca a matriz corporativa intocada pela sugestão da educação.

    Não mexe se a empresa não for de educação, se algum texto foi alterado,
    se o valor atual saiu de zero, se o gestor criou item, ou se há atividade
    ou sprint ligada a um KR.
    """
    from app.models.td_models import TdAtividade, TdSprint

    resolved = tenant_id if isinstance(tenant_id, uuid.UUID) else uuid.UUID(str(tenant_id))
    if not tenant_uses_education_matrix(resolved):
        return {"replaced": False, "reason": "A empresa não usa o framework de educação."}

    drivers = _load_tree(resolved)
    if not drivers:
        unresolved = seed_education_matrix(resolved)
        db.session.commit()
        return {
            "replaced": True,
            "reason": "Não havia matriz; a sugestão de educação foi criada.",
            "unresolved_blocks": unresolved,
        }

    expected = _canonical_signature()
    if len(drivers) != len(expected):
        return {
            "replaced": False,
            "reason": "A quantidade de direcionadores não é a da matriz corporativa.",
        }

    kr_ids: list[uuid.UUID] = []
    for driver, spec in zip(drivers, expected):
        if driver.customized or driver.name != spec["name"]:
            return {
                "replaced": False,
                "reason": f"O direcionador «{driver.name}» não está no texto canônico.",
            }
        objectives = list(driver.objectives or [])
        if len(objectives) != 1 or objectives[0].customized:
            return {
                "replaced": False,
                "reason": f"O objetivo de «{driver.name}» foi editado ou há mais de um.",
            }
        if objectives[0].description != spec["objective"]:
            return {
                "replaced": False,
                "reason": f"O texto do objetivo de «{driver.name}» não é o canônico.",
            }
        key_results = list(objectives[0].key_results or [])
        if len(key_results) != len(spec["key_results"]):
            return {
                "replaced": False,
                "reason": f"«{driver.name}» tem resultados-chave criados ou removidos pelo gestor.",
            }
        expected_krs = sorted(spec["key_results"])
        actual_krs = sorted(kr.description for kr in key_results)
        if actual_krs != expected_krs or any(
            kr.customized or float(kr.current_value or 0) != 0 for kr in key_results
        ):
            return {
                "replaced": False,
                "reason": "Há resultado-chave editado ou com valor já informado.",
            }
        kr_ids.extend(kr.id for kr in key_results)
        kpis = list(driver.kpis or [])
        if len(kpis) != len(spec["kpis"]):
            return {
                "replaced": False,
                "reason": f"«{driver.name}» tem indicadores criados ou removidos pelo gestor.",
            }
        expected_kpis = sorted(spec["kpis"])
        actual_kpis = sorted(kpi.name for kpi in kpis)
        if actual_kpis != expected_kpis or any(float(kpi.current_value or 0) != 0 for kpi in kpis):
            return {
                "replaced": False,
                "reason": "Há indicador editado ou com valor já informado.",
            }

    activity_count = (
        db.session.query(TdAtividade.id)
        .filter(TdAtividade.key_result_id.in_(kr_ids))
        .count()
    )
    if activity_count:
        return {
            "replaced": False,
            "reason": f"Há {activity_count} atividade(s) ligada(s) aos resultados-chave.",
        }
    sprint_count = (
        db.session.query(TdSprint.id)
        .filter(TdSprint.linked_kr_id.in_(kr_ids))
        .count()
    )
    if sprint_count:
        return {
            "replaced": False,
            "reason": f"Há {sprint_count} desafio(s) ligado(s) aos resultados-chave.",
        }

    for driver in drivers:
        for kpi in list(driver.kpis or []):
            db.session.delete(kpi)
        for objective in list(driver.objectives or []):
            for kr in list(objective.key_results or []):
                db.session.delete(kr)
            db.session.delete(objective)
        db.session.delete(driver)
    db.session.flush()

    unresolved = seed_education_matrix(resolved)
    db.session.commit()
    return {
        "replaced": True,
        "reason": "Matriz corporativa intocada trocada pela sugestão de educação.",
        "unresolved_blocks": unresolved,
    }
