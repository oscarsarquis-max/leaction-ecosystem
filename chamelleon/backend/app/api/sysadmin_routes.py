"""Rotas exclusivas do sysadmin — visão consolidada por empresa."""

from flask import Blueprint, current_app, jsonify, request

from app.agents.usage import agents_usage
from app.services.dexter_service import list_suggestions_by_company
from app.core.rbac import ROLE_SYSADMIN, require_auth, require_role
from app.services.sysadmin_kaizen_service import list_kaizen_portfolio
from app.services.sysadmin_organization_service import (
    get_organization_portfolio_detail,
    list_organization_portfolio,
)
from app.services.sysadmin_overview_service import list_companies_overview

sysadmin_bp = Blueprint("sysadmin", __name__)


@sysadmin_bp.get("/companies-overview")
@require_auth
@require_role(ROLE_SYSADMIN)
def companies_overview():
    try:
        companies = list_companies_overview()
        return jsonify({"status": "ok", "companies": companies, "total": len(companies)}), 200
    except Exception:
        return jsonify({"error": "Erro ao montar a visão das empresas."}), 500


@sysadmin_bp.get("/agents-usage")
@require_auth
@require_role(ROLE_SYSADMIN)
def agents_usage_view():
    raw = request.args.get("days", "30")
    try:
        days = int(raw)
    except (TypeError, ValueError):
        days = 30
    try:
        return jsonify(agents_usage(days))
    except Exception as exc:
        current_app.logger.exception("agents-usage: %s", exc)
        return jsonify({"error": "Não foi possível montar o uso dos agentes."}), 500


@sysadmin_bp.get("/dexter-suggestions")
@require_auth
@require_role(ROLE_SYSADMIN)
def dexter_suggestions():
    try:
        companies = list_suggestions_by_company()
        return jsonify({"status": "ok", "companies": companies}), 200
    except Exception:
        current_app.logger.exception("dexter-suggestions")
        return jsonify({"error": "Não foi possível listar as sugestões ao DeXter."}), 500


@sysadmin_bp.get("/kaizen-portfolio")
@require_auth
@require_role(ROLE_SYSADMIN)
def kaizen_portfolio():
    try:
        payload = list_kaizen_portfolio()
        return jsonify({"status": "ok", **payload}), 200
    except Exception:
        return jsonify({"error": "Erro ao montar o portfólio Kaizen."}), 500


@sysadmin_bp.get("/organization-portfolio")
@require_auth
@require_role(ROLE_SYSADMIN)
def organization_portfolio():
    try:
        payload = list_organization_portfolio()
        return jsonify({"status": "ok", **payload}), 200
    except Exception:
        return jsonify({"error": "Erro ao montar o cadastro das empresas."}), 500


@sysadmin_bp.get("/organization-portfolio/<tenant_id>")
@require_auth
@require_role(ROLE_SYSADMIN)
def organization_portfolio_detail(tenant_id):
    try:
        payload = get_organization_portfolio_detail(tenant_id)
    except Exception:
        return jsonify({"error": "Erro ao carregar o cadastro da empresa."}), 500
    if payload is None:
        return jsonify({"error": "Empresa não encontrada."}), 404
    return jsonify({"status": "ok", **payload}), 200
