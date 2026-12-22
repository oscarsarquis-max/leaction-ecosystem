"""RECIPO-10: tipo de negócio, sementes de restaurante e Gigio."""

from decimal import Decimal
from uuid import UUID

from app.db.escopo import ativar_escopo
from app.db.session import get_engine
from app.domain.producao import calcular_foto, consumo_base
from app.models.estoque import Ingrediente
from app.models.gigio import PadraoPadaria
from app.models.organizacao import Organizacao
from app.models.perdas import PerdaPadrao
from app.models.producao import Fornada
from app.models.produtos import Produto
from sqlalchemy import select
from sqlalchemy.orm import Session

from tests.test_assinatura_030 import _entrar_com_codigo
from tests.test_estoque import Api
from tests.test_receitas import _produto, _put


def _criar(client, email: str, nome: str, segmento: str | None = None):
    entrada = _entrar_com_codigo(client, email)
    assert entrada.status_code == 200, entrada.text
    csrf = entrada.json()["csrf"]
    corpo = {"nome": nome, "nome_pessoa": "Pessoa"}
    if segmento is not None:
        corpo["segmento"] = segmento
    criada = client.post("/api/v1/padarias", json=corpo, headers={"X-CSRF-Token": csrf})
    return criada, csrf


def _api(client, criada_csrf) -> Api:
    criada, csrf = criada_csrf
    assert criada.status_code == 201, criada.text
    dados = dict(criada.json())
    dados["csrf"] = csrf
    return Api(client, dados)


def test_criar_restaurante_sementes_proprias(client, db):
    criada, csrf = _criar(client, "chef@restaurante.com", "Cozinha da Ana", "restaurante")
    sessao = criada.json()
    assert criada.status_code == 201, criada.text
    assert sessao["organizacao"]["segmento"] == "restaurante"
    assert sessao["organizacoes"][0]["segmento"] == "restaurante"
    api = _api(client, (criada, csrf))

    fornadas = api.get("/producao/fornadas").json()["fornadas"]
    assert [(f["nome"], f["horario"], f["ordem"]) for f in fornadas] == [
        ("Almoço 10:00", "10:00", 1),
        ("Jantar 17:00", "17:00", 2),
    ]

    padroes = api.get("/perdas/padroes").json()
    gerais = [p for p in padroes["padroes"] if p.get("familia_id") is None and p.get("formato") is None]
    por_tipo = {p["tipo"]: Decimal(str(p["percentual"])) for p in gerais}
    assert por_tipo["processo"] == Decimal(0)
    assert por_tipo["coccao"] == Decimal(0)

    assert api.get("/padroes").json()["padroes"] == []
    org = db.scalar(select(Organizacao).where(Organizacao.nome == "Cozinha da Ana"))
    assert org is not None and org.segmento == "restaurante"
    n_padroes = db.scalar(select(PadraoPadaria.id).where(PadraoPadaria.organizacao_id == org.id))
    assert n_padroes is None


def test_criar_sem_segmento_continua_padaria(client, db):
    criada, csrf = _criar(client, "padeira@padaria.com", "Padaria da Bia")
    assert criada.status_code == 201, criada.text
    sessao = criada.json()
    assert sessao["organizacao"]["segmento"] == "padaria"
    api = _api(client, (criada, csrf))

    fornadas = api.get("/producao/fornadas").json()["fornadas"]
    assert [f["nome"] for f in fornadas] == ["Manhã 05:00", "Tarde 13:00"]

    padroes = api.get("/perdas/padroes").json()
    gerais = [p for p in padroes["padroes"] if p.get("familia_id") is None and p.get("formato") is None]
    por_tipo = {p["tipo"]: Decimal(str(p["percentual"])) for p in gerais}
    assert por_tipo["processo"] == Decimal(5)
    assert por_tipo["coccao"] == Decimal(14)

    nomes = {p["nome"] for p in api.get("/padroes").json()["padroes"]}
    assert "Hidratação" in nomes and "Levain" in nomes
    org = db.scalar(select(Organizacao).where(Organizacao.nome == "Padaria da Bia"))
    assert org is not None and org.segmento == "padaria"


def test_segmento_invalido_da_422(client):
    entrada = _entrar_com_codigo(client, "invalido@exemplo.com")
    resposta = client.post(
        "/api/v1/padarias",
        json={"nome": "Casa X", "segmento": "x"},
        headers={"X-CSRF-Token": entrada.json()["csrf"]},
    )
    assert resposta.status_code == 422


def _receita_sem_fermento(api, nome: str):
    farinha = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    agua = api.ingrediente("Água", "g", "Líquidos")
    produto = _produto(api, nome)
    salvo = _put(
        api,
        produto["id"],
        linhas=[
            {"ingrediente_id": farinha, "quantidade": 500, "unidade": "g"},
            {"ingrediente_id": agua, "quantidade": 300, "unidade": "g"},
        ],
        rendimento_quantidade=10,
        rendimento_unidade="un",
    )
    assert salvo.status_code == 200, salvo.text
    return produto, farinha, agua, salvo.json()


def test_receita_sem_fermento_publica_em_restaurante_e_pede_confirmacao_em_padaria(client):
    rest = _api(client, _criar(client, "forno@restaurante.com", "Cozinha Sem Fermento", "restaurante"))
    produto, *_ = _receita_sem_fermento(rest, "Arroz de forno")
    ficha = rest.get(f"/receitas/{produto['id']}").json()
    assert all(p["codigo"] != "sem_fermento" for p in ficha["verificacoes"]["pendencias"])
    publicada = rest.post(f"/receitas/{produto['id']}/publicar", {"confirmar_sem_fermento": False})
    assert publicada.status_code == 200, publicada.text

    from fastapi.testclient import TestClient
    from app.main import create_app

    with TestClient(create_app(), base_url="http://testserver") as outro:
        pad = _api(outro, _criar(outro, "pao@padaria.com", "Padaria Sem Fermento"))
        produto_p, *_ = _receita_sem_fermento(pad, "Pão sem fermento")
        ficha_p = pad.get(f"/receitas/{produto_p['id']}").json()
        assert any(p["codigo"] == "sem_fermento" for p in ficha_p["verificacoes"]["pendencias"])
        recusa = pad.post(f"/receitas/{produto_p['id']}/publicar", {"confirmar_sem_fermento": False})
        assert recusa.status_code == 422
        assert recusa.json()["detail"]["codigo"] == "sem_fermento"


def test_perdas_zero_peso_final_igual_ao_cru_e_consumo_decimal(client):
    api = _api(client, _criar(client, "conta@restaurante.com", "Cozinha da Conta", "restaurante"))
    farinha = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    azeite = api.ingrediente("Azeite", "g", "Gorduras")
    produto = _produto(api, "Molho da casa")
    salvo = _put(
        api,
        produto["id"],
        linhas=[
            {"ingrediente_id": farinha, "quantidade": 500, "unidade": "g"},
            {"ingrediente_id": azeite, "quantidade": 300, "unidade": "g"},
        ],
        rendimento_quantidade=10,
        rendimento_unidade="un",
    )
    assert salvo.status_code == 200, salvo.text
    ficha = salvo.json()
    perdas = ficha["perdas"]
    assert Decimal(str(perdas["processo"]["percentual"])) == Decimal(0)
    assert Decimal(str(perdas["coccao"]["percentual"])) == Decimal(0)
    assert Decimal(str(perdas["peso_final_g"])) == Decimal(str(perdas["peso_cru_g"]))

    publicada = api.post(f"/receitas/{produto['id']}/publicar", {})
    assert publicada.status_code == 200, publicada.text

    n = 4
    rendimento = Decimal(10)
    with Session(get_engine(), expire_on_commit=False) as sessao:
        prod = sessao.get(Produto, UUID(produto["id"]))
        assert prod is not None
        ativar_escopo(sessao, prod.organizacao_id)
        foto = calcular_foto(sessao, UUID(produto["id"]), n)
        consumo, avisos = consumo_base(sessao, UUID(produto["id"]), n)
        ingredientes = {ing.id: ing.nome for ing in sessao.scalars(select(Ingrediente))}
    assert avisos == []
    assert foto["peso_cru_g"] == int(Decimal(str(perdas["peso_cru_g"])))
    esperado = {
        UUID(farinha): (Decimal(n) / rendimento) * Decimal(500),
        UUID(azeite): (Decimal(n) / rendimento) * Decimal(300),
    }
    for ing_id, quantidade in esperado.items():
        assert consumo[ing_id] == quantidade, (ingredientes.get(ing_id), consumo[ing_id], quantidade)
    soma_linhas = Decimal(500) + Decimal(300)
    assert sum(consumo.values(), Decimal(0)) == (Decimal(n) / rendimento) * soma_linhas


def test_gigio_indisponivel_em_restaurante(client):
    api = _api(client, _criar(client, "gigio@restaurante.com", "Cozinha sem Gigio", "restaurante"))
    situacao = api.get("/gigio/situacao")
    assert situacao.status_code == 200
    corpo = situacao.json()
    assert corpo["disponivel"] is False
    assert corpo["motivo"] == "O Gigio sugere receitas de panificação e não está disponível para restaurantes."
