"""GESTAO-029 — Padaria Modelo (demonstração) para o homologador.

Dois comandos de administração (ver `app.cli`):

* `semear-demo`: cria a organização `demo`, o usuário dono e todos os dados do arquivo
  YAML **pelas rotas da API**, em processo, com uma sessão interna do próprio dono —
  as mesmas validações e os mesmos cálculos das telas. Nada de INSERT direto.
  Só escreve na organização `demo`; se ela já tiver dados, para sem gravar nada
  (uma `demo` recém-criada e ainda vazia, de uma tentativa interrompida, é retomada).
* `enviar-acesso`: gera uma senha forte dentro do processo, grava só o hash e envia
  a senha por e-mail (SES) para o próprio login. A senha nunca aparece em saída,
  log ou retorno — só existe dentro do processo e no corpo do e-mail.
"""

from __future__ import annotations

import os
import secrets
import string
from datetime import date
from decimal import Decimal
from pathlib import Path

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.domain import cnpj as cnpj_dom
from app.domain.auth import COOKIE_SESSAO, _emitir_sessao, gerar_hash_senha, normalizar_usuario
from app.domain.normalizacao import normalizar
from app.models.estoque import Entrada, Ingrediente, Local
from app.models.organizacao import Membro, Organizacao
from app.models.produtos import Produto
from app.models.usuarios import Usuario

NOME_CURTO_DEMO = "demo"
ASSUNTO_ACESSO = "Acesso de demonstração – Recipo"


def url_publica() -> str:
    return get_settings().url_publica.strip().rstrip("/")
DIAS_SEG_A_SAB = [0, 1, 2, 3, 4, 5]  # convenção da casa: 0 = segunda … 6 = domingo


class DemoInvalida(Exception):
    """O comando parou antes de concluir. A mensagem é segura para mostrar (sem senha)."""


def _sessao() -> Session:
    return Session(get_engine(), expire_on_commit=False)


def _dec(valor: object) -> Decimal:
    return Decimal(str(valor))


def _num_br(valor: object, casas: int = 2) -> str:
    """Número em pt-BR: 1234.5 -> '1.234,50' (com `casas` decimais)."""
    numero = _dec(valor).quantize(Decimal(1).scaleb(-casas))
    texto = f"{numero:,.{casas}f}"  # 1,234.50 no formato en-US
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def _brl(valor: object) -> str:
    return f"R$ {_num_br(valor)}"


def _rotulo_regra(regra: dict | None, origem: str | None) -> str:
    if not regra:
        return "—"
    onde = {"produto": "produto", "familia": "família", "geral": "geral"}.get(origem or "", origem or "")
    valor_txt = format(_dec(regra["valor"]).normalize(), "f").replace(".", ",")
    if regra["tipo"] == "margem":
        return f"margem {valor_txt} % ({onde})"
    return f"markup {valor_txt} ({onde})"


# ---------------------------------------------------------------- arquivo


def ler_arquivo(caminho: str | Path) -> dict:
    caminho = Path(caminho)
    try:
        dados = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    except OSError as exc:
        raise DemoInvalida(f"não consegui ler o arquivo {caminho}: {exc}") from None
    except yaml.YAMLError as exc:
        raise DemoInvalida(f"YAML inválido em {caminho}: {exc}") from None
    if not isinstance(dados, dict):
        raise DemoInvalida("o arquivo da demonstração precisa ser um mapa YAML")
    org = dados.get("organizacao") or {}
    if str(org.get("nome_curto") or "").strip().lower() != NOME_CURTO_DEMO:
        raise DemoInvalida(
            "este comando só semeia a organização 'demo' "
            f"(o arquivo traz nome_curto={org.get('nome_curto')!r}); nada foi gravado"
        )
    return dados


# ---------------------------------------------------------------- semear


def _criar_organizacao_e_usuario(db: Session, dados: dict) -> tuple[Organizacao, Usuario]:
    """Mesmo caminho do `criar-organizacao`/`criar-usuario` do CLI (sementes da casa)."""
    org_d = dados["organizacao"]
    usu_d = dados["usuario"]
    try:
        cnpj = cnpj_dom.normalizar(str(org_d["cnpj"]))
    except cnpj_dom.CnpjInvalido as exc:
        raise DemoInvalida(str(exc)) from None
    org = Organizacao(
        nome=str(org_d["nome"]).strip(),
        nome_curto=NOME_CURTO_DEMO,
        cnpj=cnpj,
        fonte_loja=bool(org_d.get("fonte_loja", False)),
        plano="casa",  # demonstração é isenta (GESTAO-030)
        email_contato=(str(org_d.get("email_contato") or "").strip() or None),
    )
    db.add(org)
    db.flush()
    from app.domain.gigio.padroes import semear
    from app.domain.perdas import semear as semear_perdas
    from app.domain.producao import semear_fornadas

    semear(db, org.id)
    semear_perdas(db, org.id)
    semear_fornadas(db, org.id)
    db.add(
        Local(
            organizacao_id=org.id,
            nome="Despensa",
            nome_normalizado=normalizar("Despensa"),
            padrao=True,
        )
    )
    # Senha provisória aleatória: só o hash fica. O acesso real vem do `enviar-acesso`.
    usuario = Usuario(
        usuario=normalizar_usuario(str(usu_d["login"])),
        nome=str(usu_d.get("nome") or usu_d["login"]).strip()[:120],
        senha_hash=gerar_hash_senha(secrets.token_urlsafe(36)),
        email_contato=(str(usu_d.get("email_contato") or "").strip() or None),
    )
    db.add(usuario)
    db.flush()
    db.add(
        Membro(
            usuario_id=usuario.id,
            organizacao_id=org.id,
            papel=str(usu_d.get("papel") or "dono"),
        )
    )
    db.commit()
    return org, usuario


class _Resposta:
    def __init__(self, status: int, corpo: bytes) -> None:
        self.status_code = status
        self.content = corpo

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self):
        import json

        return json.loads(self.content.decode("utf-8"))


class _ClienteEmProcesso:
    """Transporte ASGI em processo, só com a biblioteca padrão.

    A imagem de produção não tem cliente HTTP de teste (httpx é dependência de
    desenvolvimento). Isto chama o aplicativo ASGI diretamente — as mesmas rotas,
    dependências, cookie e CSRF das telas — sem sair do processo.
    """

    def __init__(self, app) -> None:
        self.app = app
        self.cookies: dict[str, str] = {}

    def request(self, metodo: str, url: str, json=None, headers: dict | None = None) -> _Resposta:
        import asyncio
        import json as json_mod
        from urllib.parse import urlsplit

        partes = urlsplit(url)
        corpo = json_mod.dumps(json).encode("utf-8") if json is not None else b""
        bruto = [
            (b"host", b"testserver"),
            (b"accept", b"application/json"),
        ]
        if corpo:
            bruto.append((b"content-type", b"application/json"))
            bruto.append((b"content-length", str(len(corpo)).encode()))
        if self.cookies:
            bruto.append(
                (
                    b"cookie",
                    "; ".join(f"{k}={v}" for k, v in self.cookies.items()).encode(),
                )
            )
        for nome, valor in (headers or {}).items():
            bruto.append((nome.lower().encode(), str(valor).encode()))
        scope = {
            "type": "http",
            "http_version": "1.1",
            "method": metodo.upper(),
            "scheme": "http",
            "path": partes.path,
            "raw_path": partes.path.encode(),
            "query_string": partes.query.encode(),
            "root_path": "",
            "headers": bruto,
            "client": ("testclient", 50000),
            "server": ("testserver", 80),
        }
        mensagens: list[dict] = []
        enviado = False

        async def receive() -> dict:
            nonlocal enviado
            if not enviado:
                enviado = True
                return {"type": "http.request", "body": corpo, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(mensagem: dict) -> None:
            mensagens.append(mensagem)

        asyncio.run(self.app(scope, receive, send))
        status = 500
        partes_corpo: list[bytes] = []
        for mensagem in mensagens:
            if mensagem["type"] == "http.response.start":
                status = int(mensagem["status"])
            elif mensagem["type"] == "http.response.body":
                partes_corpo.append(mensagem.get("body", b""))
        return _Resposta(status, b"".join(partes_corpo))


class _Api:
    """Cliente HTTP em processo, autenticado com a sessão interna do dono da demo."""

    def __init__(self, client: _ClienteEmProcesso, csrf: str) -> None:
        self.c = client
        self.h = {"X-CSRF-Token": csrf}

    def pedir(self, metodo: str, rota: str, corpo: dict | None = None, esperado=(200, 201)):
        resposta = self.c.request(metodo, f"http://testserver/api/v1{rota}", json=corpo, headers=self.h)
        if resposta.status_code not in esperado:
            try:
                detalhe = resposta.json().get("detail")
            except Exception:
                detalhe = resposta.text[:300]
            raise DemoInvalida(f"{metodo} {rota} respondeu {resposta.status_code}: {detalhe}")
        return resposta.json() if resposta.content else {}


def semear_demo(arquivo: str | Path, *, hoje: date | None = None) -> str:
    """Semeia a Padaria Modelo e devolve a tabela de custos (texto) para o CLI imprimir."""
    dados = ler_arquivo(arquivo)
    settings = get_settings()
    if not settings.session_ready:
        raise DemoInvalida("a sessão não está configurada (GESTAO_SESSION_SECRET); nada foi gravado")
    login = normalizar_usuario(str((dados.get("usuario") or {})["login"]))

    with _sessao() as db:
        existente = db.scalar(
            select(Organizacao).where(Organizacao.nome_curto == NOME_CURTO_DEMO)
        )
        if existente is not None:
            # Já semeada (ou interrompida no meio)? Com qualquer dado operacional,
            # para sem gravar nada. Só o nascimento (organização + dono + sementes
            # da casa, sem ingrediente/entrada/produto/receita) pode ser retomado.
            contagens = contagens_da_organizacao(db, NOME_CURTO_DEMO)
            if any(
                contagens.get(chave)
                for chave in ("ingredientes", "entradas", "produtos", "receitas")
            ):
                raise DemoInvalida("a organização 'demo' já tem dados; nada foi gravado")
            org = existente
            usuario = db.scalar(select(Usuario).where(Usuario.usuario == login))
            if usuario is None:
                raise DemoInvalida(
                    "a organização 'demo' existe sem o usuário da demonstração; nada foi gravado"
                )
            if not db.scalar(
                select(Membro).where(
                    Membro.usuario_id == usuario.id, Membro.organizacao_id == org.id
                )
            ):
                raise DemoInvalida(
                    "o usuário da demonstração não é membro da 'demo'; nada foi gravado"
                )
        else:
            if db.scalar(select(Usuario).where(Usuario.usuario == login)):
                raise DemoInvalida(f"o usuário '{login}' já existe; nada foi gravado")
            cnpj = cnpj_dom.normalizar(str(dados["organizacao"]["cnpj"]))
            if db.scalar(select(Organizacao).where(Organizacao.cnpj == cnpj)):
                raise DemoInvalida(
                    "já existe uma organização com o CNPJ da demonstração; nada foi gravado"
                )
            org, usuario = _criar_organizacao_e_usuario(db, dados)
        org_id, usuario_id = org.id, usuario.id

    # Sessão interna do dono (sem senha: emitida em processo, como no login).
    with _sessao() as db:
        dono = db.get(Usuario, usuario_id)
        assert dono is not None
        token, csrf, _sessao_db = _emitir_sessao(db, settings, dono, cliente="cli-semear-demo")
        db.commit()

    from app.main import create_app

    client = _ClienteEmProcesso(create_app())
    client.cookies[COOKIE_SESSAO] = token
    api = _Api(client, csrf)
    _semear_pelas_rotas(api, dados)

    # gerar-ordens, só da demo (o comando `gerar-ordens` do CLI varre todas as organizações).
    from app.db.escopo import ativar_escopo
    from app.domain.estoque import hoje_em
    from app.domain.producao import garantir_ordens

    with _sessao() as db:
        ativar_escopo(db, org_id)
        garantir_ordens(db, org_id, hoje=hoje or hoje_em(settings.bakery_timezone))
        db.commit()

    return _tabela_de_custos(api, dados)


def _semear_pelas_rotas(api: _Api, dados: dict) -> None:
    # Locais: a Despensa já nasce com a organização.
    locais = {lc["nome"]: lc["id"] for lc in api.pedir("GET", "/locais")}
    for local in dados.get("locais") or []:
        nome = str(local["nome"])
        if nome not in locais:
            criado = api.pedir("POST", "/locais", {"nome": nome, "padrao": bool(local.get("padrao"))})
            locais[nome] = criado["id"]

    # Famílias antes das perdas por família (o padrão aponta para a família).
    familias: dict[str, str] = {}
    for nome in dados.get("familias") or []:
        criado = api.pedir("POST", "/familias", {"nome": str(nome)})
        familias[str(nome)] = criado["id"]

    # Perdas por família (cocção; processo 5 % e cocção 14 % gerais já nascem com a organização).
    for perda in dados.get("perdas") or []:
        familia = str(perda["familia"])
        if familia not in familias:
            raise DemoInvalida(f"perda de família desconhecida no arquivo: {familia}")
        api.pedir(
            "POST",
            "/perdas/padroes",
            {
                "tipo": str(perda["tipo"]),
                "familia_id": familias[familia],
                "percentual": float(_dec(perda["percentual"])),
                "observacao": "demonstração GESTAO-029",
            },
        )

    # Ingredientes (unidade base em gramas) + Água: entra na receita, sem estoque e sem custo.
    ingredientes: dict[str, str] = {}
    conteudo: dict[str, Decimal] = {}
    for spec in dados.get("ingredientes") or []:
        nome = str(spec["nome"])
        criado = api.pedir(
            "POST",
            "/ingredientes",
            {
                "nome": nome,
                "unidade_base": "g",
                "categoria": str(spec["categoria"]),
                "confirmado_inexistente": True,
            },
        )
        ingredientes[nome] = criado["id"]
        conteudo[nome] = _dec(spec["conteudo_g"])
    agua = api.pedir(
        "POST",
        "/ingredientes",
        {"nome": "Água", "unidade_base": "g", "categoria": "Líquidos", "confirmado_inexistente": True},
    )
    ingredientes["Água"] = agua["id"]

    # Entradas: item novo na primeira vez; nas seguintes, o item que já existe (como na tela).
    locais_id = {lc["nome"]: lc["id"] for lc in api.pedir("GET", "/locais")}

    def itens_conhecidos() -> dict[str, str]:
        return {i["nome"]: i["id"] for i in api.pedir("GET", "/catalogo")["itens"]}

    itens = itens_conhecidos()
    for entrada in dados.get("entradas") or []:
        linhas = []
        for linha in entrada.get("linhas") or []:
            nome_ing = str(linha["ingrediente"])
            spec = next(s for s in dados["ingredientes"] if str(s["nome"]) == nome_ing)
            nome_item = str(spec["item"])
            base = {
                "quantidade": linha["embalagens"],
                "unidade": "emb",
                "validade": str(linha["validade"]),
                "valor_pago": float(_dec(linha["valor_pago"])),
            }
            if nome_item in itens:
                linhas.append({"item_id": itens[nome_item], **base})
            else:
                linhas.append(
                    {
                        "item_nome": nome_item,
                        "marca": "",
                        "unidade_controle": "embalagem",
                        "conteudo_embalagem": float(conteudo[nome_ing]),
                        "ingrediente_id": ingredientes[nome_ing],
                        **base,
                    }
                )
        api.pedir(
            "POST",
            "/entradas",
            {
                "chave": str(entrada["chave"]),
                "data": str(entrada["data"]),
                "local_id": locais_id[str(entrada["local"])],
                "motivo": str(entrada["motivo"]),
                "fornecedor": str(entrada.get("fornecedor") or ""),
                "linhas": linhas,
            },
        )
        itens = itens_conhecidos()

    # Ajustes de contagem (ex.: o granulado acabou).
    for ajuste in dados.get("ajustes") or []:
        nome_ing = str(ajuste["ingrediente"])
        detalhe = api.pedir("GET", f"/ingredientes/{ingredientes[nome_ing]}")
        lotes = detalhe["lotes_detalhe"]
        if len(lotes) != 1:
            raise DemoInvalida(f"ajuste de {nome_ing}: esperava 1 lote, achei {len(lotes)}")
        api.pedir(
            "POST",
            f"/ingredientes/{ingredientes[nome_ing]}/ajustes",
            {
                "lote_id": lotes[0]["id"],
                "saldo_contado_base": float(_dec(ajuste["saldo_contado_g"])),
                "motivo": str(ajuste["motivo"]),
            },
        )

    # Produtos e receitas; publica todos, menos os marcados com `publicar: false`.
    produtos: dict[str, str] = {}
    for spec in dados.get("produtos") or []:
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
                "familia_id": familias[str(spec["familia"])],
                "confirmado_inexistente": True,
            },
        )
        produtos[nome] = criado["id"]
        linhas = [
            {
                "ingrediente_id": ingredientes[str(nome_ing)],
                "quantidade": float(_dec(qtd)),
                "unidade": "g",
            }
            for nome_ing, qtd in (spec.get("receita") or {}).items()
        ]
        api.pedir(
            "PUT",
            f"/receitas/{criado['id']}",
            {
                "linhas": linhas,
                "rendimento_quantidade": spec["faz"],
                "rendimento_unidade": "un",
                "peso_unidade_g": None,
                "perda_percentual": 0,
                "modo_fazer": [],
            },
        )
        if spec.get("publicar", True):
            api.pedir(
                "POST",
                f"/receitas/{criado['id']}/publicar",
                {"confirmar_sem_fermento": True},
            )

    # Custos: parâmetros, fixos, regras (geral/família/produto) e preços informados.
    custos = dados.get("custos") or {}
    if custos:
        regra_geral = custos.get("regra_geral")
        api.pedir(
            "PUT",
            "/custos/parametros",
            {
                "massa_mensal_kg": float(_dec(custos["massa_mensal_kg"])),
                "regra": (
                    {"tipo": regra_geral["tipo"], "valor": float(_dec(regra_geral["valor"]))}
                    if regra_geral
                    else None
                ),
            },
        )
        for fixo in custos.get("fixos") or []:
            api.pedir(
                "POST",
                "/custos/fixos",
                {"nome": str(fixo["nome"]), "valor_mensal": float(_dec(fixo["valor_mensal"]))},
            )
        for familia, regra in (custos.get("regra_familia") or {}).items():
            api.pedir(
                "PUT",
                f"/custos/familias/{familias[str(familia)]}/regra",
                {"regra": {"tipo": regra["tipo"], "valor": float(_dec(regra["valor"]))}},
            )
    for spec in dados.get("produtos") or []:
        pid = produtos[str(spec["nome"])]
        if spec.get("regra_propria"):
            regra = spec["regra_propria"]
            api.pedir(
                "PUT",
                f"/custos/produtos/{pid}/regra",
                {"regra": {"tipo": regra["tipo"], "valor": float(_dec(regra["valor"]))}},
            )
        if spec.get("preco_informado") is not None:
            api.pedir(
                "PUT",
                f"/custos/produtos/{pid}/preco",
                {"preco": float(_dec(spec["preco_informado"]))},
            )

    # Programações de segunda a sábado, nas fornadas que já nascem com a organização.
    fornadas = {f["nome"]: f["id"] for f in api.pedir("GET", "/producao/fornadas")["fornadas"]}
    for prog in dados.get("programacoes") or []:
        api.pedir(
            "POST",
            "/producao/programacoes",
            {
                "produto_id": produtos[str(prog["produto"])],
                "quantidade_por_fornada": int(prog["quantidade"]),
                "fornada_ids": [fornadas[str(prog["fornada"])]],
                "dias_semana": DIAS_SEG_A_SAB,
                "inicio": "2026-12-02",
                "fim": None,
                "ativa": True,
            },
        )


def _tabela_de_custos(api: _Api, dados: dict) -> str:
    visao = api.pedir("GET", "/custos")
    por_nome = {p["nome"]: p for p in visao["produtos"]}
    esperado = (dados.get("esperado") or {}).get("produtos") or []
    ordem = [str(e["nome"]) for e in esperado] or [str(p["nome"]) for p in dados.get("produtos") or []]
    params = visao["parametros"]
    linhas = [
        "Padaria Modelo (demonstração) — custos",
        f"custo_fixo_total: {_brl(params['custo_fixo_total'])}",
        "custo_fixo_por_kg: "
        + (_brl(params["custo_fixo_por_kg"]) if params["custo_fixo_por_kg"] is not None else "—"),
        "produto\tmassa/un (g)\tpeso final (g)\tcusto variável\trateio\tcusto total\tregra\tpreço sugerido\tresultado",
    ]
    parciais: list[str] = []
    for nome in ordem:
        linha = por_nome.get(nome)
        if linha is None:
            linhas.append(f"{nome}\t(sem linha de custos)")
            continue
        receita = api.pedir("GET", f"/receitas/{linha['produto_id']}")
        peso_final = (receita.get("perdas") or {}).get("peso_final_g")
        proprio = linha.get("preco_proprio") or {}
        resultado = proprio.get("resultado")
        if linha.get("custo_parcial"):
            parciais.append(nome)
        linhas.append(
            "\t".join(
                [
                    nome,
                    _num_br(linha["massa_g"], 0) if linha["massa_g"] is not None else "—",
                    _num_br(peso_final, 1) if peso_final is not None else "—",
                    _brl(linha["custo_variavel"]) if linha["custo_variavel"] is not None else "—",
                    _brl(linha["rateio"]) if linha["rateio"] is not None else "—",
                    _brl(linha["custo_total"]) if linha["custo_total"] is not None else "—",
                    _rotulo_regra(linha.get("regra"), linha.get("regra_origem")),
                    _brl(linha["preco_sugerido"]) if linha["preco_sugerido"] is not None else "—",
                    _brl(resultado) if resultado is not None else "—",
                ]
            )
        )
    if parciais:
        linhas.append("custo_parcial: " + ", ".join(parciais))
    return "\n".join(linhas)


# ---------------------------------------------------------------- enviar acesso


def _senha_forte() -> str:
    alfabeto = string.ascii_letters + string.digits + "-_"
    while True:
        senha = "".join(secrets.choice(alfabeto) for _ in range(24))
        if (
            any(c.islower() for c in senha)
            and any(c.isupper() for c in senha)
            and any(c.isdigit() for c in senha)
        ):
            return senha


def _remetente() -> str:
    de = (
        (os.environ.get("GESTAO_SES_FROM") or "").strip()
        or (os.environ.get("GESTAO_ACESSO_DE") or "").strip()
    )
    if not de:
        raise DemoInvalida(
            "remetente não configurado (GESTAO_SES_FROM); nada foi enviado e a senha não mudou"
        )
    return de


def html_do_email(texto: str) -> str:
    """Cabeçalho com o PNG de 1200 px, na largura do logo da tela de entrada (72 px de altura)."""
    import html

    endereco = f"{url_publica()}/marca/recipo-horizontal-1200.png"
    linhas = "<br>\n".join(html.escape(linha) for linha in texto.split("\n"))
    return (
        f'<img src="{html.escape(endereco, quote=True)}" alt="Recipo" width="211" height="72">\n'
        f"{linhas}"
    )


def _enviar_email_ses(*, de: str, para: str, assunto: str, corpo: str) -> str:
    """Devolve o MessageId. Com GESTAO_SES_SIMULADO=1, não chama a AWS (uso local)."""
    if (os.environ.get("GESTAO_SES_SIMULADO") or "").strip() == "1":
        from uuid import uuid4

        return f"simulado-{uuid4().hex[:16]}"
    chave = (os.environ.get("GESTAO_GIGIO_AWS_ACCESS_KEY_ID") or "").strip()
    segredo = (os.environ.get("GESTAO_GIGIO_AWS_SECRET_ACCESS_KEY") or "").strip()
    if not chave or not segredo:
        raise DemoInvalida(
            "a credencial do Gigio (GESTAO_GIGIO_AWS_*) não está no ambiente; nada foi enviado"
        )
    regiao = (
        (os.environ.get("GESTAO_SES_REGION") or "").strip()
        or (os.environ.get("GESTAO_SES_REGIAO") or "").strip()
        or (os.environ.get("GESTAO_GIGIO_BEDROCK_REGION") or "").strip()
        or (os.environ.get("AWS_REGION") or "").strip()
        or "us-east-2"
    )
    import boto3

    cliente = boto3.client(
        "ses",
        region_name=regiao,
        aws_access_key_id=chave,
        aws_secret_access_key=segredo,
    )
    try:
        resposta = cliente.send_email(
            Source=de,
            Destination={"ToAddresses": [para]},
            Message={
                "Subject": {"Data": assunto, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": corpo, "Charset": "UTF-8"},
                    "Html": {"Data": html_do_email(corpo), "Charset": "UTF-8"},
                },
            },
        )
    except Exception as exc:  # botocore ClientError e afins: sem vazar detalhes sensíveis
        codigo = getattr(exc, "response", {}).get("Error", {}).get("Code") or type(exc).__name__
        raise DemoInvalida(f"o SES recusou o envio ({codigo}); a senha não foi alterada") from None
    return str(resposta.get("MessageId") or "")


def enviar_acesso(usuario_login: str) -> str:
    """Nova senha para o usuário, enviada por e-mail ao próprio login. Devolve o MessageId."""
    login = normalizar_usuario(usuario_login)
    simulado = (os.environ.get("GESTAO_SES_SIMULADO") or "").strip() == "1"
    de = "simulado@leaction.com.br" if simulado else _remetente()
    with _sessao() as db:
        usuario = db.scalar(select(Usuario).where(Usuario.usuario == login))
        if usuario is None or not usuario.ativo:
            raise DemoInvalida(f"o usuário '{login}' não existe ou está inativo; nada foi enviado")
        hash_antigo = usuario.senha_hash
        senha = _senha_forte()
        usuario.senha_hash = gerar_hash_senha(senha)
        db.commit()
        corpo = (
            "Acesso de demonstração ao Recipo\n"
            "\n"
            f"Endereço: {url_publica()}\n"
            f"Usuário: {login}\n"
            f"Senha: {senha}\n"
            "Organização: Padaria Modelo (demonstração)\n"
        )
        try:
            message_id = _enviar_email_ses(de=de, para=login, assunto=ASSUNTO_ACESSO, corpo=corpo)
        except Exception:
            usuario.senha_hash = hash_antigo
            db.commit()
            raise
        del senha
    return message_id


# ---------------------------------------------------------------- leitura auxiliar (testes/aceite)


def contagens_da_organizacao(db: Session, nome_curto: str) -> dict[str, int]:
    """Contagens operacionais de uma organização (só leitura)."""
    org = db.scalar(select(Organizacao).where(Organizacao.nome_curto == nome_curto))
    if org is None:
        return {}
    from app.models.estoque import ItemEstoque, Lote
    from app.models.producao import OrdemProducao, Programacao
    from app.models.produtos import Receita

    def contar(modelo) -> int:
        return int(
            db.scalar(
                select(func.count()).select_from(modelo).where(modelo.organizacao_id == org.id)
            )
            or 0
        )

    lotes = int(
        db.scalar(
            select(func.count())
            .select_from(Lote)
            .join(ItemEstoque, ItemEstoque.id == Lote.item_id)
            .join(Ingrediente, Ingrediente.id == ItemEstoque.ingrediente_id)
            .where(Ingrediente.organizacao_id == org.id)
        )
        or 0
    )
    return {
        "ingredientes": contar(Ingrediente),
        "lotes": lotes,
        "entradas": contar(Entrada),
        "produtos": contar(Produto),
        "receitas": contar(Receita),
        "programacoes": contar(Programacao),
        "ordens": contar(OrdemProducao),
        "membros": int(
            db.scalar(
                select(func.count()).select_from(Membro).where(Membro.organizacao_id == org.id)
            )
            or 0
        ),
    }
