"""168 — falso positivo do retry, vazamento real e pós < 1s."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from wizard_qualidade import (  # noqa: E402
    CorpusIndex,
    aplicar_barreira_final_payload,
    avaliar_qualidade,
    forcar_ancoragem_payload,
    vaza_contra_corpus,
)

# Corpus prod dump (31 linhas → ~93 textos) se disponível; senão subset local.
_DUMP = Path(r"C:\Temp\prompt168_corpus_stats.json")
REF_RECANTO = (
    "Na Escola Recanto, 8º ano do Fundamental II, turno Manhã, "
    "alunos usam smartphones ou notebooks para fins não acadêmicos durante a aula."
)
REF_ABSENTEISMO = (
    "Alunos faltam às aulas frequentemente. Percepção de que o conteúdo "
    "da aula apenas replica as leituras obrigatórias de forma monótona."
)

# Casos do perfil 167 — eram flagged com SequenceMatcher ~0.40–0.49 (FALSO POSITIVO).
FP_MEDIO = {
    "problema": (
        "Na escola municipal, a turma do 9º ano está com dificuldade para conectar "
        "conteúdo de ciências com o cotidiano. Quero que investiguem o descarte "
        "incorreto de lixo reciclável nos corredores e na cantina."
    ),
    "hipoteses": [
        "Se a turma mapear o descarte nos corredores e entrevistar a limpeza, "
        "ela conecta ciências ao cotidiano e entrega um plano à coordenação.",
        "Com papéis claros e coleta de evidências na cantina, alunos passivos "
        "passam a argumentar com dados sobre reciclagem.",
        "Uma sequência curta em sala com apresentação final engaja a turma "
        "sem depender de laboratório.",
    ],
    "causas": [
        "O conteúdo de ciências permanece abstrato e desligado do lixo da escola.",
        "Alunos passivos não têm papéis concretos em atividades teóricas.",
        "Falta tempo de laboratório e a sequência precisa caber em sala.",
    ],
}
FP_LONGO = {
    "problema": (
        "Projeto interdisciplinar de um semestre: a turma investigará a presença "
        "e o ciclo do Aedes aegypti no entorno da escola, com foco em prevenção "
        "da dengue. Turma de 32 alunos no 1º ano EM."
    ),
    "hipoteses": [
        "Se conduzir investigação e mapeamento do Aedes no entorno da escola, "
        "a turma articula biologia e comunicação na campanha preventiva.",
        "Com entregas intermediárias e papéis claros, alunos com dificuldade "
        "oral participam da prototipagem e da exposição final.",
        "A campanha baseada em evidências do pátio reduz o tom de medo.",
    ],
    "causas": [
        "Falta de investigação prolongada com entregas intermediárias avaliáveis.",
        "Heterogeneidade de leitura e participação oral na turma de 32 alunos.",
        "Risco de transformar o semestre em exposição teórica sobre dengue.",
    ],
}


def _load_corpus() -> CorpusIndex:
    texts = [REF_RECANTO, REF_ABSENTEISMO]
    if _DUMP.exists():
        rows = json.loads(_DUMP.read_text(encoding="utf-8")).get("rows") or []
        from wizard_qualidade import corpus_textos_de_refs

        texts = corpus_textos_de_refs(rows)
    return CorpusIndex.from_texts(texts)


CORPUS = _load_corpus()


def _assert_fp(cen: dict) -> None:
    q = avaliar_qualidade(
        problema=cen["problema"],
        trecho_relato_usado=cen["problema"][:140],
        textos_hipoteses=cen["hipoteses"],
        textos_causas=cen["causas"],
        refs_no_prompt=[],
        n_causas_ia=3,
        corpus_refs=CORPUS,
    )
    assert q["possivel_vazamento"] is False, q
    assert q["precisa_retry"] is False, q
    for t in cen["hipoteses"] + cen["causas"]:
        assert vaza_contra_corpus(t, CORPUS, cen["problema"])[0] is False, t[:80]


_assert_fp(FP_MEDIO)
_assert_fp(FP_LONGO)

# Vazamento real: cópia de desc_prob / texto da base
relato = (
    "Sou professora na Escola Municipal Vale Verde. Projeto no córrego do Sabiá "
    "com o 6º ano B e prazo no concurso municipal."
)
assert vaza_contra_corpus(REF_RECANTO, CORPUS, relato)[0] is True
assert vaza_contra_corpus(REF_ABSENTEISMO, CORPUS, relato)[0] is True

payload = {
    "causas_raiz": [
        {"titulo": "Vazou", "descricao": REF_ABSENTEISMO, "origem": "ia_relato"},
        {
            "titulo": "Ok",
            "descricao": "O córrego do Sabiá pede diagnóstico com o 6º ano B na Vale Verde.",
            "origem": "ia_relato",
        },
        {
            "titulo": "Ok2",
            "descricao": "O concurso municipal exige evidências do 6º ano B até o prazo.",
            "origem": "ia_relato",
        },
    ],
    "caminhos": [
        {
            "metodologia": "Diagnóstico",
            "hipotese_teste": REF_RECANTO,
            "resumo": "ok",
        }
    ],
    "qualidade": {},
}
bloqueado = aplicar_barreira_final_payload(
    payload, problema=relato, contexto="", corpus_refs=CORPUS
)
assert (bloqueado.get("qualidade") or {}).get("barreira_final_bloqueios", 0) >= 1
blob = " ".join(
    f"{c.get('titulo')} {c.get('descricao')}".lower()
    for c in bloqueado["causas_raiz"]
)
assert "faltam" not in blob
assert "recanto" not in (bloqueado["caminhos"][0]["hipotese_teste"] or "").lower()

# Pós-processamento de caso longo < 1s (mesmo corpus prod)
t0 = time.perf_counter()
for _ in range(3):
    q = avaliar_qualidade(
        problema=FP_LONGO["problema"],
        trecho_relato_usado=FP_LONGO["problema"][:140],
        textos_hipoteses=FP_LONGO["hipoteses"],
        textos_causas=FP_LONGO["causas"],
        refs_no_prompt=[],
        n_causas_ia=3,
        corpus_refs=CORPUS,
    )
    pl = {
        "causas_raiz": [
            {"titulo": f"C{i}", "descricao": c, "origem": "ia_relato"}
            for i, c in enumerate(FP_LONGO["causas"])
        ],
        "caminhos": [
            {
                "metodologia": f"M{i}",
                "hipotese_teste": h,
                "resumo": h[:60],
                "por_que_usar": h[:40],
                "dinamica_sala": "grupos",
                "inspiracao_caso": "",
                "trecho_relato_usado": FP_LONGO["problema"][:80],
            }
            for i, h in enumerate(FP_LONGO["hipoteses"])
        ],
        "qualidade": dict(q),
    }
    pl = forcar_ancoragem_payload(
        pl, problema=FP_LONGO["problema"], contexto="", corpus_refs=CORPUS
    )
    pl = aplicar_barreira_final_payload(
        pl, problema=FP_LONGO["problema"], contexto="", corpus_refs=CORPUS
    )
elapsed = time.perf_counter() - t0
avg = elapsed / 3
assert avg < 1.0, f"pós-processamento médio {avg:.3f}s >= 1s"

print(f"OK test_wizard_168_perf_antivazamento avg_post={avg:.4f}s corpus_n={len(CORPUS)}")
