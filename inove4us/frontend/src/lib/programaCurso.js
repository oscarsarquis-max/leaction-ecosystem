/**
 * Curso Aberto — programa próprio (tópicos + objetivos) no lugar da BNCC/ENEM.
 *
 * Formato predefinido, uma linha por tópico:
 *   Tópico | Objetivo
 * Separadores aceitos: "|", tabulação (colar de planilha) ou ";". CSV: colunas topico,objetivo.
 */

export const TIPO_CURSO_ABERTO = 'aberto'
export const LIMITE_TOPICO = 160
export const LIMITE_OBJETIVO = 400
export const LIMITE_TOPICOS = 120

export function ehCursoAberto(meta) {
  return String(meta?.tipo_curriculo || '').trim().toLowerCase() === TIPO_CURSO_ABERTO
}

const limpar = (t) => String(t || '').replace(/\s+/g, ' ').trim()

/** Lista vinda da API (array ou JSON em texto) → [{ topico, objetivo }]. */
export function normalizaPrograma(raw) {
  let lista = raw
  if (typeof raw === 'string') {
    try {
      lista = JSON.parse(raw)
    } catch {
      lista = []
    }
  }
  if (!Array.isArray(lista)) return []
  return lista
    .map((it) => ({ topico: limpar(it?.topico), objetivo: limpar(it?.objetivo), ativo: it?.ativo !== false }))
    .filter((it) => it.topico && it.ativo)
}

function separar(linha) {
  for (const sep of ['|', '\t', ';']) {
    const i = linha.indexOf(sep)
    if (i >= 0) return [linha.slice(0, i), linha.slice(i + 1)]
  }
  return [linha, '']
}

/** Texto colado → { itens, erros }. Erros por linha (objetivo faltando, tópico repetido…). */
export function parsePrograma(texto) {
  const itens = []
  const erros = []
  const vistos = new Set()
  const linhas = String(texto || '').split(/\r?\n/)
  linhas.forEach((bruta, idx) => {
    const linha = bruta.trim()
    if (!linha) return
    if (idx === 0 && /^t[óo]pico\s*[|;\t]/i.test(linha)) return // cabeçalho
    const [t, o] = separar(linha)
    const topico = limpar(t).replace(/^\d+[.)]\s*/, '')
    const objetivo = limpar(o)
    const n = idx + 1
    if (!topico) return
    if (!objetivo) {
      erros.push({ linha: n, topico, motivo: 'Falta o objetivo (use “Tópico | Objetivo”).' })
      return
    }
    if (topico.length > LIMITE_TOPICO) {
      erros.push({ linha: n, topico, motivo: `Tópico com mais de ${LIMITE_TOPICO} caracteres.` })
      return
    }
    const chave = topico.toLowerCase()
    if (vistos.has(chave)) {
      erros.push({ linha: n, topico, motivo: 'Tópico repetido.' })
      return
    }
    vistos.add(chave)
    itens.push({ topico, objetivo: objetivo.slice(0, LIMITE_OBJETIVO) })
  })
  if (itens.length > LIMITE_TOPICOS) {
    erros.push({ linha: 0, topico: '', motivo: `O programa passa de ${LIMITE_TOPICOS} tópicos.` })
  }
  return { itens: itens.slice(0, LIMITE_TOPICOS), erros }
}

/** CSV (topico,objetivo) → texto no formato do campo. Aceita aspas e ; como separador. */
export function csvParaTextoPrograma(csv) {
  const linhas = String(csv || '').replace(/^﻿/, '').split(/\r?\n/).filter((l) => l.trim())
  if (!linhas.length) return ''
  const sep = (linhas[0].match(/;/g) || []).length > (linhas[0].match(/,/g) || []).length ? ';' : ','
  const lerLinha = (l) => {
    const out = []
    let cur = ''
    let aspas = false
    for (let i = 0; i < l.length; i += 1) {
      const c = l[i]
      if (c === '"') {
        if (aspas && l[i + 1] === '"') {
          cur += '"'
          i += 1
        } else aspas = !aspas
      } else if (c === sep && !aspas) {
        out.push(cur)
        cur = ''
      } else cur += c
    }
    out.push(cur)
    return out.map((x) => x.trim())
  }
  const rows = linhas.map(lerLinha)
  const head = rows[0].map((h) => h.toLowerCase())
  let it = head.findIndex((h) => /t[óo]pico/.test(h))
  let io = head.findIndex((h) => /objetivo/.test(h))
  let corpo = rows.slice(1)
  if (it < 0 || io < 0) {
    it = 0
    io = 1
    corpo = rows
  }
  return corpo
    .map((r) => `${r[it] || ''} | ${r[io] || ''}`.trim())
    .filter((l) => l !== '|')
    .join('\n')
}

export function programaParaTexto(itens) {
  return (itens || []).map((it) => `${it.topico} | ${it.objetivo || ''}`.trim()).join('\n')
}

export function objetivoDoTopico(programa, topico) {
  const alvo = limpar(topico).toLowerCase()
  return (programa || []).find((it) => it.topico.toLowerCase() === alvo)?.objetivo || ''
}

export const EXEMPLO_PROGRAMA = [
  'Respiração e voz | Usar a respiração diafragmática para sustentar a fala por 2 minutos',
  'Estrutura de um pitch | Organizar uma fala de 3 minutos em abertura, problema, solução e chamada',
  'Linguagem corporal | Usar postura e gestos que reforcem a mensagem',
].join('\n')
