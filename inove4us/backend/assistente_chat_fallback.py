"""Árvore mínima local do Assistente (fallback se o Hub CMS falhar).

Nomenclatura alinhada ao produto (2026-12 / prompt 178):
- Dia a Dia: 4 estações — Acolhida, Conteúdo, Dinâmica, Fechamento
- Desafios: Wizard → plano + aulas + PEI + diário de bordo
- Ajuda: problemas comuns com links para /treinamento#…
- Freemium: valores injetados em runtime a partir de db.FREEMIUM_*
"""

from __future__ import annotations

import copy
from typing import Any

# Fonte canônica: nina-arvore-inove4us.json (prompt 178)
_TREE_BASE: dict[str, Any] = {
  "avatar_name": "Nina",
  "avatar_tagline": "Guia do inovador",
  "avatar_candidates": [
    "Nina"
  ],
  "root_id": "inicio",
  "nodes": {
    "inicio": {
      "message": "Olá! Sou a Nina, sua guia no inove4us.\nTravou em alguma coisa? Toque em \"Preciso de ajuda\". Para falar direto com a equipe, escreva no campo acima.",
      "options": [
        {
          "label": "Preciso de ajuda",
          "next": "ajuda"
        },
        {
          "label": "Dia a Dia (aula de 50 min)",
          "next": "dia_a_dia"
        },
        {
          "label": "Desafios (projetos)",
          "next": "desafios"
        },
        {
          "label": "Cadastro e minhas turmas",
          "next": "cadastro"
        },
        {
          "label": "Planos, pagamentos e conta",
          "next": "planos"
        },
        {
          "label": "Abrir o manual completo",
          "next": "inicio",
          "href": "/treinamento"
        }
      ]
    },
    "ajuda": {
      "message": "Onde você travou? Escolha o mais parecido. Cada resposta leva ao passo a passo do manual.",
      "options": [
        {
          "label": "Entrar: o código não chega",
          "next": "ajuda_entrar"
        },
        {
          "label": "Minhas turmas ou disciplinas não aparecem",
          "next": "ajuda_estrutura"
        },
        {
          "label": "Não aparecem temas da BNCC / o botão de gerar está apagado",
          "next": "ajuda_conteudo"
        },
        {
          "label": "Planejar e salvar a aula do Dia a Dia",
          "next": "ajuda_planejar"
        },
        {
          "label": "Apresentação da aula",
          "next": "ajuda_apresentacao"
        },
        {
          "label": "O card não se move ou não vai para Pronto",
          "next": "ajuda_quadro"
        },
        {
          "label": "Organizar o desafio em aulas",
          "next": "ajuda_aulas"
        },
        {
          "label": "A estruturação do desafio demora ou dá erro",
          "next": "ajuda_desafio"
        },
        {
          "label": "Nada disso: falar com a equipe",
          "next": "ajuda_equipe"
        },
        {
          "label": "Voltar ao início",
          "next": "inicio"
        }
      ]
    },
    "ajuda_entrar": {
      "message": "O código chega no e-mail que você digitou, no formato LA-XXXXXX. Ele vale 15 minutos e só pode ser usado uma vez.\n• Olhe o spam e a aba Promoções.\n• Depois da contagem, toque em \"Reenviar código\".\n• Se apareceu \"Não conseguimos vincular sua conta à escola\", você entrou com um e-mail diferente do convite: saia e entre com o e-mail que recebeu o convite.",
      "options": [
        {
          "label": "Ver o passo a passo",
          "next": "ajuda_entrar",
          "href": "/treinamento#entrar-convite"
        },
        {
          "label": "Ainda travado: falar com a equipe",
          "next": "ajuda_equipe"
        },
        {
          "label": "Voltar",
          "next": "ajuda"
        }
      ]
    },
    "ajuda_estrutura": {
      "message": "Se a sua escola usa o School, a estrutura vem da Secretaria: turma ou disciplina faltando só a coordenação inclui, e aparece aqui sozinha depois.\nSe você usa por conta própria, cadastre em Instituições: instituição, período, curso (com a série no nome), turma e disciplina.",
      "options": [
        {
          "label": "Escola com School: conferir",
          "next": "ajuda_estrutura",
          "href": "/treinamento#estrutura-escola"
        },
        {
          "label": "Por conta própria: cadastrar",
          "next": "ajuda_estrutura",
          "href": "/treinamento#estrutura"
        },
        {
          "label": "Ainda travado: falar com a equipe",
          "next": "ajuda_equipe"
        },
        {
          "label": "Voltar",
          "next": "ajuda"
        }
      ]
    },
    "ajuda_conteudo": {
      "message": "Os temas aparecem depois de escolher a disciplina em \"Planejamento escolar (opcional)\".\n• \"Gerar conteúdo sugerido\" só acende com um tema da BNCC ou uma habilidade do ENEM escolhidos. A ementa sozinha não gera conteúdo.\n• \"Sem catálogo BNCC aprovado ainda e sem ementa em tópicos\": confira a disciplina; sem School, cadastre a ementa (um tópico por linha) em Instituições.\n• A geração leva uns 10 segundos por tema.",
      "options": [
        {
          "label": "Ver o passo a passo",
          "next": "ajuda_conteudo",
          "href": "/treinamento#planejar-aula"
        },
        {
          "label": "Ainda travado: falar com a equipe",
          "next": "ajuda_equipe"
        },
        {
          "label": "Voltar",
          "next": "ajuda"
        }
      ]
    },
    "ajuda_planejar": {
      "message": "Caminho: Dia a Dia › Planejar Nova Aula. Escolha a disciplina e os temas, gere o conteúdo sugerido, preencha a data e a turma, revise as 4 estações (1 · Acolhida, 2 · Conteúdo, 3 · Dinâmica, 4 · Fechamento) e toque em \"Salvar e colocar na agenda\".\nSe o botão \"Planejar Nova Aula\" não aparece, a sua conta está no plano gratuito, em que o Dia a Dia é só consulta.",
      "options": [
        {
          "label": "Ver o passo a passo",
          "next": "ajuda_planejar",
          "href": "/treinamento#planejar-aula"
        },
        {
          "label": "Ver planos",
          "next": "planos"
        },
        {
          "label": "Ainda travado: falar com a equipe",
          "next": "ajuda_equipe"
        },
        {
          "label": "Voltar",
          "next": "ajuda"
        }
      ]
    },
    "ajuda_apresentacao": {
      "message": "No Dia a Dia, toque em \"Apresentação\" no cartão da aula. No Desafio, use \"Apresentação desta aula\" na Mesa da aula.\n• N abre e fecha as notas do professor. Feche antes de projetar.\n• F ou \"Tela cheia\" abre a projeção; \"Baixar PDF\" sai com um slide por página.\n• A apresentação usa a última versão salva do plano.\n• Se aparecer \"Gerando o conteúdo sugerido…\", espere uns segundos: os slides se completam sozinhos.",
      "options": [
        {
          "label": "Ver o passo a passo",
          "next": "ajuda_apresentacao",
          "href": "/treinamento#apresentar-aula"
        },
        {
          "label": "Ainda travado: falar com a equipe",
          "next": "ajuda_equipe"
        },
        {
          "label": "Voltar",
          "next": "ajuda"
        }
      ]
    },
    "ajuda_quadro": {
      "message": "Os cards só andam quando a aula está registrada e em execução.\n• No Dia a Dia: \"Iniciar Aula\". No Desafio: organize em aulas e toque em \"Marcar aula em execução\".\n• Cada movimento pede uma frase em \"Observação de implementação\" e \"Confirmar movimentação\".\n• No Desafio, \"Pronto\" só libera depois de \"Registrar e concluir aula\" (o relato no diário de bordo).",
      "options": [
        {
          "label": "Dia a Dia: conduzir a aula",
          "next": "ajuda_quadro",
          "href": "/treinamento#conduzir-aula"
        },
        {
          "label": "Desafio: conduzir e fechar o diário",
          "next": "ajuda_quadro",
          "href": "/treinamento#conduzir-desafio"
        },
        {
          "label": "Ainda travado: falar com a equipe",
          "next": "ajuda_equipe"
        },
        {
          "label": "Voltar",
          "next": "ajuda"
        }
      ]
    },
    "ajuda_aulas": {
      "message": "Na Mesa do Desafio, toque em \"Organizar em aulas\".\n• \"Montar aulas\" distribui só os cards que ainda não têm aula.\n• Para uma aula a mais, use \"+ Outra aula\" e marque os cards que a turma vai retomar.\n• \"Prosseguimento\" continua o quadro de onde parou; \"Começar do início\" zera para aquela turma.\n• Erro de horário: já existe uma aula sua no mesmo dia, turma e turno. Mude um deles.",
      "options": [
        {
          "label": "Ver o passo a passo",
          "next": "ajuda_aulas",
          "href": "/treinamento#organizar-aulas"
        },
        {
          "label": "Ainda travado: falar com a equipe",
          "next": "ajuda_equipe"
        },
        {
          "label": "Voltar",
          "next": "ajuda"
        }
      ]
    },
    "ajuda_desafio": {
      "message": "\"Estruturar com a inove4us\" leva cerca de 1 minuto. Não feche a página.\n• Se der erro, toque de novo: o texto continua lá.\n• Se nenhum dos três caminhos servir, volte à Estruturação e acrescente um detalhe no \"Complemento opcional\" (usa mais 1 desafio).\n• Sem desafios no saldo, a estruturação fica bloqueada até escolher um plano.",
      "options": [
        {
          "label": "Ver o passo a passo",
          "next": "ajuda_desafio",
          "href": "/treinamento#criar-desafio"
        },
        {
          "label": "Ver planos",
          "next": "planos"
        },
        {
          "label": "Ainda travado: falar com a equipe",
          "next": "ajuda_equipe"
        },
        {
          "label": "Voltar",
          "next": "ajuda"
        }
      ]
    },
    "ajuda_equipe": {
      "message": "Escreva no campo acima, com o tipo \"Preciso de ajuda\":\n1. o que você estava tentando fazer;\n2. em que tela;\n3. o que apareceu (se puder, copie a mensagem).\nA resposta da equipe inove4us aparece no topo da sua Mesa, em \"Da equipe inove4us\".",
      "options": [
        {
          "label": "Voltar à ajuda",
          "next": "ajuda"
        },
        {
          "label": "Voltar ao início",
          "next": "inicio"
        }
      ]
    },
    "dia_a_dia": {
      "message": "O Dia a Dia é a aula curricular de ~50 min. Você escolhe o tema oficial (BNCC, ENEM) ou da ementa, gera o conteúdo sugerido, revisa as 4 estações e salva na agenda. Na aula, projeta a apresentação e move as estações no quadro (Para Fazer → Fazendo → Pronto).",
      "options": [
        {
          "label": "O que são as 4 estações?",
          "next": "dia_estacoes"
        },
        {
          "label": "De onde vem o conteúdo da aula?",
          "next": "dia_conteudo"
        },
        {
          "label": "Como projetar a aula?",
          "next": "ajuda_apresentacao"
        },
        {
          "label": "Abrir o Dia a Dia",
          "next": "dia_a_dia",
          "href": "/dia-a-dia"
        },
        {
          "label": "Voltar ao início",
          "next": "inicio"
        }
      ]
    },
    "dia_estacoes": {
      "message": "As 4 estações do ciclo, como aparecem na tela:\n1 · Acolhida: conectar o grupo e lembrar a meta do dia.\n2 · Conteúdo: o núcleo da aula; já vem com o conteúdo sugerido.\n3 · Dinâmica: a metodologia, escolhida no catálogo (o roteiro passo a passo aparece abaixo).\n4 · Fechamento: checkout rápido do que consolidar e levar para a próxima aula.",
      "options": [
        {
          "label": "Planejar uma aula agora",
          "next": "dia_estacoes",
          "href": "/dia-a-dia/nova"
        },
        {
          "label": "Ver o passo a passo",
          "next": "dia_estacoes",
          "href": "/treinamento#planejar-aula"
        },
        {
          "label": "Voltar ao Dia a Dia",
          "next": "dia_a_dia"
        }
      ]
    },
    "dia_conteudo": {
      "message": "O conteúdo sugerido sai do tema oficial: BNCC ou ENEM, para o ano da turma. Traz pontos-chave, vocabulário, um equívoco comum, uma analogia, a pergunta de abertura, as perguntas prováveis da turma e o material.\nCada tema é gerado uma única vez e fica guardado: o próximo professor com o mesmo tema e ano recebe na hora, sem custo. A ementa entra como tema da aula, mas não gera conteúdo.",
      "options": [
        {
          "label": "Ver o passo a passo",
          "next": "dia_conteudo",
          "href": "/treinamento#planejar-aula"
        },
        {
          "label": "Voltar ao Dia a Dia",
          "next": "dia_a_dia"
        }
      ]
    },
    "desafios": {
      "message": "No Desafio, você conta o problema real da turma. A inove4us organiza causas e hipóteses, oferece três caminhos e gera o plano em cards. Depois você organiza os cards em aulas, adapta para inclusão (PEI) quando precisar e registra cada aula no diário de bordo.",
      "options": [
        {
          "label": "Como escrever um bom problema?",
          "next": "desafio_escrever"
        },
        {
          "label": "Organizar em aulas",
          "next": "ajuda_aulas"
        },
        {
          "label": "Adaptar um card (PEI)",
          "next": "desafio_pei"
        },
        {
          "label": "A geração usa crédito?",
          "next": "desafio_credito"
        },
        {
          "label": "Criar um desafio",
          "next": "desafios",
          "href": "/desafio"
        },
        {
          "label": "Voltar ao início",
          "next": "inicio"
        }
      ]
    },
    "desafio_escrever": {
      "message": "Conte a situação com as suas palavras: quem é a turma, o que acontece e o que você quer que ela consiga. Não precisa colar o plano de aulas. Se quiser ver um modelo, toque em \"Usar exemplo\" na Etapa 1. Objetivo, curso, duração e contexto ajudam, mas são opcionais.",
      "options": [
        {
          "label": "Ver o passo a passo",
          "next": "desafio_escrever",
          "href": "/treinamento#criar-desafio"
        },
        {
          "label": "Criar um desafio",
          "next": "desafio_escrever",
          "href": "/desafio"
        },
        {
          "label": "Voltar a Desafios",
          "next": "desafios"
        }
      ]
    },
    "desafio_pei": {
      "message": "No card, toque no ícone de quebra-cabeça, escolha o perfil (TEA, TDAH, Altas Habilidades, deficiências, Dislexia…) e, se quiser, o nome do aluno. O card adaptado aparece logo abaixo do original. O nome do aluno nunca aparece nos slides projetados.",
      "options": [
        {
          "label": "Ver o passo a passo",
          "next": "desafio_pei",
          "href": "/treinamento#pei"
        },
        {
          "label": "Voltar a Desafios",
          "next": "desafios"
        }
      ]
    },
    "desafio_credito": {
      "message": "Sim. Cada estruturação de desafio usa 1 crédito, e o \"Complemento opcional\" usa mais 1. O saldo aparece no topo da Mesa. O conteúdo sugerido do Dia a Dia é gerado uma vez por tema e reaproveitado por todos.",
      "options": [
        {
          "label": "Ver planos e créditos",
          "next": "planos"
        },
        {
          "label": "Voltar a Desafios",
          "next": "desafios"
        }
      ]
    },
    "cadastro": {
      "message": "Há dois jeitos de usar o inove4us:\n• Escola com School: você entra pelo convite da escola, e turmas, disciplinas e recados da coordenação já chegam prontos.\n• Por conta própria: você cria a conta e, se quiser, cadastra a sua estrutura em Instituições.",
      "options": [
        {
          "label": "Entrar pelo convite da escola",
          "next": "cadastro",
          "href": "/treinamento#entrar-convite"
        },
        {
          "label": "Cadastrar minha estrutura",
          "next": "cadastro",
          "href": "/treinamento#estrutura"
        },
        {
          "label": "Abrir Instituições",
          "next": "cadastro",
          "href": "/instituicoes"
        },
        {
          "label": "Voltar ao início",
          "next": "inicio"
        }
      ]
    },
    "planos": {
      "message": "No plano gratuito você começa com {{FREEMIUM_DESAFIOS}} desafio (crédito de IA). O Dia a Dia fica liberado para navegação; o registro de aulas exige plano Profissional, Mentor ou pacote avulso. Contas da escola (School) seguem o plano da escola.",
      "options": [
        {
          "label": "Limites do plano grátis",
          "next": "planos_limites"
        },
        {
          "label": "Como assinar / comprar créditos?",
          "next": "planos_assinar"
        },
        {
          "label": "Renovação e cancelamento",
          "next": "planos_cancelar"
        },
        {
          "label": "Voltar ao início",
          "next": "inicio"
        }
      ]
    },
    "planos_limites": {
      "message": "Gratuito: {{FREEMIUM_DESAFIOS}} crédito de desafio. Registro no Dia a Dia não está incluso, só navegação. Quando o crédito acaba, a estruturação com IA fica bloqueada até você escolher um plano ou pacote.",
      "options": [
        {
          "label": "Como assinar?",
          "next": "planos_assinar"
        },
        {
          "label": "Voltar a Planos",
          "next": "planos"
        },
        {
          "label": "Voltar ao início",
          "next": "inicio"
        }
      ]
    },
    "planos_assinar": {
      "message": "Use o botão Ver planos (no topo ou quando os créditos acabam). Você escolhe o plano no Action Hub e paga com Mercado Pago (cartão e demais meios disponíveis no checkout). Profissional R$ 24,90 · Mentor R$ 49,90 · pacote avulso de 3 desafios.",
      "options": [
        {
          "label": "Abrir planos (upgrade)",
          "next": "planos_assinar",
          "action": "open_upgrade"
        },
        {
          "label": "Voltar a Planos",
          "next": "planos"
        },
        {
          "label": "Voltar ao início",
          "next": "inicio"
        }
      ]
    },
    "planos_cancelar": {
      "message": "Assinaturas e cobranças ficam no Action Hub / Mercado Pago. Para alterar ou cancelar, use o fluxo de planos/conta do Hub ou o suporte indicado na página de pagamento. Pacotes avulsos de créditos não renovam automaticamente.",
      "options": [
        {
          "label": "Voltar a Planos",
          "next": "planos"
        },
        {
          "label": "Voltar ao início",
          "next": "inicio"
        }
      ]
    }
  }
}


def build_fallback_tree(
    *,
    aulas_mes: int = 0,
    desafios_gratis: int = 1,
) -> dict[str, Any]:
    """Árvore completa usada como plano B e como conteúdo inicial até o Hub publicar."""
    out = copy.deepcopy(_TREE_BASE)
    dia_gratis = aulas_mes > 0
    school = " Contas da escola (School) seguem o plano da escola."
    if dia_gratis:
        planos_msg = (
            f"No plano gratuito: até {aulas_mes} aulas do Dia a Dia por mês e "
            f"{desafios_gratis} desafio ativo (crédito de IA). "
            "Para mais liberdade, veja Profissional, Mentor ou pacotes avulsos."
            + school
        )
        planos_limites_msg = (
            f"Gratuito: {aulas_mes} aulas do Dia a Dia / mês e "
            f"{desafios_gratis} crédito de desafio. "
            "Quando o crédito acaba, a estruturação com IA fica bloqueada até "
            "você escolher um plano ou pacote."
            + school
        )
        desafio_credito_extra = (
            "Aulas do Dia a Dia usam outro limite (aulas/mês), não esse crédito."
        )
    else:
        planos_msg = (
            f"No plano gratuito você começa com {desafios_gratis} desafio"
            f"{'' if desafios_gratis == 1 else 's'} (crédito de IA). "
            "O Dia a Dia fica liberado para navegação; o registro de aulas exige "
            "plano Profissional, Mentor ou pacote avulso."
            + school
        )
        planos_limites_msg = (
            f"Gratuito: {desafios_gratis} crédito de desafio. "
            "Registro no Dia a Dia não está incluso, só navegação. "
            "Quando o crédito acaba, a estruturação com IA fica bloqueada até "
            "você escolher um plano ou pacote."
            + school
        )
        desafio_credito_extra = (
            "No gratuito, o Dia a Dia é só navegação — o registro de aulas "
            "exige plano ou pacote avulso (não consome crédito de desafio)."
        )

    nodes = out["nodes"]
    nodes["planos"]["message"] = planos_msg
    nodes["planos_limites"]["message"] = planos_limites_msg
    nodes["desafio_credito"]["message"] = (
        f"Sim. Cada estruturação de desafio usa 1 crédito, "
        f"e o \"Complemento opcional\" usa mais 1. "
        f"No plano gratuito você começa com {desafios_gratis} desafio"
        f"{'' if desafios_gratis == 1 else 's'}. "
        f"{desafio_credito_extra} "
        f"O conteúdo sugerido do Dia a Dia é gerado uma vez por tema e reaproveitado por todos."
    )
    return out


def normalize_tree_payload(raw: object, *, aulas_mes: int, desafios_gratis: int) -> dict[str, Any] | None:
    """Valida JSON do Hub; devolve None se inválido."""
    if not isinstance(raw, dict):
        return None
    nodes = raw.get("nodes")
    root_id = str(raw.get("root_id") or "").strip()
    if not isinstance(nodes, dict) or not root_id or root_id not in nodes:
        return None
    out = {
        "avatar_name": str(raw.get("avatar_name") or "Nina").strip()[:40] or "Nina",
        "avatar_tagline": str(raw.get("avatar_tagline") or "Guia do inovador").strip()[:80],
        "avatar_candidates": raw.get("avatar_candidates")
        if isinstance(raw.get("avatar_candidates"), list)
        else ["Nina"],
        "root_id": root_id,
        "nodes": {},
        "source": "hub",
    }
    for nid, node in nodes.items():
        if not isinstance(node, dict):
            continue
        msg = str(node.get("message") or "")
        msg = msg.replace("{{FREEMIUM_AULAS}}", str(aulas_mes))
        msg = msg.replace("{{FREEMIUM_DESAFIOS}}", str(desafios_gratis))
        options = []
        for opt in node.get("options") or []:
            if not isinstance(opt, dict):
                continue
            label = str(opt.get("label") or "").strip()
            nxt = str(opt.get("next") or "").strip()
            if not label:
                continue
            item: dict[str, Any] = {"label": label[:120]}
            if nxt:
                item["next"] = nxt
            href = str(opt.get("href") or "").strip()
            if href.startswith("/"):
                item["href"] = href[:200]
            action = str(opt.get("action") or "").strip()
            if action:
                item["action"] = action[:64]
            options.append(item)
        out["nodes"][str(nid)] = {"message": msg[:2000], "options": options}
    if root_id not in out["nodes"]:
        return None
    return _overlay_freemium_plan_copy(out, aulas_mes=aulas_mes, desafios_gratis=desafios_gratis)


def _overlay_freemium_plan_copy(
    tree: dict[str, Any],
    *,
    aulas_mes: int,
    desafios_gratis: int,
) -> dict[str, Any]:
    """
    Quando o freemium não inclui registro no Dia a Dia (aulas_mes=0),
    evita textos do CMS legado do tipo "até 0 aulas".
    """
    if int(aulas_mes) > 0:
        return tree
    fallback = build_fallback_tree(aulas_mes=aulas_mes, desafios_gratis=desafios_gratis)
    nodes = tree.get("nodes")
    fb_nodes = fallback.get("nodes") or {}
    if not isinstance(nodes, dict):
        return tree
    for key in ("planos", "planos_limites", "desafio_credito"):
        fb = fb_nodes.get(key)
        if not isinstance(fb, dict):
            continue
        current = nodes.get(key)
        if not isinstance(current, dict):
            nodes[key] = {
                "message": str(fb.get("message") or "")[:2000],
                "options": list(fb.get("options") or []),
            }
            continue
        current["message"] = str(fb.get("message") or "")[:2000]
    return tree
