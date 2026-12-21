'use strict';

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { registerCrmContasRoutes } = require('./crm-contas');
const { registerCrmUsoRoutes } = require('./crm-uso');
const { registerCrmPosVendaRoutes } = require('./crm-pos-venda');
const { registerCrmNinaFeedbacksRoutes } = require('./crm-nina-feedbacks');
const { resolveFunil, montarFunilLoja } = require('./crm-funis');
const {
  ensureCrmMarcacoesTable,
  seedCrmMarcacoes,
  parseIncluirTeste,
  injectSessaoCategoriaFilter,
  loadMarcacoesIndex,
  annotateCategoria,
  CATEGORIA_SESSAO_SQL,
} = require('./crm-marcacoes');
const { definicaoDoEvento, validarDadosEvento, normalizarPath, paginasSemClassificacao } = require('./crm-funcionalidades');
const { registerCrmSessoesGruposRoutes } = require('./crm-sessoes-grupos');
const { isSesMailConfigured, sendStatusAlertEmail } = require('./lib/ses-mailer');
const { lerColeta } = require('./lib/crm-coleta-watcher');

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function getCrmSecret() {
  return String(process.env.CRM_TRACKING_SECRET || '').trim();
}

function crmSecretAuthorized(req) {
  const expected = getCrmSecret();
  if (!expected) {
    // Sem secret configurado: bloqueia em produção; libera em local só se NODE_ENV=development
    if (process.env.NODE_ENV === 'production') return false;
    console.warn('⚠️ [crm] CRM_TRACKING_SECRET vazio — aceitando sem header (dev).');
    return true;
  }
  const got = String(req.headers['x-crm-secret'] || '').trim();
  return got.length > 0 && got === expected;
}

function hashIp(ipReal) {
  const raw = String(ipReal || '').trim() || 'unknown';
  const salt = String(process.env.CRM_IP_HASH_SALT || getCrmSecret() || 'crm-dev-salt').trim();
  return crypto.createHash('sha256').update(`${salt}|${raw}`).digest('hex');
}

function normalizeTipoEvento(value) {
  const t = String(value || '').trim().toLowerCase().slice(0, 128);
  return t || 'pageview';
}

function parseUsuarioOrigem(value) {
  if (value === null || value === undefined || value === '') {
    return { ref: null, intId: null };
  }
  const raw = String(value).trim();
  if (!raw) return { ref: null, intId: null };
  const ref = raw.slice(0, 256);
  if (/^-?\d+$/.test(raw)) {
    const n = Number(raw);
    if (Number.isSafeInteger(n) && n >= -2147483648 && n <= 2147483647) {
      return { ref, intId: n };
    }
  }
  return { ref, intId: null };
}

const DADOS_MAX_BYTES = 4096;

/** Payload opcional. Não-objeto ou >4KB → {} + warning (nunca rejeita o evento). */
function parseDados(value) {
  if (value === null || value === undefined || value === '') return null;
  if (typeof value !== 'object' || Array.isArray(value)) {
    console.warn('⚠️ [crm] dados inválido (não-objeto) — gravando {}');
    return {};
  }
  let encoded;
  try {
    encoded = JSON.stringify(value);
  } catch (err) {
    console.warn('⚠️ [crm] dados não serializável — gravando {}:', err.message);
    return {};
  }
  if (Buffer.byteLength(encoded, 'utf8') > DADOS_MAX_BYTES) {
    console.warn('⚠️ [crm] dados excedeu 4KB — gravando {}');
    return {};
  }
  return value;
}

/** UUID opcional. Inválido → null + warning (nunca rejeita o evento). */
function parseOptionalInstituicaoId(value) {
  if (value === null || value === undefined || value === '') return null;
  const raw = String(value).trim();
  if (!raw) return null;
  if (!UUID_RE.test(raw)) {
    console.warn('⚠️ [crm] instituicao_id inválido ignorado:', raw.slice(0, 48));
    return null;
  }
  return raw.toLowerCase();
}

/** Nome de adulto/instituição. Rejeita vazio, e-mail e CPF. */
function parseDisplayNome(value) {
  if (value === null || value === undefined || value === '') return null;
  const s = String(value).trim().slice(0, 160);
  if (!s) return null;
  if (s.includes('@')) return null;
  const digits = s.replace(/\D/g, '');
  if (digits.length === 11 && s.length <= 14) return null;
  return s;
}


/** E-mail ou CPF. SHA-256 hex (64) nao cai aqui. */
function pareceEmailOuCpf(value) {
  const s = String(value || '').trim();
  if (!s) return false;
  if (s.includes('@')) return true;
  const digits = s.replace(/\D/g, '');
  return digits.length === 11 && s.length <= 14;
}

function scrubValorPessoal(value, depth) {
  if (depth > 6) return null;
  if (typeof value === 'string') return pareceEmailOuCpf(value) ? null : value;
  if (Array.isArray(value)) return value.map((item) => scrubValorPessoal(item, depth + 1));
  if (value && typeof value === 'object') {
    const out = {};
    for (const [key, item] of Object.entries(value)) {
      out[key] = scrubValorPessoal(item, depth + 1);
    }
    return out;
  }
  return value;
}

/**
 * A Loja de Paes nao tem conta B2B e nao manda dado pessoal de cliente final.
 * instituicao_id, nomes e e-mail/CPF em id_usuario ou em dados sao descartados.
 * As outras origens seguem o contrato do prompt 137.
 */
const PARAMETROS_SENSIVEIS_URL = new Set([
  'token', 'key', 'secret', 'password', 'senha', 'email', 'cpf', 'access_key',
]);
const AMBIENTES = new Set(['producao', 'homologacao', 'desenvolvimento', 'teste']);
// Domínios do ecossistema. Lista mantida no gateway (crm-tracking.js) desde 2026-12-14.
const DOMINIOS_PROPRIOS = [
  'actionhub.com.br',
  'lojadepaes.com.br',
  'inove4us.com.br',
  'centraldopadeiro.com.br',
];
// Crawlers conhecidos pelo token no user agent.
// Lista mantida no gateway (crm-tracking.js) desde 2026-12-14.
const CRAWLERS = [
  'googlebot', 'bingbot', 'duckduckbot', 'baiduspider', 'yandexbot', 'slurp',
  'facebookexternalhit', 'twitterbot', 'linkedinbot', 'telegrambot', 'applebot',
  'petalbot', 'ahrefsbot', 'semrushbot', 'mj12bot', 'dotbot', 'bytespider',
  'gptbot', 'claudebot', 'amazonbot',
];
const BUSCADORES = [
  /(^|\.)google\.[a-z.]+$/,
  /(^|\.)bing\.com$/,
  /(^|\.)duckduckgo\.com$/,
  /(^|\.)ecosia\.org$/,
];

function semAcento(value) {
  return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
}

function normalizarUtmValor(value) {
  if (value == null) return null;
  const texto = semAcento(String(value).trim().toLowerCase()).replace(/\s+/g, ' ').trim().slice(0, 255);
  return texto || null;
}

function normalizarUtm(utm) {
  const fonte = utm && typeof utm === 'object' && !Array.isArray(utm) ? utm : {};
  return {
    source: normalizarUtmValor(fonte.source),
    medium: normalizarUtmValor(fonte.medium),
    campaign: normalizarUtmValor(fonte.campaign),
    content: normalizarUtmValor(fonte.content),
    term: normalizarUtmValor(fonte.term),
  };
}

function utmPresente(utm) {
  return Boolean(utm && (utm.source || utm.medium || utm.campaign || utm.content || utm.term));
}

function sanitizarUrlRastreio(value) {
  if (value == null) return null;
  const text = String(value).trim();
  if (!text) return null;
  const hashAt = text.indexOf('#');
  const beforeHash = hashAt >= 0 ? text.slice(0, hashAt) : text;
  const hash = hashAt >= 0 ? text.slice(hashAt) : '';
  const queryAt = beforeHash.indexOf('?');
  if (queryAt < 0) return text.slice(0, 2048);
  const base = beforeHash.slice(0, queryAt);
  const kept = [];
  for (const part of beforeHash.slice(queryAt + 1).split('&')) {
    if (!part) continue;
    const eq = part.indexOf('=');
    const rawKey = eq >= 0 ? part.slice(0, eq) : part;
    const rawVal = eq >= 0 ? part.slice(eq + 1) : '';
    let key = rawKey;
    let val = rawVal;
    try { key = decodeURIComponent(rawKey); } catch { /* keep */ }
    try { val = decodeURIComponent(rawVal.replace(/\+/g, ' ')); } catch { /* keep */ }
    if (PARAMETROS_SENSIVEIS_URL.has(key.toLowerCase())) continue;
    if (val.includes('@')) continue;
    kept.push(part);
  }
  return (base + (kept.length ? `?${kept.join('&')}` : '') + hash).slice(0, 2048);
}

function derivarReferrerDominio(referrerUrl) {
  const text = String(referrerUrl || '').trim();
  if (!text) return null;
  try {
    const withScheme = /^https?:\/\//i.test(text) ? text : `https://${text}`;
    const host = new URL(withScheme).hostname.toLowerCase().replace(/^www\./, '');
    return host ? host.slice(0, 255) : null;
  } catch {
    return null;
  }
}

function rotuloCanal(source, sufixo) {
  return `${source || 'desconhecido'}_${sufixo}`.slice(0, 64);
}

function resolverChannelGroup({ utm, referrerDominio, declarouOrigem } = {}) {
  // Ausência da chave não é resposta. `direto` só quando o satélite declarou origem vazia.
  if (declarouOrigem !== true) return 'desconhecido';
  const u = utm && typeof utm === 'object' ? utm : {};
  const tokens = String(u.medium || '').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
  if (tokens.some((token) => token === 'cpc' || token === 'paid' || token === 'ads')) {
    return rotuloCanal(u.source, 'pago');
  }
  if (tokens.includes('social')) return rotuloCanal(u.source, 'organico');
  if (utmPresente(u)) return 'campanha_outros';
  if (referrerDominio != null && typeof referrerDominio !== 'string') return 'desconhecido';
  const host = typeof referrerDominio === 'string' ? referrerDominio.trim().toLowerCase().replace(/^www\./, '') : '';
  if (!host) return 'direto';
  if (BUSCADORES.some((regra) => regra.test(host))) return 'busca_organica';
  if (DOMINIOS_PROPRIOS.some((dominio) => host === dominio || host.endsWith(`.${dominio}`))) return 'proprio';
  if (!host.includes('.')) return 'desconhecido';
  return 'referencia';
}

function classificarDispositivo(userAgent) {
  const l = String(userAgent || '').toLowerCase();
  if (!l.trim()) {
    return { device_type: 'desconhecido', browser: 'desconhecido', operating_system: 'desconhecido' };
  }
  let device = 'desconhecido';
  if (/ipad|tablet|playbook|silk/.test(l) || (/android/.test(l) && !/mobile/.test(l))) device = 'tablet';
  else if (/mobile|iphone|ipod|android|iemobile/.test(l)) device = 'mobile';
  else if (/windows|macintosh|linux|cros/.test(l)) device = 'desktop';
  let browser = 'desconhecido';
  if (/edg\//.test(l)) browser = 'edge';
  else if (/chrome\/|crios\//.test(l)) browser = 'chrome';
  else if (/firefox\/|fxios\//.test(l)) browser = 'firefox';
  else if (/safari\//.test(l)) browser = 'safari';
  let operating = 'desconhecido';
  if (/android/.test(l)) operating = 'android';
  else if (/iphone|ipad|ipod/.test(l)) operating = 'ios';
  else if (/windows/.test(l)) operating = 'windows';
  else if (/mac os x|macintosh/.test(l)) operating = 'macos';
  else if (/cros/.test(l)) operating = 'chromeos';
  else if (/linux/.test(l)) operating = 'linux';
  return {
    device_type: device.slice(0, 32),
    browser: browser.slice(0, 64),
    operating_system: operating.slice(0, 64),
  };
}

function listaCsvEnv(nome) {
  return new Set(String(process.env[nome] || '').split(',').map((item) => item.trim()).filter(Boolean));
}

function classificarTrafego({ userAgent, qa, environment, usuarioRef, ipHash, declarouOrigem } = {}) {
  if (qa === true) return { traffic_quality: 'teste', internal_reason: 'parametro_qa' };
  const env = environment == null || environment === '' ? 'producao' : String(environment);
  if (env !== 'producao') return { traffic_quality: 'teste', internal_reason: 'parametro_qa' };
  const ua = String(userAgent || '').toLowerCase();
  if (ua && CRAWLERS.some((token) => ua.includes(token))) {
    return { traffic_quality: 'robo_provavel', internal_reason: 'user_agent' };
  }
  const ref = String(usuarioRef || '').trim();
  if (ref && listaCsvEnv('CRM_REFS_INTERNAS').has(ref)) {
    return { traffic_quality: 'interno', internal_reason: 'usuario_interno' };
  }
  const hash = String(ipHash || '').trim();
  if (hash && listaCsvEnv('CRM_IP_HASHES_INTERNOS').has(hash)) {
    return { traffic_quality: 'interno', internal_reason: 'ip_marcado' };
  }
  // `real` exige origem declarada. Sem o bloco, ninguém verificou o tráfego.
  if (declarouOrigem !== true) return { traffic_quality: 'desconhecido', internal_reason: null };
  return { traffic_quality: 'real', internal_reason: null };
}

function ambienteInformado(value) {
  if (value == null || value === '') return null;
  return semAcento(String(value).trim().toLowerCase()).slice(0, 16) || null;
}

function normalizarAmbiente(value) {
  const texto = ambienteInformado(value);
  return texto && AMBIENTES.has(texto) ? texto : null;
}

function lerQa(value) {
  return value === true || value === 1 || value === '1' || value === 'true';
}

function normalizarIdioma(value) {
  const texto = String(value || '').trim().toLowerCase().split(',')[0].split(';')[0].trim().slice(0, 16);
  return texto || null;
}

function montarOrigemSessao({
  body,
  userAgent,
  ipHash,
  usuarioRef,
  acceptLanguage,
  declarouOrigem = false,
} = {}) {
  const utm = normalizarUtm(body && body.utm);
  const referrerUrl = sanitizarUrlRastreio(body && body.referrer_url);
  const landingPage = sanitizarUrlRastreio(body && body.landing_page);
  const referrerDominio = derivarReferrerDominio(referrerUrl);
  const ambienteBruto = ambienteInformado(body && body.environment);
  const ambiente = normalizarAmbiente(body && body.environment) || (ambienteBruto ? null : 'producao');
  const trafego = classificarTrafego({
    userAgent,
    qa: lerQa(body && body.qa),
    environment: ambienteBruto,
    usuarioRef,
    ipHash,
    declarouOrigem,
  });
  const dispositivo = classificarDispositivo(userAgent);
  return {
    utm,
    referrer_url: referrerUrl,
    referrer_dominio: referrerDominio,
    landing_page: landingPage,
    channel_group: resolverChannelGroup({ utm, referrerDominio, declarouOrigem }),
    traffic_quality: trafego.traffic_quality,
    internal_reason: trafego.internal_reason,
    environment: ambiente,
    device_type: dispositivo.device_type,
    browser: dispositivo.browser,
    operating_system: dispositivo.operating_system,
    language: normalizarIdioma((body && body.language) || acceptLanguage),
  };
}

/** Origens públicas, sem conta B2B: nunca gravam instituição nem dado pessoal. */
const ORIGENS_PUBLICAS = new Set(['lojadepaes', 'lepain', 'centraldopadeiro']);

function sanitizarIngestaoLoja(sistemaOrigem, parts) {
  const base = {
    ...parts,
    referrer_url: sanitizarUrlRastreio(parts.referrer_url),
    landing_page: sanitizarUrlRastreio(parts.landing_page),
    utm: parts.utm && typeof parts.utm === 'object' ? { ...parts.utm } : parts.utm || null,
  };
  if (!ORIGENS_PUBLICAS.has(String(sistemaOrigem || ''))) return base;
  const usuario = parts.usuario || { ref: null, intId: null };
  let next = usuario;
  if (usuario.ref && pareceEmailOuCpf(usuario.ref)) {
    console.warn('⚠️ [crm] lojadepaes recusou identificador pessoal em id_usuario');
    next = { ref: null, intId: null };
  }
  const dados = parts.dados;
  const utm = base.utm && typeof base.utm === 'object' ? { ...base.utm } : null;
  if (utm) {
    for (const campo of ['source', 'medium', 'campaign', 'content', 'term']) {
      if (pareceEmailOuCpf(utm[campo])) utm[campo] = null;
    }
  }
  return {
    ...base,
    utm,
    usuario: next,
    instituicaoId: null,
    usuarioNome: null,
    instituicaoNome: null,
    dados: dados && typeof dados === 'object' ? scrubValorPessoal(dados, 0) : dados,
  };
}

function usuarioIdentidadeChave(sistema, ref) {
  const s = String(sistema || '').trim();
  const r = String(ref || '').trim();
  if (!s || !r) return null;
  return `${s}:${r}`.slice(0, 320);
}

function nomeOuCodigo(nome, codigo) {
  const n = String(nome || '').trim();
  if (n) return n;
  const c = String(codigo || '').trim();
  return c || null;
}

/** Converte ratio em percentual com 1 casa decimal. */
function roundPct(part, total) {
  const p = Number(part) || 0;
  const t = Number(total) || 0;
  if (t <= 0) return 0;
  return Math.round((p / t) * 1000) / 10;
}

/** Percentual de conversão limitado a 0–100 (acesso direto pode superar CTAs). */
function convPct(part, total) {
  return Math.min(100, roundPct(part, total));
}

function dropoffPct(conv) {
  return Math.round((100 - Math.min(100, Math.max(0, Number(conv) || 0))) * 10) / 10;
}

function formatDuration(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  const mins = Math.floor(s / 60);
  const secs = s % 60;
  return {
    segundos: s,
    minutos: Math.round((s / 60) * 10) / 10,
    label: mins > 0 ? `${mins}m ${secs}s` : `${secs}s`,
  };
}

function normalizarChaveRastreio(value, max) {
  const text = String(value == null ? '' : value).trim().toLowerCase();
  if (!text || text.length > max) return null;
  if (!/^[a-z0-9][a-z0-9_-]*$/.test(text)) return null;
  return text;
}

async function resolverPecaDaSessao(pool, { body, utmContent } = {}) {
  const explicito = normalizarChaveRastreio(body && body.content_id, 32);
  const campaignId = normalizarChaveRastreio(body && body.campaign_id, 64);
  const trackingLinkSlug = normalizarChaveRastreio(body && body.tracking_link_slug, 32);
  let contentId = explicito;
  if (!contentId) {
    const candidato = normalizarChaveRastreio(utmContent, 32);
    if (candidato) {
      try {
        const found = await pool.query(
          `SELECT content_id FROM crm_content_pieces WHERE content_id = $1`,
          [candidato]
        );
        if (found.rows[0] && found.rows[0].content_id) contentId = found.rows[0].content_id;
      } catch (err) {
        console.warn('⚠️ [crm] content_id por utm_content:', err.message);
      }
    }
  }
  return {
    content_id: contentId,
    campaign_id: campaignId,
    tracking_link_slug: trackingLinkSlug,
  };
}

function normalizeOrigemSlug(value) {
  return String(value || '')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 64);
}

async function ensureCrmSessoesContaColumns(pool) {
  await pool.query(
    `ALTER TABLE crm_sessoes
       ADD COLUMN IF NOT EXISTS usuario_origem_ref TEXT NULL`
  );
  await pool.query(
    `ALTER TABLE crm_sessoes
       ADD COLUMN IF NOT EXISTS instituicao_id UUID NULL`
  );
  await pool.query(
    `ALTER TABLE crm_sessoes
       ADD COLUMN IF NOT EXISTS usuario_nome TEXT NULL`
  );
  await pool.query(
    `ALTER TABLE crm_sessoes
       ADD COLUMN IF NOT EXISTS instituicao_nome TEXT NULL`
  );
  await pool.query(
    `CREATE INDEX IF NOT EXISTS idx_crm_sessoes_sistema_instituicao
       ON crm_sessoes (sistema_origem, instituicao_id)`
  );
  await pool.query(
    `CREATE INDEX IF NOT EXISTS idx_crm_sessoes_instituicao_criado
       ON crm_sessoes (instituicao_id, criado_em)`
  );
}

async function ensureCrmVisitanteSessao(pool) {
  await pool.query(`ALTER TABLE crm_sessoes ADD COLUMN IF NOT EXISTS visitante_id UUID NULL`);
  await pool.query(`CREATE INDEX IF NOT EXISTS idx_crm_sessoes_visitante ON crm_sessoes (sistema_origem, visitante_id)`);
  await pool.query(`ALTER TABLE crm_origens ADD COLUMN IF NOT EXISTS alerta_horas INTEGER NULL`);
}

const SESSAO_EXPIRA_MS = 30 * 60 * 1000;

async function resolverSessaoDoVisitante(pool, { sistema, visitanteId, utmContent, contentId, agora = Date.now() }) {
  const found = await pool.query(
    `SELECT s.id_sessao, s.utm_content, s.content_id, s.criado_em,
            COALESCE(
              (SELECT MAX(e.criado_em) FROM crm_eventos e WHERE e.id_sessao = s.id_sessao),
              s.sessao_encerrada_em, s.sessao_iniciada_em, s.criado_em
            ) AS ultimo_evento_em
       FROM crm_sessoes s
      WHERE s.sistema_origem = $1
        AND (s.visitante_id = $2::uuid OR (s.visitante_id IS NULL AND s.id_sessao = $2::uuid))
      ORDER BY COALESCE(s.sessao_encerrada_em, s.criado_em) DESC
      LIMIT 1
      /* sessao-visitante */`,
    [sistema, visitanteId]
  );
  const atual = found.rows[0];
  if (!atual) return { idSessao: visitanteId, visitanteId };
  const ultimo = new Date(atual.ultimo_evento_em || atual.criado_em).getTime();
  const expirou = Number.isFinite(ultimo) && agora - ultimo > SESSAO_EXPIRA_MS;
  const utmNovo = Boolean(utmContent) && String(utmContent) !== String(atual.utm_content || '');
  const pecaNova = Boolean(contentId) && String(contentId) !== String(atual.content_id || '');
  if (expirou || utmNovo || pecaNova) {
    return { idSessao: crypto.randomUUID(), visitanteId };
  }
  return { idSessao: atual.id_sessao, visitanteId };
}

async function ensureCrmOrigemSessaoColumns(pool) {
  const arquivo = path.join(__dirname, '..', '..', 'shared', 'database', 'patch_crm_origem_sessao.sql');
  const sql = fs.readFileSync(arquivo, 'utf8');
  await pool.query(sql);
}

async function ensureCrmEventoEsqueleto(pool) {
  const arquivo = path.join(__dirname, '..', '..', 'shared', 'database', 'patch_crm_evento_esqueleto.sql');
  const sql = fs.readFileSync(arquivo, 'utf8');
  await pool.query(sql);
}

const ORIGENS_EVENTO = new Set(['navegador', 'servidor', 'webhook', 'importacao', 'manual', 'api']);
const GATILHOS_CONVERSAO = ['pag', 'pedido', 'assinat', 'cadastr', 'criada', 'aprovad'];

function lerEsqueletoEvento(body) {
  const uuid = String(body.event_uuid || '').trim().toLowerCase();
  const chave = String(body.idempotency_key || '').trim();
  let occurredAt = null;
  if (body.occurred_at_utc != null && body.occurred_at_utc !== '') {
    const d = new Date(body.occurred_at_utc);
    if (!Number.isNaN(d.getTime())) occurredAt = d.toISOString();
  }
  let eventVersion = 1;
  if (body.event_version != null && body.event_version !== '') {
    const n = Number(body.event_version);
    if (Number.isInteger(n) && n >= 1 && n <= 32767) eventVersion = n;
  }
  const origemBruta = String(body.event_origin || '').trim().toLowerCase();
  const eventOrigin = ORIGENS_EVENTO.has(origemBruta) ? origemBruta : 'navegador';
  return {
    eventUuid: UUID_RE.test(uuid) ? uuid : null,
    idempotencyKey: chave ? chave.slice(0, 200) : null,
    occurredAt,
    eventVersion,
    eventOrigin,
  };
}

function diaSaoPaulo(date) {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/Sao_Paulo',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date);
}

async function buscarDuplicado(db, esqueleto) {
  if (!esqueleto.eventUuid && !esqueleto.idempotencyKey) return null;
  const found = await db.query(
    `SELECT id, criado_em
       FROM crm_eventos
      WHERE ($1::uuid IS NOT NULL AND event_uuid = $1::uuid)
         OR ($2::varchar IS NOT NULL AND idempotency_key = $2)
      ORDER BY id ASC
      LIMIT 1`,
    [esqueleto.eventUuid, esqueleto.idempotencyKey]
  );
  return found.rows[0] || null;
}

async function registrarDuplicado(pool, esqueleto, idOriginal) {
  try {
    await pool.query(
      `INSERT INTO crm_eventos_duplicados (event_uuid, idempotency_key, id_evento_original)
       VALUES ($1::uuid, $2, $3)`,
      [esqueleto.eventUuid, esqueleto.idempotencyKey, idOriginal]
    );
  } catch (err) {
    console.warn('⚠️ [crm] duplicado não contabilizado:', err.message);
  }
}

function respostaDuplicada(res, row, idSessao) {
  return res.status(200).json({
    ok: true,
    duplicado: true,
    id_evento: row.id,
    id_sessao: idSessao,
    criado_em: row.criado_em,
  });
}

async function alertarConversaoNaoMapeada(pool, { sistema, tipo }) {
  const nome = String(tipo || '').toLowerCase();
  if (!GATILHOS_CONVERSAO.some((gatilho) => nome.includes(gatilho))) return;
  const hoje = diaSaoPaulo(new Date());
  const previa = await pool.query(
    `SELECT ultima_em
       FROM crm_eventos_nao_mapeados
      WHERE sistema_origem = $1 AND tipo_evento = $2`,
    [sistema, tipo]
  );
  const ultima = previa.rows[0] && previa.rows[0].ultima_em;
  if (ultima && diaSaoPaulo(new Date(ultima)) === hoje) return;
  console.error('[crm/alerta] conversao nao mapeada', { sistema, tipo });
  if (!isSesMailConfigured()) return;
  try {
    await sendStatusAlertEmail({
      subject: `[CRM] conversao nao mapeada: ${tipo}`,
      text: [
        'Um tipo de evento com cara de conversão chegou sem definição na taxonomia.',
        'O evento foi gravado. A fila de não mapeados recebeu a ocorrência.',
        '',
        `Sistema: ${sistema}`,
        `Tipo: ${tipo}`,
        'Limite: um e-mail por tipo por dia.',
      ].join('\n'),
    });
  } catch (err) {
    console.error('[crm/alerta] e-mail de conversao nao mapeada falhou', err.message);
  }
}

async function registrarNaoMapeado(pool, { sistema, tipo, rota }) {
  await alertarConversaoNaoMapeada(pool, { sistema, tipo });
  await pool.query(
    `INSERT INTO crm_eventos_nao_mapeados (
       sistema_origem, tipo_evento, rota, qtd, primeira_em, ultima_em
     ) VALUES ($1, $2, $3, 1, NOW(), NOW())
     ON CONFLICT (sistema_origem, tipo_evento) DO UPDATE
       SET qtd = crm_eventos_nao_mapeados.qtd + 1,
           ultima_em = NOW(),
           rota = COALESCE(EXCLUDED.rota, crm_eventos_nao_mapeados.rota)`,
    [sistema, tipo, rota]
  );
}

function parseIsoParam(raw, label) {
  const s = String(raw || '').trim();
  if (!s) return { value: null };
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return { error: `${label} deve ser ISO válido` };
  return { value: d };
}

async function ensureCrmIdentidadesTable(pool) {
  await pool.query(`
    CREATE TABLE IF NOT EXISTS crm_identidades (
      tipo TEXT NOT NULL CHECK (tipo IN ('instituicao', 'usuario')),
      chave TEXT NOT NULL,
      nome TEXT NOT NULL,
      sistema_origem TEXT NULL,
      instituicao_id UUID NULL,
      visto_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (tipo, chave)
    )
  `);
}

async function ensureCrmOrigensTable(pool) {
  await pool.query(`
    CREATE TABLE IF NOT EXISTS crm_origens (
      slug VARCHAR(64) PRIMARY KEY,
      nome VARCHAR(160) NOT NULL,
      descricao TEXT NULL,
      ativo BOOLEAN NOT NULL DEFAULT TRUE,
      criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
      atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
  `);
  await pool.query(
    `INSERT INTO crm_origens (slug, nome, descricao)
     VALUES
       ('paneldx', 'PanelDX', 'Transformação Digital Educacional'),
       ('inove4us', 'inove4us', 'Mesa do Inovador (freemium)'),
       ('inove4us-school', 'inove4us School', 'B2B escolar — Editor Pedagógico, AEE/PEI e operação'),
       ('lojadepaes', 'Loja de Pães', 'Encomenda de pães por fornada — o aceite da padaria ocupa a data'),
       ('lepain', 'LePain', 'Blog LePain · Bread & Sense — insights e right now (lepain.lojadepaes.com.br)'),
       ('centraldopadeiro', 'Central do Padeiro', 'Portal do ecossistema do pão e Gigio comercial (centraldopadeiro.com.br)'),
       ('recipes', 'Recipes', 'Recipes — plano, entradas e produção (gestao.lojadepaes.com.br)'),
       ('recipo', 'Recipo', 'Recipo — Food Manager (recipo.com.br)'),
       ('chamelleon', 'Chamelleon', 'Diagnóstico e gestão operacional.')
     ON CONFLICT (slug) DO UPDATE SET
       nome = EXCLUDED.nome,
       descricao = COALESCE(EXCLUDED.descricao, crm_origens.descricao),
       atualizado_em = CURRENT_TIMESTAMP`
  );
}

/**
 * Rotas CRM Tracking — ingestão S2S + dashboard funil freemium.
 * @param {import('express').Express} app
 * @param {import('pg').Pool} pool
 */
function registerCrmTrackingRoutes(app, pool) {
  // bootstrap idempotente (não bloqueia registro de rotas se falhar)
  ensureCrmOrigensTable(pool).catch((err) => {
    console.warn('⚠️ [crm] ensureCrmOrigensTable:', err.message);
  });
  ensureCrmSessoesContaColumns(pool).catch((err) => {
    console.warn('⚠️ [crm] ensureCrmSessoesContaColumns:', err.message);
  });
  ensureCrmIdentidadesTable(pool).catch((err) => {
    console.warn('⚠️ [crm] ensureCrmIdentidadesTable:', err.message);
  });
  ensureCrmVisitanteSessao(pool).catch((err) => {
    console.warn('⚠️ [crm] ensureCrmVisitanteSessao:', err.message);
  });
  ensureCrmOrigemSessaoColumns(pool).catch((err) => {
    console.warn('⚠️ [crm] ensureCrmOrigemSessaoColumns:', err.message);
  });
  ensureCrmEventoEsqueleto(pool).catch((err) => {
    console.warn('⚠️ [crm] ensureCrmEventoEsqueleto:', err.message);
  });
  ensureCrmMarcacoesTable(pool)
    .then(() => seedCrmMarcacoes(pool))
    .catch((err) => {
      console.warn('⚠️ [crm] ensure/seedCrmMarcacoes:', err.message);
    });

  /**
   * GET /api/crm/origens — catálogo + origens já vistas em sessões
   */
  app.get('/api/crm/origens', async (req, res) => {
    if (!crmSecretAuthorized(req)) {
      return res.status(401).json({ ok: false, error: 'x-crm-secret inválido ou ausente' });
    }
    try {
      await ensureCrmOrigensTable(pool);
      const desdeParsed = parseIsoParam(req.query.desde, 'desde');
      if (desdeParsed.error) return res.status(400).json({ ok: false, error: desdeParsed.error });
      const ateParsed = parseIsoParam(req.query.ate, 'ate');
      if (ateParsed.error) return res.status(400).json({ ok: false, error: ateParsed.error });
      const ate = ateParsed.value || new Date();
      const desde = desdeParsed.value || new Date(ate.getTime() - 30 * 24 * 60 * 60 * 1000);
      if (desde.getTime() >= ate.getTime()) {
        return res.status(400).json({ ok: false, error: 'desde deve ser anterior a ate' });
      }
      const periodo = [desde.toISOString(), ate.toISOString()];
      const [catalog, seen, porCanal, porQualidade] = await Promise.all([
        pool.query(
          `SELECT slug, nome, descricao, ativo, criado_em, atualizado_em
           FROM crm_origens
           ORDER BY nome ASC`
        ),
        pool.query(
          `SELECT sistema_origem AS slug, COUNT(*)::int AS sessoes
           FROM crm_sessoes
           GROUP BY sistema_origem
           ORDER BY sessoes DESC`
        ),
        pool.query(
          `SELECT COALESCE(NULLIF(channel_group, ''), 'desconhecido') AS channel_group,
                  COUNT(*)::int AS sessoes
             FROM crm_sessoes
            WHERE criado_em >= $1::timestamptz AND criado_em < $2::timestamptz
            GROUP BY 1
            ORDER BY sessoes DESC, channel_group ASC`,
          periodo
        ),
        pool.query(
          `SELECT COALESCE(NULLIF(traffic_quality, ''), 'desconhecido') AS traffic_quality,
                  COUNT(*)::int AS sessoes
             FROM crm_sessoes
            WHERE criado_em >= $1::timestamptz AND criado_em < $2::timestamptz
            GROUP BY 1
            ORDER BY sessoes DESC, traffic_quality ASC`,
          periodo
        ),
      ]);
      const seenMap = new Map(seen.rows.map((r) => [r.slug, r.sessoes]));
      const items = catalog.rows.map((r) => ({
        slug: r.slug,
        nome: r.nome,
        descricao: r.descricao,
        ativo: r.ativo,
        criado_em: r.criado_em,
        atualizado_em: r.atualizado_em,
        sessoes: seenMap.get(r.slug) || 0,
        fonte: 'catalogo',
      }));
      for (const row of seen.rows) {
        if (!items.some((i) => i.slug === row.slug)) {
          items.push({
            slug: row.slug,
            nome: row.slug,
            descricao: null,
            ativo: true,
            criado_em: null,
            atualizado_em: null,
            sessoes: row.sessoes,
            fonte: 'detectada',
          });
        }
      }
      items.sort((a, b) => String(a.nome).localeCompare(String(b.nome), 'pt-BR'));
      return res.json({
        ok: true,
        periodo: { desde: desde.toISOString(), ate: ate.toISOString() },
        origens: items,
        por_channel_group: porCanal.rows,
        por_traffic_quality: porQualidade.rows,
      });
    } catch (err) {
      console.error('❌ [crm/origens GET]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao listar origens' });
    }
  });

  /**
   * POST /api/crm/origens — cadastra origem analisável
   * Body: { slug, nome, descricao? }
   */
  app.post('/api/crm/origens', async (req, res) => {
    if (!crmSecretAuthorized(req)) {
      return res.status(401).json({ ok: false, error: 'x-crm-secret inválido ou ausente' });
    }
    const body = req.body || {};
    const slug = normalizeOrigemSlug(body.slug || body.sistema_origem || body.nome);
    const nome = String(body.nome || slug || '').trim().slice(0, 160);
    const descricao = String(body.descricao || '').trim().slice(0, 500) || null;

    if (!slug || slug.length < 2) {
      return res.status(400).json({
        ok: false,
        error: 'Informe um slug válido (letras, números, _ ou -).',
      });
    }
    if (!nome) {
      return res.status(400).json({ ok: false, error: 'Informe o nome da origem.' });
    }

    try {
      await ensureCrmOrigensTable(pool);
      const inserted = await pool.query(
        `INSERT INTO crm_origens (slug, nome, descricao)
         VALUES ($1, $2, $3)
         ON CONFLICT (slug) DO UPDATE
           SET nome = EXCLUDED.nome,
               descricao = COALESCE(EXCLUDED.descricao, crm_origens.descricao),
               ativo = TRUE,
               atualizado_em = CURRENT_TIMESTAMP
         RETURNING slug, nome, descricao, ativo, criado_em, atualizado_em`,
        [slug, nome, descricao]
      );
      return res.status(201).json({ ok: true, origem: inserted.rows[0] });
    } catch (err) {
      console.error('❌ [crm/origens POST]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao cadastrar origem' });
    }
  });

  /**
   * POST /api/crm/tracking/receber
   * Body: sistema_origem, id_sessao, id_usuario? (int|string), instituicao_id? (UUID),
   *       tipo_evento, url_pagina, ip_real?, user_agent?, dados? (objeto JSON, ≤4KB),
   *       usuario_nome?, instituicao_nome? (adultos/instituição; ausentes = como 130)
   * Header: x-crm-secret
   * Payload antigo (sem os campos novos) continua aceito.
   */
  app.post('/api/crm/tracking/receber', async (req, res) => {
    if (!crmSecretAuthorized(req)) {
      return res.status(401).json({ ok: false, error: 'x-crm-secret inválido ou ausente' });
    }

    const body = req.body || {};
    const sistemaOrigem = String(body.sistema_origem || '').trim().toLowerCase().slice(0, 64);
    const idSessao = String(body.id_sessao || '').trim();
    const tipoEvento = normalizeTipoEvento(body.tipo_evento);
    const urlPagina = String(body.url_pagina || '').trim().slice(0, 2048) || null;
    const usuario = parseUsuarioOrigem(body.id_usuario ?? body.id_usuario_origem);
    const instituicaoId = parseOptionalInstituicaoId(body.instituicao_id);
    const tempoGasto = Number.parseInt(String(body.tempo_gasto_segundos ?? 0), 10);
    const tempoSegundos = Number.isFinite(tempoGasto) && tempoGasto >= 0 ? tempoGasto : 0;
    const userAgent = String(body.user_agent || req.headers['user-agent'] || '').slice(0, 4000) || null;
    const ipHash = hashIp(body.ip_real);
    const dados = parseDados(body.dados);
    let usuarioNome = parseDisplayNome(body.usuario_nome);
    let instituicaoNome = parseDisplayNome(body.instituicao_nome);
    let usuarioLimpo = usuario;
    let instituicaoLimpa = instituicaoId;
    let dadosLimpos = dados;
    const loja = sanitizarIngestaoLoja(sistemaOrigem, {
      usuario,
      instituicaoId,
      usuarioNome,
      instituicaoNome,
      dados,
      utm: body.utm,
      referrer_url: body.referrer_url,
      landing_page: body.landing_page,
    });
    usuarioLimpo = loja.usuario;
    instituicaoLimpa = loja.instituicaoId;
    usuarioNome = loja.usuarioNome;
    instituicaoNome = loja.instituicaoNome;
    dadosLimpos = loja.dados;
    // Chave ausente no corpo cru. O objeto remontado abaixo sempre tem as chaves.
    const declarouOrigem =
      Object.prototype.hasOwnProperty.call(body, 'utm') ||
      Object.prototype.hasOwnProperty.call(body, 'referrer_url') ||
      Object.prototype.hasOwnProperty.call(body, 'landing_page');
    const origem = montarOrigemSessao({
      body: {
        utm: loja.utm,
        referrer_url: loja.referrer_url,
        landing_page: loja.landing_page,
        environment: body.environment,
        qa: body.qa,
        language: body.language,
      },
      userAgent,
      ipHash,
      usuarioRef: usuarioLimpo.ref,
      acceptLanguage: req.headers['accept-language'],
      declarouOrigem,
    });
    const atribuicao = await resolverPecaDaSessao(pool, {
      body,
      utmContent: origem.utm.content,
    });

    if (!sistemaOrigem) {
      return res.status(400).json({ ok: false, error: 'sistema_origem obrigatório' });
    }
    if (!UUID_RE.test(idSessao)) {
      return res.status(400).json({ ok: false, error: 'id_sessao deve ser UUID válido' });
    }

    const esqueleto = lerEsqueletoEvento(body);
    const definicao = definicaoDoEvento({
      sistema_origem: sistemaOrigem,
      tipo_evento: tipoEvento,
      url_pagina: urlPagina,
    });
    const esquema = validarDadosEvento(definicao, dadosLimpos);
    try {
      const duplicado = await buscarDuplicado(pool, esqueleto);
      if (duplicado) {
        await registrarDuplicado(pool, esqueleto, duplicado.id);
        return respostaDuplicada(res, duplicado, idSessao);
      }
    } catch (err) {
      console.warn('⚠️ [crm] busca de duplicado:', err.message);
    }

    const visitanteId = idSessao;
    let sessaoResolvida;
    try {
      sessaoResolvida = await resolverSessaoDoVisitante(pool, {
        sistema: sistemaOrigem,
        visitanteId,
        utmContent: origem.utm.content,
        contentId: atribuicao.content_id,
      });
    } catch (err) {
      console.error('❌ [crm] sessão do visitante:', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao abrir sessão' });
    }
    const idSessaoGravada = sessaoResolvida.idSessao;

    const client = await pool.connect();
    try {
      await client.query('BEGIN');

      await client.query(
        `INSERT INTO crm_sessoes (
           id_sessao, sistema_origem, id_usuario_origem,
           usuario_origem_ref, instituicao_id, ip_hash, user_agent,
           usuario_nome, instituicao_nome,
           utm_source, utm_medium, utm_campaign, utm_content, utm_term,
           referrer_url, referrer_dominio, landing_page, channel_group,
           traffic_quality, internal_reason, environment,
           device_type, browser, operating_system, language,
           content_id, campaign_id, tracking_link_slug, visitante_id
         )
         VALUES (
           $1::uuid, $2, $3, $4, $5::uuid, $6, $7, $8, $9,
           $10, $11, $12, $13, $14, $15, $16, $17, $18,
           $19, $20, $21, $22, $23, $24, $25, $26, $27, $28, $29::uuid
         )
         ON CONFLICT (id_sessao) DO NOTHING`,
        [
          idSessaoGravada,
          sistemaOrigem,
          usuarioLimpo.intId,
          usuarioLimpo.ref,
          instituicaoLimpa,
          ipHash,
          userAgent,
          usuarioNome,
          instituicaoNome,
          origem.utm.source,
          origem.utm.medium,
          origem.utm.campaign,
          origem.utm.content,
          origem.utm.term,
          origem.referrer_url,
          origem.referrer_dominio,
          origem.landing_page,
          origem.channel_group,
          origem.traffic_quality,
          origem.internal_reason,
          origem.environment,
          origem.device_type,
          origem.browser,
          origem.operating_system,
          origem.language,
          atribuicao.content_id,
          atribuicao.campaign_id,
          atribuicao.tracking_link_slug,
          visitanteId,
        ]
      );

      // Primeira origem fica. Evento posterior só preenche o que ainda está nulo.
      await client.query(
        `UPDATE crm_sessoes
         SET id_usuario_origem = COALESCE(id_usuario_origem, $2),
             usuario_origem_ref = COALESCE(usuario_origem_ref, $3),
             instituicao_id = COALESCE(instituicao_id, $4::uuid),
             usuario_nome = COALESCE(usuario_nome, $5),
             instituicao_nome = COALESCE(instituicao_nome, $6),
             utm_source = COALESCE(utm_source, $7),
             utm_medium = COALESCE(utm_medium, $8),
             utm_campaign = COALESCE(utm_campaign, $9),
             utm_content = COALESCE(utm_content, $10),
             utm_term = COALESCE(utm_term, $11),
             referrer_url = COALESCE(referrer_url, $12),
             referrer_dominio = COALESCE(referrer_dominio, $13),
             landing_page = COALESCE(landing_page, $14),
             channel_group = COALESCE(channel_group, $15),
             traffic_quality = COALESCE(traffic_quality, $16),
             internal_reason = COALESCE(internal_reason, $17),
             environment = COALESCE(environment, $18),
             device_type = COALESCE(device_type, $19),
             browser = COALESCE(browser, $20),
             operating_system = COALESCE(operating_system, $21),
             language = COALESCE(language, $22),
             content_id = COALESCE(content_id, $23),
             campaign_id = COALESCE(campaign_id, $24),
             tracking_link_slug = COALESCE(tracking_link_slug, $25),
             visitante_id = COALESCE(visitante_id, $26::uuid)
         WHERE id_sessao = $1::uuid`,
        [
          idSessaoGravada,
          usuarioLimpo.intId,
          usuarioLimpo.ref,
          instituicaoLimpa,
          usuarioNome,
          instituicaoNome,
          origem.utm.source,
          origem.utm.medium,
          origem.utm.campaign,
          origem.utm.content,
          origem.utm.term,
          origem.referrer_url,
          origem.referrer_dominio,
          origem.landing_page,
          origem.channel_group,
          origem.traffic_quality,
          origem.internal_reason,
          origem.environment,
          origem.device_type,
          origem.browser,
          origem.operating_system,
          origem.language,
          atribuicao.content_id,
          atribuicao.campaign_id,
          atribuicao.tracking_link_slug,
          visitanteId,
        ]
      );

      if (usuarioNome && usuarioLimpo.ref) {
        const chaveUser = usuarioIdentidadeChave(sistemaOrigem, usuarioLimpo.ref);
        if (chaveUser) {
          await client.query(
            `INSERT INTO crm_identidades (tipo, chave, nome, sistema_origem, instituicao_id, visto_em)
             VALUES ('usuario', $1, $2, $3, NULL, NOW())
             ON CONFLICT (tipo, chave) DO UPDATE
               SET nome = EXCLUDED.nome,
                   sistema_origem = COALESCE(EXCLUDED.sistema_origem, crm_identidades.sistema_origem),
                   visto_em = NOW()`,
            [chaveUser, usuarioNome, sistemaOrigem]
          );
        }
      }
      if (instituicaoNome && instituicaoLimpa) {
        await client.query(
          `INSERT INTO crm_identidades (tipo, chave, nome, sistema_origem, instituicao_id, visto_em)
           VALUES ('instituicao', $1, $2, $3, $4::uuid, NOW())
           ON CONFLICT (tipo, chave) DO UPDATE
             SET nome = EXCLUDED.nome,
                 sistema_origem = COALESCE(EXCLUDED.sistema_origem, crm_identidades.sistema_origem),
                 instituicao_id = COALESCE(EXCLUDED.instituicao_id, crm_identidades.instituicao_id),
                 visto_em = NOW()`,
          [instituicaoLimpa, instituicaoNome, sistemaOrigem, instituicaoLimpa]
        );
      }

      const inserted = await client.query(
        `INSERT INTO crm_eventos (
           id_sessao, tipo_evento, url_pagina, tempo_gasto_segundos, dados,
           event_uuid, idempotency_key, event_version, occurred_at_utc,
           environment, event_origin, schema_valid, ingestion_error
         )
         VALUES (
           $1::uuid, $2, $3, $4, $5::jsonb,
           $6::uuid, $7, $8, $9::timestamptz,
           $10, $11, $12, $13
         )
         RETURNING id, criado_em`,
        [
          idSessaoGravada,
          tipoEvento,
          urlPagina,
          tempoSegundos,
          dadosLimpos == null ? null : JSON.stringify(dadosLimpos),
          esqueleto.eventUuid,
          esqueleto.idempotencyKey,
          esqueleto.eventVersion,
          esqueleto.occurredAt,
          origem.environment,
          esqueleto.eventOrigin,
          esquema.schema_valid,
          esquema.ingestion_error,
        ]
      );

      if (!esqueleto.occurredAt) {
        await client.query(
          `UPDATE crm_eventos SET occurred_at_utc = criado_em WHERE id = $1`,
          [inserted.rows[0].id]
        );
      }

      await client.query(
        `UPDATE crm_sessoes
         SET sessao_iniciada_em = COALESCE(sessao_iniciada_em, $2::timestamptz),
             sessao_encerrada_em = $2::timestamptz
         WHERE id_sessao = $1::uuid`,
        [idSessaoGravada, inserted.rows[0].criado_em]
      );

      await client.query('COMMIT');

      if (!definicao.excluido && !definicao.mapeado) {
        const rota = normalizarPath(urlPagina) || null;
        try {
          await registrarNaoMapeado(pool, { sistema: sistemaOrigem, tipo: tipoEvento, rota });
        } catch (errFila) {
          console.warn('⚠️ [crm] fila de não mapeados:', errFila.message);
        }
      }

      return res.status(201).json({
        ok: true,
        id_evento: inserted.rows[0].id,
        id_sessao: idSessaoGravada,
        criado_em: inserted.rows[0].criado_em,
      });
    } catch (err) {
      await client.query('ROLLBACK').catch(() => {});
      if (err.code === '23505' && (esqueleto.eventUuid || esqueleto.idempotencyKey)) {
        try {
          const row = await buscarDuplicado(pool, esqueleto);
          if (row) {
            await registrarDuplicado(pool, esqueleto, row.id);
            return respostaDuplicada(res, row, idSessao);
          }
        } catch (errDup) {
          console.warn('⚠️ [crm] duplicado após conflito:', errDup.message);
        }
      }
      console.error('❌ [crm/tracking/receber]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao registrar evento CRM' });
    } finally {
      client.release();
    }
  });

  /**
   * GET /api/crm/dashboard/funil-freemium?sistema=paneldx&instituicao_id=
   * Agrega funil PLG, conversão, engajamento, retenção 24h, dispositivos + sessões recentes.
   * instituicao_id (UUID, opcional): restringe KPIs e feed àquela conta.
   * tipo_evento=conta_snapshot (e sessões só com snapshot) ficam fora das contagens e do feed.
   * Header: x-crm-secret (ou CRM_TRACKING_SECRET configurado).
   */
  app.get('/api/crm/dashboard/funil-freemium', async (req, res) => {
    if (!crmSecretAuthorized(req)) {
      return res.status(401).json({ ok: false, error: 'x-crm-secret inválido ou ausente' });
    }

    const sistema = String(req.query.sistema || 'paneldx').trim().toLowerCase() || 'paneldx';
    const incluirTeste = parseIncluirTeste(req.query.incluir_teste);
    const instRaw = String(req.query.instituicao_id || '').trim();
    let instituicaoId = null;
    if (instRaw) {
      if (!UUID_RE.test(instRaw)) {
        return res.status(400).json({
          ok: false,
          error: 'instituicao_id deve ser UUID válido',
        });
      }
      instituicaoId = instRaw.toLowerCase();
    }
    const qParams = [sistema, instituicaoId];
    const funilDef = resolveFunil(sistema);
    const isInove4us = funilDef.sistema === 'inove4us' && !funilDef.fallbackDe;
    const isSchool = funilDef.sistema === 'inove4us-school' && !funilDef.fallbackDe;
    const isLoja = funilDef.sistema === 'lojadepaes' && !funilDef.fallbackDe;
    const isPlgLike = isInove4us || isSchool;
    const funilSql = funilDef.funilSql;
    const engagementSql = funilDef.engagementSql;

    const retentionSql = `WITH params AS (
               SELECT NOW() - INTERVAL '24 hours' AS desde
             ),
             novas AS (
               SELECT s.id_sessao
               FROM crm_sessoes s, params p
               WHERE s.sistema_origem = $1
                 AND ($2::uuid IS NULL OR s.instituicao_id = $2::uuid)
                 AND s.criado_em >= p.desde
                 AND EXISTS (
                   SELECT 1 FROM crm_eventos eu
                   WHERE eu.id_sessao = s.id_sessao
                     AND eu.tipo_evento <> 'conta_snapshot'
                 )
             ),
             ativas AS (
               SELECT DISTINCT e.id_sessao
               FROM crm_eventos e
               INNER JOIN crm_sessoes s ON s.id_sessao = e.id_sessao
               CROSS JOIN params p
               WHERE s.sistema_origem = $1
                 AND ($2::uuid IS NULL OR s.instituicao_id = $2::uuid)
                 AND e.criado_em >= p.desde
                 AND e.tipo_evento <> 'conta_snapshot'
             ),
             recorrentes AS (
               SELECT a.id_sessao
               FROM ativas a
               INNER JOIN crm_sessoes s ON s.id_sessao = a.id_sessao
               CROSS JOIN params p
               WHERE s.criado_em < p.desde
             )
             SELECT
               (SELECT COUNT(*)::int FROM novas) AS sessoes_criadas_24h,
               (SELECT COUNT(*)::int FROM ativas) AS sessoes_ativas_24h,
               (SELECT COUNT(*)::int FROM recorrentes) AS sessoes_recorrentes_24h,
               (
                 SELECT COUNT(*)::int
                 FROM ativas a
                 WHERE a.id_sessao IN (SELECT id_sessao FROM novas)
               ) AS sessoes_novas_ativas_24h`;

    const devicesSql = `SELECT
               COUNT(*) FILTER (
                 WHERE user_agent ~* '(mobile|android|iphone|ipod|ipad|webos|blackberry|iemobile|opera mini)'
               )::int AS mobile,
               COUNT(*) FILTER (
                 WHERE COALESCE(user_agent, '') <> ''
                   AND user_agent !~* '(mobile|android|iphone|ipod|ipad|webos|blackberry|iemobile|opera mini)'
               )::int AS desktop,
               COUNT(*) FILTER (
                 WHERE COALESCE(user_agent, '') = ''
               )::int AS desconhecido,
               COUNT(*)::int AS total
             FROM crm_sessoes s
             WHERE s.sistema_origem = $1
               AND ($2::uuid IS NULL OR s.instituicao_id = $2::uuid)
               AND EXISTS (
                 SELECT 1 FROM crm_eventos eu
                 WHERE eu.id_sessao = s.id_sessao
                   AND eu.tipo_evento <> 'conta_snapshot'
               )`;

    const recentesSql = `SELECT s.id_sessao,
                    s.sistema_origem,
                    s.id_usuario_origem,
                    s.usuario_origem_ref,
                    s.instituicao_id,
                    COALESCE(ident_i.nome, s.instituicao_nome) AS instituicao_nome,
                    COALESCE(ident_u.nome, s.usuario_nome) AS usuario_nome,
                    s.criado_em,
                    (
                      SELECT e2.tipo_evento
                      FROM crm_eventos e2
                      WHERE e2.id_sessao = s.id_sessao
                        AND e2.tipo_evento <> 'conta_snapshot'
                      ORDER BY e2.criado_em DESC
                      LIMIT 1
                    ) AS ultimo_evento,
                    (
                      SELECT e2.url_pagina
                      FROM crm_eventos e2
                      WHERE e2.id_sessao = s.id_sessao
                        AND e2.tipo_evento <> 'conta_snapshot'
                      ORDER BY e2.criado_em DESC
                      LIMIT 1
                    ) AS ultima_url,
                    (
                      SELECT COUNT(*)::int
                      FROM crm_eventos e3
                      WHERE e3.id_sessao = s.id_sessao
                        AND e3.tipo_evento <> 'conta_snapshot'
                    ) AS qtd_eventos
             FROM crm_sessoes s
             LEFT JOIN crm_identidades ident_i
               ON ident_i.tipo = 'instituicao'
              AND ident_i.chave = s.instituicao_id::text
             LEFT JOIN crm_identidades ident_u
               ON ident_u.tipo = 'usuario'
              AND ident_u.chave = s.sistema_origem || ':' || s.usuario_origem_ref
             WHERE s.sistema_origem = $1
                 AND ($2::uuid IS NULL OR s.instituicao_id = $2::uuid)
                 AND EXISTS (
                   SELECT 1 FROM crm_eventos eu
                   WHERE eu.id_sessao = s.id_sessao
                     AND eu.tipo_evento <> 'conta_snapshot'
                 )
             ORDER BY s.criado_em DESC
             LIMIT 50`;

    const evolucaoSql = `WITH dias AS (
               SELECT generate_series(
                 (CURRENT_DATE - INTERVAL '29 days')::date,
                 CURRENT_DATE::date,
                 '1 day'::interval
               )::date AS dia
             ),
             ev AS (
               SELECT
                 e.criado_em::date AS dia,
                 COUNT(*)::int AS eventos,
                 COUNT(*) FILTER (WHERE e.tipo_evento = 'pageview')::int AS pageviews
               FROM crm_eventos e
               INNER JOIN crm_sessoes s ON s.id_sessao = e.id_sessao
               WHERE s.sistema_origem = $1
                 AND ($2::uuid IS NULL OR s.instituicao_id = $2::uuid)
                 AND e.tipo_evento <> 'conta_snapshot'
                 AND e.criado_em >= CURRENT_DATE - INTERVAL '29 days'
               GROUP BY e.criado_em::date
             )
             SELECT
               to_char(d.dia, 'DD/MM') AS dia,
               COALESCE(ev.pageviews, 0)::int AS pageviews,
               COALESCE(ev.eventos, 0)::int AS eventos
             FROM dias d
             LEFT JOIN ev ON ev.dia = d.dia
             ORDER BY d.dia ASC`;

    const runBundle = (filterOpts) => {
      const inj = (sql) => injectSessaoCategoriaFilter(sql, filterOpts);
      return Promise.all([
        pool.query(inj(funilSql), qParams),
        pool.query(inj(engagementSql), qParams),
        pool.query(inj(retentionSql), qParams),
        pool.query(inj(devicesSql), qParams),
        pool.query(inj(recentesSql), qParams),
        pool.query(inj(evolucaoSql), qParams),
      ]);
    };

    const shapeBundle = (
      [funilResult, engagementResult, retentionResult, devicesResult, recentesResult, evolucaoResult],
      index,
      defaultCategoria
    ) => {
      const row = funilResult.rows[0] || {};
      const lojaFunil = isLoja ? montarFunilLoja(row) : null;
      const eng = engagementResult.rows[0] || {};
      const ret = retentionResult.rows[0] || {};
      const dev = devicesResult.rows[0] || {};

      const visitasHome = Number(row.visitas_home || 0);
      const cliquesFerramentas = Number(row.cliques_ferramentas || 0);
      const acessoFerramentas = Number(row.acesso_ferramentas || 0);
      const cliquesMesa = Number(row.cliques_mesa_inovador || 0);
      const cliquesSol = Number(row.cliques_solucionador || 0);
      const acessoMesa = Number(row.acesso_mesa_inovador || 0);
      const acessoSol = Number(row.acesso_solucionador || 0);
      const desafiosEstruturados = Number(row.desafios_estruturados || 0);
      const planosGerados = Number(row.planos_gerados || 0);
      const desafiosErro = Number(row.desafios_erro || 0);
      const desafiosFallback = Number(row.desafios_fallback || 0);
      const checkoutsIniciados = Number(row.checkouts_iniciados || 0);
      const pagamentosAprovados = Number(row.pagamentos_aprovados || 0);
      const pagamentosPendentes = Number(row.pagamentos_pendentes || 0);
      const pagamentosErro = Number(row.pagamentos_erro || 0);

      const etapaInteresse = isSchool
        ? desafiosEstruturados
        : isInove4us
          ? desafiosEstruturados
          : cliquesFerramentas;
      const etapaUso = isSchool
        ? planosGerados
        : isInove4us
          ? planosGerados
          : acessoFerramentas;
      const etapaPagamento = isPlgLike ? pagamentosAprovados : 0;
      const convHomeCliques = convPct(etapaInteresse, visitasHome);
      const convCliquesUso = convPct(etapaUso, etapaInteresse);
      const convHomeUso =
        isLoja && lojaFunil
          ? lojaFunil.conversao_visita_aceite_pct
          : convPct(isPlgLike ? etapaPagamento || etapaUso : etapaUso, visitasHome);
      const convPlanoPagamento = convPct(etapaPagamento, etapaUso);

      const avgMesa = Number(eng.avg_mesa_segundos || 0);
      const avgSol = Number(eng.avg_solucionador_segundos || 0);

      const criadas24h = Number(ret.sessoes_criadas_24h || 0);
      const ativas24h = Number(ret.sessoes_ativas_24h || 0);
      const recorrentes24h = Number(ret.sessoes_recorrentes_24h || 0);
      const novasAtivas24h = Number(ret.sessoes_novas_ativas_24h || 0);

      const mobile = Number(dev.mobile || 0);
      const desktop = Number(dev.desktop || 0);
      const desconhecido = Number(dev.desconhecido || 0);
      const dispositivosTotal = Number(dev.total || 0);
      const dispositivosClassificados = mobile + desktop;

      const sessoesRecentes = recentesResult.rows.map((r) => {
        const base = {
          id_sessao: r.id_sessao,
          sistema_origem: r.sistema_origem,
          id_usuario_origem: r.id_usuario_origem,
          usuario_origem_ref: r.usuario_origem_ref || null,
          usuario_nome: nomeOuCodigo(r.usuario_nome, r.usuario_origem_ref),
          instituicao_id: r.instituicao_id || null,
          instituicao_nome: nomeOuCodigo(r.instituicao_nome, r.instituicao_id),
          criado_em: r.criado_em,
          ultimo_evento: r.ultimo_evento,
          ultima_url: r.ultima_url,
          qtd_eventos: r.qtd_eventos,
        };
        if (defaultCategoria) {
          return { ...base, categoria: defaultCategoria };
        }
        return annotateCategoria(base, index);
      });

      return {
        funil: {
          visitas_home: visitasHome,
          cliques_mesa_inovador: cliquesMesa,
          cliques_solucionador: cliquesSol,
          cliques_ferramentas: isPlgLike ? etapaInteresse : cliquesFerramentas,
          acesso_mesa_inovador: acessoMesa,
          acesso_solucionador: acessoSol,
          acesso_ferramentas: isPlgLike ? etapaUso : acessoFerramentas,
          desafios_estruturados: desafiosEstruturados,
          planos_gerados: planosGerados,
          desafios_erro: desafiosErro,
          desafios_fallback: desafiosFallback,
          checkouts_iniciados: checkoutsIniciados,
          pagamentos_aprovados: pagamentosAprovados,
          pagamentos_pendentes: pagamentosPendentes,
          pagamentos_erro: pagamentosErro,
          total_eventos: Number(row.total_eventos || 0),
          total_sessoes: Number(row.total_sessoes || 0),
          taxas_conversao: {
            home_para_cliques_pct: convHomeCliques,
            cliques_para_uso_pct: convCliquesUso,
            home_para_uso_pct: convHomeUso,
            plano_para_pagamento_pct: isPlgLike ? convPlanoPagamento : null,
            dropoff_home_para_cliques_pct: dropoffPct(convHomeCliques),
            dropoff_cliques_para_uso_pct: dropoffPct(convCliquesUso),
            dropoff_plano_para_pagamento_pct: isPlgLike
              ? dropoffPct(convPlanoPagamento)
              : null,
          },
        },
        engajamento: {
          mesa_do_inovador: {
            ...formatDuration(avgMesa),
            amostras: Number(eng.amostras_mesa || 0),
          },
          solucionador: {
            ...formatDuration(avgSol),
            amostras: Number(eng.amostras_solucionador || 0),
          },
        },
        funcionalidades: isSchool
          ? {
              login_sucesso: desafiosEstruturados,
              checkout_iniciar: checkoutsIniciados,
              pagamento_aprovado: pagamentosAprovados,
              pagamento_pendente: pagamentosPendentes,
              pagamento_erro: pagamentosErro,
            }
          : isInove4us
            ? {
                desafio_estruturar: desafiosEstruturados,
                plano_gerar: planosGerados,
                caminho_selecionar: cliquesSol,
                desafio_estruturar_erro: desafiosErro,
                desafio_estruturar_fallback: desafiosFallback,
                checkout_iniciar: checkoutsIniciados,
                pagamento_aprovado: pagamentosAprovados,
                pagamento_pendente: pagamentosPendentes,
                pagamento_erro: pagamentosErro,
              }
            : null,
        retencao: {
          janela_horas: 24,
          sessoes_criadas_24h: criadas24h,
          sessoes_ativas_24h: ativas24h,
          sessoes_novas_ativas_24h: novasAtivas24h,
          sessoes_recorrentes_24h: recorrentes24h,
          taxa_retencao_pct: roundPct(recorrentes24h, ativas24h),
        },
        dispositivos: {
          mobile,
          desktop,
          desconhecido,
          total: dispositivosTotal,
          mobile_pct: roundPct(mobile, dispositivosClassificados),
          desktop_pct: roundPct(desktop, dispositivosClassificados),
        },
        sessoes_recentes: sessoesRecentes,
        evolucao_acessos: evolucaoResult.rows.map((r) => ({
          dia: r.dia,
          pageviews: Number(r.pageviews || 0),
          eventos: Number(r.eventos || 0),
        })),
        ...(lojaFunil
          ? {
              funil_etapas: lojaFunil.etapas,
              funil_ramos: lojaFunil.ramos,
              funil_nota: lojaFunil.nota,
            }
          : {}),
        ...(funilDef.sistema === 'generico'
          ? {
              funil_etapas: [
                {
                  chave: 'visita',
                  rotulo: 'Visita',
                  sessoes: Number(row.etapa_visita || 0),
                },
                {
                  chave: 'acesso',
                  rotulo: 'Acesso',
                  sessoes: Number(row.etapa_acesso || 0),
                },
                {
                  chave: 'uso',
                  rotulo: 'Uso',
                  sessoes: Number(row.etapa_uso || 0),
                },
              ],
            }
          : {}),
      };
    };

    try {
      const index = await loadMarcacoesIndex(pool);
      const [mainBundle, homoBundle, internoBundle] = await Promise.all([
        runBundle({ incluirTeste }),
        runBundle({ onlyHomologacao: true }),
        runBundle({ onlyInterno: true }),
      ]);
      const main = shapeBundle(mainBundle, index, null);
      const homo = shapeBundle(homoBundle, index, 'homologacao');
      const interno = shapeBundle(internoBundle, index, 'interno');

      return res.json({
        ok: true,
        sistema_origem: sistema,
        instituicao_id: instituicaoId,
        funil_modelo: funilDef.modelo,
        fallbackDe: funilDef.fallbackDe,
        incluir_teste: incluirTeste,
        ...main,
        homologacao: homo,
        interno,
      });
    } catch (err) {
      console.error('❌ [crm/dashboard/funil-freemium]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao agregar funil freemium' });
    }
  });

  app.get('/api/crm/qualidade', async (req, res) => {
    if (!crmSecretAuthorized(req)) {
      return res.status(401).json({ ok: false, error: 'x-crm-secret inválido ou ausente' });
    }
    const desdeParsed = parseIsoParam(req.query.desde, 'desde');
    if (desdeParsed.error) return res.status(400).json({ ok: false, error: desdeParsed.error });
    const ateParsed = parseIsoParam(req.query.ate, 'ate');
    if (ateParsed.error) return res.status(400).json({ ok: false, error: ateParsed.error });
    const ate = ateParsed.value || new Date();
    const desde = desdeParsed.value || new Date(ate.getTime() - 30 * 24 * 60 * 60 * 1000);
    if (desde.getTime() >= ate.getTime()) {
      return res.status(400).json({ ok: false, error: 'desde deve ser anterior a ate' });
    }
    const periodo = [desde.toISOString(), ate.toISOString()];
    const sistema = String(req.query.sistema || '').trim().toLowerCase() || null;
    try {
      const [fila, duplicados, invalidos, qualidades, coleta, paginas] = await Promise.all([
        pool.query(
          `SELECT sistema_origem, tipo_evento, rota, qtd, primeira_em, ultima_em, responsavel, resolvido
             FROM crm_eventos_nao_mapeados
            WHERE resolvido = FALSE
              AND ultima_em >= $1
              AND ultima_em < $2
            ORDER BY qtd DESC, ultima_em DESC`,
          periodo
        ),
        pool.query(
          `SELECT COUNT(*)::int AS n
             FROM crm_eventos_duplicados
            WHERE barrado_em >= NOW() - INTERVAL '24 hours'`
        ),
        pool.query(
          `SELECT tipo_evento, ingestion_error, COUNT(*)::int AS qtd
             FROM crm_eventos
            WHERE schema_valid = FALSE
              AND criado_em >= $1
              AND criado_em < $2
            GROUP BY tipo_evento, ingestion_error
            ORDER BY qtd DESC, tipo_evento`,
          periodo
        ),
        pool.query(
          `SELECT COALESCE(NULLIF(traffic_quality, ''), 'desconhecido') AS traffic_quality,
                  COUNT(*)::int AS sessoes
             FROM crm_sessoes
            WHERE criado_em >= $1
              AND criado_em < $2
            GROUP BY 1
            ORDER BY sessoes DESC`,
          periodo
        ),
        lerColeta(pool),
        pool.query(
          `SELECT s.sistema_origem, e.tipo_evento, e.url_pagina, e.criado_em
             FROM crm_eventos e
             JOIN crm_sessoes s ON s.id_sessao = e.id_sessao
            WHERE e.criado_em >= $1
              AND e.criado_em < $2
              AND e.tipo_evento <> 'conta_snapshot'
              AND ($3::text IS NULL OR s.sistema_origem = $3)
              AND COALESCE(NULLIF(btrim(s.traffic_quality), ''), 'desconhecido')
                  NOT IN ('interno', 'teste', 'robo_provavel')
              AND (${CATEGORIA_SESSAO_SQL}) = 'real'`,
          [...periodo, sistema]
        ),
      ]);
      return res.json({
        ok: true,
        periodo: { desde: desde.toISOString(), ate: ate.toISOString() },
        nao_mapeados: fila.rows,
        duplicados_24h: Number(duplicados.rows[0] && duplicados.rows[0].n) || 0,
        schema_invalidos: invalidos.rows,
        traffic_quality: qualidades.rows,
        coleta: coleta,
        paginas_sem_classificacao: paginasSemClassificacao(paginas.rows),
      });
    } catch (err) {
      console.error('❌ [crm/qualidade]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao ler qualidade do dado' });
    }
  });

  registerCrmSessoesGruposRoutes(app, pool, { crmSecretAuthorized });
  registerCrmContasRoutes(app, pool, { crmSecretAuthorized });
  registerCrmUsoRoutes(app, pool, { crmSecretAuthorized });
  registerCrmPosVendaRoutes(app, pool, { crmSecretAuthorized });
  registerCrmNinaFeedbacksRoutes(app, { crmSecretAuthorized });
}

module.exports = {
  registerCrmTrackingRoutes,
  crmSecretAuthorized,
  hashIp,
  parseDisplayNome,
  parseUsuarioOrigem,
  sanitizarIngestaoLoja,
  resolverChannelGroup,
  classificarTrafego,
  normalizarUtm,
  classificarDispositivo,
  montarOrigemSessao,
  sanitizarUrlRastreio,
};
