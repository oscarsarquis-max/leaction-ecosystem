"""Primeira padaria, plano e dados da padaria (GESTAO-030)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Cookie, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import AppSettings, ContextoOrg, DbSession, UsuarioLogado, erro
from app.api.v1.auth import SessaoOut, montar_sessao
from app.domain import assinatura
from app.domain import cnpj as cnpj_dom
from app.domain import documento as documento_dom
from app.domain.acessos import acessos
from app.domain.auth import COOKIE_SESSAO, carregar_sessao
from app.models.organizacao import Organizacao
from app.models.usuarios import Usuario

router = APIRouter(tags=["assinatura"])


class PadariaIn(BaseModel):
    nome: str = Field(min_length=1, max_length=160)
    # O nome de quem está criando (opcional): grava o nome do usuário.
    nome_pessoa: str | None = Field(default=None, max_length=120)
    # RECIPO-10: ausente vale padaria. Valor fora da lista sai 422 pelo Pydantic.
    segmento: Literal["padaria", "restaurante"] = "padaria"


class PadariaDadosIn(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=160)
    razao_social: str | None = Field(default=None, max_length=200)
    # GESTAO-034: CPF ou CNPJ. `cnpj` continua aceito por um ciclo.
    documento: str | None = Field(default=None, max_length=25)
    cnpj: str | None = Field(default=None, max_length=25)
    endereco: str | None = Field(default=None, max_length=300)
    telefone: str | None = Field(default=None, max_length=40)
    responsavel: str | None = Field(default=None, max_length=160)


class PadariaOut(BaseModel):
    id: UUID
    nome: str
    nome_curto: str
    razao_social: str | None
    documento: str | None
    documento_tipo: str | None
    # Só o CNPJ. O CPF não entra aqui: a barra e a sessão leem estes campos.
    cnpj: str | None
    cnpj_formatado: str | None
    endereco: str | None
    telefone: str | None
    responsavel: str | None
    plano: str
    dados_completos: bool


def _padaria_out(org: Organizacao) -> PadariaOut:
    documento, tipo = documento_dom.apresentar(org)
    return PadariaOut(
        id=org.id,
        nome=org.nome,
        nome_curto=org.nome_curto,
        razao_social=org.razao_social,
        documento=documento,
        documento_tipo=tipo,
        cnpj=org.cnpj,
        cnpj_formatado=cnpj_dom.formatar(org.cnpj) if org.cnpj else None,
        endereco=org.endereco,
        telefone=org.telefone,
        responsavel=org.responsavel,
        plano=assinatura.plano_efetivo(org),
        dados_completos=assinatura.dados_completos(org),
    )


def _exigir_dono(ctx: ContextoOrg) -> None:
    if ctx.papel != "dono":
        raise erro(403, "papel_insuficiente", "Só o dono do estabelecimento faz isso.")


@router.post("/padarias", response_model=SessaoOut, status_code=201)
def post_padaria(
    dados: PadariaIn,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    principal: UsuarioLogado,
    token: Annotated[str | None, Cookie(alias=COOKIE_SESSAO)] = None,
) -> SessaoOut:
    """A primeira padaria de quem entrou pelo código e ainda não tem organização."""
    response.headers["Cache-Control"] = "no-store"
    if acessos(db, principal.usuario_id):  # type: ignore[arg-type]
        raise erro(
            409, "ja_tem_padaria", "Você já tem um estabelecimento. Troque de estabelecimento pelo menu."
        )
    usuario = db.get(Usuario, principal.usuario_id)  # type: ignore[arg-type]
    assert usuario is not None
    nome = dados.nome.strip()
    if not nome:
        raise erro(422, "nome_obrigatorio", "Dê um nome ao estabelecimento.")
    if (dados.nome_pessoa or "").strip():
        usuario.nome = dados.nome_pessoa.strip()[:120]
    org = assinatura.criar_padaria(db, nome=nome, usuario=usuario, segmento=dados.segmento)
    carregado = carregar_sessao(db, settings, token, rotacionar_csrf=False)
    assert carregado is not None
    _principal, sessao = carregado
    sessao.organizacao_id = org.id
    db.flush()
    return montar_sessao(
        db,
        settings,
        usuario.id,
        nome=usuario.nome,
        login=usuario.usuario,
        admin=usuario.admin_plataforma,
        organizacao_id=org.id,
        csrf=principal.csrf,
    )


@router.get("/assinatura")
def get_assinatura(ctx: ContextoOrg) -> dict:
    """Plano efetivo, limites, uso, validade, isenção e se os dados estão completos."""
    return assinatura.resumo_assinatura(ctx.db, ctx.organizacao)


@router.get("/padaria", response_model=PadariaOut)
def get_padaria(ctx: ContextoOrg) -> PadariaOut:
    """Os dados da padaria atual (a tela de plano/conta lê daqui)."""
    return _padaria_out(ctx.organizacao)


def _aplicar_documento(ctx: ContextoOrg, bruto: str | None) -> None:
    org = ctx.organizacao
    if not (bruto or "").strip():
        documento_dom.gravar(org, None)
        return
    try:
        tipo, limpo = documento_dom.classificar(str(bruto))
    except documento_dom.DocumentoInvalido as exc:
        raise erro(422, "documento_invalido", exc.mensagem) from None
    coluna = Organizacao.cpf if tipo == "cpf" else Organizacao.cnpj
    outra = ctx.db.scalar(select(Organizacao).where(coluna == limpo, Organizacao.id != org.id))
    if outra is not None:
        qual = "CPF" if tipo == "cpf" else "CNPJ"
        raise erro(409, "documento_ja_usado", f"Esse {qual} já está em outro estabelecimento.")
    documento_dom.gravar(org, limpo)


@router.put("/padaria", response_model=PadariaOut)
def put_padaria(dados: PadariaDadosIn, ctx: ContextoOrg) -> PadariaOut:
    """Grava os dados da padaria (só o dono). CPF ou CNPJ, único quando existe."""
    _exigir_dono(ctx)
    org = ctx.organizacao
    informados = dados.model_dump(exclude_unset=True)
    if "documento" in informados:
        _aplicar_documento(ctx, informados.get("documento"))
    elif "cnpj" in informados:
        _aplicar_documento(ctx, informados.get("cnpj"))
    assinatura.atualizar_padaria(org, informados)
    ctx.db.flush()
    return _padaria_out(org)


@router.get("/assinatura/planos-url")
def get_planos_url(ctx: ContextoOrg) -> dict:
    """Registra a intenção de assinar e devolve a URL da vitrine do Hub (só o dono)."""
    _exigir_dono(ctx)
    org = ctx.organizacao
    if not assinatura.dados_completos(org):
        raise erro(
            422,
            "dados_incompletos",
            "Complete os dados do estabelecimento (razão social ou nome completo, CPF ou CNPJ, "
            "endereço, telefone e responsável) para assinar.",
        )
    from app.models.assinatura import AssinaturaPendente

    ctx.db.add(
        AssinaturaPendente(organizacao_id=org.id, email=ctx.principal.usuario)
    )
    ctx.db.flush()
    return {"url": assinatura.url_da_vitrine(ctx.principal.usuario)}


@router.get("/planos")
def get_planos() -> list:
    """Público. A ordem é a do criador do Hub."""
    from app.domain.planos_hub import CatalogoIndisponivel, listar_planos

    try:
        return listar_planos()
    except CatalogoIndisponivel:
        raise erro(
            503,
            "catalogo_indisponivel",
            "Os planos estão indisponíveis agora.",
        ) from None


class CheckoutIn(BaseModel):
    sku: str = ""
    recorrente: bool | None = None


@router.post("/assinatura/checkout")
def post_checkout(dados: CheckoutIn, ctx: ContextoOrg, settings: AppSettings) -> dict:
    """Abre o pagamento do plano escolhido. O documento vai ao Hub e não entra em log."""
    _exigir_dono(ctx)
    org = ctx.organizacao
    if not assinatura.dados_completos(org):
        raise erro(
            409,
            "dados_incompletos",
            "Complete os dados do estabelecimento para assinar.",
        )
    sku = (dados.sku or "").strip().upper()
    from app.domain.planos_hub import CatalogoIndisponivel, plano_por_sku

    try:
        plano_catalogo = plano_por_sku(sku)
    except CatalogoIndisponivel:
        raise erro(
            503,
            "catalogo_indisponivel",
            "Os planos estão indisponíveis agora.",
        ) from None
    if plano_catalogo is None or not plano_catalogo.get("vendavel"):
        raise erro(422, "sku_invalido", "Escolha um plano à venda.")
    if dados.recorrente is not True and dados.recorrente is not False:
        raise erro(
            422,
            "recorrente_obrigatorio",
            "Escolha pagar um mês ou renovar automaticamente.",
        )
    if dados.recorrente is True and not plano_catalogo.get("permite_recorrencia"):
        raise erro(422, "forma_nao_aceita", "Este plano não aceita renovação automática.")
    if dados.recorrente is False and not plano_catalogo.get("permite_mensal_avulso"):
        raise erro(422, "forma_nao_aceita", "Este plano não aceita pagamento de um mês.")
    if assinatura.plano_atual_bloqueado(org, sku):
        raise erro(
            409,
            "plano_atual",
            "Este plano já renova automaticamente. Não é preciso assinar de novo.",
        )
    from app.models.assinatura import AssinaturaPendente

    ctx.db.add(AssinaturaPendente(organizacao_id=org.id, email=ctx.principal.usuario))
    ctx.db.flush()
    corpo = assinatura.corpo_da_sessao(
        org,
        login=ctx.principal.usuario,
        email_contato=ctx.principal.email_contato,
        sku=sku,
        recorrente=dados.recorrente,
    )
    try:
        url = assinatura.abrir_sessao_no_hub(settings, corpo)
    except assinatura.HubIndisponivel:
        raise erro(
            502,
            "hub_indisponivel",
            "Não foi possível abrir o pagamento agora. Nenhuma cobrança foi feita.",
        ) from None
    return {"url": url}
