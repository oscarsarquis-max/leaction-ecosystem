from datetime import timedelta

from app.core.config import Settings, get_settings
from app.domain.auth import agora
from app.main import create_app
from app.models.usuarios import Sessao, Usuario
from sqlalchemy import select, update

from tests.conftest import SENHA, criar_usuario, entrar


def test_login_define_cookie_estrito_e_devolve_csrf(client, db):
    dados = entrar(client, "ana", "dono")
    assert dados["usuario"] == "ana" and dados["papel"] == "dono" and dados["csrf"]
    cookie = client.cookies.get("gestao_session")
    assert cookie
    sessao = db.scalar(select(Sessao))
    # o token nunca é guardado em claro
    assert sessao.token_hash != cookie and len(sessao.token_hash) == 64
    # Validade deslizante de 30 dias (GESTAO-032).
    assert (
        timedelta(days=29, hours=23)
        < sessao.expira_em - sessao.criada_em
        <= timedelta(days=30, seconds=5)
    )


def _codigo_para(email: str) -> str:
    from app.db.session import get_engine
    from app.domain import codigos
    from sqlalchemy.orm import Session

    capturados: list[str] = []
    original = codigos._enviar_codigo_email
    codigos._enviar_codigo_email = (  # type: ignore[method-assign]
        lambda para, codigo: capturados.append(codigo) or "ok"
    )
    try:
        with Session(get_engine()) as sessao:
            codigos.solicitar_codigo(sessao, get_settings(), email=email, ip="testserver")
            sessao.commit()
    finally:
        codigos._enviar_codigo_email = original  # type: ignore[method-assign]
    assert capturados
    return capturados[0]


def test_cookie_e_httponly_samesite_strict_e_secure_em_producao():
    from fastapi.testclient import TestClient

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(
        session_secret="s" * 48, cookie_secure=True
    )
    criar_usuario("bia@exemplo.com", SENHA, "dono")
    codigo = _codigo_para("bia@exemplo.com")
    with TestClient(app, base_url="https://testserver") as c:
        r = c.post(
            "/api/v1/auth/entrar-codigo",
            json={"email": "bia@exemplo.com", "codigo": codigo},
        )
    assert r.status_code == 200
    cabecalho = r.headers["set-cookie"].lower()
    assert "gestao_session=" in cabecalho
    assert "httponly" in cabecalho
    assert "samesite=strict" in cabecalho
    assert "secure" in cabecalho
    assert "max-age=2592000" in cabecalho
    assert r.headers["cache-control"] == "no-store"


def test_senha_e_guardada_com_argon2(client, db):
    criar_usuario("caio", SENHA, "operador")
    usuario = db.scalar(select(Usuario).where(Usuario.usuario == "caio"))
    assert usuario.senha_hash.startswith("$argon2")
    assert SENHA not in usuario.senha_hash


def test_entrar_por_senha_foi_desligado(client):
    criar_usuario("dani", SENHA, "dono")
    for usuario in ("dani", "ninguem"):
        r = client.post(
            "/api/v1/auth/entrar", json={"usuario": usuario, "senha": "qualquer-senha-123"}
        )
        assert r.status_code == 410
        assert r.json()["detail"]["codigo"] == "senha_desativada"
        assert "código" in r.json()["detail"]["mensagem"]


def test_usuario_inativo_nao_entra_nem_com_codigo(client):
    criar_usuario("edu@exemplo.com", SENHA, "dono", ativo=False)
    codigo = _codigo_para("edu@exemplo.com")
    r = client.post(
        "/api/v1/auth/entrar-codigo", json={"email": "edu@exemplo.com", "codigo": codigo}
    )
    assert r.status_code == 401


def test_email_e_normalizado_para_minusculas(client):
    criar_usuario("fabi@exemplo.com", SENHA, "dono")
    codigo = _codigo_para("fabi@exemplo.com")
    r = client.post(
        "/api/v1/auth/entrar-codigo",
        json={"email": "  FaBi@Exemplo.COM ", "codigo": codigo},
    )
    assert r.status_code == 200


def test_sessao_devolve_novo_csrf_e_exige_login(client):
    assert client.get("/api/v1/auth/sessao").status_code == 401
    primeiro = entrar(client, "jana", "dono")
    de_novo = client.get("/api/v1/auth/sessao").json()
    assert de_novo["usuario"] == "jana" and de_novo["csrf"] and de_novo["csrf"] != primeiro["csrf"]


def test_sair_exige_csrf_e_revoga_a_sessao(client, db):
    dados = entrar(client, "kleber", "dono")
    sem_csrf = client.post("/api/v1/auth/sair")
    assert sem_csrf.status_code == 403
    com_csrf_errado = client.post("/api/v1/auth/sair", headers={"X-CSRF-Token": "errado"})
    assert com_csrf_errado.status_code == 403
    ok = client.post("/api/v1/auth/sair", headers={"X-CSRF-Token": dados["csrf"]})
    assert ok.status_code == 200
    assert db.scalar(select(Sessao)).revogada_em is not None
    assert client.get("/api/v1/auth/sessao").status_code == 401


def test_origem_de_outro_site_e_recusada_mesmo_com_csrf(client):
    dados = entrar(client, "lia", "dono")
    r = client.post(
        "/api/v1/auth/sair",
        headers={"X-CSRF-Token": dados["csrf"], "Origin": "https://outro-site.example"},
    )
    assert r.status_code == 403


def test_sessao_vale_aos_29_dias_sem_uso_e_cai_aos_31(client, db):
    entrar(client, "otto", "dono")
    db.execute(
        update(Sessao).values(
            ultimo_uso_em=agora() - timedelta(days=29),
            expira_em=agora() + timedelta(days=1),
        )
    )
    db.commit()
    assert client.get("/api/v1/auth/sessao").status_code == 200
    db.execute(
        update(Sessao).values(
            ultimo_uso_em=agora() - timedelta(days=31),
            expira_em=agora() - timedelta(days=1),
        )
    )
    db.commit()
    assert client.get("/api/v1/auth/sessao").status_code == 401


def test_uso_renova_a_validade_e_nao_grava_de_novo_na_mesma_hora(client, db):
    entrar(client, "pia", "dono")
    db.execute(
        update(Sessao).values(
            ultimo_uso_em=agora() - timedelta(hours=2),
            expira_em=agora() + timedelta(days=1),
        )
    )
    db.commit()
    assert client.get("/api/v1/auth/sessao").status_code == 200
    db.expire_all()
    sessao = db.scalar(select(Sessao))
    assert sessao.expira_em - agora() > timedelta(days=29)
    renovada = sessao.expira_em
    assert client.get("/api/v1/auth/sessao").status_code == 200
    db.expire_all()
    de_novo = db.scalar(select(Sessao))
    assert de_novo.expira_em == renovada


def test_sessao_expirada_ou_revogada_nao_vale(client, db):
    entrar(client, "marco", "dono")
    db.execute(update(Sessao).values(expira_em=agora() - timedelta(seconds=1)))
    db.commit()
    assert client.get("/api/v1/auth/sessao").status_code == 401


def test_usuario_desativado_perde_a_sessao_na_hora(client, db):
    entrar(client, "nina", "dono")
    db.execute(update(Usuario).values(ativo=False))
    db.commit()
    assert client.get("/api/v1/auth/sessao").status_code == 401
