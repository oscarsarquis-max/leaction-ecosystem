"""187 — planos mensais do School. Só esta área. Não chama o Hub nem o Mercado Pago."""
from __future__ import annotations

import sys
import uuid
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from flask import Flask  # noqa: E402

from billing_routes import SESSION_KEY, billing_bp  # noqa: E402
from provision_selfserve import apply_licenses_granted  # noqa: E402
from webhook_actionhub_routes import _voltar_plano_gratuito  # noqa: E402


class _Cursor:
    def __init__(self, state: dict):
        self.state = state
        self._row = None
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, sql, params=None):
        text = " ".join(str(sql).split())
        params = params or ()
        self._row = None
        self.rowcount = 0
        if "pg_advisory_xact_lock" in text:
            return
        if "school_hub_eventos_processados" in text and text.startswith("SELECT"):
            self._row = self.state["processed"].get(params[0])
            return
        if "INSERT INTO public.school_hub_eventos_processados" in text:
            order_id, instituicao_id, event_type = params
            self.state["processed"][order_id] = {
                "order_id": order_id,
                "instituicao_id": instituicao_id,
                "event_type": event_type,
            }
            return
        if "SELECT plano_valido_ate" in text:
            inst = self.state["inst"].get(params[0])
            self._row = {
                "plano_valido_ate": None if inst is None else inst.get("plano_valido_ate")
            }
            return
        if "FROM public.school_instituicoes WHERE id" in text and "plano" not in text:
            self._row = {"id": params[0]} if params[0] in self.state["inst"] else None
            return
        if "SELECT contrato_hub_id" in text:
            lic = self.state["lic"].get(params[0])
            self._row = {"contrato_hub_id": lic["contract"]} if lic else None
            return
        if "school_professores_vinculo" in text:
            self._row = {"n": len(self.state["profs"].get(params[0], []))}
            return
        if "INSERT INTO public.school_licencas" in text:
            instituicao_id, qty, em_uso, sku, contract, absolute = params
            lic = self.state["lic"].get(instituicao_id)
            if lic is None:
                lic = {"total": int(qty), "sku": sku, "contract": contract}
            else:
                lic["total"] = int(qty) if absolute else lic["total"] + int(qty)
                if sku:
                    lic["sku"] = sku
                if contract:
                    lic["contract"] = contract
            self.state["lic"][instituicao_id] = lic
            self._row = {
                "id": "lic",
                "total_assentos": lic["total"],
                "assentos_em_uso": em_uso,
            }
            return
        if "licencas_contratadas" in text:
            return
        if "plano_valido_ate = %s" in text:
            novo, instituicao_id = params
            self.state["inst"][instituicao_id]["plano"] = "pago"
            self.state["inst"][instituicao_id]["plano_valido_ate"] = novo
            self.rowcount = 1
            return
        if "SET plano = 'pago'" in text:
            self.state["inst"][params[0]]["plano"] = "pago"
            self.rowcount = 1
            return
        if "plano_valido_ate +" in text and "SET plano = 'gratuito'" in text:
            from datetime import timedelta

            if "WHERE id = %s" in text:
                instituicao_id, dia, tolerancia = params
                alvos = [instituicao_id]
            else:
                dia, tolerancia = params
                alvos = list(self.state["inst"])
            n = 0
            for iid in alvos:
                inst = self.state["inst"].get(iid)
                ate = None if inst is None else inst.get("plano_valido_ate")
                if (
                    inst
                    and inst["plano"] != "gratuito"
                    and ate is not None
                    and dia > ate + timedelta(days=int(tolerancia))
                ):
                    inst["plano"] = "gratuito"
                    n += 1
            self.rowcount = n
            return
        if "SET plano = 'gratuito'" in text:
            if params[0] in self.state["inst"]:
                self.state["inst"][params[0]]["plano"] = "gratuito"
                self.rowcount = 1
            return
        raise AssertionError(text)

    def fetchone(self):
        return self._row


class _Conn:
    def __init__(self, state: dict):
        self.state = state

    def cursor(self, cursor_factory=None):
        return _Cursor(self.state)

    def commit(self):
        return None


def _state(instituicao_id: str) -> dict:
    return {
        "inst": {instituicao_id: {"plano": "gratuito", "plano_valido_ate": None}},
        "lic": {},
        "processed": {},
        "profs": {instituicao_id: ["prof-ja-convidado@escola.org"]},
    }


@contextmanager
def _conn(state: dict):
    yield _Conn(state)


def _grant(state: dict, **payload):
    import provision_selfserve

    provision_selfserve.get_conn = lambda: _conn(state)
    return apply_licenses_granted(payload, event_label="LICENSES_GRANTED")


def test_primeira_cobranca_renovacao_e_troca() -> None:
    instituicao_id = str(uuid.uuid4())
    state = _state(instituicao_id)
    primeiro = _grant(
        state,
        instituicao_id=instituicao_id,
        licenses_granted=30,
        sku="school-individual-30",
        contract_id="contrato-30",
        order_id="order-1",
    )
    assert primeiro["handled"] is True
    assert state["inst"][instituicao_id]["plano"] == "pago"
    assert state["lic"][instituicao_id]["total"] == 30
    from plano_validade import hoje_sp, proxima_validade

    hoje = hoje_sp()
    assert state["inst"][instituicao_id]["plano_valido_ate"] == proxima_validade(None, 1, hoje)

    renovacao = _grant(
        state,
        instituicao_id=instituicao_id,
        licenses_granted=30,
        sku="school-individual-30",
        contract_id="contrato-30",
        order_id="order-2",
    )
    assert renovacao["total_assentos"] == 30
    assert state["lic"][instituicao_id]["total"] == 30
    assert state["inst"][instituicao_id]["plano_valido_ate"] == proxima_validade(
        proxima_validade(None, 1, hoje), 1, hoje
    )

    outro_ciclo = _grant(
        state,
        instituicao_id=instituicao_id,
        licenses_granted=30,
        sku="school-individual-30",
        contract_id="contrato-30-ciclo-2",
        order_id="order-3",
    )
    assert outro_ciclo["total_assentos"] == 30

    troca = _grant(
        state,
        instituicao_id=instituicao_id,
        licenses_granted=100,
        sku="school-individual-100",
        contract_id="contrato-100",
        order_id="order-4",
    )
    assert troca["total_assentos"] == 100
    assert state["lic"][instituicao_id]["total"] == 100
    assert state["lic"][instituicao_id]["sku"] == "school-individual-100"
    assert state["profs"][instituicao_id] == ["prof-ja-convidado@escola.org"]


def test_pacote_avulso_antigo_continua_somando() -> None:
    instituicao_id = str(uuid.uuid4())
    state = _state(instituicao_id)
    _grant(
        state,
        instituicao_id=instituicao_id,
        licenses_granted=50,
        sku="school-starter-50",
        contract_id="contrato-helenita",
        order_id="order-a",
    )
    _grant(
        state,
        instituicao_id=instituicao_id,
        licenses_granted=50,
        sku="school-starter-50",
        contract_id="contrato-helenita",
        order_id="order-b",
    )
    assert state["lic"][instituicao_id]["total"] == 50
    _grant(
        state,
        instituicao_id=instituicao_id,
        licenses_granted=50,
        sku="school-starter-50",
        contract_id="outro-contrato",
        order_id="order-c",
    )
    assert state["lic"][instituicao_id]["total"] == 100
    assert state["inst"][instituicao_id]["plano_valido_ate"] is None


def test_fim_da_assinatura_volta_para_gratuito() -> None:
    instituicao_id = str(uuid.uuid4())
    state = _state(instituicao_id)
    _grant(
        state,
        instituicao_id=instituicao_id,
        licenses_granted=30,
        sku="school-individual-30",
        contract_id="contrato-30",
        order_id="order-1",
    )
    import db

    db.get_conn = lambda: _conn(state)
    assert _voltar_plano_gratuito(instituicao_id) is True
    assert state["inst"][instituicao_id]["plano"] == "gratuito"
    assert state["lic"][instituicao_id]["total"] == 30
    assert state["profs"][instituicao_id] == ["prof-ja-convidado@escola.org"]
    assert _voltar_plano_gratuito(instituicao_id) is True


def test_validade_compra_renovacao_e_tolerancia() -> None:
    from plano_validade import proxima_validade, vencer_planos

    hoje = date(2026, 12, 7)
    primeira = proxima_validade(None, 1, hoje)
    assert primeira == date(2027, 1, 7)

    antecipada = proxima_validade(date(2027, 1, 7), 1, hoje)
    assert antecipada == date(2027, 2, 7)

    instituicao_id = str(uuid.uuid4())
    state = _state(instituicao_id)
    state["inst"][instituicao_id]["plano"] = "pago"
    state["inst"][instituicao_id]["plano_valido_ate"] = hoje - timedelta(days=4)
    with _conn(state) as conn:
        with conn.cursor() as cur:
            assert vencer_planos(cur, instituicao_id, hoje) == 1
    assert state["inst"][instituicao_id]["plano"] == "gratuito"
    assert state["inst"][instituicao_id]["plano_valido_ate"] == hoje - timedelta(days=4)
    assert state["profs"][instituicao_id] == ["prof-ja-convidado@escola.org"]

    recente = str(uuid.uuid4())
    state["inst"][recente] = {"plano": "pago", "plano_valido_ate": hoje - timedelta(days=2)}
    with _conn(state) as conn:
        with conn.cursor() as cur:
            assert vencer_planos(cur, recente, hoje) == 0
    assert state["inst"][recente]["plano"] == "pago"

    legado = str(uuid.uuid4())
    state["inst"][legado] = {"plano": "pago", "plano_valido_ate": None}
    with _conn(state) as conn:
        with conn.cursor() as cur:
            assert vencer_planos(cur, legado, hoje) == 0
    assert state["inst"][legado]["plano"] == "pago"


def test_me_devolve_plano_valido_ate() -> None:
    from auth_api import SESSION_KEY, bp

    gestor_id = str(uuid.uuid4())
    instituicao_id = str(uuid.uuid4())
    vencimento = date(2026, 12, 10)

    class _Cur:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, sql, params=None):
            self.sql = " ".join(str(sql).split())
            self.params = params

        def fetchone(self):
            if "school_gestores" in self.sql:
                return {
                    "id": gestor_id,
                    "instituicao_id": instituicao_id,
                    "instituicao_nome": "Escola Teste",
                    "unidade_id": None,
                    "nome": "Gestor",
                    "email": "gestor@escolateste.edu.br",
                    "cargo": "Diretor",
                    "plano": "pago",
                    "plano_valido_ate": vencimento,
                }
            return None

        def fetchall(self):
            return []

        rowcount = 0

    class _C:
        def cursor(self, cursor_factory=None):
            return _Cur()

    @contextmanager
    def _gconn():
        yield _C()

    import auth_api

    auth_api.get_conn = _gconn
    app = Flask(__name__)
    app.secret_key = "test-187b"
    app.register_blueprint(bp)
    with app.test_client() as client:
        with client.session_transaction() as sess:
            sess[SESSION_KEY] = {"id": gestor_id, "instituicao_id": instituicao_id}
        res = client.get("/api/auth/me")
    body = res.get_json()
    assert res.status_code == 200, body
    assert body["authenticated"] is True
    assert body["user"]["plano_valido_ate"] == "2026-12-10"
    assert body["user"]["plano"] == "pago"


def test_plans_mostra_os_tres_como_mensais() -> None:
    app = Flask(__name__)
    app.secret_key = "test-187"
    app.register_blueprint(billing_bp)
    catalogo = {
        "app_name": "Inove4us School",
        "plans": [
            {
                "sku": "school-rede-200",
                "name": "Rede de escolas · 200 usuários",
                "type": "seat",
                "price": 250,
                "licenses_granted": 200,
                "meta_json": {
                    "period_months": 1,
                    "meses": 1,
                    "periodicidade": "mensal",
                    "licenses_granted": 200,
                    "recommended": False,
                },
            },
            {
                "sku": "school-individual-30",
                "name": "Escola individual · 30 licenças",
                "type": "seat",
                "price": 129,
                "meta_json": {
                    "period_months": 1,
                    "periodicidade": "mensal",
                    "licenses_granted": 30,
                    "seats": 30,
                },
            },
            {
                "sku": "school-individual-100",
                "name": "Escola individual · 100 licenças (recomendado)",
                "type": "seat",
                "price": 170,
                "meta_json": {
                    "meses": 1,
                    "periodicidade": "mensal",
                    "licenses_granted": 100,
                    "recommended": True,
                },
            },
            {
                "sku": "school-starter-50",
                "name": "antigo",
                "type": "seat",
                "price": 297,
                "meta_json": {"licenses_granted": 50},
            },
        ],
    }

    class _Resp:
        status_code = 200
        content = b"{}"

        def json(self):
            return catalogo

    import billing_routes

    billing_routes.requests.get = lambda *args, **kwargs: _Resp()
    with app.test_client() as client:
        with client.session_transaction() as sess:
            sess[SESSION_KEY] = {
                "instituicao_id": str(uuid.uuid4()),
                "email": "gestor@escola.org",
            }
        res = client.get("/api/billing/plans")
    body = res.get_json()
    assert res.status_code == 200, body
    skus = [p["sku"] for p in body["plans"]]
    assert skus == [
        "school-individual-30",
        "school-individual-100",
        "school-rede-200",
    ]
    assert [p["period_months"] for p in body["plans"]] == [1, 1, 1]
    assert {p["periodicidade"] for p in body["plans"]} == {"mensal"}


def main() -> int:
    test_primeira_cobranca_renovacao_e_troca()
    test_pacote_avulso_antigo_continua_somando()
    test_fim_da_assinatura_volta_para_gratuito()
    test_validade_compra_renovacao_e_tolerancia()
    test_me_devolve_plano_valido_ate()
    test_plans_mostra_os_tres_como_mensais()
    print("school 187: ok")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        import traceback

        traceback.print_exc()
        raise SystemExit(1)
