"""RECIPO-11: o Restaurante Modelo, semeado pelas rotas com o arquivo versionado."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.domain import demo_restaurante
from app.domain.demo import DemoInvalida
from app.models.organizacao import Membro, Organizacao
from app.models.usuarios import Usuario
from sqlalchemy import select

from tests.conftest import criar_org

ARQUIVO = Path(__file__).resolve().parents[2] / "deploy" / "demo" / "restaurante-modelo.yaml"
HOJE = date(2026, 12, 22)  # uma terça-feira


def _sessao():
    from app.db.session import get_engine
    from sqlalchemy.orm import Session

    return Session(get_engine(), expire_on_commit=False)


def test_semeia_o_restaurante_e_nao_toca_na_padaria(client):
    padaria = criar_org("demo", fonte_loja=False)
    resumo = demo_restaurante.semear_restaurante(ARQUIVO, hoje=HOJE)
    print(resumo)
    assert "custo_parcial" not in resumo
    with _sessao() as db:
        org = db.scalar(select(Organizacao).where(Organizacao.nome_curto == "restaurante-modelo"))
        assert org is not None and org.segmento == "restaurante" and org.plano == "casa"
        gestor = db.scalar(select(Usuario).where(Usuario.usuario == "claudiogholanda@gmail.com"))
        assert gestor is not None
        vinculo = db.scalar(
            select(Membro).where(Membro.usuario_id == gestor.id, Membro.organizacao_id == org.id)
        )
        assert vinculo is not None and vinculo.papel == "dono"
        assert db.get(Organizacao, padaria).segmento == "padaria"
    # De novo: para sem gravar nada.
    with pytest.raises(DemoInvalida, match="já tem dados"):
        demo_restaurante.semear_restaurante(ARQUIVO, hoje=HOJE)


def test_aproveita_o_gestor_que_ja_entrou_pelo_codigo(client):
    from app.domain.auth import gerar_hash_senha

    with _sessao() as db:
        db.add(
            Usuario(
                usuario="claudiogholanda@gmail.com",
                nome="Claudio",
                senha_hash=gerar_hash_senha("x" * 20),
            )
        )
        db.commit()
    demo_restaurante.semear_restaurante(ARQUIVO, hoje=HOJE)
    with _sessao() as db:
        assert (
            len(
                list(
                    db.scalars(
                        select(Usuario).where(Usuario.usuario == "claudiogholanda@gmail.com")
                    )
                )
            )
            == 1
        )


def test_arquivo_de_outra_organizacao_para(tmp_path):
    outro = tmp_path / "x.yaml"
    outro.write_text("organizacao: {nome_curto: demo, segmento: restaurante}\n", encoding="utf-8")
    with pytest.raises(DemoInvalida, match="restaurante-modelo"):
        demo_restaurante.ler_arquivo(outro)


def _consumo(nome_produto: str, unidades: int):
    from app.db.escopo import ativar_escopo
    from app.domain.producao import calcular_foto, consumo_base
    from app.models.estoque import Ingrediente
    from app.models.produtos import Produto

    with _sessao() as db:
        produto = db.scalar(select(Produto).where(Produto.nome == nome_produto))
        ativar_escopo(db, produto.organizacao_id)
        foto = calcular_foto(db, produto.id, unidades)
        consumo, avisos = consumo_base(db, produto.id, unidades)
        return foto, {db.get(Ingrediente, k).nome: v for k, v in consumo.items()}, avisos


def test_ml_e_un_entram_na_escala_e_o_preparo_reparte_pelo_que_rende(client):
    demo_restaurante.semear_restaurante(ARQUIVO, hoje=HOJE)
    # Pudim: 790 g de leite condensado, 790 ml de leite (1,03 g/ml), 6 ovos (50 g), 200 g de açúcar.
    # Antes, ml e un ficavam fora da massa e a escala de 12 porções saía 2,12× maior.
    foto, consumo, avisos = _consumo("Pudim de leite", 12)
    assert avisos == []
    massa = Decimal(790) + Decimal(790) * Decimal("1.03") + Decimal(6) * Decimal(50) + Decimal(200)
    assert Decimal(foto["massa_receita_g"]) == massa
    fator = Decimal(foto["fator"])
    assert fator == Decimal(foto["massa_necessaria_g"]) / massa
    assert consumo["Leite integral"] == Decimal(790) * fator
    assert consumo["Ovo"] == Decimal(6) * fator
    linhas = {linha["nome"]: linha for linha in foto["linhas"]}
    assert linhas["Leite integral"]["texto"].endswith(" ml")
    assert linhas["Ovo"]["texto"].endswith(" un")
    # Filé: 1.500 g de arroz pronto por 10 porções. O arroz rende 2.356 g de 2.618,6 g crus (10 % evapora):
    # o arroz cru consumido é 1.500 × fator × 1.000 / 2.356, e não / 2.618,6.
    foto, consumo, avisos = _consumo("Filé de frango grelhado", 10)
    assert avisos == []
    fator = Decimal(foto["fator"])
    assert consumo["Arroz branco tipo 1"] == Decimal(1500) * fator * Decimal(1000) / Decimal(2356)
    # O preparo com água tem custo (a água custa zero, não "sem custo").
    with _sessao() as db:
        from app.db.escopo import ativar_escopo
        from app.domain.estoque import carregar_visao
        from app.domain.receitas import custo_por_base
        from app.models.estoque import Ingrediente

        arroz = db.scalar(select(Ingrediente).where(Ingrediente.nome == "Arroz branco"))
        ativar_escopo(db, arroz.organizacao_id)
        assert custo_por_base(db, carregar_visao(db), arroz) is not None
