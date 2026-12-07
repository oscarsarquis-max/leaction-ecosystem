import { useMemo, useRef } from 'react'
import { EXEMPLO_PROGRAMA, csvParaTextoPrograma, parsePrograma } from '../lib/programaCurso'

/**
 * Editor do programa de um Curso Aberto: público + "Tópico | Objetivo" (colar ou CSV) com prévia.
 * value: { publico, programa_texto } · onChange(patch)
 */
export default function ProgramaCursoEditor({ publico = '', programaTexto = '', onChange, disabled = false }) {
  const arquivo = useRef(null)
  const { itens, erros } = useMemo(() => parsePrograma(programaTexto), [programaTexto])

  async function importarCsv(e) {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    const texto = await f.text()
    const convertido = csvParaTextoPrograma(texto)
    if (!convertido.trim()) {
      window.alert('Não encontrei linhas no arquivo. Use as colunas topico e objetivo.')
      return
    }
    onChange?.({ programa_texto: convertido })
  }

  return (
    <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50/40 p-3">
      <label className="block text-xs font-semibold text-bordo-soft">
        Público do curso *
        <input
          required
          disabled={disabled}
          className="mt-1 w-full rounded-lg border border-brand-200 bg-white px-3 py-2 text-sm"
          value={publico}
          onChange={(e) => onChange?.({ publico: e.target.value })}
          placeholder="Ex.: adultos iniciantes · ensino médio · equipe comercial"
        />
        <span className="mt-1 block text-[11px] font-normal text-bordo-soft/90">
          A IA escreve o conteúdo sugerido para esse público.
        </span>
      </label>

      <div>
        <div className="flex flex-wrap items-end justify-between gap-2">
          <label htmlFor="programa-texto" className="text-xs font-semibold text-bordo-soft">
            Programa do curso * <span className="font-normal">— uma linha por tópico: Tópico | Objetivo</span>
          </label>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={disabled}
              className="btn-ghost !px-2 !py-1 text-[11px]"
              onClick={() => arquivo.current?.click()}
            >
              Importar CSV
            </button>
            {!programaTexto.trim() ? (
              <button
                type="button"
                disabled={disabled}
                className="btn-ghost !px-2 !py-1 text-[11px]"
                onClick={() => onChange?.({ programa_texto: EXEMPLO_PROGRAMA })}
              >
                Ver exemplo
              </button>
            ) : null}
            <input ref={arquivo} type="file" accept=".csv,text/csv" className="hidden" onChange={importarCsv} />
          </div>
        </div>
        <textarea
          id="programa-texto"
          rows={6}
          disabled={disabled}
          className="mt-1 w-full rounded-lg border border-brand-200 bg-white px-3 py-2 font-mono text-[13px] leading-relaxed"
          value={programaTexto}
          onChange={(e) => onChange?.({ programa_texto: e.target.value })}
          placeholder={EXEMPLO_PROGRAMA}
        />
        <p className="mt-1 text-[11px] text-bordo-soft/90">
          Dá para colar direto de uma planilha (coluna Tópico ao lado de Objetivo). O objetivo é obrigatório: ele orienta a IA e vira o
          “Hoje vamos aprender” da aula. CSV: colunas <code>topico</code> e <code>objetivo</code>.
        </p>
      </div>

      {itens.length || erros.length ? (
        <div className="rounded-lg border border-brand-100 bg-white">
          <p className="border-b border-brand-100 px-3 py-1.5 text-[11px] font-semibold text-bordo">
            Prévia: {itens.length} tópico{itens.length === 1 ? '' : 's'}
            {erros.length ? <span className="text-red-700"> · {erros.length} linha(s) para corrigir</span> : null}
          </p>
          <ol className="max-h-56 divide-y divide-brand-50 overflow-y-auto">
            {itens.map((it, i) => (
              <li key={it.topico} className="flex gap-2 px-3 py-1.5 text-[12px]">
                <span className="w-5 shrink-0 text-right tabular-nums text-bordo-soft">{i + 1}</span>
                <span>
                  <span className="font-semibold text-bordo-deep">{it.topico}</span>
                  <span className="text-bordo-soft"> — {it.objetivo}</span>
                </span>
              </li>
            ))}
          </ol>
          {erros.length ? (
            <ul className="border-t border-red-100 bg-red-50/60 px-3 py-1.5 text-[11px] text-red-800">
              {erros.map((e) => (
                <li key={`${e.linha}-${e.topico}`}>
                  {e.linha ? `Linha ${e.linha}: ` : ''}
                  {e.topico ? `“${e.topico}” — ` : ''}
                  {e.motivo}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
