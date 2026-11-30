import { useMemo, useState } from 'react'

const STORAGE_KEY = 'inove4us.recados.lidos.v1'
const LIMITE_INICIAL = 3

function lerLidos() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    const arr = raw ? JSON.parse(raw) : []
    return new Set(Array.isArray(arr) ? arr.map(String) : [])
  } catch {
    return new Set()
  }
}

function gravarLidos(set) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify([...set].slice(-300)))
  } catch {
    /* sem armazenamento: o "lido" vale só nesta visita */
  }
}

function quando(iso) {
  if (!iso) return null
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return null
  return d.toLocaleString('pt-BR', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'America/Sao_Paulo',
  })
}

const ORIGENS = {
  escola: {
    titulo: 'Da sua escola',
    vazio: null,
    caixa: 'border-teal-200 bg-gradient-to-br from-teal-50 to-white',
    ponto: 'bg-teal-600',
    texto: 'text-teal-900',
    novo: 'bg-teal-700 text-white',
    botao: 'border-teal-300 text-teal-900 hover:bg-teal-50',
  },
  equipe: {
    titulo: 'Da equipe inove4us',
    caixa: 'border-violet-200 bg-gradient-to-br from-violet-50 to-white',
    ponto: 'bg-violet-600',
    texto: 'text-violet-900',
    novo: 'bg-violet-700 text-white',
    botao: 'border-violet-300 text-violet-900 hover:bg-violet-50',
  },
}

function rotuloDoAviso(a) {
  const meta = a.meta && typeof a.meta === 'object' ? a.meta : {}
  if (a.tipo === 'resposta_feedback_nina') return 'Resposta à sua mensagem'
  if (a.tipo === 'resposta_proposta_metodologica') {
    const r = String(meta.resultado || '')
    const res =
      r === 'aprovada' ? 'aprovada' : r === 'adaptada' ? 'adaptada' : r === 'nao_incorporada' ? 'não incorporada agora' : ''
    return res ? `Sua proposta metodológica foi ${res}` : 'Resposta à sua proposta metodológica'
  }
  const alvo = [a.disciplina_nome, a.turma_nome].filter(Boolean).join(', ')
  return alvo ? `Aviso para ${alvo}` : 'Aviso da coordenação'
}

function textoDoAviso(a) {
  const meta = a.meta && typeof a.meta === 'object' ? a.meta : {}
  if (a.tipo === 'resposta_feedback_nina') return meta.retorno_texto || a.texto
  if (a.tipo === 'resposta_proposta_metodologica') return meta.retorno_docente || a.texto
  return a.texto
}

function Faixa({ origem, itens, lidos, onLer }) {
  const e = ORIGENS[origem]
  const [todos, setTodos] = useState(false)
  const novos = itens.filter((a) => !lidos.has(String(a.id))).length
  const visiveis = todos ? itens : itens.slice(0, LIMITE_INICIAL)

  return (
    <section aria-label={e.titulo} className={`rounded-2xl border p-4 shadow-soft sm:p-5 ${e.caixa}`}>
      <div className="flex items-center justify-between gap-3">
        <h2 className={`flex items-center gap-2 text-base font-bold ${e.texto}`}>
          <span className={`inline-block size-2.5 rounded-full ${e.ponto}`} aria-hidden />
          {e.titulo}
        </h2>
        {novos > 0 ? (
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${e.novo}`}>
            {novos === 1 ? '1 novo' : `${novos} novos`}
          </span>
        ) : null}
      </div>
      <ul className="mt-3 space-y-2.5">
        {visiveis.map((a) => {
          const lido = lidos.has(String(a.id))
          const data = quando(a.synced_at || a.criado_em || a.created_at)
          return (
            <li
              key={a.id}
              className={`rounded-xl border bg-white/90 px-3.5 py-3 transition ${
                lido ? 'border-transparent opacity-70' : 'border-white shadow-sm'
              }`}
            >
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
                <p className={`text-sm font-semibold ${e.texto}`}>{rotuloDoAviso(a)}</p>
                {data ? <span className="text-xs text-bordo-soft/80">{data}</span> : null}
              </div>
              <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-bordo-deep/85">
                {textoDoAviso(a)}
              </p>
              {!lido ? (
                <button
                  type="button"
                  onClick={() => onLer(a.id)}
                  className={`mt-2 rounded-lg border bg-white px-3 py-1 text-xs font-semibold transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300 ${e.botao}`}
                >
                  Marcar como lido
                </button>
              ) : null}
            </li>
          )
        })}
      </ul>
      {itens.length > LIMITE_INICIAL ? (
        <button
          type="button"
          onClick={() => setTodos((v) => !v)}
          className={`mt-3 text-xs font-semibold underline underline-offset-4 ${e.texto}`}
        >
          {todos ? 'Mostrar menos' : `Ver todos (${itens.length})`}
        </button>
      ) : null}
      {origem === 'equipe' ? (
        <p className="mt-3 text-xs text-bordo-soft/90">
          Precisa de mais alguma coisa? Abra a Nina e escolha “Preciso de ajuda”.
        </p>
      ) : null}
    </section>
  )
}

/**
 * Recados no topo da Mesa: o que a escola e a equipe inove4us mandaram para o professor.
 * Escola = comunicados fixados e respostas a propostas; equipe = respostas pela Nina.
 */
export default function RecadosMesa({ avisos }) {
  const [lidos, setLidos] = useState(() => lerLidos())

  const { escola, equipe } = useMemo(() => {
    const lista = Array.isArray(avisos) ? [...avisos] : []
    const data = (a) => new Date(a.synced_at || a.criado_em || a.created_at || 0).getTime() || 0
    lista.sort((x, y) => {
      const nx = lidos.has(String(x.id)) ? 1 : 0
      const ny = lidos.has(String(y.id)) ? 1 : 0
      return nx - ny || data(y) - data(x)
    })
    return {
      escola: lista.filter((a) => a.tipo !== 'resposta_feedback_nina'),
      equipe: lista.filter((a) => a.tipo === 'resposta_feedback_nina'),
    }
  }, [avisos, lidos])

  if (!escola.length && !equipe.length) return null

  const ler = (id) =>
    setLidos((prev) => {
      const next = new Set(prev)
      next.add(String(id))
      gravarLidos(next)
      return next
    })

  const duas = escola.length && equipe.length
  return (
    <div className={`mx-auto mb-6 grid max-w-6xl items-start gap-4 print:hidden ${duas ? 'md:grid-cols-2' : ''}`}>
      {escola.length ? <Faixa origem="escola" itens={escola} lidos={lidos} onLer={ler} /> : null}
      {equipe.length ? <Faixa origem="equipe" itens={equipe} lidos={lidos} onLer={ler} /> : null}
    </div>
  )
}
