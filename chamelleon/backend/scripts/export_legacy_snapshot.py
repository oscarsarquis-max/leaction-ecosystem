"""Reexporta o snapshot legado. Único ponto que lê LEGACY_QUEST_DATABASE_URL.

Não imprime a URL nem a senha. Só SELECT. Grava JSON ordenado e o manifesto.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

BACKEND = Path(__file__).resolve().parents[1]
SNAPSHOT = BACKEND / "app" / "data" / "legacy_snapshot"

TABLES = {
    "ctdi_quest": {
        "columns": [
            "id_ques",
            "desc_ques",
            "id_dime",
            "id_doma",
            "prefu_ques",
            "setor_ques",
            "presurvey_ques",
        ],
        "order": "id_ques",
    },
    "ctdi_rubricas": {
        "columns": ["id_ques", "grad_rubr", "label_rubr", "desc_rubr"],
        "order": "id_ques, grad_rubr",
    },
    "leaf_dime": {
        "columns": [
            "id_dime",
            "name_dime",
            "desc_dime",
            "long_description",
            "code_dime",
            "perspective_dime",
        ],
        "order": "id_dime",
    },
    "leaf_doma": {
        "columns": ["id_doma", "name_doma", "desc_doma", "vetor_estrategico"],
        "order": "id_doma",
    },
    "leaf_bloc": {
        "columns": [
            "id_bloc",
            "name_bloc",
            "desc_bloc",
            "id_dime",
            "id_doma",
            "level_bloc",
            "quali_bloc",
        ],
        "order": "id_bloc",
    },
    "leaf_derv": {
        "columns": [
            "id_derv",
            "id_bloc",
            "name_derv",
            "desc_derv",
            "derv_defi",
            "derv_comp",
            "derv_metr",
            "criteria_dod",
        ],
        "order": "id_derv",
    },
}


def _connect():
    database_url = os.getenv("LEGACY_QUEST_DATABASE_URL")
    if not database_url:
        raise SystemExit("LEGACY_QUEST_DATABASE_URL ausente. A aplicação não usa esta variável.")
    import psycopg2
    from psycopg2.extras import RealDictCursor

    parsed = urlparse(database_url)
    dbname = (parsed.path or "/LeAction_SysF").lstrip("/").split("?")[0]
    conn = psycopg2.connect(
        host=parsed.hostname or "127.0.0.1",
        port=parsed.port or 5432,
        dbname=dbname,
        user=unquote(parsed.username or "postgres"),
        password=unquote(parsed.password or ""),
        client_encoding="UTF8",
    )
    conn.set_session(readonly=True, autocommit=True)
    return conn, RealDictCursor, parsed.hostname, parsed.port, dbname


def _json_default(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def main() -> None:
    sys.path.insert(0, str(BACKEND))
    from dotenv import load_dotenv

    load_dotenv(BACKEND / ".env")
    conn, cursor_factory, host, port, dbname = _connect()
    SNAPSHOT.mkdir(parents=True, exist_ok=True)
    files = {}
    try:
        cur = conn.cursor(cursor_factory=cursor_factory)
        for table, spec in TABLES.items():
            columns = ", ".join(spec["columns"])
            cur.execute(
                f"SELECT {columns} FROM public.{table} ORDER BY {spec['order']}"
            )
            rows = []
            for row in cur.fetchall():
                item = {}
                for column in spec["columns"]:
                    value = row[column]
                    if column == "criteria_dod" and isinstance(value, str):
                        try:
                            value = json.loads(value)
                        except json.JSONDecodeError:
                            pass
                    item[column] = value
                rows.append(item)
            path = SNAPSHOT / f"{table}.json"
            payload = json.dumps(rows, ensure_ascii=False, indent=2, default=_json_default)
            if not payload.endswith("\n"):
                payload += "\n"
            path.write_text(payload, encoding="utf-8", newline="\n")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            files[table] = {"rows": len(rows), "sha256": digest, "file": f"{table}.json"}
            print(f"{table} rows={len(rows)} sha256={digest}")
    finally:
        conn.close()

    manifest = {
        "origin": {
            "host": host,
            "port": port,
            "database": dbname,
            "note": "Cópia só leitura do banco legado apontado pelo .env do Chamelleon.",
        },
        "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tables": list(TABLES),
        "files": files,
    }
    manifest_path = SNAPSHOT / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print("manifest", manifest_path.name)


if __name__ == "__main__":
    main()
