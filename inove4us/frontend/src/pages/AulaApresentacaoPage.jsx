import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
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
  const introProblema = primeiraFrase(problema.split(/Complemento do professor:/i)[0], 260)
  if (introProblema || hipotese) {
    slides.push({
      tipo: 'pergunta',
      titulo: 'O desafio',
      corpo: introProblema,
      destaque: hipotese ? primeiraFrase(hipotese, 260) : '',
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

function Slide({ s }) {
  const corBarra = s.cor || '#7f1d1d'
  if (s.tipo === 'capa') {
    return (
      <div className="flex h-full flex-col justify-between bg-bordo-deep p-[6%] text-white">
        <p className="text-[2.2cqw] font-semibold text-white/70">inove4us</p>
        <div>
          <h1 className="font-display text-[6cqw] font-bold leading-[1.05]">{s.titulo}</h1>
          {s.subtitulo ? <p className="mt-[1.5cqw] text-[2.6cqw] text-white/80">{s.subtitulo}</p> : null}
        </div>
        <p className="text-[2.2cqw] text-white/80">{s.meta.join('  ·  ')}</p>
      </div>
    )
  }
  if (s.tipo === 'pergunta') {
    return (
      <div className="flex h-full flex-col justify-center gap-[3cqw] p-[7%]">
        <p className="text-[2.2cqw] font-semibold text-brand-600">{s.titulo}</p>
        {s.corpo ? <p className="font-display text-[3.6cqw] leading-snug text-bordo-deep">{s.corpo}</p> : null}
        {s.destaque ? (
          <div className="rounded-[1.5cqw] bg-brand-50 p-[2.5cqw]">
            <p className="text-[1.8cqw] font-semibold text-bordo">O que vamos testar</p>
            <p className="mt-[0.8cqw] text-[2.6cqw] leading-snug text-bordo-deep">{s.destaque}</p>
          </div>
        ) : null}
      </div>
    )
  }
  if (s.tipo === 'roteiro') {
    return (
      <div className="flex h-full flex-col p-[6%]">
        <h2 className="font-display text-[4.4cqw] font-bold text-bordo-deep">{s.titulo}</h2>
        <ol className="mt-[3cqw] flex flex-1 flex-col justify-center gap-[1.6cqw]">
          {s.itens.map((it, i) => (
            <li key={i} className="flex items-center gap-[2cqw]">
              <span className="w-[13cqw] shrink-0 whitespace-nowrap text-right text-[2cqw] tabular-nums text-bordo-soft">
                {it.inicio}–{it.inicio + it.minutos} min
              </span>
              <span className="h-[3.4cqw] w-[0.8cqw] shrink-0 rounded-full" style={{ backgroundColor: it.cor || '#7f1d1d' }} />
              <span className="text-[3cqw] font-semibold text-bordo-deep">{it.titulo}</span>
            </li>
          ))}
        </ol>
      </div>
    )
  }
  if (s.tipo === 'card') {
    return (
      <div className="flex h-full">
        <div className="w-[2%] shrink-0" style={{ backgroundColor: corBarra }} />
        <div className="flex flex-1 flex-col p-[6%]">
          <div className="flex items-baseline justify-between gap-[2cqw]">
            <p className="text-[2cqw] font-semibold text-bordo-soft">
              Momento {s.numero} de {s.de}
            </p>
            <p className="rounded-full bg-brand-50 px-[1.6cqw] py-[0.5cqw] text-[2cqw] font-semibold text-bordo">
              {s.minutos} min
            </p>
          </div>
          <h2 className="mt-[1.5cqw] font-display text-[5.2cqw] font-bold leading-[1.05] text-bordo-deep">{s.titulo}</h2>
          <div className="mt-[3cqw] flex-1">
            <p className="text-[1.9cqw] font-semibold text-brand-600">O que vamos fazer</p>
            <p className="mt-[0.8cqw] text-[3.1cqw] leading-snug text-bordo-deep">{s.fazer}</p>
          </div>
          {s.objetivo && s.objetivo !== s.fazer ? (
            <p className="text-[2cqw] leading-snug text-bordo-soft">
              <span className="font-semibold text-bordo">Para quê: </span>
              {s.objetivo}
            </p>
          ) : null}
        </div>
      </div>
    )
  }
  if (s.tipo === 'papeis') {
    return (
      <div className="flex h-full flex-col p-[6%]">
        <h2 className="font-display text-[4.4cqw] font-bold text-bordo-deep">{s.titulo}</h2>
        <div className="mt-[3cqw] grid flex-1 grid-cols-3 gap-[2cqw]">
          {s.itens.map((it) => (
            <div key={it.papel} className="flex flex-col justify-center rounded-[1.5cqw] bg-brand-50 p-[2.5cqw]">
              <p className="font-display text-[3cqw] font-bold text-bordo">{it.papel}</p>
              <p className="mt-[1cqw] text-[2.2cqw] leading-snug text-bordo-deep">{it.texto}</p>
            </div>
          ))}
        </div>
      </div>
    )
  }
  return (
    <div className="flex h-full flex-col justify-center p-[7%]">
      <h2 className="font-display text-[5cqw] font-bold text-bordo-deep">{s.titulo}</h2>
      <ul className="mt-[3cqw] space-y-[2cqw]">
        {s.itens.map((t) => (
          <li key={t} className="border-b-2 border-dashed border-brand-200 pb-[1.5cqw] text-[3.4cqw] text-bordo-deep">
            {t}
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function AulaApresentacaoPage() {
  const { desafioId, aulaId } = useParams()
  const [data, setData] = useState(null)
  const [erro, setErro] = useState('')
  const [atual, setAtual] = useState(0)
  const [notas, setNotas] = useState(false)
  const palco = useRef(null)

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
  const slides = montado?.slides || []
  const n = slides.length

  const ir = useCallback((i) => setAtual((v) => Math.min(Math.max(0, typeof i === 'function' ? i(v) : i), Math.max(0, n - 1))), [n])

  useEffect(() => {
    const onKey = (e) => {
      if (e.target?.closest?.('input,textarea,select')) return
      if (['ArrowRight', 'PageDown', ' '].includes(e.key)) {
        e.preventDefault()
        ir((v) => v + 1)
      } else if (['ArrowLeft', 'PageUp'].includes(e.key)) {
        e.preventDefault()
        ir((v) => v - 1)
      } else if (e.key === 'Home') ir(0)
      else if (e.key === 'End') ir(n - 1)
      else if (e.key.toLowerCase() === 'n') setNotas((v) => !v)
      else if (e.key.toLowerCase() === 'f') palco.current?.requestFullscreen?.()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [ir, n])

  useEffect(() => {
    if (montado) document.title = `Aula ${montado.numero || ''} · ${montado.titulo} · inove4us`
  }, [montado])

  if (erro) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center text-bordo">
        <p>{erro}</p>
        <Link to={`/desafios/${desafioId}`} className="btn-ghost mt-4">
          Voltar ao desafio
        </Link>
      </div>
    )
  }
  if (!montado) return <p className="px-4 py-16 text-center text-bordo-soft">Montando a apresentação…</p>
  if (!montado.aula) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center text-bordo">
        <p>Esta aula não foi encontrada neste desafio.</p>
        <Link to={`/desafios/${desafioId}`} className="btn-ghost mt-4">
          Voltar ao desafio
        </Link>
      </div>
    )
  }

  const s = slides[atual]
  return (
    <div className="min-h-screen bg-stone-900 text-white print:bg-white">
      <style>{`
        @media print {
          @page { size: 297mm 167mm; margin: 0; }
          .slide-print { break-after: page; width: 297mm; height: 167mm; }
          .slide-print:last-child { break-after: auto; }
        }
      `}</style>

      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 print:hidden">
        <Link to={`/desafios/${desafioId}`} className="text-sm font-semibold text-white/80 hover:text-white">
          ← Voltar ao desafio
        </Link>
        <p className="text-sm text-white/70">
          {montado.semCards ? 'Esta aula ainda não tem cards — organize as aulas para gerar os slides.' : `Slide ${atual + 1} de ${n}`}
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setNotas((v) => !v)}
            aria-pressed={notas}
            className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${notas ? 'bg-amber-400 text-stone-900' : 'bg-white/10 text-white hover:bg-white/20'}`}
            title="Atalho: N"
          >
            {notas ? 'Ocultar notas do professor' : 'Notas do professor'}
          </button>
          <button
            type="button"
            onClick={() => palco.current?.requestFullscreen?.()}
            className="rounded-lg bg-white/10 px-3 py-1.5 text-sm font-semibold hover:bg-white/20"
            title="Atalho: F"
          >
            Tela cheia
          </button>
          <button type="button" onClick={() => window.print()} className="rounded-lg bg-white px-3 py-1.5 text-sm font-semibold text-stone-900">
            Baixar PDF
          </button>
        </div>
      </div>

      {/* Palco: um slide por vez, 16:9 */}
      <div ref={palco} className="flex flex-col items-center justify-center bg-stone-900 px-4 pb-4 print:hidden">
        <div className="w-full max-w-[min(100%,calc((100vh-9rem)*16/9))]">
          <div className="relative aspect-video w-full overflow-hidden rounded-xl bg-white shadow-2xl [container-type:inline-size]">
            {s ? <Slide s={s} /> : null}
            <button
              type="button"
              aria-label="Slide anterior"
              onClick={() => ir((v) => v - 1)}
              className="absolute inset-y-0 left-0 w-1/5 cursor-w-resize opacity-0"
            />
            <button
              type="button"
              aria-label="Próximo slide"
              onClick={() => ir((v) => v + 1)}
              className="absolute inset-y-0 right-0 w-1/5 cursor-e-resize opacity-0"
            />
          </div>
          <div className="mt-3 flex items-center justify-center gap-1.5" aria-hidden>
            {slides.map((_, i) => (
              <button
                key={i}
                type="button"
                tabIndex={-1}
                onClick={() => ir(i)}
                className={`h-1.5 rounded-full transition-all ${i === atual ? 'w-6 bg-white' : 'w-1.5 bg-white/30'}`}
              />
            ))}
          </div>
        </div>
        {notas ? (
          <aside className="mt-4 w-full max-w-4xl rounded-xl bg-amber-50 p-4 text-sm leading-relaxed text-stone-900" aria-label="Notas do professor">
            <p className="text-xs font-semibold text-amber-800">Notas do professor — só para você (não projete com este painel aberto)</p>
            <p className="mt-2 whitespace-pre-wrap">{s?.notas || 'Sem notas para este slide.'}</p>
          </aside>
        ) : null}
      </div>

      {/* Versão para PDF: todos os slides, sem notas */}
      <div className="hidden print:block">
        {slides.map((sl, i) => (
          <div key={i} className="slide-print overflow-hidden bg-white [container-type:inline-size]">
            <Slide s={sl} />
          </div>
        ))}
      </div>
    </div>
  )
}
