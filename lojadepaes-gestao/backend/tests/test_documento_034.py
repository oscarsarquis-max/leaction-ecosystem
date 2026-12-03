"""GESTAO-034: CPF ou CNPJ, e o PUT /padaria sempre com detail.mensagem (033)."""

from urllib.parse import parse_qs, urlsplit

from app.models.organizacao import Organizacao
from sqlalchemy import select

from tests.conftest import cnpj_de_teste, criar_org
from tests.test_assinatura_030 import _api_org_gratuita, _org

CPF_VALIDO = "52998224725"
CPF_OUTRO = "11144477735"
CPF_INVALIDO = "52998224700"


def _put(api, corpo):
    return api.c.put("/api/v1/padaria", json=corpo, headers=api.h)


def test_cpf_valido_grava_e_invalido_da_422(client, db):
    api = _api_org_gratuita(client, "fisica")
    invalido = _put(api, {"documento": CPF_INVALIDO, "telefone": "+55 11 98888-0000"})
    assert invalido.status_code == 422
    assert invalido.json()["detail"] == {
        "codigo": "documento_invalido",
        "mensagem": "CPF inválido: confira os dígitos.",
    }

    salvo = _put(api, {"documento": "529.982.247-25", "telefone": "+55 11 98888-0000"})
    assert salvo.status_code == 200, salvo.text
    corpo = salvo.json()
    assert corpo["documento"] == "529.982.247-25"
    assert corpo["documento_tipo"] == "cpf"
    assert corpo["cnpj"] is None and corpo["cnpj_formatado"] is None
    assert corpo["telefone"] == "+55 11 98888-0000"
    org = _org(db, "fisica")
    db.refresh(org)
    assert org.cpf == CPF_VALIDO and org.cnpj is None


def test_cnpj_continua_funcionando_pelo_documento_e_pelo_campo_antigo(client, db):
    api = _api_org_gratuita(client, "empresa")
    cnpj = cnpj_de_teste()
    pelo_documento = _put(api, {"documento": cnpj})
    assert pelo_documento.status_code == 200, pelo_documento.text
    assert pelo_documento.json()["documento_tipo"] == "cnpj"
    assert pelo_documento.json()["documento"].count(".") == 2
    assert pelo_documento.json()["cnpj"] == cnpj

    outro = cnpj_de_teste()
    pelo_campo_antigo = _put(api, {"cnpj": outro})
    assert pelo_campo_antigo.status_code == 200, pelo_campo_antigo.text
    assert pelo_campo_antigo.json()["documento_tipo"] == "cnpj"
    org = _org(db, "empresa")
    db.refresh(org)
    assert org.cnpj == outro and org.cpf is None


def test_doze_digitos_dao_422(client):
    api = _api_org_gratuita(client, "tamanho")
    resposta = _put(api, {"documento": "123456789012"})
    assert resposta.status_code == 422
    assert resposta.json()["detail"] == {
        "codigo": "documento_invalido",
        "mensagem": "Digite um CPF (11 dígitos) ou um CNPJ (14).",
    }


def test_documento_repetido_da_409(client, db):
    criar_org("ja-tem", plano="gratuito", fonte_loja=False)
    ocupada = db.scalar(select(Organizacao).where(Organizacao.nome_curto == "ja-tem"))
    ocupada.cpf = CPF_OUTRO
    db.commit()
    api = _api_org_gratuita(client, "segunda")
    resposta = _put(api, {"documento": CPF_OUTRO})
    assert resposta.status_code == 409
    detalhe = resposta.json()["detail"]
    assert detalhe["codigo"] == "documento_ja_usado"
    assert detalhe["mensagem"]


def test_trocar_cpf_por_cnpj_limpa_o_cpf(client, db):
    api = _api_org_gratuita(client, "troca")
    assert _put(api, {"documento": CPF_VALIDO}).status_code == 200
    cnpj = cnpj_de_teste()
    trocado = _put(api, {"documento": cnpj})
    assert trocado.status_code == 200, trocado.text
    assert trocado.json()["documento_tipo"] == "cnpj"
    org = _org(db, "troca")
    db.refresh(org)
    assert org.cpf is None and org.cnpj == cnpj


def test_cpf_nao_aparece_na_sessao_nem_na_url_dos_planos(client, db):
    api = _api_org_gratuita(client, "privada")
    salvo = _put(
        api,
        {
            "razao_social": "Ana Souza",
            "documento": CPF_VALIDO,
            "endereco": "Rua Ficticia, 10",
            "telefone": "+55 11 98888-0000",
            "responsavel": "Ana",
        },
    )
    assert salvo.status_code == 200, salvo.text
    assert salvo.json()["dados_completos"] is True

    sessao = api.get("/auth/sessao")
    assert sessao.status_code == 200, sessao.text
    assert CPF_VALIDO not in sessao.text
    assert "529.982.247-25" not in sessao.text
    org = sessao.json()["organizacao"]
    assert org["cnpj"] is None and org["cnpj_formatado"] is None
    assert "cpf" not in org

    planos = api.get("/assinatura/planos-url")
    assert planos.status_code == 200, planos.text
    url = planos.json()["url"]
    assert CPF_VALIDO not in url
    consulta = parse_qs(urlsplit(url).query)
    assert set(consulta) == {"email", "return_origin", "return_to"}
    assert consulta["email"] == ["dono@privada.com"]


def test_caso_real_033_onze_digitos_e_telefone_mais_55(client):
    """O formato que a tela mandou: 11 dígitos e telefone +55. A resposta tem mensagem."""
    api = _api_org_gratuita(client, "caso033")
    recusado = _put(
        api,
        {
            "nome": "Teste de Pagamento",
            "razao_social": "Ana Souza",
            "documento": CPF_INVALIDO,
            "endereco": "Rua Ficticia, 10",
            "telefone": "+55 11 98888-0000",
            "responsavel": "Ana",
        },
    )
    assert recusado.status_code == 422
    assert recusado.json()["detail"]["mensagem"] == "CPF inválido: confira os dígitos."

    # Campo que não cabe no modelo: 422 com mensagem, não a lista crua do Pydantic.
    longo = _put(api, {"telefone": "+55 " + "9" * 40, "documento": CPF_VALIDO})
    assert longo.status_code == 422
    detalhe = longo.json()["detail"]
    assert isinstance(detalhe, dict) and detalhe["mensagem"]

    gravado = _put(
        api,
        {
            "nome": "Teste de Pagamento",
            "razao_social": "Ana Souza",
            "documento": CPF_VALIDO,
            "endereco": "Rua Ficticia, 10",
            "telefone": "+55 11 98888-0000",
            "responsavel": "Ana",
        },
    )
    assert gravado.status_code == 200, gravado.text
    assert gravado.json()["documento"] == "529.982.247-25"
    assert gravado.json()["documento_tipo"] == "cpf"
    assert gravado.json()["telefone"].startswith("+55")
