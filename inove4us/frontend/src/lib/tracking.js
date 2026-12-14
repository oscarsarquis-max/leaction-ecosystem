/**
 * Sensor CRM → POST /api/tracking/enviar (proxy Action-Sponge).
 * session_id UUID em localStorage (TTL 30 dias).
 */

import { blocoOrigem } from './origem-sessao.js'

const STORAGE_KEY = 'inove4us_crm_session'
const TTL_MS = 30 * 24 * 60 * 60 * 1000
const ENDPOINT = '/api/tracking/enviar'

function uuidv4() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID()
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    const v = c === 'x' ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

function readStore() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (!parsed?.id || !parsed?.expiresAt) return null
    if (Date.now() > Number(parsed.expiresAt)) {
      localStorage.removeItem(STORAGE_KEY)
      return null
    }
    return parsed
  } catch {
    return null
  }
}

function writeStore(id) {
  const payload = { id, expiresAt: Date.now() + TTL_MS }
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(payload))
  } catch {
    /* private mode */
  }
  return payload
}

export function getTrackingSessionId() {
  const existing = readStore()
  if (existing) {
    writeStore(existing.id)
    return existing.id
  }
  return writeStore(uuidv4()).id
}

/**
 * @param {string} tipoEvento
 * @param {{ url?: string, idUsuario?: number|null, tempoGastoSegundos?: number, useBeacon?: boolean, dados?: Record<string, unknown>, usuarioNome?: string|null, instituicaoNome?: string|null }} [options]
 */
export function trackEvent(tipoEvento, options = {}) {
  const body = {
    id_sessao: getTrackingSessionId(),
    tipo_evento: String(tipoEvento || 'pageview'),
    url_pagina:
      options.url ||
      (typeof window !== 'undefined'
        ? `${window.location.pathname}${window.location.search}`
        : '/'),
    id_usuario: options.idUsuario != null ? options.idUsuario : null,
    tempo_gasto_segundos: options.tempoGastoSegundos || 0,
  }
  const usuarioNome = String(options.usuarioNome || '').trim()
  const instituicaoNome = String(options.instituicaoNome || '').trim()
  if (usuarioNome) body.usuario_nome = usuarioNome
  if (instituicaoNome) body.instituicao_nome = instituicaoNome
  if (
    options.dados &&
    typeof options.dados === 'object' &&
    !Array.isArray(options.dados)
  ) {
    body.dados = options.dados
  }
  const origem = blocoOrigem('inove4us_origem')
  body.utm = origem.utm
  body.referrer_url = origem.referrer_url
  body.landing_page = origem.landing_page
  if (origem.qa) body.qa = true

  try {
    if (
      options.useBeacon &&
      typeof navigator !== 'undefined' &&
      typeof navigator.sendBeacon === 'function'
    ) {
      const blob = new Blob([JSON.stringify(body)], { type: 'application/json' })
      navigator.sendBeacon(ENDPOINT, blob)
      return Promise.resolve({ ok: true, beacon: true })
    }
    return fetch(ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      keepalive: true,
      credentials: 'same-origin',
    })
      .then((res) => res.json().catch(() => ({ ok: true })))
      .catch(() => ({ ok: false }))
  } catch {
    return Promise.resolve({ ok: false })
  }
}

export function trackPageview(url, idUsuario = null) {
  return trackEvent('pageview', { url, idUsuario })
}

export function newTrackingId() {
  return uuidv4()
}

const attemptCounts = new Map()
/** Contador em memória (tentativa_n de conteúdo sugerido / conflito). */
export function nextAttempt(key) {
  const k = String(key || '')
  const n = (attemptCounts.get(k) || 0) + 1
  attemptCounts.set(k, n)
  return n
}

const roteiroAberto = new Set()
/** Primeira abertura → false; reaberturas → true. */
export function roteiroJaAberto(aulaId) {
  const k = String(aulaId || '')
  if (!k) return false
  if (roteiroAberto.has(k)) return true
  roteiroAberto.add(k)
  return false
}

const DESAFIO_ENCERRAR_STORE = 'inove4us_crm_desafio_encerrar'
function readDesafioEncerrarIds() {
  try {
    const raw = sessionStorage.getItem(DESAFIO_ENCERRAR_STORE)
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed.map(String) : []
  } catch {
    return []
  }
}
/** Uma vez por desafio_id (sobrevive a reload na mesma aba). */
export function claimDesafioEncerrar(desafioId) {
  const id = String(desafioId || '').trim()
  if (!id) return false
  const ids = readDesafioEncerrarIds()
  if (ids.includes(id)) return false
  ids.push(id)
  try {
    sessionStorage.setItem(DESAFIO_ENCERRAR_STORE, JSON.stringify(ids))
  } catch {
    /* private mode */
  }
  return true
}

/** Eventos de funcionalidade inove4us (Action-Sponge). */
export const CrmEvents = {
  DESAFIO_ESTRUTURAR: 'desafio_estruturar',
  DESAFIO_ESTRUTURAR_ERRO: 'desafio_estruturar_erro',
  DESAFIO_ESTRUTURAR_FALLBACK: 'desafio_estruturar_fallback',
  PLANO_GERAR: 'plano_gerar',
  CAMINHO_SELECIONAR: 'caminho_selecionar',
  /** Abriu upgrade / foi para vitrine de planos (assinatura ou pacote). */
  CHECKOUT_INICIAR: 'checkout_iniciar',
  /** Retorno Mercado Pago — pagamento aprovado (créditos/assinatura). */
  PAGAMENTO_APROVADO: 'pagamento_aprovado',
  PAGAMENTO_PENDENTE: 'pagamento_pendente',
  PAGAMENTO_ERRO: 'pagamento_erro',
  LOGIN_SUCESSO: 'login_sucesso',
  CONVITE_ESCOLA_ACEITAR: 'convite_escola_aceitar',
  AULA_CRIAR: 'aula_criar',
  AULA_FECHAR: 'aula_fechar',
  DESAFIO_CRIAR: 'desafio_criar',
  METODOLOGIA_APLICAR: 'metodologia_aplicar',
  BNCC_TEMA_REGISTRAR: 'bncc_tema_registrar',
  PEI_APLICAR: 'pei_aplicar',
  WIZARD_GERAR: 'wizard_gerar',
  CREDITO_CONSUMIR: 'credito_consumir',
  IA_FALLBACK: 'ia_fallback',
  KANBAN_CARD_MOVER: 'kanban_card_mover',
  AULA_TEMA_DEFINIR: 'aula_tema_definir',
  CONTEUDO_SUGERIDO_GERAR: 'conteudo_sugerido_gerar',
  ROTEIRO_ABRIR: 'roteiro_abrir',
  ROTEIRO_EDITAR: 'roteiro_editar',
  AULA_EXECUTAR: 'aula_executar',
  DESAFIO_ENCERRAR: 'desafio_encerrar',
  AULA_RASCUNHO_CRIAR: 'aula_rascunho_criar',
  AULA_RASCUNHO_DESCARTAR: 'aula_rascunho_descartar',
  AULA_AGENDAR_CONFLITO: 'aula_agendar_conflito',
  AULA_CANCELAR: 'aula_cancelar',
  AULA_EDITAR: 'aula_editar',
}
