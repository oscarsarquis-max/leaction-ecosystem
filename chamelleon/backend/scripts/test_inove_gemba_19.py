"""Prompt 19: leitura do Gemba escolar sem escrever no inove4us."""
import sys
import types
import uuid
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

for name in ("ddgs", "duckduckgo_search"):
    module = types.ModuleType(name)
    module.DDGS = object
    sys.modules[name] = module


def _ensure_local_url() -> None:
    """Preenche INOVE4US_DATABASE_URL no processo e no .env local, sem imprimir a senha."""
    import os
    from urllib.parse import quote

    from dotenv import load_dotenv

    load_dotenv(BACKEND / ".env")
    if os.getenv("INOVE4US_DATABASE_URL"):
        return
    inove_env = Path(r"C:\Projetos\inove4us\.env")
    if not inove_env.exists():
        return
    values = {}
    for line in inove_env.read_text(encoding="utf-8").splitlines():
        if not line or line.strip().startswith("#") or "=" not in line:
            continue
        key, raw = line.split("=", 1)
        values[key.strip()] = raw.strip()
    host = values.get("DB_HOST") or "127.0.0.1"
    port = values.get("DB_PORT") or "5432"
    name = values.get("DB_NAME") or "inove4us"
    user = values.get("DB_USER") or ""
    password = values.get("DB_PASS") or ""
    if not user or not name:
        return
    url = f"postgresql://{quote(user)}:{quote(password)}@{host}:{port}/{name}"
    os.environ["INOVE4US_DATABASE_URL"] = url
    env_path = BACKEND / ".env"
    text = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    if "INOVE4US_DATABASE_URL=" not in text:
        with env_path.open("a", encoding="utf-8") as handle:
            handle.write(
                "\n# Leitura do Gemba escolar. Prefira uma role só de SELECT.\n"
                f"INOVE4US_DATABASE_URL={url}\n"
            )


def test_sql_guarda_rejeita_escrita():
    from app.services.inove_gemba_sync_service import InoveGembaSyncService

    try:
        InoveGembaSyncService._execute_select(None, "UPDATE inove_aulas_simples SET status = 'x'", None)
    except RuntimeError as exc:
        assert "SELECT" in str(exc)
    else:
        raise AssertionError("UPDATE deveria ter sido recusado")


def test_ciclo():
    _ensure_local_url()
    from app import create_app
    from app.database.models import Tenant, db
    from app.models.kaizen_models import KaizenTicket
    from app.models.inove_sync_models import InoveSyncedLesson
    from app.models.operational_models import OperationalSite
    from app.services.gemba_ingestion_service import GembaIngestionService
    from app.services.inove_gemba_sync_service import InoveGembaSyncService

    app = create_app()
    with app.app_context():
        instituicao = str(uuid.uuid4())
        tenant = Tenant(name=f"escola-19-{uuid.uuid4().hex[:8]}")
        db.session.add(tenant)
        db.session.flush()
        site = OperationalSite(
            tenant_id=tenant.id,
            name="Escola teste 19",
            industry_type="Educacao",
            inove_instituicao_id=instituicao,
            is_active=True,
        )
        db.session.add(site)
        db.session.flush()

        service = InoveGembaSyncService()
        aula = {
            "id_evento": 91001,
            "ocorrencia_tipo": "interrompida",
            "ocorrencia_nota": "Faltou luz na sala.",
            "turma": "7A",
            "turma_nome": "7A",
            "nome_disciplina": "Matemática",
            "titulo": "Frações",
            "data_evento": date.today(),
            "instituicao_b2b_id": instituicao,
        }
        first = service.sync(rows=[aula, {**aula, "id_evento": 91002, "ocorrencia_tipo": "concluida"}], commit=False)
        assert first["created"] == 1
        assert first["skipped"] == 1
        ticket = KaizenTicket.query.filter_by(tenant_id=tenant.id).one()
        assert ticket.severity == "Alerta"
        assert ticket.operational_site_id == site.id
        assert "Matemática" in (ticket.description or "")
        assert "Faltou luz" in (ticket.description or "")

        again = service.sync(rows=[aula], commit=False)
        assert again["created"] == 0
        assert again["skipped"] == 1
        assert KaizenTicket.query.filter_by(tenant_id=tenant.id).count() == 1

        subst = service.sync(
            rows=[{**aula, "id_evento": 91003, "ocorrencia_tipo": "substituicao", "ocorrencia_nota": "Professor ausente."}],
            commit=False,
        )
        assert subst["created"] == 1
        severities = {row.severity for row in KaizenTicket.query.filter_by(tenant_id=tenant.id).all()}
        assert "Atencao" in severities

        solta = service.sync(
            rows=[{
                **aula,
                "id_evento": 91004,
                "instituicao_b2b_id": str(uuid.uuid4()),
            }],
            commit=False,
        )
        assert solta["unmapped"] == 1
        assert solta["created"] == 0
        logged = InoveSyncedLesson.query.filter_by(source_event_id=91004).one()
        assert logged.status == "unmapped"
        assert logged.operational_site_id is None

        escalated = []
        for event_id in (91011, 91012, 91013):
            result = GembaIngestionService().ingest_inove_event(
                {
                    "tenant_id": str(tenant.id),
                    "operational_site_id": str(site.id),
                    "event_date": date.today().isoformat(),
                    "ocorrencia_tipo": "interrompida",
                    "severity": "Alerta",
                    "title": "Aula interrompida — 7A",
                    "description": "Recorrência",
                    "source_event_id": event_id,
                }
            )
            escalated.extend(result.escalated_tickets)
        assert escalated, "a recorrência no período de 14 dias deveria escalar"

        db.session.rollback()


def test_origem_nao_muda():
    _ensure_local_url()
    import os

    if not os.getenv("INOVE4US_DATABASE_URL"):
        print("sem URL local do inove4us; contagem de origem ignorada")
        return
    from app import create_app
    from app.services.inove_gemba_sync_service import InoveGembaSyncService

    app = create_app()
    with app.app_context():
        service = InoveGembaSyncService()
        before = {
            "inove_agenda_eventos": service.count_rows("inove_agenda_eventos"),
            "inove_aulas_simples": service.count_rows("inove_aulas_simples"),
        }
        service.sync()
        after = {
            "inove_agenda_eventos": service.count_rows("inove_agenda_eventos"),
            "inove_aulas_simples": service.count_rows("inove_aulas_simples"),
        }
        assert before == after, (before, after)
        print("origem inalterada", {k: before[k] for k in before})


if __name__ == "__main__":
    test_sql_guarda_rejeita_escrita()
    test_ciclo()
    test_origem_nao_muda()
    print("chamelleon 19: ok")
