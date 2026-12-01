import { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../lib/api'
import { CrmEvents, nextAttempt, trackEvent } from '../lib/tracking'
import { isSchemaPendingError, listarMinhasTurmas } from '../services/instituicoesService'

const TURNO_OPTS = [
  { id: 'manha', label: 'Manhã' },
  { id: 'tarde', label: 'Tarde' },
  { id: 'noite', label: 'Noite' },
]

const MODO_OPTS = [
  {
    id: 'continuidade',
    label: 'Prosseguimento',
    hint: 'Mesma turma, mesmo problema: a mesa continua de onde parou.',
  },
  {
    id: 'reinicio',
    label: 'Começar do início',
    hint: 'Outra turma (ou recomeço): mesmo problema, mesa zerada.',
  },
]

const MINUTOS_AULA_PADRAO = 50

function pad2(n) {
  return n < 10 ? `0${n}` : String(n)
}

function isoDe(d) {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

function hojeISO() {
  return isoDe(new Date())
}

function somarDias(iso, dias) {
  const [y, m, d] = String(iso || hojeISO()).split('-').map(Number)
  const dt = new Date(y, (m || 1) - 1, d || 1)
  dt.setDate(dt.getDate() + dias)
  return isoDe(dt)
}

function novaChave() {
  return `s-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`
}

function emptySlot(overrides = {}) {
  return {
    key: novaChave(),
    data: hojeISO(),
    turma: '',
    turno: 'tarde',
    modo_execucao: 'continuidade',
    card_ids: [],
    escopos: {},
    pei: true,
    ...overrides,
  }
}

/** Primeira frase útil (até ~220 caracteres) — vira o escopo sugerido. */
function resumoCurto(texto, limite = 220) {
  const t = String(texto || '').replace(/\s+/g, ' ').trim()
  if (!t) return ''
  const frase = t.match(/^(.{40,}?[.!?])(\s|$)/)
  const base = frase ? frase[1] : t
  return base.length > limite ? `${base.slice(0, limite - 1).trimEnd()}…` : base
}

function aulaIdsDoCard(card) {
  return [
    ...new Set(
      (card?.estados || [])
        .map((st) => Number(st?.id_evento))
        .filter((n) => Number.isFinite(n) && n > 0),
    ),
  ]
}

function ehPei(card) {
  const parent = card?.parent_card_id
  return Boolean(
    (parent != null && String(parent).trim() !== '') ||
      card?.perfil_inclusao ||
      /^adapta[cç][aã]o pei/i.test(String(card?.titulo || '')),
  )
}

/**
 * Junta os cards da mesa (texto final, duração, aulas vinculadas) com o plano do desafio.
 * Separa os cards do método dos cards de adaptação PEI.
 */
function montarCatalogo(desafio, cardsMesa = []) {
  const plan = desafio?.plan_data
  const plano = plan?.plano || plan?.plano_eduscrum || plan || {}
  const doPlano = new Map()
  for (const lista of [plano?.tarefas_kanban, plano?.dinamica_passo_a_passo]) {
    for (const t of Array.isArray(lista) ? lista : []) {
      const id = String(t?.id || '').trim()
      const chave = id || String(t?.titulo || '').trim().toLowerCase()
      if (chave && !doPlano.has(chave)) doPlano.set(chave, t)
    }
  }

  const vistos = new Set()
  const metodo = []
  const pei = []
  const fontes = [...(Array.isArray(cardsMesa) ? cardsMesa : []), ...doPlano.values()]
  for (const t of fontes) {
    const id = String(t?.id || '').trim()
    if (!id || vistos.has(id)) continue
    vistos.add(id)
    const extra = doPlano.get(id) || doPlano.get(String(t?.titulo || '').trim().toLowerCase()) || {}
    const comoFazer = String(
      t.como_executar ||
        t.como_executar_detalhado ||
        extra.como_executar_detalhado ||
        extra.como_executar ||
        extra.mecanica_passo_a_passo ||
        '',
    ).trim()
    const card = {
      id,
      titulo: String(t.titulo || extra.titulo || 'Card').trim() || 'Card',
      objetivo: String(t.objetivo || extra.objetivo || t.descricao || '').trim(),
      comoFazer,
      minutos: Math.max(1, Number(t.duracao_minutos || extra.duracao_minutos) || 10),
      aulasExistentes: aulaIdsDoCard(t).length,
      parentId: t.parent_card_id != null ? String(t.parent_card_id) : '',
      perfil: t.perfil_inclusao || '',
      aluno: t.aluno_nome || '',
    }
    // O texto do card (Como fazer, já adaptado à missão) é mais específico que o objetivo do catálogo.
    card.escopoSugerido = resumoCurto(card.comoFazer) || resumoCurto(card.objetivo) || card.titulo
    if (ehPei(t)) pei.push(card)
    else metodo.push(card)
  }
  return { metodo, pei }
}

/** Texto de referência do card, fechado por padrão (sem prévia), para não repetir o escopo. */
function ReferenciaFechada({ texto, rotulo }) {
  const [aberto, setAberto] = useState(false)
  if (!texto) return null
  return (
    <div className="mt-1.5">
      <button
        type="button"
        onClick={() => setAberto((v) => !v)}
        aria-expanded={aberto}
        className="text-[11px] font-semibold text-bordo underline-offset-2 hover:underline"
      >
        {aberto ? 'Ocultar o como fazer do card' : rotulo}
      </button>
      {aberto ? (
        <p className="mt-1 whitespace-pre-wrap rounded-lg bg-brand-50/60 px-3 py-2 text-[12px] leading-relaxed text-bordo-soft">
          {texto}
        </p>
      ) : null}
    </div>
  )
}

function TextoRecolhivel({ texto, linhas = 2, rotulo = 'Ver mais' }) {
  const [aberto, setAberto] = useState(false)
  if (!texto) return null
  const longo = texto.length > 160
  return (
    <div className="mt-1">
      <p
        className={`whitespace-pre-wrap text-[12px] leading-relaxed text-bordo-soft ${
          !aberto && longo ? (linhas === 3 ? 'line-clamp-3' : 'line-clamp-2') : ''
        }`}
      >
        {texto}
      </p>
      {longo ? (
        <button
          type="button"
          onClick={() => setAberto((v) => !v)}
          className="mt-0.5 text-[11px] font-semibold text-bordo underline-offset-2 hover:underline"
        >
          {aberto ? 'Mostrar menos' : rotulo}
        </button>
      ) : null}
    </div>
  )
}

/**
 * Acrescentar / ratificar aulas em um desafio já existente (ou primeiro registro).
 * Cada aula recebe os cards que serão trabalhados nela; o escopo vem pronto do texto do card.
 */
export default function RegistrarAulasModal({
  open,
  onClose,
  onDone,
  desafio,
  cardsMesa = [],
  missao = '',
  planoSession = null,
  suggestTurma = '',
}) {
  const [slots, setSlots] = useState(() => [emptySlot()])
  const [busy, setBusy] = useState(false)
  const [erro, setErro] = useState('')
  const [turmasCadastro, setTurmasCadastro] = useState([])
  const [turmasLoading, setTurmasLoading] = useState(false)
  const [missaoAberta, setMissaoAberta] = useState(false)
  const [minutosAula, setMinutosAula] = useState(MINUTOS_AULA_PADRAO)
  const [intervaloDias, setIntervaloDias] = useState(7)

  const { metodo: catalogo, pei: cardsPei } = useMemo(
    () => montarCatalogo(desafio, cardsMesa),
    [desafio, cardsMesa],
  )
  const porId = useMemo(() => {
    const m = new Map()
    for (const c of [...catalogo, ...cardsPei]) m.set(c.id, c)
    return m
  }, [catalogo, cardsPei])

  // Desafio que já tem aulas: a aula nova continua o quadro (não zera o andamento dos cards).
  const jaTemAulas = catalogo.some((c) => c.aulasExistentes > 0)

  useEffect(() => {
    if (!open) return
    setErro('')
    setMissaoAberta(false)
    setSlots([
      emptySlot({
        turma: suggestTurma || '',
        modo_execucao: suggestTurma || jaTemAulas ? 'continuidade' : 'reinicio',
      }),
    ])
    let cancelled = false
    setTurmasLoading(true)
    listarMinhasTurmas()
      .then((data) => {
        if (cancelled) return
        setTurmasCadastro(Array.isArray(data?.turmas) ? data.turmas : [])
      })
      .catch((err) => {
        if (cancelled) return
        if (!isSchemaPendingError(err)) {
          console.warn('[RegistrarAulasModal] turmas:', err?.message)
        }
        setTurmasCadastro([])
      })
      .finally(() => {
        if (!cancelled) setTurmasLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [open, suggestTurma, desafio?.id, jaTemAulas])

  useEffect(() => {
    if (!open) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [open])

  /** Em qual aula (índice) deste formulário cada card já está. */
  const alocacao = useMemo(() => {
    const m = new Map()
    slots.forEach((s, i) => {
      for (const id of s.card_ids || []) {
        if (!m.has(id)) m.set(id, [])
        m.get(id).push(i)
      }
    })
    return m
  }, [slots])

  const semAula = catalogo.filter((c) => !alocacao.has(c.id) && c.aulasExistentes === 0)

  if (!open || typeof document === 'undefined') return null

  const tituloCurto = (() => {
    const base = String(desafio?.titulo || missao || '').replace(/\s+/g, ' ').trim()
    const semPrefixo = base.replace(/^miss[aã]o:\s*/i, '')
    return semPrefixo.length > 90 ? `${semPrefixo.slice(0, 89).trimEnd()}…` : semPrefixo
  })()

  function updateSlot(key, patch) {
    setSlots((prev) => prev.map((s) => (s.key === key ? { ...s, ...patch } : s)))
  }

  function toggleCard(key, card) {
    setSlots((prev) =>
      prev.map((s) => {
        if (s.key !== key) return s
        const ids = [...(s.card_ids || [])]
        const escopos = { ...(s.escopos || {}) }
        const idx = ids.indexOf(card.id)
        if (idx >= 0) {
          ids.splice(idx, 1)
          delete escopos[card.id]
        } else {
          ids.push(card.id)
          escopos[card.id] = escopos[card.id] || card.escopoSugerido
        }
        return { ...s, card_ids: ids, escopos }
      }),
    )
  }

  function updateEscopo(key, cardId, nota) {
    setSlots((prev) =>
      prev.map((s) =>
        s.key === key ? { ...s, escopos: { ...(s.escopos || {}), [cardId]: nota } } : s,
      ),
    )
  }

  /** Distribui os cards ainda sem aula, na ordem do método, respeitando o tempo de cada aula. */
  function distribuirAutomatico() {
    const pendentes = catalogo.filter((c) => !alocacao.has(c.id) && c.aulasExistentes === 0)
    if (!pendentes.length) {
      setErro(
        'Todos os cards já têm aula. Para uma aula a mais, escolha abaixo os cards que a turma vai retomar e diga o que ela faz em cada um.',
      )
      return
    }
    setErro('')
    const lista = pendentes
    const limite = Math.max(15, Number(minutosAula) || MINUTOS_AULA_PADRAO)
    const grupos = []
    let atual = []
    let soma = 0
    for (const c of lista) {
      if (atual.length && soma + c.minutos > limite) {
        grupos.push(atual)
        atual = []
        soma = 0
      }
      atual.push(c)
      soma += c.minutos
    }
    if (atual.length) grupos.push(atual)

    setSlots((prev) => {
      const base = prev[prev.length - 1] || emptySlot()
      const aproveitaPrimeira = prev.length === 1 && !(prev[0].card_ids || []).length
      const inicio = aproveitaPrimeira ? prev[0] : null
      const dataInicial = inicio ? inicio.data : somarDias(base.data, Number(intervaloDias) || 7)
      const novos = grupos.map((g, i) =>
        emptySlot({
          ...(i === 0 && inicio ? { key: inicio.key } : {}),
          data: somarDias(dataInicial, i * (Number(intervaloDias) || 7)),
          turma: (inicio || base).turma || suggestTurma || '',
          turno: (inicio || base).turno || 'tarde',
          modo_execucao: i === 0 && inicio ? inicio.modo_execucao : 'continuidade',
          card_ids: g.map((c) => c.id),
          escopos: Object.fromEntries(g.map((c) => [c.id, c.escopoSugerido])),
        }),
      )
      return aproveitaPrimeira ? novos : [...prev, ...novos]
    })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setErro('')
    if (!catalogo.length) {
      setErro('Não há cards no plano para associar.')
      return
    }
    const aulas = slots.map((s, idx) => {
      const ids = (s.card_ids || []).map(String)
      const escopos = { ...(s.escopos || {}) }
      // Adaptações PEI acompanham a aula: as do card escolhido e as gerais do desafio.
      if (s.pei && ids.length) {
        for (const p of cardsPei) {
          const ligado = p.parentId ? ids.includes(p.parentId) : true
          if (ligado && !ids.includes(p.id)) {
            ids.push(p.id)
            const pai = p.parentId ? porId.get(p.parentId)?.titulo : ''
            escopos[p.id] = pai
              ? `Adaptação PEI aplicada junto com «${pai}».`
              : `Adaptações PEI do desafio aplicadas na aula ${idx + 1}.`
          }
        }
      }
      return {
        data: s.data,
        turma: (s.turma || '').trim(),
        turno: s.turno,
        modo_execucao: s.modo_execucao,
        card_ids: ids,
        escopos,
      }
    })
    for (const [i, a] of aulas.entries()) {
      const nome = `Aula ${i + 1}`
      if (!a.data) return setErro(`${nome}: informe a data.`)
      if (!a.turma) return setErro(`${nome}: informe a turma.`)
      if (!a.card_ids.length) return setErro(`${nome}: escolha ao menos um card.`)
      for (const cid of a.card_ids) {
        if (!String(a.escopos[cid] || '').trim()) {
          const titulo = porId.get(cid)?.titulo || cid
          return setErro(`${nome}: diga o que a turma faz em «${titulo}».`)
        }
      }
    }

    const missaoTxt = (missao || desafio?.titulo || 'Aula · método inove4us').trim()
    const titulo = `Método inove4us · ${tituloCurto || 'Desafio'}`

    setBusy(true)
    try {
      const planData = desafio?.plan_data || null
      const hipotese = desafio?.hipotese || planData?.hipotese || ''
      const problema = desafio?.problema || planData?.problema || ''
      const data = await api.registrarAulas({
        aulas,
        titulo,
        desafio_id: desafio?.id || undefined,
        nota_texto: [
          hipotese ? `Hipótese: ${hipotese}` : null,
          problema ? `Problema: ${problema}` : null,
        ]
          .filter(Boolean)
          .join('\n'),
        plano_session: planoSession || undefined,
        ...(desafio?.disciplina_id != null ? { disciplina_id: desafio.disciplina_id } : {}),
        ...(desafio?.causas != null ? { causas: desafio.causas } : {}),
        meta_json: {
          missao: missaoTxt,
          hipotese: hipotese || '',
          problema: problema || '',
          ...(desafio?.id ? { desafio_id: desafio.id } : {}),
        },
        plan_data: planData,
        // Mantém a coluna em que cada card está — registrar mais aulas não volta tudo para "Para fazer".
        kanban_state: {
          tarefas: (Array.isArray(cardsMesa) && cardsMesa.length
            ? cardsMesa.map(({ estados: _estados, ...t }) => t)
            : catalogo.map((c) => ({ id: c.id, titulo: c.titulo, objetivo: c.objetivo }))
          ).map((t) => ({ ...t, coluna: t.coluna || 'para_fazer' })),
        },
        tema: desafio?.tema || undefined,
      })
      onDone?.(data)
      onClose?.()
    } catch (err) {
      if (err?.status === 409) {
        const first = slots[0]
        void trackEvent(CrmEvents.AULA_AGENDAR_CONFLITO, {
          dados: {
            turma_id: null,
            data: first?.data || null,
            tentativa_n: nextAttempt(`conflito-reg:${first?.turma || ''}:${first?.data || ''}`),
          },
        })
      }
      setErro(err?.message || 'Falha ao registrar aulas.')
    } finally {
      setBusy(false)
    }
  }

  const nPeiGerais = cardsPei.filter((p) => !p.parentId).length

  return createPortal(
    <div
      className="fixed inset-0 z-[200] flex items-start justify-center overflow-y-auto bg-bordo-deep/55 p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="registrar-aulas-title"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) e.currentTarget.dataset.closeOnClick = '1'
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget && e.currentTarget.dataset.closeOnClick === '1' && !busy) {
          onClose?.()
        }
        delete e.currentTarget.dataset.closeOnClick
      }}
    >
      <form
        onSubmit={handleSubmit}
        onMouseDown={(e) => e.stopPropagation()}
        onClick={(e) => e.stopPropagation()}
        className="my-2 flex w-full max-w-3xl flex-col rounded-2xl border border-brand-200 bg-white shadow-soft sm:my-4"
        style={{ maxHeight: 'min(94vh, 960px)' }}
      >
        <div className="border-b border-brand-100 px-5 pb-4 pt-5 sm:px-6">
          <h2 id="registrar-aulas-title" className="font-display text-2xl font-bold text-bordo-deep">
            Organizar o desafio em aulas
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-bordo-soft">
            Cada aula leva os cards que serão trabalhados nela. O que a turma faz em cada card já vem
            do próprio card — ajuste se quiser.
          </p>
          {tituloCurto ? (
            <div className="mt-3 rounded-xl bg-brand-50 px-4 py-2.5 text-sm text-bordo">
              <span className="font-semibold">Desafio:</span> {tituloCurto}
              {missao && missao.length > tituloCurto.length ? (
                <>
                  {' '}
                  <button
                    type="button"
                    onClick={() => setMissaoAberta((v) => !v)}
                    className="text-xs font-semibold underline underline-offset-2"
                    aria-expanded={missaoAberta}
                  >
                    {missaoAberta ? 'ocultar missão' : 'ver missão completa'}
                  </button>
                  {missaoAberta ? (
                    <p className="mt-2 max-h-48 overflow-y-auto whitespace-pre-wrap text-[13px] leading-relaxed text-bordo-soft">
                      {missao}
                    </p>
                  ) : null}
                </>
              ) : null}
            </div>
          ) : null}

          <div className="mt-3 flex flex-wrap items-end gap-x-3 gap-y-2 rounded-xl border border-dashed border-brand-200 px-4 py-3">
            <div className="w-full text-sm text-bordo-deep">
              <p className="font-semibold">Montar as aulas automaticamente</p>
              <p className="text-xs text-bordo-soft">
                Distribui os cards ainda sem aula, na ordem do método, cabendo no tempo de cada aula.
              </p>
            </div>
            <label className="text-xs text-bordo-soft">
              Minutos por aula
              <input
                type="number"
                min={15}
                max={240}
                step={5}
                value={minutosAula}
                onChange={(e) => setMinutosAula(e.target.value)}
                className="field-input mt-1 !w-24 !py-1.5"
              />
            </label>
            <label className="text-xs text-bordo-soft">
              Uma aula a cada
              <select
                value={intervaloDias}
                onChange={(e) => setIntervaloDias(Number(e.target.value))}
                className="field-input mt-1 !w-32 !py-1.5"
              >
                <option value={1}>1 dia</option>
                <option value={2}>2 dias</option>
                <option value={7}>1 semana</option>
                <option value={14}>2 semanas</option>
              </select>
            </label>
            <button type="button" onClick={distribuirAutomatico} className="btn-ghost ml-auto !py-2 text-sm" disabled={busy}>
              Montar aulas
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4 sm:px-6">
          <ol className="space-y-4">
            {slots.map((slot, idx) => {
              const minutos = (slot.card_ids || []).reduce((n, id) => n + (porId.get(id)?.minutos || 0), 0)
              const limite = Math.max(15, Number(minutosAula) || MINUTOS_AULA_PADRAO)
              return (
                <li key={slot.key} className="rounded-xl border border-brand-100 bg-brand-50/40 p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <p className="font-display text-lg font-bold text-bordo-deep">Aula {idx + 1}</p>
                    <div className="flex items-center gap-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          minutos > limite ? 'bg-amber-100 text-amber-900' : 'bg-white text-bordo-soft ring-1 ring-brand-100'
                        }`}
                        title="Soma da duração dos cards escolhidos"
                      >
                        {(slot.card_ids || []).length} {(slot.card_ids || []).length === 1 ? 'card' : 'cards'} · {minutos} de {limite} min
                      </span>
                      {slots.length > 1 ? (
                        <button
                          type="button"
                          className="text-xs font-semibold text-rose-700 hover:underline"
                          onClick={() => setSlots((prev) => (prev.length <= 1 ? prev : prev.filter((s) => s.key !== slot.key)))}
                        >
                          Remover
                        </button>
                      ) : null}
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-4">
                    <label className="text-xs font-semibold text-bordo-soft">
                      Data
                      <input
                        type="date"
                        className="field-input mt-1 !py-2"
                        value={slot.data}
                        onChange={(e) => updateSlot(slot.key, { data: e.target.value })}
                        required
                        disabled={busy}
                      />
                    </label>
                    <label className="text-xs font-semibold text-bordo-soft sm:col-span-2">
                      Turma
                      {turmasCadastro.length > 0 ? (
                        <select
                          className="field-input mt-1 !py-2"
                          value={slot.turma}
                          onChange={(e) => updateSlot(slot.key, { turma: e.target.value })}
                          required
                          disabled={busy || turmasLoading}
                        >
                          <option value="">Escolha a turma…</option>
                          {turmasCadastro.map((t) => (
                            <option key={t.id || `${t.nome}-${t.curso_id}`} value={t.nome}>
                              {[t.disciplina_nome, t.curso_nome, t.nome, t.turno].filter(Boolean).join(' · ')}
                            </option>
                          ))}
                          {slot.turma && !turmasCadastro.some((t) => t.nome === slot.turma) ? (
                            <option value={slot.turma}>{slot.turma} (livre)</option>
                          ) : null}
                        </select>
                      ) : (
                        <input
                          className="field-input mt-1 !py-2"
                          value={slot.turma}
                          onChange={(e) => updateSlot(slot.key, { turma: e.target.value })}
                          placeholder={turmasLoading ? 'Carregando turmas…' : 'Ex.: 1ª série A'}
                          required
                          disabled={busy}
                        />
                      )}
                    </label>
                    <label className="text-xs font-semibold text-bordo-soft">
                      Turno
                      <select
                        className="field-input mt-1 !py-2"
                        value={slot.turno}
                        onChange={(e) => updateSlot(slot.key, { turno: e.target.value })}
                        disabled={busy}
                      >
                        {TURNO_OPTS.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.label}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-bordo-soft">
                    {MODO_OPTS.map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        aria-pressed={slot.modo_execucao === m.id}
                        onClick={() => updateSlot(slot.key, { modo_execucao: m.id })}
                        className={`rounded-full border px-3 py-1 font-semibold transition ${
                          slot.modo_execucao === m.id
                            ? 'border-transparent bg-bordo text-white'
                            : 'border-brand-200 bg-white text-bordo hover:bg-brand-50'
                        }`}
                      >
                        {m.label}
                      </button>
                    ))}
                    <span>{MODO_OPTS.find((m) => m.id === slot.modo_execucao)?.hint}</span>
                  </div>

                  <p className="mt-4 text-sm font-semibold text-bordo-deep">Cards desta aula</p>
                  <ul className="mt-2 space-y-2">
                    {catalogo.map((card) => {
                      const marcado = (slot.card_ids || []).includes(card.id)
                      const outras = (alocacao.get(card.id) || []).filter((i) => i !== idx)
                      const checkId = `mesa-card-${slot.key}-${card.id}`
                      const escopoId = `mesa-escopo-${slot.key}-${card.id}`
                      const peiDoCard = cardsPei.filter((p) => p.parentId === card.id)
                      return (
                        <li
                          key={`${slot.key}-${card.id}`}
                          className={`rounded-lg border bg-white p-3 transition ${
                            marcado ? 'border-bordo/30 shadow-sm' : 'border-transparent'
                          }`}
                        >
                          <div className="flex items-start gap-2.5">
                            <input
                              id={checkId}
                              type="checkbox"
                              className="mt-1 size-4 accent-[#7f1d1d]"
                              checked={marcado}
                              onChange={() => toggleCard(slot.key, card)}
                              disabled={busy}
                            />
                            <div className="min-w-0 flex-1">
                              <label htmlFor={checkId} className="flex cursor-pointer flex-wrap items-baseline gap-x-2 gap-y-1">
                                <span className="text-sm font-semibold text-bordo-deep">{card.titulo}</span>
                                <span className="text-xs text-bordo-soft">{card.minutos} min</span>
                                {outras.length ? (
                                  <span className="rounded-full bg-sky-50 px-2 py-0.5 text-[11px] font-semibold text-sky-800 ring-1 ring-sky-100">
                                    também na Aula {outras.map((i) => i + 1).join(', ')}
                                  </span>
                                ) : null}
                                {card.aulasExistentes ? (
                                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800 ring-1 ring-emerald-100">
                                    já em {card.aulasExistentes} {card.aulasExistentes === 1 ? 'aula' : 'aulas'}
                                  </span>
                                ) : null}
                                {peiDoCard.length ? (
                                  <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-900 ring-1 ring-amber-100">
                                    + adaptação PEI
                                  </span>
                                ) : null}
                              </label>
                              {card.objetivo ? <p className="mt-0.5 text-[12px] text-bordo-soft">{card.objetivo}</p> : null}
                              {!marcado && card.comoFazer ? (
                                <TextoRecolhivel texto={card.comoFazer} rotulo="Ver como fazer" />
                              ) : null}
                              {marcado ? (
                                <div className="mt-2">
                                  <label htmlFor={escopoId} className="text-[11px] font-semibold text-bordo-soft">
                                    O que esta turma faz neste card
                                  </label>
                                  <p className="text-[11px] text-bordo-soft/80">
                                    Começa com o início do “como fazer” do card. Fica salvo só nesta aula — o card não muda.
                                  </p>
                                  <textarea
                                    id={escopoId}
                                    className="field-input mt-1 !py-2 text-sm"
                                    rows={3}
                                    value={slot.escopos?.[card.id] ?? ''}
                                    onChange={(e) => updateEscopo(slot.key, card.id, e.target.value)}
                                    required
                                    disabled={busy}
                                  />
                                  <ReferenciaFechada texto={card.comoFazer} rotulo="Ver o como fazer completo do card" />
                                </div>
                              ) : null}
                            </div>
                          </div>
                        </li>
                      )
                    })}
                  </ul>

                  {cardsPei.length ? (
                    <label className="mt-3 flex items-start gap-2.5 rounded-lg bg-amber-50/70 px-3 py-2 text-[13px] text-amber-950">
                      <input
                        type="checkbox"
                        className="mt-0.5 size-4 accent-amber-700"
                        checked={slot.pei}
                        onChange={(e) => updateSlot(slot.key, { pei: e.target.checked })}
                        disabled={busy}
                      />
                      <span>
                        <span className="font-semibold">Levar as adaptações PEI para esta aula</span>
                        <span className="block text-xs text-amber-900/80">
                          {nPeiGerais
                            ? `${nPeiGerais} ${nPeiGerais === 1 ? 'adaptação geral' : 'adaptações gerais'} do desafio, mais as dos cards escolhidos.`
                            : 'As adaptações dos cards escolhidos entram junto.'}
                        </span>
                      </span>
                    </label>
                  ) : null}
                </li>
              )
            })}
          </ol>

          <button
            type="button"
            className="btn-ghost mt-4 w-full !py-2.5 text-sm"
            onClick={() =>
              setSlots((prev) => {
                const ult = prev[prev.length - 1]
                return [
                  ...prev,
                  emptySlot({
                    data: somarDias(ult?.data, Number(intervaloDias) || 7),
                    turma: ult?.turma || suggestTurma || '',
                    turno: ult?.turno || 'tarde',
                    modo_execucao: 'continuidade',
                  }),
                ]
              })
            }
            disabled={busy}
          >
            + Outra aula
          </button>
        </div>

        <div className="border-t border-brand-100 px-5 py-4 sm:px-6">
          <p className="text-xs text-bordo-soft" aria-live="polite">
            {semAula.length
              ? `${semAula.length} ${semAula.length === 1 ? 'card ainda sem aula' : 'cards ainda sem aula'}: ${semAula
                  .map((c) => c.titulo)
                  .join(', ')}.`
              : 'Todos os cards do método têm aula.'}
          </p>
          {erro ? (
            <p role="alert" className="mt-2 rounded-lg bg-rose-50 px-3 py-2 text-sm font-semibold text-rose-700">
              {erro}
            </p>
          ) : null}
          <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:justify-end">
            <button type="button" className="btn-ghost min-h-[44px] w-full sm:w-auto" disabled={busy} onClick={() => !busy && onClose?.()}>
              Cancelar
            </button>
            <button type="submit" className="btn-primary min-h-[44px] w-full sm:w-auto" disabled={busy}>
              {busy ? 'Salvando…' : slots.length === 1 ? 'Salvar a aula' : `Salvar as ${slots.length} aulas`}
            </button>
          </div>
        </div>
      </form>
    </div>,
    document.body,
  )
}
