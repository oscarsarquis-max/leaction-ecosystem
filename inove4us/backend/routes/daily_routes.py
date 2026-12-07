"""
Vetor Dia a Dia — Blueprint Flask de aulas simples (~50 min).

Framework: Flask (não FastAPI). Validação manual (sem Pydantic no projeto).
Auth: sessão `inove4us_session` com `user.id_clie`.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, datetime
from typing import Any

from flask import Blueprint, jsonify, request, session
from psycopg2 import errors as pg_errors
from psycopg2.extras import RealDictCursor

from aulas_simples_models import FONTES, ensure_aulas_simples_table, normalize_status
from bncc_codigos import (
    extract_bncc_codigos,
    habilidades_bncc_da_aula,
    is_enem_codigo,
    montar_tema_rotulo,
    normalize_habilidades_bncc,
)
from db import get_conn
from horario_conflito import (
    ConflitoHorarioError,
    assert_sem_conflito_agenda,
    conflito_http,
    resolver_intervalo,
)
from services.methodology_service import (
    CACHE_VERSION,
    buscar_dinamicas_rapidas,
    get_dinamica_by_id,
    listar_dinamicas_rapidas,
    sugerir_dinamicas_para_contexto,
)

daily_bp = Blueprint("daily", __name__)

TEXT_LIMIT = 20_000
TEMA_LIMIT = 255
TURMA_LIMIT = 120
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

# Status que permitem exclusão (não apagar aula em andamento/realizada)
DELETABLE_STATUSES = frozenset({"draft", "planejado"})

ESTACOES_IDS = (
    "est_alinhamento",
    "est_entrega",
    "est_campo",
    "est_retro",
)

ESTACOES_TITULOS = {
    "est_alinhamento": "1 · Acolhida",
    "est_entrega": "2 · Conteúdo",
    "est_campo": "3 · Dinâmica",
    "est_retro": "4 · Fechamento",
}


def _agenda_status_from_aula(aula_status: str) -> str:
    """Mapeia status da aula simples → status do evento na agenda."""
    s = normalize_status(aula_status) or "planejado"
    if s == "em_execucao":
        return "em_execucao"
    if s == "realizado":
        return "concluido"
    return "planejado"


def _move_all_cards(kanban: dict | None, *, to_coluna: str, nota: str) -> dict:
    """Move todas as estações do ciclo para a coluna alvo (lote)."""
    base = _normalize_kanban_state(kanban) or {"tarefas": []}
    tarefas = list(base.get("tarefas") or [])
    by_id = {
        str(t.get("id") or "").strip(): dict(t)
        for t in tarefas
        if isinstance(t, dict) and str(t.get("id") or "").strip()
    }
    agora = datetime.utcnow().isoformat() + "Z"
    out = []
    for est_id in ESTACOES_IDS:
        prev = by_id.get(est_id) or {
            "id": est_id,
            "titulo": ESTACOES_TITULOS.get(est_id, est_id),
        }
        from_col = str(prev.get("coluna") or "para_fazer")
        item = dict(prev)
        item["titulo"] = item.get("titulo") or ESTACOES_TITULOS.get(est_id, est_id)
        if from_col != to_coluna:
            entrada = {
                "de": from_col,
                "para": to_coluna,
                "nota": nota,
                "em": agora,
            }
            hist = list(item.get("historico") or [])
            hist.append(entrada)
            item["historico"] = hist
            item["ultima_observacao"] = nota
        item["coluna"] = to_coluna
        item["id"] = est_id
        out.append(item)
        by_id.pop(est_id, None)
    # preserva cards extras se houver
    for _tid, t in by_id.items():
        item = dict(t)
        from_col = str(item.get("coluna") or "para_fazer")
        if from_col != to_coluna:
            hist = list(item.get("historico") or [])
            hist.append(
                {"de": from_col, "para": to_coluna, "nota": nota, "em": agora}
            )
            item["historico"] = hist
            item["ultima_observacao"] = nota
        item["coluna"] = to_coluna
        out.append(item)
    return {"tarefas": out}


def _is_prod() -> bool:
    env = (os.environ.get("INOVE4US_ENV") or os.environ.get("FLASK_ENV") or "").lower()
    return env == "production"


def _schema_ensure_allowed() -> bool:
    """
    Em produção o schema fica congelado até o cutover financeiro + migration 007.
    Local/dev: ensure automático. Prod: só com INOVE_DAILY_SCHEMA_ENSURE=1.
    """
    flag = (os.environ.get("INOVE_DAILY_SCHEMA_ENSURE") or "").strip().lower()
    if flag in ("1", "true", "yes"):
        return True
    if flag in ("0", "false", "no"):
        return False
    return not _is_prod()


def _require_user() -> dict | None:
    user = session.get("user")
    if not user or not user.get("id_clie"):
        return None
    if not str(user.get("mail_clie") or "").strip():
        return None
    return user


def _iso(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _catalog_tema_por_codigo(codigos: list[str]) -> dict[str, str]:
    from school_outbound import fetch_bncc_por_codigos, fetch_enem_habilidades

    out: dict[str, str] = {}
    bncc = [c for c in (codigos or []) if c and not str(c).upper().startswith("ENEM-")]
    enem = [c for c in (codigos or []) if str(c).upper().startswith("ENEM-")]
    if bncc:
        data = fetch_bncc_por_codigos(bncc)
        for item in data.get("items") or []:
            code = str(item.get("habilidade_codigo") or "").strip().upper()
            tema = str(item.get("tema") or "").strip()
            if code and tema:
                out[code] = tema
    if enem:
        data = fetch_enem_habilidades("", codigos=enem)
        for item in data.get("items") or []:
            code = str(item.get("habilidade_codigo") or "").strip().upper()
            tema = str(item.get("tema") or item.get("texto_oficial") or "").strip()
            if code and tema:
                out[code] = tema
    return out


def _serialize(row: dict, catalog_by_code: dict[str, str] | None = None) -> dict:
    codes = habilidades_bncc_da_aula(row)
    first = codes[0] if codes else None
    catalog_tema = None
    if first:
        if catalog_by_code is not None:
            catalog_tema = catalog_by_code.get(first)
        else:
            catalog_tema = _catalog_tema_por_codigo([first]).get(first)
    tema = montar_tema_rotulo(
        row.get("ementa_topico"),
        row.get("tema_aula"),
        catalog_tema=catalog_tema,
        habilidade_codigo=first,
    )
    return {
        "id": row["id"],
        "id_clie": row["id_clie"],
        "data_planejada": _iso(row.get("data_planejada")),
        "turma_nome": row.get("turma_nome"),
        "tema_aula": row.get("tema_aula") or "",
        "ementa_topico": row.get("ementa_topico") or "",
        "habilidades_bncc": codes,
        "habilidade_codigo": tema.get("habilidade_codigo"),
        "tema_legivel": tema.get("tema_legivel"),
        "tema_rotulo": tema.get("tema_rotulo") or (row.get("tema_aula") or ""),
        "objetivo_aprendizagem": row.get("objetivo_aprendizagem") or "",
        "acolhida": row.get("acolhida") or "",
        "conteudo_essencial": row.get("conteudo_essencial") or "",
        "dinamica_ativa_id": row.get("dinamica_ativa_id"),
        "dinamica_ativa_fonte": row.get("dinamica_ativa_fonte") or "mativas",
        "fechamento_checkout": row.get("fechamento_checkout") or "",
        "status": row.get("status") or "draft",
        "id_evento_agenda": row.get("id_evento_agenda"),
        "disciplina_id": row.get("disciplina_id"),
        "tipo_registro": row.get("tipo_registro") or "aula",
        "origem": row.get("origem") or "manual",
        "kanban_state": row.get("kanban_state")
        if isinstance(row.get("kanban_state"), (dict, list))
        else (_parse_json_field(row.get("kanban_state")) if row.get("kanban_state") else None),
        "data_inicio": _iso(row.get("data_inicio")),
        "data_conclusao": _iso(row.get("data_conclusao")),
        "feedback_json": _parse_json_field(row.get("feedback_json"))
        if row.get("feedback_json") is not None
        else None,
        "created_at": _iso(row.get("created_at")),
        "updated_at": _iso(row.get("updated_at")),
    }


def _parse_json_field(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, (bytes, memoryview)):
        value = bytes(value).decode("utf-8", errors="replace")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None
    return None


def _normalize_kanban_state(raw: Any) -> dict | None:
    data = _parse_json_field(raw) if not isinstance(raw, (dict, list)) else raw
    if data is None:
        return None
    if isinstance(data, list):
        return {"tarefas": data}
    if isinstance(data, dict):
        tarefas = data.get("tarefas")
        if isinstance(tarefas, list):
            return {"tarefas": tarefas}
        return data
    return None


def _agenda_titulo(tema: str, turma: str | None) -> str:
    tema = (tema or "Aula do dia").strip()[:160]
    turma = (turma or "").strip()
    if turma:
        return f"Dia a Dia · {tema} · {turma}"[:200]
    return f"Dia a Dia · {tema}"[:200]


def _agenda_nota(row: dict) -> str:
    parts = [
        "Ciclo rápido (~50 min): alinhamento → entrega → atividade → retro.",
    ]
    obj = (row.get("objetivo_aprendizagem") or "").strip()
    if obj:
        parts.append(f"Meta: {obj[:400]}")
    ementa = (row.get("ementa_topico") or "").strip()
    codes = habilidades_bncc_da_aula(row)
    if codes:
        parts.append("Tema BNCC: " + " · ".join(codes))
    if ementa:
        parts.append(f"Ementa: {ementa}")
    din = (row.get("dinamica_ativa_id") or "").strip()
    if din:
        cached = get_dinamica_by_id(din)
        if cached:
            parts.append(f"Atividade: {cached.get('nome')}")
        else:
            parts.append(f"Atividade: {din}")
    return "\n".join(parts)[:4000]


def _tema_materializa_agenda(tema: str) -> bool:
    """Rascunho sem tema (ou placeholder 78) não vira evento na Mesa/Radar."""
    t = (tema or "").strip()
    if not t:
        return False
    folded = " ".join(t.casefold().split())
    return folded not in {"aula em elaboracao", "aula em elaboração"}


def _sync_agenda_evento(cur, row: dict) -> int | None:
    """
    Cria ou atualiza evento na agenda executiva (tipo aula_dia).
    Retorna id_evento_agenda.
    """
    if not _tema_materializa_agenda(str(row.get("tema_aula") or "")):
        return row.get("id_evento_agenda")
    aula_id = int(row["id"])
    id_clie = int(row["id_clie"])
    data_p = row.get("data_planejada")
    if hasattr(data_p, "isoformat"):
        data_iso = data_p.isoformat()[:10]
    else:
        data_iso = str(data_p or "")[:10]
    if not data_iso:
        return row.get("id_evento_agenda")

    rotulo = montar_tema_rotulo(
        row.get("ementa_topico"),
        row.get("tema_aula"),
        habilidade_codigo=(habilidades_bncc_da_aula(row) or [None])[0],
    ).get("tema_rotulo")
    titulo = _agenda_titulo(rotulo or row.get("tema_aula") or "", row.get("turma_nome"))
    nota = _agenda_nota(row)
    meta = json.dumps(
        {
            "origem": "dia_a_dia",
            "aula_simples_id": aula_id,
            "ciclo": "rapido_50min",
        },
        ensure_ascii=False,
    )
    data_evento = f"{data_iso}T12:00:00"
    turma = (row.get("turma_nome") or "").strip() or None
    id_evento = row.get("id_evento_agenda")
    kanban = _normalize_kanban_state(row.get("kanban_state"))
    kanban_json = json.dumps(kanban or {"tarefas": []}, ensure_ascii=False)
    agenda_status = _agenda_status_from_aula(str(row.get("status") or "planejado"))

    disciplina_id = row.get("disciplina_id")
    origem_aula = _parse_origem(row.get("origem"), default="manual")

    if id_evento:
        cur.execute(
            """
            UPDATE public.inove_agenda_eventos
               SET data_evento = %s,
                   titulo = %s,
                   nota_texto = %s,
                   status = %s,
                   tipo = 'aula_dia',
                   meta_json = %s::jsonb,
                   turma = %s,
                   kanban_state = %s::jsonb,
                   disciplina_id = %s,
                   origem = %s
             WHERE id_evento = %s AND id_clie = %s
         RETURNING id_evento
            """,
            (
                data_evento,
                titulo,
                nota,
                agenda_status,
                meta,
                turma,
                kanban_json,
                disciplina_id,
                origem_aula,
                int(id_evento),
                id_clie,
            ),
        )
        updated = cur.fetchone()
        if updated:
            return int(updated["id_evento"] if isinstance(updated, dict) else updated[0])

    cur.execute(
        """
        INSERT INTO public.inove_agenda_eventos
            (id_clie, data_evento, titulo, nota_texto, status, tipo, meta_json,
             turma, kanban_state, disciplina_id, origem)
        VALUES (%s, %s, %s, %s, %s, 'aula_dia', %s::jsonb,
                %s, %s::jsonb, %s, %s)
        RETURNING id_evento
        """,
        (
            id_clie,
            data_evento,
            titulo,
            nota,
            agenda_status,
            meta,
            turma,
            kanban_json,
            disciplina_id,
            origem_aula,
        ),
    )
    created = cur.fetchone()
    new_id = int(created["id_evento"] if isinstance(created, dict) else created[0])
    cur.execute(
        """
        UPDATE public.inove_aulas_simples
           SET id_evento_agenda = %s, updated_at = CURRENT_TIMESTAMP
         WHERE id = %s AND id_clie = %s
        """,
        (new_id, aula_id, id_clie),
    )
    return new_id


def _assert_slot_daily(cur, *, id_clie: int, data_planejada, turma, exclude_id=None, titulo=None):
    """Dia a Dia ainda não tem hora real (placeholder 12:00–12:50).

    Só bloqueia a mesma turma no mesmo dia. Duas turmas do mesmo professor
    no mesmo dia são o caso comum e não são conflito (prompt 106).
    """
    ini, fim = resolver_intervalo(data=data_planejada)
    assert_sem_conflito_agenda(
        cur,
        id_clie=int(id_clie),
        data_ref=ini.date(),
        inicio=ini,
        fim=fim,
        turma=(turma or "").strip() or None,
        exclude_id=int(exclude_id) if exclude_id else None,
        titulo=titulo,
        somente_eixo_turma=True,
    )


def _evento_from_aula_simples(row: dict) -> dict[str, Any]:
    """Evento mínimo para o espelho School, com tema BNCC do Dia a Dia (86)."""
    data_p = row.get("data_planejada")
    if hasattr(data_p, "isoformat"):
        data_iso = data_p.isoformat()[:10]
    else:
        data_iso = str(data_p or "")[:10]
    return {
        "id_evento": row.get("id_evento_agenda"),
        "titulo": _agenda_titulo(str(row.get("tema_aula") or ""), row.get("turma_nome")),
        "nota_texto": _agenda_nota(row),
        "ementa_topico": (row.get("ementa_topico") or "").strip() or None,
        "tema_aula": row.get("tema_aula"),
        "habilidades_bncc": habilidades_bncc_da_aula(row),
        "data_evento": f"{data_iso}T12:00:00" if data_iso else None,
        "status": _agenda_status_from_aula(str(row.get("status") or "planejado")),
        "kanban_state": row.get("kanban_state"),
        "turma": row.get("turma_nome"),
        "disciplina_id": row.get("disciplina_id"),
    }


def _push_daily_to_school(user: dict, row: dict | None) -> None:
    """Empurra LESSON_RECORD com habilidade/ementa. Falha de rede não desfaz a aula."""
    if not row or not row.get("id_evento_agenda"):
        return
    if not _tema_materializa_agenda(str(row.get("tema_aula") or "")):
        return
    st = str(row.get("status") or "").strip().lower()
    school_status = "aprovado" if st in ("realizado", "concluido", "concluído") else "pendente"
    try:
        from school_outbound import dispatch_lesson_record_sync

        dispatch_lesson_record_sync(
            id_clie=int(user["id_clie"]),
            evento=_evento_from_aula_simples(row),
            has_teacher_adaptations=False,
            school_status=school_status,
            professor_nome=(user.get("nome_clie") or "").strip() or None,
        )
    except Exception as exc:
        print(f"[daily] LESSON_RECORD_SYNC: {exc}", file=sys.stderr)


def _delete_agenda_evento(cur, row: dict) -> None:
    id_evento = row.get("id_evento_agenda")
    if not id_evento:
        return
    cur.execute(
        """
        DELETE FROM public.inove_agenda_eventos
         WHERE id_evento = %s AND id_clie = %s AND tipo = 'aula_dia'
        """,
        (int(id_evento), int(row["id_clie"])),
    )


def _parse_date(raw: Any) -> date | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _clip(value: Any, limit: int) -> str:
    return str(value or "")[:limit]


ORIGENS_AULA = frozenset({"manual", "wizard_ia", "importacao"})
TIPOS_REGISTRO_AULA = frozenset({"aula", "evento"})


def _parse_origem(raw: Any, *, default: str = "manual") -> str:
    value = str(raw if raw is not None else default).strip().lower()
    return value if value in ORIGENS_AULA else default


def _parse_tipo_registro(raw: Any, *, default: str = "aula") -> str:
    value = str(raw if raw is not None else default).strip().lower()
    return value if value in TIPOS_REGISTRO_AULA else default


def _resolve_disciplina_id(cur, id_clie: int, raw: Any) -> int | None:
    """Valida disciplina ativa do professor; None limpa o vínculo."""
    if raw in (None, "", 0, "0", "null"):
        return None
    try:
        disciplina_id = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("disciplina_id inválido") from exc
    cur.execute(
        """
        SELECT d.id
          FROM public.inove_disciplinas d
          JOIN public.inove_cursos c ON c.id = d.curso_id
          JOIN public.inove_periodos_letivos p ON p.id = c.periodo_letivo_id
          JOIN public.inove_instituicoes i ON i.id = p.instituicao_id
         WHERE d.id = %s
           AND i.id_clie = %s
           AND d.ativo = TRUE
           AND c.ativo = TRUE
           AND p.ativo = TRUE
           AND i.ativo = TRUE
        """,
        (disciplina_id, id_clie),
    )
    row = cur.fetchone()
    if not row:
        raise ValueError("Disciplina não encontrada ou sem permissão")
    return int(row["id"] if isinstance(row, dict) else row[0])


def _prepare_conn(conn) -> None:
    if _schema_ensure_allowed():
        ensure_aulas_simples_table(conn)


def _table_missing_response():
    return (
        jsonify(
            {
                "success": False,
                "error": (
                    "Tabela inove_aulas_simples ainda não disponível. "
                    "Aguarde a migration 007 após validação financeira "
                    "(ou defina INOVE_DAILY_SCHEMA_ENSURE=1 em não-prod)."
                ),
                "code": "schema_pending",
            }
        ),
        503,
    )


def _parse_pagination() -> tuple[int, int, int]:
    """Retorna (page, page_size, offset). page é 1-based."""
    try:
        page = int(request.args.get("page") or 1)
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(
            request.args.get("page_size")
            or request.args.get("limit")
            or DEFAULT_PAGE_SIZE
        )
    except (TypeError, ValueError):
        page_size = DEFAULT_PAGE_SIZE
    page = max(1, page)
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))
    offset = (page - 1) * page_size
    return page, page_size, offset


def _fetch_aula_row(cur, aula_id: int) -> dict | None:
    cur.execute(
        """
        SELECT *
          FROM public.inove_aulas_simples
         WHERE id = %s
        """,
        (int(aula_id),),
    )
    row = cur.fetchone()
    return dict(row) if row else None


def _authorize_owner(row: dict | None, id_clie: int):
    """
    404 se não existe; 401 se existe mas não é do usuário logado
    (contrato pedido na API do vetor Dia a Dia).
    """
    if not row:
        return (
            jsonify({"success": False, "error": "Aula não encontrada"}),
            404,
        )
    if int(row["id_clie"]) != int(id_clie):
        return (
            jsonify({"success": False, "error": "Não autorizado — aula de outro usuário"}),
            401,
        )
    return None


def _infer_nivel_turma(turma_nome: str | None) -> str:
    """Deriva nível legível a partir do nome da turma (ex.: «8º ano»). Fail-soft → ''."""
    t = str(turma_nome or "").strip().lower()
    if not t:
        return ""
    m = re.search(r"(\d{1,2})\s*[ºo°]\s*ano", t)
    if m:
        return f"{int(m.group(1))}º ano"
    m = re.search(r"(\d{1,2})\s*[ªa°]\s*s[eé]rie", t)
    if m:
        return f"{int(m.group(1))}ª série"
    m = re.search(r"\b(\d{1,2})\s+ano\b", t)
    if m:
        return f"{int(m.group(1))}º ano"
    return ""


def infer_curso_ano_bncc(turma_nome: str | None, curso_nome: str | None = None) -> str:
    """Port de frontend/src/lib/ementaTopicos.js — chave de cache alinhada ao Dia a Dia."""
    t = str(turma_nome or "").strip().lower()
    c = str(curso_nome or "").strip().lower()
    if (
        "6º" in t
        or "6°" in t
        or "6o ano" in t
        or "6º ano" in t
    ):
        return "6º ano"
    if re.search(r"\b6\b", t) and "ano" in t:
        return "6º ano"
    if (
        "1ª" in t
        or "1°" in t
        or "1a série" in t
        or "1ª série" in t
        or "serie" in t
    ):
        return "1ª série"
    if "fundamental" in c:
        return "6º ano"
    if "médio" in c or "medio" in c:
        return "1ª série"
    return ""


def _nivel_para_cache_apresentacao(row: dict, curso_nome: str = "") -> str:
    """Mesmo critério do FE: inferCursoAnoBncc; se vazio, nome do curso."""
    nivel = infer_curso_ano_bncc(row.get("turma_nome"), curso_nome)
    if nivel:
        return nivel
    return str(curso_nome or "").strip()


def _vazio_meta_disciplina() -> dict[str, Any]:
    return {
        "id": "",
        "nome": "",
        "curso_nome": "",
        "tipo_curriculo": "oficial",
        "publico": "",
        "programa": [],
    }


def _programa_da_linha(raw: Any) -> list[dict[str, str]]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for it in raw:
        if not isinstance(it, dict):
            continue
        topico = str(it.get("topico") or "").strip()
        if not topico:
            continue
        out.append({"topico": topico, "objetivo": str(it.get("objetivo") or "").strip()})
    return out


def _disciplina_meta_da_aula(cur, row: dict, id_clie: int) -> dict[str, Any]:
    """nome da disciplina + nome do curso + currículo (fail-soft)."""
    raw = row.get("disciplina_id")
    if raw in (None, "", 0, "0"):
        return _vazio_meta_disciplina()
    try:
        disciplina_id = int(raw)
    except (TypeError, ValueError):
        return _vazio_meta_disciplina()
    cur.execute(
        """
        SELECT d.id AS disciplina_id,
               d.nome AS disciplina_nome,
               c.nome AS curso_nome,
               d.tipo_curriculo,
               d.publico,
               d.programa
          FROM public.inove_disciplinas d
          JOIN public.inove_cursos c ON c.id = d.curso_id
          JOIN public.inove_periodos_letivos p ON p.id = c.periodo_letivo_id
          JOIN public.inove_instituicoes i ON i.id = p.instituicao_id
         WHERE d.id = %s
           AND i.id_clie = %s
        """,
        (disciplina_id, int(id_clie)),
    )
    hit = cur.fetchone()
    if not hit:
        return _vazio_meta_disciplina()
    if isinstance(hit, dict):
        tipo = str(hit.get("tipo_curriculo") or "oficial").strip().lower()
        if tipo not in ("oficial", "aberto"):
            tipo = "oficial"
        return {
            "id": hit.get("disciplina_id") or disciplina_id,
            "nome": str(hit.get("disciplina_nome") or "").strip(),
            "curso_nome": str(hit.get("curso_nome") or "").strip(),
            "tipo_curriculo": tipo,
            "publico": str(hit.get("publico") or "").strip(),
            "programa": _programa_da_linha(hit.get("programa")),
        }
    return {
        "id": hit[0] if len(hit) > 2 else disciplina_id,
        "nome": str(hit[1] or "").strip() if len(hit) > 2 else str(hit[0] or "").strip(),
        "curso_nome": str(hit[2] or "").strip() if len(hit) > 2 else (str(hit[1] or "").strip() if len(hit) > 1 else ""),
        "tipo_curriculo": "oficial",
        "publico": "",
        "programa": [],
    }


def _disciplina_nome_da_aula(cur, row: dict, id_clie: int) -> str:
    return _disciplina_meta_da_aula(cur, row, id_clie).get("nome") or ""


def _catalog_meta_por_codigo(
    codigos: list[str],
    *,
    disciplina_nome: str = "",
) -> dict[str, dict[str, str]]:
    """tema + texto_oficial do School (fail-soft). Chave = código upper."""
    from school_outbound import fetch_bncc_por_codigos, fetch_bncc_temas_aprovados, fetch_enem_habilidades

    out: dict[str, dict[str, str]] = {}

    def _ingest(items: list) -> None:
        for item in items or []:
            if not isinstance(item, dict):
                continue
            code = str(item.get("habilidade_codigo") or item.get("codigo") or "").strip().upper()
            if not code:
                continue
            tema = str(item.get("tema") or "").strip()
            texto = str(
                item.get("texto_oficial")
                or item.get("texto")
                or item.get("descricao")
                or ""
            ).strip()
            prev = out.get(code) or {}
            out[code] = {
                "tema": tema or prev.get("tema") or "",
                "texto_oficial": texto or prev.get("texto_oficial") or "",
            }

    bncc = [c for c in (codigos or []) if c and not is_enem_codigo(c)]
    enem = [c for c in (codigos or []) if is_enem_codigo(c)]
    try:
        if bncc:
            _ingest((fetch_bncc_por_codigos(bncc) or {}).get("items") or [])
            # Completa texto oficial via catálogo por disciplina (mesma fonte de /bncc-temas).
            if disciplina_nome:
                _ingest(
                    (fetch_bncc_temas_aprovados(disciplina_nome) or {}).get("items") or []
                )
        if enem:
            _ingest(
                (
                    fetch_enem_habilidades(disciplina_nome or "", codigos=enem) or {}
                ).get("items")
                or []
            )
            if disciplina_nome:
                _ingest((fetch_enem_habilidades(disciplina_nome) or {}).get("items") or [])
    except Exception as exc:
        print(f"[roteiro] catalog_meta fail-soft: {exc}", file=sys.stderr, flush=True)
    return out


def _obter_ou_gerar_conteudo_sugerido(
    *,
    id_clie: int,
    tema: str,
    nivel: str,
    codigo: str,
    disciplina: str,
    texto_oficial: str,
    fonte: str,
    gerar: bool = True,
    identidade: str | None = None,
) -> dict[str, Any]:
    """
    Miolo compartilhado de POST /conteudo-sugerido e /conteudo-apresentacao/gerar.
    Nunca chama Bedrock se já houver cache_key.
    """
    from services.roteiro_conteudo_service import (
        buscar_cache,
        cache_key,
        gerar_conteudo_ia,
        gravar_cache,
        identidade_tema,
        montar_texto,
    )

    tema_n = _clip(tema, TEMA_LIMIT).strip()
    nivel_n = _clip(nivel, 64).strip()
    codigo_n = _clip(codigo, 32).strip()
    disciplina_n = _clip(disciplina, 160).strip()
    texto_n = _clip(texto_oficial, TEXT_LIMIT).strip()
    fonte_n = str(fonte or "").strip().lower()
    programa = fonte_n == "programa"
    if not programa and fonte_n not in ("bncc", "enem"):
        fonte_n = "enem" if codigo_n.upper().startswith("ENEM-") else "bncc"

    if programa:
        if not tema_n or not nivel_n or not str(identidade or "").strip():
            return {
                "success": False,
                "cached": False,
                "ia_called": False,
                "conteudo": None,
                "texto_montado": "",
                "error": "params",
                "fonte": fonte_n,
            }
        ident = str(identidade).strip()
        codigo_n = ""
    elif not codigo_n or not tema_n or not nivel_n:
        return {
            "success": False,
            "cached": False,
            "ia_called": False,
            "conteudo": None,
            "texto_montado": "",
            "error": "params",
            "fonte": fonte_n,
        }
    else:
        ident = identidade_tema(fonte=fonte_n, habilidade_codigo=codigo_n, tema=tema_n)
    key = cache_key(fonte=fonte_n, identidade=ident, nivel_turma=nivel_n)
    hit = buscar_cache(key)
    if hit:
        print(
            f"[roteiro] cache_hit key={key} fonte={fonte_n} nivel={nivel_n}",
            file=sys.stderr,
            flush=True,
        )
        return {
            "success": True,
            "cached": True,
            "ia_called": False,
            "cache_key": key,
            "fonte": fonte_n,
            "conteudo": hit.get("conteudo_json") or {},
            "texto_montado": hit.get("texto_montado") or "",
        }

    if not gerar:
        return {
            "success": False,
            "cached": False,
            "ia_called": False,
            "cache_key": key,
            "fonte": fonte_n,
            "conteudo": None,
            "texto_montado": "",
            "error": "miss",
        }

    from db import consumir_credito_ia, get_creditos_ia

    saldo = get_creditos_ia(int(id_clie))
    if saldo <= 0:
        return {
            "success": False,
            "cached": False,
            "ia_called": False,
            "cache_key": key,
            "fonte": fonte_n,
            "conteudo": None,
            "texto_montado": "",
            "error": "sem_credito",
            "code": "INSUFFICIENT_CREDITS",
            "creditos_ia": 0,
        }

    try:
        conteudo = gerar_conteudo_ia(
            tema=tema_n,
            nivel_turma=nivel_n,
            disciplina=disciplina_n,
            habilidade_codigo=codigo_n,
            texto_oficial=texto_n,
            fonte=fonte_n,
        )
    except Exception as exc:
        print(f"[roteiro] bedrock_fail: {exc}", file=sys.stderr, flush=True)
        return {
            "success": False,
            "cached": False,
            "ia_called": True,
            "cache_key": key,
            "fonte": fonte_n,
            "conteudo": None,
            "texto_montado": "",
            "error": "falha",
        }

    texto = montar_texto(conteudo)
    gravar_cache(
        key=key,
        fonte=fonte_n,
        habilidade_codigo=None if programa else (codigo_n or None),
        tema=tema_n,
        disciplina_nome=disciplina_n,
        nivel_turma=nivel_n,
        conteudo=conteudo,
        texto=texto,
        created_by=int(id_clie),
    )
    novo = consumir_credito_ia(int(id_clie))
    if novo is None:
        novo = get_creditos_ia(int(id_clie))
    try:
        session["user"]["creditos_ia"] = novo
    except Exception:
        pass
    print(
        f"[roteiro] generated key={key} fonte={fonte_n} nivel={nivel_n}",
        file=sys.stderr,
        flush=True,
    )
    return {
        "success": True,
        "cached": False,
        "ia_called": True,
        "cache_key": key,
        "fonte": fonte_n,
        "conteudo": conteudo,
        "texto_montado": texto,
        "creditos_ia": novo,
    }


def _montar_conteudo_sequencial(blocos: list[dict[str, Any]]) -> str:
    """Mesmo formato do FE montarConteudoSequencial — [BNCC] CÓDIGO — tema + texto."""
    parts: list[str] = []
    for b in blocos or []:
        if not isinstance(b, dict):
            continue
        codigo = str(b.get("habilidade_codigo") or b.get("codigo") or "").strip()
        tema = str(b.get("tema") or "").strip()
        fonte = str(b.get("fonte") or "").strip().lower()
        if not fonte:
            fonte = "enem" if is_enem_codigo(codigo) else "bncc"
        if fonte == "programa":
            texto = str(b.get("texto") or b.get("texto_montado") or "").strip()
            if not texto and isinstance(b.get("conteudo"), dict):
                from services.roteiro_conteudo_service import montar_texto

                texto = montar_texto(b["conteudo"])
            chunk = f"[PROGRAMA] {tema}\n{texto}".strip()
            if chunk:
                parts.append(chunk)
            continue
        tag = "[ENEM]" if fonte == "enem" else "[BNCC]"
        head = f"{tag} {codigo}{f' — {tema}' if tema else ''}" if codigo else tag
        texto = str(b.get("texto") or b.get("texto_montado") or "").strip()
        if not texto and isinstance(b.get("conteudo"), dict):
            from services.roteiro_conteudo_service import montar_texto

            texto = montar_texto(b["conteudo"])
        chunk = f"{head}\n{texto}".strip()
        if chunk:
            parts.append(chunk)
    return "\n\n---\n\n".join(parts)


def _temas_programa_da_aula(
    cur,
    row: dict,
    meta: dict,
    *,
    disciplina_nome: str | None = None,
) -> tuple[list[dict[str, Any]], int, str, str]:
    """Temas do Curso Aberto, na ordem gravada na aula, casados com o programa."""
    from services.roteiro_conteudo_service import cache_key

    disc_id = meta.get("id") or row.get("disciplina_id") or ""
    disc = disciplina_nome if disciplina_nome is not None else (meta.get("nome") or "")
    publico = str(meta.get("publico") or "").strip()
    indice: dict[str, dict] = {}
    for item in meta.get("programa") or []:
        topico = str(item.get("topico") or "").strip()
        if topico:
            indice.setdefault(topico.lower(), item)
    temas: list[dict[str, Any]] = []
    cache_hits = 0
    pedacos = [p.strip() for p in str(row.get("ementa_topico") or "").split(" · ") if p.strip()]
    for pedaco in pedacos:
        item = indice.get(pedaco.lower())
        if not item:
            continue
        topico = str(item.get("topico") or "").strip()
        objetivo = str(item.get("objetivo") or "").strip()
        ident = f"programa:{disc_id}:{topico.lower()}"
        key = cache_key(fonte="programa", identidade=ident, nivel_turma=publico)
        conteudo = _cache_por_chave(cur, key)
        cached = conteudo is not None
        if cached:
            cache_hits += 1
        temas.append(
            {
                "fonte": "programa",
                "codigo": "",
                "tema": topico,
                "texto_oficial": objetivo,
                "cached": cached,
                "conteudo": conteudo,
            }
        )
    return temas, cache_hits, publico, disc


def _temas_apresentacao_da_aula(
    cur,
    row: dict,
    id_clie: int,
    *,
    nivel: str | None = None,
    disciplina_nome: str | None = None,
) -> tuple[list[dict[str, Any]], int, str, str]:
    """Lista de temas (bncc/enem/ementa) + cache_hits + nivel + disciplina_nome."""
    meta = _disciplina_meta_da_aula(cur, row, id_clie)
    if str(meta.get("tipo_curriculo") or "") == "aberto":
        return _temas_programa_da_aula(cur, row, meta, disciplina_nome=disciplina_nome)
    disc = disciplina_nome if disciplina_nome is not None else (meta.get("nome") or "")
    curso_nome = meta.get("curso_nome") or ""
    nivel_n = (
        nivel
        if nivel is not None
        else _nivel_para_cache_apresentacao(row, curso_nome)
    )
    if not nivel_n:
        # fallback legado (leitura) — preferência de nível na query do cache
        nivel_n = _infer_nivel_turma(row.get("turma_nome"))

    codes = habilidades_bncc_da_aula(row)
    catalog: dict[str, dict[str, str]] = {}
    try:
        catalog = _catalog_meta_por_codigo(codes, disciplina_nome=disc)
    except Exception as exc:
        print(f"[roteiro] catalog fail-soft: {exc}", file=sys.stderr, flush=True)
        catalog = {}

    temas: list[dict[str, Any]] = []
    cache_hits = 0
    for code in codes:
        fonte = "enem" if is_enem_codigo(code) else "bncc"
        meta_c = catalog.get(str(code).upper()) or {}
        tema_cat = str(meta_c.get("tema") or "").strip()
        texto_oficial = str(meta_c.get("texto_oficial") or "").strip()
        if not tema_cat:
            rotulo = montar_tema_rotulo(
                row.get("ementa_topico"),
                row.get("tema_aula"),
                catalog_tema=None,
                habilidade_codigo=code,
            )
            tema_cat = str(
                rotulo.get("tema_legivel") or rotulo.get("tema_rotulo") or code or ""
            ).strip()
        conteudo = _cache_conteudo_sugerido(
            cur,
            fonte=fonte,
            habilidade_codigo=code,
            nivel_turma=nivel_n,
        )
        cached = conteudo is not None
        if cached:
            cache_hits += 1
        temas.append(
            {
                "fonte": fonte,
                "codigo": str(code).upper(),
                "tema": tema_cat,
                "texto_oficial": texto_oficial,
                "cached": cached,
                "conteudo": conteudo,
            }
        )

    ementa = str(row.get("ementa_topico") or "").strip()
    if ementa:
        temas.append(
            {
                "fonte": "ementa",
                "codigo": "",
                "tema": ementa,
                "texto_oficial": ementa,
                "cached": False,
                "conteudo": None,
            }
        )
    return temas, cache_hits, nivel_n, disc


def _cache_por_chave(cur, key: str) -> dict | None:
    """conteudo_json do cache pela chave (Curso Aberto: habilidade_codigo é nulo)."""
    if not key:
        return None
    try:
        cur.execute(
            """
            SELECT conteudo_json
              FROM public.inove_roteiro_conteudo_cache
             WHERE cache_key = %s
             LIMIT 1
            """,
            (key,),
        )
        hit = cur.fetchone()
    except Exception as exc:
        print(f"[roteiro] cache_key lookup: {exc}", file=sys.stderr, flush=True)
        return None
    if not hit:
        return None
    raw = hit["conteudo_json"] if isinstance(hit, dict) else hit[0]
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return None
    return raw if isinstance(raw, dict) else None


def _cache_conteudo_sugerido(
    cur,
    *,
    fonte: str,
    habilidade_codigo: str,
    nivel_turma: str = "",
) -> dict | None:
    """Último conteudo_json do cache por fonte×código; preferência opcional pelo nível."""
    codigo = str(habilidade_codigo or "").strip().upper()
    fonte_n = str(fonte or "").strip().lower()
    nivel = str(nivel_turma or "").strip()
    if not fonte_n:
        return None
    try:
        if nivel:
            cur.execute(
                """
                SELECT conteudo_json
                  FROM public.inove_roteiro_conteudo_cache
                 WHERE fonte = %s
                   AND UPPER(COALESCE(habilidade_codigo, '')) = %s
                 ORDER BY (nivel_turma = %s) DESC, created_at DESC
                 LIMIT 1
                """,
                (fonte_n, codigo, nivel),
            )
        else:
            cur.execute(
                """
                SELECT conteudo_json
                  FROM public.inove_roteiro_conteudo_cache
                 WHERE fonte = %s
                   AND UPPER(COALESCE(habilidade_codigo, '')) = %s
                 ORDER BY created_at DESC
                 LIMIT 1
                """,
                (fonte_n, codigo),
            )
        hit = cur.fetchone()
    except Exception as exc:
        print(f"[roteiro] cache lookup: {exc}", file=sys.stderr, flush=True)
        return None
    if not hit:
        return None
    raw = hit["conteudo_json"] if isinstance(hit, dict) else hit[0]
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return None
    return raw if isinstance(raw, dict) else None


# --- dinâmicas (rota estática ANTES de /<id>) ------------------------------------


@daily_bp.get("/api/daily/bncc-temas")
def listar_bncc_temas():
    """Temas canônicos BNCC já aprovados no School — complementar à ementa livre."""
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401
    disciplina = str(request.args.get("disciplina") or "").strip()
    curso_ano = str(request.args.get("curso_ano") or "").strip()
    if disciplina.lower() in ("português", "portugues"):
        disciplina = "Língua Portuguesa"
    if not disciplina:
        return jsonify({"success": True, "items": [], "count": 0})
    from school_outbound import fetch_bncc_temas_aprovados

    data = fetch_bncc_temas_aprovados(disciplina, curso_ano)
    items = data.get("items") or []
    return jsonify({"success": True, "items": items, "count": len(items)})


@daily_bp.get("/api/daily/enem-habilidades")
def listar_enem_habilidades():
    """Habilidades ENEM da disciplina (interseção com o catálogo da escola)."""
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401
    disciplina = str(request.args.get("disciplina") or "").strip()
    if not disciplina:
        return jsonify({"success": True, "items": [], "count": 0})
    from school_outbound import fetch_enem_habilidades

    data = fetch_enem_habilidades(disciplina)
    items = data.get("items") or []
    return jsonify({"success": True, "items": items, "count": len(items)})


def _json_resultado_conteudo(result: dict):
    if result.get("success") and result.get("cached"):
        return jsonify(
            {
                "success": True,
                "cached": True,
                "ia_called": False,
                "cache_key": result.get("cache_key"),
                "fonte": result.get("fonte"),
                "conteudo": result.get("conteudo") or {},
                "texto_montado": result.get("texto_montado") or "",
            }
        )
    if result.get("error") == "sem_credito":
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Sem créditos de IA para gerar o conteúdo sugerido",
                    "code": "INSUFFICIENT_CREDITS",
                    "creditos_ia": 0,
                    "ia_called": False,
                    "cached": False,
                }
            ),
            402,
        )
    if result.get("error") == "falha":
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Não foi possível gerar o conteúdo agora. Tente de novo.",
                    "ia_called": True,
                    "cached": False,
                }
            ),
            502,
        )
    if not result.get("success"):
        return (
            jsonify(
                {
                    "success": False,
                    "error": result.get("error") or "Não foi possível gerar o conteúdo.",
                    "ia_called": False,
                }
            ),
            400,
        )
    return jsonify(
        {
            "success": True,
            "cached": False,
            "ia_called": True,
            "cache_key": result.get("cache_key"),
            "fonte": result.get("fonte"),
            "conteudo": result.get("conteudo"),
            "texto_montado": result.get("texto_montado") or "",
            "creditos_ia": result.get("creditos_ia"),
        }
    )


def _conteudo_sugerido_programa(user: dict, data: dict):
    """Fonte da verdade: programa e público gravados na disciplina."""
    try:
        disciplina_id = int(data.get("disciplina_id"))
    except (TypeError, ValueError):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Informe a disciplina do Curso Aberto.",
                    "ia_called": False,
                }
            ),
            400,
        )
    tema_busca = _clip(data.get("tema"), 160).strip()
    if not tema_busca:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Informe o tópico do programa.",
                    "ia_called": False,
                }
            ),
            400,
        )
    from routes.cursos_disciplinas_routes import _get_disciplina_owned

    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            row = _get_disciplina_owned(cur, disciplina_id, int(user["id_clie"]))
    if not row:
        return (
            jsonify(
                {"success": False, "error": "Disciplina não encontrada.", "ia_called": False}
            ),
            404,
        )
    if str(row.get("tipo_curriculo") or "oficial").strip().lower() != "aberto":
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Esta disciplina não é um Curso Aberto.",
                    "ia_called": False,
                }
            ),
            400,
        )
    item = next(
        (
            it
            for it in _programa_da_linha(row.get("programa"))
            if it["topico"].lower() == tema_busca.lower()
        ),
        None,
    )
    if not item:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Esse tópico não está no programa do curso.",
                    "ia_called": False,
                }
            ),
            400,
        )
    topico = item["topico"]
    publico = str(row.get("publico") or "").strip()
    result = _obter_ou_gerar_conteudo_sugerido(
        id_clie=int(user["id_clie"]),
        tema=topico,
        nivel=publico,
        codigo="",
        disciplina=str(row.get("nome") or "").strip(),
        texto_oficial=item["objetivo"],
        fonte="programa",
        gerar=True,
        identidade=f"programa:{int(row['id'])}:{topico.lower()}",
    )
    return _json_resultado_conteudo(result)


@daily_bp.post("/api/daily/conteudo-sugerido")
def conteudo_sugerido():
    """Gera (1×) ou devolve o cache do conteúdo da disciplina. Única etapa com IA."""
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado", "ia_called": False}), 401
    data = request.get_json(silent=True) or {}
    tema = _clip(data.get("tema"), TEMA_LIMIT).strip()
    nivel = _clip(data.get("nivel_turma") or data.get("curso_ano"), 64).strip()
    codigo = _clip(data.get("habilidade_codigo"), 32).strip()
    disciplina = _clip(data.get("disciplina") or data.get("disciplina_nome"), 160).strip()
    texto_oficial = _clip(data.get("texto_oficial"), TEXT_LIMIT).strip()
    fonte_in = str(data.get("fonte") or "").strip().lower()
    if fonte_in == "programa":
        return _conteudo_sugerido_programa(user, data)
    if fonte_in not in ("bncc", "enem"):
        fonte_in = "enem" if codigo.upper().startswith("ENEM-") else "bncc"
    if not codigo:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Selecione um tema BNCC ou uma habilidade ENEM para gerar o conteúdo sugerido.",
                    "ia_called": False,
                }
            ),
            400,
        )
    if not tema or not nivel:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "tema e nivel_turma são obrigatórios",
                    "ia_called": False,
                }
            ),
            400,
        )

    result = _obter_ou_gerar_conteudo_sugerido(
        id_clie=int(user["id_clie"]),
        tema=tema,
        nivel=nivel,
        codigo=codigo,
        disciplina=disciplina,
        texto_oficial=texto_oficial,
        fonte=fonte_in,
        gerar=True,
    )
    if result.get("success") and result.get("cached"):
        return jsonify(
            {
                "success": True,
                "cached": True,
                "ia_called": False,
                "cache_key": result.get("cache_key"),
                "fonte": result.get("fonte"),
                "conteudo": result.get("conteudo") or {},
                "texto_montado": result.get("texto_montado") or "",
            }
        )
    if result.get("error") == "sem_credito":
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Sem créditos de IA para gerar o conteúdo sugerido",
                    "code": "INSUFFICIENT_CREDITS",
                    "creditos_ia": 0,
                    "ia_called": False,
                    "cached": False,
                }
            ),
            402,
        )
    if result.get("error") == "falha":
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Não foi possível gerar o conteúdo agora. Tente de novo.",
                    "ia_called": True,
                    "cached": False,
                }
            ),
            502,
        )
    if not result.get("success"):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "tema e nivel_turma são obrigatórios",
                    "ia_called": False,
                }
            ),
            400,
        )
    return jsonify(
        {
            "success": True,
            "cached": False,
            "ia_called": True,
            "cache_key": result.get("cache_key"),
            "fonte": result.get("fonte"),
            "conteudo": result.get("conteudo"),
            "texto_montado": result.get("texto_montado") or "",
            "creditos_ia": result.get("creditos_ia"),
        }
    )


@daily_bp.get("/api/daily/metodologia")
def obter_metodologia():
    """Retrieval canônico (39) + card AEE se a turma tiver condição ativa. Zero IA."""
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado", "ia_called": False}), 401
    mid = str(request.args.get("id") or request.args.get("metodologia_id") or "").strip()
    turma = str(request.args.get("turma_nome") or "").strip()
    if not mid:
        return jsonify({"success": False, "error": "id obrigatório", "ia_called": False}), 400
    item = get_dinamica_by_id(mid)
    if not item:
        return jsonify({"success": False, "error": "Metodologia não encontrada", "ia_called": False}), 404
    from school_outbound import fetch_aee_card_modificado
    from services.roteiro_conteudo_service import montar_passos_com_conteudo

    fonte = "catalogo_39"
    try:
        from services.methodology_override_service import (
            apply_override_to_dinamica,
            get_override_for_professor,
        )

        ov = get_override_for_professor(user.get("id_clie"), item.get("id") or mid)
        item = apply_override_to_dinamica(item, ov)
        if (item or {}).get("escola_override", {}).get("ativa"):
            fonte = "versao_escola"
    except Exception as exc:
        print(f"[daily] override retrieval: {exc}", flush=True)

    aee = fetch_aee_card_modificado(metodologia_codigo=item.get("id") or mid, turma_nome=turma)
    aee_item = aee.get("item")
    if aee_item:
        fonte = f"{fonte}+card_modificado"
    print(
        f"[roteiro] metodologia_retrieval id={item.get('id')} fonte={fonte} "
        f"aee={bool(aee_item)} ia_called=false",
        file=sys.stderr,
        flush=True,
    )
    passos = list(item.get("passos") or [])
    conteudo = request.args.get("anexar_conteudo")
    # Conteúdo já gerado é montado no cliente; aqui só devolvemos retrieval.
    return jsonify(
        {
            "success": True,
            "ia_called": False,
            "fonte": fonte,
            "dinamica": item,
            "aee": aee_item,
            "passos_montados": montar_passos_com_conteudo(passos, None),
        }
    )


@daily_bp.get("/api/daily/dinamicas")
def listar_dinamicas_catalogo():
    """Dropdown das 39 — retrieval, sem IA e sem ranqueamento."""
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado", "ia_called": False}), 401
    items = listar_dinamicas_rapidas()
    try:
        from services.methodology_override_service import filter_dinamicas_by_vector

        items = filter_dinamicas_by_vector(items, user.get("id_clie"), "dia_a_dia")
    except Exception as exc:
        print(f"[daily] override filter: {exc}", flush=True)
    return jsonify(
        {
            "success": True,
            "ia_called": False,
            "cache_version": CACHE_VERSION,
            "fonte": "catalogo_39",
            "dinamicas": items,
            "total": len(items),
        }
    )


@daily_bp.get("/api/daily/sugerir-dinamicas")
def sugerir_dinamicas():
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401

    termo = str(request.args.get("q") or request.args.get("termo") or "").strip()
    tema = str(request.args.get("tema") or "").strip()
    objetivo = str(request.args.get("objetivo") or "").strip()
    conteudo = str(request.args.get("conteudo") or "").strip()
    try:
        limite = int(request.args.get("limit") or "12")
    except (TypeError, ValueError):
        limite = 12
    limite = max(3, min(limite, 39))

    # Com contexto da aula: ranqueia as 39 + motivo. Sem contexto + filtro: lista filtrada.
    if tema or objetivo or conteudo:
        items = sugerir_dinamicas_para_contexto(
            tema=tema,
            objetivo=objetivo,
            conteudo=conteudo,
            termo=termo,
            limite=limite,
        )
        fonte = "catalogo_39_contextual"
    else:
        items = buscar_dinamicas_rapidas(termo)
        fonte = "cache_local_versionado"

    # Vetor Dia a Dia: escola pode desabilitar metodologias (fail-soft)
    try:
        from services.methodology_override_service import filter_dinamicas_by_vector

        items = filter_dinamicas_by_vector(
            items, user.get("id_clie"), "dia_a_dia"
        )
    except Exception as exc:
        print(f"[daily] override filter: {exc}", flush=True)

    return jsonify(
        {
            "success": True,
            "cache_version": CACHE_VERSION,
            "fonte": fonte,
            "termo": termo,
            "tema": tema,
            "dinamicas": items,
            "total": len(items),
            "ia_called": False,
        }
    )


# --- CRUD -----------------------------------------------------------------------


@daily_bp.post("/api/daily/planejar")
def planejar_aula():
    """Cria AulaSimples em status draft. Retorna id + payload."""
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401

    data = request.get_json(silent=True) or {}
    data_planejada = _parse_date(data.get("data_planejada"))
    tema = _clip(data.get("tema_aula"), TEMA_LIMIT).strip()
    if not data_planejada:
        return (
            jsonify({"success": False, "error": "data_planejada inválida (YYYY-MM-DD)"}),
            400,
        )
    if not tema or not _tema_materializa_agenda(tema):
        return jsonify({"success": False, "error": "tema_aula é obrigatório"}), 400

    turma = _clip(data.get("turma_nome"), TURMA_LIMIT).strip() or None
    objetivo = _clip(data.get("objetivo_aprendizagem"), TEXT_LIMIT)
    acolhida = _clip(data.get("acolhida"), TEXT_LIMIT)
    conteudo = _clip(data.get("conteudo_essencial"), TEXT_LIMIT)
    fechamento = _clip(
        data.get("fechamento_checkout") or data.get("fechamento_checkuout"),
        TEXT_LIMIT,
    )
    dinamica_id = _clip(data.get("dinamica_ativa_id"), 160).strip() or None
    fonte = str(data.get("dinamica_ativa_fonte") or "mativas").strip().lower()
    if fonte not in FONTES:
        fonte = "mativas"
    if dinamica_id:
        cached = get_dinamica_by_id(dinamica_id)
        if cached:
            dinamica_id = str(cached["id"])
            if "dinamica_ativa_fonte" not in data:
                fonte = "inove_local"
    kanban = _normalize_kanban_state(data.get("kanban_state"))
    origem = _parse_origem(data.get("origem"), default="manual")
    tipo_registro = _parse_tipo_registro(data.get("tipo_registro"), default="aula")

    id_clie = int(user["id_clie"])
    # Auditoria: versão da diretriz escolar aplicada nesta aula (fail-soft)
    try:
        if dinamica_id:
            from services.methodology_override_service import get_override_for_professor

            ov = get_override_for_professor(id_clie, dinamica_id)
            if ov and ov.get("versao"):
                base = dict(kanban) if isinstance(kanban, dict) else {}
                base["metodologia_override_versao_aplicada"] = int(ov["versao"])
                base["escola_override"] = {
                    "metodologia_key": ov.get("metodologia_key"),
                    "versao": int(ov["versao"]),
                    "mensagem": (ov.get("diretriz_customizada") or "")[:220] or None,
                }
                kanban = base
    except Exception as exc:
        print(f"[daily] override audit: {exc}", flush=True)

    kanban_json = json.dumps(kanban, ensure_ascii=False) if kanban is not None else None
    try:
        from db import aulas_simples_quota

        quota = aulas_simples_quota(id_clie)
        if quota.get("bloqueado"):
            return (
                jsonify(
                    {
                        "success": False,
                        "error": (
                            "No plano gratuito você pode navegar pelo Dia a Dia, "
                            "mas o registro de aulas exige o plano Profissional, Mentor "
                            "ou um pacote avulso."
                        ),
                        "code": "AULAS_MES_LIMIT",
                        "aulas_mes": quota,
                    }
                ),
                402,
            )
    except Exception as exc:
        print(f"[daily] aviso quota aulas: {exc}", file=sys.stderr)

    try:
        with get_conn() as conn:
            _prepare_conn(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                try:
                    disciplina_id = (
                        _resolve_disciplina_id(cur, id_clie, data.get("disciplina_id"))
                        if "disciplina_id" in data
                        else None
                    )
                except ValueError as exc:
                    return jsonify({"success": False, "error": str(exc)}), 400
                ementa_topico = _clip(data.get("ementa_topico"), TEMA_LIMIT).strip() or None
                habilidades_bncc = normalize_habilidades_bncc(
                    data.get("habilidades_bncc") or data.get("habilidade_codigos")
                )
                if not habilidades_bncc:
                    habilidades_bncc = extract_bncc_codigos(tema, ementa_topico)
                habilidades_json = json.dumps(habilidades_bncc, ensure_ascii=False)
                try:
                    _assert_slot_daily(
                        cur,
                        id_clie=id_clie,
                        data_planejada=data_planejada,
                        turma=turma,
                        titulo=tema,
                    )
                except ConflitoHorarioError as exc:
                    return jsonify(conflito_http(exc)), 409
                cur.execute(
                    """
                    INSERT INTO public.inove_aulas_simples (
                        id_clie, data_planejada, turma_nome, tema_aula, ementa_topico,
                        habilidades_bncc,
                        objetivo_aprendizagem, acolhida, conteudo_essencial,
                        dinamica_ativa_id, dinamica_ativa_fonte,
                        fechamento_checkout, status, kanban_state,
                        disciplina_id, tipo_registro, origem
                    ) VALUES (
                        %s, %s, %s, %s, %s,
                        %s::jsonb,
                        %s, %s, %s,
                        %s, %s,
                        %s, 'draft', %s::jsonb,
                        %s, %s, %s
                    )
                    RETURNING *
                    """,
                    (
                        id_clie,
                        data_planejada,
                        turma,
                        tema,
                        ementa_topico,
                        habilidades_json,
                        objetivo,
                        acolhida,
                        conteudo,
                        dinamica_id,
                        fonte,
                        fechamento,
                        kanban_json,
                        disciplina_id,
                        tipo_registro,
                        origem,
                    ),
                )
                row = dict(cur.fetchone())
                # Espelha na agenda executiva (Mesa)
                evento_id = _sync_agenda_evento(cur, row)
                if evento_id:
                    row["id_evento_agenda"] = evento_id
    except pg_errors.UndefinedTable:
        return _table_missing_response()
    except ConflitoHorarioError as exc:
        return jsonify(conflito_http(exc)), 409
    except Exception as exc:
        print(f"[daily] planejar: {exc}", file=sys.stderr)
        return jsonify({"success": False, "error": "Falha ao criar aula"}), 500

    _push_daily_to_school(user, row)
    return (
        jsonify(
            {
                "success": True,
                "id": row["id"],
                "aula": _serialize(row),
            }
        ),
        201,
    )


@daily_bp.get("/api/daily/")
@daily_bp.get("/api/daily")
def listar_aulas():
    """Lista aulas do usuário logado — data desc, com paginação."""
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401

    page, page_size, offset = _parse_pagination()
    id_clie = int(user["id_clie"])

    filters = ["a.id_clie = %s"]
    params: list[Any] = [id_clie]
    join_sql = ""

    disc_raw = request.args.get("disciplina_id")
    if disc_raw not in (None, ""):
        try:
            filters.append("a.disciplina_id = %s")
            params.append(int(disc_raw))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "disciplina_id inválido"}), 400

    curso_raw = request.args.get("curso_id")
    periodo_raw = request.args.get("periodo_letivo_id")
    if curso_raw not in (None, "") or periodo_raw not in (None, ""):
        join_sql = """
            LEFT JOIN public.inove_disciplinas d ON d.id = a.disciplina_id
            LEFT JOIN public.inove_cursos c ON c.id = d.curso_id
        """
        if curso_raw not in (None, ""):
            try:
                filters.append("c.id = %s")
                params.append(int(curso_raw))
            except (TypeError, ValueError):
                return jsonify({"success": False, "error": "curso_id inválido"}), 400
        if periodo_raw not in (None, ""):
            try:
                filters.append("c.periodo_letivo_id = %s")
                params.append(int(periodo_raw))
            except (TypeError, ValueError):
                return jsonify({"success": False, "error": "periodo_letivo_id inválido"}), 400

    origem_f = request.args.get("origem")
    if origem_f not in (None, ""):
        origem_f = str(origem_f).strip().lower()
        if origem_f not in ORIGENS_AULA:
            return jsonify({"success": False, "error": "origem inválida"}), 400
        filters.append("a.origem = %s")
        params.append(origem_f)

    where_sql = " AND ".join(filters)

    try:
        with get_conn() as conn:
            _prepare_conn(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    f"""
                    SELECT COUNT(*)::int AS total
                      FROM public.inove_aulas_simples a
                      {join_sql}
                     WHERE {where_sql}
                    """,
                    params,
                )
                total = int(cur.fetchone()["total"])
                list_params = list(params) + [page_size, offset]
                cur.execute(
                    f"""
                    SELECT a.*
                      FROM public.inove_aulas_simples a
                      {join_sql}
                     WHERE {where_sql}
                     ORDER BY a.data_planejada DESC, a.id DESC
                     LIMIT %s OFFSET %s
                    """,
                    list_params,
                )
                rows = [dict(r) for r in cur.fetchall()]
    except pg_errors.UndefinedTable:
        return _table_missing_response()
    except Exception as exc:
        print(f"[daily] list: {exc}", file=sys.stderr)
        return jsonify({"success": False, "error": "Falha ao listar aulas"}), 500

    all_codes: list[str] = []
    for r in rows:
        all_codes.extend(habilidades_bncc_da_aula(r))
    catalog = _catalog_tema_por_codigo(all_codes) if all_codes else {}
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    return jsonify(
        {
            "success": True,
            "aulas": [_serialize(r, catalog) for r in rows],
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1,
            },
        }
    )


@daily_bp.get("/api/daily/<int:aula_id>")
def detalhe_aula(aula_id: int):
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401

    id_clie = int(user["id_clie"])
    try:
        with get_conn() as conn:
            _prepare_conn(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                row = _fetch_aula_row(cur, aula_id)
    except pg_errors.UndefinedTable:
        return _table_missing_response()
    except Exception as exc:
        print(f"[daily] get: {exc}", file=sys.stderr)
        return jsonify({"success": False, "error": "Falha ao buscar aula"}), 500

    denied = _authorize_owner(row, id_clie)
    if denied:
        return denied
    return jsonify({"success": True, "aula": _serialize(row)})


@daily_bp.get("/api/daily/<int:aula_id>/conteudo-apresentacao")
def conteudo_apresentacao(aula_id: int):
    """
    Conteúdo dos slides do Dia a Dia a partir do vínculo curricular.
    Só leitura de cache + catálogo School — nunca chama Bedrock.
    """
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado", "ia_called": False}), 401

    id_clie = int(user["id_clie"])
    try:
        with get_conn() as conn:
            _prepare_conn(conn)
            try:
                from services.roteiro_conteudo_service import ensure_cache_table

                ensure_cache_table(conn)
            except Exception as exc:
                print(f"[roteiro] ensure_cache_table: {exc}", file=sys.stderr, flush=True)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                row = _fetch_aula_row(cur, aula_id)
                denied = _authorize_owner(row, id_clie)
                if denied:
                    return denied

                temas, cache_hits, _nivel, _disc = _temas_apresentacao_da_aula(
                    cur, row, id_clie
                )
                print(
                    f"[roteiro] apresentacao_conteudo aula={aula_id} temas={len(temas)} "
                    f"cache_hits={cache_hits} ia_called=false",
                    file=sys.stderr,
                    flush=True,
                )
                return jsonify(
                    {
                        "success": True,
                        "ia_called": False,
                        "temas": temas,
                    }
                )
    except pg_errors.UndefinedTable:
        return _table_missing_response()
    except Exception as exc:
        print(f"[daily] conteudo-apresentacao: {exc}", file=sys.stderr, flush=True)
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Falha ao montar conteúdo da apresentação",
                    "ia_called": False,
                }
            ),
            500,
        )


@daily_bp.post("/api/daily/<int:aula_id>/conteudo-apresentacao/gerar")
def conteudo_apresentacao_gerar(aula_id: int):
    """
    Gera (1× por código×nível) o conteúdo sugerido que falta na apresentação.
    Grava no cache compartilhado; se conteudo_essencial estiver vazio, preenche a aula.
    Ementa não gera. Sem crédito / falha Bedrock: marca erro e segue.
    """
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado", "ia_called": False}), 401

    id_clie = int(user["id_clie"])
    from db import get_creditos_ia

    try:
        with get_conn() as conn:
            _prepare_conn(conn)
            try:
                from services.roteiro_conteudo_service import ensure_cache_table

                ensure_cache_table(conn)
            except Exception as exc:
                print(f"[roteiro] ensure_cache_table: {exc}", file=sys.stderr, flush=True)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                row = _fetch_aula_row(cur, aula_id)
                denied = _authorize_owner(row, id_clie)
                if denied:
                    return denied

                meta = _disciplina_meta_da_aula(cur, row, id_clie)
                disc = meta.get("nome") or ""
                curso_nome = meta.get("curso_nome") or ""
                nivel = _nivel_para_cache_apresentacao(row, curso_nome)
                if not nivel:
                    nivel = _infer_nivel_turma(row.get("turma_nome")) or "turma"

                temas, cache_hits0, nivel, disc = _temas_apresentacao_da_aula(
                    cur,
                    row,
                    id_clie,
                    nivel=nivel,
                    disciplina_nome=disc,
                )

                gerados = 0
                cache_hits = cache_hits0
                sem_credito = 0
                falhas = 0
                ia_called_any = False

                for tema in temas:
                    fonte = str(tema.get("fonte") or "").lower()
                    if fonte not in ("bncc", "enem", "programa"):
                        continue
                    if tema.get("conteudo"):
                        continue
                    codigo = str(tema.get("codigo") or "").strip()
                    if fonte != "programa" and not codigo:
                        continue
                    tema_txt = str(tema.get("tema") or codigo)
                    ident = None
                    nivel_tema = nivel
                    if fonte == "programa":
                        ident = f"programa:{meta.get('id') or row.get('disciplina_id')}:{tema_txt.strip().lower()}"
                        nivel_tema = str(meta.get("publico") or nivel)

                    result = _obter_ou_gerar_conteudo_sugerido(
                        id_clie=id_clie,
                        tema=tema_txt,
                        nivel=nivel_tema,
                        codigo=codigo,
                        disciplina=disc,
                        texto_oficial=str(tema.get("texto_oficial") or ""),
                        fonte=fonte,
                        gerar=True,
                        identidade=ident,
                    )
                    if result.get("success") and result.get("conteudo"):
                        tema["conteudo"] = result["conteudo"]
                        tema["cached"] = bool(result.get("cached"))
                        tema["texto_montado"] = result.get("texto_montado") or ""
                        if result.get("ia_called"):
                            gerados += 1
                            ia_called_any = True
                        else:
                            cache_hits += 1
                        tema.pop("erro", None)
                    elif result.get("error") == "sem_credito":
                        tema["erro"] = "sem_credito"
                        tema["cached"] = False
                        tema["conteudo"] = None
                        sem_credito += 1
                    else:
                        tema["erro"] = "falha"
                        tema["cached"] = False
                        tema["conteudo"] = None
                        falhas += 1
                        if result.get("ia_called"):
                            ia_called_any = True

                # (b) Se a aula não tem conteúdo salvo, grava o texto montado (não sobrescreve).
                essencial = str(row.get("conteudo_essencial") or "").strip()
                if not essencial:
                    blocos = []
                    for t in temas:
                        fonte_b = t.get("fonte")
                        if fonte_b == "programa":
                            if not t.get("conteudo"):
                                continue
                        elif fonte_b not in ("bncc", "enem") or not t.get("conteudo"):
                            continue
                        blocos.append(
                            {
                                "fonte": t.get("fonte"),
                                "habilidade_codigo": t.get("codigo"),
                                "tema": t.get("tema"),
                                "conteudo": t.get("conteudo"),
                                "texto_montado": t.get("texto_montado") or "",
                            }
                        )
                    texto_aula = _montar_conteudo_sequencial(blocos)
                    if texto_aula:
                        cur.execute(
                            """
                            UPDATE public.inove_aulas_simples
                               SET conteudo_essencial = %s,
                                   updated_at = CURRENT_TIMESTAMP
                             WHERE id = %s
                               AND id_clie = %s
                               AND (conteudo_essencial IS NULL OR TRIM(conteudo_essencial) = '')
                            """,
                            (_clip(texto_aula, TEXT_LIMIT), int(aula_id), int(id_clie)),
                        )
                        conn.commit()

                print(
                    f"[roteiro] apresentacao_gerar aula={aula_id} gerados={gerados} "
                    f"cache_hits={cache_hits} sem_credito={sem_credito} falhas={falhas}",
                    file=sys.stderr,
                    flush=True,
                )
                return jsonify(
                    {
                        "success": True,
                        "ia_called": ia_called_any,
                        "temas": temas,
                        "creditos_ia": get_creditos_ia(id_clie),
                    }
                )
    except pg_errors.UndefinedTable:
        return _table_missing_response()
    except Exception as exc:
        print(f"[daily] conteudo-apresentacao/gerar: {exc}", file=sys.stderr, flush=True)
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Falha ao gerar conteúdo da apresentação",
                    "ia_called": False,
                }
            ),
            500,
        )


@daily_bp.put("/api/daily/<int:aula_id>")
def atualizar_aula(aula_id: int):
    """
    Atualiza campos de texto / dinâmica / fechamento.
    Permite status draft | planejado | em_execucao | realizado
    (aliases: in_progress → em_execucao, completed → realizado).
    """
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401

    data = request.get_json(silent=True)
    if data is None or not isinstance(data, dict):
        return jsonify({"success": False, "error": "JSON inválido no body"}), 400

    id_clie = int(user["id_clie"])

    try:
        with get_conn() as conn:
            _prepare_conn(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                existing = _fetch_aula_row(cur, aula_id)
                denied = _authorize_owner(existing, id_clie)
                if denied:
                    return denied

                fields: list[str] = []
                params: list[Any] = []

                if "data_planejada" in data:
                    parsed = _parse_date(data.get("data_planejada"))
                    if not parsed:
                        return (
                            jsonify({"success": False, "error": "data_planejada inválida"}),
                            400,
                        )
                    fields.append("data_planejada = %s")
                    params.append(parsed)

                if "turma_nome" in data:
                    turma = _clip(data.get("turma_nome"), TURMA_LIMIT).strip() or None
                    fields.append("turma_nome = %s")
                    params.append(turma)

                if "tema_aula" in data:
                    tema = _clip(data.get("tema_aula"), TEMA_LIMIT).strip()
                    if not tema or not _tema_materializa_agenda(tema):
                        return (
                            jsonify(
                                {"success": False, "error": "tema_aula não pode ser vazio"}
                            ),
                            400,
                        )
                    fields.append("tema_aula = %s")
                    params.append(tema)

                if "ementa_topico" in data:
                    fields.append("ementa_topico = %s")
                    params.append(
                        _clip(data.get("ementa_topico"), TEMA_LIMIT).strip() or None
                    )

                if "habilidades_bncc" in data or "habilidade_codigos" in data:
                    codes = normalize_habilidades_bncc(
                        data.get("habilidades_bncc")
                        if "habilidades_bncc" in data
                        else data.get("habilidade_codigos")
                    )
                    fields.append("habilidades_bncc = %s::jsonb")
                    params.append(json.dumps(codes, ensure_ascii=False))

                for key, col, limit in (
                    ("objetivo_aprendizagem", "objetivo_aprendizagem", TEXT_LIMIT),
                    ("acolhida", "acolhida", TEXT_LIMIT),
                    ("conteudo_essencial", "conteudo_essencial", TEXT_LIMIT),
                    ("fechamento_checkout", "fechamento_checkout", TEXT_LIMIT),
                    ("fechamento_checkuout", "fechamento_checkout", TEXT_LIMIT),
                ):
                    if key in data:
                        if col == "fechamento_checkout" and any(
                            f.startswith("fechamento_checkout") for f in fields
                        ):
                            continue
                        fields.append(f"{col} = %s")
                        params.append(_clip(data.get(key), limit))

                if "dinamica_ativa_id" in data:
                    din = _clip(data.get("dinamica_ativa_id"), 160).strip() or None
                    if din:
                        cached = get_dinamica_by_id(din)
                        if cached:
                            din = str(cached["id"])
                            if "dinamica_ativa_fonte" not in data:
                                fields.append("dinamica_ativa_fonte = %s")
                                params.append("inove_local")
                    fields.append("dinamica_ativa_id = %s")
                    params.append(din)

                if "dinamica_ativa_fonte" in data:
                    fonte = str(data.get("dinamica_ativa_fonte") or "").strip().lower()
                    if fonte not in FONTES:
                        return (
                            jsonify(
                                {
                                    "success": False,
                                    "error": "dinamica_ativa_fonte inválida",
                                }
                            ),
                            400,
                        )
                    fields.append("dinamica_ativa_fonte = %s")
                    params.append(fonte)

                if "status" in data:
                    status = normalize_status(data.get("status"))
                    if not status:
                        return (
                            jsonify(
                                {
                                    "success": False,
                                    "error": (
                                        "status inválido — use draft, planejado, "
                                        "em_execucao (in_progress) ou realizado (completed)"
                                    ),
                                }
                            ),
                            400,
                        )
                    fields.append("status = %s")
                    params.append(status)

                if "kanban_state" in data:
                    kanban = _normalize_kanban_state(data.get("kanban_state"))
                    fields.append("kanban_state = %s::jsonb")
                    params.append(
                        json.dumps(kanban, ensure_ascii=False) if kanban is not None else None
                    )

                if "disciplina_id" in data:
                    try:
                        disc_id = _resolve_disciplina_id(
                            cur, id_clie, data.get("disciplina_id")
                        )
                    except ValueError as exc:
                        return jsonify({"success": False, "error": str(exc)}), 400
                    fields.append("disciplina_id = %s")
                    params.append(disc_id)

                if "tipo_registro" in data:
                    tipo_reg = _parse_tipo_registro(data.get("tipo_registro"))
                    fields.append("tipo_registro = %s")
                    params.append(tipo_reg)

                if "origem" in data:
                    origem_val = _parse_origem(data.get("origem"))
                    fields.append("origem = %s")
                    params.append(origem_val)

                if not fields:
                    return (
                        jsonify({"success": False, "error": "Nenhum campo para atualizar"}),
                        400,
                    )

                data_check = existing.get("data_planejada")
                if "data_planejada" in data:
                    data_check = _parse_date(data.get("data_planejada")) or existing.get(
                        "data_planejada"
                    )
                turma_check = existing.get("turma_nome")
                if "turma_nome" in data:
                    turma_check = _clip(data.get("turma_nome"), TURMA_LIMIT).strip() or None
                try:
                    _assert_slot_daily(
                        cur,
                        id_clie=id_clie,
                        data_planejada=data_check,
                        turma=turma_check,
                        exclude_id=existing.get("id_evento_agenda"),
                        titulo=_clip(data.get("tema_aula"), TEMA_LIMIT).strip()
                        if "tema_aula" in data
                        else existing.get("tema_aula"),
                    )
                except ConflitoHorarioError as exc:
                    return jsonify(conflito_http(exc)), 409

                fields.append("updated_at = CURRENT_TIMESTAMP")
                params.extend([int(aula_id), id_clie])
                cur.execute(
                    f"""
                    UPDATE public.inove_aulas_simples
                       SET {", ".join(fields)}
                     WHERE id = %s AND id_clie = %s
                 RETURNING *
                    """,
                    params,
                )
                row = cur.fetchone()
                if row:
                    row = dict(row)
                    evento_id = _sync_agenda_evento(cur, row)
                    if evento_id:
                        row["id_evento_agenda"] = evento_id
    except pg_errors.UndefinedTable:
        return _table_missing_response()
    except ConflitoHorarioError as exc:
        return jsonify(conflito_http(exc)), 409
    except Exception as exc:
        print(f"[daily] put: {exc}", file=sys.stderr)
        return jsonify({"success": False, "error": "Falha ao atualizar aula"}), 500

    if not row:
        return jsonify({"success": False, "error": "Aula não encontrada"}), 404
    _push_daily_to_school(user, dict(row))
    return jsonify({"success": True, "aula": _serialize(dict(row))})


@daily_bp.delete("/api/daily/<int:aula_id>")
def excluir_aula(aula_id: int):
    """Remove apenas se status for draft ou planejado."""
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401

    id_clie = int(user["id_clie"])
    try:
        with get_conn() as conn:
            _prepare_conn(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                existing = _fetch_aula_row(cur, aula_id)
                denied = _authorize_owner(existing, id_clie)
                if denied:
                    return denied

                status = str(existing.get("status") or "")
                if status not in DELETABLE_STATUSES:
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": (
                                    "Só é permitido excluir aulas em draft ou planejado"
                                ),
                                "status": status,
                            }
                        ),
                        409,
                    )

                _delete_agenda_evento(cur, existing)
                cur.execute(
                    """
                    DELETE FROM public.inove_aulas_simples
                     WHERE id = %s AND id_clie = %s
                    """,
                    (int(aula_id), id_clie),
                )
    except pg_errors.UndefinedTable:
        return _table_missing_response()
    except Exception as exc:
        print(f"[daily] delete: {exc}", file=sys.stderr)
        return jsonify({"success": False, "error": "Falha ao excluir aula"}), 500

    return jsonify({"success": True, "deleted_id": int(aula_id)})


@daily_bp.post("/api/daily/<int:aula_id>/iniciar")
def iniciar_aula(aula_id: int):
    """
    Modo Aula — Iniciar: status em_execucao + data_inicio + 4 cards → Fazendo.
    Idempotente se já estiver em_execucao (tolerante a fechar o notebook).
    """
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401

    id_clie = int(user["id_clie"])
    try:
        with get_conn() as conn:
            _prepare_conn(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                existing = _fetch_aula_row(cur, aula_id)
                denied = _authorize_owner(existing, id_clie)
                if denied:
                    return denied

                status = normalize_status(existing.get("status")) or "draft"
                if status == "realizado":
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": "Aula já encerrada — não é possível reiniciar",
                                "status": status,
                            }
                        ),
                        409,
                    )

                kanban = _move_all_cards(
                    existing.get("kanban_state"),
                    to_coluna="fazendo",
                    nota="Início da aula (lote)",
                )
                kanban_json = json.dumps(kanban, ensure_ascii=False)

                # Se já está em execução, só garante cards em Fazendo (sem resetar data_inicio)
                if status == "em_execucao":
                    cur.execute(
                        """
                        UPDATE public.inove_aulas_simples
                           SET kanban_state = %s::jsonb,
                               updated_at = CURRENT_TIMESTAMP
                         WHERE id = %s AND id_clie = %s
                     RETURNING *
                        """,
                        (kanban_json, int(aula_id), id_clie),
                    )
                else:
                    # draft | planejado → em_execucao (tolerante a rascunho já salvo)
                    cur.execute(
                        """
                        UPDATE public.inove_aulas_simples
                           SET status = 'em_execucao',
                               data_inicio = COALESCE(data_inicio, CURRENT_TIMESTAMP),
                               kanban_state = %s::jsonb,
                               updated_at = CURRENT_TIMESTAMP
                         WHERE id = %s AND id_clie = %s
                     RETURNING *
                        """,
                        (kanban_json, int(aula_id), id_clie),
                    )
                row = cur.fetchone()
                if row:
                    row = dict(row)
                    evento_id = _sync_agenda_evento(cur, row)
                    if evento_id:
                        row["id_evento_agenda"] = evento_id
                        cur.execute(
                            """
                            UPDATE public.inove_aulas_simples
                               SET id_evento_agenda = %s
                             WHERE id = %s AND id_clie = %s
                            """,
                            (evento_id, int(aula_id), id_clie),
                        )
                        row["id_evento_agenda"] = evento_id
    except pg_errors.UndefinedTable:
        return _table_missing_response()
    except Exception as exc:
        print(f"[daily] iniciar: {exc}", file=sys.stderr)
        return jsonify({"success": False, "error": "Falha ao iniciar aula"}), 500

    if not row:
        return jsonify({"success": False, "error": "Aula não encontrada"}), 404
    return jsonify({"success": True, "aula": _serialize(row)})


@daily_bp.post("/api/daily/<int:aula_id>/encerrar")
def encerrar_aula(aula_id: int):
    """
    Modo Aula — Encerrar: cards → Pronto, data_conclusao = agora, status realizado.
    Pode ser chamado horas/dias depois se o professor esqueceu de encerrar.
    """
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401

    id_clie = int(user["id_clie"])
    try:
        with get_conn() as conn:
            _prepare_conn(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                existing = _fetch_aula_row(cur, aula_id)
                denied = _authorize_owner(existing, id_clie)
                if denied:
                    return denied

                status = normalize_status(existing.get("status")) or "draft"
                if status == "realizado":
                    # Idempotente: devolve a aula já encerrada (FE abre feedback se preciso)
                    return jsonify({"success": True, "aula": _serialize(dict(existing))})
                if status != "em_execucao":
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": "Só é possível encerrar uma aula em execução",
                                "status": status,
                            }
                        ),
                        409,
                    )

                kanban = _move_all_cards(
                    existing.get("kanban_state"),
                    to_coluna="pronto",
                    nota="Encerramento da aula (lote)",
                )
                kanban_json = json.dumps(kanban, ensure_ascii=False)

                cur.execute(
                    """
                    UPDATE public.inove_aulas_simples
                       SET status = 'realizado',
                           data_conclusao = CURRENT_TIMESTAMP,
                           kanban_state = %s::jsonb,
                           updated_at = CURRENT_TIMESTAMP
                     WHERE id = %s AND id_clie = %s
                 RETURNING *
                    """,
                    (kanban_json, int(aula_id), id_clie),
                )
                row = cur.fetchone()
                if row:
                    row = dict(row)
                    evento_id = _sync_agenda_evento(cur, row)
                    if evento_id:
                        row["id_evento_agenda"] = evento_id
                        cur.execute(
                            """
                            UPDATE public.inove_aulas_simples
                               SET id_evento_agenda = %s
                             WHERE id = %s AND id_clie = %s
                            """,
                            (evento_id, int(aula_id), id_clie),
                        )
                        row["id_evento_agenda"] = evento_id
    except pg_errors.UndefinedTable:
        return _table_missing_response()
    except Exception as exc:
        print(f"[daily] encerrar: {exc}", file=sys.stderr)
        return jsonify({"success": False, "error": "Falha ao encerrar aula"}), 500

    if not row:
        return jsonify({"success": False, "error": "Aula não encontrada"}), 404
    return jsonify({"success": True, "aula": _serialize(row)})


@daily_bp.post("/api/daily/<int:aula_id>/feedback")
def feedback_aula(aula_id: int):
    """Retroalimentação pós-aula (Modo Aula / ClassFeedbackModal)."""
    user = _require_user()
    if not user:
        return jsonify({"success": False, "error": "Não autenticado"}), 401

    data = request.get_json(silent=True)
    if data is None or not isinstance(data, dict):
        return jsonify({"success": False, "error": "JSON inválido no body"}), 400

    id_clie = int(user["id_clie"])
    metodologia_ok = data.get("metodologia_ok")
    engajamento = str(data.get("engajamento") or "").strip().lower()
    estrutura_ok = data.get("estrutura_ok")
    observacoes = _clip(data.get("observacoes"), TEXT_LIMIT)

    if metodologia_ok is None or not isinstance(metodologia_ok, bool):
        return (
            jsonify({"success": False, "error": "metodologia_ok deve ser boolean"}),
            400,
        )
    if engajamento not in ("alto", "medio", "baixo"):
        return (
            jsonify(
                {"success": False, "error": "engajamento deve ser alto, medio ou baixo"}
            ),
            400,
        )
    if estrutura_ok is None or not isinstance(estrutura_ok, bool):
        return (
            jsonify({"success": False, "error": "estrutura_ok deve ser boolean"}),
            400,
        )

    feedback = {
        "metodologia_ok": metodologia_ok,
        "engajamento": engajamento,
        "estrutura_ok": estrutura_ok,
        "observacoes": observacoes,
        "registrado_em": datetime.utcnow().isoformat() + "Z",
    }

    try:
        with get_conn() as conn:
            _prepare_conn(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                existing = _fetch_aula_row(cur, aula_id)
                denied = _authorize_owner(existing, id_clie)
                if denied:
                    return denied

                status = normalize_status(existing.get("status")) or "draft"
                if status != "realizado":
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": "Feedback só após encerrar a aula",
                                "status": status,
                            }
                        ),
                        409,
                    )

                cur.execute(
                    """
                    UPDATE public.inove_aulas_simples
                       SET feedback_json = %s::jsonb,
                           updated_at = CURRENT_TIMESTAMP
                     WHERE id = %s AND id_clie = %s
                 RETURNING *
                    """,
                    (json.dumps(feedback, ensure_ascii=False), int(aula_id), id_clie),
                )
                row = cur.fetchone()
    except pg_errors.UndefinedTable:
        return _table_missing_response()
    except Exception as exc:
        print(f"[daily] feedback: {exc}", file=sys.stderr)
        return jsonify({"success": False, "error": "Falha ao salvar feedback"}), 500

    if not row:
        return jsonify({"success": False, "error": "Aula não encontrada"}), 404
    return jsonify({"success": True, "aula": _serialize(dict(row))})
