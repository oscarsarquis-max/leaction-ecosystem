'use strict';

/**
 * Alerta de coleta parada, no mesmo desenho do status-watcher:
 * intervalo, estado em arquivo, e-mail só na transição.
 *
 * CRM_COLETA_ALERT_ENABLED=false por padrão. O PanelDX está ativo e parado
 * desde setembro; ligar isto dispara o alerta na primeira passada.
 *
 *   CRM_COLETA_ALERT_ENABLED=false
 *   CRM_COLETA_ALERT_INTERVAL_MS=300000
 *   CRM_COLETA_ALERT_HORAS=48
 *   CRM_COLETA_ALERT_STATE_PATH=...
 */

const fs = require('fs');
const path = require('path');
const os = require('os');
const { isSesMailConfigured, sendStatusAlertEmail, alertTo, alertFrom } = require('./ses-mailer');

const DEFAULT_INTERVAL_MS = 300_000;
const DEFAULT_HORAS = 48;

function log(...args) {
  console.log('[crm/coleta]', ...args);
}

function warn(...args) {
  console.warn('[crm/coleta]', ...args);
}

function isColetaAlertEnabled() {
  const flag = String(process.env.CRM_COLETA_ALERT_ENABLED || '').trim().toLowerCase();
  return flag === '1' || flag === 'true' || flag === 'on';
}

function intervalMs() {
  const n = Number(process.env.CRM_COLETA_ALERT_INTERVAL_MS);
  return Number.isFinite(n) && n >= 60_000 ? n : DEFAULT_INTERVAL_MS;
}

function horasLimite() {
  const n = Number(process.env.CRM_COLETA_ALERT_HORAS);
  return Number.isFinite(n) && n > 0 ? n : DEFAULT_HORAS;
}

function statePath() {
  const explicit = String(process.env.CRM_COLETA_ALERT_STATE_PATH || '').trim();
  if (explicit) return explicit;
  if (process.env.NODE_ENV === 'production') {
    return '/var/tmp/actionhub-crm-coleta-state.json';
  }
  return path.join(__dirname, '..', '..', '..', '.dev-logs', 'crm-coleta-state.json');
}

function readState() {
  try {
    if (!fs.existsSync(statePath())) return { sistemas: {} };
    const raw = JSON.parse(fs.readFileSync(statePath(), 'utf8'));
    return {
      sistemas: raw.sistemas && typeof raw.sistemas === 'object' ? raw.sistemas : {},
    };
  } catch {
    return { sistemas: {} };
  }
}

function writeState(state) {
  const file = statePath();
  try {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, JSON.stringify(state, null, 2), 'utf8');
  } catch (err) {
    warn('falha ao gravar estado:', err.message);
  }
}

function horasDesde(quando, agora) {
  if (!quando) return null;
  const t = new Date(quando).getTime();
  if (Number.isNaN(t)) return null;
  return Math.round(((agora.getTime() - t) / 36e5) * 10) / 10;
}

function classificarColeta(ativo, ultimo, agora, limite) {
  if (ativo !== true) {
    return { estado: 'inativo', dispararia: false, horas: horasDesde(ultimo, agora) };
  }
  if (ultimo == null) {
    return { estado: 'aguardando_primeira_coleta', dispararia: false, horas: null };
  }
  const horas = horasDesde(ultimo, agora);
  const parada = horas > limite;
  return { estado: parada ? 'parada' : 'ok', dispararia: parada, horas };
}

/**
 * @param {import('pg').Pool} pool
 * @param {Date} [agora]
 */
async function lerColeta(pool, agora = new Date()) {
  const limite = horasLimite();
  const [origens, ultimos] = await Promise.all([
    pool.query(`SELECT slug, ativo, alerta_horas FROM crm_origens ORDER BY slug`),
    pool.query(
      `SELECT s.sistema_origem, MAX(e.criado_em) AS ultimo
         FROM crm_eventos e
         INNER JOIN crm_sessoes s ON s.id_sessao = e.id_sessao
        GROUP BY s.sistema_origem`
    ),
  ]);
  const porSistema = new Map(ultimos.rows.map((row) => [row.sistema_origem, row.ultimo]));
  const vistos = new Set();
  const linhas = [];
  for (const origem of origens.rows) {
    vistos.add(origem.slug);
    const ultimo = porSistema.get(origem.slug) || null;
    const horasSistema = Number(origem.alerta_horas);
    const limiteSistema = Number.isFinite(horasSistema) && horasSistema > 0 ? horasSistema : limite;
    const cls = classificarColeta(origem.ativo === true, ultimo, agora, limiteSistema);
    linhas.push({
      sistema: origem.slug,
      ativo: origem.ativo === true,
      ultimo_evento_em: ultimo,
      horas: cls.horas,
      alerta_horas: limiteSistema,
      estado: cls.estado,
      dispararia: cls.dispararia,
    });
  }
  for (const [sistema, ultimo] of porSistema) {
    if (vistos.has(sistema)) continue;
    const cls = classificarColeta(false, ultimo, agora, limite);
    linhas.push({
      sistema,
      ativo: false,
      ultimo_evento_em: ultimo,
      horas: cls.horas,
      estado: 'sem_catalogo',
      dispararia: false,
    });
  }
  return linhas;
}

function transicaoColeta(anterior, proximo) {
  if (anterior === proximo) return null;
  if (proximo === 'parada' && anterior !== 'parada') return 'parada';
  if (anterior === 'parada' && proximo === 'ok') return 'volta';
  return null;
}

function envLabel() {
  return process.env.ACTION_HUB_PUBLIC_URL || process.env.HOSTNAME || os.hostname() || 'action-hub';
}

function emailColeta(linha, transicao) {
  const parada = transicao === 'parada';
  const subject = parada
    ? `[CRM] Coleta parada: ${linha.sistema}`
    : `[CRM] Coleta voltou: ${linha.sistema}`;
  const text = [
    parada
      ? 'ALERTA: sistema ativo sem evento novo além do limite.'
      : 'RECUPERAÇÃO: o sistema voltou a receber eventos.',
    '',
    `Sistema: ${linha.sistema}`,
    `Estado: ${linha.estado}`,
    `Último evento (UTC): ${linha.ultimo_evento_em ? new Date(linha.ultimo_evento_em).toISOString() : 'nunca'}`,
    `Horas desde o último: ${linha.horas == null ? '—' : linha.horas}`,
    `Limite (horas): ${horasLimite()}`,
    `Ambiente: ${envLabel()}`,
    '',
    `Destinatários: ${alertTo().join(', ')}`,
    `Remetente: ${alertFrom()}`,
  ].join('\n');
  return { subject, text };
}

function startCrmColetaWatcher(pool) {
  if (!isColetaAlertEnabled()) {
    log('desligado (CRM_COLETA_ALERT_ENABLED)');
    return { stop() {} };
  }
  if (!isSesMailConfigured()) {
    warn('habilitado mas STATUS_ALERT_FROM ausente — watcher não inicia');
    return { stop() {} };
  }

  const interval = intervalMs();
  let running = false;
  let timer = null;
  log(`iniciado interval=${interval}ms horas=${horasLimite()} state=${statePath()}`);

  async function tick() {
    if (running) return;
    running = true;
    try {
      const linhas = await lerColeta(pool);
      const state = readState();
      for (const linha of linhas) {
        if (!linha.ativo) continue;
        const prev = state.sistemas[linha.sistema] || {};
        const anterior = prev.estado || null;
        const transicao = transicaoColeta(anterior, linha.estado);
        if (!transicao) {
          state.sistemas[linha.sistema] = { estado: linha.estado, ultimoAlertaEm: prev.ultimoAlertaEm || null };
          continue;
        }
        const mail = emailColeta(linha, transicao);
        try {
          const sent = await sendStatusAlertEmail(mail);
          log(`e-mail enviado: ${mail.subject} id=${sent.messageId || '?'}`);
          state.sistemas[linha.sistema] = {
            estado: linha.estado,
            ultimoAlertaEm: new Date().toISOString(),
          };
        } catch (err) {
          warn(`falha SES (${linha.sistema}):`, err.message);
        }
      }
      writeState(state);
    } catch (err) {
      warn('ciclo falhou:', err.message);
    } finally {
      running = false;
    }
  }

  const bootDelay = Number(process.env.CRM_COLETA_ALERT_BOOT_DELAY_MS);
  const delay = Number.isFinite(bootDelay) && bootDelay >= 0 ? bootDelay : 15_000;
  setTimeout(() => {
    void tick();
  }, delay);
  timer = setInterval(() => {
    void tick();
  }, interval);
  if (typeof timer.unref === 'function') timer.unref();

  return {
    stop() {
      if (timer) clearInterval(timer);
      timer = null;
    },
    tick,
  };
}

module.exports = {
  startCrmColetaWatcher,
  isColetaAlertEnabled,
  horasLimite,
  lerColeta,
  classificarColeta,
  transicaoColeta,
};
