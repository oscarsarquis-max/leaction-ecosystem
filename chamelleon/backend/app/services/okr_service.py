"""Serviço de Planejamento Estratégico (OKR)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func
from flask import g

from app.database.models import db
from app.models.okr_models import OkrCheckin, OkrDriver, OkrKeyResult, OkrKpi, OkrObjective
from app.services.okr_canonical import CANONICAL_OKR_MATRIX
from app.services.okr_framework_matrix import seed_education_matrix, tenant_uses_education_matrix

KR_TYPES = frozenset({"maturidade", "entrega", "evidencia", "pulso", "manual"})
MEASUREMENT_SOURCES = frozenset(
    {"diagnostico", "roadmap", "inove4us", "kaizen", "pulso", "manual"}
)
DOMAIN_KEYS = frozenset({"ds", "bm", "ic", "dc", "cc", "dg", "dp", "cap", "dm"})


def _parse_period_day(value: Any):
    from datetime import date

    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


class OkrConflict(Exception):
    """Exclusão bloqueada porque ainda há atividades ligadas."""

    def __init__(self, message: str, activities: int = 0):
        super().__init__(message)
        self.activities = activities


def ensure_canonical_okrs_for_tenant(
    tenant_id: uuid.UUID | str,
    *,
    commit: bool = True,
) -> bool:
    """Injeta a matriz PanelDX no tenant se ainda não houver direcionadores."""
    return OkrService().ensure_canonical_seed(tenant_id=tenant_id, commit=commit)


def ensure_canonical_okrs_for_all_tenants() -> int:
    """Backfill: aplica matriz canônica em todos os tenants sem OKRs.

    Returns:
        Quantidade de tenants que receberam o seed nesta execução.
    """
    from app.database.models import Tenant

    seeded_count = 0
    for tenant in Tenant.query.order_by(Tenant.created_at.asc()).all():
        if OkrService().ensure_canonical_seed(tenant_id=tenant.id, commit=False):
            seeded_count += 1
    if seeded_count:
        db.session.commit()
    return seeded_count


class OkrService:
    def _tenant_id(self) -> uuid.UUID:
        tenant_id = getattr(g, "tenant_id", None)
        if not tenant_id:
            raise PermissionError("Contexto de tenant ausente.")
        if isinstance(tenant_id, uuid.UUID):
            return tenant_id
        return uuid.UUID(str(tenant_id))

    def _resolve_tenant_id(self, tenant_id: uuid.UUID | str | None = None) -> uuid.UUID:
        if tenant_id is None:
            return self._tenant_id()
        if isinstance(tenant_id, uuid.UUID):
            return tenant_id
        return uuid.UUID(str(tenant_id))

    def ensure_canonical_seed(
        self,
        tenant_id: uuid.UUID | str | None = None,
        *,
        commit: bool = True,
    ) -> bool:
        """Injeta a matriz PanelDX se o tenant ainda não possui direcionadores.

        Padrão de onboarding: todo cliente/indústria novo nasce com os 5
        direcionadores canônicos (objetivos, KRs e KPIs sugeridos). O gestor
        pode alterar/criar itens depois; este seed só corre quando o tenant
        ainda não tem nenhum direcionador.

        Returns:
            True se o seed foi aplicado nesta chamada.
        """
        resolved_tenant_id = self._resolve_tenant_id(tenant_id)
        existing = (
            db.session.query(OkrDriver.id)
            .filter(OkrDriver.tenant_id == resolved_tenant_id)
            .limit(1)
            .first()
        )
        if existing:
            return False

        if tenant_uses_education_matrix(resolved_tenant_id):
            seed_education_matrix(resolved_tenant_id)
            if commit:
                db.session.commit()
            else:
                db.session.flush()
            return True

        for item in CANONICAL_OKR_MATRIX:
            driver = OkrDriver(
                tenant_id=resolved_tenant_id,
                name=item["name"],
                sort_order=int(item["sort_order"]),
            )
            db.session.add(driver)
            db.session.flush()

            objective = OkrObjective(
                tenant_id=resolved_tenant_id,
                driver_id=driver.id,
                description=item["objective"],
            )
            db.session.add(objective)
            db.session.flush()

            for kr in item["key_results"]:
                db.session.add(
                    OkrKeyResult(
                        tenant_id=resolved_tenant_id,
                        objective_id=objective.id,
                        description=kr["description"],
                        target_value=float(kr["target_value"]),
                        current_value=0.0,
                        metric_unit=kr.get("metric_unit") or "%",
                    )
                )

            for kpi in item["kpis"]:
                db.session.add(
                    OkrKpi(
                        tenant_id=resolved_tenant_id,
                        driver_id=driver.id,
                        name=kpi["name"],
                        target_value=0.0,
                        current_value=0.0,
                        is_financial=bool(kpi.get("is_financial")),
                        metric_unit=kpi.get("metric_unit"),
                    )
                )

        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return True

    def list_dashboard(self) -> dict[str, Any]:
        """Garante a sugestão, sincroniza a maturidade e devolve o painel enriquecido."""
        from app.services.okr_dashboard import build_okr_dashboard
        from app.services.okr_maturity import sync_maturity_krs

        seeded = self.ensure_canonical_seed()
        tenant_id = self._tenant_id()
        sync_maturity_krs(tenant_id)
        return build_okr_dashboard(tenant_id, seeded=seeded)

    def update_period(self, payload: dict[str, Any]) -> dict[str, Any]:
        from datetime import date

        from app.database.models import Tenant
        from app.services.okr_period import period_snapshot, save_okr_period

        start = _parse_period_day(payload.get("start"))
        end = _parse_period_day(payload.get("end"))
        if start is None or end is None:
            raise ValueError("Informe o início e o fim do período.")
        if end < start:
            raise ValueError("O fim do período precisa ser depois do início.")
        tenant = db.session.get(Tenant, self._tenant_id())
        if tenant is None:
            raise ValueError("Empresa não encontrada.")
        save_okr_period(tenant, start, end)
        db.session.commit()
        return period_snapshot(tenant, date.today())

    def framework_catalog(self) -> dict[str, Any]:
        from app.services.okr_dashboard import framework_catalog

        return framework_catalog(self._tenant_id())

    def update_key_result(self, kr_id: str, payload: dict[str, Any]) -> OkrKeyResult:
        tenant_id = self._tenant_id()
        kr = self._get_key_result(kr_id)
        touched = False

        if "description" in payload and payload.get("description"):
            kr.description = str(payload["description"]).strip()
            touched = True
        if "kr_type" in payload and payload.get("kr_type"):
            kr_type = str(payload["kr_type"]).strip().lower()
            if kr_type not in KR_TYPES:
                raise ValueError("Tipo de resultado-chave inválido.")
            kr.kr_type = kr_type
            touched = True
        if "measurement_source" in payload:
            source = payload.get("measurement_source")
            source = str(source).strip().lower() if source else None
            if source and source not in MEASUREMENT_SOURCES:
                raise ValueError("Fonte de medição inválida.")
            kr.measurement_source = source
            touched = True
        if "domain_key" in payload:
            domain_key = payload.get("domain_key")
            domain_key = str(domain_key).strip().lower() if domain_key else None
            if domain_key and domain_key not in DOMAIN_KEYS:
                raise ValueError("Domínio inválido.")
            kr.domain_key = domain_key
            touched = True
        if "framework_block_id" in payload:
            kr.framework_block_id = self._validated_block_id(
                tenant_id,
                payload.get("framework_block_id"),
                kr.objective.driver.dimension_key,
                kr.domain_key,
            )
            touched = True
        elif kr.framework_block_id and kr.domain_key:
            self._validated_block_id(
                tenant_id,
                kr.framework_block_id,
                kr.objective.driver.dimension_key,
                kr.domain_key,
            )
        if "start_value" in payload:
            raw = payload.get("start_value")
            kr.start_value = float(raw) if raw is not None and raw != "" else None
            touched = True
        if "target_value" in payload and payload["target_value"] is not None:
            new_target = float(payload["target_value"])
            if abs(float(kr.target_value or 0) - new_target) >= 0.001:
                kr.target_customized = True
            kr.target_value = new_target
            touched = True
        if "metric_unit" in payload and payload.get("metric_unit"):
            kr.metric_unit = str(payload["metric_unit"]).strip()[:64]
            touched = True
        if "owner_name" in payload:
            owner = str(payload.get("owner_name") or "").strip()
            kr.owner_name = owner[:255] or None
            touched = True
        if "metric_key" in payload:
            raw = payload.get("metric_key")
            kr.metric_key = str(raw).strip()[:64] if raw else None
            if kr.metric_key is None and kr.measurement_source in {"inove4us", "kaizen"}:
                kr.measurement_source = "manual"
            touched = True
        if "current_value" in payload and payload["current_value"] is not None:
            new_value = float(payload["current_value"])
            if abs(float(kr.current_value or 0) - new_value) >= 0.001:
                from app.services.okr_maturity import record_checkin

                record_checkin(
                    tenant_id,
                    "kr",
                    kr.id,
                    new_value,
                    kr.measurement_source or "manual",
                )
                kr.current_value = new_value
            touched = True

        if touched:
            kr.customized = True
        db.session.commit()
        db.session.refresh(kr)
        return kr

    def update_kpi(self, kpi_id: str, payload: dict[str, Any]) -> OkrKpi:
        tenant_id = self._tenant_id()
        kpi = (
            db.session.query(OkrKpi)
            .filter(
                OkrKpi.id == uuid.UUID(str(kpi_id)),
                OkrKpi.tenant_id == tenant_id,
            )
            .first()
        )
        if not kpi:
            raise ValueError("KPI não encontrado.")

        if "current_value" in payload and payload["current_value"] is not None:
            new_value = float(payload["current_value"])
            if abs(float(kpi.current_value or 0) - new_value) >= 0.001:
                from app.services.okr_maturity import record_checkin

                record_checkin(tenant_id, "kpi", kpi.id, new_value, "manual")
                kpi.current_value = new_value
        if "target_value" in payload and payload["target_value"] is not None:
            kpi.target_value = float(payload["target_value"])
        if payload.get("name"):
            kpi.name = str(payload["name"]).strip()[:255]
        if "is_financial" in payload and payload["is_financial"] is not None:
            kpi.is_financial = bool(payload["is_financial"])
        if "metric_unit" in payload:
            unit = payload["metric_unit"]
            kpi.metric_unit = str(unit).strip()[:64] if unit else None

        db.session.commit()
        db.session.refresh(kpi)
        return kpi

    def _next_sort_order(self, tenant_id: uuid.UUID) -> int:
        current = (
            db.session.query(func.max(OkrDriver.sort_order))
            .filter(OkrDriver.tenant_id == tenant_id)
            .scalar()
        )
        return int(current or 0) + 1

    def _driver_tree(self, driver_id: uuid.UUID) -> OkrDriver:
        driver = (
            db.session.query(OkrDriver)
            .filter(
                OkrDriver.id == driver_id,
                OkrDriver.tenant_id == self._tenant_id(),
            )
            .first()
        )
        if not driver:
            raise ValueError("Direcionador não encontrado.")
        return driver

    def _get_driver(self, driver_id: str) -> OkrDriver:
        tenant_id = self._tenant_id()
        driver = (
            db.session.query(OkrDriver)
            .filter(
                OkrDriver.id == uuid.UUID(str(driver_id)),
                OkrDriver.tenant_id == tenant_id,
            )
            .first()
        )
        if not driver:
            raise ValueError("Direcionador não encontrado.")
        return driver

    def _get_objective(self, objective_id: str) -> OkrObjective:
        tenant_id = self._tenant_id()
        objective = (
            db.session.query(OkrObjective)
            .filter(
                OkrObjective.id == uuid.UUID(str(objective_id)),
                OkrObjective.tenant_id == tenant_id,
            )
            .first()
        )
        if not objective:
            raise ValueError("Objetivo não encontrado.")
        return objective

    def create_driver(self, payload: dict[str, Any]) -> OkrDriver:
        tenant_id = self._tenant_id()
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("Informe o nome do direcionador.")

        sort_order = payload.get("sort_order")
        if sort_order is None:
            sort_order = self._next_sort_order(tenant_id)
        else:
            sort_order = int(sort_order)

        driver = OkrDriver(
            tenant_id=tenant_id,
            name=name[:255],
            sort_order=sort_order,
        )
        db.session.add(driver)
        db.session.flush()

        objective_desc = str(payload.get("objective") or payload.get("objective_description") or "").strip()
        if objective_desc:
            db.session.add(
                OkrObjective(
                    tenant_id=tenant_id,
                    driver_id=driver.id,
                    description=objective_desc,
                )
            )

        db.session.commit()
        return self._driver_tree(driver.id)

    def create_objective(self, payload: dict[str, Any]) -> OkrObjective:
        tenant_id = self._tenant_id()
        driver_id = payload.get("driver_id")
        if not driver_id:
            raise ValueError("Informe o direcionador (driver_id).")
        driver = self._get_driver(str(driver_id))

        description = str(payload.get("description") or "").strip()
        if not description:
            raise ValueError("Informe a descrição do objetivo.")

        objective = OkrObjective(
            tenant_id=tenant_id,
            driver_id=driver.id,
            description=description,
        )
        db.session.add(objective)
        db.session.commit()
        db.session.refresh(objective)
        return objective

    def create_key_result(self, payload: dict[str, Any]) -> OkrKeyResult:
        tenant_id = self._tenant_id()
        objective_id = payload.get("objective_id")
        driver_id = payload.get("driver_id")

        if objective_id:
            objective = self._get_objective(str(objective_id))
        elif driver_id:
            driver = self._get_driver(str(driver_id))
            if not driver.objectives:
                raise ValueError(
                    "Este direcionador ainda não tem objetivo. Crie um objetivo antes do KR."
                )
            objective = driver.objectives[0]
        else:
            raise ValueError("Informe objective_id ou driver_id.")

        description = str(payload.get("description") or "").strip()
        if not description:
            raise ValueError("Informe a descrição do Key Result.")

        target_value = float(payload.get("target_value") if payload.get("target_value") is not None else 0)
        current_value = float(payload.get("current_value") if payload.get("current_value") is not None else 0)
        metric_unit = str(payload.get("metric_unit") or "%").strip()[:64] or "%"
        kr_type = str(payload.get("kr_type") or "manual").strip().lower()
        if kr_type not in KR_TYPES:
            raise ValueError("Tipo de resultado-chave inválido.")
        source = payload.get("measurement_source")
        source = str(source).strip().lower() if source else None
        if source and source not in MEASUREMENT_SOURCES:
            raise ValueError("Fonte de medição inválida.")
        domain_key = payload.get("domain_key")
        domain_key = str(domain_key).strip().lower() if domain_key else None
        if domain_key and domain_key not in DOMAIN_KEYS:
            raise ValueError("Domínio inválido.")
        start_raw = payload.get("start_value")
        start_value = float(start_raw) if start_raw is not None and start_raw != "" else None
        owner = str(payload.get("owner_name") or "").strip() or None
        block_id = self._validated_block_id(
            tenant_id,
            payload.get("framework_block_id"),
            objective.driver.dimension_key,
            domain_key,
        )

        kr = OkrKeyResult(
            tenant_id=tenant_id,
            objective_id=objective.id,
            description=description,
            kr_type=kr_type,
            measurement_source=source,
            domain_key=domain_key,
            framework_block_id=block_id,
            start_value=start_value,
            target_value=target_value,
            current_value=current_value,
            metric_unit=metric_unit,
            owner_name=owner[:255] if owner else None,
            origin="manual",
            customized=True,
        )
        db.session.add(kr)
        db.session.flush()
        if current_value != 0:
            from app.services.okr_maturity import record_checkin

            record_checkin(tenant_id, "kr", kr.id, current_value, source or "manual")
        db.session.commit()
        db.session.refresh(kr)
        return kr

    def create_kpi(self, payload: dict[str, Any]) -> OkrKpi:
        tenant_id = self._tenant_id()
        driver_id = payload.get("driver_id")
        if not driver_id:
            raise ValueError("Informe o direcionador (driver_id).")
        driver = self._get_driver(str(driver_id))

        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("Informe o nome do KPI.")

        target_value = float(payload.get("target_value") if payload.get("target_value") is not None else 0)
        current_value = float(payload.get("current_value") if payload.get("current_value") is not None else 0)
        is_financial = bool(payload.get("is_financial"))
        unit = payload.get("metric_unit")
        metric_unit = str(unit).strip()[:64] if unit else ("R$" if is_financial else None)

        kpi = OkrKpi(
            tenant_id=tenant_id,
            driver_id=driver.id,
            name=name[:255],
            target_value=target_value,
            current_value=current_value,
            is_financial=is_financial,
            metric_unit=metric_unit,
        )
        db.session.add(kpi)
        db.session.commit()
        db.session.refresh(kpi)
        return kpi

    def update_driver(self, driver_id: str, payload: dict[str, Any]) -> OkrDriver:
        driver = self._get_driver(driver_id)
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("Informe o nome do direcionador.")
        driver.name = name[:255]
        driver.customized = True
        db.session.commit()
        return self._driver_tree(driver.id)

    def update_objective(self, objective_id: str, payload: dict[str, Any]) -> OkrObjective:
        objective = self._get_objective(objective_id)
        if "description" in payload:
            description = str(payload.get("description") or "").strip()
            if not description:
                raise ValueError("Informe a descrição do objetivo.")
            objective.description = description
        if "owner_name" in payload:
            owner = str(payload.get("owner_name") or "").strip()
            objective.owner_name = owner[:255] or None
        objective.customized = True
        db.session.commit()
        db.session.refresh(objective)
        return objective

    def delete_key_result(self, kr_id: str) -> None:
        kr = self._get_key_result(kr_id)
        count = self._activity_count([kr.id])
        if count:
            nome = "atividade" if count == 1 else "atividades"
            raise OkrConflict(
                f"Este resultado-chave tem {count} {nome}. Mova antes de excluir.",
                activities=count,
            )
        self._delete_checkins(kr.tenant_id, kr.id)
        db.session.delete(kr)
        db.session.commit()

    def move_activities(self, kr_id: str, target_kr_id: str) -> int:
        from app.models.td_models import TdAtividade

        source = self._get_key_result(kr_id)
        target = self._get_key_result(target_kr_id)
        if source.id == target.id:
            raise ValueError("Escolha outro resultado-chave.")
        moved = (
            TdAtividade.query.filter_by(tenant_id=source.tenant_id, key_result_id=source.id)
            .update({TdAtividade.key_result_id: target.id}, synchronize_session=False)
        )
        db.session.commit()
        return int(moved or 0)

    def delete_objective(self, objective_id: str) -> None:
        objective = self._get_objective(objective_id)
        kr_ids = [kr.id for kr in objective.key_results]
        count = self._activity_count(kr_ids)
        if count:
            raise OkrConflict(
                f"O objetivo tem {count} atividade(s) ligada(s) a resultados-chave.",
                activities=count,
            )
        for kr_id in kr_ids:
            self._delete_checkins(objective.tenant_id, kr_id)
        db.session.delete(objective)
        db.session.commit()

    def delete_driver(self, driver_id: str) -> None:
        driver = self._get_driver(driver_id)
        kr_ids = [kr.id for objective in driver.objectives for kr in objective.key_results]
        count = self._activity_count(kr_ids)
        if count:
            raise OkrConflict(
                f"O direcionador tem {count} atividade(s) ligada(s) a resultados-chave.",
                activities=count,
            )
        for kr_id in kr_ids:
            self._delete_checkins(driver.tenant_id, kr_id)
        for kpi in list(driver.kpis):
            self._delete_checkins(driver.tenant_id, kpi.id)
        db.session.delete(driver)
        db.session.commit()

    def delete_kpi(self, kpi_id: str) -> None:
        tenant_id = self._tenant_id()
        kpi = (
            db.session.query(OkrKpi)
            .filter(OkrKpi.id == uuid.UUID(str(kpi_id)), OkrKpi.tenant_id == tenant_id)
            .first()
        )
        if not kpi:
            raise ValueError("KPI não encontrado.")
        self._delete_checkins(tenant_id, kpi.id)
        db.session.delete(kpi)
        db.session.commit()

    def _get_key_result(self, kr_id: str) -> OkrKeyResult:
        tenant_id = self._tenant_id()
        kr = (
            db.session.query(OkrKeyResult)
            .filter(
                OkrKeyResult.id == uuid.UUID(str(kr_id)),
                OkrKeyResult.tenant_id == tenant_id,
            )
            .first()
        )
        if not kr:
            raise ValueError("Key Result não encontrado.")
        return kr

    def _activity_count(self, kr_ids: list[uuid.UUID]) -> int:
        if not kr_ids:
            return 0
        from app.models.td_models import TdAtividade

        return (
            db.session.query(TdAtividade.id)
            .filter(TdAtividade.key_result_id.in_(kr_ids))
            .count()
        )

    def _delete_checkins(self, tenant_id: uuid.UUID, ref_id: uuid.UUID) -> None:
        OkrCheckin.query.filter_by(tenant_id=tenant_id, ref_id=ref_id).delete(
            synchronize_session=False
        )

    def _validated_block_id(
        self,
        tenant_id: uuid.UUID,
        raw_block_id: Any,
        dimension_key: str | None,
        domain_key: str | None,
    ) -> uuid.UUID | None:
        if raw_block_id in (None, ""):
            return None
        from app.core.tenant_framework_resolver import resolve_framework_for_tenant
        from app.database.models import FrameworkBlock

        try:
            block_id = raw_block_id if isinstance(raw_block_id, uuid.UUID) else uuid.UUID(str(raw_block_id))
        except (TypeError, ValueError) as exc:
            raise ValueError("Bloco inválido.") from exc
        block = db.session.get(FrameworkBlock, block_id)
        if not block:
            raise ValueError("Bloco não encontrado.")
        framework = resolve_framework_for_tenant(tenant_id)
        if framework is None or block.framework_id != framework.id:
            raise ValueError("O bloco não pertence ao framework desta escola.")
        block_dimension = block.dimension.dimension_key if block.dimension else None
        block_domain = (block.domain.domain_key or "").lower() if block.domain else None
        if dimension_key and block_dimension and block_dimension != dimension_key:
            raise ValueError("O bloco é de outra dimensão.")
        if domain_key and block_domain and block_domain != domain_key:
            raise ValueError("O bloco é de outro domínio.")
        return block.id
