"""Cron diário: escolas cuja assinatura passou da tolerância voltam a gratuitas."""
from __future__ import annotations

from db import get_conn
from plano_validade import vencer_planos


def main() -> int:
    with get_conn() as conn:
        with conn.cursor() as cur:
            n = vencer_planos(cur)
    print(f"vencidas {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
