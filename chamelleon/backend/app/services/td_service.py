"""Regras de negócio do módulo Transformação Digital (TD)."""

from __future__ import annotations

import uuid
from typing import Any

from flask import g

from app.core.td_constants import TD_GENESE_MAX_SPRINTS
from app.database.models import db
from app.models.td_models import (
    TD_ATIVIDADE_STATUSES,
    TD_KANBAN_BOARD_STAGES,
    TD_KANBAN_STAGES,
    TD_ORIGIN_TYPES,
    TdAtividade,
    TdAtividadeStatus,
    TdKanbanStage,
    TdOriginType,
    TdPlan,
    TdSprint,
)


class TdService:
    def get_active_plan(self, *, include_sprints: bool = True) -> dict[str, Any] | None:
        plan = self._active_plan()
        if not plan:
            return None
        return plan.to_dict(include_sprints=include_sprints)

    def create_or_update_plan(self, payload: dict[str, Any]) -> TdPlan:
        tenant_id = self._tenant_id()
        survey_snapshot = payload.get("survey_snapshot")
        if survey_snapshot is not None and not isinstance(survey_snapshot, dict):
            raise ValueError("survey_snapshot deve ser um objeto JSON.")

        plan = self._active_plan()
        if plan:
            if survey_snapshot is not None:
                plan.survey_snapshot = survey_snapshot
            if "is_active" in payload:
                plan.is_active = bool(payload.get("is_active"))
        else:
            plan = TdPlan(
                tenant_id=tenant_id,
                survey_snapshot=survey_snapshot or {},
                is_active=True,
            )
            db.session.add(plan)

        # Opcional: substituir sprints do plano em uma única operação (pré-IA)
        if "sprints" in payload:
            if not isinstance(payload["sprints"], list):
                raise ValueError("sprints deve ser uma lista.")
            for existing in list(plan.sprints):
                db.session.delete(existing)
            db.session.flush()
            for item in payload["sprints"]:
                self._build_sprint(plan=plan, tenant_id=tenant_id, payload=item or {})

        db.session.commit()
        db.session.refresh(plan)
        return plan

    def list_sprints(
        self,
        *,
        kanban_stage: str | None = None,
        plan_id: str | None = None,
        board_only: bool = False,
    ) -> list[dict[str, Any]]:
        tenant_id = self._tenant_id()
        query = TdSprint.query.filter_by(tenant_id=tenant_id)

        if plan_id:
            query = query.filter_by(plan_id=self._as_uuid(plan_id, "plan_id"))
        else:
            active = self._active_plan()
            if active:
                query = query.filter_by(plan_id=active.id)

        if board_only:
            query = query.filter(TdSprint.kanban_stage.in_(TD_KANBAN_BOARD_STAGES))
        elif kanban_stage:
            self._validate_stage(kanban_stage)
            query = query.filter_by(kanban_stage=kanban_stage)

        sprints = query.order_by(
            TdSprint.paneldx_domain.asc(),
            TdSprint.updated_at.desc(),
        ).all()
        from app.services.manager_language import present_sprint
        from app.services.sector_glossary import glossary_for_tenant

        glossary = glossary_for_tenant(tenant_id)
        return [present_sprint(sprint.to_dict(), glossary) for sprint in sprints]

    def list_kanban(self) -> dict[str, list[dict[str, Any]]]:
        board: dict[str, list[dict[str, Any]]] = {
            stage: [] for stage in TD_KANBAN_BOARD_STAGES
        }
        for sprint in self.list_sprints(board_only=True):
            stage = sprint["kanban_stage"]
            if stage not in board:
                board[stage] = []
            board[stage].append(sprint)
        return board

    def create_sprint(self, payload: dict[str, Any]) -> TdSprint:
        tenant_id = self._tenant_id()
        plan = self._resolve_plan_for_write(payload.get("plan_id"))
        sprint = self._build_sprint(plan=plan, tenant_id=tenant_id, payload=payload)
        db.session.add(sprint)
        db.session.commit()
        db.session.refresh(sprint)
        return sprint

    def update_sprint(self, sprint_id: str, payload: dict[str, Any]) -> TdSprint:
        sprint = self._get_sprint_or_404(sprint_id)

        if "title" in payload:
            title = str(payload.get("title") or "").strip()
            if not title:
                raise ValueError("title não pode ser vazio.")
            sprint.title = title

        if "description" in payload:
            sprint.description = self._optional_text(payload.get("description"))

        if "paneldx_domain" in payload:
            domain = str(payload.get("paneldx_domain") or "").strip()
            if not domain:
                raise ValueError("paneldx_domain não pode ser vazio.")
            sprint.paneldx_domain = domain

        if "origin_type" in payload:
            origin = str(payload.get("origin_type") or "").strip()
            self._validate_origin(origin)
            sprint.origin_type = origin

        if "kanban_stage" in payload:
            stage = str(payload.get("kanban_stage") or "").strip()
            self._validate_stage(stage)
            if (
                stage in TD_KANBAN_BOARD_STAGES
                and sprint.kanban_stage == TdKanbanStage.BACKLOG.value
                and stage != TdKanbanStage.BACKLOG.value
            ):
                if self._count_board_sprints(exclude_sprint_id=sprint.id) >= TD_GENESE_MAX_SPRINTS:
                    raise ValueError(
                        f"O Kanban já possui {TD_GENESE_MAX_SPRINTS} sprints ativas. "
                        "Conclua ou devolva uma sprint antes de promover outra."
                    )
            if (
                stage == TdKanbanStage.EXECUCAO.value
                and sprint.kanban_stage != TdKanbanStage.EXECUCAO.value
            ):
                from app.services.capacity_service import CapacityService

                CapacityService().assert_squad_ready_for_execution(sprint)
            sprint.kanban_stage = stage
            goals = dict(sprint.goals_payload or {})
            goals["stat_sprn"] = self._panel_status_for_stage(stage)
            sprint.goals_payload = goals

        if "goals_payload" in payload:
            goals = payload.get("goals_payload")
            if goals is not None and not isinstance(goals, dict):
                raise ValueError("goals_payload deve ser um objeto JSON.")
            previous = dict(sprint.goals_payload or {})
            merged = dict(previous)
            merged.update(goals or {})
            self._validate_activities_okr_and_assignee(sprint, merged)
            sprint.goals_payload = merged
            affected_krs = self._collect_activity_kr_ids(previous) | self._collect_activity_kr_ids(
                merged
            )
            if affected_krs:
                self._sync_kr_progress_from_activities(sprint.tenant_id, affected_krs)

        if "framework_block_id" in payload:
            sprint.framework_block_id = self._require_framework_block(
                sprint.tenant_id, payload.get("framework_block_id")
            )

        if "exec_notes" in payload:
            merged = dict(sprint.goals_payload or {})
            merged["exec_notes"] = self._optional_text(payload.get("exec_notes"))
            sprint.goals_payload = merged

        goals = dict(sprint.goals_payload or {})
        goals["gestor_editou"] = True
        sprint.goals_payload = goals

        db.session.commit()
        db.session.refresh(sprint)
        return sprint

    def promote_sprint_to_planning(self, sprint_id: str) -> TdSprint:
        """Backlog do Plano Geral → coluna Planejadas no Kanban (PanelDX)."""
        sprint = self._get_sprint_or_404(sprint_id)
        if sprint.kanban_stage != TdKanbanStage.BACKLOG.value:
            raise ValueError("Somente sprints em Backlog podem ser promovidas ao planejamento.")
        if self._count_board_sprints() >= TD_GENESE_MAX_SPRINTS:
            raise ValueError(
                f"Limite de {TD_GENESE_MAX_SPRINTS} sprints no Kanban atingido. "
                "Conclua ou reorganize o quadro antes de promover outra sprint."
            )
        return self.update_sprint(
            sprint_id,
            {"kanban_stage": TdKanbanStage.PLANEJADA.value},
        )

    def _count_board_sprints(self, *, exclude_sprint_id: uuid.UUID | None = None) -> int:
        tenant_id = self._tenant_id()
        query = TdSprint.query.filter(
            TdSprint.tenant_id == tenant_id,
            TdSprint.kanban_stage.in_(TD_KANBAN_BOARD_STAGES),
        )
        if exclude_sprint_id:
            query = query.filter(TdSprint.id != exclude_sprint_id)
        return query.count()

    @staticmethod
    def _panel_status_for_stage(stage: str) -> str:
        mapping = {
            TdKanbanStage.BACKLOG.value: "planejada_backlog",
            TdKanbanStage.KAIZEN_ENTRADA.value: "em_analise",
            TdKanbanStage.PLANEJADA.value: "planejada_backlog",
            TdKanbanStage.EXECUCAO.value: "em_andamento",
            TdKanbanStage.CONCLUIDA.value: "concluida",
        }
        return mapping.get(stage, "planejada_backlog")

    def get_readiness_status(self) -> dict[str, Any]:
        from app.services.client_journey_service import build_td_readiness_status

        return build_td_readiness_status(self._tenant_id())

    def _build_sprint(
        self,
        *,
        plan: TdPlan,
        tenant_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> TdSprint:
        title = str(payload.get("title") or "").strip()
        if not title:
            raise ValueError("Campo obrigatório: title.")

        domain = str(payload.get("paneldx_domain") or "").strip()
        if not domain:
            raise ValueError("Campo obrigatório: paneldx_domain.")

        origin = str(payload.get("origin_type") or TdOriginType.BASELINE.value).strip()
        self._validate_origin(origin)

        stage = str(payload.get("kanban_stage") or TdKanbanStage.BACKLOG.value).strip()
        self._validate_stage(stage)

        goals = payload.get("goals_payload")
        if goals is not None and not isinstance(goals, dict):
            raise ValueError("goals_payload deve ser um objeto JSON.")

        block_id = self._require_framework_block(tenant_id, payload.get("framework_block_id"))
        linked_kr = payload.get("linked_kr_id")
        linked_kr_id = (
            self._as_uuid(linked_kr, "linked_kr_id") if linked_kr else None
        )

        return TdSprint(
            tenant_id=tenant_id,
            plan_id=plan.id,
            title=title,
            description=self._optional_text(payload.get("description")),
            paneldx_domain=domain,
            origin_type=origin,
            kanban_stage=stage,
            goals_payload=goals or {},
            framework_block_id=block_id,
            linked_kr_id=linked_kr_id,
        )

    def _active_plan(self) -> TdPlan | None:
        tenant_id = self._tenant_id()
        return (
            TdPlan.query.filter_by(tenant_id=tenant_id, is_active=True)
            .order_by(TdPlan.created_at.desc())
            .first()
        )

    def _resolve_plan_for_write(self, plan_id: Any) -> TdPlan:
        tenant_id = self._tenant_id()
        if plan_id:
            plan = db.session.get(TdPlan, self._as_uuid(plan_id, "plan_id"))
            if not plan or plan.tenant_id != tenant_id:
                raise ValueError("plan_id inválido ou de outro tenant.")
            return plan

        plan = self._active_plan()
        if plan:
            return plan

        plan = TdPlan(tenant_id=tenant_id, survey_snapshot={}, is_active=True)
        db.session.add(plan)
        db.session.flush()
        return plan

    def _get_sprint_or_404(self, sprint_id: str) -> TdSprint:
        sprint = db.session.get(TdSprint, self._as_uuid(sprint_id, "sprint_id"))
        if not sprint or sprint.tenant_id != self._tenant_id():
            raise ValueError("Sprint não encontrada.")
        return sprint

    def _tenant_id(self) -> uuid.UUID:
        tenant_id = getattr(g, "tenant_id", None)
        if not tenant_id:
            raise PermissionError("Contexto de tenant ausente.")
        if isinstance(tenant_id, uuid.UUID):
            return tenant_id
        return uuid.UUID(str(tenant_id))

    @staticmethod
    def _as_uuid(value: Any, field: str) -> uuid.UUID:
        try:
            return uuid.UUID(str(value))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{field} inválido.") from exc

    @staticmethod
    def _optional_text(value: Any) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @staticmethod
    def _validate_stage(stage: str) -> None:
        if stage not in TD_KANBAN_STAGES:
            raise ValueError(
                f"kanban_stage inválido. Use um de: {', '.join(TD_KANBAN_STAGES)}"
            )

    @staticmethod
    def _validate_origin(origin: str) -> None:
        if origin not in TD_ORIGIN_TYPES:
            raise ValueError(
                f"origin_type inválido. Use um de: {', '.join(TD_ORIGIN_TYPES)}"
            )

    @staticmethod
    def _activity_is_done(activity: dict[str, Any]) -> bool:
        status = str(activity.get("status") or "").strip().lower()
        return bool(activity.get("done")) or status in {"concluida", "done", "completed"}

    @staticmethod
    def _collect_activity_kr_ids(goals: dict[str, Any]) -> set[str]:
        ids: set[str] = set()
        raw = goals.get("atividades_execucao")
        if not isinstance(raw, list):
            return ids
        for item in raw:
            if not isinstance(item, dict):
                continue
            kr_id = item.get("linked_kr_id")
            if kr_id:
                ids.add(str(kr_id))
        return ids

    def _squad_assignee_ids(self, sprint: TdSprint) -> set[str]:
        from app.models.capacity_models import SprintSquad

        squad = SprintSquad.query.filter_by(
            sprint_id=sprint.id,
            tenant_id=sprint.tenant_id,
        ).first()
        if not squad:
            return set()
        return {str(pid) for pid in squad.all_professional_ids() if pid}

    def _validate_activities_okr_and_assignee(
        self,
        sprint: TdSprint,
        goals: dict[str, Any],
    ) -> None:
        """Toda atividade tática exige KR (OKR) + responsável da squad."""
        from app.models.capacity_models import Professional
        from app.models.okr_models import OkrKeyResult

        raw = goals.get("atividades_execucao")
        if raw is None:
            return
        if not isinstance(raw, list):
            raise ValueError("atividades_execucao deve ser uma lista.")

        squad_ids = self._squad_assignee_ids(sprint)
        for index, item in enumerate(raw, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"Atividade #{index}: formato inválido.")
            text = str(item.get("text") or item.get("nome") or "").strip()
            if not text:
                raise ValueError(f"Atividade #{index}: informe o nome.")

            kr_raw = item.get("linked_kr_id")
            if not kr_raw:
                raise ValueError(
                    f"Atividade '{text}': vincule obrigatoriamente a um Key Result (OKR)."
                )
            try:
                kr_uuid = uuid.UUID(str(kr_raw))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Atividade '{text}': linked_kr_id inválido.") from exc

            kr = (
                db.session.query(OkrKeyResult)
                .filter(
                    OkrKeyResult.id == kr_uuid,
                    OkrKeyResult.tenant_id == sprint.tenant_id,
                )
                .first()
            )
            if not kr:
                raise ValueError(f"Atividade '{text}': Key Result não encontrado neste tenant.")

            assignee_raw = item.get("assignee_id")
            if not assignee_raw:
                raise ValueError(
                    f"Atividade '{text}': atribua obrigatoriamente a um membro da equipe."
                )
            try:
                assignee_uuid = uuid.UUID(str(assignee_raw))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Atividade '{text}': assignee_id inválido.") from exc

            professional = (
                db.session.query(Professional)
                .filter(
                    Professional.id == assignee_uuid,
                    Professional.tenant_id == sprint.tenant_id,
                    Professional.is_active.is_(True),
                )
                .first()
            )
            if not professional:
                raise ValueError(
                    f"Atividade '{text}': responsável inválido ou inativo no pool."
                )
            if not squad_ids:
                raise ValueError(
                    f"Atividade '{text}': forme a Squad desta sprint (PO + SM) no planejamento "
                    "antes de atribuir responsáveis. A Squad é exclusiva desta sprint e pode "
                    "ser ajustada durante a execução."
                )
            if str(assignee_uuid) not in squad_ids:
                raise ValueError(
                    f"Atividade '{text}': o responsável deve pertencer à Squad desta sprint."
                )

            # Normaliza campos canônicos no payload.
            item["linked_kr_id"] = str(kr_uuid)
            item["assignee_id"] = str(assignee_uuid)
            item["text"] = text
            if self._activity_is_done(item):
                item["status"] = "concluida"
                item["done"] = True

    def _sync_kr_progress_from_activities(
        self,
        tenant_id: uuid.UUID,
        kr_ids: set[str],
    ) -> None:
        """Recalcula current_value do KR pela conclusão das atividades vinculadas."""
        from app.models.okr_models import OkrKeyResult

        if not kr_ids:
            return

        sprints = (
            TdSprint.query.filter(TdSprint.tenant_id == tenant_id)
            .order_by(TdSprint.created_at.asc())
            .all()
        )

        buckets: dict[str, list[dict[str, Any]]] = {kid: [] for kid in kr_ids}
        for sprint in sprints:
            goals = sprint.goals_payload or {}
            raw = goals.get("atividades_execucao")
            if not isinstance(raw, list):
                continue
            for item in raw:
                if not isinstance(item, dict):
                    continue
                kid = str(item.get("linked_kr_id") or "")
                if kid in buckets:
                    buckets[kid].append(item)

        for kid, items in buckets.items():
            try:
                kr_uuid = uuid.UUID(kid)
            except ValueError:
                continue
            kr = (
                db.session.query(OkrKeyResult)
                .filter(
                    OkrKeyResult.id == kr_uuid,
                    OkrKeyResult.tenant_id == tenant_id,
                )
                .first()
            )
            if not kr:
                continue
            if not items and not self._relational_activities_for_kr(tenant_id, kr_uuid):
                continue

            relational = self._relational_activities_for_kr(tenant_id, kr_uuid)
            if relational:
                done = sum(
                    1
                    for atividade in relational
                    if atividade.status == TdAtividadeStatus.CONCLUIDA.value
                )
                ratio = min(1.0, max(0.0, done / len(relational)))
                kr.current_value = round(float(kr.target_value or 0.0) * ratio, 2)
                continue

            if not items:
                continue

            total_weight = 0.0
            done_weight = 0.0
            for item in items:
                weight = float(item.get("contribution_value") or 1.0)
                if weight <= 0:
                    weight = 1.0
                total_weight += weight
                if self._activity_is_done(item):
                    done_weight += weight

            if total_weight <= 0:
                kr.current_value = 0.0
            else:
                ratio = min(1.0, max(0.0, done_weight / total_weight))
                kr.current_value = round(float(kr.target_value or 0.0) * ratio, 2)

            # Mantém vínculo sprint↔KR no nível da sprint (último KR tocado).
            # Não sobrescreve se já houver outro — opcional via caller.

    def list_blocos(self) -> list[dict[str, Any]]:
        from app.core.tenant_framework_resolver import resolve_framework_for_tenant
        from app.services.framework_taxonomy_service import (
            ensure_framework_taxonomy,
            get_framework_taxonomy,
        )

        framework = resolve_framework_for_tenant(self._tenant_id())
        if not framework:
            return []
        ensure_framework_taxonomy(framework.id)
        taxonomy = get_framework_taxonomy(framework.id)
        return list(taxonomy.get("blocks") or [])

    def list_atividades(self, sprint_id: str) -> list[dict[str, Any]]:
        sprint = self._get_sprint_or_404(sprint_id)
        rows = (
            TdAtividade.query.filter_by(sprint_id=sprint.id, tenant_id=sprint.tenant_id)
            .order_by(TdAtividade.created_at.asc())
            .all()
        )
        return [row.to_dict() for row in rows]

    def list_atividades_do_kr(self, kr_id: str) -> list[dict[str, Any]]:
        tenant_id = self._tenant_id()
        kr_uuid = self._as_uuid(kr_id, "key_result_id")
        self._get_key_result(tenant_id, kr_uuid)
        rows = (
            TdAtividade.query.filter_by(tenant_id=tenant_id, key_result_id=kr_uuid)
            .order_by(TdAtividade.created_at.asc())
            .all()
        )
        return [row.to_dict() for row in rows]

    def create_atividade(self, sprint_id: str, payload: dict[str, Any]) -> TdAtividade:
        sprint = self._get_sprint_or_404(sprint_id)
        if not sprint.framework_block_id:
            raise ValueError(
                "Complete o cadastro do sprint: vincule o bloco da taxonomia "
                "antes de criar atividades."
            )
        title = str(payload.get("title") or "").strip()
        if not title:
            raise ValueError("title é obrigatório.")
        kr_raw = payload.get("key_result_id")
        if not kr_raw:
            raise ValueError("key_result_id é obrigatório.")
        kr_uuid = self._as_uuid(kr_raw, "key_result_id")
        self._get_key_result(sprint.tenant_id, kr_uuid)
        status = self._atividade_status(payload.get("status"))
        atividade = TdAtividade(
            tenant_id=sprint.tenant_id,
            sprint_id=sprint.id,
            key_result_id=kr_uuid,
            title=title,
            description=self._optional_text(payload.get("description")),
            status=status,
        )
        db.session.add(atividade)
        db.session.flush()
        self._sync_kr_progress_from_activities(sprint.tenant_id, {str(kr_uuid)})
        db.session.commit()
        db.session.refresh(atividade)
        return atividade

    def update_atividade(self, atividade_id: str, payload: dict[str, Any]) -> TdAtividade:
        atividade = db.session.get(TdAtividade, self._as_uuid(atividade_id, "atividade_id"))
        if not atividade or atividade.tenant_id != self._tenant_id():
            raise ValueError("Atividade não encontrada.")
        affected = {str(atividade.key_result_id)}
        if "title" in payload:
            title = str(payload.get("title") or "").strip()
            if not title:
                raise ValueError("title não pode ser vazio.")
            atividade.title = title
        if "description" in payload:
            atividade.description = self._optional_text(payload.get("description"))
        if "status" in payload:
            atividade.status = self._atividade_status(payload.get("status"))
        if "key_result_id" in payload:
            kr_raw = payload.get("key_result_id")
            if not kr_raw:
                raise ValueError("key_result_id é obrigatório.")
            kr_uuid = self._as_uuid(kr_raw, "key_result_id")
            self._get_key_result(atividade.tenant_id, kr_uuid)
            atividade.key_result_id = kr_uuid
            affected.add(str(kr_uuid))
        self._sync_kr_progress_from_activities(atividade.tenant_id, affected)
        db.session.commit()
        db.session.refresh(atividade)
        return atividade

    def _relational_activities_for_kr(
        self, tenant_id: uuid.UUID, kr_id: uuid.UUID
    ) -> list[TdAtividade]:
        return (
            TdAtividade.query.filter_by(tenant_id=tenant_id, key_result_id=kr_id)
            .order_by(TdAtividade.created_at.asc())
            .all()
        )

    def _require_framework_block(self, tenant_id: uuid.UUID, raw: Any) -> uuid.UUID:
        if raw is None or str(raw).strip() == "":
            raise ValueError(
                "Informe o bloco da taxonomia (framework_block_id). "
                "Todo sprint novo pertence a exatamente um bloco."
            )
        block_id = self._as_uuid(raw, "framework_block_id")
        from app.database.models import FrameworkBlock

        block = db.session.get(FrameworkBlock, block_id)
        if not block:
            raise ValueError("Bloco da taxonomia não encontrado.")
        from app.core.tenant_framework_resolver import resolve_framework_for_tenant

        framework = resolve_framework_for_tenant(tenant_id)
        if framework and block.framework_id != framework.id:
            raise ValueError("O bloco não pertence ao framework ativo deste tenant.")
        return block_id

    def _get_key_result(self, tenant_id: uuid.UUID, kr_id: uuid.UUID):
        from app.models.okr_models import OkrKeyResult

        kr = (
            db.session.query(OkrKeyResult)
            .filter(OkrKeyResult.id == kr_id, OkrKeyResult.tenant_id == tenant_id)
            .first()
        )
        if not kr:
            raise ValueError("Key Result não encontrado neste tenant.")
        return kr

    @staticmethod
    def _atividade_status(raw: Any) -> str:
        status = str(raw or TdAtividadeStatus.BACKLOG.value).strip()
        if status not in TD_ATIVIDADE_STATUSES:
            raise ValueError(
                "status inválido. Use um de: " + ", ".join(TD_ATIVIDADE_STATUSES)
            )
        return status
