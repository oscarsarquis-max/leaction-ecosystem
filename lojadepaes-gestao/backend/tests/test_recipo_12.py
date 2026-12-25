"""RECIPO-12: menu novo e ficha técnica valem para todos no Recipo, padaria e restaurante; a linha desligada continua valendo."""

from tests.conftest import entrar
from tests.test_ficha_01 import _ligar
from tests.test_estoque import Api


def test_sem_linha_menu_novo_e_ficha_ligados_e_linha_desligada_vale(client):
    api = Api(client, entrar(client, "padeiro", "dono"))
    assert api.get("/funcoes").json()["chaves"] == ["ficha_tecnica", "menu_novo"]
    assert api.get("/fichas").status_code == 200
    _ligar("loja", "menu_novo", ligada=False)
    assert api.get("/funcoes").json()["chaves"] == ["ficha_tecnica"]
    _ligar("loja", "ficha_tecnica", ligada=False)
    assert api.get("/funcoes").json()["chaves"] == []
    assert api.get("/fichas").status_code == 404
    _ligar("loja", "precos_duplos")
    assert api.get("/funcoes").json()["chaves"] == ["precos_duplos"]
