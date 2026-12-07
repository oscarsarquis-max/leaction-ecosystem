"""Prompt 17 — bloco obrigatório na criação, atividade exige KR, fallback do sprint legado."""
from __future__ import annotations

import sys
import types
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _nome in ("ddgs", "duckduckgo_search"):
    if _nome not in sys.modules:
        _mod = types.ModuleType(_nome)
        _mod.DDGS = object
        sys.modules[_nome] = _mod

from app.models.td_models import TdAtividade, TdSprint
from app.services.td_service import TdService


def test_sprint_novo_sem_bloco_e_bloqueado() -> None:
    plan = type("Plano", (), {"id": uuid.uuid4()})()
    try:
        TdService()._build_sprint(
            plan=plan,
            tenant_id=uuid.uuid4(),
            payload={"title": "Sprint nova", "paneldx_domain": "Pessoas"},
        )
    except ValueError as exc:
        assert "bloco" in str(exc).lower(), exc
        return
    raise AssertionError("sprint sem bloco foi aceito")


def test_sprint_legado_cai_no_linked_kr() -> None:
    kr_id = uuid.uuid4()
    sprint = TdSprint(
        tenant_id=uuid.uuid4(),
        plan_id=uuid.uuid4(),
        title="Sprint antiga",
        paneldx_domain="Pessoas",
        linked_kr_id=kr_id,
    )
    sprint.atividades = []
    assert sprint.resolved_kr_ids() == [str(kr_id)]


def test_atividades_do_sprint_reportam_cada_kr() -> None:
    tenant_id = uuid.uuid4()
    sprint_id = uuid.uuid4()
    kr_a = uuid.uuid4()
    kr_b = uuid.uuid4()
    sprint = TdSprint(
        id=sprint_id,
        tenant_id=tenant_id,
        plan_id=uuid.uuid4(),
        title="Sprint com duas iniciativas",
        paneldx_domain="Pessoas",
        linked_kr_id=kr_a,
        framework_block_id=uuid.uuid4(),
    )
    sprint.atividades = [
        TdAtividade(
            tenant_id=tenant_id,
            sprint_id=sprint_id,
            key_result_id=kr_a,
            title="Primeira",
            status="Backlog",
        ),
        TdAtividade(
            tenant_id=tenant_id,
            sprint_id=sprint_id,
            key_result_id=kr_b,
            title="Segunda",
            status="Em_Andamento",
        ),
    ]
    assert sprint.resolved_kr_ids() == [str(kr_a), str(kr_b)]


def test_atividade_sem_bloco_e_sem_kr() -> None:
    sprint = TdSprint(
        id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        plan_id=uuid.uuid4(),
        title="Sem bloco",
        paneldx_domain="Pessoas",
    )
    service = TdService()
    service._get_sprint_or_404 = lambda _sprint_id: sprint  # type: ignore[method-assign]
    try:
        service.create_atividade(str(sprint.id), {"title": "Fazer", "key_result_id": str(uuid.uuid4())})
    except ValueError as exc:
        assert "bloco" in str(exc).lower(), exc
    else:
        raise AssertionError("atividade em sprint sem bloco foi aceita")

    sprint.framework_block_id = uuid.uuid4()
    try:
        service.create_atividade(str(sprint.id), {"title": "Fazer"})
    except ValueError as exc:
        assert "key_result_id" in str(exc), exc
    else:
        raise AssertionError("atividade sem KR foi aceita")


def main() -> None:
    test_sprint_novo_sem_bloco_e_bloqueado()
    test_sprint_legado_cai_no_linked_kr()
    test_atividades_do_sprint_reportam_cada_kr()
    test_atividade_sem_bloco_e_sem_kr()
    print("chamelleon 17: ok")


if __name__ == "__main__":
    main()
