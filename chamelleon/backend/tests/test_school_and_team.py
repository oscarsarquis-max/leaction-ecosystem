"""Escola e time da transformação. Construção fica no cadastro e no Meu Time."""

from __future__ import annotations

import unittest
import uuid
from datetime import date, timedelta
from unittest.mock import patch

from app import create_app
from app.core.professional_role_catalog import migrate_education_school_functions
from app.core.rbac.constants import ROLE_EXECUTOR, ROLE_LED, ROLE_SYSADMIN
from app.database.models import Framework, PasswordInvite, Tenant, TenantFramework, TenantUser, User, db
from app.models.capacity_models import PROFESSIONAL_LICENSE_LIMIT, Professional, SprintSquad
from app.models.inove_inbound_models import InoveInboundEvent
from app.models.inove_sync_models import GembaLesson
from app.models.kaizen_models import GembaPoint
from app.models.operational_models import OperationalSite
from app.models.organization_models import OrganizationalUnit
from app.models.td_models import TdKanbanStage, TdPlan, TdSprint
from app.services.capacity_service import CapacityService, LicenseLimitError
from app.services.cockpit_school import build_school_blocks
from app.services.school_profile_service import get_school_profile, update_school_profile
from app.services.transformation_team_service import get_transformation_team


class SchoolAndTeamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()
        suffix = uuid.uuid4().hex[:8]
        cls.suffix = suffix
        cls.edu = uuid.uuid4()
        cls.work = uuid.uuid4()
        cls.lead = uuid.uuid4()
        cls.executor = uuid.uuid4()
        cls.admin = uuid.uuid4()
        cls.edu_fw = f"p62-edu-{suffix}"
        cls.work_fw = f"p62-obra-{suffix}"
        cls.site = uuid.uuid4()
        cls.work_site = uuid.uuid4()
        cls.point = uuid.uuid4()
        cls.institution = f"inst-{suffix}"
        with cls.app.app_context():
            db.session.add_all(
                [
                    Tenant(id=cls.edu, name=f"Escola {suffix}"),
                    Tenant(id=cls.work, name=f"Obra {suffix}"),
                    User(id=cls.lead, name="Gestora", email=f"p62-lead-{suffix}@example.com"),
                    User(id=cls.executor, name="Executor", email=f"p62-exec-{suffix}@example.com"),
                    User(id=cls.admin, name="Admin", email=f"p62-admin-{suffix}@example.com"),
                    Framework(id=cls.edu_fw, name="Educação v1", industry="Educacao", is_active=True),
                    Framework(id=cls.work_fw, name="Construção", industry="Construcao", is_active=True),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    TenantUser(tenant_id=cls.edu, user_id=cls.lead, role=ROLE_LED),
                    TenantUser(tenant_id=cls.edu, user_id=cls.executor, role=ROLE_EXECUTOR),
                    TenantUser(tenant_id=cls.edu, user_id=cls.admin, role=ROLE_SYSADMIN),
                    TenantUser(tenant_id=cls.work, user_id=cls.lead, role=ROLE_LED),
                    TenantFramework(tenant_id=cls.edu, framework_id=cls.edu_fw, status="active"),
                    TenantFramework(tenant_id=cls.work, framework_id=cls.work_fw, status="active"),
                    OperationalSite(
                        id=cls.site,
                        tenant_id=cls.edu,
                        name="Unidade Centro",
                        location="Rua das Flores, 10",
                        industry_type="Educacao",
                        inove_instituicao_id=cls.institution,
                    ),
                    OperationalSite(
                        id=cls.work_site,
                        tenant_id=cls.work,
                        name="Canteiro Norte",
                        industry_type="Construcao",
                    ),
                    OrganizationalUnit(tenant_id=cls.edu, name="Mantenedora", unit_type="Filial"),
                    Professional(
                        tenant_id=cls.edu,
                        name="Ana",
                        email=f"ana-{suffix}@example.com",
                        role="Professor",
                    ),
                    Professional(
                        tenant_id=cls.work,
                        name="Carlos",
                        email=f"carlos-{suffix}@example.com",
                        role="Dev",
                    ),
                ]
            )
            db.session.flush()
            db.session.add(
                GembaPoint(
                    id=cls.point,
                    tenant_id=cls.edu,
                    operational_site_id=cls.site,
                    kind="turma",
                    name="1ª série EM",
                    external_key=f"turma-{suffix}",
                    turno="Manhã",
                )
            )
            db.session.flush()
            today = date.today()
            for index, teacher in enumerate(["Ana Ribeiro"] * 6 + ["Bea Luz"] * 2):
                db.session.add(
                    GembaLesson(
                        tenant_id=cls.edu,
                        gemba_point_id=cls.point,
                        external_lesson_id=f"aula-{suffix}-{index}",
                        lesson_date=today - timedelta(days=1),
                        teacher_name=teacher,
                        status="realizado",
                        active_method=index < 4,
                        occurrence_type="atraso" if index < 3 else None,
                    )
                )
            db.session.add(
                InoveInboundEvent(
                    jti=f"jti-{suffix}",
                    event_type="LESSON_COMPLETED",
                    instituicao_id=cls.institution,
                    idempotency_key=f"key-{suffix}",
                    payload={
                        "turma_nome": "1ª série EM",
                        "professor_nome": "Ana Ribeiro",
                        "instituicao_nome": "Colégio Horizonte",
                    },
                    status="processado",
                )
            )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.rollback()
            SprintSquad.query.filter(SprintSquad.tenant_id.in_([cls.edu, cls.work])).delete(
                synchronize_session=False
            )
            TdSprint.query.filter(TdSprint.tenant_id.in_([cls.edu, cls.work])).delete(
                synchronize_session=False
            )
            TdPlan.query.filter(TdPlan.tenant_id.in_([cls.edu, cls.work])).delete(
                synchronize_session=False
            )
            GembaLesson.query.filter_by(tenant_id=cls.edu).delete(synchronize_session=False)
            GembaPoint.query.filter_by(tenant_id=cls.edu).delete(synchronize_session=False)
            InoveInboundEvent.query.filter_by(instituicao_id=cls.institution).delete(
                synchronize_session=False
            )
            Professional.query.filter(Professional.tenant_id.in_([cls.edu, cls.work])).delete(
                synchronize_session=False
            )
            OrganizationalUnit.query.filter_by(tenant_id=cls.edu).delete(synchronize_session=False)
            OperationalSite.query.filter(OperationalSite.id.in_([cls.site, cls.work_site])).delete(
                synchronize_session=False
            )
            TenantFramework.query.filter(
                TenantFramework.tenant_id.in_([cls.edu, cls.work])
            ).delete(synchronize_session=False)
            Framework.query.filter(Framework.id.in_([cls.edu_fw, cls.work_fw])).delete(
                synchronize_session=False
            )
            TenantUser.query.filter(TenantUser.user_id.in_([cls.lead, cls.executor, cls.admin])).delete(
                synchronize_session=False
            )
            User.query.filter(User.id.in_([cls.lead, cls.executor, cls.admin])).delete(
                synchronize_session=False
            )
            extra_users = User.query.filter(User.email.ilike(f"%p62-lic-{cls.suffix}%")).all()
            extra_ids = [user.id for user in extra_users]
            if extra_ids:
                PasswordInvite.query.filter(PasswordInvite.user_id.in_(extra_ids)).delete(
                    synchronize_session=False
                )
            for user in extra_users:
                TenantUser.query.filter_by(user_id=user.id).delete(synchronize_session=False)
                db.session.delete(user)
            Tenant.query.filter(Tenant.id.in_([cls.edu, cls.work])).delete(synchronize_session=False)
            db.session.commit()

    def _headers(self, user_id, tenant_id):
        return {"X-User-ID": str(user_id), "X-Tenant-ID": str(tenant_id)}

    def test_screen_follows_gemba(self):
        with self.app.app_context():
            school = get_school_profile(self.edu)
            work = get_school_profile(self.work)
            team = get_transformation_team(self.edu)
            crew = get_transformation_team(self.work)
        self.assertEqual(school["screen"], "school")
        self.assertEqual(school["planning_view"], "semana_escola")
        self.assertEqual(work["screen"], "organization")
        self.assertNotIn("classes", work)
        self.assertEqual(team["screen"], "team")
        self.assertEqual(crew["screen"], "professionals")

    def test_school_name_only_for_lead_and_sysadmin(self):
        denied = self.client.put(
            "/api/client/school-profile",
            json={"name": "Não pode"},
            headers=self._headers(self.executor, self.edu),
        )
        self.assertEqual(denied.status_code, 403)
        renamed = self.client.put(
            "/api/client/school-profile",
            json={"name": "Escola Renomeada", "network": "Rede Horizonte", "stages": "Fundamental e Médio", "student_count": 420},
            headers=self._headers(self.lead, self.edu),
        )
        self.assertEqual(renamed.status_code, 200)
        body = renamed.get_json()
        self.assertEqual(body["school"]["name"], "Escola Renomeada")
        self.assertEqual(body["school"]["network"], "Rede Horizonte")
        self.assertEqual(body["school"]["student_count"], 420)
        admin = self.client.put(
            "/api/client/school-profile",
            json={"name": f"Escola {self.suffix}"},
            headers=self._headers(self.admin, self.edu),
        )
        self.assertEqual(admin.status_code, 200)

    def test_classes_aggregate_thirty_days_and_reference_teacher(self):
        with self.app.app_context():
            profile = get_school_profile(self.edu)
        row = profile["classes"][0]
        self.assertEqual(row["reference_teacher"], "Ana Ribeiro")
        self.assertEqual(row["shift"], "Manhã")
        self.assertEqual(row["stage"], "Ensino Médio")
        self.assertEqual(row["lessons_given_pct"], 100)
        self.assertEqual(row["active_method_pct"], 50)
        self.assertEqual(row["occurrences"], 3)
        self.assertEqual(row["status"], "Atenção")
        self.assertIn(str(self.point), row["href"])
        self.assertEqual(profile["organizational_units_hidden"], 1)
        self.assertEqual(profile["units"][0]["name"], "Unidade Centro")
        self.assertNotIn("Mantenedora", [unit["name"] for unit in profile["units"]])
        event = profile["events"][0]
        self.assertEqual(event["class_name"], "1ª série EM")
        self.assertNotIn("professor_nome", event)
        self.assertNotIn("Ana Ribeiro", str(event))
        self.assertEqual(profile["connection"]["institution_name"], "Colégio Horizonte")
        self.assertEqual(profile["connection"]["lessons_received_30d"], 8)
        with self.app.app_context():
            update_school_profile(self.edu, {"inove_institution_name": "Nome digitado pela gestora"})
            named = get_school_profile(self.edu)
        self.assertEqual(named["connection"]["institution_name"], "Nome digitado pela gestora")

    def test_migration_splits_role_and_school_function(self):
        with self.app.app_context():
            moved = migrate_education_school_functions()
            ana = Professional.query.filter_by(tenant_id=self.edu, name="Ana").one()
            carlos = Professional.query.filter_by(tenant_id=self.work, name="Carlos").one()
            self.assertEqual(moved, 1)
            self.assertEqual(ana.role, "Dev")
            self.assertEqual(ana.school_function, "Professor")
            self.assertEqual(carlos.role, "Dev")
            self.assertIsNone(carlos.school_function)
            team = get_transformation_team(self.edu)
            person = next(item for item in team["people"] if item["name"] == "Ana")
            self.assertEqual(person["role_label"], "Executor")
            self.assertEqual(person["school_function_label"], "Professor")
            self.assertIn(person["status"], {"Livre", "Alocada", "Sobrecarregada"})
            blocks = build_school_blocks(self.edu)
            self.assertEqual(blocks["team"]["title"], "Time da transformação")
            self.assertEqual(blocks["team"]["roles"][0]["role"], "Executor")
            work = build_school_blocks(self.work)
            self.assertEqual(work["team"]["title"], "Equipe e alocação")
            self.assertEqual(work["team"]["roles"][0]["role"], "Dev")

    def test_license_limit_and_allocation(self):
        with self.app.app_context():
            plan = TdPlan(tenant_id=self.edu, is_active=True)
            db.session.add(plan)
            db.session.flush()
            ana = Professional.query.filter_by(tenant_id=self.edu, name="Ana").one()
            helper = Professional(
                tenant_id=self.edu,
                name="Bruno",
                email=f"bruno-{self.suffix}@example.com",
                role="Dev",
                school_function="Coordenacao",
            )
            db.session.add(helper)
            db.session.flush()
            for index in range(3):
                sprint = TdSprint(
                    tenant_id=self.edu,
                    plan_id=plan.id,
                    title=f"Desafio {index}",
                    paneldx_domain="ds",
                    kanban_stage=TdKanbanStage.PLANEJADA.value,
                    origin_type="kaizen_emergent" if index == 0 else "baseline",
                )
                db.session.add(sprint)
                db.session.flush()
                db.session.add(
                    SprintSquad(tenant_id=self.edu, sprint_id=sprint.id, po_id=ana.id, sm_id=helper.id)
                )
            lonely = TdSprint(
                tenant_id=self.edu,
                plan_id=plan.id,
                title="Sem squad",
                paneldx_domain="ds",
                kanban_stage=TdKanbanStage.PLANEJADA.value,
            )
            db.session.add(lonely)
            db.session.commit()
            team = get_transformation_team(self.edu)
            ana_row = next(person for person in team["people"] if person["name"] == "Ana")
            bruno_row = next(person for person in team["people"] if person["name"] == "Bruno")
            self.assertEqual(ana_row["status"], "Sobrecarregada")
            self.assertEqual(bruno_row["status"], "Sobrecarregada")
            self.assertIn("Gemba", [item["origin"] for item in ana_row["challenges"]])
            self.assertEqual(team["indicators"][-1]["value"], 1)
        with self.app.test_request_context(headers=self._headers(self.lead, self.edu)):
            from app.core.middlewares import load_tenant_context

            load_tenant_context()
            service = CapacityService()
            with patch("app.services.password_invite_service.send_password_invite", return_value=True):
                created = []
                room = PROFESSIONAL_LICENSE_LIMIT - service.count_active_professionals()
                for index in range(room):
                    created.append(
                        service.create_professional(
                            {
                                "name": f"Licença {index}",
                                "email": f"p62-lic-{self.suffix}-{index}@example.com",
                                "role": "Dev",
                                "school_function": "Professor",
                                "system_role": "squad_member",
                            }
                        )
                    )
                with self.assertRaises(LicenseLimitError):
                    service.create_professional(
                        {
                            "name": "Além do plano",
                            "email": f"p62-lic-{self.suffix}-extra@example.com",
                            "role": "Dev",
                            "system_role": "squad_member",
                        }
                    )
            usage = service.get_license_usage()
            self.assertTrue(usage["at_limit"])
            self.assertEqual(usage["used"], usage["limit"])
        with self.app.app_context():
            SprintSquad.query.filter_by(tenant_id=self.edu).delete(synchronize_session=False)
            TdSprint.query.filter_by(tenant_id=self.edu).delete(synchronize_session=False)
            TdPlan.query.filter_by(tenant_id=self.edu).delete(synchronize_session=False)
            db.session.commit()


if __name__ == "__main__":
    unittest.main()
