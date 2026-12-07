"""183 — acesso por código, plano gratuito e licenças. Só esta área."""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

os.environ.setdefault("EMAIL_DEV_MODE", "1")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import acesso_codigo  # noqa: E402
from acesso_codigo import _HITS  # noqa: E402
from app import create_app  # noqa: E402
from db import get_conn  # noqa: E402
from provision_selfserve import apply_licenses_granted  # noqa: E402

MIGRATION = ROOT / "infra" / "db" / "migrations" / "055_school_acesso_codigo_plano.sql"


def _apply_migration() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    parts = [p.strip() for p in sql.split(";") if p.strip()]
    with get_conn() as conn:
        with conn.cursor() as cur:
            for part in parts:
                cur.execute(part)


def _zonas(instituicao_id: str) -> list[str]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT p.zona
                  FROM public.school_gestor_perfis p
                  JOIN public.school_gestores g ON g.id = p.gestor_id
                 WHERE g.instituicao_id = %s AND p.ativo = TRUE
                 ORDER BY p.zona
                """,
                (instituicao_id,),
            )
            return [r[0] for r in cur.fetchall()]


def _plano_e_assentos(instituicao_id: str) -> tuple[str, int]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT i.plano, COALESCE(l.total_assentos, 0)
                  FROM public.school_instituicoes i
                  LEFT JOIN public.school_licencas l ON l.instituicao_id = i.id
                 WHERE i.id = %s
                """,
                (instituicao_id,),
            )
            row = cur.fetchone()
    return str(row[0]), int(row[1])


def _apagar(instituicao_id: str) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM public.school_instituicoes WHERE id = %s",
                (instituicao_id,),
            )


def main() -> int:
    _HITS.clear()
    acesso_codigo.dispatch_note = None

    def _sem_rede(event_type, payload):
        return {"ok": True, "event_type": event_type, "skipped": True}

    import b2c_integration_service

    b2c_integration_service.dispatch_event_to_b2c = _sem_rede

    _apply_migration()
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    tag = uuid.uuid4().hex[:10]
    email = f"escola183-{tag}@example.com"
    desconhecido = f"ninguem183-{tag}@example.com"
    criadas: list[str] = []

    try:
        for i in range(21):
            limitado = client.post(
                "/api/auth/check-email",
                json={"email": "nao-e-email"},
                headers={"X-Forwarded-For": f"203.0.113.{i}"},
            )
            if i < 20:
                assert limitado.status_code == 400, (i, limitado.get_json())
            else:
                assert limitado.status_code == 429, limitado.get_json()
        _HITS.clear()

        os.environ["EMAIL_DEV_MODE"] = ""
        b2c_integration_service.dispatch_event_to_b2c = (
            lambda event_type, payload: {"ok": False, "error": "ponte"}
        )
        email_falha = f"falha183-{tag}@example.com"
        falhou = client.post(
            "/api/auth/register-escola",
            json={
                "nome": "Gestor Falha",
                "email": email_falha,
                "escola": f"Escola Falha {tag}",
                "cidade": "Curitiba",
                "uf": "PR",
            },
        )
        assert falhou.status_code == 502, falhou.get_json()
        assert falhou.get_json()["error"].startswith("Não conseguimos enviar")
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT i.id::text, c.gestor_id
                      FROM public.school_gestores g
                      JOIN public.school_instituicoes i ON i.id = g.instituicao_id
                      LEFT JOIN public.school_gestor_codigos c ON c.gestor_id = g.id
                     WHERE lower(g.email) = %s
                    """,
                    (email_falha,),
                )
                falha_row = cur.fetchone()
        assert falha_row, "a escola da falha não foi criada"
        criadas.append(falha_row[0])
        assert falha_row[1] is None, "código gravado mesmo com a ponte em falha"
        os.environ["EMAIL_DEV_MODE"] = "1"
        b2c_integration_service.dispatch_event_to_b2c = _sem_rede

        r = client.post("/api/auth/check-email", json={"email": desconhecido})
        assert r.status_code == 200, r.get_json()
        assert r.get_json()["status"] == "escola_required"

        r = client.post("/api/auth/login", json={"email": email, "password": "x"})
        assert r.status_code == 410, r.get_json()
        assert "código" in r.get_json()["error"]

        r = client.post(
            "/api/auth/register-escola",
            json={
                "nome": "Gestor Teste",
                "email": email,
                "escola": f"Escola 183 {tag}",
                "cidade": "Curitiba",
                "uf": "PR",
            },
        )
        body = r.get_json()
        assert r.status_code == 200, body
        assert body["status"] == "code_sent"
        assert body["channel"] == "dev_log"
        codigo = body["dev_access_code"]
        assert codigo.startswith("LA-")

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT i.id::text, i.plano, i.status, g.senha_hash, g.cargo,
                           COALESCE(l.total_assentos, -1)
                      FROM public.school_gestores g
                      JOIN public.school_instituicoes i ON i.id = g.instituicao_id
                      LEFT JOIN public.school_licencas l ON l.instituicao_id = i.id
                     WHERE lower(g.email) = %s
                    """,
                    (email,),
                )
                row = cur.fetchone()
        assert row, "escola não criada"
        instituicao_id, plano, status, senha_hash, cargo, assentos = row
        criadas.append(instituicao_id)
        assert plano == "gratuito"
        assert status == "ativa"
        assert senha_hash is None
        assert cargo == "Diretor"
        assert assentos == 0
        assert _zonas(instituicao_id) == ["administrativo", "operacional", "pedagogico"]

        r = client.post("/api/auth/check-email", json={"email": email})
        assert r.status_code == 200
        assert r.get_json()["status"] == "code_sent"

        r = client.post(
            "/api/auth/verify-code",
            json={"email": email, "code": "LA-ERRADO"},
        )
        assert r.status_code == 401

        # Quatro erros a mais (o de cima já conta) até bloquear no quinto.
        ultimo = None
        for _ in range(4):
            ultimo = client.post(
                "/api/auth/verify-code",
                json={"email": email, "code": "XX-ERRADO"},
            )
        assert ultimo is not None and ultimo.status_code == 401
        assert ultimo.get_json().get("code") == "codigo_bloqueado"

        # Código novo para o caminho feliz, expiração e reuso.
        _HITS.clear()
        r = client.post("/api/auth/check-email", json={"email": email})
        # cooldown de 60 s: força a idade para poder reemitir
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE public.school_gestor_codigos
                       SET criado_em = now() - interval '2 minutes',
                           tentativas_erradas = 0
                     WHERE gestor_id = (
                        SELECT id FROM public.school_gestores WHERE lower(email) = %s
                     )
                    """,
                    (email,),
                )
        r = client.post("/api/auth/check-email", json={"email": email})
        codigo = r.get_json()["dev_access_code"]

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE public.school_gestor_codigos
                       SET criado_em = now() - interval '16 minutes'
                     WHERE gestor_id = (
                        SELECT id FROM public.school_gestores WHERE lower(email) = %s
                     )
                    """,
                    (email,),
                )
        expirado = client.post(
            "/api/auth/verify-code",
            json={"email": email, "code": codigo},
        )
        assert expirado.status_code == 401
        assert expirado.get_json().get("code") == "codigo_expirado"

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE public.school_gestor_codigos
                       SET criado_em = now(), tentativas_erradas = 0, usado_em = NULL
                     WHERE gestor_id = (
                        SELECT id FROM public.school_gestores WHERE lower(email) = %s
                     )
                    """,
                    (email,),
                )
        ok = client.post(
            "/api/auth/verify-code",
            json={"email": email, "code": codigo[3:]},
        )
        assert ok.status_code == 200, ok.get_json()
        user = ok.get_json()["user"]
        assert user["plano"] == "gratuito"
        assert user["email"] == email
        assert user["homologacao"] is False

        negado = client.get("/api/homologacao/me")
        assert negado.status_code == 403, negado.get_json()

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO public.school_homologadores (
                        instituicao_id, gestor_id, email, nome
                    )
                    SELECT g.instituicao_id, g.id, g.email, g.nome
                      FROM public.school_gestores g
                     WHERE lower(g.email) = %s
                    """,
                    (email,),
                )
        me_flag = client.get("/api/auth/me")
        assert me_flag.get_json()["user"]["homologacao"] is True
        liberado = client.get("/api/homologacao/me")
        assert liberado.status_code == 200, liberado.get_json()

        me = client.get("/api/auth/me")
        assert me.get_json()["user"]["plano"] == "gratuito"

        reuso = client.post(
            "/api/auth/verify-code",
            json={"email": email, "code": codigo},
        )
        assert reuso.status_code == 401

        convite = client.post(
            "/api/equipe/convites",
            json={"email": f"prof-{tag}@example.com"},
        )
        assert convite.status_code == 403, convite.get_json()
        assert convite.get_json()["code"] == "plano_sem_convite"

        ia = client.post(
            "/api/pedagogico/metodologia/00000000-0000-4000-8000-000000000099/adaptar-ia",
            json={"sugestao": "uma dica"},
        )
        assert ia.status_code == 403, ia.get_json()
        assert ia.get_json()["code"] == "plano_sem_ia"

        contrato = f"contrato-{tag}"
        granted = apply_licenses_granted(
            {
                "instituicao_id": instituicao_id,
                "licenses_granted": 30,
                "sku": "school-individual-30",
                "contract_id": contrato,
                "order_id": f"order-a-{tag}",
            },
            event_label="LICENSES_GRANTED",
        )
        assert granted["handled"] is True
        assert _plano_e_assentos(instituicao_id) == ("pago", 30)

        renovacao = apply_licenses_granted(
            {
                "instituicao_id": instituicao_id,
                "licenses_granted": 30,
                "sku": "school-individual-30",
                "contract_id": contrato,
                "order_id": f"order-b-{tag}",
            },
            event_label="LICENSES_GRANTED",
        )
        assert renovacao["handled"] is True
        assert renovacao["total_assentos"] == 30
        assert _plano_e_assentos(instituicao_id) == ("pago", 30)

        print("school 183: ok")
        return 0
    finally:
        for iid in criadas:
            _apagar(iid)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        import traceback

        traceback.print_exc()
        raise SystemExit(1)
