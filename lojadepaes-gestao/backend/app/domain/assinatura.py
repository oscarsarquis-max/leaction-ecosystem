"""Plano da padaria, limites e o webhook do Hub (GESTAO-030).

O plano é da organização. `null` nos limites quer dizer sem limite (Rede e casa).
Passada a validade (`plano_valido_ate`) por mais de 3 dias, vale o `gratuito`;
o plano `casa` não vence. Nada que já existe é bloqueado: o limite só impede
criar receita nova e convidar usuário acima do limite.
"""

from __future__ import annotations

import calendar
import json
import logging
import re
from decimal import Decimal
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.auth import agora
from app.domain.errors import ErroDeDominio
from app.domain.normalizacao import normalizar
from app.models.assinatura import AssinaturaPendente, HubWebhookProcessado
from app.models.organizacao import Membro, Organizacao
from app.models.produtos import Produto, Receita
from app.models.usuarios import Usuario

log = logging.getLogger("gestao.assinatura")

# Valores de segurança da última cópia conhecida do catálogo (não são a fonte).
# gratuito: 5 receitas, 1 usuário, 1 unidade, preço 0, não vendável.
# individual: 20 / 1 / 1, R$ 29,90, vendável, mês avulso e recorrência.
# site: 100 / 5 / 1, R$ 139,90, destaque "Para equipes".
# rede: sem limite, R$ 329, vendável, mês avulso e recorrência.
# casa: sem limite, fora do catálogo, não vence.

VITRINE_URL = "https://actionhub.com.br/checkout/recipo"
RETURN_TO = "/gestao/plano?pago=1"


def return_origin() -> str:
    """Para onde o checkout volta. Vem de GESTAO_URL_PUBLICA; o padrão é o Gestão de hoje."""
    from app.core.config import get_settings

    return get_settings().url_publica.strip().rstrip("/")
CARENCIA_DIAS = 3


def plano_efetivo(org: Organizacao, *, quando: datetime | None = None) -> str:
    """O plano que vale agora: vencido há mais de 3 dias volta ao gratuito."""
    plano = org.plano or "gratuito"
    if plano == "casa" or plano == "gratuito":
        return plano
    if org.plano_valido_ate is None:
        return plano
    limite = org.plano_valido_ate + timedelta(days=CARENCIA_DIAS)
    return "gratuito" if (quando or agora()) > limite else plano


def limites_do_plano(plano: str) -> dict[str, int | None]:
    """Limites do catálogo. `casa` não tem limite e não consulta o Hub."""
    if (plano or "") == "casa":
        return {"receitas": None, "usuarios": None, "unidades": None}
    from app.domain.planos_hub import limites_publicados

    return limites_publicados(plano)


def uso_receitas(db: Session) -> int:
    """Receitas de produtos ativos à venda, mais os kits ativos. Preparo da casa não conta."""
    receitas = int(
        db.scalar(
            select(func.count())
            .select_from(Receita)
            .join(Produto, Produto.id == Receita.produto_id)
            .where(
                Produto.ativo.is_(True),
                Produto.uso_venda.is_(True),
                Produto.modalidade != "kit",
            )
        )
        or 0
    )
    kits = int(
        db.scalar(
            select(func.count()).select_from(Produto).where(
                Produto.ativo.is_(True), Produto.modalidade == "kit"
            )
        )
        or 0
    )
    return receitas + kits


def uso_usuarios(db: Session, organizacao_id: UUID) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(Membro)
            .join(Usuario, Usuario.id == Membro.usuario_id)
            .where(
                Membro.organizacao_id == organizacao_id,
                Membro.ativo.is_(True),
                Usuario.ativo.is_(True),
            )
        )
        or 0
    )


def dados_completos(org: Organizacao) -> bool:
    documento = org.cpf or org.cnpj
    return all(
        (valor or "").strip()
        for valor in (org.razao_social, documento, org.endereco, org.telefone, org.responsavel)
    )


def resumo_assinatura(db: Session, org: Organizacao) -> dict:
    plano = plano_efetivo(org)
    return {
        "plano": plano,
        "limites": limites_do_plano(plano),
        "uso": {
            "receitas": uso_receitas(db),
            "usuarios": uso_usuarios(db, org.id),
            "unidades": 1,
        },
        "valido_ate": org.plano_valido_ate.isoformat() if org.plano_valido_ate else None,
        "isenta": plano == "casa",
        "dados_completos": dados_completos(org),
        "recorrente": org.recorrente,
    }


def conferir_limite_receitas(db: Session, org: Organizacao) -> None:
    """Bloqueia criar receita nova acima do limite (409 `limite_plano`)."""
    plano = plano_efetivo(org)
    limite = limites_do_plano(plano)["receitas"]
    if limite is not None and uso_receitas(db) >= limite:
        raise ErroDeDominio(
            "limite_plano",
            f"Seu plano {plano.capitalize()} permite até {limite} "
            f"{'receita' if limite == 1 else 'receitas'}.",
            status=409,
        )


def conferir_limite_usuarios(db: Session, org: Organizacao) -> None:
    """Bloqueia convidar usuário acima do limite (409 `limite_plano`)."""
    plano = plano_efetivo(org)
    limite = limites_do_plano(plano)["usuarios"]
    if limite is not None and uso_usuarios(db, org.id) >= limite:
        raise ErroDeDominio(
            "limite_plano",
            f"Seu plano {plano.capitalize()} permite até {limite} "
            f"{'usuário' if limite == 1 else 'usuários'}.",
            status=409,
        )


def _nome_curto_livre(db: Session, nome: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", normalizar(nome)).strip("-")[:40] or "padaria"
    candidato = base
    sequencia = 1
    while db.scalar(select(Organizacao).where(Organizacao.nome_curto == candidato)) is not None:
        sequencia += 1
        candidato = f"{base[:36]}-{sequencia}"
    return candidato


SEGMENTOS = ("padaria", "restaurante")


def criar_padaria(db: Session, *, nome: str, usuario: Usuario, segmento: str = "padaria") -> Organizacao:
    """Primeira padaria da pessoa: sem Loja, plano gratuito, sem CNPJ, com as sementes da casa.

    A mesma semeadura do `criar-organizacao` (padrões do Gigio, perdas, fornadas e a Despensa).
    A pessoa vira dona. Restaurante ganha turnos de almoço e jantar, perdas 0 % e nenhum padrão de panificação.
    """
    if segmento not in SEGMENTOS:
        segmento = "padaria"
    org = Organizacao(
        nome=nome,
        nome_curto=_nome_curto_livre(db, nome),
        cnpj=None,
        fonte_loja=False,
        plano="gratuito",
        segmento=segmento,
        email_contato=(usuario.email_contato or "").strip()
        or (usuario.usuario if "@" in usuario.usuario else None),
    )
    db.add(org)
    db.flush()
    from app.domain.gigio.padroes import semear
    from app.domain.perdas import semear as semear_perdas
    from app.domain.producao import SEMENTES_RESTAURANTE, semear_fornadas
    from app.models.estoque import Local

    if segmento == "restaurante":
        semear_perdas(db, org.id, processo=Decimal(0), coccao=Decimal(0))
        semear_fornadas(db, org.id, sementes=SEMENTES_RESTAURANTE)
    else:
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
    db.add(Membro(usuario_id=usuario.id, organizacao_id=org.id, papel="dono"))
    db.flush()
    return org


def atualizar_padaria(org: Organizacao, dados: dict) -> None:
    """Grava os dados da padaria (só o que veio). O documento é gravado por quem chama."""
    for campo in ("razao_social", "nome", "endereco", "telefone", "responsavel"):
        if campo in dados and dados[campo] is not None:
            valor = str(dados[campo]).strip()
            setattr(org, campo, valor if campo == "nome" else (valor or None))


def url_da_vitrine(email: str) -> str:
    consulta = urlencode(
        {"email": email, "return_origin": return_origin(), "return_to": RETURN_TO}
    )
    return f"{VITRINE_URL}?{consulta}"


class HubIndisponivel(Exception):
    """O Hub não abriu a sessão. Nenhuma cobrança foi feita."""


def plano_atual_bloqueado(org: Organizacao, sku: str) -> bool:
    """O mesmo plano, já em renovação automática, não abre outra sessão."""
    from app.domain.planos_hub import CatalogoIndisponivel, nivel_do_sku

    try:
        plano = nivel_do_sku(sku)
    except CatalogoIndisponivel:
        return False
    return plano is not None and plano_efetivo(org) == plano and org.recorrente is True


def _email_do_pagador(login: str, email_contato: str | None) -> str:
    candidato = (login or "").strip().lower()
    if "@" not in candidato:
        candidato = (email_contato or "").strip().lower()
    return candidato


def _documento_do_pagador(org: Organizacao) -> tuple[str, str]:
    """Tipo e só os dígitos. O CNPJ alfanumérico perde as letras: o Hub só aceita dígitos."""
    if org.cpf:
        return "cpf", re.sub(r"\D", "", org.cpf)
    return "cnpj", re.sub(r"\D", "", org.cnpj or "")


def corpo_da_sessao(org: Organizacao, *, login: str, email_contato: str | None, sku: str, recorrente: bool) -> dict:
    tipo, documento = _documento_do_pagador(org)
    return {
        "app_id": "recipo",
        "subject_id": login,
        "sku": sku,
        "recorrente": recorrente,
        "return_origin": return_origin(),
        "return_to": RETURN_TO,
        "payer": {
            "email": _email_do_pagador(login, email_contato),
            "documento_tipo": tipo,
            "documento": documento,
        },
    }


def abrir_sessao_no_hub(settings, corpo: dict) -> str:
    """POST servidor a servidor. Não registra o corpo: ele traz o documento."""
    base = (settings.hub_api_url or "").strip().rstrip("/")
    segredo = (settings.hub_secret or "").strip()
    if not base or not segredo:
        log.warning("checkout: Hub não configurado")
        raise HubIndisponivel()
    pedido = urllib.request.Request(
        f"{base}/v1/checkout/sessions",
        data=json.dumps(corpo).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {segredo}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resposta:
            status = getattr(resposta, "status", 200)
            bruto = resposta.read()
    except urllib.error.HTTPError as exc:
        log.warning("checkout: Hub respondeu %s", exc.code)
        raise HubIndisponivel() from None
    except urllib.error.URLError:
        log.warning("checkout: Hub fora do ar")
        raise HubIndisponivel() from None
    try:
        payload = json.loads(bruto.decode() or "{}")
    except json.JSONDecodeError:
        log.warning("checkout: Hub respondeu sem JSON (status %s)", status)
        raise HubIndisponivel() from None
    url = payload.get("checkout_url") if isinstance(payload, dict) else None
    if status != 200 or not isinstance(url, str) or not url:
        log.warning("checkout: Hub sem checkout_url (status %s)", status)
        raise HubIndisponivel()
    log.info("checkout: sessão aberta sku=%s recorrente=%s", corpo.get("sku"), corpo.get("recorrente"))
    return url


def somar_um_mes(valor: datetime) -> datetime:
    """Um mês de calendário, no mesmo fuso. O dia 31 cai no último dia do mês seguinte."""
    mes = valor.month + 1
    ano = valor.year
    if mes == 13:
        mes = 1
        ano += 1
    dia = min(valor.day, calendar.monthrange(ano, mes)[1])
    return valor.replace(year=ano, month=mes, day=dia)


# ------------------------------------------------------------------ webhook do Hub


def _plano_do_evento(payload: dict) -> str | None:
    direitos = payload.get("direitos") or payload.get("entitlements") or {}
    if not isinstance(direitos, dict):
        direitos = {}
    nivel = str(
        payload.get("nivel") or payload.get("tier") or direitos.get("nivel") or ""
    ).strip().lower()
    sku = str(payload.get("sku") or "").strip().upper()
    if not sku and isinstance(payload.get("items"), list):
        for item in payload["items"]:
            if isinstance(item, dict) and item.get("sku"):
                sku = str(item["sku"]).strip().upper()
                break
    from app.domain.planos_hub import CatalogoIndisponivel, ids_publicados, nivel_do_sku

    try:
        ids = ids_publicados()
    except CatalogoIndisponivel:
        log.warning("webhook: catálogo indisponível")
        return None
    # `casa` é isento e não se concede pelo webhook, mesmo que o catálogo o cite.
    if nivel and nivel != "casa" and nivel in ids:
        return nivel
    if not sku:
        return None
    publicado = nivel_do_sku(sku)
    if publicado == "casa":
        return None
    return publicado


def _validade_do_evento(payload: dict) -> datetime | None:
    bruto = payload.get("valid_until") or payload.get("valido_ate")
    if not bruto:
        return None
    try:
        valor = datetime.fromisoformat(str(bruto).replace("Z", "+00:00"))
    except ValueError:
        log.warning("webhook: valid_until ilegível: %r", bruto)
        return None
    return valor if valor.tzinfo is not None else valor.replace(tzinfo=UTC)


def _organizacao_do_evento(db: Session, email: str) -> Organizacao | None:
    """A organização do plano: a da última intenção de assinar; senão, a única do dono.

    Havendo dúvida (nenhuma ou várias), devolve `None`: registra e não troca nada.
    """
    pendente = db.scalar(
        select(AssinaturaPendente)
        .where(AssinaturaPendente.email == email)
        .order_by(AssinaturaPendente.criada_em.desc())
        .limit(1)
    )
    if pendente is not None:
        org = db.get(Organizacao, pendente.organizacao_id)
        if org is not None:
            return org
    usuario = db.scalar(select(Usuario).where(Usuario.usuario == email))
    if usuario is None:
        return None
    donos = db.scalars(
        select(Membro).where(
            Membro.usuario_id == usuario.id, Membro.papel == "dono", Membro.ativo.is_(True)
        )
    ).all()
    if len(donos) != 1:
        return None
    return db.get(Organizacao, donos[0].organizacao_id)


def aplicar_contract_activated(db: Session, payload: dict) -> dict:
    """`CONTRACT_ACTIVATED`: troca o plano da padaria e a validade. Sem dúvida, sem troca."""
    email = str(payload.get("subject_id") or "").strip().lower()
    plano = _plano_do_evento(payload)
    if not email or plano is None:
        log.warning("webhook CONTRACT_ACTIVATED sem e-mail/plano reconhecível: %s", email or "-")
        return {"handled": False, "reason": "sem_email_ou_plano"}
    org = _organizacao_do_evento(db, email)
    if org is None:
        log.warning("webhook CONTRACT_ACTIVATED sem organização certa para %s", email)
        return {"handled": False, "reason": "organizacao_incerta"}
    plano_anterior = org.plano
    validade_anterior = org.plano_valido_ate
    org.plano = plano
    recorrente = payload.get("recorrente", None)
    if isinstance(recorrente, bool):
        org.recorrente = recorrente
    validade = _validade_do_evento(payload)
    if (
        plano_anterior == plano
        and plano not in ("gratuito", "casa")
        and recorrente is False
        and validade_anterior is not None
    ):
        base = validade_anterior if validade_anterior.tzinfo else validade_anterior.replace(tzinfo=UTC)
        if base <= agora():
            base = agora()
        org.plano_valido_ate = somar_um_mes(base)
    elif validade is not None:
        org.plano_valido_ate = validade
    db.flush()
    log.info(
        "webhook: %s agora é %s até %s recorrente=%s",
        org.nome_curto,
        plano,
        org.plano_valido_ate,
        org.recorrente,
    )
    return {"handled": True, "organizacao": org.nome_curto, "plano": plano}


def registrar_processado(db: Session, idempotency_key: str, event_type: str) -> bool:
    """Reivindica a chave de idempotência. `False` = o evento já foi processado."""
    chave = (idempotency_key or "").strip()[:256]
    if not chave:
        return True
    existente = db.get(HubWebhookProcessado, chave)
    if existente is not None:
        return False
    db.add(HubWebhookProcessado(idempotency_key=chave, event_type=(event_type or "")[:64]))
    db.flush()
    return True


def liberar_processado(db: Session, idempotency_key: str) -> None:
    """Desfaz a reivindicação quando o processamento falha (o Hub tenta de novo)."""
    chave = (idempotency_key or "").strip()[:256]
    if not chave:
        return
    registro = db.get(HubWebhookProcessado, chave)
    if registro is not None:
        db.delete(registro)
        db.flush()
