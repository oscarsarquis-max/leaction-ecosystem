"""GESTAO-029: semear-demo e enviar-acesso da Padaria Modelo (demonstração)."""

import re

import pytest
from app import cli
from app.domain import demo
from app.models.usuarios import Usuario
from sqlalchemy import select

from tests.conftest import criar_org, criar_usuario, entrar

YAML_MINIMO = """
organizacao:
  nome: "Padaria Modelo (demonstração)"
  nome_curto: demo
  cnpj: "DE.MOP.ADA/RIA1-95"
  fonte_loja: false
  email_contato: homologador@leaction.com.br
usuario:
  login: homologador@leaction.com.br
  nome: "Homologador LeAction"
  papel: dono
  email_contato: homologador@leaction.com.br
locais:
  - { nome: Despensa, padrao: true }
  - { nome: "Câmara fria" }
perdas:
  - { tipo: coccao, familia: "Bolos", percentual: 10 }
ingredientes:
  - { nome: "Farinha de trigo tipo 1", categoria: Farinhas, item: "Farinha de trigo tipo 1 – saco 25 kg", conteudo_g: 25000 }
entradas:
  - chave: demo-029-teste
    data: 2026-11-28
    motivo: compra_sem_nota
    local: Despensa
    linhas:
      - { ingrediente: "Farinha de trigo tipo 1", embalagens: 1, valor_pago: 112.50, validade: 2027-03-31 }
ajustes: []
familias: ["Bolos"]
produtos:
  - nome: "Bolo simples"
    familia: "Bolos"
    preco_informado: 20.00
    faz: 2
    receita: { "Farinha de trigo tipo 1": 500, "Água": 300 }
custos:
  massa_mensal_kg: 100
  regra_geral: { tipo: markup, valor: 1.3 }
  regra_familia: { "Bolos": { tipo: margem, valor: 60 } }
  fixos:
    - { nome: "Aluguel", valor_mensal: 1000.00 }
programacoes:
  - { produto: "Bolo simples", fornada: "Manhã 05:00", quantidade: 2 }
"""


@pytest.fixture()
def arquivo(tmp_path):
    caminho = tmp_path / "demo.yaml"
    caminho.write_text(YAML_MINIMO, encoding="utf-8")
    return caminho


def test_semear_demo_cria_tudo_e_para_na_segunda_vez(arquivo, db):
    tabela = demo.semear_demo(arquivo)
    assert "Bolo simples" in tabela
    contagens = demo.contagens_da_organizacao(db, "demo")
    assert contagens["ingredientes"] == 2  # farinha + Água (sem estoque, sem custo)
    assert contagens["entradas"] == 1
    assert contagens["produtos"] == 1
    assert contagens["receitas"] == 1
    assert contagens["membros"] == 1

    with pytest.raises(demo.DemoInvalida, match="já tem dados; nada foi gravado"):
        demo.semear_demo(arquivo)
    assert demo.contagens_da_organizacao(db, "demo") == contagens


def test_semear_demo_retoma_organizacao_recem_criada(arquivo, db):
    """Organização 'demo' só com o nascimento (sem dado operacional): a semeadura continua."""
    from tests.conftest import criar_usuario

    criar_usuario(
        "homologador@leaction.com.br", "senha-provisoria-123", "dono", org="demo", fonte_loja=False
    )
    tabela = demo.semear_demo(arquivo)
    assert "Bolo simples" in tabela
    assert demo.contagens_da_organizacao(db, "demo")["produtos"] == 1


def test_semear_demo_nao_escreve_fora_da_demo(arquivo, db):
    criar_org("loja", fonte_loja=False)
    antes = demo.contagens_da_organizacao(db, "loja")
    demo.semear_demo(arquivo)
    assert demo.contagens_da_organizacao(db, "loja") == antes
    assert demo.contagens_da_organizacao(db, "demo")["produtos"] == 1


def test_enviar_acesso_senha_so_no_email(arquivo, db, monkeypatch, capsys):
    demo.semear_demo(arquivo)
    enviados = {}

    def falso_ses(*, de, para, assunto, corpo):
        enviados.update(de=de, para=para, assunto=assunto, corpo=corpo)
        return "simulado-teste-123"

    monkeypatch.setenv("GESTAO_SES_SIMULADO", "1")
    monkeypatch.setattr(demo, "_enviar_email_ses", falso_ses)
    hash_antes = db.scalar(
        select(Usuario.senha_hash).where(Usuario.usuario == "homologador@leaction.com.br")
    )
    assert cli.main(["enviar-acesso", "--usuario", "homologador@leaction.com.br"]) == 0
    saida = capsys.readouterr()
    assert saida.out.strip() == "enviado: simulado-teste-123"
    assert enviados["para"] == "homologador@leaction.com.br"
    assert enviados["assunto"] == "Acesso de demonstração – Recipo"
    assert enviados["corpo"].startswith("Acesso de demonstração ao Recipo\n")
    assert "Endereço: https://gestao.lojadepaes.com.br\n" in enviados["corpo"]
    assert "Loja de Pães" not in enviados["assunto"] and "Loja de Pães" not in enviados["corpo"]
    senha = re.search(r"Senha: (\S+)", enviados["corpo"]).group(1)
    assert len(senha) >= 20
    assert senha not in saida.out and senha not in saida.err
    db.expire_all()
    hash_depois = db.scalar(
        select(Usuario.senha_hash).where(Usuario.usuario == "homologador@leaction.com.br")
    )
    assert hash_depois != hash_antes and senha not in hash_depois


def test_receita_com_agua_sem_lote_nao_e_custo_parcial(client):
    """Água não é comprada: custo zero conhecido. O total é só o da farinha."""
    from tests.test_estoque import Api, farinha
    from tests.test_receitas import _produto, _put

    api = Api(client, entrar(client, "padeiro-agua-029", "dono"))
    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    assert api.entrada([farinha()]).status_code == 201  # 25 kg a R$ 4,50/kg
    agua_id = api.ingrediente("Água", "g", "Líquidos")  # sem entrada, sem lote, sem custo
    pao = _produto(api, "Pão com água 029")
    salvo = _put(
        api,
        pao["id"],
        linhas=[
            {"ingrediente_id": farinha_id, "quantidade": 1000, "unidade": "g"},
            {"ingrediente_id": agua_id, "quantidade": 600, "unidade": "g"},
        ],
        rendimento_quantidade=1,
        rendimento_unidade="un",
    )
    assert salvo.status_code == 200, salvo.text
    corpo = salvo.json()
    assert corpo["custo_parcial"] is False
    assert corpo["linhas_sem_custo"] == 0
    assert corpo["custo_total"] == pytest.approx(4.5)
    linha_agua = next(linha for linha in corpo["linhas"] if linha["nome"] == "Água")
    assert linha_agua["custo"] == 0


def test_html_do_email_leva_o_png_no_endereco_publico():
    html = demo.html_do_email("Olá\nlinha")
    assert 'src="https://gestao.lojadepaes.com.br/marca/recipo-horizontal-1200.png"' in html
    assert 'alt="Recipo"' in html
    assert "width=\"211\"" in html
    assert "Olá<br>" in html


def test_remetente_usa_gestao_ses_from(monkeypatch):
    monkeypatch.setenv("GESTAO_SES_FROM", "nao-responda@gestao.lojadepaes.com.br")
    monkeypatch.setenv("GESTAO_ACESSO_DE", "legado@leaction.com.br")
    assert demo._remetente() == "nao-responda@gestao.lojadepaes.com.br"
    monkeypatch.delenv("GESTAO_SES_FROM")
    assert demo._remetente() == "legado@leaction.com.br"


def test_enviar_acesso_sem_remetente_nao_muda_a_senha(db, monkeypatch):
    criar_usuario(
        "homologador@leaction.com.br", "senha-antiga-123", "dono", org="demo", fonte_loja=False
    )
    monkeypatch.delenv("GESTAO_SES_SIMULADO", raising=False)
    monkeypatch.delenv("GESTAO_SES_FROM", raising=False)
    monkeypatch.delenv("GESTAO_ACESSO_DE", raising=False)
    hash_antes = db.scalar(
        select(Usuario.senha_hash).where(Usuario.usuario == "homologador@leaction.com.br")
    )
    with pytest.raises(demo.DemoInvalida, match="remetente não configurado"):
        demo.enviar_acesso("homologador@leaction.com.br")
    db.expire_all()
    assert (
        db.scalar(select(Usuario.senha_hash).where(Usuario.usuario == "homologador@leaction.com.br"))
        == hash_antes
    )
