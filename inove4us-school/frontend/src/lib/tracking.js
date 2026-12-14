/**
 * Sensor CRM → POST /api/tracking/enviar (proxy Action-Sponge).
 * session_id UUID em localStorage (TTL 30 dias).
 * Origem no Hub: inove4us-school
 */

import { blocoOrigem } from './origem-sessao.js'

const STORAGE_KEY = 'school_crm_session'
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
 * @param {{ url?: string, idUsuario?: number|string|null, tempoGastoSegundos?: number, useBeacon?: boolean, dados?: Record<string, unknown>, usuarioNome?: string|null, instituicaoNome?: string|null }} [options]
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
  const origem = blocoOrigem('school_origem')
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

/** Eventos comerciais School (Action-Sponge B2B). */
export const CrmEvents = {
  LOGIN_SUCESSO: 'login_sucesso',
  SENHA_ALTERAR: 'senha_alterar',
  CHECKOUT_INICIAR: 'checkout_iniciar',
  PAGAMENTO_APROVADO: 'pagamento_aprovado',
  PAGAMENTO_PENDENTE: 'pagamento_pendente',
  PAGAMENTO_ERRO: 'pagamento_erro',
  TURMA_CRIAR: 'turma_criar',
  ALUNO_MATRICULAR: 'aluno_matricular',
  PROFESSOR_CADASTRAR: 'professor_cadastrar',
  PROFESSOR_CONVIDAR: 'professor_convidar',
  ALOCACAO_CRIAR: 'alocacao_criar',
  ALOCACAO_REMOVER: 'alocacao_remover',
  AEE_CONDICAO_ATIVAR: 'aee_condicao_ativar',
  AEE_CONDICAO_ATUALIZAR: 'aee_condicao_atualizar',
  PEI_CRIAR: 'pei_criar',
  PEI_ATUALIZAR: 'pei_atualizar',
  PEI_ASSINAR: 'pei_assinar',
  COMUNICADO_PUBLICAR: 'comunicado_publicar',
  CONVITE_REVOGAR: 'convite_revogar',
}
