"""Rotas da jornada do cliente — contexto, contrato, estado (PanelDX)."""

import logging

from flask import Blueprint, g, jsonify, request

logger = logging.getLogger(__name__)

from app.core.middlewares import require_tenant_context, require_tenant_membership
from app.database.models import TenantUser
from app.core.rbac.constants import ROLE_CONSULTOR, ROLE_LED, ROLE_SYSADMIN
from app.core.rbac.decorators import require_auth, require_role
from app.services.client_journey_service import (
    activate_project,
    get_journey_for_tenant,
    get_organization_profile,
    save_client_context,
    update_organization_profile,
)
from app.services.school_profile_service import (
    disconnect_school,
    get_school_profile,
    update_school_profile,
)
from app.services.transformation_team_service import get_transformation_team
from app.services.cockpit_service import build_cockpit
from app.services.dexter_service import create_suggestion, list_my_suggestions, today_for_tenant

client_journey_bp = Blueprint("client_journey", __name__)


@client_journey_bp.get("/journey")
@require_tenant_membership
@require_auth
def get_journey():
    try:
        payload = get_journey_for_tenant(g.tenant_id)
        return jsonify({"status": "ok", "journey": payload}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


@client_journey_bp.put("/context")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_SYSADMIN)
def update_context():
    payload = request.get_json(silent=True) or {}
    try:
        journey = save_client_context(g.tenant_id, payload)
        return jsonify({"status": "ok", "journey": journey}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@client_journey_bp.post("/activate-project")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_SYSADMIN)
def post_activate_project():
    """Ativa o projeto (contratação) — equivalente ActionHub / hasActiveProject."""
    try:
        journey = activate_project(g.tenant_id)
        return jsonify({"status": "ok", "journey": journey}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@client_journey_bp.get("/organization-profile")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_SYSADMIN)
def get_organization_profile_route():
    try:
        return jsonify({"status": "ok", "profile": get_organization_profile(g.tenant_id)}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


@client_journey_bp.put("/organization-profile")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_SYSADMIN)
def update_organization_profile_route():
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(
            {"status": "ok", "profile": update_organization_profile(g.tenant_id, payload)}
        ), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@client_journey_bp.get("/school-profile")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_SYSADMIN)
def get_school_profile_route():
    try:
        return jsonify({"status": "ok", **get_school_profile(g.tenant_id)}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


@client_journey_bp.put("/school-profile")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_SYSADMIN)
def update_school_profile_route():
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify({"status": "ok", **update_school_profile(g.tenant_id, payload)}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@client_journey_bp.post("/school-profile/disconnect")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_SYSADMIN)
def disconnect_school_route():
    try:
        return jsonify({"status": "ok", **disconnect_school(g.tenant_id)}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@client_journey_bp.get("/transformation-team")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_SYSADMIN)
def get_transformation_team_route():
    try:
        return jsonify({"status": "ok", **get_transformation_team(g.tenant_id)}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


@client_journey_bp.post("/transformation-team/<professional_id>/invite")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_SYSADMIN)
def resend_transformation_invite(professional_id):
    from app.services.password_invite_service import resend_team_invite

    try:
        sent = resend_team_invite(g.tenant_id, professional_id)
        return jsonify(
            {
                "status": "ok",
                "sent": bool(sent),
                "message": "Convite reenviado. O link anterior deixou de valer.",
            }
        ), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        logger.exception("Falha ao reenviar convite do time")
        return jsonify({"error": "Não foi possível reenviar o convite."}), 500


@client_journey_bp.get("/cockpit")
@require_tenant_context
@require_auth
@require_role(ROLE_LED, ROLE_CONSULTOR, ROLE_SYSADMIN)
def get_cockpit():
    if g.system_role != ROLE_SYSADMIN:
        member = TenantUser.query.filter_by(
            tenant_id=g.tenant_id, user_id=g.user_id
        ).first()
        if member is None:
            return jsonify(
                {"error": "Acesso negado para o seu perfil.", "code": "forbidden"}
            ), 403
    return jsonify({"status": "ok", "cockpit": build_cockpit(g.tenant_id)}), 200


@client_journey_bp.get("/cockpit/cell/<dimension_key>/<domain_key>")
@require_tenant_context
@require_auth
@require_role(ROLE_LED, ROLE_CONSULTOR, ROLE_SYSADMIN)
def get_cockpit_cell(dimension_key: str, domain_key: str):
    if g.system_role != ROLE_SYSADMIN:
        member = TenantUser.query.filter_by(
            tenant_id=g.tenant_id, user_id=g.user_id
        ).first()
        if member is None:
            return jsonify(
                {"error": "Acesso negado para o seu perfil.", "code": "forbidden"}
            ), 403
    from app.services.cockpit_school import cell_detail

    return jsonify(
        {"status": "ok", "cell": cell_detail(g.tenant_id, dimension_key, domain_key)}
    ), 200


def _deny_if_not_member():
    if g.system_role == ROLE_SYSADMIN:
        return None
    member = TenantUser.query.filter_by(tenant_id=g.tenant_id, user_id=g.user_id).first()
    if member is None:
        return jsonify({"error": "Acesso negado para o seu perfil.", "code": "forbidden"}), 403
    return None


@client_journey_bp.get("/dexter/today")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_CONSULTOR, ROLE_SYSADMIN)
def get_dexter_today():
    denied = _deny_if_not_member()
    if denied is not None:
        return denied
    payload = today_for_tenant(g.tenant_id)
    return jsonify({"status": "ok", **payload}), 200


@client_journey_bp.get("/dexter/suggestions")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_CONSULTOR, ROLE_SYSADMIN)
def get_dexter_suggestions():
    denied = _deny_if_not_member()
    if denied is not None:
        return denied
    return jsonify(
        {"status": "ok", "suggestions": list_my_suggestions(g.tenant_id, g.user_id), "plan": None}
    ), 200


@client_journey_bp.post("/dexter/suggestions")
@require_tenant_membership
@require_auth
@require_role(ROLE_LED, ROLE_CONSULTOR, ROLE_SYSADMIN)
def post_dexter_suggestion():
    denied = _deny_if_not_member()
    if denied is not None:
        return denied
    payload = request.get_json(silent=True) or {}
    try:
        row = create_suggestion(g.tenant_id, g.user_id, payload.get("text"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(
        {
            "status": "ok",
            "message": "Recebido. A DeXter vai analisar sua sugestão.",
            "suggestion": row.to_dict(),
            "suggestions": list_my_suggestions(g.tenant_id, g.user_id),
        }
    ), 201


@client_journey_bp.get("/school-week")
@require_tenant_context
@require_auth
@require_role(ROLE_LED, ROLE_CONSULTOR, ROLE_SYSADMIN)
def get_school_week():
    denied = _deny_if_not_member()
    if denied is not None:
        return denied
    from app.services.school_week_service import build_school_week

    try:
        payload = build_school_week(
            g.tenant_id,
            week=request.args.get("week"),
            site_id=request.args.get("site_id"),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"status": "ok", "week": payload}), 200


@client_journey_bp.post("/school-week/challenge")
@require_tenant_context
@require_auth
@require_role(ROLE_LED, ROLE_CONSULTOR, ROLE_SYSADMIN)
def post_school_week_challenge():
    denied = _deny_if_not_member()
    if denied is not None:
        return denied
    from app.services.school_week_service import challenge_from_cause

    payload = request.get_json(silent=True) or {}
    try:
        created = challenge_from_cause(g.tenant_id, payload.get("cause"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(created), 201
