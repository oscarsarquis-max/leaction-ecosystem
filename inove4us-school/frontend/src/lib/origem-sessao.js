/**
 * Origem da sessão para o Sponge. Uma captura no sessionStorage, reenviada igual.
 * As três chaves saem mesmo vazias: o Hub distingue "não perguntamos" de "veio direto".
 */

const SENSIVEIS = new Set([
  'token',
  'key',
  'secret',
  'password',
  'senha',
  'email',
  'cpf',
  'access_key',
])

export const QA_MAX_AGE = 30 * 24 * 60 * 60

export function sanitizarUrlRastreio(valor) {
  const textoInicial = String(valor || '')
  if (!textoInicial) return ''
  let texto = textoInicial
  let hash = ''
  const hashAt = texto.indexOf('#')
  if (hashAt >= 0) {
    hash = texto.slice(hashAt)
    texto = texto.slice(0, hashAt)
    if (hash.includes('@')) hash = ''
  }
  const q = texto.indexOf('?')
  if (q < 0) return (texto + hash).slice(0, 2048)
  const base = texto.slice(0, q)
  const partes = texto
    .slice(q + 1)
    .split('&')
    .filter((part) => {
      if (!part) return false
      const eq = part.indexOf('=')
      const rawKey = eq >= 0 ? part.slice(0, eq) : part
      const rawVal = eq >= 0 ? part.slice(eq + 1) : ''
      let key = rawKey
      let val = rawVal
      try {
        key = decodeURIComponent(rawKey)
      } catch {
        /* keep */
      }
      try {
        val = decodeURIComponent(String(rawVal).replace(/\+/g, ' '))
      } catch {
        /* keep */
      }
      if (SENSIVEIS.has(String(key).toLowerCase())) return false
      if (String(val).includes('@')) return false
      return true
    })
  return (base + (partes.length ? `?${partes.join('&')}` : '') + hash).slice(0, 2048)
}

function campoUtm(params, nome) {
  const valor = params.get(nome)
  if (valor == null || String(valor).includes('@')) return ''
  return String(valor)
}

function utmDaUrl(url) {
  return {
    source: campoUtm(url.searchParams, 'utm_source'),
    medium: campoUtm(url.searchParams, 'utm_medium'),
    campaign: campoUtm(url.searchParams, 'utm_campaign'),
    content: campoUtm(url.searchParams, 'utm_content'),
    term: campoUtm(url.searchParams, 'utm_term'),
  }
}

function temQa(cookie) {
  return /(?:^|; )qa=1(?:;|$)/.test(String(cookie || ''))
}

export function capturarOrigemSessao(memoria, pagina) {
  const url = new URL(pagina.href)
  const qaNaUrl = url.searchParams.get('qa') === '1'
  if (qaNaUrl && !temQa(memoria.cookie)) {
    memoria.cookieGravado = `qa=1; Max-Age=${QA_MAX_AGE}; Path=/; SameSite=Lax`
    memoria.cookie = `${String(memoria.cookie || '')}${memoria.cookie ? '; ' : ''}qa=1`
  }
  const qa = qaNaUrl || temQa(memoria.cookie)
  if (
    memoria.origem &&
    memoria.origem.utm &&
    Object.prototype.hasOwnProperty.call(memoria.origem, 'referrer_url') &&
    Object.prototype.hasOwnProperty.call(memoria.origem, 'landing_page')
  ) {
    return {
      utm: memoria.origem.utm,
      referrer_url: memoria.origem.referrer_url,
      landing_page: memoria.origem.landing_page,
      qa,
    }
  }
  const origem = {
    utm: utmDaUrl(url),
    referrer_url: sanitizarUrlRastreio(pagina.referrer || ''),
    landing_page: sanitizarUrlRastreio(url.origin + url.pathname + url.search),
  }
  memoria.origem = origem
  return {
    utm: origem.utm,
    referrer_url: origem.referrer_url,
    landing_page: origem.landing_page,
    qa,
  }
}

export function memoriaDoNavegador(chave) {
  return {
    get origem() {
      try {
        const raw = sessionStorage.getItem(chave)
        if (raw) return JSON.parse(raw)
      } catch {
        /* segue a cópia em memória */
      }
      return (typeof window !== 'undefined' && window.__spongeOrigem) || null
    },
    set origem(valor) {
      if (typeof window !== 'undefined') window.__spongeOrigem = valor
      try {
        sessionStorage.setItem(chave, JSON.stringify(valor))
      } catch {
        /* modo privado */
      }
    },
    get cookie() {
      return typeof document !== 'undefined' ? document.cookie || '' : ''
    },
    set cookie(valor) {
      this._cookie = valor
    },
    set cookieGravado(valor) {
      if (typeof document === 'undefined') return
      const seguro = location.protocol === 'https:' ? '; Secure' : ''
      document.cookie = valor + seguro
    },
  }
}

export function blocoOrigem(chave) {
  if (typeof window === 'undefined') {
    return {
      utm: { source: '', medium: '', campaign: '', content: '', term: '' },
      referrer_url: '',
      landing_page: '',
      qa: false,
    }
  }
  return capturarOrigemSessao(memoriaDoNavegador(chave), {
    href: window.location.href,
    referrer: document.referrer || '',
  })
}
