"""Ponte Chamelleon: assinatura, payload mínimo, falha suave e tempo da chamada."""

from __future__ import annotations

import inspect
import os
import time
from unittest.mock import patch

import jwt

os.environ["CHAMELLEON_BRIDGE_ENABLED"] = "false"
os.environ.pop("CHAMELLEON_B2C_SHARED_SECRET", None)

from chamelleon_outbound import (
    _only_allowed,
    bridge_enabled,
    dispatch_now,
    notify_agenda,
    notify_daily,
    sign_bridge_jwt,
    webhook_url,
)


def _enable():
    os.environ["CHAMELLEON_BRIDGE_ENABLED"] = "true"
    os.environ["CHAMELLEON_B2C_SHARED_SECRET"] = "segredo-de-teste"
    os.environ["CHAMELLEON_WEBHOOK_URL"] = "http://127.0.0.1:9/api/webhooks/inove4us"


def test_desligado_por_padrao_nao_envia():
    os.environ["CHAMELLEON_BRIDGE_ENABLED"] = "false"
    os.environ["CHAMELLEON_B2C_SHARED_SECRET"] = "segredo-de-teste"
    assert bridge_enabled() is False
    with patch("chamelleon_outbound.requests.post") as post:
        result = notify_daily(_user(), _aula(), created=True)
    assert result["skipped"] is True
    post.assert_not_called()


def test_sem_segredo_nao_envia():
    os.environ["CHAMELLEON_BRIDGE_ENABLED"] = "true"
    os.environ["CHAMELLEON_B2C_SHARED_SECRET"] = ""
    assert bridge_enabled() is False
    with patch("chamelleon_outbound.requests.post") as post:
        result = notify_daily(_user(), _aula(), created=True)
    assert result["skipped"] is True
    post.assert_not_called()


def test_sem_instituicao_nao_envia():
    _enable()
    user = _user()
    user["instituicao_b2b_id"] = ""
    with patch("chamelleon_outbound.requests.post") as post:
        result = notify_daily(user, _aula(), created=True)
    assert result["skipped"] is True
    post.assert_not_called()


def test_claims_e_url():
    _enable()
    os.environ.pop("CHAMELLEON_WEBHOOK_URL", None)
    os.environ["INOVE4US_ENV"] = "production"
    assert webhook_url() == "https://chamelleon.com.br/api/webhooks/inove4us"
    os.environ["INOVE4US_ENV"] = ""
    assert webhook_url() == "http://127.0.0.1:5010/api/webhooks/inove4us"
    os.environ["CHAMELLEON_WEBHOOK_URL"] = "http://127.0.0.1:9/api/webhooks/inove4us"
    token = sign_bridge_jwt(event_type="LESSON_PLANNED", payload=_aula_payload())
    claims = jwt.decode(
        token,
        "segredo-de-teste",
        algorithms=["HS256"],
        audience="chamelleon",
        issuer="inove4us",
    )
    assert claims["iss"] == "inove4us"
    assert claims["aud"] == "chamelleon"
    assert claims["event_type"] == "LESSON_PLANNED"
    assert claims["jti"]
    assert claims["exp"] - claims["iat"] == 600


def test_payload_sem_campos_proibidos():
    dirty = _aula_payload()
    dirty.update(
        {
            "aluno_nome": "Ana",
            "pei": "texto",
            "relato_sala": "a sala",
            "tema_aula": "conteúdo",
            "ocorrencia_nota": "nota livre",
            "objetivo": "objetivo",
        }
    )
    clean = _only_allowed(dirty)
    for forbidden in ("aluno_nome", "pei", "relato_sala", "tema_aula", "ocorrencia_nota", "objetivo"):
        assert forbidden not in clean
    assert clean["ocorrencia_tipo"] == "interrompida"
    assert clean["metodologia_ativa"] == "sim"


def test_falha_de_rede_timeout_e_500_nao_sobem():
    _enable()
    import requests

    with patch("chamelleon_outbound.requests.post", side_effect=requests.Timeout("lento")):
        assert dispatch_now("LESSON_COMPLETED", _aula_payload())["ok"] is False
    with patch("chamelleon_outbound.requests.post", side_effect=requests.ConnectionError("fora")):
        assert dispatch_now("LESSON_COMPLETED", _aula_payload())["ok"] is False
    response = type("R", (), {"status_code": 500})()
    with patch("chamelleon_outbound.requests.post", return_value=response):
        result = dispatch_now("LESSON_COMPLETED", _aula_payload())
    assert result["ok"] is False
    assert result["status_code"] == 500


def test_a_rota_nao_espera_o_envio():
    _enable()

    def lento(*_args, **_kwargs):
        time.sleep(2)
        return type("R", (), {"status_code": 200})()

    with patch("chamelleon_outbound.requests.post", side_effect=lento):
        started = time.perf_counter()
        first = notify_daily(_user(), _aula(), created=True)
        second = notify_agenda(_user(), {"id_evento": 9, "status": "realizado", "data_evento": "2026-12-10"})
        elapsed = time.perf_counter() - started
    assert first["queued"] is True
    assert second["queued"] is True
    assert elapsed < 0.5


def test_chamada_fica_depois_do_school_e_nao_altera_o_retorno():
    import routes.daily_routes as daily
    import agenda_routes as agenda

    planejar = inspect.getsource(daily.planejar_aula)
    atualizar = inspect.getsource(daily.atualizar_aula)
    encerrar = inspect.getsource(daily.encerrar_aula)
    assert planejar.index("_push_daily_to_school") < planejar.index("notify_daily")
    assert atualizar.index("_push_daily_to_school") < atualizar.index("notify_daily")
    assert '"success": True, "aula": _serialize(row)' in encerrar
    assert encerrar.index("notify_daily") < encerrar.index('return jsonify({"success": True, "aula": _serialize(row)})')
    concluir = inspect.getsource(agenda.concluir_aula)
    assert concluir.index("dispatch_lesson_record_sync") < concluir.index("notify_agenda")
    assert '"school_sync": school_sync' in concluir


def _user():
    return {"id_clie": 7, "nome_clie": "Professora", "instituicao_b2b_id": "inst-1"}


def _aula():
    return {
        "id": 3,
        "id_evento_agenda": 11,
        "status": "planejado",
        "data_planejada": "2026-12-10",
        "turma_nome": "6A",
        "turma_id": 4,
        "turno": "manha",
        "disciplina_nome": "Geografia",
        "dinamica_ativa_id": "mapa",
        "ocorrencia_tipo": "",
        "aluno_nome": "não pode sair",
        "tema_aula": "não pode sair",
    }


def _aula_payload():
    return {
        "instituicao_id": "inst-1",
        "id_aula": 3,
        "id_evento": 11,
        "data": "2026-12-10",
        "semana_referencia": "2026-12-07",
        "turma_nome": "6A",
        "turma_id": 4,
        "turno": "manha",
        "disciplina_nome": "Geografia",
        "status": "realizado",
        "metodologia_ativa": "sim",
        "metodologia_nome": "mapa",
        "ocorrencia_tipo": "interrompida",
        "professor_id": 7,
        "professor_nome": "Professora",
    }


if __name__ == "__main__":
    test_desligado_por_padrao_nao_envia()
    test_sem_segredo_nao_envia()
    test_sem_instituicao_nao_envia()
    test_claims_e_url()
    test_payload_sem_campos_proibidos()
    test_falha_de_rede_timeout_e_500_nao_sobem()
    test_a_rota_nao_espera_o_envio()
    test_chamada_fica_depois_do_school_e_nao_altera_o_retorno()
    print("ok")
