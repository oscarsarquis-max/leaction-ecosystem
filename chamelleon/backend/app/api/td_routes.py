"""API REST do módulo Transformação Digital Inteligente (PanelDX)."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.core.middlewares import require_tenant_context
from app.core.rbac import (
    ROLE_CONSULTOR,
    ROLE_LED,
    ROLE_SYSADMIN,
    require_auth,
    require_role,
)
from app.services.desafios_service import (
    accept_value_copy,
    analyze_kaizen,
    assert_drag,
    board_for_tenant,
    challenge_detail,
    conclude_challenge,
    create_challenge,
    discard_suggestion,
    move_challenge,
    place_on_board,
    plan_board_for_tenant,
    propose_value_copy,
    start_challenge,
    transform_suggestion,
)
from app.services.td_service import TdService

td_bp = Blueprint("td", __name__)

_TD_ROLES = (ROLE_LED, ROLE_CONSULTOR, ROLE_SYSADMIN)


@td_bp.get("/readiness-status")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def readiness_status():
    try:
        status = TdService().get_readiness_status()
        return jsonify({"status": "ok", **status}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao verificar prontidão para o plano de TD."}), 500


@td_bp.get("/plan")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def get_plan():
    try:
        plan = TdService().get_active_plan(include_sprints=True)
        return jsonify({"status": "ok", "plan": plan}), 200
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao carregar o plano de TD."}), 500


@td_bp.post("/plan")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def create_or_update_plan():
    payload = request.get_json(silent=True) or {}
    try:
        plan = TdService().create_or_update_plan(payload)
        return (
            jsonify(
                {
                    "status": "ok",
                    "plan": plan.to_dict(include_sprints=True),
                    "message": "Plano de TD salvo.",
                }
            ),
            200,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao salvar o plano de TD."}), 500


@td_bp.put("/plan")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def update_plan():
    return create_or_update_plan()


@td_bp.get("/genesis-status")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def genesis_status():
    """Polling da Gênese IA — espelho PanelDX genese-status."""
    try:
        from app.core.journey_constants import JOURNEY_CONCLUIDO, JOURNEY_ERRO_IA
        from app.database.models import Tenant, db
        from flask import g

        from app.services.client_journey_service import build_journey_payload

        tenant = db.session.get(Tenant, g.tenant_id)
        if not tenant:
            return jsonify({"error": "Tenant não encontrado."}), 404

        journey = build_journey_payload(tenant)
        status_ia = (journey.get("status_ia") or "").strip().upper()
        ctx = tenant.context_data or {}
        fase_atual = str(ctx.get("_genesis_phase") or "").strip()
        achados = ctx.get("_genesis_findings") if isinstance(ctx.get("_genesis_findings"), list) else []

        service = TdService()
        plan = service.get_active_plan(include_sprints=True)
        sprints = (plan or {}).get("sprints") or []
        total_sprints = len(sprints)
        tem_sprints = total_sprints > 0
        plano_pronto = status_ia == JOURNEY_CONCLUIDO and tem_sprints
        em_processamento = status_ia in ("PENDENTE", "PROCESSANDO")

        return (
            jsonify(
                {
                    "status_ia": status_ia,
                    "fase_atual": fase_atual,
                    "achados": achados,
                    "tem_sprints": tem_sprints,
                    "total_sprints": total_sprints,
                    "plano_pronto": plano_pronto,
                    "em_processamento": em_processamento,
                    "erro": status_ia == JOURNEY_ERRO_IA,
                }
            ),
            200,
        )
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao consultar status da Gênese."}), 500


@td_bp.post("/plan/generate")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def generate_plan():
    """Gênese TD sob comando do usuário — avança PENDENTE → PROCESSANDO → CONCLUIDO."""
    payload = request.get_json(silent=True) or {}
    force = bool(payload.get("force", True))
    try:
        from app.services.td_genesis_service import TdGenesisService

        result = TdGenesisService().generate_plan(force=force)
        return jsonify({"status": "ok", **result}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 502
    except Exception:
        return jsonify({"error": "Erro ao gerar o plano de Transformação Digital."}), 500


@td_bp.get("/sprints")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def list_sprints():
    """
    Lista sprints do plano ativo.
    Filtros: ``?kanban_stage=Backlog`` ou ``?board=1`` (apenas colunas do Kanban).
    """
    try:
        service = TdService()
        board_flag = request.args.get("board", "").strip().lower() in ("1", "true", "yes")
        if board_flag or request.args.get("kanban", "").strip() in ("1", "true", "yes"):
            board = service.list_kanban()
            return jsonify({"status": "ok", "kanban": board}), 200

        stage = request.args.get("kanban_stage", "").strip() or None
        plan_id = request.args.get("plan_id", "").strip() or None
        sprints = service.list_sprints(kanban_stage=stage, plan_id=plan_id)
        return jsonify({"status": "ok", "sprints": sprints, "total": len(sprints)}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao listar sprints de TD."}), 500


@td_bp.post("/sprints")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def create_sprint():
    payload = request.get_json(silent=True) or {}
    try:
        sprint = TdService().create_sprint(payload)
        return jsonify({"status": "ok", "sprint": sprint.to_dict()}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao criar sprint de TD."}), 500


@td_bp.put("/sprints/<sprint_id>")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def update_sprint(sprint_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        sprint = TdService().update_sprint(sprint_id, payload)
        return jsonify({"status": "ok", "sprint": sprint.to_dict()}), 200
    except ValueError as exc:
        msg = str(exc)
        status = 404 if "não encontrada" in msg.lower() else 400
        return jsonify({"error": msg}), status
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao atualizar sprint de TD."}), 500


@td_bp.post("/sprints/<sprint_id>/modulador")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def avaliar_modulador_sprint(sprint_id: str):
    """Agente Modulador — audita evidência vs DoD (padrão PanelDX)."""
    payload = request.get_json(silent=True) or {}
    evidencia = str(payload.get("evidencia") or "").strip()
    try:
        from app.services.td_modulador_service import TdModuladorService

        result = TdModuladorService().evaluate(sprint_id, evidencia)
        return jsonify({"status": "ok", **result}), 200
    except ValueError as exc:
        msg = str(exc)
        code = 404 if "não encontrada" in msg.lower() else 400
        return jsonify({"error": msg}), code
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 502
    except Exception:
        return jsonify({"error": "Erro ao avaliar evidência no Modulador."}), 500


@td_bp.post("/sprints/<sprint_id>/promote-planning")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def promote_sprint_planning(sprint_id: str):
    """Promove sprint do Backlog (Plano Geral) para Planejadas no Kanban."""
    try:
        sprint = TdService().promote_sprint_to_planning(sprint_id)
        return (
            jsonify(
                {
                    "status": "ok",
                    "sprint": sprint.to_dict(),
                    "message": "Sprint promovida para Planejadas no Kanban.",
                }
            ),
            200,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao promover sprint para planejamento."}), 500


# ── Capacity Planning: Equipe + Sprint Squad ───────────────────────────


@td_bp.get("/professional-roles")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def list_professional_roles():
    from app.services.capacity_service import CapacityService

    try:
        service = CapacityService()
        return jsonify(
            {
                "status": "ok",
                "roles": service.list_role_catalog(),
                "school_functions": service.list_school_functions(),
            }
        ), 200
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao carregar catálogo de papéis."}), 500


@td_bp.get("/professionals")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def list_professionals():
    from app.services.capacity_service import CapacityService

    active_only = str(request.args.get("active") or "").lower() in ("1", "true", "yes")
    try:
        service = CapacityService()
        items = service.list_professionals(active_only=active_only)
        return (
            jsonify(
                {
                    "status": "ok",
                    "professionals": items,
                    "licenses": service.get_license_usage(),
                }
            ),
            200,
        )
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao listar profissionais."}), 500


@td_bp.post("/professionals")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def create_professional():
    from app.services.capacity_service import CapacityService, LicenseLimitError

    payload = request.get_json(silent=True) or {}
    try:
        service = CapacityService()
        professional = service.create_professional(payload)
        return (
            jsonify(
                {
                    "status": "ok",
                    "professional": professional.to_dict(),
                    "licenses": service.get_license_usage(),
                    "message": (
                        "Profissional registrado. O acesso foi enviado para o e-mail informado."
                    ),
                }
            ),
            201,
        )
    except LicenseLimitError as exc:
        return (
            jsonify(
                {
                    "error": str(exc),
                    "code": exc.code,
                    "used": exc.used,
                    "limit": exc.limit,
                }
            ),
            402,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao criar profissional."}), 500


@td_bp.put("/professionals/<professional_id>")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def update_professional(professional_id: str):
    from app.services.capacity_service import CapacityService, LicenseLimitError

    payload = request.get_json(silent=True) or {}
    try:
        service = CapacityService()
        professional = service.update_professional(professional_id, payload)
        return (
            jsonify(
                {
                    "status": "ok",
                    "professional": professional.to_dict(),
                    "licenses": service.get_license_usage(),
                }
            ),
            200,
        )
    except LicenseLimitError as exc:
        return (
            jsonify(
                {
                    "error": str(exc),
                    "code": exc.code,
                    "used": exc.used,
                    "limit": exc.limit,
                }
            ),
            402,
        )
    except ValueError as exc:
        msg = str(exc)
        status = 404 if "não encontrado" in msg.lower() else 400
        return jsonify({"error": msg}), status
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao atualizar profissional."}), 500


@td_bp.delete("/professionals/<professional_id>")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def delete_professional(professional_id: str):
    from app.services.capacity_service import CapacityService

    try:
        service = CapacityService()
        professional = service.delete_professional(professional_id)
        return (
            jsonify(
                {
                    "status": "ok",
                    "professional": professional.to_dict(),
                    "licenses": service.get_license_usage(),
                }
            ),
            200,
        )
    except ValueError as exc:
        msg = str(exc)
        status = 404 if "não encontrado" in msg.lower() else 400
        return jsonify({"error": msg}), status
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao desativar profissional."}), 500


@td_bp.get("/sprints/<sprint_id>/squad")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def get_sprint_squad(sprint_id: str):
    from app.services.capacity_service import CapacityService

    try:
        squad = CapacityService().get_squad(sprint_id)
        return jsonify({"status": "ok", "squad": squad.to_dict() if squad else None}), 200
    except ValueError as exc:
        msg = str(exc)
        status = 404 if "não encontrada" in msg.lower() else 400
        return jsonify({"error": msg}), status
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao obter Squad da sprint."}), 500


@td_bp.post("/sprints/<sprint_id>/squad")
@td_bp.put("/sprints/<sprint_id>/squad")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def upsert_sprint_squad(sprint_id: str):
    """Monta/atualiza a Task Force 1:1 da sprint (regras de capacity)."""
    from app.services.capacity_service import CapacityService

    payload = request.get_json(silent=True) or {}
    try:
        squad = CapacityService().upsert_squad(sprint_id, payload)
        return jsonify({"status": "ok", "squad": squad.to_dict()}), 200
    except ValueError as exc:
        msg = str(exc)
        status = 404 if "não encontrada" in msg.lower() or "não encontrado" in msg.lower() else 400
        return jsonify({"error": msg, "code": "CAPACITY_RULE"}), status
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao salvar Squad da sprint."}), 500


def _td_value_error(exc: ValueError):
    msg = str(exc)
    lowered = msg.lower()
    status = 404 if "não encontrad" in lowered else 400
    return jsonify({"error": msg}), status


@td_bp.get("/blocos")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def list_blocos():
    try:
        blocos = TdService().list_blocos()
        return jsonify({"status": "ok", "blocos": blocos}), 200
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao listar blocos da taxonomia."}), 500


@td_bp.get("/sprints/<sprint_id>/atividades")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def list_sprint_atividades(sprint_id: str):
    try:
        atividades = TdService().list_atividades(sprint_id)
        return jsonify({"status": "ok", "atividades": atividades}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao listar atividades da sprint."}), 500


@td_bp.post("/sprints/<sprint_id>/atividades")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def create_sprint_atividade(sprint_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        atividade = TdService().create_atividade(sprint_id, payload)
        return jsonify({"status": "ok", "atividade": atividade.to_dict()}), 201
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao criar atividade."}), 500


@td_bp.put("/atividades/<atividade_id>")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def update_atividade(atividade_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        atividade = TdService().update_atividade(atividade_id, payload)
        return jsonify({"status": "ok", "atividade": atividade.to_dict()}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao atualizar atividade."}), 500


@td_bp.get("/key-results/<kr_id>/atividades")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def list_kr_atividades(kr_id: str):
    try:
        atividades = TdService().list_atividades_do_kr(kr_id)
        return jsonify({"status": "ok", "atividades": atividades}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao listar atividades do Key Result."}), 500


@td_bp.get("/desafios")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def get_desafios():
    try:
        return jsonify({"status": "ok", **board_for_tenant()}), 200
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao abrir as iniciativas."}), 500


@td_bp.get("/desafios/badge")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def get_desafios_badge():
    try:
        board = board_for_tenant()
        return jsonify({"status": "ok", "count": board["badge"]}), 200
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"status": "ok", "count": 0}), 200


@td_bp.post("/desafios")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def post_desafio():
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify({"status": "ok", **create_challenge(payload)}), 201
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.post("/desafios/sugestoes/<suggestion_id>/transformar")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def post_transformar_sugestao(suggestion_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify({"status": "ok", **transform_suggestion(suggestion_id, payload)}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.post("/desafios/sugestoes/<suggestion_id>/descartar")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def post_descartar_sugestao(suggestion_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify({"status": "ok", **discard_suggestion(suggestion_id, payload)}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.post("/desafios/<sprint_id>/mover")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def post_mover_desafio(sprint_id: str):
    payload = request.get_json(silent=True) or {}
    target = str(payload.get("target") or "").strip()
    try:
        if payload.get("kind") == "suggestion":
            assert_drag("suggestion", "sugestoes", target)
        return jsonify({
            "status": "ok",
            **move_challenge(
                sprint_id,
                target,
                confirm=bool(payload.get("confirm")),
                reason=str(payload.get("reason") or ""),
            ),
        }), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.post("/desafios/<sprint_id>/comecar")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def post_comecar_desafio(sprint_id: str):
    try:
        return jsonify({"status": "ok", **start_challenge(sprint_id)}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.post("/desafios/<sprint_id>/concluir")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def post_concluir_desafio(sprint_id: str):
    try:
        payload = request.get_json(silent=True) or {}
        return jsonify({"status": "ok", **conclude_challenge(sprint_id, reason=str(payload.get("reason") or ""))}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.get("/desafios/<sprint_id>")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def get_desafio(sprint_id: str):
    try:
        return jsonify({"status": "ok", **challenge_detail(sprint_id)}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.post("/desafios/<card_id>/analisar")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def post_analisar_kaizen(card_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify({"status": "ok", **analyze_kaizen(card_id, payload)}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.post("/desafios/<sprint_id>/quadro")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def post_quadro_desafio(sprint_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify({"status": "ok", **place_on_board(sprint_id, bool(payload.get("on_board")))}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.post("/desafios/<sprint_id>/proposta")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def post_proposta_valor(sprint_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify({"status": "ok", **propose_value_copy(sprint_id, again=bool(payload.get("again")))}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.post("/desafios/<sprint_id>/aceitar-proposta")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def post_aceitar_proposta(sprint_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify({"status": "ok", **accept_value_copy(sprint_id, payload)}), 200
    except ValueError as exc:
        return _td_value_error(exc)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403


@td_bp.get("/plan/trajetoria")
@require_tenant_context
@require_auth
@require_role(*_TD_ROLES)
def get_plan_trajetoria():
    try:
        return jsonify({"status": "ok", **plan_board_for_tenant()}), 200
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except Exception:
        return jsonify({"error": "Erro ao abrir o plano da trajetória."}), 500
