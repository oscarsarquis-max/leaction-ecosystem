"""Primeira padaria, plano e dados da padaria (GESTAO-030)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Cookie, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import AppSettings, ContextoOrg, DbSession, UsuarioLogado, erro
from app.api.v1.auth import SessaoOut, montar_sessao
from app.domain import assinatura
from app.domain import cnpj as cnpj_dom
from app.domain.acessos import acessos
from app.domain.auth import COOKIE_SESSAO, carregar_sessao
from app.models.organizacao import Organizacao
from app.models.usuarios import Usuario

router = APIRouter(tags=["assinatura"])


class PadariaIn(BaseModel):
    nome: str = Field(min_length=1, max_length=160)
    # O nome de quem está criando (opcional): grava o nome do usuário.
    nome_pessoa: str | None = Field(default=None, max_length=120)


class PadariaDadosIn(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=160)
    razao_social: str | None = Field(default=None, max_length=200)
    cnpj: str | None = Field(default=None, max_length=25)
    endereco: str | None = Field(default=None, max_length=300)
    telefone: str | None = Field(default=None, max_length=40)
    responsavel: str | None = Field(default=None, max_length=160)


class PadariaOut(BaseModel):
    id: UUID
    nome: str
    nome_curto: str
    razao_social: str | None
    cnpj: str | None
    cnpj_formatado: str | None
    endereco: str | None
    telefone: str | None
    responsavel: str | None
    plano: str
    dados_completos: bool


def _padaria_out(org: Organizacao) -> PadariaOut:
    return PadariaOut(
        id=org.id,
        nome=org.nome,
        nome_curto=org.nome_curto,
        razao_social=org.razao_social,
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
        raise erro(403, "papel_insuficiente", "Só o dono da padaria faz isso.")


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
            409, "ja_tem_padaria", "Você já tem uma padaria. Troque de padaria pelo menu."
        )
    usuario = db.get(Usuario, principal.usuario_id)  # type: ignore[arg-type]
    assert usuario is not None
    nome = dados.nome.strip()
    if not nome:
        raise erro(422, "nome_obrigatorio", "Dê um nome à padaria.")
    if (dados.nome_pessoa or "").strip():
        usuario.nome = dados.nome_pessoa.strip()[:120]
    org = assinatura.criar_padaria(db, nome=nome, usuario=usuario)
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


@router.put("/padaria", response_model=PadariaOut)
def put_padaria(dados: PadariaDadosIn, ctx: ContextoOrg) -> PadariaOut:
    """Grava os dados da padaria (só o dono). O CNPJ é validado e único quando existe."""
    _exigir_dono(ctx)
    org = ctx.organizacao
    informados = dados.model_dump(exclude_unset=True)
    if informados.get("cnpj"):
        try:
            cnpj = cnpj_dom.normalizar(str(informados["cnpj"]))
        except cnpj_dom.CnpjInvalido as exc:
            raise erro(422, "cnpj_invalido", str(exc)) from None
        outra = ctx.db.scalar(
            select(Organizacao).where(Organizacao.cnpj == cnpj, Organizacao.id != org.id)
        )
        if outra is not None:
            raise erro(409, "cnpj_ja_usado", "Esse CNPJ já está em outra padaria.")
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
            "Complete os dados da padaria (razão social, CNPJ, endereço, telefone e "
            "responsável) para assinar.",
        )
    from app.models.assinatura import AssinaturaPendente

    ctx.db.add(
        AssinaturaPendente(organizacao_id=org.id, email=ctx.principal.usuario)
    )
    ctx.db.flush()
    return {"url": assinatura.url_da_vitrine(ctx.principal.usuario)}
