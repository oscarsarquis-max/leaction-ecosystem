"""CPF ou CNPJ da padaria (GESTAO-034).

O padeiro que trabalha sozinho pode assinar como pessoa física. Guarda-se um
dos dois, sem máscara: 11 dígitos no `cpf` ou 14 caracteres no `cnpj`.
"""

from __future__ import annotations

import re

from app.domain import cnpj as cnpj_dom
from app.models.organizacao import Organizacao

_MASCARA = re.compile(r"[.\-/\s]")


class DocumentoInvalido(ValueError):
    def __init__(self, mensagem: str) -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem


def limpar(valor: str) -> str:
    return _MASCARA.sub("", valor or "").upper()


def _digito_cpf(base: str) -> str:
    soma = sum(int(digito) * peso for digito, peso in zip(base, range(len(base) + 1, 1, -1)))
    resto = soma % 11
    return "0" if resto < 2 else str(11 - resto)


def cpf_valido(digitos: str) -> bool:
    if len(digitos) != 11 or not digitos.isdigit() or digitos == digitos[0] * 11:
        return False
    return digitos[9] == _digito_cpf(digitos[:9]) and digitos[10] == _digito_cpf(digitos[:10])


def classificar(valor: str) -> tuple[str, str]:
    """Devolve `("cpf"|"cnpj", sem_mascara)` ou levanta `DocumentoInvalido`."""
    limpo = limpar(valor)
    if len(limpo) == 11 and limpo.isdigit():
        if not cpf_valido(limpo):
            raise DocumentoInvalido("CPF inválido: confira os dígitos.")
        return "cpf", limpo
    if len(limpo) == 14:
        try:
            return "cnpj", cnpj_dom.normalizar(limpo)
        except cnpj_dom.CnpjInvalido as exc:
            texto = str(exc)
            if not texto.startswith("CNPJ inválido"):
                texto = f"CNPJ inválido: {texto}"
            raise DocumentoInvalido(texto) from None
    raise DocumentoInvalido("Digite um CPF (11 dígitos) ou um CNPJ (14).")


def formatar_cpf(digitos: str) -> str:
    c = limpar(digitos)
    if len(c) != 11:
        return digitos
    return f"{c[0:3]}.{c[3:6]}.{c[6:9]}-{c[9:11]}"


def apresentar(org: Organizacao) -> tuple[str | None, str | None]:
    """Documento formatado e o tipo (`cpf`, `cnpj` ou ausente)."""
    if org.cpf:
        return formatar_cpf(org.cpf), "cpf"
    if org.cnpj:
        return cnpj_dom.formatar(org.cnpj), "cnpj"
    return None, None


def gravar(org: Organizacao, valor: str | None) -> None:
    """Grava um e limpa o outro. Vazio limpa os dois. Não confere unicidade."""
    if not (valor or "").strip():
        org.cpf = None
        org.cnpj = None
        return
    tipo, limpo = classificar(str(valor))
    if tipo == "cpf":
        org.cpf = limpo
        org.cnpj = None
    else:
        org.cnpj = limpo
        org.cpf = None
