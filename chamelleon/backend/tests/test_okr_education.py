"""OKRs de educação nascidos do framework, editáveis, com maturidade da rodada."""

from __future__ import annotations

import unittest
import uuid

from app import create_app
from app.core.rbac.constants import ROLE_LED
from app.database.models import (
    AssessmentItem,
    AssessmentResponse,
    AssessmentSubmission,
    Framework,
    FrameworkBlock,
    FrameworkDeliverable,
    FrameworkDimension,
    FrameworkDomain,
    Tenant,
    TenantFramework,
    TenantUser,
    User,
    db,
)
from app.models.okr_models import OkrCheckin, OkrDriver, OkrKeyResult, OkrKpi, OkrObjective
from app.models.td_models import TdAtividade, TdPlan, TdSprint
from app.services.okr_canonical import CANONICAL_OKR_MATRIX
from app.services.okr_framework_matrix import (
    EDUCATION_OKR_SUGGESTION,
    replace_untouched_canonical_okrs,
)
from app.services.okr_maturity import suggested_maturity_target, sync_maturity_krs
from app.services.okr_service import OkrService
from app.services.paneldx_maturity_calculator import compute_cell_scores

BLOCK_NAMES = [
    ("SV", "ds", "Missão Digital"),
    ("SV", "dc", "Analítica de Cenários"),
    ("HC", "cap", "Desenvolvimento Profissional de Docentes"),
    ("HC", "ds", "Cultura e Clima Digital"),
    ("FS", "dg", "Mapa de Processo"),
    ("FS", "dg", "Sistemas de Governança"),
    ("LA", "cap", "Pedagogias Digitais"),
    ("LA", "dm", "Avaliação Formativa"),
    ("LA", "dc", "Analítica de Aprendizagem"),
    ("DA", "dp", "Conectividade e Nuvem"),
    ("DA", "dg", "Privacidade de Dados"),
]

DIMENSIONS = (
    (1, "SV", "Visão Compartilhada (SV)"),
    (2, "HC", "Coração e Conexão (HC)"),
    (3, "FS", "Estrutura Fluida (FS)"),
    (4, "LA", "Aprendizagem em Ação (LA)"),
    (5, "DA", "Arquitetura Digital (DA)"),
)
DOMAINS = ("ds", "bm", "ic", "dc", "cc", "dg", "dp", "cap", "dm")


class EducationOkrTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()
        suffix = uuid.uuid4().hex[:8]
        cls.suffix = suffix
        cls.edu_fw = f"p50-edu-{suffix}"
        cls.const_fw = f"p50-const-{suffix}"
        cls.edu_tenant = uuid.uuid4()
        cls.const_tenant = uuid.uuid4()
        cls.edu_user = uuid.uuid4()
        cls.const_user = uuid.uuid4()
        cls.extra_tenants: list[uuid.UUID] = []
        cls.extra_users: list[uuid.UUID] = []

        with cls.app.app_context():
            db.session.add_all(
                [
                    Framework(
                        id=cls.edu_fw,
                        name=f"Educação teste {suffix}",
                        industry="educação",
                        rules_metadata={"sector": "educação"},
                        is_active=True,
                    ),
                    Framework(
                        id=cls.const_fw,
                        name=f"Construção teste {suffix}",
                        industry="construção",
                        rules_metadata={"sector": "construção"},
                        is_active=True,
                    ),
                ]
            )
            db.session.flush()
            dim_ids = {}
            for legacy, key, name in DIMENSIONS:
                row = FrameworkDimension(
                    framework_id=cls.edu_fw,
                    legacy_id_dime=legacy,
                    dimension_key=key,
                    name_dime=name,
                    desc_dime=f"Texto da dimensão {key}",
                    long_description=f"Descrição longa {key}",
                    perspective_dime="Pessoas" if key == "HC" else "Estratégia",
                    display_order=legacy,
                )
                db.session.add(row)
                db.session.flush()
                dim_ids[key] = row.id
            dom_ids = {}
            for index, key in enumerate(DOMAINS, start=1):
                row = FrameworkDomain(
                    framework_id=cls.edu_fw,
                    legacy_id_doma=index,
                    domain_key=key,
                    name_doma=f"Domínio {key}",
                    vetor_estrategico=f"Vetor {key}",
                    display_order=index,
                )
                db.session.add(row)
                db.session.flush()
                dom_ids[key] = row.id
            for dimension_key, domain_key, block_name in BLOCK_NAMES:
                block = FrameworkBlock(
                    framework_id=cls.edu_fw,
                    dimension_id=dim_ids[dimension_key],
                    domain_id=dom_ids[domain_key],
                    name_bloc=block_name,
                    legacy_id_bloc=len(dim_ids) + len(dom_ids),
                )
                db.session.add(block)
                db.session.flush()
                db.session.add(
                    FrameworkDeliverable(
                        framework_id=cls.edu_fw,
                        block_id=block.id,
                        name_derv=f"Entrega de {block_name}",
                        legacy_id_derv=1,
                    )
                )
            wrong = FrameworkBlock(
                framework_id=cls.edu_fw,
                dimension_id=dim_ids["HC"],
                domain_id=dom_ids["ds"],
                name_bloc="Bloco de outra dimensão",
            )
            db.session.add(wrong)
            db.session.flush()
            cls.wrong_block_id = wrong.id

            db.session.add_all(
                [
                    Tenant(id=cls.edu_tenant, name=f"Escola teste {suffix}"),
                    Tenant(id=cls.const_tenant, name=f"Obra teste {suffix}"),
                    User(id=cls.edu_user, name="Líder escola", email=f"p50-edu-{suffix}@example.com"),
                    User(id=cls.const_user, name="Líder obra", email=f"p50-const-{suffix}@example.com"),
                    TenantUser(tenant_id=cls.edu_tenant, user_id=cls.edu_user, role=ROLE_LED),
                    TenantUser(tenant_id=cls.const_tenant, user_id=cls.const_user, role=ROLE_LED),
                    TenantFramework(tenant_id=cls.edu_tenant, framework_id=cls.edu_fw, status="active"),
                    TenantFramework(tenant_id=cls.const_tenant, framework_id=cls.const_fw, status="active"),
                ]
            )
            db.session.commit()
            OkrService().ensure_canonical_seed(tenant_id=cls.edu_tenant)
            OkrService().ensure_canonical_seed(tenant_id=cls.const_tenant)

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            tenant_ids = [cls.edu_tenant, cls.const_tenant, *cls.extra_tenants]
            user_ids = [cls.edu_user, cls.const_user, *cls.extra_users]
            TdAtividade.query.filter(TdAtividade.tenant_id.in_(tenant_ids)).delete(
                synchronize_session=False
            )
            TdSprint.query.filter(TdSprint.tenant_id.in_(tenant_ids)).delete(synchronize_session=False)
            TdPlan.query.filter(TdPlan.tenant_id.in_(tenant_ids)).delete(synchronize_session=False)
            OkrCheckin.query.filter(OkrCheckin.tenant_id.in_(tenant_ids)).delete(
                synchronize_session=False
            )
            db.session.commit()
            for tenant_id in tenant_ids:
                tenant = db.session.get(Tenant, tenant_id)
                if tenant:
                    db.session.delete(tenant)
            db.session.commit()
            for user_id in user_ids:
                user = db.session.get(User, user_id)
                if user:
                    db.session.delete(user)
            for framework_id in (cls.edu_fw, cls.const_fw):
                framework = db.session.get(Framework, framework_id)
                if framework:
                    db.session.delete(framework)
            db.session.commit()

    def _headers(self, user_id: uuid.UUID, tenant_id: uuid.UUID) -> dict[str, str]:
        return {"X-User-ID": str(user_id), "X-Tenant-ID": str(tenant_id)}

    def _edu_krs(self) -> list[OkrKeyResult]:
        return (
            OkrKeyResult.query.filter_by(tenant_id=self.edu_tenant)
            .order_by(OkrKeyResult.created_at.asc())
            .all()
        )

    def test_education_tenant_receives_framework_suggestion(self):
        with self.app.app_context():
            drivers = (
                OkrDriver.query.filter_by(tenant_id=self.edu_tenant)
                .order_by(OkrDriver.sort_order.asc())
                .all()
            )
            self.assertEqual([row.dimension_key for row in drivers], ["SV", "HC", "FS", "LA", "DA"])
            self.assertEqual(drivers[3].name, "Aprendizagem em Ação")
            self.assertEqual(drivers[0].origin, "framework")
            self.assertEqual(
                drivers[0].objectives[0].description,
                EDUCATION_OKR_SUGGESTION[0]["objective"],
            )
            krs = [kr for kr in self._edu_krs() if kr.origin == "framework"]
            kpis = OkrKpi.query.filter_by(tenant_id=self.edu_tenant).all()
            self.assertEqual(len(krs), 16)
            self.assertEqual(len(kpis), 7)
            self.assertTrue(all(kpi.is_financial is False for kpi in kpis))
            maturity = [kr for kr in krs if kr.kr_type == "maturidade"]
            self.assertEqual(len(maturity), 5)
            self.assertTrue(all(kr.measurement_source == "diagnostico" for kr in maturity))
            self.assertTrue(all(kr.domain_key is None and kr.framework_block_id is None for kr in maturity))
            self.assertTrue(all(kr.metric_unit == "nota" for kr in maturity))
            linked = [kr for kr in krs if kr.kr_type != "maturidade"]
            self.assertEqual(len(linked), 11)
            self.assertTrue(all(kr.framework_block_id is not None for kr in linked))
            self.assertTrue(all(kr.start_value is None and float(kr.current_value or 0) == 0 for kr in linked))

    def test_construction_tenant_keeps_canonical_matrix(self):
        with self.app.app_context():
            drivers = (
                OkrDriver.query.filter_by(tenant_id=self.const_tenant)
                .order_by(OkrDriver.sort_order.asc())
                .all()
            )
            self.assertEqual(
                [row.name for row in drivers],
                [item["name"] for item in CANONICAL_OKR_MATRIX],
            )
            self.assertTrue(all(row.dimension_key is None for row in drivers))

    def _tenant_on(self, framework_id: str) -> tuple[uuid.UUID, uuid.UUID]:
        tenant_id = uuid.uuid4()
        user_id = uuid.uuid4()
        self.extra_tenants.append(tenant_id)
        self.extra_users.append(user_id)
        db.session.add_all(
            [
                Tenant(id=tenant_id, name=f"Troca {tenant_id.hex[:6]}"),
                User(id=user_id, name="Líder troca", email=f"p50-{tenant_id.hex[:8]}@example.com"),
                TenantUser(tenant_id=tenant_id, user_id=user_id, role=ROLE_LED),
                TenantFramework(tenant_id=tenant_id, framework_id=framework_id, status="active"),
            ]
        )
        db.session.commit()
        OkrService().ensure_canonical_seed(tenant_id=tenant_id)
        return tenant_id, user_id

    def _point_at_education(self, tenant_id: uuid.UUID) -> None:
        link = TenantFramework.query.filter_by(tenant_id=tenant_id, status="active").one()
        link.framework_id = self.edu_fw
        db.session.commit()

    def test_replace_swaps_untouched_canonical_matrix(self):
        with self.app.app_context():
            tenant_id, _user_id = self._tenant_on(self.const_fw)
            self._point_at_education(tenant_id)
            result = replace_untouched_canonical_okrs(tenant_id)
            self.assertTrue(result["replaced"], result["reason"])
            self.assertEqual(result["unresolved_blocks"], [])
            keys = [
                row.dimension_key
                for row in OkrDriver.query.filter_by(tenant_id=tenant_id)
                .order_by(OkrDriver.sort_order.asc())
                .all()
            ]
            self.assertEqual(keys, ["SV", "HC", "FS", "LA", "DA"])
            again = replace_untouched_canonical_okrs(tenant_id)
            self.assertFalse(again["replaced"])

    def test_replace_refuses_edited_text(self):
        with self.app.app_context():
            tenant_id, _user_id = self._tenant_on(self.const_fw)
            kr = OkrKeyResult.query.filter_by(tenant_id=tenant_id).first()
            kr.description = "Texto alterado pelo gestor"
            kr.customized = True
            db.session.commit()
            self._point_at_education(tenant_id)
            result = replace_untouched_canonical_okrs(tenant_id)
            self.assertFalse(result["replaced"])
            self.assertIn("editado", result["reason"])

    def test_replace_refuses_manager_created_item(self):
        with self.app.app_context():
            tenant_id, _user_id = self._tenant_on(self.const_fw)
            driver = OkrDriver.query.filter_by(tenant_id=tenant_id).first()
            db.session.add(
                OkrKpi(
                    tenant_id=tenant_id,
                    driver_id=driver.id,
                    name="Indicador criado pelo gestor",
                    target_value=0,
                    current_value=0,
                    is_financial=False,
                    metric_unit="%",
                )
            )
            db.session.commit()
            self._point_at_education(tenant_id)
            result = replace_untouched_canonical_okrs(tenant_id)
            self.assertFalse(result["replaced"])

    def test_replace_refuses_linked_activity_or_sprint(self):
        with self.app.app_context():
            tenant_id, _user_id = self._tenant_on(self.const_fw)
            kr = OkrKeyResult.query.filter_by(tenant_id=tenant_id).first()
            plan = TdPlan(tenant_id=tenant_id, is_active=True)
            db.session.add(plan)
            db.session.flush()
            sprint = TdSprint(
                tenant_id=tenant_id,
                plan_id=plan.id,
                title="Desafio ligado",
                paneldx_domain="ds",
                linked_kr_id=kr.id,
            )
            db.session.add(sprint)
            db.session.flush()
            db.session.add(
                TdAtividade(
                    tenant_id=tenant_id,
                    sprint_id=sprint.id,
                    key_result_id=kr.id,
                    title="Atividade ligada",
                )
            )
            db.session.commit()
            self._point_at_education(tenant_id)
            result = replace_untouched_canonical_okrs(tenant_id)
            self.assertFalse(result["replaced"])
            self.assertIn("atividade", result["reason"])

            TdAtividade.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
            db.session.commit()
            result = replace_untouched_canonical_okrs(tenant_id)
            self.assertFalse(result["replaced"])
            self.assertIn("desafio", result["reason"])

    def test_compute_cell_scores_present_and_urgency(self):
        cells = compute_cell_scores(
            [
                {"id_dime": 1, "id_doma": 1, "prefu_ques": "P", "grad_ques": 2},
                {"id_dime": 1, "id_doma": 1, "prefu_ques": "P", "grad_ques": 4},
                {"dimension_key": "SV", "domain_key": "ds", "prefu_ques": "F", "grad_ques": 5},
                {"id_dime": 4, "id_doma": 2, "prefu_ques": "F", "grad_ques": 0.4},
                {"id_dime": 4, "id_doma": 2, "prefu_ques": "P", "grad_ques": 3},
            ]
        )
        by_cell = {(row["dimension_key"], row["domain_key"]): row for row in cells}
        sv = by_cell[("SV", "ds")]
        self.assertEqual(sv["pres"], 3.0)
        self.assertEqual(sv["urgency"], 5.0)
        self.assertEqual(sv["urgency_label"], "Curto prazo")
        self.assertEqual(sv["n_questions"], 3)
        la = by_cell[("LA", "bm")]
        self.assertEqual(la["pres"], 3.0)
        self.assertEqual(la["urgency_label"], "Sem previsão")
        self.assertIsNone(
            compute_cell_scores(
                [{"id_dime": 2, "id_doma": 3, "prefu_ques": "F", "grad_ques": 1.2}]
            )[0]["pres"]
        )
        self.assertEqual(
            compute_cell_scores(
                [{"id_dime": 2, "id_doma": 3, "prefu_ques": "F", "grad_ques": 1.2}]
            )[0]["urgency_label"],
            "Longo prazo",
        )

    def test_sync_fills_scores_and_keeps_edited_target(self):
        with self.app.app_context():
            maturity_rows = (
                OkrKeyResult.query.filter_by(tenant_id=self.edu_tenant, kr_type="maturidade").all()
            )
            for row in maturity_rows:
                row.start_value = None
                row.current_value = 0
                row.target_value = 0
                row.customized = False
                row.target_customized = False
                row.baseline_submission_id = None
                OkrCheckin.query.filter_by(ref_id=row.id).delete(synchronize_session=False)
            db.session.commit()
            submission = AssessmentSubmission(
                tenant_id=self.edu_tenant,
                user_id=self.edu_user,
                framework_id=self.edu_fw,
                status="completed",
                pdim_pres={"1": 2.28, "2": 2.17, "3": 3.22, "4": 2.67, "5": 2.11},
            )
            db.session.add(submission)
            db.session.commit()
            sync_maturity_krs(self.edu_tenant)
            sv = (
                OkrKeyResult.query.join(OkrObjective)
                .join(OkrDriver)
                .filter(
                    OkrKeyResult.tenant_id == self.edu_tenant,
                    OkrKeyResult.kr_type == "maturidade",
                    OkrDriver.dimension_key == "SV",
                )
                .one()
            )
            self.assertEqual(sv.current_value, 2.28)
            self.assertEqual(sv.start_value, 2.28)
            self.assertEqual(sv.target_value, suggested_maturity_target(2.28))
            self.assertEqual(
                OkrCheckin.query.filter_by(ref_id=sv.id, source="diagnostico").count(),
                1,
            )

            sv.target_value = 4.2
            sv.customized = True
            sv.target_customized = True
            manual = (
                OkrKeyResult.query.join(OkrObjective)
                .join(OkrDriver)
                .filter(
                    OkrKeyResult.tenant_id == self.edu_tenant,
                    OkrKeyResult.kr_type == "maturidade",
                    OkrDriver.dimension_key == "HC",
                )
                .one()
            )
            manual.kr_type = "manual"
            manual.current_value = 1.5
            submission.pdim_pres = {"1": 3.0, "2": 3.1, "3": 3.22, "4": 2.67, "5": 2.11}
            db.session.commit()
            sync_maturity_krs(self.edu_tenant)
            db.session.refresh(sv)
            db.session.refresh(manual)
            self.assertEqual(sv.current_value, 3.0)
            self.assertEqual(sv.target_value, 4.2)
            self.assertEqual(sv.start_value, 2.28)
            self.assertEqual(manual.current_value, 1.5)
            self.assertEqual(manual.kr_type, "manual")
            manual.kr_type = "maturidade"
            db.session.commit()

    def test_edit_marks_customized_and_dashboard_counts(self):
        headers = self._headers(self.edu_user, self.edu_tenant)
        with self.app.app_context():
            pulso = (
                OkrKeyResult.query.filter_by(
                    tenant_id=self.edu_tenant,
                    description="Equipe que sabe explicar a missão digital da escola",
                ).one()
            )
            other = (
                OkrKeyResult.query.filter_by(
                    tenant_id=self.edu_tenant,
                    description="Maturidade de Arquitetura Digital na rodada de diagnóstico",
                ).one()
            )
            pulso_id = str(pulso.id)
            other_id = str(other.id)
            objective_id = str(pulso.objective_id)

            item_p = AssessmentItem(
                framework_id=self.edu_fw,
                axis="SV",
                question_text="Presente bm",
                question_type="scale",
                item_metadata={
                    "dimension_key": "SV",
                    "domain_key": "bm",
                    "prefu_ques": "P",
                    "legacy_id_dime": 1,
                    "legacy_id_doma": 2,
                },
            )
            item_f = AssessmentItem(
                framework_id=self.edu_fw,
                axis="SV",
                question_text="Futuro bm",
                question_type="scale",
                item_metadata={
                    "dimension_key": "SV",
                    "domain_key": "bm",
                    "prefu_ques": "F",
                    "legacy_id_dime": 1,
                    "legacy_id_doma": 2,
                },
            )
            db.session.add_all([item_p, item_f])
            db.session.flush()
            submission = (
                AssessmentSubmission.query.filter_by(tenant_id=self.edu_tenant, status="completed")
                .order_by(AssessmentSubmission.created_at.desc())
                .first()
            )
            if submission is None:
                submission = AssessmentSubmission(
                    tenant_id=self.edu_tenant,
                    user_id=self.edu_user,
                    framework_id=self.edu_fw,
                    status="completed",
                    pdim_pres={"1": 2.0, "2": 2.0, "3": 2.0, "4": 2.0, "5": 2.0},
                )
                db.session.add(submission)
                db.session.flush()
            db.session.add_all(
                [
                    AssessmentResponse(
                        tenant_id=self.edu_tenant,
                        submission_id=submission.id,
                        assessment_item_id=item_p.id,
                        user_id=self.edu_user,
                        selected_value=1.0,
                    ),
                    AssessmentResponse(
                        tenant_id=self.edu_tenant,
                        submission_id=submission.id,
                        assessment_item_id=item_f.id,
                        user_id=self.edu_user,
                        selected_value=5.0,
                    ),
                ]
            )
            plan = TdPlan(tenant_id=self.edu_tenant, is_active=True)
            db.session.add(plan)
            db.session.flush()
            sprint = TdSprint(
                tenant_id=self.edu_tenant,
                plan_id=plan.id,
                title="Desafio da missão",
                paneldx_domain="ds",
                origin_type="baseline",
                kanban_stage="Planejada",
            )
            db.session.add(sprint)
            db.session.flush()
            db.session.add_all(
                [
                    TdAtividade(
                        tenant_id=self.edu_tenant,
                        sprint_id=sprint.id,
                        key_result_id=pulso.id,
                        title="Escrever a carta",
                        status="Backlog",
                    ),
                    TdAtividade(
                        tenant_id=self.edu_tenant,
                        sprint_id=sprint.id,
                        key_result_id=pulso.id,
                        title="Ler a carta com a equipe",
                        status="Concluida",
                    ),
                ]
            )
            db.session.commit()

        edited = self.client.put(
            f"/api/okr/key-results/{pulso_id}",
            json={"description": "Equipe que explica a missão digital com as próprias palavras", "target_value": 95},
            headers=headers,
        )
        self.assertEqual(edited.status_code, 200, edited.get_json())
        with self.app.app_context():
            row = db.session.get(OkrKeyResult, uuid.UUID(pulso_id))
            self.assertTrue(row.customized)
            self.assertTrue(row.target_customized)
            self.assertEqual(row.target_value, 95)

        rejected = self.client.put(
            f"/api/okr/key-results/{pulso_id}",
            json={"framework_block_id": str(self.wrong_block_id)},
            headers=headers,
        )
        self.assertEqual(rejected.status_code, 400, rejected.get_json())
        self.assertIn("dimensão", rejected.get_json()["error"])

        blocked = self.client.delete(f"/api/okr/key-results/{pulso_id}", headers=headers)
        self.assertEqual(blocked.status_code, 409, blocked.get_json())
        self.assertEqual(blocked.get_json()["activities"], 2)

        moved = self.client.post(
            f"/api/okr/key-results/{pulso_id}/move-activities",
            json={"target_kr_id": other_id},
            headers=headers,
        )
        self.assertEqual(moved.status_code, 200, moved.get_json())
        self.assertEqual(moved.get_json()["moved"], 2)

        created = self.client.post(
            "/api/okr/key-results",
            json={
                "objective_id": objective_id,
                "description": "KR criado a partir da matriz",
                "kr_type": "entrega",
                "measurement_source": "roadmap",
                "domain_key": "ds",
                "target_value": 10,
                "current_value": 4,
                "metric_unit": "%",
                "owner_name": "Coordenação",
            },
            headers=headers,
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        new_id = created.get_json()["key_result"]["id"]
        with self.app.app_context():
            self.assertEqual(
                OkrCheckin.query.filter_by(ref_id=uuid.UUID(new_id), kind="kr").count(),
                1,
            )
        removed = self.client.delete(f"/api/okr/key-results/{new_id}", headers=headers)
        self.assertEqual(removed.status_code, 200, removed.get_json())

        dashboard = self.client.get("/api/okr/dashboard", headers=headers)
        self.assertEqual(dashboard.status_code, 200, dashboard.get_json())
        body = dashboard.get_json()
        self.assertEqual(body["used"]["drivers"], 5)
        self.assertGreaterEqual(body["used"]["key_results"], 16)
        self.assertEqual(body["used"]["cells_total"], 45)
        self.assertGreaterEqual(body["summary"]["activities_total"], 2)
        self.assertGreaterEqual(body["summary"]["activities_linked"], 2)
        self.assertGreaterEqual(body["summary"]["automatic"], 1)
        gaps = body["coverage"]["lacunas"]
        self.assertTrue(any(row["dimension_key"] == "SV" and row["domain_key"] == "bm" for row in gaps))
        gap = next(row for row in gaps if row["dimension_key"] == "SV" and row["domain_key"] == "bm")
        self.assertGreaterEqual(gap["priority"], 5.5)
        self.assertTrue(gap["block"] is None or "name" in (gap["block"] or {}))
        covered = next(
            row
            for row in body["coverage"]["cells"]
            if row["dimension_key"] == "SV" and row["domain_key"] == "ds"
        )
        self.assertTrue(covered["kr_ids"])
        self.assertFalse(covered["is_gap"])
        la = next(driver for driver in body["drivers"] if driver["dimension_key"] == "LA")
        self.assertTrue(la["is_sector_dimension"])
        mission = next(
            kr
            for driver in body["drivers"]
            if driver["dimension_key"] == "DA"
            for objective in driver["objectives"]
            for kr in objective["key_results"]
            if kr["id"] == other_id
        )
        self.assertEqual(mission["activities"]["total"], 2)
        self.assertEqual(mission["activities"]["counts"]["Backlog"], 1)
        self.assertEqual(mission["activities"]["counts"]["Concluida"], 1)
        self.assertEqual(mission["challenges"][0]["title"], "Desafio da missão")

    def test_calendar_pace_uses_fixed_dates(self):
        from datetime import date

        from app.services.okr_period import calendar_status, default_bounds, expectation

        start, end = default_bounds(True, date(2026, 6, 1))
        self.assertEqual(start, date(2026, 2, 1))
        self.assertEqual(end, date(2026, 12, 15))
        self.assertEqual(default_bounds(False, date(2026, 6, 1)), (date(2026, 1, 1), date(2026, 12, 31)))

        before = expectation(start, end, date(2026, 1, 20))
        self.assertTrue(before["before_start"])
        self.assertEqual(before["expected_pct"], 0.0)
        self.assertEqual(before["week"], 0)
        self.assertEqual(
            calendar_status(80, before["expected_pct"], before_start=True),
            "Não começou",
        )

        middle_day = date(2026, 7, 9)
        middle = expectation(start, end, middle_day)
        self.assertEqual((middle_day - start).days, 158)
        self.assertEqual(middle["expected_pct"], 49.8)
        self.assertEqual(middle["week"], 23)
        self.assertEqual(middle["weeks"], 46)
        expected = middle["expected_pct"]
        self.assertEqual(calendar_status(expected, expected, before_start=False), "No ritmo")
        self.assertEqual(calendar_status(expected - 10, expected, before_start=False), "Atenção")
        self.assertEqual(calendar_status(expected - 25, expected, before_start=False), "Em risco")

        ended = expectation(start, end, date(2026, 12, 15))
        self.assertEqual(ended["expected_pct"], 100.0)
        self.assertEqual(ended["week"], ended["weeks"])
        self.assertEqual(calendar_status(96, 100, before_start=False), "No ritmo")
        self.assertEqual(calendar_status(85, 100, before_start=False), "Atenção")
        self.assertEqual(calendar_status(50, 100, before_start=False), "Em risco")

    def test_maturity_waits_for_next_round_and_target_flag(self):
        from datetime import date, datetime, timezone

        from app.services.okr_dashboard import build_okr_dashboard

        headers = self._headers(self.edu_user, self.edu_tenant)
        created_ids: list[str] = []
        previous_checkins: set[uuid.UUID] = set()
        snapshot: list[tuple] = []
        with self.app.app_context():
            rows = (
                OkrKeyResult.query.filter_by(tenant_id=self.edu_tenant, kr_type="maturidade").all()
            )
            snapshot = [
                (
                    row.id,
                    row.description,
                    row.start_value,
                    row.current_value,
                    row.target_value,
                    row.customized,
                    row.target_customized,
                    row.baseline_submission_id,
                )
                for row in rows
            ]
            kr_ids = [row.id for row in rows]
            previous_checkins = {
                row.id
                for row in OkrCheckin.query.filter(OkrCheckin.ref_id.in_(kr_ids)).all()
            }
            sv = next(
                row
                for row in rows
                if row.objective.driver.dimension_key == "SV"
            )
            sv_id = str(sv.id)
            original_description = sv.description
        try:
            with self.app.app_context():
                for row_id, *_rest in snapshot:
                    row = db.session.get(OkrKeyResult, row_id)
                    row.start_value = None
                    row.current_value = 0
                    row.target_value = 0
                    row.customized = False
                    row.target_customized = False
                    row.baseline_submission_id = None
                first = AssessmentSubmission(
                    tenant_id=self.edu_tenant,
                    user_id=self.edu_user,
                    framework_id=self.edu_fw,
                    status="completed",
                    pdim_pres={"1": 2.28, "2": 2.17, "3": 3.22, "4": 2.67, "5": 2.11},
                    created_at=datetime(2098, 3, 1, tzinfo=timezone.utc),
                )
                db.session.add(first)
                db.session.commit()
                created_ids.append(str(first.id))
                sync_maturity_krs(self.edu_tenant)
                waiting = build_okr_dashboard(self.edu_tenant, today=date(2026, 7, 9))
            maturity = [
                kr
                for driver in waiting["drivers"]
                for objective in driver["objectives"]
                for kr in objective["key_results"]
                if kr["kr_type"] == "maturidade"
            ]
            self.assertEqual(len(maturity), 5)
            self.assertTrue(all(kr["status"] == "Fecha na próxima rodada" for kr in maturity))
            self.assertTrue(all(kr["bar"]["mode"] == "escala" for kr in maturity))
            self.assertEqual(waiting["summary"]["closing_next_round"], 5)
            paced_without_maturity = [
                kr
                for driver in waiting["drivers"]
                for objective in driver["objectives"]
                for kr in objective["key_results"]
                if kr["kr_type"] != "maturidade" and kr["pace_pct"] is not None
            ]
            self.assertEqual(waiting["summary"]["measured"], len(paced_without_maturity))
            self.assertNotIn("maturidade", {kr["kr_type"] for kr in paced_without_maturity})

            edited = self.client.put(
                f"/api/okr/key-results/{sv_id}",
                json={"description": f"{original_description} revisada"},
                headers=headers,
            )
            self.assertEqual(edited.status_code, 200, edited.get_json())
            with self.app.app_context():
                row = db.session.get(OkrKeyResult, uuid.UUID(sv_id))
                self.assertTrue(row.customized)
                self.assertFalse(row.target_customized)
                first_row = db.session.get(AssessmentSubmission, uuid.UUID(created_ids[0]))
                first_row.pdim_pres = {"1": 3.0, "2": 2.17, "3": 3.22, "4": 2.67, "5": 2.11}
                db.session.commit()
                sync_maturity_krs(self.edu_tenant)
                db.session.refresh(row)
                self.assertEqual(row.target_value, suggested_maturity_target(3.0))
                self.assertFalse(row.target_customized)
                self.assertEqual(row.start_value, 2.28)

            locked = self.client.put(
                f"/api/okr/key-results/{sv_id}",
                json={"target_value": 4.2},
                headers=headers,
            )
            self.assertEqual(locked.status_code, 200, locked.get_json())
            with self.app.app_context():
                row = db.session.get(OkrKeyResult, uuid.UUID(sv_id))
                self.assertTrue(row.target_customized)
                first_row = db.session.get(AssessmentSubmission, uuid.UUID(created_ids[0]))
                first_row.pdim_pres = {"1": 3.4, "2": 2.17, "3": 3.22, "4": 2.67, "5": 2.11}
                db.session.commit()
                sync_maturity_krs(self.edu_tenant)
                db.session.refresh(row)
                self.assertEqual(row.target_value, 4.2)
                still_waiting = build_okr_dashboard(self.edu_tenant, today=date(2026, 7, 9))
                sv_payload = next(
                    kr
                    for driver in still_waiting["drivers"]
                    for objective in driver["objectives"]
                    for kr in objective["key_results"]
                    if kr["id"] == sv_id
                )
                self.assertEqual(sv_payload["status"], "Fecha na próxima rodada")

                second = AssessmentSubmission(
                    tenant_id=self.edu_tenant,
                    user_id=self.edu_user,
                    framework_id=self.edu_fw,
                    status="completed",
                    pdim_pres={"1": 4.0, "2": 4.0, "3": 4.0, "4": 4.0, "5": 4.0},
                    created_at=datetime(2099, 6, 1, tzinfo=timezone.utc),
                )
                db.session.add(second)
                db.session.commit()
                created_ids.append(str(second.id))
                sync_maturity_krs(self.edu_tenant)
                opened = build_okr_dashboard(self.edu_tenant, today=date(2026, 2, 1))
                before = build_okr_dashboard(self.edu_tenant, today=date(2026, 1, 10))
            opened_sv = next(
                kr
                for driver in opened["drivers"]
                for objective in driver["objectives"]
                for kr in objective["key_results"]
                if kr["id"] == sv_id
            )
            self.assertEqual(opened_sv["status"], "No ritmo")
            self.assertEqual(opened_sv["bar"]["mode"], "ritmo")
            self.assertEqual(opened["summary"]["closing_next_round"], 0)
            before_sv = next(
                kr
                for driver in before["drivers"]
                for objective in driver["objectives"]
                for kr in objective["key_results"]
                if kr["id"] == sv_id
            )
            self.assertEqual(before_sv["status"], "Não começou")
        finally:
            with self.app.app_context():
                for submission_id in created_ids:
                    row = db.session.get(AssessmentSubmission, uuid.UUID(submission_id))
                    if row is not None:
                        db.session.delete(row)
                fresh_ids = [
                    row.id
                    for row in OkrCheckin.query.filter(OkrCheckin.ref_id.in_([item[0] for item in snapshot])).all()
                    if row.id not in previous_checkins
                ]
                for checkin_id in fresh_ids:
                    checkin = db.session.get(OkrCheckin, checkin_id)
                    if checkin is not None:
                        db.session.delete(checkin)
                for (
                    row_id,
                    description,
                    start_value,
                    current_value,
                    target_value,
                    customized,
                    target_customized,
                    baseline_id,
                ) in snapshot:
                    row = db.session.get(OkrKeyResult, row_id)
                    row.description = description
                    row.start_value = start_value
                    row.current_value = current_value
                    row.target_value = target_value
                    row.customized = customized
                    row.target_customized = target_customized
                    row.baseline_submission_id = baseline_id
                db.session.commit()
