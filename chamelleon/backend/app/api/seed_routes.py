"""Rotas de seed para popular o banco com dados de desenvolvimento."""

import uuid

from flask import Blueprint, jsonify, request
from werkzeug.security import generate_password_hash

from app.core.dev_users import (
    DEV_FRAMEWORK_CONSTRUCAO_ID,
    DEV_FRAMEWORK_TELECOM_ID,
    DEV_TEAM_TENANT_ID,
    EMAIL_EXECUTOR_TEST,
    EMAIL_LEAD_CONSTRUCAO,
    EMAIL_LEAD_TEST,
    EMAIL_SYSADMIN,
)
from app.database.models import (
    AssessmentItem,
    Framework,
    LeadAccess,
    MaturityLevel,
    Tenant,
    TenantFramework,
    TenantUser,
    User,
    db,
)

seed_bp = Blueprint("seed", __name__)
seed_bp._auth_gate = "dev-seed"

TELECOM_FRAMEWORK_ID = "telecom-v1"
_SECRET_RESPONSE_KEYS = {
    "password",
    "senha",
    "access_code",
    "dev_access_code",
    "credentials_hint",
    "codigo",
    "credential",
}
_CREDENTIALS_NOTE = (
    "A credencial de desenvolvimento fica no ambiente local, nas variáveis "
    "CHAMELLEON_SYSADMIN_PASSWORD, CHAMELLEON_EXECUTOR_PASSWORD, "
    "CHAMELLEON_DEV_LEAD_ACCESS_CODE e CHAMELLEON_DEV_LEAD_CONSTRUCAO_CODE."
)


def _seed_blocked():
    from app.services.dev_client_seed_service import seed_environment_allowed

    if seed_environment_allowed():
        return None
    return jsonify({"error": "nao encontrado"}), 404


@seed_bp.before_request
def _seed_route_requires_dev():
    return _seed_blocked()


def _without_secrets(value):
    if isinstance(value, dict):
        return {
            key: _without_secrets(item)
            for key, item in value.items()
            if key not in _SECRET_RESPONSE_KEYS
        }
    if isinstance(value, list):
        return [_without_secrets(item) for item in value]
    return value


def _account_status(emails: list[str]) -> list[dict]:
    existing = {
        row.email
        for row in User.query.filter(User.email.in_([email.lower() for email in emails])).all()
    }
    return [
        {
            "email": email,
            "status": "atualizada" if email.lower() in existing else "criada",
        }
        for email in emails
    ]


def _ensure_membership(tenant_id: uuid.UUID, user_id: uuid.UUID, role: str) -> None:
    membership = TenantUser.query.filter_by(tenant_id=tenant_id, user_id=user_id).first()
    if not membership:
        db.session.add(TenantUser(tenant_id=tenant_id, user_id=user_id, role=role))
    elif membership.role != role:
        membership.role = role


def _upsert_user(
    user_id: uuid.UUID,
    name: str,
    email: str,
    *,
    password: str | None = None,
) -> User:
    email = email.lower().strip()
    user = db.session.get(User, user_id)
    if not user:
        user = User(id=user_id, name=name, email=email)
        db.session.add(user)
    else:
        user.name = name
        user.email = email
    if password:
        user.password_hash = generate_password_hash(password)
    return user


def _ensure_tenant_framework(tenant_id: uuid.UUID, framework_id: str) -> Framework:
    framework = db.session.get(Framework, framework_id)
    if not framework:
        framework = Framework.query.filter_by(is_active=True).order_by(Framework.id.asc()).first()
    if not framework:
        raise ValueError("Nenhum framework publicado. Execute o Estúdio de Criação primeiro.")

    link = TenantFramework.query.filter_by(
        tenant_id=tenant_id, framework_id=framework.id, status="active"
    ).first()
    if not link:
        db.session.add(
            TenantFramework(
                tenant_id=tenant_id,
                framework_id=framework.id,
                status="active",
            )
        )
    return framework


def _ensure_lead_access(tenant_id: uuid.UUID, user_id: uuid.UUID, access_code: str) -> None:
    record = LeadAccess.query.filter_by(tenant_id=tenant_id, user_id=user_id).first()
    if not record:
        db.session.add(
            LeadAccess(
                tenant_id=tenant_id,
                user_id=user_id,
                access_code=access_code,
            )
        )
    else:
        record.access_code = access_code


@seed_bp.post("/seed/mvp")
def seed_mvp_context():
    """Cria tenants, utilizadores demo e vinculos com frameworks setoriais (telecom + engenharia)."""
    from app.services.dev_client_seed_service import ensure_demo_accounts

    blocked = _seed_blocked()
    if blocked:
        return blocked

    accounts = _account_status(
        [EMAIL_SYSADMIN, EMAIL_LEAD_TEST, EMAIL_LEAD_CONSTRUCAO, EMAIL_EXECUTOR_TEST]
    )
    try:
        construcao_fw = ensure_demo_accounts(sector="construcao")
        telecom_fw = ensure_demo_accounts(sector="telecom")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    db.session.commit()

    return jsonify(
        {
            "status": "ok",
            "tenant_id": str(DEV_TEAM_TENANT_ID),
            "frameworks": {
                "telecom": telecom_fw.id,
                "construcao": construcao_fw.id,
            },
            "accounts": accounts,
            "credentials": _CREDENTIALS_NOTE,
            "message": "Utilizadores demo prontos (padrao: construcao civil).",
        }
    ), 200


@seed_bp.post("/seed/sector-frameworks")
def seed_sector_frameworks():
    """Importa bundles JSON dos frameworks telecom e construcao civil."""
    import os

    from app.services.framework_bundle_service import import_framework_bundle, load_framework_bundle_file

    blocked = _seed_blocked()
    if blocked:
        return blocked

    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    bundle_dir = os.path.join(repo_root, "infra", "data", "bundles")
    candidates = []
    for framework_id in (DEV_FRAMEWORK_TELECOM_ID, DEV_FRAMEWORK_CONSTRUCAO_ID):
        for suffix in (".json.gz", ".json"):
            path = os.path.join(bundle_dir, f"{framework_id}{suffix}")
            if os.path.isfile(path):
                candidates.append(path)
                break

    if not candidates:
        return jsonify(
            {
                "error": "Bundles nao encontrados.",
                "expected_dir": bundle_dir,
                "hint": "Rode backend/scripts/export_framework_bundle.py localmente.",
            }
        ), 400

    imported = []
    for path in candidates:
        bundle = load_framework_bundle_file(path)
        result = import_framework_bundle(bundle, replace=True)
        imported.append(result)

    for framework_id in (DEV_FRAMEWORK_TELECOM_ID, DEV_FRAMEWORK_CONSTRUCAO_ID):
        fw = db.session.get(Framework, framework_id)
        if fw:
            fw.is_active = True

    db.session.commit()
    return jsonify({"status": "ok", "imported": imported}), 200


@seed_bp.post("/seed/telecom")
def seed_telecom_framework():
    blocked = _seed_blocked()
    if blocked:
        return blocked

    existing = Framework.query.get(TELECOM_FRAMEWORK_ID)
    if existing:
        return jsonify(
            {
                "status": "ok",
                "message": "Framework Telecom já existia.",
                "framework_id": TELECOM_FRAMEWORK_ID,
            }
        ), 200

    framework = Framework(
        id=TELECOM_FRAMEWORK_ID,
        name="Framework de Maturidade — Telecomunicações",
        industry="Telecommunications",
        version="1.0",
        rules_metadata={
            "scale_min": 1,
            "scale_max": 5,
            "axis_weights": {
                "Infraestrutura de Rede": 0.35,
                "Experiência do Cliente": 0.35,
                "Governança Operacional": 0.30,
            },
        },
        is_active=True,
    )

    maturity_levels = [
        MaturityLevel(
            framework_id=TELECOM_FRAMEWORK_ID,
            level=1,
            name="Reativo",
            description="Processos ad hoc; baixa visibilidade de indicadores.",
        ),
        MaturityLevel(
            framework_id=TELECOM_FRAMEWORK_ID,
            level=2,
            name="Estruturado",
            description="Práticas básicas documentadas; métricas parciais.",
        ),
        MaturityLevel(
            framework_id=TELECOM_FRAMEWORK_ID,
            level=3,
            name="Gerenciado",
            description="Operação monitorada com melhoria contínua iniciada.",
        ),
        MaturityLevel(
            framework_id=TELECOM_FRAMEWORK_ID,
            level=4,
            name="Otimizado",
            description="Alta maturidade; decisões orientadas por dados e automação.",
        ),
    ]

    assessment_items = [
        AssessmentItem(
            framework_id=TELECOM_FRAMEWORK_ID,
            axis="Infraestrutura de Rede",
            question_text="Como a operadora monitora a qualidade da rede em tempo real?",
            question_type="multiple_choice",
            options=[
                {"text": "Não há monitoramento estruturado", "weight": 1},
                {"text": "Monitoramento manual e reativo", "weight": 2},
                {"text": "Dashboards com alertas automáticos", "weight": 4},
                {"text": "Observabilidade preditiva com IA", "weight": 5},
            ],
        ),
        AssessmentItem(
            framework_id=TELECOM_FRAMEWORK_ID,
            axis="Experiência do Cliente",
            question_text="Qual o nível de integração dos canais de atendimento (app, call center, loja)?",
            question_type="multiple_choice",
            options=[
                {"text": "Canais isolados sem histórico compartilhado", "weight": 1},
                {"text": "Integração parcial entre canais", "weight": 3},
                {"text": "Jornada omnichannel com contexto unificado", "weight": 5},
            ],
        ),
        AssessmentItem(
            framework_id=TELECOM_FRAMEWORK_ID,
            axis="Governança Operacional",
            question_text="Com que frequência a empresa revisa SLAs e indicadores operacionais?",
            question_type="multiple_choice",
            options=[
                {"text": "Raramente ou nunca", "weight": 1},
                {"text": "Revisão trimestral", "weight": 2},
                {"text": "Revisão mensal com plano de ação", "weight": 4},
                {"text": "Revisão semanal com governança executiva", "weight": 5},
            ],
        ),
    ]

    db.session.add(framework)
    db.session.add_all(maturity_levels)
    db.session.add_all(assessment_items)
    db.session.commit()

    return jsonify(
        {
            "status": "ok",
            "message": "Framework Telecom criado com sucesso.",
            "framework_id": TELECOM_FRAMEWORK_ID,
            "maturity_levels": len(maturity_levels),
            "assessment_items": len(assessment_items),
        }
    ), 200


@seed_bp.post("/seed/dev-client/<int:stage>")
def seed_dev_client_stage(stage: int):
    """
    Posiciona o lead demo (engenharia@paneldx.com.br por padrao) em um estagio do funil.

    1 — sem questionário | 2 — rascunho completo | 3 — diagnóstico + dashboard
    """
    from app.services.dev_client_seed_service import (
        STAGE_LABELS,
        apply_dev_client_stage,
    )

    blocked = _seed_blocked()
    if blocked:
        return blocked

    if stage not in STAGE_LABELS:
        return jsonify({"error": "Estágio inválido. Use 1, 2 ou 3."}), 400

    body = request.get_json(silent=True) or {}
    framework_id = body.get("framework_id")
    sector = body.get("sector")
    email = (body.get("email") or "").strip().lower() or None

    try:
        if email:
            from app.services.dev_client_seed_service import apply_dev_client_stage_for_email

            payload = apply_dev_client_stage_for_email(stage, email)
        else:
            payload = apply_dev_client_stage(stage, framework_id=framework_id, sector=sector)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 403

    public = _without_secrets(payload)
    lead_email = public.get("lead_email")
    return jsonify(
        {
            "status": "ok",
            "message": f"Lead demo posicionado no estágio {stage}.",
            **public,
            "accounts": (
                [{"email": lead_email, "status": "atualizada"}] if lead_email else []
            ),
            "credentials": _CREDENTIALS_NOTE,
        }
    ), 200


for _seed_view in (
    seed_mvp_context,
    seed_sector_frameworks,
    seed_telecom_framework,
    seed_dev_client_stage,
):
    _seed_view._auth_gate = "dev-seed"
