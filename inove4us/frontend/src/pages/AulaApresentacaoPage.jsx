import { useEffect, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import SlideDeck, { SlideDeckMensagem, maiuscula } from '../components/SlideDeck'
import { api } from '../lib/api'

/**
 * Apresentação da aula — slides para projetar na turma, montados a partir dos cards da aula
 * (o que a turma faz em cada card + objetivo). Sem IA. Notas do professor (como fazer e
 * adaptações PEI) ficam num painel só dele, fechado por padrão. "Baixar PDF" usa a impressão.
 */

const TURNO_LABEL = { manha: 'Manhã', tarde: 'Tarde', noite: 'Noite' }

const limpar = (t) => String(t || '').replace(/\s+/g, ' ').trim()

function formatDate(iso) {
  const d = String(iso || '').slice(0, 10)
  const [y, m, day] = d.split('-')
  return y && m && day ? `${day}/${m}/${y}` : ''
}

function nomeCurto(problema, missao, titulo) {
  for (const f of [problema, missao, titulo].map(limpar).filter(Boolean)) {
    const m = f.slice(0, 260).match(/[“"]([^”"]{6,80})[”"]/)
    if (m) return m[1].trim()
  }
  const base = limpar(problema) || limpar(titulo).replace(/^miss[aã]o:\s*/i, '')
  if (!base) return 'Aula'
  let frase = (base.match(/^(.{20,}?[.!?])(\s|$)/) || [])[1] || base
  if (frase.length > 80) {
    const corte = frase.slice(0, 80)
    const u = corte.lastIndexOf(' ')
    frase = `${(u > 40 ? corte.slice(0, u) : corte).replace(/[\s,;:–-]+$/, '')}…`
  }
  return frase.charAt(0).toUpperCase() + frase.slice(1)
}

function primeiraFrase(texto, limite = 220) {
  const t = limpar(texto)
  const f = (t.match(/^(.{30,}?[.!?])(\s|$)/) || [])[1] || t
  return f.length > limite ? `${f.slice(0, limite - 1).trimEnd()}…` : f
}

function aulaIdsDoCard(card) {
  return (card?.estados || []).map((st) => String(st?.id_evento))
}

function ehPei(card) {
  return Boolean(
    (card?.parent_card_id != null && String(card.parent_card_id).trim() !== '') ||
      card?.perfil_inclusao,
  )
}

function montarSlides({ data, aulaId }) {
  const desafio = data?.desafio || {}
  const pd = desafio.plan_data && typeof desafio.plan_data === 'object' ? desafio.plan_data : {}
  const plan = pd.plano || pd.plano_eduscrum || pd
  const missao = String(plan?.missao || desafio?.meta_json?.missao || '')
  const problema = String(desafio.problema || plan?.problema || '')
  const hipotese = String(desafio.hipotese || plan?.hipotese || '')
  const papeis = plan?.papeis || {}
  const todas = [...(data?.aulas_por_executar || []), ...(data?.aulas_executadas || [])].sort((a, b) =>
    String(a.data_evento || '').localeCompare(String(b.data_evento || '')),
  )
  const aula = todas.find((a) => String(a.id_evento) === String(aulaId)) || null
  const numero = aula ? todas.indexOf(aula) + 1 : 0
  const cardsTodos = Array.isArray(data?.cards) ? data.cards : []
  const daAula = cardsTodos.filter((c) => aulaIdsDoCard(c).includes(String(aulaId)))
  const principais = daAula.filter((c) => !ehPei(c))
  const pei = daAula.filter((c) => ehPei(c))

  const escopoDe = (card) => {
    const st = (card.estados || []).find((s) => String(s.id_evento) === String(aulaId))
    const nota = (st?.escopos_turma || []).map((e) => limpar(e?.nota)).find(Boolean)
    return nota || ''
  }

  const titulo = nomeCurto(problema, missao, desafio.titulo)
  const metodo = (missao.match(/conduzir\s*«([^»]+)»/i)?.[1] || plan?.nome || '').trim()
  const total = principais.reduce((n, c) => n + (Number(c.duracao_minutos) || 10), 0)

  const slides = []
  slides.push({
    tipo: 'capa',
    titulo,
    subtitulo: metodo,
    meta: [
      numero ? `Aula ${numero}` : 'Aula',
      formatDate(aula?.data_evento),
      aula?.turma,
      TURNO_LABEL[aula?.turno] || aula?.turno,
      total ? `${total} min` : '',
    ].filter(Boolean),
    notas: '',
  })
  const introProblema = maiuscula(primeiraFrase(problema.split(/Complemento do professor:/i)[0], 260))
  if (introProblema || hipotese) {
    slides.push({
      tipo: 'pergunta',
      titulo: 'O desafio',
      corpo: introProblema,
      destaque: hipotese ? maiuscula(primeiraFrase(hipotese, 260)) : '',
      notas: hipotese ? `Hipótese completa: ${hipotese}` : '',
    })
  }
  if (principais.length) {
    let acc = 0
    slides.push({
      tipo: 'roteiro',
      titulo: 'Roteiro de hoje',
      itens: principais.map((c) => {
        const ini = acc
        acc += Number(c.duracao_minutos) || 10
        return { titulo: c.titulo, minutos: Number(c.duracao_minutos) || 10, inicio: ini, cor: c.cor }
      }),
      notas: '',
    })
  }
  principais.forEach((c, i) => {
    const adapt = pei.filter((p) => !p.parent_card_id || String(p.parent_card_id) === String(c.id))
    const notas = [
      c.como_executar ? `Como fazer: ${c.como_executar}` : '',
      ...adapt.map(
        (p) =>
          `Adaptação PEI (${p.perfil_inclusao || 'inclusão'}${p.aluno_nome ? ` · ${p.aluno_nome}` : ''}): ${limpar(
            p.como_executar || p.objetivo,
          )}`,
      ),
    ]
      .filter(Boolean)
      .join('\n\n')
    slides.push({
      tipo: 'card',
      numero: i + 1,
      de: principais.length,
      titulo: c.titulo,
      minutos: Number(c.duracao_minutos) || 10,
      cor: c.cor,
      fazer: escopoDe(c) || primeiraFrase(c.como_executar) || limpar(c.objetivo),
      objetivo: limpar(c.objetivo),
      notas,
      temPei: adapt.length > 0,
    })
  })
  const papeisLista = [
    ['Líder', papeis.lider],
    ['Guardião do tempo', papeis.guardiao],
    ['Apresentador', papeis.apresentador],
  ].filter(([, v]) => v)
  if (papeisLista.length) {
    slides.push({
      tipo: 'papeis',
      titulo: 'Papéis nos times',
      itens: papeisLista.map(([k, v]) => ({
        papel: k,
        texto: String(v).replace(new RegExp(`^${k.split(' ')[0]}[^—-]{0,30}[—-]\\s*`, 'i'), ''),
      })),
      notas: '',
    })
  }
  slides.push({
    tipo: 'fechamento',
    titulo: 'Antes de sair',
    itens: ['Hoje aprendi…', 'Ainda preciso…', 'Meu próximo passo…'],
    notas: 'Cada estudante completa as três frases. O líder de cada time anuncia a tarefa até o próximo encontro.',
  })
  return { slides, aula, numero, titulo, semCards: principais.length === 0 }
}

export default function AulaApresentacaoPage() {
  const { desafioId, aulaId } = useParams()
  const [data, setData] = useState(null)
  const [erro, setErro] = useState('')

  useEffect(() => {
    let cancel = false
    api
      .getDesafioMesa(desafioId)
      .then((res) => {
        if (!cancel) setData(res)
      })
      .catch((err) => {
        if (!cancel) setErro(err?.message || 'Não foi possível carregar a aula.')
      })
    return () => {
      cancel = true
    }
  }, [desafioId])

  const montado = useMemo(() => (data ? montarSlides({ data, aulaId }) : null), [data, aulaId])

  useEffect(() => {
    if (montado) document.title = `Aula ${montado.numero || ''} · ${montado.titulo} · inove4us`
  }, [montado])

  const voltar = { voltarPara: `/desafios/${desafioId}`, voltarRotulo: 'Voltar ao desafio' }
  if (erro) return <SlideDeckMensagem {...voltar}>{erro}</SlideDeckMensagem>
  if (!montado) return <p className="px-4 py-16 text-center text-bordo-soft">Montando a apresentação…</p>
  if (!montado.aula) return <SlideDeckMensagem {...voltar}>Esta aula não foi encontrada neste desafio.</SlideDeckMensagem>
  return (
    <SlideDeck
      slides={montado.slides}
      {...voltar}
      aviso={montado.semCards ? 'Esta aula ainda não tem cards — organize as aulas para gerar os slides.' : ''}
    />
  )
}
