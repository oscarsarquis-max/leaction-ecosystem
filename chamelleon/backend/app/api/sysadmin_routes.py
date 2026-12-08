"""Rotas exclusivas do sysadmin — visão consolidada por empresa."""

from flask import Blueprint, jsonify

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
