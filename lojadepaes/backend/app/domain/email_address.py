"""E-mail que a Loja aceita em pedido, solicitação de data e fidelidade."""

from __future__ import annotations

import logging
import os
import random
import socket
import struct
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout

from app.domain.errors import ConfirmationError

LOG = logging.getLogger("lojadepaes.email")
EMAIL_MISSING = "Confira o e-mail: não conseguimos encontrar esse endereço."
DNS_TIMEOUT_SECONDS = 2.0
RESERVED_EXACT = frozenset({"example.com", "example.net", "example.org", "localhost"})
RESERVED_SUFFIXES = (".example", ".test", ".invalid", ".localhost")
_DNS_SERVERS = ("1.1.1.1", "8.8.8.8")


def _domain_of(email: str) -> str:
    return email.rsplit("@", 1)[-1].strip(".").lower()


def is_reserved_domain(domain: str) -> bool:
    host = domain.strip(".").lower()
    if host in RESERVED_EXACT:
        return True
    return any(host.endswith(suffix) for suffix in RESERVED_SUFFIXES)


def _encode_name(name: str) -> bytes:
    parts = [part for part in name.split(".") if part]
    out = b""
    for part in parts:
        label = part.encode("idna")
        out += bytes([len(label)]) + label
    return out + b"\x00"


def _skip_name(packet: bytes, offset: int) -> int:
    while offset < len(packet):
        length = packet[offset]
        if length == 0:
            return offset + 1
        if length & 0xC0 == 0xC0:
            return offset + 2
        offset += 1 + length
    return offset


def _query(name: str, qtype: int, timeout: float) -> str:
    """Devolve 'yes', 'no' ou 'fail'."""
    payload = struct.pack("!HHHHHH", random.randint(0, 65535), 0x0100, 1, 0, 0, 0)
    payload += _encode_name(name) + struct.pack("!HH", qtype, 1)
    last_fail = True
    for server in _DNS_SERVERS:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        try:
            sock.sendto(payload, (server, 53))
            data, _addr = sock.recvfrom(2048)
        except OSError:
            continue
        finally:
            sock.close()
        if len(data) < 12:
            continue
        _id, flags, _qd, ancount, _ns, _ar = struct.unpack("!HHHHHH", data[:12])
        rcode = flags & 0x000F
        if rcode == 3:
            return "no"
        if rcode != 0:
            last_fail = True
            continue
        last_fail = False
        offset = 12
        offset = _skip_name(data, offset) + 4
        found = 0
        for _ in range(ancount):
            offset = _skip_name(data, offset)
            if offset + 10 > len(data):
                break
            rtype, _rclass, _ttl, rdlen = struct.unpack("!HHIH", data[offset : offset + 10])
            offset += 10 + rdlen
            if rtype == qtype:
                found += 1
        if found:
            return "yes"
        return "no"
    return "fail" if last_fail else "no"


def lookup_mx_or_a(domain: str, timeout: float = DNS_TIMEOUT_SECONDS) -> str:
    """'yes' se há MX ou A, 'no' se não há, 'fail' se o DNS não respondeu."""

    def _run() -> str:
        mx = _query(domain, 15, timeout)
        if mx == "yes":
            return "yes"
        address = _query(domain, 1, timeout)
        if address == "yes":
            return "yes"
        if mx == "fail" and address == "fail":
            return "fail"
        if mx == "fail" or address == "fail":
            # Uma consulta falhou e a outra não achou registro: trate como falha do DNS.
            return "fail"
        return "no"

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(_run).result(timeout=timeout + 0.2)
    except (FuturesTimeout, OSError):
        return "fail"


def assert_deliverable_email(email: str) -> str:
    cleaned = email.strip().lower()
    domain = _domain_of(cleaned)
    if not domain or "." not in domain:
        raise ConfirmationError(EMAIL_MISSING)
    if is_reserved_domain(domain):
        raise ConfirmationError(EMAIL_MISSING)
    if os.environ.get("PYTEST_CURRENT_TEST") and os.environ.get("LOJADEPAES_EMAIL_DNS", "mock") == "mock":
        return cleaned
    result = lookup_mx_or_a(domain)
    if result == "fail":
        LOG.warning("dns_indisponivel dominio=%s; e-mail aceito", domain)
        return cleaned
    if result != "yes":
        raise ConfirmationError(EMAIL_MISSING)
    return cleaned
