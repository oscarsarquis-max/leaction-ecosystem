import { useMemo, useState } from 'react'

/**
 * Tema da aula de um Curso Aberto: os tópicos do programa (com objetivo), em ordem,
 * marcando os já dados em aulas anteriores. Substitui as colunas BNCC / ENEM / ementa.
 */
export default function ProgramaTemaLista({
  cursoNome = '',
  publico = '',
  programa = [],
  selecionados = [],
  jaDados = {},
  onEscolher,
  onRemover,
  onGerar,
  gerarBusy = false,
  gerarProgresso = '',
  gerarErro = '',
}) {
  const [busca, setBusca] = useState('')
  const sel = useMemo(() => new Set((selecionados || []).map((t) => String(t).toLowerCase())), [selecionados])
  const filtrados = useMemo(() => {
    const q = busca.trim().toLowerCase()
    return programa
      .map((it, i) => ({ ...it, ordem: i + 1 }))
      .filter((it) => !q || it.topico.toLowerCase().includes(q) || it.objetivo.toLowerCase().includes(q))
  }, [programa, busca])
  const dadosN = programa.filter((it) => jaDados[it.topico.toLowerCase()]).length

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-amber-200 bg-white/80 p-2">
        <div className="flex flex-wrap items-baseline justify-between gap-2 px-1 pb-1">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-bordo-soft">
            Programa do curso{cursoNome ? ` · ${cursoNome}` : ''}
          </p>
          <p className="text-[11px] text-bordo-soft">
            {publico ? <span className="mr-2 rounded bg-amber-100 px-1.5 py-px font-semibold text-amber-900">{publico}</span> : null}
            {dadosN} de {programa.length} já dados
          </p>
        </div>
        {programa.length > 8 ? (
          <input
            type="search"
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
            placeholder="Buscar tópico"
            className="field-input mb-2 min-h-10 text-[13px]"
            aria-label="Buscar tópico do programa"
          />
        ) : null}
        <ul className="max-h-72 overflow-y-auto pr-1">
          {filtrados.length === 0 ? (
            <li className="px-1 py-2 text-[12px] text-bordo-soft">
              {programa.length ? 'Nenhum tópico com essa busca.' : 'Este Curso Aberto ainda não tem programa. Cadastre em Instituições.'}
            </li>
          ) : (
            filtrados.map((it) => {
              const escolhido = sel.has(it.topico.toLowerCase())
              const dado = jaDados[it.topico.toLowerCase()]
              return (
                <li key={it.topico}>
                  <button
                    type="button"
                    aria-pressed={escolhido}
                    onClick={() => (escolhido ? onRemover?.(it.topico) : onEscolher?.(it))}
                    className={`mb-1 flex w-full gap-2 rounded-lg px-2 py-1.5 text-left text-[12px] leading-snug transition ${
                      escolhido ? 'bg-brand-50 ring-1 ring-bordo/40' : 'hover:bg-brand-50'
                    }`}
                  >
                    <span className="w-5 shrink-0 text-right tabular-nums text-bordo-soft">{it.ordem}</span>
                    <span className="min-w-0 flex-1">
                      <span className="font-semibold text-bordo-deep">{it.topico}</span>
                      <span className="block text-bordo-soft">{it.objetivo}</span>
                    </span>
                    {dado ? (
                      <span className="shrink-0 self-start rounded-full bg-emerald-50 px-2 py-px text-[10px] font-semibold text-emerald-800" title={`Já dado em ${dado}`}>
                        ✓ {dado}
                      </span>
                    ) : null}
                  </button>
                </li>
              )
            })
          )}
        </ul>
      </div>

      <div className="rounded-xl border border-bordo/30 bg-brand-50/50 p-3">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-bordo">Tópicos desta aula</p>
        {!selecionados.length ? (
          <p className="mt-2 text-[12px] text-bordo-soft">Toque nos tópicos do programa que esta aula vai trabalhar.</p>
        ) : (
          <ul className="mt-2 space-y-1.5">
            {selecionados.map((t) => (
              <li key={t} className="flex items-start justify-between gap-2 rounded-lg bg-white px-2 py-1.5 text-[12px] text-bordo-deep">
                <span>
                  <span className="font-bold text-bordo">[PROGRAMA]</span> {t}
                </span>
                <button type="button" className="shrink-0 text-[11px] font-semibold text-bordo hover:underline" onClick={() => onRemover?.(t)}>
                  Remover
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div>
        <button
          type="button"
          data-testid="gerar-conteudo-sugerido"
          disabled={!selecionados.length || gerarBusy}
          onClick={() => onGerar?.()}
          className="rounded-xl bg-bordo px-4 py-2.5 text-sm font-bold text-white shadow-sm disabled:cursor-not-allowed disabled:opacity-50"
        >
          {gerarBusy ? gerarProgresso || 'Gerando conteúdo…' : 'Gerar conteúdo sugerido'}
        </button>
        <p className="mt-1 text-[12px] text-bordo-soft">
          {selecionados.length
            ? `Cada tópico gera o próprio bloco, escrito para ${publico || 'o público do curso'} a partir do objetivo. Fica guardado para as próximas aulas deste curso.`
            : 'Escolha pelo menos um tópico do programa para gerar.'}
        </p>
        {gerarErro ? <p className="mt-1 text-[12px] text-amber-800">{gerarErro}</p> : null}
      </div>
    </div>
  )
}
