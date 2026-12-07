import { Fragment, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import BrandLogo from '../components/BrandLogo'
import { AJUDA_NINA, PARTES, PUBLICO, TAREFAS } from '../lib/manualProfessor'

/**
 * /treinamento — manual prático do professor (público). Uma seção por tarefa: para que serve,
 * caminho de cliques, passos com os rótulos reais dos botões, print da tela, como saber que deu
 * certo e o que fazer se travar. Conteúdo em lib/manualProfessor.js.
 */

/** **negrito**, [[Botão]] e {{Campo}} → elementos com a cara da interface. */
function Texto({ children }) {
  const partes = String(children || '').split(/(\*\*[^*]+\*\*|\[\[[^\]]+\]\]|\{\{[^}]+\}\})/g)
  return partes.map((p, i) => {
    if (p.startsWith('**')) return <strong key={i} className="font-semibold text-bordo-deep">{p.slice(2, -2)}</strong>
    if (p.startsWith('[[')) {
      return (
        <span
          key={i}
          className="mx-0.5 inline-block whitespace-nowrap rounded-md border border-bordo/25 bg-white px-1.5 py-px align-baseline text-[0.92em] font-semibold text-bordo shadow-[0_1px_0_rgba(127,29,29,0.25)]"
        >
          {p.slice(2, -2)}
        </span>
      )
    }
    if (p.startsWith('{{')) {
      return (
        <span key={i} className="whitespace-nowrap rounded bg-brand-50 px-1 font-medium text-bordo-deep">
          {p.slice(2, -2)}
        </span>
      )
    }
    return <Fragment key={i}>{p}</Fragment>
  })
}

const TOM_PUBLICO = {
  todos: 'bg-stone-100 text-stone-700',
  school: 'bg-teal-50 text-teal-800 ring-1 ring-teal-200',
  solo: 'bg-amber-50 text-amber-900 ring-1 ring-amber-200',
}

function Caminho({ itens }) {
  return (
    <p className="mt-3 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-sm text-bordo-soft" aria-label="Caminho">
      {itens.map((it, i) => (
        <Fragment key={it}>
          {i > 0 ? <span aria-hidden className="text-brand-300">›</span> : null}
          <span className={i === itens.length - 1 ? 'font-semibold text-bordo' : ''}>{it}</span>
        </Fragment>
      ))}
    </p>
  )
}

function Print({ print }) {
  const [falhou, setFalhou] = useState(false)
  if (!print || falhou) return null
  return (
    <figure className={`mt-6 ${print.estreito ? 'max-w-sm' : print.medio ? 'max-w-xl' : ''}`}>
      <a href={print.src} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-xl border border-stone-200 bg-stone-50 shadow-sm">
        <img src={print.src} alt={print.legenda} width={print.w} height={print.h} loading="lazy" onError={() => setFalhou(true)} className="block h-auto w-full" />
      </a>
      <figcaption className="mt-2 text-xs text-bordo-soft">{print.legenda} Toque para ampliar.</figcaption>
    </figure>
  )
}

function Tarefa({ t, indice }) {
  return (
    <article id={t.id} className="scroll-mt-24 border-t border-brand-100 py-10 first:border-t-0 first:pt-4 print:break-inside-avoid-page">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold tabular-nums text-brand-600">{indice}</span>
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${TOM_PUBLICO[t.publico]}`}>{PUBLICO[t.publico]}</span>
      </div>
      <h3 className="mt-2 font-display text-2xl font-bold leading-snug text-bordo-deep">{t.titulo}</h3>
      <p className="mt-2 max-w-[68ch] leading-relaxed text-bordo">
        <Texto>{t.paraQue}</Texto>
      </p>
      <Caminho itens={t.caminho} />

      <ol className="mt-6 max-w-[70ch] space-y-4">
        {t.passos.map((p, i) => (
          <li key={i} className="flex gap-3">
            <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-bordo text-sm font-bold text-white">
              {i + 1}
            </span>
            <p className="leading-relaxed text-stone-800">
              <Texto>{p}</Texto>
            </p>
          </li>
        ))}
      </ol>

      {(Array.isArray(t.print) ? t.print : [t.print]).map((p, i) => (
        <Print key={p?.src || i} print={p} />
      ))}

      <div className="mt-6 grid max-w-[70ch] gap-4">
        <div className="rounded-xl border-l-4 border-emerald-500 bg-emerald-50/70 px-4 py-3">
          <p className="text-sm font-semibold text-emerald-900">Deu certo quando</p>
          <p className="mt-1 text-sm leading-relaxed text-emerald-950">
            <Texto>{t.deuCerto}</Texto>
          </p>
        </div>
        {t.seTravar?.length ? (
          <div className="rounded-xl border border-stone-200 bg-white px-4 py-3">
            <p className="text-sm font-semibold text-bordo-deep">Se travar</p>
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

export default function TreinamentoPage() {
  const [ativa, setAtiva] = useState('')
  const { hash } = useLocation()

  // Link direto para uma tarefa (ex.: /treinamento#planejar-aula, vindo da Nina) — também quando a página já está aberta.
  useEffect(() => {
    const alvo = decodeURIComponent(String(hash || '').slice(1))
    if (!alvo) return
    const t = window.setTimeout(() => document.getElementById(alvo)?.scrollIntoView({ block: 'start' }), 60)
    return () => window.clearTimeout(t)
  }, [hash])

  useEffect(() => {
    document.title = 'Manual do professor · inove4us'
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
    let k = 0
    TAREFAS.filter((t) => t.parte === p.id).forEach((t) => {
      k += 1
      numero[t.id] = `${pi + 1}.${k}`
    })
  })

  return (
    <div className="min-h-screen bg-[#fdfaf8] text-stone-900">
      <header className="sticky top-0 z-30 border-b border-brand-100 bg-white/90 backdrop-blur print:static">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-2 sm:px-6">
          <a href="/" className="flex items-center gap-3" aria-label="inove4us">
            <BrandLogo variant="internal" className="h-12 w-auto object-contain" />
            <span className="hidden text-sm font-semibold text-bordo sm:inline">Manual do professor</span>
          </a>
          <Link to="/acesso" className="btn-primary !px-4 !py-2 text-sm print:hidden">
            Entrar na Mesa
          </Link>
        </div>
      </header>

      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <section className="pb-6 pt-10 sm:pt-14">
          <h1 className="max-w-[20ch] font-display text-4xl font-bold leading-tight text-bordo-deep sm:text-5xl">
            Manual do professor
          </h1>
          <p className="mt-4 max-w-[62ch] text-lg leading-relaxed text-bordo">
            O passo a passo do que você faz no inove4us, com os nomes dos botões como aparecem na tela.
            Os botões aparecem assim: <Texto>[[Continuar]]</Texto>. Campos e áreas da tela, assim:{' '}
            <Texto>{'{{Tema da aula}}'}</Texto>.
          </p>

          <div className="mt-8 grid max-w-3xl gap-3 sm:grid-cols-2">
            <a href="#entrar-convite" className="group rounded-2xl border border-teal-200 bg-white p-5 transition hover:border-teal-400">
              <p className="text-sm font-semibold text-teal-800">Minha escola usa o inove4us School</p>
              <p className="mt-1 text-sm leading-relaxed text-stone-700">
                Você recebeu um convite por e-mail. Comece por <strong>1.1 Entrar pelo convite</strong>.
              </p>
            </a>
            <a href="#criar-conta" className="group rounded-2xl border border-amber-200 bg-white p-5 transition hover:border-amber-400">
              <p className="text-sm font-semibold text-amber-900">Vou usar por conta própria</p>
              <p className="mt-1 text-sm leading-relaxed text-stone-700">
                Sem escola no School. Comece por <strong>1.2 Criar a conta</strong> e <strong>1.3 Montar sua estrutura</strong>.
              </p>
            </a>
          </div>
        </section>

        {/* Índice no celular */}
        <nav className="sticky top-[57px] z-20 -mx-4 overflow-x-auto border-y border-brand-100 bg-[#fdfaf8]/95 px-4 py-2 backdrop-blur lg:hidden print:hidden" aria-label="Partes do manual">
          <div className="flex gap-2">
            {PARTES.map((p, i) => (
              <a key={p.id} href={`#parte-${p.id}`} className="whitespace-nowrap rounded-full border border-brand-200 bg-white px-3 py-1 text-sm font-semibold text-bordo">
                {i + 1}. {p.nome}
              </a>
            ))}
          </div>
        </nav>

        <div className="grid gap-10 pb-20 lg:grid-cols-[230px_1fr]">
          <aside className="hidden lg:block print:hidden">
            <nav className="sticky top-24 space-y-6 text-sm" aria-label="Índice">
              {PARTES.map((p, i) => (
                <div key={p.id}>
                  <a href={`#parte-${p.id}`} className="font-display text-base font-bold text-bordo-deep">
                    {i + 1}. {p.nome}
                  </a>
                  <ul className="mt-2 space-y-1 border-l border-brand-100">
                    {TAREFAS.filter((t) => t.parte === p.id).map((t) => (
                      <li key={t.id}>
                        <a
                          href={`#${t.id}`}
                          className={`-ml-px block border-l-2 py-0.5 pl-3 leading-snug transition ${
                            ativa === t.id ? 'border-bordo font-semibold text-bordo' : 'border-transparent text-bordo-soft hover:text-bordo'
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
                <div className="rounded-2xl bg-bordo-deep px-5 py-5 text-white sm:px-7">
                  <p className="text-sm font-semibold text-white/70">Parte {i + 1}</p>
                  <h2 className="font-display text-3xl font-bold">{p.nome}</h2>
                  <p className="mt-1 max-w-[60ch] text-white/85">{p.resumo}</p>
                </div>
                {TAREFAS.filter((t) => t.parte === p.id).map((t) => (
                  <Tarefa key={t.id} t={t} indice={numero[t.id]} />
                ))}
              </section>
            ))}

            <section className="mt-6 rounded-2xl border border-violet-200 bg-violet-50 px-5 py-5 sm:px-7">
              <p className="font-display text-xl font-bold text-violet-950">Travou e não achou aqui?</p>
              <p className="mt-2 max-w-[62ch] leading-relaxed text-violet-950">
                <Texto>{AJUDA_NINA}</Texto>
              </p>
            </section>
          </main>
        </div>
      </div>
    </div>
  )
}
