"""Envio do código de acesso (AWS SES) — identidade inove4us."""

from __future__ import annotations

import os
import sys
import textwrap
import threading
from pathlib import Path


def _dev_mode() -> bool:
    return os.environ.get("EMAIL_DEV_MODE", "").strip() in ("1", "true", "True", "yes")


def _frontend_origin() -> str:
    return (os.environ.get("FRONTEND_ORIGIN") or "http://localhost:5174").rstrip("/")


def _public_web_origin() -> str:
    """Origem pública para assets em e-mail (clientes não abrem localhost)."""
    explicit = (
        os.environ.get("EMAIL_ASSET_ORIGIN")
        or os.environ.get("PUBLIC_WEB_ORIGIN")
        or ""
    ).strip().rstrip("/")
    if explicit:
        return explicit
    frontend = _frontend_origin()
    low = frontend.lower()
    if "localhost" in low or "127.0.0.1" in low or low.startswith("http://192.168."):
        return "https://inove4us.com.br"
    return frontend


def _email_logo_url() -> str:
    explicit = (os.environ.get("EMAIL_LOGO_URL") or "").strip()
    if explicit:
        return explicit
    return f"{_public_web_origin()}/imagens/logosombra3.png"


def _render_access_code_html(*, recipient: str, access_code: str, access_url: str, logo_url: str) -> str:
    template_path = Path(__file__).resolve().parent / "templates" / "email_access_code.html"
    html = template_path.read_text(encoding="utf-8")
    return (
        html.replace("{{ recipient }}", recipient)
        .replace("{{ access_code }}", access_code)
        .replace("{{ access_url }}", access_url)
        .replace("{{ logo_url }}", logo_url)
    )


def _build_access_code_text(*, recipient: str, access_code: str, access_url: str) -> str:
    return textwrap.dedent(
        f"""\
        Olá!

        Seu cadastro freemium na inove4us foi concluído.
        Seu código de acesso à Mesa do Inovador é:

        {access_code}

        Login (e-mail): {recipient}
        Acesse: {access_url}

        Se você não solicitou este código, ignore esta mensagem.

        Equipe inove4us
        contato@inove4us.com.br
        """
    ).strip()


def send_access_code_email(recipient: str, access_code: str) -> dict:
    """Envia o código. Em falha SES ou modo dev, registra no log."""
    recipient = (recipient or "").strip().lower()
    access_code = (access_code or "").strip().upper()
    frontend = _frontend_origin()
    access_url = f"{frontend}/acesso"
    logo_url = _email_logo_url()

    subject = "Seu código de acesso — Mesa do Inovador | inove4us"
    body_text = _build_access_code_text(
        recipient=recipient,
        access_code=access_code,
        access_url=access_url,
    )
    try:
        body_html = _render_access_code_html(
            recipient=recipient,
            access_code=access_code,
            access_url=access_url,
            logo_url=logo_url,
        )
    except Exception as exc:
        print(f"[inove4us] Falha ao montar HTML do e-mail: {exc}", file=sys.stderr)
        body_html = None

    # Em local: EMAIL_DEV_MODE=1. Em ECS Fargate as credenciais vêm da task role
    # (não há AWS_ACCESS_KEY_ID no ambiente — não usar isso como gate).
    if _dev_mode():
        print(
            f"[inove4us][DEV-MAIL] Para {recipient}: {access_code}",
            file=sys.stderr,
        )
        return {"sent": True, "channel": "dev_log"}

    def _worker():
        try:
            import boto3

            region = (
                os.environ.get("SES_REGION")
                or os.environ.get("AWS_REGION")
                or os.environ.get("AWS_DEFAULT_REGION")
                or "us-east-2"
            )
            sender = os.environ.get("EMAIL_SENDER") or os.environ.get("SES_SENDER")
            if not sender:
                print("[inove4us] EMAIL_SENDER ausente — código só no log.", file=sys.stderr)
                print(f"[inove4us][DEV-MAIL] Para {recipient}: {access_code}", file=sys.stderr)
                return

            message_body = {
                "Text": {
                    "Data": body_text.replace("\n", "\r\n"),
                    "Charset": "UTF-8",
                }
            }
            if body_html:
                message_body["Html"] = {"Data": body_html, "Charset": "UTF-8"}

            client = boto3.client("ses", region_name=region)
            client.send_email(
                Source=sender,
                Destination={"ToAddresses": [recipient]},
                Message={
                    "Subject": {"Data": subject, "Charset": "UTF-8"},
                    "Body": message_body,
                },
            )
            print(
                f"[inove4us] Código enviado via SES ({region}) de {sender} para {recipient}",
                file=sys.stderr,
            )
        except Exception as exc:
            print(f"[inove4us] Falha SES: {exc}", file=sys.stderr)
            print(f"[inove4us][DEV-MAIL] Para {recipient}: {access_code}", file=sys.stderr)

    threading.Thread(target=_worker, daemon=True, name=f"mail-{recipient}").start()
    return {"sent": True, "channel": "ses"}


def send_school_access_code_email(
    *,
    recipient: str,
    access_code: str,
    escola_nome: str | None = None,
) -> dict:
    """Código de acesso do School, no mesmo visual do código do professor."""
    recipient = (recipient or "").strip().lower()
    access_code = (access_code or "").strip().upper()
    escola = (escola_nome or "").strip()
    access_url = "https://school.inove4us.com.br/acesso"
    logo_url = _email_logo_url()
    if not recipient or "@" not in recipient or not access_code:
        return {"sent": False, "channel": "none", "error": "destinatário ou código ausente"}

    onde = f" da {escola}" if escola else ""
    subject = "Seu código de acesso ao School"
    body_text = textwrap.dedent(
        f"""\
        Olá!

        Seu código de acesso ao School{onde} é:

        {access_code}

        Login (e-mail): {recipient}
        Acesse: {access_url}

        O código vale por 15 minutos e só pode ser usado uma vez.

        Se você não solicitou este código, ignore esta mensagem.

        Equipe inove4us
        contato@inove4us.com.br
        """
    ).strip()
    try:
        body_html = _render_access_code_html(
            recipient=recipient,
            access_code=access_code,
            access_url=access_url,
            logo_url=logo_url,
        )
        body_html = (
            body_html.replace("Mesa do Inovador", "School")
            .replace(
                "Seu cadastro freemium na <strong>inove4us</strong> foi concluído.\n"
                "                Use o código abaixo para entrar na <strong>Mesa do Inovador</strong>.",
                "Use o código abaixo para entrar no <strong>School</strong>"
                + (f" ({escola})" if escola else "")
                + ".",
            )
            .replace(">Mesa do Inovador<", ">School<")
        )
    except Exception as exc:
        print(f"[inove4us] Falha ao montar HTML do código School: {exc}", file=sys.stderr)
        body_html = None

    if _dev_mode():
        print(
            f"[inove4us][DEV-MAIL] School código para {recipient}: {access_code}",
            file=sys.stderr,
        )
        return {"sent": True, "channel": "dev_log"}

    try:
        import boto3

        region = (
            os.environ.get("SES_REGION")
            or os.environ.get("AWS_REGION")
            or os.environ.get("AWS_DEFAULT_REGION")
            or "us-east-2"
        )
        sender = os.environ.get("EMAIL_SENDER") or os.environ.get("SES_SENDER")
        if not sender:
            print(
                f"[inove4us][DEV-MAIL] School código para {recipient}: {access_code}",
                file=sys.stderr,
            )
            return {"sent": False, "channel": "dev_log", "error": "EMAIL_SENDER ausente"}
        client = boto3.client("ses", region_name=region)
        body: dict = {"Text": {"Data": body_text.replace("\n", "\r\n"), "Charset": "UTF-8"}}
        if body_html:
            body["Html"] = {"Data": body_html, "Charset": "UTF-8"}
        resp = client.send_email(
            Source=sender,
            Destination={"ToAddresses": [recipient]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": body,
            },
        )
        print(
            f"[inove4us] Código School enviado via SES ({region}) para {recipient}",
            file=sys.stderr,
        )
        return {"sent": True, "channel": "ses", "message_id": resp.get("MessageId"), "region": region}
    except Exception as exc:
        print(f"[inove4us] Falha SES código School: {exc}", file=sys.stderr)
        print(
            f"[inove4us][DEV-MAIL] School código para {recipient}: {access_code}",
            file=sys.stderr,
        )
        return {"sent": False, "channel": "ses", "error": str(exc)}


def send_school_gestor_credentials_email(
    *,
    recipient: str,
    password: str = "",
    acesso_url: str,
    razao_social: str | None = None,
) -> dict:
    """Aviso de que a escola paga está pronta. A entrada é por código, sem senha."""
    recipient = (recipient or "").strip().lower()
    acesso_url = (acesso_url or "https://school.inove4us.com.br/acesso").strip()
    escola = (razao_social or "sua escola").strip() or "sua escola"
    logo_url = _email_logo_url()

    if not recipient or "@" not in recipient:
        return {"sent": False, "channel": "none", "error": "destinatário ausente"}
    password = ""

    subject = "Acesso à Torre de Controle | inove4us School"
    body_text = textwrap.dedent(
        f"""\
        Olá!

        A conta da instituição {escola} está pronta na Torre de Controle inove4us School.

        Entre em school.inove4us.com.br com este e-mail; o código chega na hora.

        Login (e-mail): {recipient}
        Acesse: {acesso_url}

        Se você não solicitou este cadastro, ignore esta mensagem.

        Equipe inove4us
        contato@inove4us.com.br
        """
    ).strip()

    def _esc(s: str) -> str:
        return (
            (s or "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br/>")
        )

    body_html = f"""<!DOCTYPE html>
<html lang="pt-BR"><body style="font-family:Segoe UI,system-ui,sans-serif;color:#1c1917;line-height:1.5">
  <p><img src="{logo_url}" alt="inove4us" width="180" height="48" style="display:block;max-width:180px;height:auto;border:0;outline:none;text-decoration:none"/></p>
  <p>A conta da instituição <strong>{_esc(escola)}</strong> está pronta na Torre de Controle inove4us School.</p>
  <p>Entre em <strong>school.inove4us.com.br</strong> com este e-mail; o código chega na hora.</p>
  <p>Login (e-mail): <strong>{_esc(recipient)}</strong></p>
  <p><a href="{_esc(acesso_url)}" style="display:inline-block;background:#9f1239;color:#fff;padding:12px 20px;border-radius:10px;text-decoration:none;font-weight:700">Acessar a Torre de Controle</a></p>
  <p style="font-size:12px;color:#78716c">Se o botão não funcionar: {_esc(acesso_url)}</p>
</body></html>"""

    if _dev_mode():
        print(
            f"[inove4us][DEV-MAIL] School gestor {recipient} url={acesso_url}",
            file=sys.stderr,
        )
        return {"sent": True, "channel": "dev_log"}

    try:
        import boto3

        region = (
            os.environ.get("SES_REGION")
            or os.environ.get("AWS_REGION")
            or os.environ.get("AWS_DEFAULT_REGION")
            or "us-east-2"
        )
        sender = os.environ.get("EMAIL_SENDER") or os.environ.get("SES_SENDER")
        if not sender:
            print(
                "[inove4us] EMAIL_SENDER ausente — credencial School não enviada.",
                file=sys.stderr,
            )
            return {"sent": False, "channel": "dev_log", "error": "EMAIL_SENDER ausente"}

        client = boto3.client("ses", region_name=region)
        resp = client.send_email(
            Source=sender,
            Destination={"ToAddresses": [recipient]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": body_text.replace("\n", "\r\n"), "Charset": "UTF-8"},
                    "Html": {"Data": body_html, "Charset": "UTF-8"},
                },
            },
        )
        message_id = resp.get("MessageId")
        print(
            f"[inove4us] Credencial School enviada via SES ({region}) de {sender} para {recipient} id={message_id}",
            file=sys.stderr,
        )
        return {"sent": True, "channel": "ses", "message_id": message_id, "region": region}
    except Exception as exc:
        print(f"[inove4us] Falha SES credencial School: {exc}", file=sys.stderr)
        return {"sent": False, "channel": "ses", "error": str(exc)}


def send_homologador_credentials_email(
    *,
    recipient: str,
    nome: str,
    password: str,
    school_acesso_url: str,
    inove_invite_url: str,
    razao_social: str | None = None,
    school_bypass_url: str | None = None,
    inove_bypass_url: str | None = None,
) -> dict:
    """Um único e-mail: credenciais + como iniciar a sessão de homologação."""
    recipient = (recipient or "").strip().lower()
    password = (password or "").strip()
    nome = (nome or "").strip() or "Homologador(a)"
    school_acesso_url = (
        school_acesso_url or "https://school.inove4us.com.br/acesso"
    ).strip()
    inove_invite_url = (inove_invite_url or "").strip()
    school_bypass_url = (school_bypass_url or "").strip()
    inove_bypass_url = (inove_bypass_url or "").strip()
    escola = (razao_social or "Escola Teste").strip() or "Escola Teste"
    logo_url = _email_logo_url()
    homologacao_url = "https://school.inove4us.com.br/homologacao"

    if not recipient or "@" not in recipient or not password:
        return {
            "sent": False,
            "channel": "none",
            "error": "destinatário ou senha ausente",
        }
    if not inove_invite_url:
        return {
            "sent": False,
            "channel": "none",
            "error": "invite_url Inove ausente",
        }

    bypass_school_block = ""
    if school_bypass_url:
        bypass_school_block = (
            f"\n        Primeiro libere o acesso (sistema ainda em lançamento):\n"
            f"        {school_bypass_url}\n"
        )
    bypass_inove_block = ""
    if inove_bypass_url:
        bypass_inove_block = (
            f"\n        Se o Inove mostrar “em breve”, abra antes:\n"
            f"        {inove_bypass_url}\n"
        )

    subject = "Seu acesso de homologação | inove4us School + Inove"
    body_text = textwrap.dedent(
        f"""\
        Olá, {nome}!

        Você foi cadastrada(o) como homologadora(or) do inove4us
        (instituição de teste: {escola}).

        ================================
        COMO INICIAR A HOMOLOGAÇÃO
        ================================

        A) School — Torre de Controle
        {bypass_school_block}
        1. Acesse: {school_acesso_url}
        2. Entre com:
           E-mail: {recipient}
           Senha: {password}
        3. No menu superior, abra “Homologação”
           ({homologacao_url})
        4. Clique em “Nova sessão”
        5. Clique em “Iniciar” (começa a contar o tempo)
        6. Clique em “Preencher roteiro desta sessão” e vá marcando
           os passos (Escola → Professor → Ponte)
        7. Se precisar parar: volte em Homologação → registre a
           interrupção / pause → retome depois na mesma sessão
           (não crie outra)

        B) Inove — Mesa do Professor (persona professor)
        {bypass_inove_block}
        1. Abra o convite (mesmo e-mail):
           {inove_invite_url}
        2. Complete o cadastro rápido
        3. Você receberá um CÓDIGO neste mesmo e-mail — digite na tela
        4. Use a Mesa quando o roteiro pedir a parte do professor
           (pode ser outra aba/janela)

        Dica: faça School e Inove em abas separadas. Tudo que você
        marcar no roteiro fica gravado na sua sessão.

        Equipe inove4us
        contato@inove4us.com.br
        """
    ).strip()

    def _esc(s: str) -> str:
        return (
            (s or "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br/>")
        )

    bypass_school_html = ""
    if school_bypass_url:
        bypass_school_html = f"""
  <p><strong>Antes do login</strong> (sistema ainda em lançamento), abra uma vez:</p>
  <p><a href="{_esc(school_bypass_url)}" style="display:inline-block;background:#1e2a4a;color:#fff;padding:10px 16px;border-radius:10px;text-decoration:none;font-weight:700">Liberar School (bypass)</a></p>"""
    bypass_inove_html = ""
    if inove_bypass_url:
        bypass_inove_html = f"""
  <p>Se aparecer “em breve”, abra antes:</p>
  <p><a href="{_esc(inove_bypass_url)}" style="display:inline-block;background:#1e2a4a;color:#fff;padding:10px 16px;border-radius:10px;text-decoration:none;font-weight:700">Liberar Inove (bypass)</a></p>"""

    body_html = f"""<!DOCTYPE html>
<html lang="pt-BR"><body style="font-family:Segoe UI,system-ui,sans-serif;color:#1c1917;line-height:1.55">
  <p><img src="{logo_url}" alt="inove4us" width="180" height="48" style="display:block;max-width:180px;height:auto;border:0"/></p>
  <p>Olá, <strong>{_esc(nome)}</strong>!</p>
  <p>Você foi cadastrada(o) como <strong>homologadora(or)</strong> do inove4us
  (instituição de teste: {_esc(escola)}).</p>

  <h2 style="margin:1.4rem 0 0.6rem;font-size:1.05rem;color:#0f766e">Como iniciar a homologação</h2>

  <h3 style="margin:1rem 0 0.4rem;font-size:1rem">A) School — Torre de Controle</h3>
  {bypass_school_html}
  <p>Login: <strong>{_esc(recipient)}</strong><br/>
  Senha: <strong>{_esc(password)}</strong></p>
  <p><a href="{_esc(school_acesso_url)}" style="display:inline-block;background:#0f766e;color:#fff;padding:12px 20px;border-radius:10px;text-decoration:none;font-weight:700">1. Abrir School / login</a></p>
  <ol style="padding-left:1.2rem;margin:0.5rem 0">
    <li>No menu, abra <strong>Homologação</strong></li>
    <li>Clique em <strong>Nova sessão</strong></li>
    <li>Clique em <strong>Iniciar</strong> (começa o tempo da sessão)</li>
    <li>Clique em <strong>Preencher roteiro desta sessão</strong> e marque os passos</li>
    <li>Se precisar parar: volte em Homologação → registre a <strong>interrupção</strong> ou <strong>Pause</strong> → retome na <em>mesma</em> sessão</li>
  </ol>
  <p><a href="{_esc(homologacao_url)}" style="display:inline-block;background:#0f766e;color:#fff;padding:10px 16px;border-radius:10px;text-decoration:none;font-weight:700">Abrir página Homologação</a></p>

  <h3 style="margin:1.4rem 0 0.4rem;font-size:1rem">B) Inove — Mesa do Professor</h3>
  {bypass_inove_html}
  <p>Use o <strong>mesmo e-mail</strong>. Abra o convite, complete o cadastro e digite o
  <strong>código</strong> que chegará nesta caixa.</p>
  <p><a href="{_esc(inove_invite_url)}" style="display:inline-block;background:#9f1239;color:#fff;padding:12px 20px;border-radius:10px;text-decoration:none;font-weight:700">Abrir convite Inove</a></p>
  <p style="font-size:13px;color:#57534e">Dica: School e Inove em abas separadas. O roteiro grava na sua sessão.</p>
</body></html>"""

    if _dev_mode():
        print(
            f"[inove4us][DEV-MAIL] Homologador {recipient} senha={password} "
            f"school={school_acesso_url} inove={inove_invite_url}",
            file=sys.stderr,
        )
        return {"sent": True, "channel": "dev_log"}

    try:
        import boto3

        region = (
            os.environ.get("SES_REGION")
            or os.environ.get("AWS_REGION")
            or os.environ.get("AWS_DEFAULT_REGION")
            or "us-east-2"
        )
        sender = os.environ.get("EMAIL_SENDER") or os.environ.get("SES_SENDER")
        if not sender:
            print(
                "[inove4us] EMAIL_SENDER ausente — pacote homologador não enviado.",
                file=sys.stderr,
            )
            return {"sent": False, "channel": "dev_log", "error": "EMAIL_SENDER ausente"}

        client = boto3.client("ses", region_name=region)
        resp = client.send_email(
            Source=sender,
            Destination={"ToAddresses": [recipient]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": body_text.replace("\n", "\r\n"), "Charset": "UTF-8"},
                    "Html": {"Data": body_html, "Charset": "UTF-8"},
                },
            },
        )
        message_id = resp.get("MessageId")
        print(
            f"[inove4us] Pacote homologador SES ({region}) de {sender} "
            f"para {recipient} id={message_id}",
            file=sys.stderr,
        )
        return {
            "sent": True,
            "channel": "ses",
            "message_id": message_id,
            "region": region,
        }
    except Exception as exc:
        print(f"[inove4us] Falha SES homologador: {exc}", file=sys.stderr)
        return {"sent": False, "channel": "ses", "error": str(exc)}


def send_desafio_convite_email(
    *,
    recipient: str,
    convidado_por_nome: str,
    desafio_titulo: str,
    papel_ou_parte: str | None,
    convite_url: str,
    desafio_descricao: str | None = None,
    card_titulo: str | None = None,
    card_descricao: str | None = None,
) -> dict:
    """Convite pontual multidisciplinar — e-mail começa pelo desafio e pelo card."""
    recipient = (recipient or "").strip().lower()
    convidado_por_nome = (convidado_por_nome or "Um professor").strip()
    desafio_titulo = (desafio_titulo or "Desafio").strip()
    desafio_desc = (desafio_descricao or desafio_titulo).strip()
    card_tit = (card_titulo or "").strip()
    card_desc = (card_descricao or card_tit).strip()
    papel = (papel_ou_parte or card_tit).strip()
    logo_url = _email_logo_url()
    subject = f"Convite multidisciplinar — {desafio_titulo[:80]} | inove4us"
    body_text = textwrap.dedent(
        f"""\
        Olá!

        === DESAFIO ===
        {desafio_desc}

        === CARD ASSOCIADO ===
        {card_desc or "(card a combinar)"}

        {convidado_por_nome} convidou você (e-mail: {recipient}) para colaborar neste desafio multidisciplinar.
        Ao aceitar com um clique, o desafio entra no seu mapa de realizações.
        Depois você planeja as suas aulas — o outro professor não vê o seu planejamento.

        Aceite pelo link (faça login com este e-mail se ainda não tiver sessão):
        {convite_url}

        Se você não esperava este convite, ignore esta mensagem.

        Equipe inove4us
        contato@inove4us.com.br
        """
    ).strip()

    def _esc(s: str) -> str:
        return (
            (s or "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br/>")
        )

    body_html = f"""<!DOCTYPE html>
<html lang="pt-BR"><body style="font-family:Segoe UI,system-ui,sans-serif;color:#1c1917;line-height:1.5">
  <p><img src="{logo_url}" alt="inove4us" width="180" height="48" style="display:block;max-width:180px;height:auto;border:0;outline:none;text-decoration:none"/></p>
  <h2 style="margin:0 0 8px;font-size:14px;letter-spacing:.12em;text-transform:uppercase;color:#9f1239">Desafio</h2>
  <p style="margin:0 0 16px;white-space:pre-wrap">{_esc(desafio_desc)}</p>
  <h2 style="margin:0 0 8px;font-size:14px;letter-spacing:.12em;text-transform:uppercase;color:#9f1239">Card associado</h2>
  <p style="margin:0 0 16px;white-space:pre-wrap">{_esc(card_desc or card_tit or "Card a combinar")}</p>
  <p><strong>{_esc(convidado_por_nome)}</strong> convidou <strong>{_esc(recipient)}</strong> para este desafio multidisciplinar.</p>
  <p>Com um clique o desafio entra no seu mapa. Depois você planeja as suas aulas — o planejamento de cada professor fica isolado.</p>
  {"<p>Parte: <strong>" + _esc(papel) + "</strong></p>" if papel else ""}
  <p><a href="{convite_url}" style="display:inline-block;background:#9f1239;color:#fff;padding:12px 20px;border-radius:10px;text-decoration:none;font-weight:700">Aceitar e adicionar ao meu mapa</a></p>
  <p style="font-size:12px;color:#78716c">Se o botão não funcionar: {convite_url}</p>
</body></html>"""

    if _dev_mode():
        print(
            f"[inove4us][DEV-MAIL] Convite para {recipient}: {convite_url}",
            file=sys.stderr,
        )
        return {"sent": True, "channel": "dev_log"}

    try:
        import boto3

        region = (
            os.environ.get("SES_REGION")
            or os.environ.get("AWS_REGION")
            or os.environ.get("AWS_DEFAULT_REGION")
            or "us-east-2"
        )
        sender = os.environ.get("EMAIL_SENDER") or os.environ.get("SES_SENDER")
        if not sender:
            print("[inove4us] EMAIL_SENDER ausente — convite só no log.", file=sys.stderr)
            print(f"[inove4us][DEV-MAIL] Convite para {recipient}: {convite_url}", file=sys.stderr)
            return {"sent": False, "channel": "dev_log", "error": "EMAIL_SENDER ausente"}

        client = boto3.client("ses", region_name=region)
        resp = client.send_email(
            Source=sender,
            Destination={"ToAddresses": [recipient]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": body_text.replace("\n", "\r\n"), "Charset": "UTF-8"},
                    "Html": {"Data": body_html, "Charset": "UTF-8"},
                },
            },
        )
        message_id = resp.get("MessageId")
        print(
            f"[inove4us] Convite enviado via SES ({region}) de {sender} para {recipient} id={message_id}",
            file=sys.stderr,
        )
        return {"sent": True, "channel": "ses", "message_id": message_id, "region": region}
    except Exception as exc:
        print(f"[inove4us] Falha SES convite: {exc}", file=sys.stderr)
        print(f"[inove4us][DEV-MAIL] Convite para {recipient}: {convite_url}", file=sys.stderr)
        return {
            "sent": False,
            "channel": "dev_log",
            "error": str(exc),
            "convite_url_fallback": convite_url,
        }


def _esc_html(s: str) -> str:
    return (
        (s or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )


def _send_ses_sync(*, recipient: str, subject: str, body_text: str, body_html: str) -> dict:
    recipient = (recipient or "").strip().lower()
    if not recipient or "@" not in recipient:
        return {"sent": False, "channel": "none", "error": "destinatário ausente"}
    if _dev_mode():
        print(f"[inove4us][DEV-MAIL] {subject} -> {recipient}", file=sys.stderr)
        return {"sent": True, "channel": "dev_log"}
    try:
        import boto3

        region = (
            os.environ.get("SES_REGION")
            or os.environ.get("AWS_REGION")
            or os.environ.get("AWS_DEFAULT_REGION")
            or "us-east-2"
        )
        sender = os.environ.get("EMAIL_SENDER") or os.environ.get("SES_SENDER")
        if not sender:
            print("[inove4us] EMAIL_SENDER ausente — e-mail 146 não enviado.", file=sys.stderr)
            return {"sent": False, "channel": "dev_log", "error": "EMAIL_SENDER ausente"}
        client = boto3.client("ses", region_name=region)
        resp = client.send_email(
            Source=sender,
            Destination={"ToAddresses": [recipient]},
            Message={
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": body_text.replace("\n", "\r\n"), "Charset": "UTF-8"},
                    "Html": {"Data": body_html, "Charset": "UTF-8"},
                },
            },
        )
        return {
            "sent": True,
            "channel": "ses",
            "message_id": resp.get("MessageId"),
            "region": region,
        }
    except Exception as exc:
        print(f"[inove4us] Falha SES 146: {exc}", file=sys.stderr)
        return {"sent": False, "channel": "ses", "error": str(exc)}


def send_teacher_invite_reminder_email(
    *,
    recipient: str,
    nome: str,
    instituicao_nome: str,
    disciplina: str,
    invite_url: str,
) -> dict:
    recipient = (recipient or "").strip().lower()
    nome = (nome or "").strip() or "professor(a)"
    escola = (instituicao_nome or "sua escola").strip() or "sua escola"
    disc = (disciplina or "sua turma").strip() or "sua turma"
    link = (invite_url or "").strip()
    if not link:
        return {"sent": False, "channel": "none", "error": "invite_url ausente"}
    subject = "🎯 Sua turma já te espera no inove4us!"
    body_text = textwrap.dedent(
        f"""\
        Oi, {nome}!

        A {escola} já te chamou pro time do inove4us — falta só você topar o desafio. Sua turma de {disc} está pronta, esperando por você.

        Leva menos de 2 minutos: {link}

        Se ainda não tiver conta, é só criar direto por esse link, com este e-mail.

        Bora começar? 🚀
        Equipe inove4us
        """
    ).strip()
    logo_url = _email_logo_url()
    body_html = f"""<!DOCTYPE html>
<html lang="pt-BR"><body style="font-family:Segoe UI,system-ui,sans-serif;color:#1c1917;line-height:1.5">
  <p><img src="{logo_url}" alt="inove4us" width="180" height="48" style="display:block;max-width:180px;height:auto;border:0"/></p>
  <p>Oi, {_esc_html(nome)}!</p>
  <p>A <strong>{_esc_html(escola)}</strong> já te chamou pro time do inove4us — falta só você topar o desafio. Sua turma de <strong>{_esc_html(disc)}</strong> está pronta, esperando por você.</p>
  <p><a href="{_esc_html(link)}" style="display:inline-block;background:#9f1239;color:#fff;padding:12px 20px;border-radius:10px;text-decoration:none;font-weight:700">Topar o desafio</a></p>
  <p style="font-size:12px;color:#78716c">Se o botão não funcionar: {_esc_html(link)}</p>
  <p>Se ainda não tiver conta, é só criar direto por esse link, com este e-mail.</p>
  <p>Bora começar? 🚀<br/>Equipe inove4us</p>
</body></html>"""
    return _send_ses_sync(
        recipient=recipient, subject=subject, body_text=body_text, body_html=body_html
    )


def send_gestor_daily_digest_email(
    *,
    recipient: str,
    nome: str,
    instituicao_nome: str,
    etapa_atual: int,
    etapa_rotulo: str,
    aceitos: int,
    convidados: int,
    usando: int,
    licencas_uso: int,
    licencas_total: int,
    dias_ativos_7: int,
    painel_url: str,
) -> dict:
    recipient = (recipient or "").strip().lower()
    nome = (nome or "").strip() or "gestor(a)"
    escola = (instituicao_nome or "sua escola").strip() or "sua escola"
    link = (painel_url or "https://school.inove4us.com.br").strip()
    subject = f"📊 Resumo do dia — {escola} no inove4us"
    body_text = textwrap.dedent(
        f"""\
        Olá, {nome}!

        Aqui vai o retrato de hoje da sua escola no inove4us:

        - Etapa atual: {etapa_atual}/9 — {etapa_rotulo}
        - Professores: {aceitos} de {convidados} aceitaram o convite · {usando} já estão usando
        - Licenças em uso: {licencas_uso}/{licencas_total}
        - Dias ativos nos últimos 7: {dias_ativos_7}

        Veja o painel completo: {link}

        Não quer receber esse resumo todo dia? Desative em Comunicação → Preferências.

        Equipe inove4us
        """
    ).strip()
    logo_url = _email_logo_url()
    body_html = f"""<!DOCTYPE html>
<html lang="pt-BR"><body style="font-family:Segoe UI,system-ui,sans-serif;color:#1c1917;line-height:1.5">
  <p><img src="{logo_url}" alt="inove4us" width="180" height="48" style="display:block;max-width:180px;height:auto;border:0"/></p>
  <p>Olá, {_esc_html(nome)}!</p>
  <p>Aqui vai o retrato de hoje da <strong>{_esc_html(escola)}</strong> no inove4us:</p>
  <ul>
    <li>Etapa atual: {int(etapa_atual or 0)}/9 — {_esc_html(str(etapa_rotulo or '—'))}</li>
    <li>Professores: {int(aceitos or 0)} de {int(convidados or 0)} aceitaram o convite · {int(usando or 0)} já estão usando</li>
    <li>Licenças em uso: {int(licencas_uso or 0)}/{int(licencas_total or 0)}</li>
    <li>Dias ativos nos últimos 7: {int(dias_ativos_7 or 0)}</li>
  </ul>
  <p><a href="{_esc_html(link)}" style="display:inline-block;background:#9f1239;color:#fff;padding:12px 20px;border-radius:10px;text-decoration:none;font-weight:700">Ver o painel</a></p>
  <p style="font-size:12px;color:#78716c">Não quer receber esse resumo todo dia? Desative em Comunicação → Preferências.</p>
  <p>Equipe inove4us</p>
</body></html>"""
    return _send_ses_sync(
        recipient=recipient, subject=subject, body_text=body_text, body_html=body_html
    )
