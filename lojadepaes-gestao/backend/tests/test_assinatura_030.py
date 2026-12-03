"""GESTAO-030: entrada por código, primeira padaria, limites do plano e webhook do Hub."""

import time
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

from app.core.config import get_settings
from app.db.session import get_engine
from app.domain import codigos
from app.domain.auth import agora
from app.domain.webhook_hub import assinar_hs256
from app.models.assinatura import AssinaturaPendente, CodigoAcesso
from app.models.organizacao import Membro, Organizacao
from app.models.usuarios import Usuario
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from tests.conftest import SENHA, cnpj_de_teste, criar_org, criar_usuario, entrar
from tests.test_estoque import Api
from tests.test_receitas import _produto

SEGREDO_HUB = "segredo-de-teste-do-hub"


def _codigo(email: str, ip: str = "testclient") -> str | None:
    """Pede o código pelo domínio e captura o que iria pelo e-mail."""
    capturados: list[str] = []
    original = codigos._enviar_codigo_email
    codigos._enviar_codigo_email = (  # type: ignore[method-assign]
        lambda para, codigo: capturados.append(codigo) or "ok"
    )
    try:
        with Session(get_engine()) as sessao:
            codigos.solicitar_codigo(sessao, get_settings(), email=email, ip=ip)
            sessao.commit()
    finally:
        codigos._enviar_codigo_email = original  # type: ignore[method-assign]
    return capturados[0] if capturados else None


def _entrar_com_codigo(client, email: str):
    codigo = _codigo(email)
    assert codigo
    return client.post(
        "/api/v1/auth/entrar-codigo", json={"email": email, "codigo": codigo}
    )


def _org(db, nome_curto: str) -> Organizacao:
    return db.scalar(select(Organizacao).where(Organizacao.nome_curto == nome_curto))


# --------------------------------------------------------------------- código


def test_pedido_de_codigo_sempre_204(client, db):
    criar_usuario("dona@padaria.com", SENHA, "dono")
    for email in ("dona@padaria.com", "ninguem@padaria.com", "isso-nao-e-email"):
        resposta = client.post("/api/v1/auth/codigo", json={"email": email})
        assert resposta.status_code == 204, resposta.text
    gravados = db.scalars(select(CodigoAcesso.email)).all()
    assert "dona@padaria.com" in gravados and "ninguem@padaria.com" in gravados
    assert "isso-nao-e-email" not in gravados


def test_codigo_vai_para_o_email_contato_quando_existe(db, monkeypatch):
    criar_usuario("oscar", SENHA, org=None, admin_plataforma=True)
    with Session(get_engine()) as sessao:
        usuario = sessao.scalar(select(Usuario).where(Usuario.usuario == "oscar"))
        usuario.email_contato = "caixa.real@exemplo.com"
        sessao.commit()
    destinos = []
    monkeypatch.setattr(
        codigos, "_enviar_codigo_email", lambda para, codigo: destinos.append(para) or "ok"
    )
    with Session(get_engine()) as sessao:
        assert codigos.solicitar_codigo(
            sessao, get_settings(), email="caixa.real@exemplo.com", ip="1.1.1.1"
        )
        sessao.commit()
    assert destinos == ["caixa.real@exemplo.com"]


def test_entrar_com_codigo_cria_usuario_sem_padaria(client, db):
    resposta = _entrar_com_codigo(client, "nova@padaria.com")
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert dados["precisa_padaria"] is True and dados["organizacao"] is None
    usuario = db.scalar(select(Usuario).where(Usuario.usuario == "nova@padaria.com"))
    assert usuario is not None and usuario.senha_hash is None

    csrf = {"X-CSRF-Token": dados["csrf"]}
    criada = client.post(
        "/api/v1/padarias", json={"nome": "Padaria da Nova"}, headers=csrf
    )
    assert criada.status_code == 201, criada.text
    sessao = criada.json()
    assert sessao["organizacao"]["nome"] == "Padaria da Nova"
    assert sessao["organizacao"]["cnpj"] is None and sessao["papel"] == "dono"

    assinatura = client.get("/api/v1/assinatura").json()
    assert assinatura["plano"] == "gratuito"
    assert assinatura["limites"] == {"receitas": 5, "usuarios": 1, "unidades": 1}
    assert assinatura["uso"]["usuarios"] == 1 and assinatura["isenta"] is False

    de_novo = client.post(
        "/api/v1/padarias", json={"nome": "Outra Padaria"}, headers=csrf
    )
    assert de_novo.status_code == 409


def test_entrar_com_codigo_em_conta_existente(client):
    criar_usuario("dono@padaria.com", SENHA, "dono", org="loja")
    resposta = _entrar_com_codigo(client, "dono@padaria.com")
    assert resposta.status_code == 200
    assert resposta.json()["precisa_padaria"] is False
    assert resposta.json()["organizacao"]["nome_curto"] == "loja"


def test_codigo_vencido_nao_entra(client, db):
    criar_usuario("velha@padaria.com", SENHA, "dono")
    codigo = _codigo("velha@padaria.com")
    db.execute(
        update(CodigoAcesso)
        .where(CodigoAcesso.email == "velha@padaria.com")
        .values(expira_em=agora() - timedelta(minutes=1))
    )
    db.commit()
    resposta = client.post(
        "/api/v1/auth/entrar-codigo", json={"email": "velha@padaria.com", "codigo": codigo}
    )
    assert resposta.status_code == 401
    assert resposta.json()["detail"]["codigo"] == "codigo_vencido"


def test_tentativas_esgotam_o_codigo(client):
    criar_usuario("tentou@padaria.com", SENHA, "dono")
    codigo = _codigo("tentou@padaria.com")
    errado = "000001" if codigo != "000001" else "000002"
    for _ in range(5):
        resposta = client.post(
            "/api/v1/auth/entrar-codigo",
            json={"email": "tentou@padaria.com", "codigo": errado},
        )
        assert resposta.status_code == 401
        assert resposta.json()["detail"]["codigo"] == "codigo_invalido"
    resposta = client.post(
        "/api/v1/auth/entrar-codigo", json={"email": "tentou@padaria.com", "codigo": codigo}
    )
    assert resposta.status_code == 401  # a 6ª, mesmo com o código certo
    assert resposta.json()["detail"]["codigo"] == "tentativas_esgotadas"


def test_limite_de_pedidos_por_email_e_por_ip(db):
    with Session(get_engine()) as sessao:
        for _ in range(5):
            assert codigos.solicitar_codigo(
                sessao, get_settings(), email="lotada@padaria.com", ip="9.9.9.9"
            )
        sessao.commit()
        assert (
            codigos.solicitar_codigo(
                sessao, get_settings(), email="lotada@padaria.com", ip="9.9.9.9"
            )
            == "limite"
        )
        for i in range(20):
            assert codigos.solicitar_codigo(
                sessao, get_settings(), email=f"ip{i}@padaria.com", ip="8.8.8.8"
            )
        sessao.commit()
        assert (
            codigos.solicitar_codigo(
                sessao, get_settings(), email="ip21@padaria.com", ip="8.8.8.8"
            )
            == "limite"
        )


def test_entrar_por_senha_responde_410(client):
    resposta = client.post(
        "/api/v1/auth/entrar", json={"usuario": "quem", "senha": "qualquer-senha-123"}
    )
    assert resposta.status_code == 410
    assert resposta.json()["detail"]["codigo"] == "senha_desativada"


# --------------------------------------------------------------------- limites


def _api_org_gratuita(client, nome_curto="limitada"):
    criar_org(nome_curto, plano="gratuito", fonte_loja=False)
    return Api(client, entrar(client, f"dono@{nome_curto}.com", "dono", org=nome_curto))


def test_limite_de_receitas_e_preparo_fora_da_conta(client):
    api = _api_org_gratuita(client)
    for i in range(5):
        _produto(api, f"Pão limite {i}", confirmado_inexistente=True)
    sexto = api.post(
        "/produtos",
        {
            "nome": "Pão limite extra",
            "modalidade": "produzido",
            "uso_venda": True,
            "uso_componente": False,
            "unidade_venda": "un",
            "confirmado_inexistente": True,
        },
    )
    assert sexto.status_code == 409, sexto.text
    assert sexto.json()["detail"]["codigo"] == "limite_plano"
    assert sexto.json()["detail"]["mensagem"] == "Seu plano Gratuito permite até 5 receitas."
    # preparo da casa não conta e não é bloqueado
    _produto(
        api,
        "Levain limite",
        uso_venda=False,
        uso_componente=True,
        confirmado_inexistente=True,
    )
    assinatura = api.get("/assinatura").json()
    assert assinatura["uso"]["receitas"] == 5 and assinatura["limites"]["receitas"] == 5


def test_limite_de_usuarios(client, db):
    api = _api_org_gratuita(client, "limitada-usuarios")
    convite = api.post(
        "/usuarios",
        {
            "usuario": "ajudante@limitada-usuarios.com",
            "nome": "Ajudante",
            "papel": "operador",
            "senha": SENHA,
        },
    )
    assert convite.status_code == 409, convite.text
    assert convite.json()["detail"]["codigo"] == "limite_plano"
    assert convite.json()["detail"]["mensagem"] == "Seu plano Gratuito permite até 1 usuário."
    org = _org(db, "limitada-usuarios")
    org.plano = "site"
    db.commit()
    liberado = api.post(
        "/usuarios",
        {
            "usuario": "ajudante@limitada-usuarios.com",
            "nome": "Ajudante",
            "papel": "operador",
            "senha": SENHA,
        },
    )
    assert liberado.status_code == 201, liberado.text


def test_plano_efetivo_depois_do_vencimento(client, db):
    api = _api_org_gratuita(client, "vencida")
    org = _org(db, "vencida")
    org.plano = "site"
    org.plano_valido_ate = agora() - timedelta(days=4)
    db.commit()
    assinatura = api.get("/assinatura").json()
    assert assinatura["plano"] == "gratuito" and assinatura["limites"]["receitas"] == 5

    org.plano_valido_ate = agora() - timedelta(days=2)  # dentro da carência de 3 dias
    db.commit()
    assinatura = api.get("/assinatura").json()
    assert assinatura["plano"] == "site" and assinatura["limites"]["receitas"] == 100

    org.plano = "casa"
    org.plano_valido_ate = agora() - timedelta(days=90)
    db.commit()
    assinatura = api.get("/assinatura").json()
    assert assinatura["plano"] == "casa" and assinatura["isenta"] is True
    assert assinatura["limites"]["receitas"] is None


# --------------------------------------------------------------------- planos-url


def _completar_dados(api: Api):
    resposta = api.c.put(
        "/api/v1/padaria",
        json={
            "razao_social": "Padaria Exemplo LTDA",
            "cnpj": cnpj_de_teste(),
            "endereco": "Rua das Flores, 100",
            "telefone": "11 99999-0000",
            "responsavel": "Maria",
        },
        headers=api.h,
    )
    assert resposta.status_code == 200, resposta.text
    return resposta


def test_planos_url_exige_dono_e_dados_completos(client, db):
    api = _api_org_gratuita(client, "contrata")
    antes = api.get("/assinatura/planos-url")
    assert antes.status_code == 422
    assert antes.json()["detail"]["codigo"] == "dados_incompletos"

    _completar_dados(api)
    resposta = api.get("/assinatura/planos-url")
    assert resposta.status_code == 200, resposta.text
    partes = urlsplit(resposta.json()["url"])
    assert f"{partes.scheme}://{partes.netloc}{partes.path}" == (
        "https://actionhub.com.br/checkout/recipes"
    )
    consulta = parse_qs(partes.query)
    assert consulta["email"] == ["dono@contrata.com"]
    assert consulta["return_origin"] == ["https://gestao.lojadepaes.com.br"]
    assert consulta["return_to"] == ["/gestao/plano?pago=1"]
    pendente = db.scalar(select(AssinaturaPendente))
    assert pendente is not None and pendente.email == "dono@contrata.com"


def test_put_padaria_valida_cnpj_e_so_dono(client, db):
    api = _api_org_gratuita(client, "dados")
    invalido = api.c.put(
        "/api/v1/padaria", json={"cnpj": "11.111.111/1111-11"}, headers=api.h
    )
    assert invalido.status_code == 422
    assert invalido.json()["detail"]["codigo"] == "documento_invalido"
    assert invalido.json()["detail"]["mensagem"].startswith("CNPJ inválido")

    criar_usuario("operador@dados.com", SENHA, "operador", org="dados")
    from app.main import create_app
    from fastapi.testclient import TestClient

    from tests.conftest import abrir_sessao

    with TestClient(create_app(), base_url="http://testserver") as outro:
        dados_op = abrir_sessao(outro, "operador@dados.com")
        negado = outro.put(
            "/api/v1/padaria",
            json={"telefone": "11 98888-0000"},
            headers={"X-CSRF-Token": dados_op["csrf"]},
        )
        assert negado.status_code == 403


# --------------------------------------------------------------------- webhook


def _webhook(client, payload, *, event_type="CONTRACT_ACTIVATED", secret=SEGREDO_HUB,
             chave=None, exp=None):
    corpo_jwt = {
        "iss": "leaction-hub",
        "event_type": event_type,
        "app_id": "recipes",
        "payload": payload,
        "exp": int(time.time()) + 3600 if exp is None else exp,
    }
    if chave:
        corpo_jwt["idempotency_key"] = chave
    token = assinar_hs256(corpo_jwt, secret)
    return client.post(
        "/api/v1/hub/webhook",
        json={
            "event_type": event_type,
            "app_id": "recipes",
            "idempotency_key": chave,
            "payload": payload,
            "token": token,
        },
        headers={"Authorization": f"Bearer {token}"},
    )


def test_webhook_jwt_invalido(client):
    sem_token = client.post("/api/v1/hub/webhook", json={"event_type": "CONTRACT_ACTIVATED"})
    assert sem_token.status_code == 401
    errado = _webhook(client, {"subject_id": "x@padaria.com"}, secret="outro-segredo")
    assert errado.status_code == 401
    vencido = _webhook(client, {"subject_id": "x@padaria.com"}, exp=int(time.time()) - 60)
    assert vencido.status_code == 401


def test_webhook_troca_plano_pela_intencao_e_e_idempotente(client, db):
    api = _api_org_gratuita(client, "webhookada")
    _completar_dados(api)
    assert api.get("/assinatura/planos-url").status_code == 200

    validade = (agora() + timedelta(days=30)).isoformat()
    payload = {
        "subject_id": "dono@webhookada.com",
        "sku": "RECIPES_SITE",
        "direitos": {"nivel": "site", "receitas": 100, "usuarios": 5, "unidades": 1},
        "valid_until": validade,
        "order_id": "pedido-1",
    }
    resposta = _webhook(client, payload, chave="order_pedido-1_activation")
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["result"]["handled"] is True
    org = _org(db, "webhookada")
    db.refresh(org)
    assert org.plano == "site" and org.plano_valido_ate is not None

    repetido = _webhook(
        client,
        {**payload, "direitos": {"nivel": "rede"}, "sku": "RECIPES_REDE"},
        chave="order_pedido-1_activation",
    )
    assert repetido.status_code == 200 and repetido.json()["idempotente"] is True
    db.refresh(org)
    assert org.plano == "site"  # a repetição não troca de novo


def test_webhook_sem_intencao_usa_a_unica_padaria_do_dono(client, db):
    criar_org("solitaria", plano="gratuito", fonte_loja=False)
    criar_usuario("solo@padaria.com", SENHA, "dono", org="solitaria")
    payload = {
        "subject_id": "solo@padaria.com",
        "sku": "RECIPES_INDIVIDUAL",
        "order_id": "pedido-2",
    }
    resposta = _webhook(client, payload, chave="order_pedido-2_activation")
    assert resposta.status_code == 200 and resposta.json()["result"]["handled"] is True
    org = _org(db, "solitaria")
    db.refresh(org)
    assert org.plano == "individual"


def test_webhook_com_duas_padarias_nao_troca_nada(client, db):
    criar_org("dupla-a", plano="gratuito", fonte_loja=False)
    criar_org("dupla-b", plano="gratuito", fonte_loja=False)
    criar_usuario("duplo@padaria.com", SENHA, "dono", org="dupla-a")
    with Session(get_engine()) as sessao:
        usuario = sessao.scalar(select(Usuario).where(Usuario.usuario == "duplo@padaria.com"))
        org_b = sessao.scalar(select(Organizacao).where(Organizacao.nome_curto == "dupla-b"))
        sessao.add(Membro(usuario_id=usuario.id, organizacao_id=org_b.id, papel="dono"))
        sessao.commit()
    payload = {"subject_id": "duplo@padaria.com", "sku": "RECIPES_SITE", "order_id": "pedido-3"}
    resposta = _webhook(client, payload, chave="order_pedido-3_activation")
    assert resposta.status_code == 200
    assert resposta.json()["result"]["handled"] is False
    for nome_curto in ("dupla-a", "dupla-b"):
        org = _org(db, nome_curto)
        db.refresh(org)
        assert org.plano == "gratuito"


def test_webhook_evento_desconhecido_responde_200(client):
    resposta = _webhook(
        client, {"subject_id": "x@padaria.com"}, event_type="ALGUM_EVENTO", chave="chave-x"
    )
    assert resposta.status_code == 200
    assert resposta.json()["result"]["handled"] is False


# --------------------------------------------------------------------- GESTAO-031


def _definir_contato(usuario_login: str, contato: str) -> None:
    with Session(get_engine()) as sessao:
        usuario = sessao.scalar(select(Usuario).where(Usuario.usuario == usuario_login))
        usuario.email_contato = contato
        sessao.commit()


def test_codigo_aceita_usuario_sem_arroba(client, monkeypatch):
    """O admin entra com `oscar`: o código vai para a caixa de contato dele."""
    criar_usuario("oscar", SENHA, org=None, admin_plataforma=True)
    _definir_contato("oscar", "caixa.real@exemplo.com")
    envios: list[tuple[str, str]] = []
    monkeypatch.setattr(
        codigos,
        "_enviar_codigo_email",
        lambda para, codigo: envios.append((para, codigo)) or "ok",
    )
    resposta = client.post("/api/v1/auth/codigo", json={"email": "oscar"})
    assert resposta.status_code == 204, resposta.text
    assert [para for para, _ in envios] == ["caixa.real@exemplo.com"]

    entrada = client.post(
        "/api/v1/auth/entrar-codigo", json={"email": "oscar", "codigo": envios[0][1]}
    )
    assert entrada.status_code == 200, entrada.text
    assert entrada.json()["usuario"] == "oscar"
    assert entrada.json()["precisa_padaria"] is False  # admin da plataforma não cria padaria


def test_codigo_para_contato_unico_entra_na_conta(client, db, monkeypatch):
    """Quem digita a caixa de contato (de uma conta só) entra nessa conta."""
    criar_usuario("bia@padaria.com", SENHA, "dono")
    _definir_contato("bia@padaria.com", "caixa@exemplo.com")
    envios: list[tuple[str, str]] = []
    monkeypatch.setattr(
        codigos,
        "_enviar_codigo_email",
        lambda para, codigo: envios.append((para, codigo)) or "ok",
    )
    resposta = client.post("/api/v1/auth/codigo", json={"email": "caixa@exemplo.com"})
    assert resposta.status_code == 204, resposta.text
    assert [para for para, _ in envios] == ["caixa@exemplo.com"]

    entrada = client.post(
        "/api/v1/auth/entrar-codigo",
        json={"email": "caixa@exemplo.com", "codigo": envios[0][1]},
    )
    assert entrada.status_code == 200, entrada.text
    assert entrada.json()["usuario"] == "bia@padaria.com"
    assert db.scalar(select(Usuario).where(Usuario.usuario == "caixa@exemplo.com")) is None


def test_codigo_para_contato_compartilhado_nao_gera_codigo(client, db, monkeypatch):
    """Caixa de duas contas: nada de código; a caixa recebe os usuários ligados a ela."""
    criar_usuario("mae@padaria.com", SENHA, "dono")
    criar_usuario("filho@padaria.com", SENHA, "operador")
    _definir_contato("mae@padaria.com", "familia@exemplo.com")
    _definir_contato("filho@padaria.com", "familia@exemplo.com")
    codigos_enviados: list[str] = []
    orientacoes: list[tuple[list[str], str]] = []
    monkeypatch.setattr(
        codigos,
        "_enviar_codigo_email",
        lambda para, codigo: codigos_enviados.append(para) or "ok",
    )
    monkeypatch.setattr(
        codigos,
        "_enviar_orientacao",
        lambda db_, usuarios, destino: orientacoes.append(
            ([u.usuario for u in usuarios], destino)
        )
        or "ok",
    )
    resposta = client.post("/api/v1/auth/codigo", json={"email": "familia@exemplo.com"})
    assert resposta.status_code == 204, resposta.text
    assert codigos_enviados == []
    assert orientacoes == [
        (["filho@padaria.com", "mae@padaria.com"], "familia@exemplo.com")
    ]
    usaveis = db.scalars(
        select(CodigoAcesso).where(
            CodigoAcesso.email == "familia@exemplo.com", CodigoAcesso.usado_em.is_(None)
        )
    ).all()
    assert usaveis == []
    entrada = client.post(
        "/api/v1/auth/entrar-codigo",
        json={"email": "familia@exemplo.com", "codigo": "123456"},
    )
    assert entrada.status_code == 401
    assert db.scalar(select(Usuario).where(Usuario.usuario == "familia@exemplo.com")) is None


def test_limite_de_pedidos_responde_429(client):
    criar_usuario("dona@padaria.com", SENHA, "dono")
    for _ in range(5):
        assert client.post("/api/v1/auth/codigo", json={"email": "dona@padaria.com"}).status_code == 204
    sexta = client.post("/api/v1/auth/codigo", json={"email": "dona@padaria.com"})
    assert sexta.status_code == 429
    assert sexta.json()["detail"]["codigo"] == "limite_pedidos"


def test_primeira_padaria_com_nome_da_pessoa(client, db):
    resposta = _entrar_com_codigo(client, "ana@padaria.com")
    csrf = {"X-CSRF-Token": resposta.json()["csrf"]}
    criada = client.post(
        "/api/v1/padarias",
        json={"nome": "Padaria da Ana", "nome_pessoa": "Ana Maria"},
        headers=csrf,
    )
    assert criada.status_code == 201, criada.text
    assert criada.json()["nome"] == "Ana Maria"
    usuario = db.scalar(select(Usuario).where(Usuario.usuario == "ana@padaria.com"))
    assert usuario.nome == "Ana Maria"


def test_codigo_vencido_aos_31_minutos(client, db):
    criar_usuario("trinta1@padaria.com", SENHA, "dono")
    codigo = _codigo("trinta1@padaria.com")
    db.execute(
        update(CodigoAcesso)
        .where(CodigoAcesso.email == "trinta1@padaria.com")
        .values(expira_em=agora() - timedelta(minutes=1))  # 31 min de um código de 30
    )
    db.commit()
    resposta = client.post(
        "/api/v1/auth/entrar-codigo", json={"email": "trinta1@padaria.com", "codigo": codigo}
    )
    assert resposta.status_code == 401
    assert resposta.json()["detail"] == {
        "codigo": "codigo_vencido",
        "mensagem": "Este código venceu. Peça um código novo.",
    }


def test_codigo_ainda_vale_aos_29_minutos(client, db):
    criar_usuario("vinte9@padaria.com", SENHA, "dono")
    codigo = _codigo("vinte9@padaria.com")
    db.execute(
        update(CodigoAcesso)
        .where(CodigoAcesso.email == "vinte9@padaria.com")
        .values(expira_em=agora() + timedelta(minutes=1))  # 29 min de um código de 30
    )
    db.commit()
    resposta = client.post(
        "/api/v1/auth/entrar-codigo", json={"email": "vinte9@padaria.com", "codigo": codigo}
    )
    assert resposta.status_code == 200, resposta.text


def test_reenvio_depois_de_vencido_e_o_antigo_fica_invalido(client, db):
    criar_usuario("reen@padaria.com", SENHA, "dono")
    antigo = _codigo("reen@padaria.com")
    db.execute(
        update(CodigoAcesso)
        .where(CodigoAcesso.email == "reen@padaria.com")
        .values(expira_em=agora() - timedelta(minutes=1))
    )
    db.commit()
    novo = _codigo("reen@padaria.com")
    assert novo and novo != antigo
    entra = client.post(
        "/api/v1/auth/entrar-codigo", json={"email": "reen@padaria.com", "codigo": novo}
    )
    assert entra.status_code == 200, entra.text
    velho = client.post(
        "/api/v1/auth/entrar-codigo", json={"email": "reen@padaria.com", "codigo": antigo}
    )
    assert velho.status_code == 401
    assert velho.json()["detail"]["codigo"] == "codigo_invalido"


def test_get_padaria_devolve_os_dados(client, db):
    api = _api_org_gratuita(client, "leitura")
    _completar_dados(api)
    resposta = api.get("/padaria")
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["razao_social"] == "Padaria Exemplo LTDA"
    assert corpo["cnpj_formatado"] and corpo["cnpj_formatado"].count(".") == 2
    assert corpo["endereco"] == "Rua das Flores, 100"
    assert corpo["dados_completos"] is True
