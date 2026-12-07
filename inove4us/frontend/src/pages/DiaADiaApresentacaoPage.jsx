import { useEffect, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import SlideDeck, { SlideDeckMensagem, maiuscula } from '../components/SlideDeck'
import { buscarAula, conteudoApresentacao, gerarConteudoApresentacao, obterMetodologia } from '../services/dailyService'

/**
 * Apresentação da aula do Dia a Dia — slides para projetar na turma. O conteúdo vem do vínculo
 * curricular da aula (BNCC / ENEM / ementa): conteúdo sugerido já gerado para aquele tema (cache,
 * compartilhado entre professores) e o texto oficial; o texto salvo no plano tem prioridade.
 * Sem IA: metodologia e conteúdo são retrieval.
 */

const limpar = (t) => String(t || '').replace(/\s+/g, ' ').trim()

function formatDate(iso) {
  const d = String(iso || '').slice(0, 10)
  const [y, m, day] = d.split('-')
  return y && m && day ? `${day}/${m}/${y}` : ''
}

function frases(texto, limite = 260) {
  const t = limpar(texto)
  if (t.length <= limite) return t
  const partes = t.match(/[^.!?]+[.!?]+(\s|$)/g) || [t]
  let out = ''
  for (const p of partes) {
    if ((out + p).length > limite) break
    out += p
  }
  return (out || `${t.slice(0, limite - 1).trimEnd()}…`).trim()
}

const SECOES = [
  ['pontos', /^pontos-chave$/i],
  ['vocabulario', /^vocabul[aá]rio$/i],
  ['equivoco', /^equ[ií]voco comum/i],
  ['analogia', /^analogia/i],
  ['abertura', /^pergunta de abertura$/i],
  ['perguntas', /^perguntas prov[aá]veis/i],
  ['checklist', /^checklist de material$/i],
]

/** Lê o texto montado pelo conteúdo sugerido (roteiro_conteudo_service.montar_texto). */
export function lerConteudo(texto) {
  const blocos = String(texto || '')
    .split(/\n\s*-{3,}\s*\n/)
    .map((b) => b.trim())
    .filter(Boolean)
  return blocos.map((bloco) => {
    const linhas = bloco.split('\n')
    const out = { cabecalho: '', codigo: '', tema: '', bruto: '', pontos: [], vocabulario: [], perguntas: [], checklist: [], equivoco: '', analogia: '', abertura: '' }
    const cabProg = linhas[0]?.match(/^\[PROGRAMA\]\s*(.*)$/i)
    const cab = cabProg ? null : linhas[0]?.match(/^\[(BNCC|ENEM)\]\s*([^\s—-]+)?\s*(?:[—-]\s*(.*))?$/i)
    if (cabProg) {
      out.cabecalho = linhas.shift()
      out.fonte = 'programa'
      out.tema = (cabProg[1] || '').trim()
    } else if (cab) {
      out.cabecalho = linhas.shift()
      out.codigo = (cab[2] || '').trim()
      out.tema = (cab[3] || '').trim()
    }
    let atual = null
    let achou = false
    const livres = []
    for (const raw of linhas) {
      const l = raw.trim()
      if (!l) continue
      const sec = SECOES.find(([, re]) => re.test(l))
      if (sec) {
        atual = sec[0]
        achou = true
        continue
      }
      if (!atual) {
        livres.push(l)
        continue
      }
      const item = l.replace(/^[•\-*]\s*/, '')
      if (atual === 'perguntas') {
        if (l.startsWith('→')) {
          const ult = out.perguntas[out.perguntas.length - 1]
          if (ult) ult.resposta = l.replace(/^→\s*/, '')
        } else out.perguntas.push({ pergunta: item, resposta: '' })
      } else if (['pontos', 'vocabulario', 'checklist'].includes(atual)) {
        out[atual].push(item)
      } else {
        out[atual] = limpar(`${out[atual]} ${item}`)
      }
    }
    out.bruto = achou ? livres.join('\n') : linhas.join('\n').trim()
    out.estruturado = achou
    return out
  })
}

/** Converte um tema do /conteudo-apresentacao no mesmo formato de lerConteudo. */
function blocoDeTema(t) {
  const c = t?.conteudo && typeof t.conteudo === 'object' ? t.conteudo : null
  const lista = (v) => (Array.isArray(v) ? v.map((x) => limpar(x)).filter(Boolean) : [])
  return {
    cabecalho: '',
    codigo: t?.codigo || '',
    tema: t?.tema || '',
    fonte: t?.fonte || '',
    textoOficial: limpar(t?.texto_oficial),
    bruto: c ? '' : limpar(t?.texto_oficial),
    estruturado: Boolean(c),
    pontos: lista(c?.pontos_chave),
    vocabulario: lista(c?.vocabulario),
    checklist: lista(c?.checklist_material),
    perguntas: (Array.isArray(c?.perguntas_alunos) ? c.perguntas_alunos : [])
      .filter((p) => p && p.pergunta)
      .map((p) => ({ pergunta: limpar(p.pergunta), resposta: limpar(p.resposta) })),
    equivoco: limpar(c?.equivoco_comum),
    analogia: limpar(c?.analogia),
    abertura: limpar(c?.pergunta_abertura),
  }
}

function termoCurto(t) {
  const s = limpar(t)
  const corte = s.split(/\s[—–-]\s|:\s/)[0]
  return corte.length <= 40 ? corte : `${corte.slice(0, 38).trimEnd()}…`
}

export function montarSlidesDiaADia(aula, metodologia, temas = []) {
  const titulo = maiuscula(aula.tema_legivel || aula.tema_aula || aula.tema_rotulo || 'Aula do dia')
  const salvos = lerConteudo(aula.conteudo_essencial)
  const doVinculo = (Array.isArray(temas) ? temas : []).map(blocoDeTema).filter((b) => b.estruturado || b.bruto || b.tema)
  // O que o professor salvou no plano vale; o vínculo curricular completa (ou supre, se o plano está vazio).
  const temEstruturaSalva = salvos.some((b) => b.estruturado)
  const chave = (b) => String(b.codigo || b.tema || '').trim().toLowerCase()
  const jaSalvos = new Set(salvos.map(chave).filter(Boolean))
  const faltantes = doVinculo.filter((b) => b.estruturado && chave(b) && !jaSalvos.has(chave(b)))
  const blocos = temEstruturaSalva || !doVinculo.length ? [...salvos, ...faltantes] : doVinculo
  const oficiais = doVinculo.filter((b) => b.textoOficial)
  const dinamica = metodologia?.dinamica || null
  const passos = Array.isArray(dinamica?.passos) ? dinamica.passos : []
  const checklist = blocos.flatMap((b) => b.checklist)
  const primeiro = blocos.find((b) => b.estruturado) || null
  const slides = []

  slides.push({
    tipo: 'capa',
    titulo,
    subtitulo: dinamica?.nome || '',
    meta: [formatDate(aula.data_planejada), aula.turma_nome, aula.habilidade_codigo].filter(Boolean),
    notas: [
      checklist.length ? `Material para separar antes da aula:\n${checklist.map((c) => `• ${c}`).join('\n')}` : '',
      aula.acolhida ? `Acolhida (seu plano): ${limpar(aula.acolhida)}` : '',
    ]
      .filter(Boolean)
      .join('\n\n'),
  })

  if (primeiro?.abertura) {
    slides.push({
      tipo: 'pergunta',
      titulo: 'Para começar',
      corpo: maiuscula(primeiro.abertura),
      grande: true,
      notas: [aula.acolhida ? `Acolhida: ${limpar(aula.acolhida)}` : '', 'Deixe a turma responder antes de explicar.'].filter(Boolean).join('\n\n'),
    })
  }

  const notasOficiais = oficiais
    .map((b) =>
      b.fonte === 'programa'
        ? `Objetivo de “${b.tema}”: ${b.textoOficial}`
        : `${b.fonte === 'enem' ? 'ENEM' : b.fonte === 'ementa' ? 'Ementa' : 'BNCC'}${b.codigo ? ` ${b.codigo}` : ''}: ${b.textoOficial}`,
    )
    .join('\n\n')
  if (limpar(aula.objetivo_aprendizagem)) {
    slides.push({
      tipo: 'pergunta',
      titulo: 'Hoje vamos aprender',
      corpo: maiuscula(frases(aula.objetivo_aprendizagem, 280)),
      notas: [
        limpar(aula.objetivo_aprendizagem).length > 280 ? `Objetivo completo: ${limpar(aula.objetivo_aprendizagem)}` : '',
        notasOficiais,
      ]
        .filter(Boolean)
        .join('\n\n'),
    })
  } else if (doVinculo.length) {
    // Sem objetivo escrito: o tema do vínculo curricular abre a aula.
    const nomes = doVinculo.map((b) => maiuscula(b.tema || b.codigo)).filter(Boolean)
    slides.push({
      tipo: nomes.length > 1 ? 'lista' : 'pergunta',
      rotulo: 'Hoje vamos estudar',
      titulo: nomes.length > 1 ? 'Os temas da aula' : 'Hoje vamos estudar',
      corpo: nomes[0] || titulo,
      grande: true,
      itens: nomes,
      notas: notasOficiais,
    })
  }

  blocos.forEach((b) => {
    const rotulo = [b.codigo, b.tema].filter(Boolean).join(' · ') || titulo
    if (!b.estruturado) {
      if (!limpar(b.bruto)) return
      // Tópico da ementa sem texto além do próprio nome já aparece em "Os temas da aula".
      if (b.fonte === 'ementa' && limpar(b.bruto) === limpar(b.tema) && !limpar(aula.objetivo_aprendizagem)) return
      slides.push({
        tipo: 'pergunta',
        titulo:
          b.fonte === 'programa'
            ? b.tema || 'Tópico do programa'
            : b.fonte === 'ementa'
              ? 'Da ementa'
              : b.codigo
                ? `${b.fonte === 'enem' ? 'Habilidade ENEM' : 'Habilidade BNCC'} ${b.codigo}`
                : 'Conteúdo de hoje',
        corpo: maiuscula(frases(b.bruto, 300)),
        notas: b.bruto,
      })
      return
    }
    if (b.analogia) {
      slides.push({ tipo: 'pergunta', titulo: 'Pense assim', corpo: maiuscula(b.analogia), notas: '' })
    }
    if (b.pontos.length) {
      slides.push({
        tipo: 'lista',
        rotulo,
        titulo: 'O essencial',
        itens: b.pontos.slice(0, 6).map(maiuscula),
        notas: b.perguntas.length
          ? `Perguntas que a turma costuma fazer:\n${b.perguntas
              .map((p) => `• ${p.pergunta}${p.resposta ? `\n  → ${p.resposta}` : ''}`)
              .join('\n')}`
          : '',
      })
    }
    if (b.vocabulario.length) {
      slides.push({
        tipo: 'termos',
        rotulo,
        titulo: 'Palavras-chave',
        itens: b.vocabulario.slice(0, 8).map(termoCurto),
        notas: b.vocabulario.some((v) => termoCurto(v) !== limpar(v)) ? b.vocabulario.map((v) => `• ${v}`).join('\n') : '',
      })
    }
    if (b.equivoco) {
      slides.push({ tipo: 'atencao', titulo: 'Cuidado com esta confusão', corpo: maiuscula(b.equivoco), notas: '' })
    }
  })

  if (passos.length) {
    let acc = 0
    const temMin = passos.some((p) => Number(p.duracao_minutos) > 0)
    const aee = metodologia?.aee?.passos_adaptados
    const regra = dinamica?.escola_override?.mensagem || dinamica?.escola_override?.diretriz_customizada || ''
    slides.push({
      tipo: 'roteiro',
      titulo: dinamica.nome || 'Como vamos trabalhar',
      subtitulo: dinamica.nome ? 'Como vamos trabalhar' : '',
      itens: passos.map((p, i) => {
        const min = Number(p.duracao_minutos) || 0
        const it = { titulo: p.titulo || `Etapa ${i + 1}`, minutos: temMin ? min || 5 : 0, inicio: acc }
        acc += temMin ? min || 5 : 0
        return it
      }),
      notas: [regra ? `Regra da escola: ${regra}` : '', aee ? `Adaptação AEE (card da turma):\n${aee}` : ''].filter(Boolean).join('\n\n'),
    })
    passos.forEach((p, i) => {
      slides.push({
        tipo: 'card',
        rotuloMomento: 'Passo',
        numero: i + 1,
        de: passos.length,
        titulo: p.titulo || `Etapa ${i + 1}`,
        minutos: Number(p.duracao_minutos) || 0,
        fazer: maiuscula(p.objetivo || frases(p.como_executar, 220)),
        objetivo: '',
        notas: [
          p.como_executar ? `Como executar: ${limpar(p.como_executar)}` : '',
          p.dica_de_facilitacao ? `Facilitação: ${limpar(p.dica_de_facilitacao)}` : '',
          i === 0 && primeiro?.analogia ? `Neste tema: ${primeiro.analogia}` : '',
        ]
          .filter(Boolean)
          .join('\n\n'),
      })
    })
  }

  const fech = String(aula.fechamento_checkout || '')
    .split('\n')
    .map((l) => l.replace(/^[•\-*\d.)\s]+/, '').trim())
    .filter(Boolean)
  const fechCurto = fech.length >= 2 && fech.length <= 5 && fech.every((l) => l.length <= 90)
  if (fech.length && !fechCurto) {
    slides.push({ tipo: 'pergunta', titulo: 'Para fechar', corpo: maiuscula(frases(fech.join(' '), 280)), notas: limpar(aula.fechamento_checkout) })
  } else {
    slides.push({
      tipo: 'fechamento',
      titulo: 'Antes de sair',
      itens: fechCurto ? fech : ['Hoje aprendi…', 'Ainda tenho dúvida em…', 'Um exemplo do dia a dia…'],
      notas: fechCurto ? '' : 'Cada estudante completa as frases no caderno ou num papel de saída.',
    })
  }

  const semConteudo = doVinculo.filter((b) => !b.estruturado && b.fonte !== 'ementa').map((b) => b.codigo || b.tema).filter(Boolean)
  return {
    slides,
    titulo,
    vazio: blocos.length === 0 && !passos.length && !limpar(aula.objetivo_aprendizagem),
    semConteudo: temEstruturaSalva ? [] : semConteudo,
  }
}

export default function DiaADiaApresentacaoPage() {
  const { id } = useParams()
  const [aula, setAula] = useState(null)
  const [metodologia, setMetodologia] = useState(null)
  const [temas, setTemas] = useState([])
  const [gerando, setGerando] = useState([])
  const [avisoGeracao, setAvisoGeracao] = useState('')
  const [erro, setErro] = useState('')

  useEffect(() => {
    let cancel = false
    buscarAula(id)
      .then(async (res) => {
        const a = res?.aula || res
        const [met, cont] = await Promise.all([
          a?.dinamica_ativa_id
            ? obterMetodologia({ id: a.dinamica_ativa_id, turmaNome: a.turma_nome }).catch(() => null)
            : Promise.resolve(null),
          conteudoApresentacao(id).catch(() => null),
        ])
        if (!cancel) {
          setMetodologia(met)
          setTemas(Array.isArray(cont?.temas) ? cont.temas : [])
          setAula(a)
        }
      })
      .catch((err) => {
        if (!cancel) setErro(err?.status === 404 ? 'Esta aula não foi encontrada.' : err?.message || 'Não foi possível carregar a aula.')
      })
    return () => {
      cancel = true
    }
  }, [id])

  // Códigos oficiais sem conteúdo sugerido: gera uma vez (fica no cache para todos) e remonta os slides.
  useEffect(() => {
    const faltam = (temas || []).filter(
      (t) => ((t.fonte === 'bncc' || t.fonte === 'enem') && t.codigo) || (t.fonte === 'programa' && t.tema),
    ).filter((t) => !t.conteudo && !t.erro)
    if (!aula || !faltam.length || gerando.length) return
    let cancel = false
    setGerando(faltam.map((t) => t.codigo || t.tema))
    setAvisoGeracao('')
    gerarConteudoApresentacao(id)
      .then((res) => {
        if (cancel) return
        const novos = Array.isArray(res?.temas) ? res.temas : []
        if (novos.length) setTemas(novos)
        const semCredito = novos.filter((t) => t.erro === 'sem_credito').map((t) => t.codigo || t.tema)
        const falhou = novos.filter((t) => t.erro && t.erro !== 'sem_credito').map((t) => t.codigo || t.tema)
        if (semCredito.length) setAvisoGeracao(`Sem créditos de IA para gerar o conteúdo de ${semCredito.join(', ')} — os slides usam o texto oficial.`)
        else if (falhou.length) setAvisoGeracao(`Não foi possível gerar o conteúdo de ${falhou.join(', ')} agora — os slides usam o texto oficial. Abra de novo em instantes.`)
      })
      .catch(() => {
        if (!cancel) {
          setTemas((prev) => prev.map((t) => (t.conteudo ? t : { ...t, erro: t.erro || 'falha' })))
          setAvisoGeracao('Não foi possível gerar o conteúdo sugerido agora — os slides usam o texto oficial.')
        }
      })
      .finally(() => {
        if (!cancel) setGerando([])
      })
    return () => {
      cancel = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- dispara quando chegam temas sem conteúdo
  }, [aula, temas])

  const montado = useMemo(() => (aula ? montarSlidesDiaADia(aula, metodologia, temas) : null), [aula, metodologia, temas])

  useEffect(() => {
    if (montado) document.title = `${montado.titulo} · inove4us`
  }, [montado])

  const voltar = { voltarPara: `/dia-a-dia/${id}`, voltarRotulo: 'Voltar ao plano da aula' }
  if (erro) return <SlideDeckMensagem voltarPara="/dia-a-dia" voltarRotulo="Voltar ao Dia a Dia">{erro}</SlideDeckMensagem>
  if (!montado) return <p className="px-4 py-16 text-center text-bordo-soft">Montando a apresentação…</p>
  return (
    <SlideDeck
      slides={montado.slides}
      {...voltar}
      aviso={
        montado.vazio
          ? 'Esta aula ainda não tem tema (BNCC, ENEM ou ementa) nem metodologia — vincule no plano para gerar os slides.'
          : gerando.length
            ? `Gerando o conteúdo sugerido de ${gerando.join(', ')}… (cerca de 10 s por tema). Os slides se completam sozinhos.`
            : avisoGeracao
              ? avisoGeracao
              : ''
      }
    />
  )
}
