import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

/**
 * Player de slides 16:9 para projetar na turma (Desafio e Dia a Dia).
 * Notas do professor num painel só dele (fechado por padrão, atalho N); tela cheia (F);
 * ←/→/espaço/Home/End; "Baixar PDF" = impressão com um slide por página, sem notas.
 *
 * Tipos de slide: capa · pergunta · roteiro · card · lista · termos · atencao · papeis · fechamento
 */

const limpar = (t) => String(t || '').replace(/\s+/g, ' ').trim()
export const maiuscula = (t) => {
  const s = limpar(t)
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : ''
}

/** Texto longo encolhe para caber no slide (em unidades do próprio slide). */
function tamanhoPorTexto(texto, grande, medio, pequeno) {
  const n = String(texto || '').length
  if (n > 260) return pequeno
  if (n > 150) return medio
  return grande
}

export function Slide({ s }) {
  const corBarra = s.cor || '#7f1d1d'
  if (s.tipo === 'capa') {
    return (
      <div className="flex h-full flex-col justify-between bg-bordo-deep p-[6%] text-white">
        <p className="text-[2.2cqw] font-semibold text-white/70">{s.marca || 'inove4us'}</p>
        <div>
          <h1 className={`font-display font-bold leading-[1.05] ${tamanhoPorTexto(s.titulo, 'text-[6cqw]', 'text-[4.8cqw]', 'text-[4cqw]')}`}>
            {s.titulo}
          </h1>
          {s.subtitulo ? <p className="mt-[1.5cqw] text-[2.6cqw] text-white/80">{s.subtitulo}</p> : null}
        </div>
        <p className="text-[2.2cqw] text-white/80">{(s.meta || []).join('  ·  ')}</p>
      </div>
    )
  }
  if (s.tipo === 'pergunta') {
    return (
      <div className="flex h-full flex-col justify-center gap-[2.5cqw] p-[6%]">
        <p className="text-[2.2cqw] font-semibold text-brand-600">{s.titulo}</p>
        {s.corpo ? (
          <p
            className={`font-display leading-snug text-bordo-deep ${tamanhoPorTexto(
              s.corpo,
              s.grande ? 'text-[4.6cqw]' : 'text-[3.6cqw]',
              'text-[3cqw]',
              'text-[2.5cqw]',
            )}`}
          >
            {s.corpo}
          </p>
        ) : null}
        {s.destaque ? (
          <div className="rounded-[1.5cqw] bg-brand-50 p-[2.2cqw]">
            <p className="text-[1.8cqw] font-semibold text-bordo">{s.rotuloDestaque || 'O que vamos testar'}</p>
            <p className={`mt-[0.8cqw] leading-snug text-bordo-deep ${tamanhoPorTexto(s.destaque, 'text-[2.6cqw]', 'text-[2.2cqw]', 'text-[1.9cqw]')}`}>
              {s.destaque}
            </p>
          </div>
        ) : null}
      </div>
    )
  }
  if (s.tipo === 'roteiro') {
    return (
      <div className="flex h-full flex-col p-[6%]">
        <h2 className="font-display text-[4.4cqw] font-bold text-bordo-deep">{s.titulo}</h2>
        {s.subtitulo ? <p className="mt-[0.6cqw] text-[2.2cqw] text-bordo-soft">{s.subtitulo}</p> : null}
        <ol className="mt-[2.5cqw] flex flex-1 flex-col justify-center gap-[1.4cqw]">
          {s.itens.map((it, i) => (
            <li key={i} className="flex items-center gap-[2cqw]">
              {it.minutos ? (
                <span className="w-[13cqw] shrink-0 whitespace-nowrap text-right text-[2cqw] tabular-nums text-bordo-soft">
                  {it.inicio}–{it.inicio + it.minutos} min
                </span>
              ) : (
                <span className="w-[4cqw] shrink-0 text-right text-[2.2cqw] font-semibold tabular-nums text-bordo-soft">{i + 1}</span>
              )}
              <span className="h-[3.4cqw] w-[0.8cqw] shrink-0 rounded-full" style={{ backgroundColor: it.cor || '#7f1d1d' }} />
              <span className={`font-semibold text-bordo-deep ${s.itens.length > 6 ? 'text-[2.3cqw]' : 'text-[3cqw]'}`}>{it.titulo}</span>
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
              {s.rotuloMomento || 'Momento'} {s.numero} de {s.de}
            </p>
            {s.minutos ? (
              <p className="rounded-full bg-brand-50 px-[1.6cqw] py-[0.5cqw] text-[2cqw] font-semibold text-bordo">{s.minutos} min</p>
            ) : null}
          </div>
          <h2 className={`mt-[1.5cqw] font-display font-bold leading-[1.05] text-bordo-deep ${tamanhoPorTexto(s.titulo, 'text-[5.2cqw]', 'text-[4cqw]', 'text-[3.4cqw]')}`}>
            {s.titulo}
          </h2>
          <div className="mt-[2.5cqw] flex-1">
            <p className="text-[1.9cqw] font-semibold text-brand-600">O que vamos fazer</p>
            <p className={`mt-[0.8cqw] leading-snug text-bordo-deep ${tamanhoPorTexto(s.fazer, 'text-[3.1cqw]', 'text-[2.6cqw]', 'text-[2.2cqw]')}`}>{s.fazer}</p>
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
  if (s.tipo === 'lista') {
    const muitos = s.itens.length > 4 || s.itens.join('').length > 240
    return (
      <div className="flex h-full flex-col p-[6%]">
        <p className="text-[2cqw] font-semibold text-brand-600">{s.rotulo}</p>
        <h2 className={`mt-[0.6cqw] font-display font-bold leading-tight text-bordo-deep ${tamanhoPorTexto(s.titulo, 'text-[4.2cqw]', 'text-[3.4cqw]', 'text-[3cqw]')}`}>
          {s.titulo}
        </h2>
        <ul className={`mt-[2.5cqw] flex flex-1 flex-col justify-center ${muitos ? 'gap-[1.3cqw]' : 'gap-[2cqw]'}`}>
          {s.itens.map((t, i) => (
            <li key={i} className="flex gap-[1.6cqw]">
              <span className="mt-[1.1cqw] h-[1.2cqw] w-[1.2cqw] shrink-0 rounded-full bg-brand-500" />
              <span className={`leading-snug text-bordo-deep ${muitos ? 'text-[2.3cqw]' : 'text-[2.9cqw]'}`}>{t}</span>
            </li>
          ))}
        </ul>
      </div>
    )
  }
  if (s.tipo === 'termos') {
    return (
      <div className="flex h-full flex-col p-[6%]">
        <p className="text-[2cqw] font-semibold text-brand-600">{s.rotulo}</p>
        <h2 className="mt-[0.6cqw] font-display text-[4.2cqw] font-bold text-bordo-deep">{s.titulo}</h2>
        <div className="mt-[2.5cqw] flex flex-1 flex-wrap content-center gap-[1.6cqw]">
          {s.itens.map((t, i) => (
            <span key={i} className="rounded-[1.2cqw] border-[0.25cqw] border-brand-200 bg-brand-50 px-[2cqw] py-[1.2cqw] text-[2.8cqw] font-semibold text-bordo-deep">
              {t}
            </span>
          ))}
        </div>
      </div>
    )
  }
  if (s.tipo === 'atencao') {
    return (
      <div className="flex h-full flex-col justify-center gap-[2.5cqw] bg-amber-50 p-[7%]">
        <p className="text-[2.2cqw] font-semibold text-amber-800">{s.titulo}</p>
        <p className={`font-display leading-snug text-stone-900 ${tamanhoPorTexto(s.corpo, 'text-[4cqw]', 'text-[3.2cqw]', 'text-[2.6cqw]')}`}>{s.corpo}</p>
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
        {(s.itens || []).map((t) => (
          <li key={t} className={`border-b-2 border-dashed border-brand-200 pb-[1.5cqw] text-bordo-deep ${s.itens.length > 3 ? 'text-[2.6cqw]' : 'text-[3.4cqw]'}`}>
            {t}
          </li>
        ))}
      </ul>
    </div>
  )
}

export function SlideDeckMensagem({ children, voltarPara, voltarRotulo }) {
  return (
    <div className="mx-auto max-w-xl px-4 py-16 text-center text-bordo">
      <div>{children}</div>
      {voltarPara ? (
        <Link to={voltarPara} className="btn-ghost mt-4">
          {voltarRotulo}
        </Link>
      ) : null}
    </div>
  )
}

export default function SlideDeck({ slides, voltarPara, voltarRotulo, aviso = '' }) {
  const [atual, setAtual] = useState(0)
  const [notas, setNotas] = useState(false)
  const palco = useRef(null)
  const n = slides.length

  const ir = useCallback(
    (i) => setAtual((v) => Math.min(Math.max(0, typeof i === 'function' ? i(v) : i), Math.max(0, n - 1))),
    [n],
  )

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
        <Link to={voltarPara} className="text-sm font-semibold text-white/80 hover:text-white">
          ← {voltarRotulo}
        </Link>
        <p className="text-sm text-white/70">{`Slide ${atual + 1} de ${n}`}</p>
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

      {aviso ? (
        <p className="mx-4 mb-3 rounded-lg bg-amber-100 px-3 py-2 text-center text-xs font-semibold text-amber-900 print:hidden">{aviso}</p>
      ) : null}

      <div ref={palco} className="flex flex-col items-center justify-center bg-stone-900 px-4 pb-4 print:hidden">
        <div className="w-full max-w-[min(100%,calc((100vh-9rem)*16/9))]">
          <div className="relative aspect-video w-full overflow-hidden rounded-xl bg-white shadow-2xl [container-type:inline-size]">
            {s ? <Slide s={s} /> : null}
            <button type="button" aria-label="Slide anterior" onClick={() => ir((v) => v - 1)} className="absolute inset-y-0 left-0 w-1/5 cursor-w-resize opacity-0" />
            <button type="button" aria-label="Próximo slide" onClick={() => ir((v) => v + 1)} className="absolute inset-y-0 right-0 w-1/5 cursor-e-resize opacity-0" />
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
