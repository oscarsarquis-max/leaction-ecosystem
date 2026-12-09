"""Os três agentes do Chamelleon. O DeXter entra no registro e ainda não atende."""

from __future__ import annotations

from typing import Any

AGENTS: tuple[dict[str, Any], ...] = (
    {
        "key": "estrategico",
        "name": "Agente Estratégico",
        "tagline": "Avaliação, diagnóstico e roadmap",
        "layer": "estratégica",
        "active": True,
    },
    {
        "key": "tatico",
        "name": "Agente Tático",
        "tagline": "Execução das sprints",
        "layer": "tática",
        "active": True,
    },
    {
        "key": "dexter",
        "name": "DeXter",
        "tagline": "Guia da transformação digital · desafios do dia a dia",
        "layer": "operacional",
        "active": False,
    },
)

AGENT_BY_KEY = {agent["key"]: agent for agent in AGENTS}


def list_agents() -> list[dict[str, Any]]:
    return [dict(agent) for agent in AGENTS]
