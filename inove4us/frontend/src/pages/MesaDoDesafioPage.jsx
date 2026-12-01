import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import BrandLogo from '../components/BrandLogo'
import RegistrarAulasModal from '../components/RegistrarAulasModal'
import KanbanPeiMenu, { isPeiSubcard, orderColumnCards } from '../components/wizard/KanbanPeiMenu'
import { useAuth } from '../lib/auth'
import { api } from '../lib/api'

const COLUNAS = [
  { id: 'para_fazer', label: 'Para Fazer', tone: 'border-brand-200 bg-brand-50/60' },
  { id: 'fazendo', label: 'Fazendo', tone: 'border-amber-200 bg-amber-50/50' },
  { id: 'pronto', label: 'Pronto', tone: 'border-emerald-200 bg-emerald-50/50' },
]

const STATUS_LABEL = {
  planejado: 'Planejada',
  em_execucao: 'Em execução',
  concluido: 'Concluída',
}

const TURNO_LABEL = {
  manha: 'Manhã',
  tarde: 'Tarde',
  noite: 'Noite',
}

function formatDate(iso) {
  if (!iso) return '—'
  const d = String(iso).slice(0, 10)
  const [y, m, day] = d.split('-')
  if (!y || !m || !day) return d
  return `${day}/${m}/${y}`
}

function formatMin(n) {
  const m = Math.max(0, Math.round(Number(n) || 0))
  if (m < 60) return `${m} min`
  const h = Math.floor(m / 60)
  const rest = m % 60
  return rest ? `${h} h ${rest} min` : `${h} h`
}

function cardColor(card) {
  return card?.cor || '#FDE68A'
}

const limpar = (t) => String(t || '').replace(/\s+/g, ' ').trim()

/** Nome curto do desafio: o trecho entre aspas no início do problema, ou a 1ª frase curta. */
function nomeCurtoDoDesafio({ problema, missao, titulo }) {
  const fontes = [problema, missao, titulo].map(limpar).filter(Boolean)
  for (const f of fontes) {
    const ini = f.slice(0, 260)
    const m = ini.match(/[“"]([^”"]{6,80})[”"]/)
    if (m) return m[1].trim()
  }
  const base = limpar(problema) || limpar(titulo).replace(/^miss[aã]o:\s*/i, '')
  if (!base) return 'Mesa do desafio'
  let frase = (base.match(/^(.{20,}?[.!?])(\s|$)/) || [])[1] || base
  if (frase.length > 80) {
    const corte = frase.slice(0, 80)
    const ultimoEspaco = corte.lastIndexOf(' ')
    frase = `${(ultimoEspaco > 40 ? corte.slice(0, ultimoEspaco) : corte).replace(/[\s,;:–-]+$/, '')}…`
  }
  return frase.charAt(0).toUpperCase() + frase.slice(1)
}

function metodoDaMissao(missao, plan) {
  const m = String(missao || '').match(/conduzir\s*«([^»]+)»/i)
  return (m?.[1] || plan?.nome || plan?.etiqueta || '').trim()
}

/**
 * Separa o texto do problema em: introdução, passos numerados ("Passo N (Título)"),
 * complemento do professor e diretriz da escola.
 */
function estruturarProblema(problemaBruto, missaoBruta) {
  let texto = String(problemaBruto || '').trim()
  let diretriz = ''
  const fonteDiretriz = `${texto}\n${missaoBruta || ''}`
  const md = fonteDiretriz.match(/\[DIRETRIZ DA ESCOLA[^\]]*\]([\s\S]*?)\[Fim da diretriz da escola\]/i)
  if (md) {
    diretriz = md[1].replace(/\[[^\]]*\]/g, ' ').replace(/\s+/g, ' ').trim()
    texto = texto.replace(md[0], ' ').trim()
  }
  let complemento = ''
  const mc = texto.match(/Complemento do professor:\s*([\s\S]*)$/i)
  if (mc) {
    complemento = mc[1].trim()
    texto = texto.slice(0, mc.index).trim()
  }
  const passos = []
  const re = /(?:^|[\s.;])(?:No|Na|Em)?\s*Passo\s+(\d+)\s*\(([^)]{2,90})\)\s*[,:–-]?\s*/gi
  const marcas = []
  let m
  while ((m = re.exec(texto))) marcas.push({ idx: m.index + (m[0].match(/^[\s.;]/) ? 1 : 0), fim: re.lastIndex, n: Number(m[1]), titulo: m[2].trim() })
  let intro = texto
  if (marcas.length >= 2) {
    intro = texto.slice(0, marcas[0].idx).trim()
    marcas.forEach((mk, i) => {
      const fim = i + 1 < marcas.length ? marcas[i + 1].idx : texto.length
      let corpo = texto.slice(mk.fim, fim).trim().replace(/^[,;:\s]+/, '')
      corpo = corpo.replace(/\s*(Por fim,?)\s*$/i, '').trim()
      corpo = corpo.charAt(0).toUpperCase() + corpo.slice(1)
      passos.push({ n: mk.n, titulo: mk.titulo, texto: corpo })
    })
  }
  return { intro, passos, complemento, diretriz }
}

function Recolhivel({ texto, linhas = 3, className = '' }) {
  const [aberto, setAberto] = useState(false)
  if (!texto) return null
  const longo = texto.length > 280
  const clamp = linhas === 2 ? 'line-clamp-2' : linhas === 4 ? 'line-clamp-4' : 'line-clamp-3'
  return (
    <div className={className}>
      <p className={`whitespace-pre-wrap ${!aberto && longo ? clamp : ''}`}>{texto}</p>
      {longo ? (
        <button
          type="button"
          onClick={() => setAberto((v) => !v)}
          className="mt-1 text-xs font-semibold text-bordo underline-offset-2 hover:underline"
        >
          {aberto ? 'Mostrar menos' : 'Ler tudo'}
        </button>
      ) : null}
    </div>
  )
}

function SobreODesafio({ hipotese, problema, missao, metodo, papeis }) {
  const { intro, passos, complemento, diretriz } = useMemo(
    () => estruturarProblema(problema, missao),
    [problema, missao],
  )
  const [todosPassos, setTodosPassos] = useState(false)
  const visiveis = todosPassos ? passos : passos.slice(0, 4)
  const papeisLista = [
    { key: 'lider', icon: 'fa-flag', label: 'Líder' },
    { key: 'guardiao', icon: 'fa-hourglass-half', label: 'Guardião do tempo' },
    { key: 'apresentador', icon: 'fa-bullhorn', label: 'Apresentador' },
  ].filter((r) => papeis?.[r.key])

  return (
    <section className="mb-6 rounded-2xl border border-brand-200 bg-white p-5 shadow-soft sm:p-7">
      {hipotese ? (
        <div className="rounded-xl border border-brand-100 bg-brand-50 px-4 py-3">
          <p className="text-xs font-semibold text-bordo">Hipótese a testar</p>
          <p className="mt-1 font-display text-lg font-semibold leading-snug text-bordo-deep">{hipotese}</p>
        </div>
      ) : null}

      <div className="mt-5 grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div>
          <h2 className="text-sm font-bold text-bordo-deep">O problema</h2>
          {intro ? (
            <Recolhivel texto={intro} linhas={4} className="mt-1.5 text-sm leading-relaxed text-bordo" />
          ) : null}
          {complemento ? (
            <div className="mt-4 rounded-xl border border-sky-100 bg-sky-50/70 px-4 py-3 text-sm text-sky-950">
              <p className="text-xs font-semibold text-sky-800">Complemento do professor</p>
              <Recolhivel texto={complemento} linhas={3} className="mt-1 leading-relaxed" />
            </div>
          ) : null}
          {diretriz ? (
            <div className="mt-4 rounded-xl border border-teal-200 bg-teal-50/70 px-4 py-3 text-sm text-teal-950">
              <p className="text-xs font-semibold text-teal-800">Diretriz da escola</p>
              <Recolhivel texto={diretriz} linhas={3} className="mt-1 leading-relaxed" />
            </div>
          ) : null}
        </div>

        <div>
          {passos.length ? (
            <>
              <h2 className="text-sm font-bold text-bordo-deep">Etapas descritas pelo professor</h2>
              <ol className="mt-2 space-y-2">
                {visiveis.map((p) => (
                  <li key={p.n} className="flex gap-3 rounded-lg bg-brand-50/50 px-3 py-2">
                    <span className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full bg-bordo text-xs font-bold text-white">
                      {p.n}
                    </span>
                    <div className="min-w-0 text-sm">
                      <p className="font-semibold text-bordo-deep">{p.titulo}</p>
                      <Recolhivel texto={p.texto} linhas={2} className="mt-0.5 text-[13px] leading-relaxed text-bordo-soft" />
                    </div>
                  </li>
                ))}
              </ol>
              {passos.length > 4 ? (
                <button
                  type="button"
                  onClick={() => setTodosPassos((v) => !v)}
                  className="mt-2 text-xs font-semibold text-bordo underline underline-offset-2"
                >
                  {todosPassos ? 'Mostrar menos' : `Ver as ${passos.length} etapas`}
                </button>
              ) : null}
            </>
          ) : null}

          {papeisLista.length ? (
            <div className={passos.length ? 'mt-5' : ''}>
              <h2 className="text-sm font-bold text-bordo-deep">Papéis nos times</h2>
              <ul className="mt-2 space-y-1.5 text-sm">
                {papeisLista.map((r) => (
                  <li key={r.key} className="flex items-start gap-2 text-bordo-soft">
                    <i className={`fa-solid ${r.icon} mt-1 w-4 text-brand-600`} aria-hidden />
                    <span>
                      <span className="font-semibold text-bordo-deep">{r.label}:</span>{' '}
                      {String(papeis[r.key]).replace(new RegExp(`^${r.label.split(' ')[0]}[^—-]{0,30}[—-]\\s*`, 'i'), '')}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {metodo ? (
            <p className="mt-5 text-xs text-bordo-soft">
              Metodologia: <span className="font-semibold text-bordo">{metodo}</span>
            </p>
          ) : null}
        </div>
      </div>
    </section>
  )
}

function CardDetalheModal({ card, onClose, aulas }) {
  useEffect(() => {
    if (!card) return undefined
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = prev
    }
  }, [card, onClose])
  if (!card) return null
  const estados = Array.isArray(card.estados) ? card.estados : []
  const aulaPorId = new Map((aulas || []).map((a) => [String(a.id_evento), a]))
  return (
    <div
      className="fixed inset-0 z-[150] flex justify-end bg-bordo-deep/40"
      role="dialog"
      aria-modal="true"
      aria-labelledby="card-detalhe-titulo"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="flex h-full w-full max-w-xl flex-col bg-white shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-brand-100 px-5 py-4">
          <div className="min-w-0">
            {isPeiSubcard(card) ? (
              <p className="text-xs font-semibold text-amber-800">
                Adaptação PEI · {card.perfil_inclusao || 'Inclusão'}
                {card.aluno_nome ? ` · ${card.aluno_nome}` : ''}
              </p>
            ) : null}
            <h2 id="card-detalhe-titulo" className="font-display text-2xl font-bold text-bordo-deep">
              {card.titulo}
            </h2>
            <p className="mt-0.5 text-sm text-bordo-soft">
              {card.duracao_minutos || 10} min · {COLUNAS.find((c) => c.id === (card.coluna || 'para_fazer'))?.label}
            </p>
          </div>
          <button type="button" onClick={onClose} className="btn-ghost !px-3 !py-1.5 text-sm" aria-label="Fechar detalhes">
            Fechar
          </button>
        </div>
        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5 text-sm leading-relaxed text-bordo-deep">
          {card.objetivo ? (
            <div>
              <h3 className="text-xs font-semibold text-bordo-soft">Objetivo</h3>
              <p className="mt-1 whitespace-pre-wrap">{card.objetivo}</p>
            </div>
          ) : null}
          {card.como_executar ? (
            <div>
              <h3 className="text-xs font-semibold text-bordo-soft">Como fazer</h3>
              <p className="mt-1 whitespace-pre-wrap">{card.como_executar}</p>
            </div>
          ) : null}
          {card.escola_override?.mensagem ? (
            <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-amber-950">
              <span className="font-semibold">Regra da escola: </span>
              {card.escola_override.mensagem}
            </p>
          ) : null}
          {card.pei_apendice ? (
            <p className="rounded-lg border border-violet-200 bg-violet-50 px-3 py-2 text-violet-950">
              <span className="font-semibold">PEI individual: </span>
              {card.pei_apendice}
            </p>
          ) : null}
          <div>
            <h3 className="text-xs font-semibold text-bordo-soft">Aulas deste card</h3>
            {estados.length ? (
              <ul className="mt-1.5 space-y-2">
                {estados.map((st, i) => {
                  const aula = aulaPorId.get(String(st.id_evento))
                  const escopos = Array.isArray(st.escopos_turma)
                    ? st.escopos_turma.filter((e) => String(e?.nota || '').trim())
                    : []
                  return (
                    <li key={`${st.id_evento}-${i}`} className="rounded-lg bg-brand-50/60 px-3 py-2">
                      <p className="font-semibold">
                        {aula?.data_evento ? `${formatDate(aula.data_evento)} · ` : ''}
                        {st.turma || 'Turma'}
                        {st.turno ? ` · ${TURNO_LABEL[st.turno] || st.turno}` : ''}
                        <span className="ml-2 font-normal text-bordo-soft">
                          {STATUS_LABEL[st.status_aula] || st.status_aula}
                        </span>
                      </p>
                      {escopos.map((esc, j) => (
                        <p key={j} className="mt-0.5 text-[13px] text-bordo-soft">
                          {esc.nota}
                        </p>
                      ))}
                    </li>
                  )
                })}
              </ul>
            ) : (
              <p className="mt-1 text-bordo-soft">Ainda sem aula. Use “Organizar em aulas” para incluí-lo.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

function aulaIdsDoCard(card) {
  const fromEstados = (card?.estados || [])
    .map((st) => Number(st?.id_evento))
    .filter((n) => Number.isFinite(n) && n > 0)
  return [...new Set(fromEstados)]
}

/**
 * Mesa do desafio — painel gerencial no espírito do método inove4us:
 * missão completa, Kanban, seleção cruzada card ↔ aula.
 */
export default function MesaDoDesafioPage() {
  const { desafioId } = useParams()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const { user, logout } = useAuth()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selectedCardId, setSelectedCardId] = useState(null)
  /** Filtra o Kanban aos cards da aula escolhida. */
  const [selectedAulaId, setSelectedAulaId] = useState(null)
  const [showRegistro, setShowRegistro] = useState(false)
  const [registroOk, setRegistroOk] = useState('')
  const [peiBusyId, setPeiBusyId] = useState(null)
  const [peiErro, setPeiErro] = useState('')
  const [detalheCardId, setDetalheCardId] = useState(null)
  const autoRegistroFeito = useRef(false)

  const load = useCallback(async (opts = {}) => {
    if (!desafioId) return
    const silent = Boolean(opts.silent)
    if (!silent) setLoading(true)
    setError('')
    try {
      const res = await api.getDesafioMesa(desafioId)
      setData(res)
    } catch (err) {
      setError(err?.message || 'Não foi possível abrir a mesa do desafio.')
      if (!silent) setData(null)
    } finally {
      if (!silent) setLoading(false)
    }
  }, [desafioId])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    setSelectedCardId(null)
    autoRegistroFeito.current = false
  }, [desafioId])

  useEffect(() => {
    if (!data || autoRegistroFeito.current) return
    const semAulas = !(
      (data?.aulas_por_executar || []).length || (data?.aulas_executadas || []).length
    )
    const wants =
      searchParams.get('registrar') === '1' ||
      ((data.precisa_registrar_aulas || data?.desafio?.precisa_registrar_aulas) && semAulas)
    if (!wants || !semAulas) return
    if (Boolean(data?.encerrado || data?.desafio?.encerrado)) return
    autoRegistroFeito.current = true
    setShowRegistro(true)
    if (searchParams.get('registrar') === '1') {
      const next = new URLSearchParams(searchParams)
      next.delete('registrar')
      setSearchParams(next, { replace: true })
    }
  }, [data, searchParams, setSearchParams])

  const desafio = data?.desafio
  const desafioEncerrado = Boolean(data?.encerrado || desafio?.encerrado)
  const plan = useMemo(() => {
    const pd = desafio?.plan_data
    if (!pd || typeof pd !== 'object') return {}
    return pd.plano || pd.plano_eduscrum || pd
  }, [desafio])

  const hipotese = desafio?.hipotese || plan?.hipotese || desafio?.meta_json?.hipotese || ''
  const problema = desafio?.problema || plan?.problema || ''
  const metodologiaId = String(
    plan?.id_metodologia || plan?.metodologia_id || '',
  ).trim()
  const papeis = plan?.papeis || {}

  const missao = useMemo(() => {
    const raw = (
      plan?.missao ||
      desafio?.meta_json?.missao ||
      ''
    ).trim()
    const problemaFull = (problema || '').trim()
    const nomeMatch = raw.match(/conduzir\s*«([^»]+)»/i)
    const nome =
      nomeMatch?.[1]?.trim() ||
      plan?.nome ||
      plan?.etiqueta ||
      'a metodologia escolhida'

    // Missão antiga vinha com trecho[:120] — reconstrói com o problema completo.
    const truncada =
      !raw ||
      /…\s*$/.test(raw) ||
      (problemaFull.length > 80 &&
        raw.includes('para enfrentar') &&
        !raw.toLowerCase().includes(problemaFull.slice(0, 48).toLowerCase()))

    if (problemaFull && truncada) {
      return `Missão: conduzir «${nome}» para enfrentar «${problemaFull}».`
    }
    if (raw) return raw
    if (problemaFull) return problemaFull
    return desafio?.titulo || 'Missão a definir'
  }, [plan, desafio, problema])

  const progresso = data?.progresso || {}
  const tempo = data?.tempo || {}
  const cards = Array.isArray(data?.cards) ? data.cards : []
  const execucoes = Array.isArray(data?.execucoes) ? data.execucoes : []
  const aulas = useMemo(() => {
    const all = [
      ...(Array.isArray(data?.aulas_por_executar) ? data.aulas_por_executar : []),
      ...(Array.isArray(data?.aulas_executadas) ? data.aulas_executadas : []),
    ]
    return all.sort((a, b) => String(a.data_evento || '').localeCompare(String(b.data_evento || '')))
  }, [data])

  const selectedCard = useMemo(
    () => cards.find((c) => String(c.id) === String(selectedCardId)) || null,
    [cards, selectedCardId],
  )

  const selectedAula = useMemo(
    () => aulas.find((a) => String(a.id_evento) === String(selectedAulaId)) || null,
    [aulas, selectedAulaId],
  )

  const highlightedAulaIds = useMemo(() => {
    if (!selectedCard) return new Set()
    return new Set(aulaIdsDoCard(selectedCard).map(String))
  }, [selectedCard])

  /** Cards da aula selecionada; sem seleção → todos. */
  const cardsVisiveis = useMemo(() => {
    if (!selectedAulaId) return cards
    const aid = String(selectedAulaId)
    const matched = cards.filter((c) => aulaIdsDoCard(c).some((id) => String(id) === aid))
    const matchedIds = new Set(matched.map((c) => String(c.id)))
    const extras = cards.filter(
      (c) => isPeiSubcard(c) && matchedIds.has(String(c.parent_card_id)),
    )
    const byId = new Map(matched.map((c) => [String(c.id), c]))
    for (const extra of extras) byId.set(String(extra.id), extra)
    return [...byId.values()]
  }, [cards, selectedAulaId])

  const execucaoStats = useMemo(() => {
    let prontoMin = 0
    let fazendoMin = 0
    let total = 0
    let prontoCount = 0
    let fazendoCount = 0
    for (const c of cards) {
      const m = Math.max(1, Number(c.duracao_minutos) || 10)
      total += m
      if (c.coluna === 'pronto') {
        prontoMin += m
        prontoCount += 1
      } else if (c.coluna === 'fazendo') {
        fazendoMin += m * 0.5
        fazendoCount += 1
      }
    }
    const feitos = prontoMin + fazendoMin
    const pct = total ? Math.round((100 * feitos) / total) : progresso.progresso_pct || 0
    return {
      total,
      feitos,
      restantes: Math.max(0, total - feitos),
      pct,
      prontoCount,
      fazendoCount,
      pendentes: cards.length - prontoCount - fazendoCount,
    }
  }, [cards, progresso.progresso_pct])

  function toggleCard(cardId) {
    setSelectedAulaId(null)
    setSelectedCardId((prev) => (String(prev) === String(cardId) ? null : cardId))
  }

  function toggleAula(aulaId) {
    setSelectedCardId(null)
    setSelectedAulaId((prev) => (String(prev) === String(aulaId) ? null : aulaId))
  }

  function limparSelecao() {
    setSelectedCardId(null)
    setSelectedAulaId(null)
  }

  async function handleAdaptarPei(card, perfilSelecionado, alunoNomeOpt = '') {
    if (desafioEncerrado) return
    if (!card?.id || !perfilSelecionado || peiBusyId) return
    if (isPeiSubcard(card)) return
    const idEvento =
      aulaIdsDoCard(card)[0] ||
      (selectedAulaId != null ? Number(selectedAulaId) : null) ||
      null
    setPeiBusyId(card.id)
    setPeiErro('')
    try {
      await api.adaptarPei({
        card_id: String(card.id),
        titulo_card: card.titulo || 'Card',
        descricao_card:
          card.como_executar || card.objetivo || card.descricao || '',
        perfil_selecionado: perfilSelecionado,
        aluno_nome: alunoNomeOpt || undefined,
        metodologia_id: metodologiaId || undefined,
        id_evento: idEvento || undefined,
        desafio_id: desafioId || undefined,
        coluna: card.coluna || 'para_fazer',
      })
      await load({ silent: true })
    } catch (err) {
      setPeiErro(err?.message || 'Falha ao gerar adaptação PEI.')
    } finally {
      setPeiBusyId(null)
    }
  }

  function openKanban() {
    if (data?.id_evento_ancora) {
      navigate(`/execucao/${data.id_evento_ancora}`)
      return
    }
    setShowRegistro(true)
  }

  const suggestTurma = useMemo(() => {
    const mine = aulas.find((a) => a.eh_minha && a.turma)
    return mine?.turma || aulas.find((a) => a.turma)?.turma || ''
  }, [aulas])

  return (
    <div className="min-h-screen bg-[#FBF7F2]">
      <header className="sticky top-0 z-40 border-b border-brand-200/80 bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link to="/mesa-do-inovador" className="flex items-center gap-3" aria-label="Voltar ao início">
            <BrandLogo
              variant="internal"
              className="h-20 w-auto max-w-[260px] object-contain sm:h-24"
            />
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <p className="hidden text-sm text-bordo-soft lg:block">
              Olá, <span className="font-semibold text-bordo">{user?.nome_clie || 'professor'}</span>
            </p>
            <Link to="/mesa-do-inovador" className="btn-ghost !px-3 !py-1.5 text-xs font-semibold">
              ← Início / desafios
            </Link>
            {!desafioEncerrado ? (
            <button
              type="button"
              onClick={() => {
                setRegistroOk('')
                setShowRegistro(true)
              }}
              className="btn-primary !px-4 !py-2 text-sm"
            >
              {data?.precisa_registrar_aulas || data?.desafio?.precisa_registrar_aulas
                ? 'Organizar em aulas'
                : 'Organizar em aulas'}
            </button>
            ) : (
              <span className="rounded-lg border border-stone-300 bg-stone-50 px-3 py-1.5 text-xs font-semibold text-stone-700">
                Somente leitura
              </span>
            )}
            {data?.id_evento_ancora ? (
              <button type="button" onClick={openKanban} className="btn-ghost !px-3 !py-2 text-sm font-semibold">
                Minha mesa
              </button>
            ) : null}
            <button type="button" onClick={logout} className="btn-ghost !px-3 !py-1.5 text-xs">
              Sair
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 pb-20 pt-6 sm:px-6">
        {loading ? <p className="text-sm text-bordo-soft">Carregando mesa do desafio…</p> : null}
        {error ? (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            {error}{' '}
            <button type="button" className="font-semibold underline" onClick={() => void load()}>
              Tentar de novo
            </button>
          </div>
        ) : null}

        {registroOk ? (
          <p className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-900">
            {registroOk}
          </p>
        ) : null}

        {!loading && !error && desafio ? (
          <>
            {desafioEncerrado ? (
              <div className="mb-4 rounded-xl border border-stone-300 bg-stone-50 px-4 py-3 text-sm text-stone-800">
                <p className="font-semibold">Desafio encerrado — Diário de Bordo em somente leitura.</p>
                <p className="mt-1 text-stone-700">
                  Todas as aulas foram concluídas. Não é possível criar, editar ou mover cards, nem aplicar 🧩.
                </p>
              </div>
            ) : null}
            {data?.precisa_registrar_aulas || desafio?.precisa_registrar_aulas ? (
              <div className="mb-4 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-950">
                <p className="font-semibold">Desafio retomado — cards prontos, sem nova IA.</p>
                <p className="mt-1 text-sky-900/90">
                  O desafio já foi cumprido na geração dos cards. Agora é gestão da execução:
                  registre as aulas para seguir no calendário e no Kanban.
                </p>
                <button
                  type="button"
                  className="mt-2 text-sm font-bold text-sky-950 underline-offset-2 hover:underline"
                  onClick={() => {
                    setRegistroOk('')
                    setShowRegistro(true)
                  }}
                >
                  Registrar aulas agora
                </button>
              </div>
            ) : null}
            <div className="mb-6 text-center sm:text-left">
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-brand-600">
                Mesa do desafio · painel gerencial
              </p>
              <h1 className="mt-2 font-display text-3xl font-bold leading-tight text-bordo-deep sm:text-4xl">
                {nomeCurtoDoDesafio({ problema, missao, titulo: desafio?.titulo })}
              </h1>
              {metodoDaMissao(missao, plan) ? (
                <p className="mt-1 text-base text-bordo-soft">{metodoDaMissao(missao, plan)}</p>
              ) : null}
              <div className="mt-2 flex flex-wrap items-center justify-center gap-2 sm:justify-start">
                <span
                  className={[
                    'rounded-full px-3 py-1 text-[11px] font-bold uppercase tracking-wide',
                    desafio.sou_dono
                      ? 'bg-emerald-100 text-emerald-900'
                      : 'bg-amber-100 text-amber-950',
                  ].join(' ')}
                >
                  {desafio.sou_dono ? 'Meu desafio' : 'Desafio atribuído a mim'}
                </span>
                {desafio.tema ? (
                  <span className="rounded-full bg-brand-100 px-3 py-1 text-[11px] font-bold text-bordo">
                    Tema: {desafio.tema}
                  </span>
                ) : null}
              </div>
            </div>

            <SobreODesafio
              hipotese={hipotese}
              problema={problema}
              missao={missao}
              metodo={metodoDaMissao(missao, plan)}
              papeis={papeis}
            />

            <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
              {/* Kanban gerencial */}
              <section className="rounded-2xl border border-brand-200 bg-white/95 p-4 shadow-soft sm:p-6">
                <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-[0.18em] text-bordo">
                      Mesa
                    </p>
                    <p className="mt-1 text-sm text-bordo-soft">
                      Clique em um card para realçar as aulas, ou em uma aula para ver só os cards
                      dela. Para mudar o plano, use{' '}
                      <strong className="text-bordo">Organizar em aulas</strong>.
                    </p>
                  </div>
                  {selectedCard || selectedAula ? (
                    <button
                      type="button"
                      className="btn-ghost !px-3 !py-1.5 text-xs"
                      onClick={limparSelecao}
                    >
                      Limpar seleção
                    </button>
                  ) : null}
                </div>

                {selectedAula ? (
                  <p className="mb-3 rounded-lg bg-bordo/5 px-3 py-2 text-sm font-semibold text-bordo">
                    Mostrando {cardsVisiveis.length} card
                    {cardsVisiveis.length === 1 ? '' : 's'} da aula{' '}
                    {formatDate(selectedAula.data_evento)}
                    {selectedAula.turma ? ` · ${selectedAula.turma}` : ''}.
                  </p>
                ) : null}

                {peiErro ? (
                  <p className="mb-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm font-semibold text-rose-900">
                    {peiErro}
                  </p>
                ) : null}

                {!cards.length ? (
                  <div className="rounded-xl border border-dashed border-brand-200 bg-brand-50/50 px-4 py-8 text-center">
                    <p className="text-sm font-semibold text-bordo">Ainda sem cards neste desafio.</p>
                    <p className="mt-2 text-sm text-bordo-soft">
                      Abra a mesa da sua execução para montar o quadro ou registre as aulas.
                    </p>
                    {!desafioEncerrado ? (
                    <button
                      type="button"
                      className="btn-primary mt-4 !px-4 !py-2 text-sm"
                      onClick={() => {
                        setRegistroOk('')
                        setShowRegistro(true)
                      }}
                    >
                      Ir para acrescentar aulas
                    </button>
                    ) : null}
                  </div>
                ) : !cardsVisiveis.length && selectedAula ? (
                  <div className="rounded-xl border border-dashed border-brand-200 bg-brand-50/50 px-4 py-8 text-center">
                    <p className="text-sm font-semibold text-bordo">
                      Esta aula ainda não tem cards vinculados.
                    </p>
                    <button
                      type="button"
                      className="btn-ghost mt-3 !px-3 !py-1.5 text-xs"
                      onClick={limparSelecao}
                    >
                      Ver todos os cards
                    </button>
                  </div>
                ) : (
                  <div className="grid gap-4 md:grid-cols-3">
                    {COLUNAS.map((col) => {
                      const colCards = cardsVisiveis.filter(
                        (c) => (c.coluna || 'para_fazer') === col.id,
                      )
                      return (
                        <div
                          key={col.id}
                          className={`min-h-[280px] overflow-visible rounded-xl border p-3 sm:p-4 ${col.tone}`}
                        >
                          <div className="mb-3 flex items-center justify-between">
                            <h3 className="text-sm font-bold text-bordo-deep">{col.label}</h3>
                            <span className="rounded-full bg-white/80 px-2 py-0.5 text-[11px] font-bold text-bordo-soft">
                              {colCards.length}
                            </span>
                          </div>
                          <ul className="space-y-3 overflow-visible">
                            {orderColumnCards(colCards).map(({ task: card, depth }) => {
                              const selected = String(selectedCardId) === String(card.id)
                              const aids = aulaIdsDoCard(card)
                              const pei = isPeiSubcard(card)
                              const peiLoading = peiBusyId === card.id
                              const dimOthers =
                                selectedCardId && !selected
                                  ? 'opacity-45'
                                  : ''
                              return (
                                <li key={card.id} className={pei || depth > 0 ? 'ml-4 sm:ml-6' : ''}>
                                  <div
                                    role="button"
                                    tabIndex={0}
                                    onClick={(e) => {
                                      if (e.target.closest('[data-pei-menu]')) return
                                      toggleCard(card.id)
                                    }}
                                    onKeyDown={(e) => {
                                      if (e.target.closest('[data-pei-menu]')) return
                                      if (e.key === 'Enter' || e.key === ' ') {
                                        e.preventDefault()
                                        toggleCard(card.id)
                                      }
                                    }}
                                    aria-pressed={selected}
                                    className={[
                                      'relative z-[1] w-full overflow-visible rounded-xl border p-4 text-left text-sm text-bordo-deep shadow-sm transition hover:z-20 focus-within:z-30',
                                      pei
                                        ? 'border-l-4 border-l-yellow-400 border-amber-200/80 bg-amber-50'
                                        : 'border-black/5',
                                      selected
                                        ? 'ring-2 ring-bordo ring-offset-2'
                                        : 'hover:ring-2 hover:ring-brand-400/60',
                                      dimOthers,
                                    ].join(' ')}
                                    style={
                                      pei
                                        ? undefined
                                        : {
                                            backgroundColor: cardColor(card),
                                            transform: `rotate(${(String(card.id).charCodeAt(1) % 3) - 1}deg)`,
                                          }
                                    }
                                  >
                                    <div className="flex items-start justify-between gap-2">
                                      <div className="min-w-0">
                                        {pei ? (
                                          <p className="mb-0.5 text-[9px] font-bold uppercase tracking-wide text-amber-800">
                                            PEI · {card.perfil_inclusao || 'Adaptação'}
                                            {card.aluno_nome ? ` · ${card.aluno_nome}` : ''}
                                          </p>
                                        ) : null}
                                        <p className="font-semibold leading-snug">{card.titulo}</p>
                                      </div>
                                      <div className="flex shrink-0 items-start gap-1">
                                        {!pei && !desafioEncerrado ? (
                                          <KanbanPeiMenu
                                            disabled={Boolean(peiBusyId)}
                                            busy={peiLoading}
                                            onSelectPerfil={(perfil, alunoNome) =>
                                              void handleAdaptarPei(card, perfil, alunoNome)
                                            }
                                          />
                                        ) : null}
                                        {!pei ? (
                                          <span className="rounded-md bg-white/75 px-1.5 py-0.5 text-[11px] font-bold tabular-nums">
                                            {card.duracao_minutos || 10}′
                                          </span>
                                        ) : null}
                                      </div>
                                    </div>

                                    {pei && card.escola_override?.mensagem ? (
                                      <p className="mt-2 rounded-md border border-amber-200 bg-amber-50/90 px-1.5 py-1 text-[10px] leading-snug text-amber-950">
                                        <span className="font-semibold">Regra da escola: </span>
                                        {card.escola_override.mensagem}
                                      </p>
                                    ) : null}

                                    {pei && card.pei_apendice ? (
                                      <p className="mt-2 rounded-md border border-violet-200 bg-violet-50 px-1.5 py-1 text-[10px] leading-snug text-violet-950">
                                        <span className="font-semibold">PEI individual. </span>
                                        {card.pei_apendice}
                                      </p>
                                    ) : null}

                                    {(pei ? card.como_executar || card.objetivo : card.objetivo) ? (
                                      <p className="mt-2 line-clamp-2 text-[12px] font-normal leading-relaxed text-bordo/90">
                                        {pei ? card.como_executar || card.objetivo : card.objetivo}
                                      </p>
                                    ) : null}

                                    {peiLoading ? (
                                      <p className="mt-2 text-[11px] font-semibold text-amber-900">
                                        Carregando adaptação inclusiva…
                                      </p>
                                    ) : null}

                                    {aids.length ? (
                                      <p className="mt-2 inline-block rounded bg-white/80 px-2 py-1 text-[10px] font-bold uppercase tracking-wide text-bordo/80">
                                        {aids.length} aula{aids.length === 1 ? '' : 's'} vinculada
                                        {aids.length === 1 ? '' : 's'}
                                      </p>
                                    ) : (
                                      <p className="mt-2 text-[11px] font-semibold text-amber-900/90">
                                        Sem aula ainda
                                      </p>
                                    )}

                                    <button
                                      type="button"
                                      data-pei-menu
                                      onClick={(e) => {
                                        e.stopPropagation()
                                        setDetalheCardId(card.id)
                                      }}
                                      className="mt-2 block text-[12px] font-semibold text-bordo underline underline-offset-2 hover:text-bordo-deep"
                                    >
                                      Ver detalhes
                                    </button>
                                  </div>
                                </li>
                              )
                            })}
                          </ul>
                        </div>
                      )
                    })}
                  </div>
                )}

                {/* Aulas em lista ampla sob o kanban — realce pela seleção */}
                <div className="mt-8 border-t border-brand-100 pt-6">
                  <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
                    <div>
                      <p className="text-xs font-bold uppercase tracking-[0.18em] text-bordo">
                        Aulas do desafio
                      </p>
                      <p className="mt-1 text-sm text-bordo-soft">
                        {selectedCard
                          ? `Realce: aulas ligadas ao card «${selectedCard.titulo}».`
                          : selectedAula
                            ? `Filtro: cards da aula ${formatDate(selectedAula.data_evento)}${
                                selectedAula.turma ? ` · ${selectedAula.turma}` : ''
                              }. Clique de novo na aula para limpar.`
                            : 'Clique em uma aula para ver só os cards dela, ou em um card para destacar as aulas.'}
                      </p>
                    </div>
                    {!desafioEncerrado ? (
                    <button
                      type="button"
                      className="btn-primary !px-4 !py-2 text-sm"
                      onClick={() => {
                        setRegistroOk('')
                        setShowRegistro(true)
                      }}
                    >
                      Organizar em aulas
                    </button>
                    ) : null}
                  </div>

                  {!aulas.length ? (
                    <p className="rounded-xl bg-brand-50 px-4 py-4 text-sm text-bordo">
                      Nenhuma aula registrada ainda. Use «Organizar em aulas» para criar
                      datas, turmas e vincular cards — o plano pode mudar a qualquer momento.
                    </p>
                  ) : (
                    <ul className="grid gap-3 sm:grid-cols-2">
                      {aulas.map((a) => {
                        const linked = highlightedAulaIds.has(String(a.id_evento))
                        const aulaSel = String(selectedAulaId) === String(a.id_evento)
                        const faded = selectedCard && !linked
                        const nCardsAula = cards.filter((c) =>
                          aulaIdsDoCard(c).some((id) => String(id) === String(a.id_evento)),
                        ).length
                        return (
                          <li key={a.id_evento}>
                            <div
                              role="button"
                              tabIndex={0}
                              onClick={() => toggleAula(a.id_evento)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter' || e.key === ' ') {
                                  e.preventDefault()
                                  toggleAula(a.id_evento)
                                }
                              }}
                              aria-pressed={aulaSel}
                              className={[
                                'cursor-pointer rounded-xl border px-4 py-4 text-left transition',
                                aulaSel || linked
                                  ? 'border-bordo bg-bordo/5 ring-2 ring-bordo ring-offset-2'
                                  : a.status === 'concluido'
                                    ? 'border-emerald-200 bg-emerald-50/60'
                                    : 'border-brand-200 bg-white hover:border-bordo/40',
                                faded ? 'opacity-35' : '',
                              ].join(' ')}
                            >
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-base font-bold text-bordo-deep">
                                  {formatDate(a.data_evento)}
                                </span>
                                {a.turma ? (
                                  <span className="text-sm font-semibold text-bordo">{a.turma}</span>
                                ) : null}
                                {a.turno ? (
                                  <span className="text-sm text-bordo-soft">
                                    {TURNO_LABEL[a.turno] || a.turno}
                                  </span>
                                ) : null}
                                <span
                                  className={[
                                    'rounded-full px-2 py-0.5 text-[10px] font-bold uppercase',
                                    a.origem === 'interna'
                                      ? 'bg-emerald-100 text-emerald-900'
                                      : 'bg-amber-100 text-amber-950',
                                  ].join(' ')}
                                >
                                  {a.origem === 'interna' ? 'Interna' : 'Externa'}
                                </span>
                                <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-bold uppercase text-bordo-soft">
                                  {STATUS_LABEL[a.status] || a.status}
                                </span>
                                <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-bold uppercase text-bordo">
                                  {nCardsAula} card{nCardsAula === 1 ? '' : 's'}
                                </span>
                                {aulaSel ? (
                                  <span className="rounded-full bg-bordo px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                                    Filtrando mesa
                                  </span>
                                ) : linked ? (
                                  <span className="rounded-full bg-bordo px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                                    Vinculada ao card
                                  </span>
                                ) : null}
                              </div>
                              <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-bordo">
                                {a.titulo || 'Aula · método inove4us'}
                              </p>
                              {nCardsAula > 0 ? (
                                <Link
                                  to={`/desafios/${desafioId}/aulas/${a.id_evento}/apresentacao`}
                                  onClick={(e) => e.stopPropagation()}
                                  className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-bordo/20 bg-white px-3 py-1.5 text-sm font-semibold text-bordo hover:bg-brand-50"
                                >
                                  Apresentação da aula
                                </Link>
                              ) : null}
                              {a.eh_minha ? (
                                <button
                                  type="button"
                                  className="mt-3 text-sm font-bold text-brand-700 underline-offset-2 hover:underline"
                                  onClick={(e) => {
                                    e.stopPropagation()
                                    navigate(`/execucao/${a.id_evento}`)
                                  }}
                                >
                                  Abrir minha mesa desta aula →
                                </button>
                              ) : (
                                <p className="mt-2 text-xs font-semibold text-bordo-soft">
                                  Quadro de outro responsável — só visão gerencial aqui.
                                </p>
                              )}
                            </div>
                          </li>
                        )
                      })}
                    </ul>
                  )}
                </div>

                {/* Execuções internas / externas */}
                {execucoes.length > 0 ? (
                  <div className="mt-8 border-t border-brand-100 pt-6">
                    <p className="text-xs font-bold uppercase tracking-[0.18em] text-bordo">
                      Execuções (interna e externa)
                    </p>
                    <ul className="mt-4 grid gap-3 sm:grid-cols-2">
                      {execucoes.map((ex) => (
                        <li
                          key={ex.execucao_key}
                          className="rounded-xl border border-brand-100 bg-brand-50/40 p-4"
                        >
                          <div className="flex flex-wrap gap-2">
                            <span
                              className={[
                                'rounded-full px-2 py-0.5 text-[10px] font-bold uppercase',
                                ex.origem === 'interna'
                                  ? 'bg-emerald-100 text-emerald-900'
                                  : 'bg-amber-100 text-amber-950',
                              ].join(' ')}
                            >
                              {ex.origem}
                            </span>
                            {ex.eh_minha ? (
                              <span className="text-[10px] font-bold uppercase text-brand-700">
                                minha
                              </span>
                            ) : null}
                          </div>
                          <p className="mt-2 text-base font-bold text-bordo-deep">
                            {ex.turma || 'Sem turma'}
                            {ex.turno ? ` · ${TURNO_LABEL[ex.turno] || ex.turno}` : ''}
                          </p>
                          <p className="mt-1 text-sm text-bordo-soft">
                            {ex.responsavel?.nome_clie ||
                              ex.responsavel?.mail_clie ||
                              'Responsável'}
                          </p>
                          <p className="mt-2 text-sm text-bordo">
                            Progresso {ex.progresso_pct ?? 0}% · {ex.n_concluido}/{ex.n_aulas}{' '}
                            aulas · {ex.cards_pronto}/{ex.cards_total} cards
                          </p>
                          {ex.pode_abrir_kanban && ex.id_evento_ancora ? (
                            <button
                              type="button"
                              className="mt-3 text-sm font-bold text-brand-700 underline-offset-2 hover:underline"
                              onClick={() => navigate(`/execucao/${ex.id_evento_ancora}`)}
                            >
                              Abrir mesa →
                            </button>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </section>

              {/* Lateral — estatísticas (espaço generoso; detalhe refinado depois) */}
              <aside className="space-y-4 xl:sticky xl:top-28 xl:self-start">
                <div className="rounded-2xl border border-brand-200 bg-white p-5 shadow-soft">
                  <p className="mb-4 text-xs font-bold uppercase tracking-[0.18em] text-bordo">
                    Execução do plano
                  </p>
                  <div className="rounded-xl bg-gradient-to-b from-brand-600 to-bordo p-5 text-white">
                    <div className="flex items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-widest opacity-90">
                      <span>Progresso dos cards</span>
                      <span>{execucaoStats.pct}%</span>
                    </div>
                    <p className="mt-3 font-display text-4xl font-bold tabular-nums tracking-tight">
                      {formatMin(execucaoStats.feitos)}
                      <span className="ml-1 text-lg font-semibold opacity-80">
                        / {formatMin(execucaoStats.total)}
                      </span>
                    </p>
                    <p className="mt-2 text-sm leading-relaxed opacity-90">
                      Pronto = 100% do card · Fazendo = 50%. Restam ~
                      {formatMin(execucaoStats.restantes)}.
                    </p>
                    <div className="mt-4 h-3 overflow-hidden rounded-full bg-white/25">
                      <div
                        className="h-full rounded-full bg-white transition-all duration-500"
                        style={{ width: `${execucaoStats.pct}%` }}
                      />
                    </div>
                    <p className="mt-3 text-sm opacity-90">
                      {execucaoStats.prontoCount} prontos · {execucaoStats.fazendoCount} em
                      andamento · {execucaoStats.pendentes} a fazer
                    </p>
                  </div>

                  <dl className="mt-5 space-y-4 text-sm">
                    <div>
                      <dt className="text-[11px] font-bold uppercase tracking-wide text-bordo-soft">
                        Aulas no desafio
                      </dt>
                      <dd className="mt-1 text-lg font-bold text-bordo-deep">
                        {progresso.n_concluido || 0} concluídas / {progresso.n_aulas || 0} total
                      </dd>
                      <dd className="text-bordo-soft">
                        {progresso.n_em_execucao || 0} em execução · {progresso.n_planejado || 0}{' '}
                        planejada(s)
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[11px] font-bold uppercase tracking-wide text-bordo-soft">
                        Calendário do desafio
                      </dt>
                      <dd className="mt-1 font-semibold text-bordo-deep">
                        {tempo.data_inicio ? formatDate(tempo.data_inicio) : '—'} →{' '}
                        {tempo.data_fim ? formatDate(tempo.data_fim) : '—'}
                      </dd>
                      <dd
                        className={[
                          'mt-1 font-bold',
                          tempo.atrasado ? 'text-rose-700' : 'text-bordo',
                        ].join(' ')}
                      >
                        {tempo.dias_restantes == null
                          ? 'Sem datas suficientes para prazo'
                          : tempo.atrasado
                            ? `${Math.abs(tempo.dias_restantes)} dia(s) em atraso`
                            : tempo.dias_restantes === 0
                              ? 'Encerra hoje'
                              : `${tempo.dias_restantes} dia(s) restantes`}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[11px] font-bold uppercase tracking-wide text-bordo-soft">
                        Tempo restante nos cards
                      </dt>
                      <dd className="mt-1 text-lg font-bold text-bordo-deep">
                        {formatMin(tempo.minutos_restantes)}
                      </dd>
                      <dd className="text-bordo-soft">
                        de {formatMin(tempo.minutos_estimados || tempo.minutos_cards)} estimados
                      </dd>
                    </div>
                  </dl>

                  {!desafioEncerrado ? (
                  <button
                    type="button"
                    className="btn-primary mt-5 w-full !py-3 text-sm"
                    onClick={() => {
                        setRegistroOk('')
                        setShowRegistro(true)
                      }}
                  >
                    Organizar em aulas
                  </button>
                  ) : null}
                  {data?.id_evento_ancora ? (
                    <button
                      type="button"
                      className="btn-ghost mt-2 w-full !py-2.5 text-sm"
                      onClick={openKanban}
                    >
                      Abrir minha mesa
                    </button>
                  ) : null}
                  <p className="mt-3 text-xs leading-relaxed text-bordo-soft">
                    Em execução você pode mudar o plano a qualquer momento: novas aulas entram
                    neste mesmo desafio. As estatísticas da lateral serão refinadas em seguida.
                  </p>
                </div>

                {selectedCard ? (
                  <div className="rounded-2xl border border-bordo/20 bg-white p-5 shadow-soft">
                    <p className="text-xs font-bold uppercase tracking-[0.18em] text-bordo">
                      Card selecionado
                    </p>
                    <p className="mt-2 text-lg font-bold text-bordo-deep">{selectedCard.titulo}</p>
                    {selectedCard.objetivo ? (
                      <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-bordo">
                        {selectedCard.objetivo}
                      </p>
                    ) : null}
                    <p className="mt-3 text-sm text-bordo-soft">
                      {highlightedAulaIds.size
                        ? `${highlightedAulaIds.size} aula(s) em realce na lista.`
                        : 'Nenhuma aula vinculada a este card ainda.'}
                    </p>
                  </div>
                ) : null}
              </aside>
            </div>
          </>
        ) : null}
      </main>

      <CardDetalheModal
        card={cards.find((c) => String(c.id) === String(detalheCardId)) || null}
        aulas={aulas}
        onClose={() => setDetalheCardId(null)}
      />

      <RegistrarAulasModal
        open={showRegistro}
        onClose={() => setShowRegistro(false)}
        desafio={desafio}
        cardsMesa={cards}
        missao={missao}
        planoSession={data?.plano_session || null}
        suggestTurma={suggestTurma}
        onDone={async (res) => {
          const n = (res?.eventos || []).length
          setRegistroOk(
            n
              ? `${n} aula(s) acrescentada(s) ao desafio. O painel foi atualizado.`
              : 'Aulas salvas. O painel foi atualizado.',
          )
          await load()
        }}
      />
    </div>
  )
}
