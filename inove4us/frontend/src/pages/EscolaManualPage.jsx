import { Fragment, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import BrandLogo from '../components/BrandLogo'
import { AJUDA, PARTES, TAREFAS, ZONA } from '../lib/manualGestor'

/**
 * /escola — manual prático do gestor do inove4us School (público, sem login).
 * Separado do manual do professor (/treinamento): mesma estrutura por tarefa, identidade do School (verde-petróleo).
 * Conteúdo em lib/manualGestor.js. A parte do Editor Pedagógico tem destaque e um mapa de como ele chega à Mesa.
 */

const SCHOOL_ACESSO = 'https://school.inove4us.com.br/acesso'

/** **negrito**, [[Botão]] e {{Campo}} → elementos com a cara da interface do School. */
function Texto({ children }) {
  const partes = String(children || '').split(/(\*\*[^*]+\*\*|\[\[[^\]]+\]\]|\{\{[^}]+\}\})/g)
  return partes.map((p, i) => {
    if (p.startsWith('**')) return <strong key={i} className="font-semibold text-teal-950">{p.slice(2, -2)}</strong>
    if (p.startsWith('[[')) {
      return (
        <span
          key={i}
          className="mx-0.5 inline-block whitespace-nowrap rounded-md border border-teal-700/30 bg-white px-1.5 py-px align-baseline text-[0.92em] font-semibold text-teal-800 shadow-[0_1px_0_rgba(15,118,110,0.3)]"
        >
          {p.slice(2, -2)}
        </span>
      )
    }
    if (p.startsWith('{{')) {
      return (
        <span key={i} className="rounded bg-teal-50 px-1 font-medium text-teal-950 [box-decoration-break:clone]">
          {p.slice(2, -2)}
        </span>
      )
    }
    return <Fragment key={i}>{p}</Fragment>
  })
}

const TOM_ZONA = {
  todas: 'bg-stone-100 text-stone-700',
  administrativo: 'bg-slate-100 text-slate-800 ring-1 ring-slate-300',
  operacional: 'bg-sky-50 text-sky-900 ring-1 ring-sky-200',
  pedagogico: 'bg-teal-50 text-teal-900 ring-1 ring-teal-200',
}

function Caminho({ itens }) {
  return (
    <p className="mt-3 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-sm text-stone-500" aria-label="Caminho">
      {itens.map((it, i) => (
        <Fragment key={it}>
          {i > 0 ? <span aria-hidden className="text-teal-300">›</span> : null}
          <span className={i === itens.length - 1 ? 'font-semibold text-teal-800' : ''}>{it}</span>
        </Fragment>
      ))}
    </p>
  )
}

function Print({ print }) {
  const [falhou, setFalhou] = useState(false)
  if (!print || falhou) return null
  return (
    <figure className={`mt-6 ${print.estreito ? 'max-w-sm' : ''}`}>
      <a href={print.src} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-xl border border-stone-200 bg-stone-50 shadow-sm">
        <img
          src={print.src}
          alt={print.legenda}
          width={print.w}
          height={print.h}
          loading="lazy"
          onError={() => setFalhou(true)}
          className="block h-auto w-full"
        />
      </a>
      <figcaption className="mt-2 text-xs text-stone-500">{print.legenda} Toque para ampliar.</figcaption>
    </figure>
  )
}

/** Mapa do Editor Pedagógico: o que a escola define e onde aparece para o professor. */
function MapaEditor() {
  const blocos = [
    ['Padrão original inove4us', '39 metodologias de referência, em 4 famílias. Não muda.'],
    ['Versão da escola', 'O roteiro do jeito da escola. É o que o professor lê.'],
    ['Mesa do professor', 'Dia a Dia e Desafio, com a “regra da escola” em cada metodologia.'],
  ]
  const laterais = [
    ['Interruptores', 'Habilitar no Dia a Dia / no Desafio decide o que aparece na lista do professor.'],
    ['Sugestões dos professores', 'Voltam da sala para a coordenação e podem virar a nova versão da escola.'],
    ['PEI e diretrizes AEE', 'Viram o card adaptado que o professor recebe para a turma com aluno em PEI.'],
  ]
  return (
    <div className="mt-6 rounded-2xl border border-teal-200 bg-white p-4 sm:p-6" aria-label="Como o Editor Pedagógico chega à Mesa">
      <ol className="grid gap-3 sm:grid-cols-[1fr_auto_1fr_auto_1fr] sm:items-stretch">
        {blocos.map(([t, d], i) => (
          <Fragment key={t}>
            {i > 0 ? (
              <li aria-hidden className="flex items-center justify-center text-2xl text-teal-400">
                <span className="sm:hidden">↓</span>
                <span className="hidden sm:inline">→</span>
              </li>
            ) : null}
            <li
              className={`rounded-xl px-4 py-3 ${
                i === 1 ? 'bg-teal-800 text-white' : i === 2 ? 'bg-teal-50 text-teal-950 ring-1 ring-teal-200' : 'bg-stone-100 text-stone-800'
              }`}
            >
              <p className="font-display text-base font-bold">{t}</p>
              <p className={`mt-1 text-sm leading-snug ${i === 1 ? 'text-teal-50' : ''}`}>{d}</p>
            </li>
          </Fragment>
        ))}
      </ol>
      <ul className="mt-4 grid gap-3 border-t border-teal-100 pt-4 sm:grid-cols-3">
        {laterais.map(([t, d]) => (
          <li key={t} className="text-sm leading-snug">
            <span className="font-semibold text-teal-900">{t}. </span>
            <span className="text-stone-700">{d}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Tarefa({ t, indice }) {
  return (
    <article id={t.id} className="scroll-mt-24 border-t border-teal-100 py-10 first:border-t-0 first:pt-4 print:break-inside-avoid-page">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold tabular-nums text-teal-700">{indice}</span>
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${TOM_ZONA[t.zona]}`}>{ZONA[t.zona]}</span>
      </div>
      <h3 className="mt-2 font-display text-2xl font-bold leading-snug text-teal-950">{t.titulo}</h3>
      <p className="mt-2 max-w-[68ch] leading-relaxed text-stone-700">
        <Texto>{t.paraQue}</Texto>
      </p>
      <Caminho itens={t.caminho} />

      {t.id === 'editor-como-funciona' ? <MapaEditor /> : null}

      <ol className="mt-6 max-w-[70ch] space-y-4">
        {t.passos.map((p, i) => (
          <li key={i} className="flex gap-3">
            <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-teal-800 text-sm font-bold text-white">
              {i + 1}
            </span>
            <p className="leading-relaxed text-stone-800">
              <Texto>{p}</Texto>
            </p>
          </li>
        ))}
      </ol>

      <Print print={t.print} />

      <div className="mt-6 grid max-w-[70ch] gap-4">
        <div className="rounded-xl border-l-4 border-emerald-500 bg-emerald-50/70 px-4 py-3">
          <p className="text-sm font-semibold text-emerald-900">Deu certo quando</p>
          <p className="mt-1 text-sm leading-relaxed text-emerald-950">
            <Texto>{t.deuCerto}</Texto>
          </p>
        </div>
        {t.seTravar?.length ? (
          <div className="rounded-xl border border-stone-200 bg-white px-4 py-3">
            <p className="text-sm font-semibold text-teal-950">Se travar</p>
            <dl className="mt-2 space-y-3">
              {t.seTravar.map(([problema, saida]) => (
                <div key={problema}>
                  <dt className="text-sm font-semibold text-stone-800">
                    <Texto>{problema}</Texto>
                  </dt>
                  <dd className="mt-0.5 text-sm leading-relaxed text-stone-700">
                    <Texto>{saida}</Texto>
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        ) : null}
      </div>
    </article>
  )
}

export default function EscolaManualPage() {
  const [ativa, setAtiva] = useState('')
  const { hash } = useLocation()

  useEffect(() => {
    const alvo = decodeURIComponent(String(hash || '').slice(1))
    if (!alvo) return
    const t = window.setTimeout(() => document.getElementById(alvo)?.scrollIntoView({ block: 'start' }), 60)
    return () => window.clearTimeout(t)
  }, [hash])

  useEffect(() => {
    document.title = 'Manual do gestor · inove4us School'
    const obs = new IntersectionObserver(
      (entradas) => {
        const vis = entradas.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0]
        if (vis) setAtiva(vis.target.id)
      },
      { rootMargin: '-20% 0px -70% 0px' },
    )
    TAREFAS.forEach((t) => {
      const el = document.getElementById(t.id)
      if (el) obs.observe(el)
    })
    return () => obs.disconnect()
  }, [])

  const numero = {}
  PARTES.forEach((p, pi) => {
    TAREFAS.filter((t) => t.parte === p.id).forEach((t, k) => {
      numero[t.id] = `${pi + 1}.${k + 1}`
    })
  })

  return (
    <div className="min-h-screen bg-[#f7faf9] text-stone-900">
      <header className="sticky top-0 z-30 border-b border-teal-100 bg-white/90 backdrop-blur print:static">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-2 sm:px-6">
          <a href="/" className="flex items-center gap-3" aria-label="inove4us">
            <BrandLogo variant="internal" className="h-12 w-auto object-contain" />
            <span className="hidden text-sm font-semibold text-teal-900 sm:inline">School · Manual do gestor</span>
          </a>
          <a href={SCHOOL_ACESSO} className="rounded-lg bg-teal-800 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-900 print:hidden">
            Entrar no School
          </a>
        </div>
      </header>

      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <section className="pb-6 pt-10 sm:pt-14">
          <p className="text-sm font-semibold text-teal-700">inove4us School</p>
          <h1 className="mt-1 max-w-[20ch] font-display text-4xl font-bold leading-tight text-teal-950 sm:text-5xl">Manual do gestor</h1>
          <p className="mt-4 max-w-[62ch] text-lg leading-relaxed text-stone-700">
            O passo a passo da direção, da coordenação e da secretaria no School, com os nomes dos botões como aparecem na tela. Os
            botões aparecem assim: <Texto>[[Salvar]]</Texto>. Campos e áreas da tela, assim: <Texto>{'{{Estrutura Acadêmica}}'}</Texto>.
          </p>

          <div className="mt-8 max-w-3xl rounded-2xl border border-teal-200 bg-white p-5">
            <p className="text-sm font-semibold text-teal-900">Ordem recomendada para começar</p>
            <ol className="mt-2 grid gap-x-6 gap-y-1 text-sm text-stone-700 sm:grid-cols-2">
              {[
                ['periodo', 'Período letivo'],
                ['estrutura', 'Cursos, disciplinas e turmas'],
                ['convidar', 'Convidar os professores'],
                ['alocacao', 'Alocar os professores'],
                ['alunos', 'Cadastrar os alunos'],
                ['editor-como-funciona', 'Editor Pedagógico'],
              ].map(([id, rotulo], i) => (
                <li key={id}>
                  <a href={`#${id}`} className="hover:text-teal-800">
                    <span className="mr-1 font-semibold tabular-nums text-teal-700">{i + 1}.</span>
                    {rotulo}
                  </a>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <nav className="sticky top-[57px] z-20 -mx-4 overflow-x-auto border-y border-teal-100 bg-[#f7faf9]/95 px-4 py-2 backdrop-blur lg:hidden print:hidden" aria-label="Partes do manual">
          <div className="flex gap-2">
            {PARTES.map((p, i) => (
              <a
                key={p.id}
                href={`#parte-${p.id}`}
                className={`whitespace-nowrap rounded-full border px-3 py-1 text-sm font-semibold ${
                  p.destaque ? 'border-teal-800 bg-teal-800 text-white' : 'border-teal-200 bg-white text-teal-900'
                }`}
              >
                {i + 1}. {p.nome}
              </a>
            ))}
          </div>
        </nav>

        <div className="grid gap-10 pb-20 lg:grid-cols-[240px_1fr]">
          <aside className="hidden lg:block print:hidden">
            <nav className="sticky top-24 max-h-[calc(100vh-7rem)] space-y-6 overflow-y-auto pb-6 text-sm" aria-label="Índice">
              {PARTES.map((p, i) => (
                <div key={p.id}>
                  <a href={`#parte-${p.id}`} className="font-display text-base font-bold text-teal-950">
                    {i + 1}. {p.nome}
                    {p.destaque ? <span className="ml-2 rounded-full bg-teal-800 px-2 py-0.5 align-middle font-sans text-[10px] font-semibold text-white">central</span> : null}
                  </a>
                  <ul className="mt-2 space-y-1 border-l border-teal-100">
                    {TAREFAS.filter((t) => t.parte === p.id).map((t) => (
                      <li key={t.id}>
                        <a
                          href={`#${t.id}`}
                          className={`-ml-px block border-l-2 py-0.5 pl-3 leading-snug transition ${
                            ativa === t.id ? 'border-teal-800 font-semibold text-teal-900' : 'border-transparent text-stone-500 hover:text-teal-900'
                          }`}
                        >
                          {t.titulo}
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </nav>
          </aside>

          <main className="min-w-0">
            {PARTES.map((p, i) => (
              <section key={p.id} id={`parte-${p.id}`} className="scroll-mt-24 pt-8">
                {p.destaque ? (
                  <div className="rounded-2xl bg-teal-900 px-5 py-7 text-white sm:px-8 sm:py-9">
                    <p className="text-sm font-semibold text-teal-200">Parte {i + 1} · a parte central da gestão pedagógica</p>
                    <h2 className="mt-1 font-display text-4xl font-bold">{p.nome}</h2>
                    <p className="mt-3 max-w-[62ch] text-lg leading-relaxed text-teal-50">{p.resumo}</p>
                  </div>
                ) : (
                  <div className="rounded-2xl bg-teal-950 px-5 py-5 text-white sm:px-7">
                    <p className="text-sm font-semibold text-white/60">Parte {i + 1}</p>
                    <h2 className="font-display text-3xl font-bold">{p.nome}</h2>
                    <p className="mt-1 max-w-[60ch] text-white/85">{p.resumo}</p>
                  </div>
                )}
                {TAREFAS.filter((t) => t.parte === p.id).map((t) => (
                  <Tarefa key={t.id} t={t} indice={numero[t.id]} />
                ))}
              </section>
            ))}

            <section className="mt-6 rounded-2xl border border-teal-200 bg-white px-5 py-5 sm:px-7">
              <p className="font-display text-xl font-bold text-teal-950">Travou e não achou aqui?</p>
              <p className="mt-2 max-w-[62ch] leading-relaxed text-stone-700">{AJUDA}</p>
              <Link to="/" className="mt-3 inline-block text-sm font-semibold text-teal-800 hover:underline">
                Conhecer o inove4us
              </Link>
            </section>
          </main>
        </div>
      </div>
    </div>
  )
}
