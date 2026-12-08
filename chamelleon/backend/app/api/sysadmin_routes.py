"""Rotas exclusivas do sysadmin — visão consolidada por empresa."""

from flask import Blueprint, jsonify

from app.core.rbac import ROLE_SYSADMIN, require_auth, require_role
from app.services.sysadmin_kaizen_service import list_kaizen_portfolio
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
