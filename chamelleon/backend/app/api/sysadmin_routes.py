"""Rotas exclusivas do sysadmin — visão consolidada por empresa."""

import uuid

from flask import Blueprint, current_app, g, jsonify, request

from app.agents.usage import agents_usage
from app.services.dexter_service import list_suggestions_by_company
from app.core.rbac import ROLE_SYSADMIN, require_auth, require_role
from app.services.sysadmin_kaizen_service import list_kaizen_portfolio
from app.services.sysadmin_organization_service import (
    connect_school_to_inove,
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
        return jsonify({"error": "Não foi possível listar as sugestões à DeXter."}), 500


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


@sysadmin_bp.put("/sites/<site_id>/inove")
@require_auth
@require_role(ROLE_SYSADMIN)
def connect_inove_site(site_id):
    body = request.get_json(silent=True) or {}
    try:
        school = connect_school_to_inove(site_id, body.get("inove_instituicao_id"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        return jsonify({"error": "Erro ao conectar a escola ao inove4us."}), 500
    if school is None:
        return jsonify({"error": "Escola não encontrada."}), 404
    return jsonify({"status": "ok", "school": school}), 200


def _uuid_or_none(value) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


@sysadmin_bp.put("/companies/<tenant_id>/benchmark")
@require_auth
@require_role(ROLE_SYSADMIN)
def company_benchmark_flag(tenant_id):
    from app.services.sector_benchmark import set_include_in_benchmark

    body = request.get_json(silent=True) or {}
    parsed = _uuid_or_none(tenant_id)
    if parsed is None or "include_in_benchmark" not in body:
        return jsonify({"error": "Informe a empresa e se ela entra na referência."}), 400
    try:
        payload = set_include_in_benchmark(parsed, bool(body.get("include_in_benchmark")))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404
    except Exception:
        current_app.logger.exception("company benchmark flag")
        return jsonify({"error": "Não foi possível atualizar a empresa."}), 500
    return jsonify({"status": "ok", **payload}), 200


@sysadmin_bp.get("/sector-benchmark")
@require_auth
@require_role(ROLE_SYSADMIN)
def sector_benchmark():
    from app.services.sector_benchmark import sector_benchmark_view

    framework_id = (request.args.get("framework_id") or "educacao-v1").strip()
    try:
        return jsonify({"status": "ok", **sector_benchmark_view(framework_id)}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404
    except Exception:
        current_app.logger.exception("sector benchmark")
        return jsonify({"error": "Não foi possível montar a referência do setor."}), 500


@sysadmin_bp.post("/sector-benchmark/recalculate")
@require_auth
@require_role(ROLE_SYSADMIN)
def sector_benchmark_recalculate():
    from app.services.sector_benchmark import recalculate_framework, sector_benchmark_view

    body = request.get_json(silent=True) or {}
    framework_id = (body.get("framework_id") or "educacao-v1").strip()
    try:
        result = recalculate_framework(framework_id, trigger="manual", commit=True)
        view = sector_benchmark_view(framework_id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        current_app.logger.exception("sector benchmark recalculate")
        return jsonify({"error": "Não foi possível recalcular a referência."}), 500
    return jsonify({"status": "ok", "recalculate": result, **view}), 200


@sysadmin_bp.post("/sector-benchmark/priors")
@require_auth
@require_role(ROLE_SYSADMIN)
def sector_benchmark_prior():
    from app.services.sector_benchmark import add_prior

    body = request.get_json(silent=True) or {}
    domain = body.get("domain_key")
    domain_key = None if domain in (None, "", "dimensao") else str(domain)
    try:
        payload = add_prior(
            str(body.get("framework_id") or "").strip(),
            str(body.get("dimension_key") or "").strip(),
            domain_key,
            float(body.get("low")),
            float(body.get("high")),
            int(body.get("weight_k") or 5),
            body.get("note"),
            _uuid_or_none(getattr(g, "user_id", None)),
        )
    except (TypeError, ValueError) as exc:
        return jsonify({"error": str(exc) or "Ajuste inválido."}), 400
    except Exception:
        current_app.logger.exception("sector benchmark prior")
        return jsonify({"error": "Não foi possível registrar o ajuste."}), 500
    return jsonify({"status": "ok", **payload}), 201


@sysadmin_bp.post("/sector-benchmark/restore")
@require_auth
@require_role(ROLE_SYSADMIN)
def sector_benchmark_restore():
    from app.services.sector_benchmark import restore_prior

    body = request.get_json(silent=True) or {}
    domain = body.get("domain_key")
    domain_key = None if domain in (None, "", "dimensao") else str(domain)
    try:
        payload = restore_prior(
            str(body.get("framework_id") or "").strip(),
            str(body.get("dimension_key") or "").strip(),
            domain_key,
            _uuid_or_none(getattr(g, "user_id", None)),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        current_app.logger.exception("sector benchmark restore")
        return jsonify({"error": "Não foi possível voltar ao original."}), 500
    return jsonify({"status": "ok", **payload}), 201
