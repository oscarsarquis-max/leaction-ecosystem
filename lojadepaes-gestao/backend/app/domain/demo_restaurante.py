"""RECIPO-11 — Restaurante Modelo (demonstração de restaurante no Recipo).

Comando de administração (ver `app.cli`): `semear-restaurante --arquivo restaurante-modelo.yaml`.

* Cria a organização `restaurante-modelo` com o tipo de negócio restaurante (as mesmas sementes do
  cadastro: turnos Almoço e Jantar, perdas 0 % e a Despensa) e liga o gestor como dono.
* Se o gestor já existe (entrou alguma vez pelo código), aproveita a conta; senão, cria sem senha
  utilizável: a entrada é pelo código enviado ao e-mail, como para qualquer pessoa.
* Grava tudo **pelas rotas da API**, em processo, com uma sessão interna do gestor: as mesmas
  validações e as mesmas contas das telas. Nada de INSERT direto nos dados do restaurante.
* Só escreve na organização `restaurante-modelo`. Se ela já tiver ingrediente, entrada, produto ou
  receita, para sem gravar nada. Não toca na Padaria Modelo (`demo`) nem em outra organização.
* As datas são relativas ao dia em que roda: compras e operação dos últimos dias, programação daqui
  em diante.
"""

from __future__ import annotations

import secrets
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.auth import COOKIE_SESSAO, _emitir_sessao, gerar_hash_senha, normalizar_usuario
from app.domain.demo import (
    DemoInvalida,
    _Api,
    _brl,
    _ClienteEmProcesso,
    _num_br,
    _sessao,
    contagens_da_organizacao,
)
from app.domain.normalizacao import normalizar
from app.models.estoque import Local
from app.models.organizacao import Membro, Organizacao
from app.models.usuarios import Usuario

NOME_CURTO = "restaurante-modelo"
DIAS_SEG_A_SAB = [0, 1, 2, 3, 4, 5]  # convenção da casa: 0 = segunda … 6 = domingo


def _dec(valor: object) -> Decimal:
    return Decimal(str(valor))


def ler_arquivo(caminho: str | Path) -> dict:
    caminho = Path(caminho)
    try:
        dados = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    except OSError as exc:
        raise DemoInvalida(f"não consegui ler o arquivo {caminho}: {exc}") from None
    except yaml.YAMLError as exc:
        raise DemoInvalida(f"YAML inválido em {caminho}: {exc}") from None
    if not isinstance(dados, dict):
        raise DemoInvalida("o arquivo precisa ser um mapa YAML")
    org = dados.get("organizacao") or {}
    if str(org.get("nome_curto") or "").strip().lower() != NOME_CURTO:
        raise DemoInvalida(
            f"este comando só semeia a organização '{NOME_CURTO}' "
            f"(o arquivo traz nome_curto={org.get('nome_curto')!r}); nada foi gravado"
        )
    if str(org.get("segmento") or "") != "restaurante":
        raise DemoInvalida("o arquivo precisa ter segmento: restaurante; nada foi gravado")
    return dados


# ---------------------------------------------------------------- organização e gestor


def _preparar_organizacao(db: Session, dados: dict) -> tuple[Organizacao, Usuario]:
    """Cria (ou retoma, se ainda vazia) a organização e liga o gestor como dono."""
    from app.domain.perdas import semear as semear_perdas
    from app.domain.producao import SEMENTES_RESTAURANTE, semear_fornadas

    org_d = dados["organizacao"]
    usu_d = dados["usuario"]
    login = normalizar_usuario(str(usu_d["login"]))

    org = db.scalar(select(Organizacao).where(Organizacao.nome_curto == NOME_CURTO))
    if org is not None:
        contagens = contagens_da_organizacao(db, NOME_CURTO)
        if any(
            contagens.get(chave) for chave in ("ingredientes", "entradas", "produtos", "receitas")
        ):
            raise DemoInvalida(f"a organização '{NOME_CURTO}' já tem dados; nada foi gravado")
        if org.segmento != "restaurante":
            raise DemoInvalida(
                f"a organização '{NOME_CURTO}' existe e não é restaurante; nada foi gravado"
            )
    else:
        org = Organizacao(
            nome=str(org_d["nome"]).strip(),
            nome_curto=NOME_CURTO,
            cnpj=None,
            fonte_loja=False,
            plano="casa",  # demonstração é isenta, como a Padaria Modelo
            segmento="restaurante",
            email_contato=(str(org_d.get("email_contato") or "").strip() or None),
        )
        db.add(org)
        db.flush()
        # As mesmas sementes do cadastro de restaurante (RECIPO-10).
        semear_perdas(db, org.id, processo=Decimal(0), coccao=Decimal(0))
        semear_fornadas(db, org.id, sementes=SEMENTES_RESTAURANTE)
        db.add(
            Local(
                organizacao_id=org.id,
                nome="Despensa",
                nome_normalizado=normalizar("Despensa"),
                padrao=True,
            )
        )
        db.flush()

    usuario = db.scalar(select(Usuario).where(Usuario.usuario == login))
    if usuario is None:
        # Sem senha utilizável: entra pelo código enviado ao e-mail, como qualquer pessoa.
        usuario = Usuario(
            usuario=login,
            nome=str(usu_d.get("nome") or login).strip()[:120],
            senha_hash=gerar_hash_senha(secrets.token_urlsafe(36)),
            email_contato=(str(usu_d.get("email_contato") or "").strip() or None),
        )
        db.add(usuario)
        db.flush()
    elif not usuario.ativo:
        raise DemoInvalida(f"o usuário '{login}' existe e está inativo; nada foi gravado")
    # Funções da organização (ex.: ficha técnica e menu novo), como na Padaria Modelo.
    from app.domain import funcoes

    for chave in dados.get("funcoes") or []:
        funcoes.definir(db, org.id, str(chave), True)
    vinculo = db.scalar(
        select(Membro).where(Membro.usuario_id == usuario.id, Membro.organizacao_id == org.id)
    )
    if vinculo is None:
        db.add(
            Membro(
                usuario_id=usuario.id,
                organizacao_id=org.id,
                papel=str(usu_d.get("papel") or "dono"),
            )
        )
    db.commit()
    return org, usuario


# ---------------------------------------------------------------- dados pelas rotas


def _semear_pelas_rotas(api: _Api, dados: dict, hoje: date) -> dict:
    ids: dict = {"ingredientes": {}, "produtos": {}, "familias": {}}

    locais = {lc["nome"]: lc["id"] for lc in api.pedir("GET", "/locais")}
    for local in dados.get("locais") or []:
        nome = str(local["nome"])
        if nome not in locais:
            locais[nome] = api.pedir("POST", "/locais", {"nome": nome, "padrao": False})["id"]

    for nome in dados.get("familias") or []:
        ids["familias"][str(nome)] = api.pedir("POST", "/familias", {"nome": str(nome)})["id"]

    # Ingredientes, com fator de correção, densidade (ml) e peso por unidade (un).
    specs = {str(s["nome"]): s for s in dados.get("ingredientes") or []}
    for nome, spec in specs.items():
        criado = api.pedir(
            "POST",
            "/ingredientes",
            {
                "nome": nome,
                "unidade_base": str(spec["unidade"]),
                "categoria": str(spec["categoria"]),
                "confirmado_inexistente": True,
            },
        )
        ids["ingredientes"][nome] = criado["id"]
        conversao = {}
        if spec.get("fc") is not None:
            conversao["fator_correcao"] = str(spec["fc"])
        if spec.get("densidade") is not None:
            conversao["densidade_g_ml"] = str(spec["densidade"])
        if spec.get("peso_un") is not None:
            conversao["peso_unidade_g"] = str(spec["peso_un"])
        if conversao:
            api.pedir("PATCH", f"/ingredientes/{criado['id']}", conversao)
    agua = api.pedir(
        "POST",
        "/ingredientes",
        {
            "nome": "Água",
            "unidade_base": "g",
            "categoria": "Líquidos",
            "confirmado_inexistente": True,
        },
    )
    ids["ingredientes"]["Água"] = agua["id"]

    # Compras: item novo na primeira vez; nas seguintes, o item que já existe (como na tela).
    def itens_conhecidos() -> dict[str, str]:
        return {i["nome"]: i["id"] for i in api.pedir("GET", "/catalogo")["itens"]}

    fornecedores: dict[str, str] = {}
    for entrada in dados.get("entradas") or []:
        nome = str(entrada.get("fornecedor") or "").strip()
        if nome and nome not in fornecedores:
            fornecedores[nome] = api.pedir("POST", "/fornecedores", {"nome": nome})["id"]

    itens = itens_conhecidos()
    for entrada in dados.get("entradas") or []:
        dia = hoje - timedelta(days=int(entrada["dias_atras"]))
        linhas = []
        for linha in entrada.get("linhas") or []:
            spec = specs[str(linha["ingrediente"])]
            embalagens = int(linha["embalagens"])
            base = {
                "quantidade": embalagens,
                "unidade": "emb",
                "validade": (dia + timedelta(days=int(linha["validade_dias"]))).isoformat(),
                "valor_pago": str(_dec(spec["preco"]) * embalagens),
            }
            if str(spec["item"]) in itens:
                linhas.append({"item_id": itens[str(spec["item"])], **base})
            else:
                linhas.append(
                    {
                        "item_nome": str(spec["item"]),
                        "marca": "",
                        "unidade_controle": "embalagem",
                        "conteudo_embalagem": str(spec["embalagem"]),
                        "ingrediente_id": ids["ingredientes"][str(spec["nome"])],
                        **base,
                    }
                )
        api.pedir(
            "POST",
            "/entradas",
            {
                "chave": f"restaurante-modelo-{entrada['chave']}",
                "data": dia.isoformat(),
                "local_id": locais[str(entrada["local"])],
                "motivo": str(entrada["motivo"]),
                "observacao": str(entrada.get("observacao") or ""),
                "fornecedor": str(entrada.get("fornecedor") or ""),
                "fornecedor_id": fornecedores.get(str(entrada.get("fornecedor") or "").strip()),
                "linhas": linhas,
            },
        )
        itens = itens_conhecidos()

    def linhas_da_receita(receita: list) -> list[dict]:
        saida = []
        for item in receita:
            nome, quantidade, unidade = str(item[0]), item[1], str(item[2])
            linha = {
                "ingrediente_id": ids["ingredientes"][nome],
                "quantidade": str(quantidade),
                "unidade": unidade,
            }
            if len(item) > 3:
                linha["observacao"] = str(item[3])
            saida.append(linha)
        return saida

    def perda(spec: dict | None) -> dict | None:
        if not spec:
            return None
        return {
            "percentual": str(spec["percentual"]),
            "origem": "manual",
            "motivo": str(spec["motivo"]),
        }

    # Preparos da casa: rendem em peso; a receita do prato os usa como ingrediente.
    for spec in dados.get("preparos") or []:
        nome = str(spec["nome"])
        criado = api.pedir(
            "POST",
            "/produtos",
            {
                "nome": nome,
                "modalidade": "produzido",
                "uso_venda": False,
                "uso_componente": True,
                "unidade_venda": "kg",
                "familia_id": ids["familias"].get("Bases da cozinha"),
                "confirmado_inexistente": True,
            },
        )
        ids["produtos"][nome] = criado["id"]
        corpo = {
            "linhas": linhas_da_receita(spec["receita"]),
            "modo_fazer": list(spec.get("modo_fazer") or []),
        }
        if spec.get("processo"):
            corpo["processo"] = perda(spec["processo"])
        api.pedir("PUT", f"/receitas/{criado['id']}", corpo)
        api.pedir("POST", f"/receitas/{criado['id']}/publicar", {})
        ids["ingredientes"][nome] = next(
            i["id"] for i in api.pedir("GET", "/ingredientes")["ingredientes"] if i["nome"] == nome
        )

    # Pratos: rendem porções.
    for spec in dados.get("pratos") or []:
        nome = str(spec["nome"])
        criado = api.pedir(
            "POST",
            "/produtos",
            {
                "nome": nome,
                "modalidade": "produzido",
                "uso_venda": True,
                "uso_componente": False,
                "unidade_venda": "un",
                "familia_id": ids["familias"][str(spec["familia"])],
                "confirmado_inexistente": True,
            },
        )
        ids["produtos"][nome] = criado["id"]
        corpo = {
            "linhas": linhas_da_receita(spec["receita"]),
            "rendimento_quantidade": str(spec["porcoes"]),
            "rendimento_unidade": "un",
            "peso_unidade_g": None,
            "modo_fazer": list(spec.get("modo_fazer") or []),
        }
        if spec.get("coccao"):
            corpo["coccao"] = perda(spec["coccao"])
        api.pedir("PUT", f"/receitas/{criado['id']}", corpo)
        api.pedir("POST", f"/receitas/{criado['id']}/publicar", {})

    # Custos: quilos do mês, regra geral, custos fixos e o preço do cardápio de cada prato.
    custos = dados.get("custos") or {}
    regra = custos.get("regra_geral")
    api.pedir(
        "PUT",
        "/custos/parametros",
        {
            "massa_mensal_kg": str(custos["quilos_por_mes"]),
            "regra": {"tipo": regra["tipo"], "valor": str(regra["valor"])} if regra else None,
        },
    )
    for fixo in custos.get("fixos") or []:
        api.pedir(
            "POST",
            "/custos/fixos",
            {"nome": str(fixo["nome"]), "valor_mensal": str(fixo["valor_mensal"])},
        )
    for spec in dados.get("pratos") or []:
        api.pedir(
            "PUT",
            f"/custos/produtos/{ids['produtos'][str(spec['nome'])]}/preco",
            {"preco": str(spec["preco"])},
        )

    # Programações de segunda a sábado, nos turnos que nascem com o restaurante.
    historico = dados.get("historico") or {}
    inicio = hoje - timedelta(days=int(historico.get("dias") or 0) + 1)
    turnos = {f["nome"]: f["id"] for f in api.pedir("GET", "/producao/fornadas")["fornadas"]}
    for prog in dados.get("programacoes") or []:
        api.pedir(
            "POST",
            "/producao/programacoes",
            {
                "produto_id": ids["produtos"][str(prog["prato"])],
                "quantidade_por_fornada": int(prog["porcoes"]),
                "fornada_ids": [turnos[str(prog["turno"])]],
                "dias_semana": DIAS_SEG_A_SAB,
                "inicio": inicio.isoformat(),
                "fim": None,
                "ativa": True,
            },
        )
    ids["turnos"] = turnos
    return ids


def _operacao_passada(api: _Api, dados: dict, ids: dict, org_id, hoje: date) -> dict:
    """Gera as ordens programadas dos últimos dias, conclui com o que ficou pronto e lança as vendas."""
    from app.db.escopo import ativar_escopo
    from app.domain.producao import garantir_ordens

    historico = dados.get("historico") or {}
    dias = int(historico.get("dias") or 0)
    perda_pronto = [int(x) for x in historico.get("perda_pronto") or [0]]
    sobra = [int(x) for x in historico.get("sobra") or [0]]
    precos = {str(p["nome"]): _dec(p["preco"]) for p in dados.get("pratos") or []}
    nomes = {pid: nome for nome, pid in ids["produtos"].items()}
    resumo = {"dias": 0, "ordens": 0, "vendas": 0}
    if dias <= 0:
        return resumo
    with _sessao() as db:
        ativar_escopo(db, org_id)
        garantir_ordens(db, org_id, hoje=hoje - timedelta(days=dias), ate=hoje - timedelta(days=1))
        db.commit()
    for atras in range(dias, 0, -1):
        dia = hoje - timedelta(days=atras)
        ordens = [
            o
            for o in api.pedir("GET", f"/producao?de={dia.isoformat()}&ate={dia.isoformat()}")[
                "ordens"
            ]
            if o["data"] == dia.isoformat() and o["situacao"] == "planejada"
        ]
        if not ordens:
            continue
        ordens.sort(key=lambda o: (o["produto"], o["fornada_id"]))
        prontas = []
        vendido: dict[str, int] = {}
        for indice, ordem in enumerate(ordens):
            k = dia.toordinal() + indice
            pronto = max(0, int(ordem["unidades"]) - perda_pronto[k % len(perda_pronto)])
            prontas.append({"id": ordem["id"], "unidades_produzidas": pronto})
            vendido[ordem["produto_id"]] = vendido.get(ordem["produto_id"], 0) + max(
                0, pronto - sobra[k % len(sobra)]
            )
        api.pedir("POST", "/producao/ordens/concluir", {"ordens": prontas})
        linhas = [
            {"produto_id": pid, "vendido": str(qtd), "preco": str(precos[nomes[pid]])}
            for pid, qtd in sorted(vendido.items(), key=lambda par: nomes[par[0]])
            if nomes.get(pid) in precos
        ]
        api.pedir("PUT", "/relatorios/vendas-dia", {"data": dia.isoformat(), "linhas": linhas})
        resumo["dias"] += 1
        resumo["ordens"] += len(prontas)
        resumo["vendas"] += len(linhas)
    with _sessao() as db:
        ativar_escopo(db, org_id)
        garantir_ordens(db, org_id, hoje=hoje)
        db.commit()
    return resumo


def _relatorios(api: _Api, dados: dict) -> int:
    criados = 0
    for spec in dados.get("relatorios") or []:
        graficos = {str(c) for c in spec.get("graficos") or []}
        api.pedir(
            "POST",
            "/relatorios/modelos",
            {
                "titulo": str(spec["titulo"]),
                "periodicidade": str(spec["periodicidade"]),
                "campos": [{"id": str(c), "grafico": str(c) in graficos} for c in spec["campos"]],
                "agrupar": str(spec.get("agrupar") or "nenhum"),
                "grafico": str(spec.get("grafico") or "barras"),
                "papeis": [str(p) for p in spec.get("papeis") or ["dono"]],
            },
        )
        criados += 1
    return criados


def _tabela(api: _Api, dados: dict) -> str:
    visao = api.pedir("GET", "/custos")
    por_nome = {p["nome"]: p for p in visao["produtos"]}
    params = visao["parametros"]
    linhas = [
        "Restaurante Modelo (demonstração) — custos por porção",
        f"custo_fixo_total: {_brl(params['custo_fixo_total'])}",
        "custo_fixo_por_kg: "
        + (_brl(params["custo_fixo_por_kg"]) if params["custo_fixo_por_kg"] is not None else "—"),
        "prato\tporções\tpeso final (g)\tingredientes/porção\trateio\tcusto total\tpreço\tresultado",
    ]
    parciais = []
    for spec in dados.get("pratos") or []:
        nome = str(spec["nome"])
        linha = por_nome.get(nome)
        if linha is None:
            linhas.append(f"{nome}\t(sem linha de custos)")
            continue
        receita = api.pedir("GET", f"/receitas/{linha['produto_id']}")
        peso_final = (receita.get("perdas") or {}).get("peso_final_g")
        proprio = linha.get("preco_proprio") or {}
        if linha.get("custo_parcial"):
            parciais.append(nome)
        linhas.append(
            "\t".join(
                [
                    nome,
                    str(spec["porcoes"]),
                    _num_br(peso_final, 1) if peso_final is not None else "—",
                    _brl(linha["custo_variavel"]) if linha["custo_variavel"] is not None else "—",
                    _brl(linha["rateio"]) if linha["rateio"] is not None else "—",
                    _brl(linha["custo_total"]) if linha["custo_total"] is not None else "—",
                    _brl(proprio.get("preco")) if proprio.get("preco") is not None else "—",
                    _brl(proprio.get("resultado")) if proprio.get("resultado") is not None else "—",
                ]
            )
        )
    if parciais:
        linhas.append("custo_parcial: " + ", ".join(parciais))
    return "\n".join(linhas)


def semear_restaurante(arquivo: str | Path, *, hoje: date | None = None) -> str:
    """Semeia o Restaurante Modelo e devolve o resumo (texto) para o CLI imprimir."""
    dados = ler_arquivo(arquivo)
    settings = get_settings()
    if not settings.session_ready:
        raise DemoInvalida(
            "a sessão não está configurada (GESTAO_SESSION_SECRET); nada foi gravado"
        )
    from app.domain.estoque import hoje_em

    hoje = hoje or hoje_em(settings.bakery_timezone)

    with _sessao() as db:
        org, usuario = _preparar_organizacao(db, dados)
        org_id, usuario_id = org.id, usuario.id

    # Sessão interna do gestor, já na organização do restaurante (ele pode ter outras).
    with _sessao() as db:
        gestor = db.get(Usuario, usuario_id)
        assert gestor is not None
        token, csrf, sessao_db = _emitir_sessao(
            db, settings, gestor, cliente="cli-semear-restaurante"
        )
        sessao_db.organizacao_id = org_id
        db.commit()

    from app.main import create_app

    client = _ClienteEmProcesso(create_app())
    client.cookies[COOKIE_SESSAO] = token
    api = _Api(client, csrf)
    ids = _semear_pelas_rotas(api, dados, hoje)
    operacao = _operacao_passada(api, dados, ids, org_id, hoje)
    modelos = _relatorios(api, dados)

    with _sessao() as db:
        contagens = contagens_da_organizacao(db, NOME_CURTO)
    resumo = [
        _tabela(api, dados),
        f"operação: {operacao['dias']} dias, {operacao['ordens']} ordens concluídas, {operacao['vendas']} linhas de venda",
        f"relatórios montados: {modelos}",
        "contagens: " + ", ".join(f"{k}={v}" for k, v in sorted(contagens.items())),
    ]
    return "\n".join(resumo)
