"""165 — Como fazer robusto: tool use com aspas + max_tokens → catálogo."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from wizard_routes import (  # noqa: E402
    COMO_FAZER_TOOL_NAME,
    _parse_json_tolerante,
    aplicar_como_fazer_reescrito,
    reescrever_como_fazer_plano,
    validar_contrato_como_fazer,
)

TITULOS = [
    "Observação da Realidade",
    "Levantamento de Pontos-Chave",
    "Teorização",
    "Hipóteses de Solução",
    "Aplicação à Realidade",
]

MISSAO = (
    "Minha turma do 2º ano do ensino médio em Matemática não consegue conectar "
    "funções do 1º grau com situações do cotidiano (conta de luz, plano de celular). "
    "Quero um desafio de 3 aulas em que eles formulem e resolvam um problema real."
)


def _texto(i: int) -> str:
    # Aspas no miolo — exatamente o caso que quebrava json.loads no texto cru.
    return (
        f'Peça que a turma diga "vamos medir" o plano {i + 1} com a conta de luz, '
        f"registre a reta no caderno e compare com o colega antes do próximo passo "
        f"da Operação Campus, sem inventar dados."
    )


def _plano_base() -> dict:
    return {
        "missao": MISSAO,
        "tarefas_kanban": [
            {
                "titulo": t,
                "titulo_do_card": t,
                "objetivo": f"Objetivo {i}",
                "como_executar_detalhado": "texto genérico do catálogo",
            }
            for i, t in enumerate(TITULOS)
        ],
        "dinamica_passo_a_passo": [
            {"titulo": t, "titulo_do_card": t, "como_executar_detalhado": "genérico"}
            for t in TITULOS
        ],
    }


def _cards_com_aspas() -> dict:
    return {
        "cards": [
            {"indice": i, "titulo": t, "como_executar_detalhado": _texto(i)}
            for i, t in enumerate(TITULOS)
        ]
    }


def test_aspas_no_texto_via_tool_use_aplica():
    """Tool use devolve dict com aspas no miolo → reescrito, não catálogo."""
    bedrock = MagicMock()
    bedrock.converse.return_value = {
        "stopReason": "tool_use",
        "usage": {"inputTokens": 100, "outputTokens": 400},
        "output": {
            "message": {
                "content": [
                    {
                        "toolUse": {
                            "name": COMO_FAZER_TOOL_NAME,
                            "toolUseId": "t1",
                            "input": _cards_com_aspas(),
                        }
                    }
                ]
            }
        },
    }
    plano = _plano_base()
    out, meta = reescrever_como_fazer_plano(
        plano=plano,
        problema=MISSAO,
        metodologia="Abordagem problematizadora",
        bedrock=bedrock,
        model_id="us.anthropic.claude-sonnet-4-6",
    )
    assert meta.get("ok") is True, meta
    assert meta.get("motivo") == "ok"
    assert out.get("como_fazer_reescrito") is True
    assert '"vamos medir"' in out["tarefas_kanban"][0]["como_executar_detalhado"]
    assert out["tarefas_kanban"][0]["como_executar_detalhado"] != "texto genérico do catálogo"
    bedrock.converse.assert_called_once()


def test_json_malformado_texto_reparavel_via_retry():
    """Se tool use falhar, retry JSON aplica textos (incl. aspas no miolo)."""
    # JSON cru inválido (aspas sem escape) — o que o 164 viu no parse direto.
    bad_json = (
        '{"cards":[{"indice":0,"titulo":"Observação da Realidade",'
        '"como_executar_detalhado":"Peça "vamos medir" agora."}]}'
    )
    try:
        json.loads(bad_json)
        raise AssertionError("bad_json deveria falhar no json.loads")
    except json.JSONDecodeError:
        pass

    bedrock = MagicMock()
    bedrock.converse.side_effect = RuntimeError("tool_use_indisponivel")

    class _Body:
        def __init__(self, payload: dict):
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self):
            return self._raw

    # Retry: modelo devolve JSON válido (textos com aspas já escapadas pelo serializer)
    good_payload = {
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 50, "output_tokens": 200},
        "content": [{"text": json.dumps(_cards_com_aspas(), ensure_ascii=False)}],
    }
    bedrock.invoke_model.return_value = {"body": _Body(good_payload)}

    plano = _plano_base()
    out, meta = reescrever_como_fazer_plano(
        plano=plano,
        problema=MISSAO,
        metodologia="Abordagem problematizadora",
        bedrock=bedrock,
        model_id="us.anthropic.claude-sonnet-4-6",
    )
    assert meta.get("ok") is True, meta
    assert '"vamos medir"' in out["tarefas_kanban"][0]["como_executar_detalhado"]


def test_max_tokens_cai_no_catalogo():
    bedrock = MagicMock()
    bedrock.converse.return_value = {
        "stopReason": "max_tokens",
        "usage": {"inputTokens": 80, "outputTokens": 3072},
        "output": {
            "message": {
                "content": [
                    {"text": "{\"cards\":[{\"indice\":0,\"titulo\":\"Observação\"}"}
                ]
            }
        },
    }
    plano = _plano_base()
    out, meta = reescrever_como_fazer_plano(
        plano=plano,
        problema=MISSAO,
        metodologia="Abordagem problematizadora",
        bedrock=bedrock,
        model_id="us.anthropic.claude-sonnet-4-6",
    )
    assert meta.get("ok") is False
    assert meta.get("motivo") == "max_tokens"
    assert out.get("como_fazer_reescrito") is not True
    assert out["tarefas_kanban"][0]["como_executar_detalhado"] == "texto genérico do catálogo"
    bedrock.invoke_model.assert_not_called()


def test_parse_tolerante_cerca_markdown():
    raw = _cards_com_aspas()
    wrapped = "```json\n" + json.dumps(raw, ensure_ascii=False) + "\n```"
    parsed = _parse_json_tolerante(wrapped)
    textos = validar_contrato_como_fazer(parsed, TITULOS)
    assert textos is not None
    assert len(textos) == 5


def main() -> None:
    test_aspas_no_texto_via_tool_use_aplica()
    test_json_malformado_texto_reparavel_via_retry()
    test_max_tokens_cai_no_catalogo()
    test_parse_tolerante_cerca_markdown()
    print("test_como_fazer_165.py ok")


if __name__ == "__main__":
    main()
