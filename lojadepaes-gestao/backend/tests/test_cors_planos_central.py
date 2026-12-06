"""O portal centraldopadeiro.com.br lê o catálogo no navegador."""

from fastapi.testclient import TestClient

from app.main import create_app


def test_cors_so_no_get_dos_planos(monkeypatch):
    from app.domain import planos_hub

    monkeypatch.setattr(planos_hub, "listar_planos", lambda settings=None: [])
    with TestClient(create_app()) as client:
        origem = "https://centraldopadeiro.com.br"
        resposta = client.get("/api/v1/planos", headers={"Origin": origem})
        assert resposta.status_code == 200
        assert resposta.headers["access-control-allow-origin"] == origem
        assert "access-control-allow-credentials" not in resposta.headers

        www = "https://www.centraldopadeiro.com.br"
        cabeca = client.head("/api/v1/planos", headers={"Origin": www})
        assert cabeca.headers["access-control-allow-origin"] == www

        outro = client.get("/api/v1/planos", headers={"Origin": "https://exemplo.invalid"})
        assert "access-control-allow-origin" not in outro.headers

        sessao = client.get("/api/v1/auth/sessao", headers={"Origin": origem})
        assert "access-control-allow-origin" not in sessao.headers
