import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Blueprint, Flask, jsonify, request

from app.api.admin_users_routes import admin_users_bp
from app.api.client_journey_routes import client_journey_bp
from app.api.assessment_routes import assessment_bp
from app.api.auth_routes import auth_bp
from app.api.framework_routes import framework_bp
from app.api.kaizen_routes import kaizen_bp
from app.api.operational_routes import operational_bp
from app.api.organization_routes import organization_bp
from app.api.compliance_routes import compliance_bp
from app.api.questions_routes import questions_bp
from app.api.td_routes import td_bp
from app.api.okr_routes import okr_bp
from app.api.users_routes import users_bp
from app.api.seed_routes import seed_bp
from app.api.sysadmin_routes import sysadmin_bp
from app.api.webhook_routes import webhook_bp
from app.core.gemba_webhook_auth import resolve_gemba_webhook_secret
from app.core.middlewares import load_tenant_context
from app.database.models import db
import app.models.agent_models  # noqa: F401 — registro de uso dos agentes de IA
import app.models.dexter_models  # noqa: F401 — sugestões à DeXter
import app.models.sector_benchmark_models  # noqa: F401 — referência do setor
import app.models.capacity_models  # noqa: F401 — Pool de Talentos / SprintSquad
import app.models.compliance_models  # noqa: F401 — treinamento / ASO / NC
import app.models.kaizen_models  # noqa: F401 — registra tabelas Gemba-Kaizen
import app.models.organization_models  # noqa: F401 — filiais/escritórios/depósitos
import app.models.operational_models  # noqa: F401 — unidades operacionais e relatórios
import app.models.inove_sync_models  # noqa: F401 — cursor e semana do inove4us
import app.models.inove_inbound_models  # noqa: F401 — webhooks recebidos do inove4us
import app.models.okr_models  # noqa: F401 — Planejamento Estratégico (OKR)
import app.models.td_models  # noqa: F401 — Transformação Digital (Plano + Sprints)

BACKEND_DIR = Path(__file__).resolve().parent.parent


def create_app() -> Flask:
    load_dotenv(BACKEND_DIR / ".env")
    load_dotenv(BACKEND_DIR.parent / ".env")

    app = Flask(__name__)
    app.config.from_mapping(
        SQLALCHEMY_DATABASE_URI=os.getenv(
            "DATABASE_URL",
            "postgresql://user:password@localhost:5432/chamelleon",
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        DEBUG=os.getenv("FLASK_DEBUG", "1") == "1",
        GEMBA_WEBHOOK_API_KEY=resolve_gemba_webhook_secret(),
    )

    db.init_app(app)
    _enable_dev_cors(app)
    app.before_request(load_tenant_context)
    app.register_blueprint(admin_users_bp, url_prefix="/api/admin")
    app.register_blueprint(sysadmin_bp, url_prefix="/api/sysadmin")
    app.register_blueprint(client_journey_bp, url_prefix="/api/client")
    app.register_blueprint(assessment_bp, url_prefix="/api/assessment")
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(questions_bp, url_prefix="/api/questions")
    app.register_blueprint(framework_bp, url_prefix="/api/framework")
    app.register_blueprint(kaizen_bp, url_prefix="/api/kaizen")
    app.register_blueprint(operational_bp, url_prefix="/api/operational")
    app.register_blueprint(organization_bp, url_prefix="/api/organization")
    app.register_blueprint(compliance_bp, url_prefix="/api/compliance")
    app.register_blueprint(td_bp, url_prefix="/api/td")
    app.register_blueprint(okr_bp, url_prefix="/api/okr")
    app.register_blueprint(users_bp, url_prefix="/api")
    from app.services.dev_client_seed_service import dev_seed_enabled

    if dev_seed_enabled():
        app.register_blueprint(seed_bp, url_prefix="/api")
    else:
        app.register_blueprint(_closed_seed_blueprint(), url_prefix="/api")
    app.register_blueprint(webhook_bp, url_prefix="/api/webhooks")

    with app.app_context():
        from app.core.startup_lock import startup_migration_lock

        with startup_migration_lock():
            db.create_all()
            _apply_schema_patches()
            from app.services.sector_benchmark import ensure_benchmark_baseline

            ensure_benchmark_baseline()
            from app.core.bootstrap import ensure_published_framework

            ensure_published_framework()
            # OKRs canônicos legado para todo tenant (novos e existentes sem matriz).
            from app.services.okr_service import ensure_canonical_okrs_for_all_tenants

            ensure_canonical_okrs_for_all_tenants()
            from app.services.inove_school_sync import rebuild_gemba_lessons_if_empty

            rebuild_gemba_lessons_if_empty()

    @app.get("/api/health")
    def health_check():
        return jsonify({"status": "ok"}), 200

    @app.cli.command("inove-sync")
    def inove_sync_command():
        """Reprocessa eventos pendentes já recebidos. Não lê o banco do inove4us."""
        import click

        from app.services.inove_inbound_service import process_pending

        summary = process_pending()
        click.echo(" ".join(f"{key}={value}" for key, value in summary.items()))

    return app


def _closed_seed_blueprint():
    """Ocupa as URLs de seed com 404 quando o desenvolvimento não está liberado.

    Sem isto, a rota genérica de CORS em /api/<path> responde 405.
    """
    closed = Blueprint("seed_closed", __name__)

    @closed.route("/seed/mvp", methods=["GET", "POST"])
    @closed.route("/seed/sector-frameworks", methods=["GET", "POST"])
    @closed.route("/seed/telecom", methods=["GET", "POST"])
    @closed.route("/seed/dev-client/<int:stage>", methods=["GET", "POST"])
    def seed_unavailable(stage=None):
        return jsonify({"error": "nao encontrado"}), 404

    seed_unavailable._auth_gate = "dev-seed"
    return closed


def _enable_dev_cors(app: Flask) -> None:
    """Permite chamadas diretas ao backend em desenvolvimento (sem proxy Vite)."""

    @app.after_request
    def add_cors_headers(response):
        if not app.debug:
            return response
        origin = request.headers.get("Origin")
        if origin:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
        else:
            response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = (
            "Content-Type, X-Tenant-ID, X-User-ID, X-Integration-Key, "
            "X-Gemba-Webhook-Key, X-Gemba-Signature, Authorization"
        )
        response.headers["Access-Control-Allow-Methods"] = (
            "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        )
        return response

    @app.route("/api/<path:_path>", methods=["OPTIONS"])
    def cors_preflight(_path: str):
        return "", 204


def _apply_schema_patches() -> None:
    """Aplica alterações incrementais que db.create_all() não cobre em tabelas existentes."""
    from sqlalchemy import inspect, text

    inspector = inspect(db.engine)
    tables = inspector.get_table_names()

    if "td_sprints" in tables:
        from app.core.area_tematica_migration import migrate_sprint_area_tematica

        migrate_sprint_area_tematica()
        inspector = inspect(db.engine)
        tables = inspector.get_table_names()

    if "assessment_responses" in tables:
        cols = {c["name"] for c in inspector.get_columns("assessment_responses")}
        if "submission_id" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE assessment_responses "
                    "ADD COLUMN submission_id UUID "
                    "REFERENCES assessment_submissions(id) ON DELETE CASCADE"
                )
            )
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_assessment_responses_submission_id "
                    "ON assessment_responses (submission_id)"
                )
            )
            db.session.commit()

    if "users" in tables:
        cols = {c["name"] for c in inspector.get_columns("users")}
        if "is_active" not in cols:
            db.session.execute(
                text("ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE")
            )
            db.session.commit()

    if "assessment_submissions" in tables:
        cols = {c["name"] for c in inspector.get_columns("assessment_submissions")}
        if "report_data" not in cols:
            db.session.execute(
                text("ALTER TABLE assessment_submissions ADD COLUMN report_data JSONB")
            )
            db.session.commit()

    if "action_plans" in tables:
        cols = {c["name"] for c in inspector.get_columns("action_plans")}
        if "structured_plan" not in cols:
            db.session.execute(
                text("ALTER TABLE action_plans ADD COLUMN structured_plan JSONB")
            )
            db.session.commit()

    if "assessment_items" in tables:
        cols = {c["name"] for c in inspector.get_columns("assessment_items")}
        if "item_metadata" not in cols:
            db.session.execute(
                text("ALTER TABLE assessment_items ADD COLUMN item_metadata JSONB")
            )
            db.session.commit()
            cols.add("item_metadata")
        if "legacy_id_ques" not in cols:
            db.session.execute(
                text("ALTER TABLE assessment_items ADD COLUMN legacy_id_ques INTEGER")
            )
            db.session.commit()
        if "is_presurvey_item" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE assessment_items "
                    "ADD COLUMN is_presurvey_item BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            db.session.commit()
        if "rubric_grades" not in cols:
            db.session.execute(
                text("ALTER TABLE assessment_items ADD COLUMN rubric_grades JSONB")
            )
            db.session.commit()
        db.session.execute(
            text("ALTER TABLE assessment_items ALTER COLUMN axis TYPE VARCHAR(512)")
        )
        db.session.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "uq_assessment_items_framework_legacy_ques "
                "ON assessment_items (framework_id, legacy_id_ques) "
                "WHERE legacy_id_ques IS NOT NULL"
            )
        )
        db.session.commit()

    if "assessment_submissions" in tables:
        maturity_columns = {
            "pdom_pres": "JSONB",
            "pdim_pres": "JSONB",
            "pgen_pres": "DOUBLE PRECISION",
            "pdom_fut": "JSONB",
            "pdim_fut": "JSONB",
            "pgen_fut": "DOUBLE PRECISION",
            "pdom_gap": "JSONB",
            "pdim_gap": "JSONB",
            "pgen_gap": "DOUBLE PRECISION",
            "pdom_sect_pres": "JSONB",
            "pdim_sect_pres": "JSONB",
            "pgen_sect_pres": "DOUBLE PRECISION",
            "pdom_sect_fut": "JSONB",
            "pdim_sect_fut": "JSONB",
            "pgen_sect_fut": "DOUBLE PRECISION",
            "pdom_sect_gap": "JSONB",
            "pdim_sect_gap": "JSONB",
            "pgen_sect_gap": "DOUBLE PRECISION",
            "matrix_domain_stats": "JSONB",
            "matrix_meta": "JSONB",
            "diagnostic_status": "VARCHAR(32)",
            "evaluated_at": "TIMESTAMP WITH TIME ZONE",
            "conversation_script": "JSONB",
            "catalog_version": "INTEGER",
        }
        cols = {c["name"] for c in inspector.get_columns("assessment_submissions")}
        for col_name, col_type in maturity_columns.items():
            if col_name not in cols:
                db.session.execute(
                    text(f"ALTER TABLE assessment_submissions ADD COLUMN {col_name} {col_type}")
                )
        db.session.commit()

    if "tenants" in tables:
        cols = {c["name"] for c in inspector.get_columns("tenants")}
        tenant_patches = {
            "journey_status": "VARCHAR(32) NOT NULL DEFAULT 'AGUARDANDO CONTEXTO'",
            "has_active_project": "BOOLEAN NOT NULL DEFAULT FALSE",
            "context_data": "JSONB",
        }
        added_benchmark_flag = "include_in_benchmark" not in cols
        if added_benchmark_flag:
            db.session.execute(
                text(
                    "ALTER TABLE tenants ADD COLUMN include_in_benchmark "
                    "BOOLEAN NOT NULL DEFAULT TRUE"
                )
            )
        for col_name, col_def in tenant_patches.items():
            if col_name not in cols:
                db.session.execute(
                    text(f"ALTER TABLE tenants ADD COLUMN {col_name} {col_def}")
                )
        db.session.commit()
        if added_benchmark_flag:
            from app.services.sector_benchmark import mark_demo_tenants_out

            mark_demo_tenants_out()

    if "tenant_users" in tables and "operational_sites" in tables:
        cols = {c["name"] for c in inspector.get_columns("tenant_users")}
        if "operational_site_id" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE tenant_users "
                    "ADD COLUMN operational_site_id UUID "
                    "REFERENCES operational_sites(id) ON DELETE SET NULL"
                )
            )
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_tenant_users_operational_site_id "
                    "ON tenant_users (operational_site_id)"
                )
            )
            db.session.commit()

    # --- Módulo operacional (aditivo, sem DROP/TRUNCATE) ---
    if "operational_sites" in tables:
        cols = {c["name"] for c in inspector.get_columns("operational_sites")}
        site_patches = {
            "satellite_site_id": "VARCHAR(64)",
            "is_active": "BOOLEAN NOT NULL DEFAULT TRUE",
            "location": "VARCHAR(512)",
            "industry_type": "VARCHAR(64) NOT NULL DEFAULT 'Construcao'",
            "manager_id": "UUID",
            "weekly_goals": "JSONB",
        }
        for col_name, col_def in site_patches.items():
            if col_name not in cols:
                db.session.execute(
                    text(f"ALTER TABLE operational_sites ADD COLUMN {col_name} {col_def}")
                )
        if "manager_id" not in cols:
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_operational_sites_manager_id "
                    "ON operational_sites (manager_id)"
                )
            )
        if "satellite_site_id" not in cols:
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_operational_sites_satellite_site_id "
                    "ON operational_sites (satellite_site_id)"
                )
            )
        if "inove_instituicao_id" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE operational_sites "
                    "ADD COLUMN inove_instituicao_id VARCHAR(64)"
                )
            )
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_operational_sites_inove_instituicao_id "
                    "ON operational_sites (inove_instituicao_id)"
                )
            )
        db.session.commit()

    if "daily_execution_reports" in tables:
        cols = {c["name"] for c in inspector.get_columns("daily_execution_reports")}
        report_patches = {
            "operational_site_id": "UUID",
            "gemba_event_id": "UUID",
            "report_date": "DATE",
            "sprint_daily_goal": "TEXT",
            "goal_achieved": "BOOLEAN",
            "impediment_details": "TEXT",
            "mitigation_action": "TEXT",
            "preventive_action": "TEXT",
            "raw_payload": "JSONB",
        }
        for col_name, col_def in report_patches.items():
            if col_name not in cols:
                db.session.execute(
                    text(
                        f"ALTER TABLE daily_execution_reports ADD COLUMN {col_name} {col_def}"
                    )
                )
        db.session.commit()

    if "kaizen_tickets" in tables:
        cols = {c["name"] for c in inspector.get_columns("kaizen_tickets")}
        if "escalated_to_sprint_id" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE kaizen_tickets "
                    "ADD COLUMN escalated_to_sprint_id UUID "
                    "REFERENCES td_sprints(id) ON DELETE SET NULL"
                )
            )
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_kaizen_tickets_escalated_to_sprint_id "
                    "ON kaizen_tickets (escalated_to_sprint_id)"
                )
            )
            db.session.commit()

    if "kaizen_tickets" in tables:
        cols = {c["name"] for c in inspector.get_columns("kaizen_tickets")}
        ticket_patches = {
            "operational_site_id": "UUID REFERENCES operational_sites(id) ON DELETE SET NULL",
            "owner_user_id": "UUID REFERENCES users(id) ON DELETE SET NULL",
            "due_date": "DATE",
            "severity": "VARCHAR(16)",
        }
        for col_name, col_def in ticket_patches.items():
            if col_name not in cols:
                db.session.execute(
                    text(f"ALTER TABLE kaizen_tickets ADD COLUMN {col_name} {col_def}")
                )
        if "operational_site_id" not in cols:
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_kaizen_tickets_operational_site_id "
                    "ON kaizen_tickets (operational_site_id)"
                )
            )
        if "owner_user_id" not in cols:
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_kaizen_tickets_owner_user_id "
                    "ON kaizen_tickets (owner_user_id)"
                )
            )
        if "severity" not in cols:
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_kaizen_tickets_severity "
                    "ON kaizen_tickets (severity)"
                )
            )
        db.session.commit()

    if "gemba_points" in tables:
        point_cols = {c["name"] for c in inspector.get_columns("gemba_points")}
        if "turno" not in point_cols:
            db.session.execute(text("ALTER TABLE gemba_points ADD COLUMN turno VARCHAR(40)"))
            db.session.commit()
        if "restrictions" in tables:
            cols = {c["name"] for c in inspector.get_columns("restrictions")}
            if "gemba_point_id" not in cols:
                db.session.execute(
                    text(
                        "ALTER TABLE restrictions "
                        "ADD COLUMN gemba_point_id UUID "
                        "REFERENCES gemba_points(id) ON DELETE SET NULL"
                    )
                )
                db.session.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_restrictions_gemba_point_id "
                        "ON restrictions (gemba_point_id)"
                    )
                )
                db.session.commit()
        if "kaizen_tickets" in tables:
            cols = {c["name"] for c in inspector.get_columns("kaizen_tickets")}
            if "gemba_point_id" not in cols:
                db.session.execute(
                    text(
                        "ALTER TABLE kaizen_tickets "
                        "ADD COLUMN gemba_point_id UUID "
                        "REFERENCES gemba_points(id) ON DELETE SET NULL"
                    )
                )
                db.session.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_kaizen_tickets_gemba_point_id "
                        "ON kaizen_tickets (gemba_point_id)"
                    )
                )
                db.session.commit()

    if "td_sprints" in tables:
        cols = {c["name"] for c in inspector.get_columns("td_sprints")}
        sprint_patches = {
            "origin_ref_id": "UUID REFERENCES kaizen_tickets(id) ON DELETE SET NULL",
            "current_state_gap": "TEXT",
            "framework_block_id": "UUID REFERENCES framework_blocks(id) ON DELETE SET NULL",
            "framework_deliverable_id": "UUID REFERENCES framework_deliverables(id) ON DELETE SET NULL",
            "gap_fp": "DOUBLE PRECISION",
            "linked_kr_id": "UUID REFERENCES okr_key_results(id) ON DELETE SET NULL",
        }
        for col_name, col_def in sprint_patches.items():
            if col_name not in cols:
                db.session.execute(
                    text(f"ALTER TABLE td_sprints ADD COLUMN {col_name} {col_def}")
                )
        if "origin_ref_id" not in cols:
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_td_sprints_origin_ref_id "
                    "ON td_sprints (origin_ref_id)"
                )
            )
        if "linked_kr_id" not in cols:
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_td_sprints_linked_kr_id "
                    "ON td_sprints (linked_kr_id)"
                )
            )
        db.session.execute(
            text("ALTER TABLE td_sprints DROP CONSTRAINT IF EXISTS td_sprints_origin_ref_id_fkey")
        )
        db.session.commit()

    if "dexter_suggestions" in tables:
        cols = {c["name"] for c in inspector.get_columns("dexter_suggestions")}
        suggestion_patches = {
            "decided_by": "UUID",
            "decided_at": "TIMESTAMPTZ",
            "discard_reason": "TEXT",
            "sprint_id": "UUID",
        }
        for col_name, col_def in suggestion_patches.items():
            if col_name not in cols:
                db.session.execute(
                    text(f"ALTER TABLE dexter_suggestions ADD COLUMN {col_name} {col_def}")
                )
        db.session.execute(
            text(
                "ALTER TABLE dexter_suggestions DROP CONSTRAINT IF EXISTS ck_dexter_suggestions_status"
            )
        )
        db.session.execute(
            text(
                "ALTER TABLE dexter_suggestions ADD CONSTRAINT ck_dexter_suggestions_status "
                "CHECK (status IN ('nova', 'analisada', 'virou_desafio', 'transformada', 'descartada'))"
            )
        )
        db.session.commit()

    if "professionals" in tables:
        cols = {c["name"] for c in inspector.get_columns("professionals")}
        prof_patches = {
            "email": "VARCHAR(255)",
            "observations": "TEXT",
            "user_id": "UUID REFERENCES users(id) ON DELETE SET NULL",
            "school_function": "VARCHAR(64)",
        }
        for col_name, col_def in prof_patches.items():
            if col_name not in cols:
                db.session.execute(
                    text(f"ALTER TABLE professionals ADD COLUMN {col_name} {col_def}")
                )
        if "user_id" not in cols:
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_professionals_user_id "
                    "ON professionals (user_id)"
                )
            )
        if "email" not in cols:
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_professionals_email "
                    "ON professionals (email)"
                )
            )
        # Unique (tenant_id, email) — parcial para emails não-nulos
        db.session.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_professionals_tenant_email "
                "ON professionals (tenant_id, lower(email)) "
                "WHERE email IS NOT NULL"
            )
        )
        db.session.commit()
        from app.core.professional_role_catalog import migrate_education_school_functions

        migrate_education_school_functions()

    # Filial/escritório/depósito → vínculo opcional em unidades operacionais
    if "operational_sites" in tables and "organizational_units" in tables:
        cols = {c["name"] for c in inspector.get_columns("operational_sites")}
        if "organizational_unit_id" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE operational_sites "
                    "ADD COLUMN organizational_unit_id UUID "
                    "REFERENCES organizational_units(id) ON DELETE SET NULL"
                )
            )
            db.session.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_operational_sites_organizational_unit_id "
                    "ON operational_sites (organizational_unit_id)"
                )
            )
            db.session.commit()

    # Conformidade: rubrica operacional pode exceder 16 chars (ex.: Absenteismo)
    if "non_conformities" in tables:
        cols = {c["name"]: c for c in inspector.get_columns("non_conformities")}
        cat = cols.get("category")
        if cat is not None:
            col_type = str(cat.get("type") or "")
            if "VARCHAR(16)" in col_type.upper() or "CHARACTER VARYING(16)" in col_type.upper():
                db.session.execute(
                    text("ALTER TABLE non_conformities ALTER COLUMN category TYPE VARCHAR(64)")
                )
                db.session.commit()
        if "owner_source" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE non_conformities "
                    "ADD COLUMN owner_source VARCHAR(16) NOT NULL DEFAULT 'Herdado'"
                )
            )
            db.session.commit()

    _patch_okr_framework_columns(tables)


def _patch_okr_framework_columns(tables: list[str]) -> None:
    """Colunas da matriz de OKR nascida do framework e o histórico de check-ins."""
    from sqlalchemy import inspect, text

    inspector = inspect(db.engine)

    known: dict[str, set[str]] = {}

    def _columns(table: str) -> set[str]:
        if table not in known:
            known[table] = {c["name"] for c in inspector.get_columns(table)}
        return known[table]

    def _add(table: str, column: str, ddl: str) -> bool:
        if table not in tables or column in _columns(table):
            return False
        db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))
        _columns(table).add(column)
        return True

    added_settings = _add("tenants", "settings", "settings JSONB")
    _add("okr_drivers", "dimension_key", "dimension_key VARCHAR(16)")
    _add("okr_drivers", "origin", "origin VARCHAR(16) NOT NULL DEFAULT 'manual'")
    _add("okr_drivers", "customized", "customized BOOLEAN NOT NULL DEFAULT false")
    _add("okr_objectives", "owner_name", "owner_name VARCHAR(255)")
    _add("okr_objectives", "customized", "customized BOOLEAN NOT NULL DEFAULT false")
    _add("okr_key_results", "kr_type", "kr_type VARCHAR(16) NOT NULL DEFAULT 'manual'")
    _add("okr_key_results", "measurement_source", "measurement_source VARCHAR(32)")
    added_metric = _add("okr_key_results", "metric_key", "metric_key VARCHAR(64)")
    _add("okr_key_results", "domain_key", "domain_key VARCHAR(32)")
    _add("okr_key_results", "framework_block_id", "framework_block_id UUID")
    _add("okr_key_results", "start_value", "start_value DOUBLE PRECISION")
    _add("okr_key_results", "owner_name", "owner_name VARCHAR(255)")
    _add("okr_key_results", "origin", "origin VARCHAR(16) NOT NULL DEFAULT 'manual'")
    _add("okr_key_results", "customized", "customized BOOLEAN NOT NULL DEFAULT false")
    added_target = _add(
        "okr_key_results",
        "target_customized",
        "target_customized BOOLEAN NOT NULL DEFAULT false",
    )
    added_baseline = _add(
        "okr_key_results",
        "baseline_submission_id",
        "baseline_submission_id UUID",
    )
    if added_target:
        from app.services.okr_maturity import suggested_maturity_target

        rows = db.session.execute(
            text(
                """
                SELECT id, start_value, target_value
                FROM okr_key_results
                WHERE kr_type = 'maturidade' AND start_value IS NOT NULL
                """
            )
        ).mappings()
        for row in rows:
            suggested = suggested_maturity_target(float(row["start_value"]))
            if round(float(row["target_value"]), 1) != suggested:
                db.session.execute(
                    text("UPDATE okr_key_results SET target_customized = true WHERE id = :id"),
                    {"id": row["id"]},
                )
    if added_baseline and "assessment_submissions" in tables:
        db.session.execute(
            text(
                """
                UPDATE okr_key_results AS kr
                SET baseline_submission_id = latest.id
                FROM (
                    SELECT DISTINCT ON (tenant_id) id, tenant_id
                    FROM assessment_submissions
                    WHERE status = 'completed'
                    ORDER BY tenant_id, created_at DESC
                ) AS latest
                WHERE kr.tenant_id = latest.tenant_id
                  AND kr.kr_type = 'maturidade'
                  AND kr.start_value IS NOT NULL
                  AND kr.baseline_submission_id IS NULL
                """
            )
        )
    if added_settings or added_target or added_baseline or added_metric:
        db.session.commit()

    if "okr_checkins" not in tables:
        db.session.execute(
            text(
                """
                CREATE TABLE okr_checkins (
                    id UUID PRIMARY KEY,
                    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
                    kind VARCHAR(8) NOT NULL,
                    ref_id UUID NOT NULL,
                    value DOUBLE PRECISION NOT NULL,
                    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    source VARCHAR(32)
                )
                """
            )
        )
        db.session.execute(
            text("CREATE INDEX IF NOT EXISTS ix_okr_checkins_tenant_id ON okr_checkins (tenant_id)")
        )
        db.session.execute(
            text("CREATE INDEX IF NOT EXISTS ix_okr_checkins_ref_id ON okr_checkins (ref_id)")
        )
        db.session.commit()

    if "weekly_commitments" in tables:
        cols = {c["name"] for c in inspector.get_columns("weekly_commitments")}
        commitment_patches = {
            "responsible_professional_id": "UUID",
            "responsible_name": "VARCHAR(160)",
            "non_completion_cause": "VARCHAR(40)",
            "non_completion_note": "VARCHAR(240)",
        }
        for col_name, col_type in commitment_patches.items():
            if col_name not in cols:
                db.session.execute(
                    text(f"ALTER TABLE weekly_commitments ADD COLUMN {col_name} {col_type}")
                )
        db.session.commit()
        fresh = inspect(db.engine)
        already_linked = any(
            "responsible_professional_id" in (fk.get("constrained_columns") or [])
            for fk in fresh.get_foreign_keys("weekly_commitments")
        )
        if not already_linked and "professionals" in tables:
            db.session.execute(
                text(
                    "ALTER TABLE weekly_commitments "
                    "ADD CONSTRAINT fk_weekly_commitments_professional "
                    "FOREIGN KEY (responsible_professional_id) "
                    "REFERENCES professionals(id) ON DELETE SET NULL"
                )
            )
            db.session.commit()

    from app.data.catalog_fixes.sv_domains_2026_12 import lock_education_catalog

    lock_education_catalog()
