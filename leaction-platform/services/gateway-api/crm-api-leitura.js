'use strict';

/**
 * API de leitura v1 para o Muse (prompt 161).
 * Somente GET, credencial própria, sem x-crm-secret.
 * Não devolve conta, sessão, evento individual nem dado de pagamento unitário.
 */

const crypto = require('crypto');
const { CATEGORIA_SESSAO_SQL } = require('./crm-marcacoes');
const { FUNIS } = require('./crm-funis');

const VERSAO = 'v1';
const DEFINICOES = '161';
const FUSO = 'America/Fortaleza';
const OFFSET = '-03:00';
const DIA_MS = 24 * 60 * 60 * 1000;
const CACHE_MS = 5 * 60 * 1000;
const ESCOPOS = ['crm:pecas:read', 'crm:campanhas:read', 'crm:canais:read', 'crm:qualidade:read'];
const APP_ID_RE = /^[a-z0-9][a-z0-9_-]{0,63}$/;
const SEGREDO_RE = /^[A-Za-z0-9_-]{16,128}$/;
const CONTENT_RE = /^[A-Za-z0-9_-]{1,32}$/;
const CANAIS = ['instagram', 'blog', 'whatsapp', 'youtube', 'tiktok', 'facebook', 'google', 'linkedin', 'outro'];
const ESTADOS = ['rascunho', 'aprovado', 'agendado', 'publicado', 'corrigido', 'arquivado'];
const FORMATOS = ['post', 'carrossel', 'reels', 'stories', 'artigo', 'video', 'outro'];
const AMBIENTES = ['producao', 'teste'];
const QUALIDADES_FORA = ['interno', 'teste', 'robo_provavel', 'monitoramento', 'muse'];
const APPS_RECEITA = ['inove4us', 'inove4us-school', 'recipes', 'recipo'];

const MARCAS = {
  inove4us: 'inove4us',
  'inove4us-school': 'inove4us School',
  lojadepaes: 'Loja de Pães',
  lepain: 'LePain',
  centraldopadeiro: 'Central do Padeiro',
  recipes: 'Recipes',
  recipo: 'Recipo',
  paneldx: 'PanelDX',
  chamelleon: 'Chamelleon',
};

const PROIBIDOS = new Set([
  'instituicao_id', 'instituicao', 'instituicao_nome', 'escola', 'usuario', 'usuario_nome',
  'usuario_origem_ref', 'id_usuario', 'id_sessao', 'email', 'documento', 'telefone', 'endereco',
  'localizacao', 'url_pagina', 'destino_url', 'ip_hmac', 'read_secret_hash', 'read_secret',
  'authorization', 'x-app-secret', 'prompt', 'pei', 'aee', 'payer_email', 'pix', 'cartao',
  'gateway_reference', 'raw_response', 'dados', 'user_id', 'visitor_id', 'conta', 'parceiro',
]);

const FILTRO_PRODUCAO = `
  COALESCE(NULLIF(btrim(s.traffic_quality), ''), 'desconhecido')
    NOT IN ('interno', 'teste', 'robo_provavel', 'monitoramento', 'muse')
  AND (${CATEGORIA_SESSAO_SQL}) NOT IN ('interno', 'teste')
`;

const ETAPAS = {
  inove4us: {
    coletadas: [
      { chave: 'acesso', codigos: ['page:acesso'] },
      { chave: 'treinamento', codigos: ['page:treinamento'] },
      { chave: 'desafio', codigos: ['desafio_estruturar', 'desafio_estruturar_fallback'] },
      { chave: 'plano', codigos: ['plano_gerar'] },
      { chave: 'pagamento', codigos: ['pagamento_aprovado'] },
    ],
    ausentes: [
      { chave: 'cadastro_iniciado', motivo: 'nao_coletado' },
      { chave: 'cadastro_concluido', motivo: 'nao_coletado' },
      { chave: 'ativacao', motivo: 'nao_coletado' },
    ],
  },
  'inove4us-school': {
    coletadas: [
      { chave: 'acesso', codigos: ['page:acesso'] },
      { chave: 'login', codigos: ['login_sucesso'] },
      { chave: 'escola_criada', codigos: ['escola_gratuita_criada'] },
      { chave: 'checkout', codigos: ['checkout_iniciar'] },
      { chave: 'pagamento', codigos: ['pagamento_aprovado'] },
    ],
    ausentes: [
      { chave: 'cadastro_iniciado', motivo: 'nao_coletado' },
      { chave: 'ativacao', motivo: 'nao_coletado' },
    ],
  },
  recipes: {
    coletadas: [
      { chave: 'acesso', codigos: ['page:acesso', 'page:visita'] },
      { chave: 'cadastro', codigos: ['cadastro_concluir'] },
      { chave: 'checkout', codigos: ['checkout_iniciar'] },
      { chave: 'assinatura', codigos: ['pagamento_aprovado'] },
    ],
    ausentes: [
      { chave: 'padaria_criada', motivo: 'nao_coletado' },
      { chave: 'ficha', motivo: 'nao_coletado' },
      { chave: 'custo', motivo: 'nao_coletado' },
    ],
  },
  recipo: {
    coletadas: [
      { chave: 'acesso', codigos: ['page:acesso', 'page:visita'] },
      { chave: 'cadastro', codigos: ['cadastro_concluir'] },
      { chave: 'checkout', codigos: ['checkout_iniciar'] },
      { chave: 'assinatura', codigos: ['pagamento_aprovado'] },
    ],
    ausentes: [
      { chave: 'padaria_criada', motivo: 'nao_coletado' },
      { chave: 'ficha', motivo: 'nao_coletado' },
      { chave: 'custo', motivo: 'nao_coletado' },
    ],
  },
  lojadepaes: {
    coletadas: [
      { chave: 'visita', codigos: ['pageview', 'page:vitrine', 'page:visita'] },
      { chave: 'vitrine', codigos: ['page:vitrine'] },
      { chave: 'produto', codigos: ['page:produto'] },
      { chave: 'escolha', codigos: ['fornada_escolher'] },
      { chave: 'carrinho', codigos: ['page:carrinho', 'carrinho_adicionar'] },
      { chave: 'pedido', codigos: ['pedido_enviar'] },
      { chave: 'aceite', codigos: ['pedido_aceitar'] },
      { chave: 'pagamento', codigos: ['pagamento_registrar'] },
    ],
    ausentes: [
      { chave: 'checkout', motivo: 'nao_coletado' },
      { chave: 'pedido_pago', motivo: 'fora_do_hub' },
    ],
  },
  lepain: {
    coletadas: [
      { chave: 'visita', codigos: ['page:visita', 'pageview'] },
      { chave: 'acesso', codigos: ['login_sucesso'] },
      { chave: 'uso', codigos: ['uso'] },
      { chave: 'compartilhamento', codigos: ['compartilhar'] },
      { chave: 'clique_comercial', codigos: ['cta_loja', 'cta_recipes', 'cta_instagram', 'cta_whatsapp', 'cta_externo'] },
    ],
    ausentes: [
      { chave: 'leitura', motivo: 'nao_coletado' },
      { chave: 'leitura_engajada', motivo: 'nao_coletado' },
      { chave: 'conclusao', motivo: 'nao_coletado' },
      { chave: 'lista', motivo: 'nao_coletado' },
    ],
  },
  generico: {
    coletadas: [
      { chave: 'visita', codigos: ['page:visita', 'pageview'] },
      { chave: 'acesso', codigos: ['login_sucesso'] },
      { chave: 'uso', codigos: ['*nao_pageview'] },
    ],
    ausentes: [],
  },
};

const CONVERSOES = {
  inove4us: [
    { chave: 'assinatura', codigos: ['pagamento_aprovado'] },
    { chave: 'cadastro', codigos: null, motivo: 'nao_coletado' },
    { chave: 'pedido', codigos: null, motivo: 'nao_aplicavel' },
  ],
  'inove4us-school': [
    { chave: 'escola_criada', codigos: ['escola_gratuita_criada'] },
    { chave: 'assinatura', codigos: ['pagamento_aprovado'] },
    { chave: 'cadastro', codigos: null, motivo: 'nao_coletado' },
  ],
  recipes: [
    { chave: 'cadastro', codigos: ['cadastro_concluir'] },
    { chave: 'assinatura', codigos: ['pagamento_aprovado'] },
    { chave: 'pedido', codigos: null, motivo: 'nao_aplicavel' },
  ],
  recipo: [
    { chave: 'cadastro', codigos: ['cadastro_concluir'] },
    { chave: 'assinatura', codigos: ['pagamento_aprovado'] },
    { chave: 'pedido', codigos: null, motivo: 'nao_aplicavel' },
  ],
  lojadepaes: [
    { chave: 'pedido', codigos: ['pedido_enviar'] },
    { chave: 'aceite', codigos: ['pedido_aceitar'] },
    { chave: 'pagamento', codigos: ['pagamento_registrar'] },
    { chave: 'assinatura', codigos: null, motivo: 'nao_aplicavel' },
  ],
  lepain: [
    { chave: 'clique_comercial', codigos: ['cta_loja', 'cta_recipes', 'cta_instagram', 'cta_whatsapp', 'cta_externo', 'compartilhar'] },
    { chave: 'lista', codigos: null, motivo: 'nao_coletado' },
    { chave: 'assinatura', codigos: null, motivo: 'nao_aplicavel' },
  ],
  generico: [
    { chave: 'cadastro', codigos: null, motivo: 'nao_coletado' },
    { chave: 'assinatura', codigos: null, motivo: 'nao_coletado' },
    { chave: 'pedido', codigos: null, motivo: 'nao_coletado' },
  ],
};

const PRINCIPAL = {
  inove4us: { tipo: 'assinatura', regra: 'pagamento_aprovado na sessão atribuída à peça' },
  'inove4us-school': { tipo: 'assinatura', regra: 'pagamento_aprovado na sessão atribuída à peça' },
  recipes: { tipo: 'assinatura', regra: 'pagamento_aprovado na sessão atribuída à peça' },
  recipo: { tipo: 'assinatura', regra: 'pagamento_aprovado na sessão atribuída à peça' },
  lojadepaes: { tipo: 'pedido', regra: 'pedido_enviar na sessão atribuída à peça; pedido pago não está no Hub' },
  lepain: { tipo: 'clique_comercial', regra: 'cta_* na sessão atribuída à peça' },
};

const taxas = new Map();
const cache = new Map();
let retencaoTimer = null;

function limparEstadoLeitura() {
  taxas.clear();
  cache.clear();
}

function agoraMs() {
  return Date.now();
}

function iso(valor) {
  if (!valor) return null;
  const d = valor instanceof Date ? valor : new Date(valor);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

function hashSegredo(segredo) {
  return crypto.createHash('sha256').update(String(segredo), 'utf8').digest('hex');
}

function ipHmac(ip) {
  const chave = String(process.env.CRM_LEITURA_IP_HMAC_KEY || process.env.JWT_SECRET || '').trim();
  const origem = String(ip || '').trim();
  if (!chave || !origem) return null;
  return crypto.createHmac('sha256', chave).update(origem).digest('hex');
}

function pedidoHttps(req) {
  if (process.env.NODE_ENV !== 'production') return true;
  const proto = String(req.headers['x-forwarded-proto'] || '').split(',')[0].trim().toLowerCase();
  return proto === 'https' || req.secure === true;
}

function segredoNaQuery(req) {
  const q = req.query || {};
  return ['secret', 'x-app-secret', 'x-app-id', 'app_secret', 'token'].some((k) => q[k] != null && q[k] !== '');
}

function consumirTaxa(chave, limite) {
  const agora = agoraMs();
  const item = taxas.get(chave) || { inicio: agora, n: 0 };
  if (agora - item.inicio >= 60 * 1000) {
    item.inicio = agora;
    item.n = 0;
  }
  item.n += 1;
  taxas.set(chave, item);
  const retry = Math.max(1, Math.ceil((item.inicio + 60 * 1000 - agora) / 1000));
  return { ok: item.n <= limite, retry };
}

function buffersIguais(hexGuardado, segredo) {
  const recebido = crypto.createHash('sha256').update(String(segredo), 'utf8').digest();
  const guardado = Buffer.alloc(32);
  const hex = String(hexGuardado || '').trim().toLowerCase();
  let conhecido = false;
  if (/^[0-9a-f]{64}$/.test(hex)) {
    Buffer.from(hex, 'hex').copy(guardado);
    conhecido = true;
  }
  const iguais = crypto.timingSafeEqual(recebido, guardado);
  return conhecido && iguais;
}

function sistemaDe(slug) {
  return String(slug || '');
}

function planoDe(sistema) {
  if (ETAPAS[sistema]) return sistema;
  return 'generico';
}

function etapasDo(sistema) {
  return ETAPAS[planoDe(sistema)] || ETAPAS.lepain;
}

function conversoesDo(sistema) {
  return CONVERSOES[planoDe(sistema)] || CONVERSOES.lepain;
}

function contaCanal(conta) {
  const s = String(conta || '').trim();
  if (!/^@?[A-Za-z0-9._]{2,30}$/.test(s)) return null;
  return s.startsWith('@') ? s : `@${s}`;
}

function dataSoDia(valor) {
  return /^\d{4}-\d{2}-\d{2}$/.test(String(valor || ''));
}

function resolverInstante(valor, papel) {
  const bruto = String(valor || '').trim();
  if (!bruto) return { value: null };
  if (dataSoDia(bruto)) {
    if (papel === 'ate') {
      const inicio = new Date(`${bruto}T00:00:00${OFFSET}`);
      if (Number.isNaN(inicio.getTime())) return { error: 'data_invalida' };
      return { value: new Date(inicio.getTime() + DIA_MS) };
    }
    const inicio = new Date(`${bruto}T00:00:00${OFFSET}`);
    if (Number.isNaN(inicio.getTime())) return { error: 'data_invalida' };
    return { value: inicio };
  }
  const d = new Date(bruto);
  if (Number.isNaN(d.getTime())) return { error: 'data_invalida' };
  return { value: d };
}

function resolverPeriodos(query, granularidade) {
  const pubDesde = resolverInstante(query.publicado_desde, 'desde');
  const pubAte = resolverInstante(query.publicado_ate, 'ate');
  if (pubDesde.error || pubAte.error) return { error: 'data_invalida' };
  let evDesde = resolverInstante(query.eventos_desde, 'desde');
  let evAte = resolverInstante(query.eventos_ate, 'ate');
  if (evDesde.error || evAte.error) return { error: 'data_invalida' };
  const agora = new Date();
  let padrao = false;
  if (!evDesde.value && !evAte.value) {
    evAte = { value: agora };
    evDesde = { value: new Date(agora.getTime() - 90 * DIA_MS) };
    padrao = true;
  } else if (!evDesde.value || !evAte.value) {
    return { error: 'periodo_incompleto' };
  }
  if (pubDesde.value && pubAte.value && pubDesde.value.getTime() >= pubAte.value.getTime()) {
    return { error: 'periodo_invertido' };
  }
  if (evDesde.value.getTime() >= evAte.value.getTime()) return { error: 'periodo_invertido' };
  const faixa = evAte.value.getTime() - evDesde.value.getTime();
  if (granularidade === 'hora' && faixa > 14 * DIA_MS) return { error: 'granularidade_excedida' };
  if (granularidade === 'dia' && faixa > 366 * DIA_MS) return { error: 'granularidade_excedida' };
  if (faixa > 366 * DIA_MS) return { error: 'periodo_longo' };
  const duracao = evAte.value.getTime() - evDesde.value.getTime();
  return {
    publicacao: { desde: iso(pubDesde.value), ate: iso(pubAte.value), aplicado: Boolean(pubDesde.value || pubAte.value) },
    eventos: { desde: evDesde.value, ate: evAte.value, padrao },
    anterior: {
      desde: new Date(evDesde.value.getTime() - duracao),
      ate: evDesde.value,
    },
  };
}

function lerLimit(query) {
  if (query.limit == null || query.limit === '') return { value: 50 };
  if (!/^\d+$/.test(String(query.limit))) return { error: 'limit_invalido' };
  const n = Number(query.limit);
  if (n < 1 || n > 200) return { error: 'limit_invalido' };
  return { value: n };
}

function filtroDesconhecido(query, permitidos) {
  const extra = Object.keys(query).filter((k) => !permitidos.has(k) && query[k] !== '');
  return extra.length ? extra : null;
}

function valorFora(nome, valor, lista) {
  if (valor == null || valor === '') return null;
  if (!lista.includes(String(valor))) return nome;
  return null;
}

function varrerProibidos(valor) {
  if (Array.isArray(valor)) {
    valor.forEach(varrerProibidos);
    return;
  }
  if (!valor || typeof valor !== 'object') return;
  for (const [chave, item] of Object.entries(valor)) {
    if (PROIBIDOS.has(chave)) {
      const err = new Error('campo_proibido');
      err.campo = chave;
      throw err;
    }
    varrerProibidos(item);
  }
}

function codificarCursor(row) {
  const payload = {
    p: row.publicado_em ? new Date(row.publicado_em).toISOString() : '',
    i: row.content_id,
  };
  return Buffer.from(JSON.stringify(payload), 'utf8').toString('base64url');
}

function decodificarCursor(raw) {
  if (raw == null || raw === '') return null;
  try {
    const obj = JSON.parse(Buffer.from(String(raw), 'base64url').toString('utf8'));
    if (!obj || typeof obj.i !== 'string' || !CONTENT_RE.test(obj.i)) return { erro: true };
    if (obj.p !== '' && Number.isNaN(Date.parse(obj.p))) return { erro: true };
    return { publicado_em: obj.p || null, content_id: obj.i };
  } catch {
    return { erro: true };
  }
}

function compararPecas(a, b) {
  const ap = a.publicado_em ? new Date(a.publicado_em).getTime() : null;
  const bp = b.publicado_em ? new Date(b.publicado_em).getTime() : null;
  if (ap != null && bp != null && ap !== bp) return bp - ap;
  if (ap == null && bp != null) return 1;
  if (ap != null && bp == null) return -1;
  return String(a.content_id).localeCompare(String(b.content_id));
}

function aposCursor(row, cursor) {
  if (!cursor) return true;
  return compararPecas({ publicado_em: cursor.publicado_em, content_id: cursor.content_id }, row) < 0;
}

function paginarEstavel(rows, limit, cursor) {
  const ordenadas = [...rows].sort(compararPecas).filter((row) => aposCursor(row, cursor));
  const pagina = ordenadas.slice(0, limit);
  const extra = ordenadas.length > limit;
  return {
    pagina,
    cursor: extra && pagina.length ? codificarCursor(pagina[pagina.length - 1]) : null,
    total: rows.length,
  };
}

function revelarReceita(centavos, conversoesPagas) {
  const n = Number(conversoesPagas) || 0;
  if (n < 5) {
    return { receita_liquida_centavos: null, moeda: 'BRL', conversoes_pagas: n, reembolsos_centavos: null, receita_suprimida: true };
  }
  if (centavos == null) {
    return { receita_liquida_centavos: null, moeda: 'BRL', conversoes_pagas: n, reembolsos_centavos: null, receita_suprimida: false, motivo: 'valor_indisponivel' };
  }
  return { receita_liquida_centavos: Number(centavos), moeda: 'BRL', conversoes_pagas: n, reembolsos_centavos: null, receita_suprimida: false };
}

function receitaLoja() {
  return { receita_liquida_centavos: null, moeda: 'BRL', conversoes_pagas: null, reembolsos_centavos: null, receita_suprimida: false, motivo: 'fora_do_hub' };
}

function atribuicao(temLink) {
  if (!temLink) {
    return { nivel: 'sem_rastreio', metodo: 'nenhum', modelo: 'nenhum', janela_horas: null, cobertura: 'sem_link_rastreado' };
  }
  return { nivel: 'forte', metodo: 'link', modelo: 'primeiro_toque', janela_horas: null, cobertura: 'sessao_com_content_id' };
}

function excluidosMeta(roboPrevia) {
  return {
    interno: 'fora_da_producao',
    teste: 'fora_da_producao',
    robo_provavel: 'fora_da_producao',
    monitoramento: 'fora_da_producao',
    muse: 'sem_marcador',
    robo_previa: Number(roboPrevia) || 0,
  };
}

async function contarRobosPrevia(pool, desde, ate) {
  const found = await pool.query(
    `SELECT COUNT(*)::int AS n
       FROM crm_eventos e
      WHERE e.tipo_evento = 'link_clicado'
        AND e.dados->>'robo' = 'true'
        AND ($1::timestamptz IS NULL OR e.criado_em >= $1)
        AND ($2::timestamptz IS NULL OR e.criado_em < $2)
      /* leitura-robo-previa */`,
    [desde ? new Date(desde).toISOString() : null, ate ? new Date(ate).toISOString() : null]
  );
  return Number(found.rows[0] && found.rows[0].n) || 0;
}

function chaveCache(appId, template, query) {
  const partes = Object.keys(query).sort().map((k) => `${k}=${query[k]}`);
  return `${appId}\n${template}\n${partes.join('&')}`;
}

function enviar(res, status, body, extraHeaders) {
  try {
    varrerProibidos(body);
  } catch {
    res.set('Cache-Control', 'no-store');
    return res.status(500).json({ ok: false, error: 'resposta_recusada' });
  }
  res.set('Cache-Control', 'no-store');
  if (extraHeaders) {
    for (const [k, v] of Object.entries(extraHeaders)) res.set(k, v);
  }
  return res.status(status).json(body);
}

async function registrarAcesso(pool, linha) {
  await pool.query(
    `INSERT INTO crm_api_access_log (app_id, rota_template, metodo, status, itens, ip_hmac)
     VALUES ($1, $2, $3, $4, $5, $6)
     /* leitura-log */`,
    [linha.app_id, linha.rota_template, linha.metodo, linha.status, linha.itens, linha.ip_hmac]
  );
}

async function tocarLeitura(pool, appId) {
  await pool.query(
    `UPDATE app_registry SET last_read_at = NOW() WHERE app_id = $1 AND active IS TRUE /* leitura-touch */`,
    [appId]
  );
}

async function buscarApp(pool, appId) {
  const found = await pool.query(
    `SELECT app_id, active, read_secret_hash, read_secret_algo, read_scopes, read_rate_per_min
       FROM app_registry
      WHERE app_id = $1
      /* leitura-app */`,
    [appId]
  );
  return found.rows[0] || null;
}

function responderErro(res, status, error, headers) {
  return enviar(res, status, { ok: false, error }, headers);
}

async function autorizarLeitura(req, res, pool, escopo, template) {
  const ip = String((req.headers['x-forwarded-for'] || req.socket?.remoteAddress || '')).split(',')[0].trim();
  const hmac = ipHmac(ip);
  const falha = async (status, error, headers) => {
    const estouro = !consumirTaxa(`falha:${hmac || 'sem-ip'}`, 20).ok;
    if (!estouro) {
      try {
        await registrarAcesso(pool, {
          app_id: String(req.headers['x-app-id'] || '').slice(0, 64) || 'desconhecido',
          rota_template: template,
          metodo: 'GET',
          status,
          itens: null,
          ip_hmac: hmac,
        });
      } catch (err) {
        console.error('[crm/leitura] log', template, err.message);
      }
    }
    if (estouro) {
      return { erro: true, feito: responderErro(res, 429, 'limite_excedido', { 'Retry-After': '60' }) };
    }
    return { erro: true, feito: responderErro(res, status, error, headers) };
  };

  if (!pedidoHttps(req)) return falha(400, 'https_obrigatorio');
  if (segredoNaQuery(req)) return falha(401, 'nao_autorizado');
  const appId = String(req.headers['x-app-id'] || '').trim();
  const segredo = String(req.headers['x-app-secret'] || '').trim();
  if (!APP_ID_RE.test(appId) || !SEGREDO_RE.test(segredo)) return falha(401, 'nao_autorizado');

  let app;
  try {
    app = await buscarApp(pool, appId);
  } catch (err) {
    console.error('[crm/leitura] app', template, err.message);
    return falha(401, 'nao_autorizado');
  }
  const algoOk = app && app.read_secret_algo === 'sha256' && app.active === true;
  const hashOk = buffersIguais(app && app.read_secret_hash, segredo);
  if (!algoOk || !hashOk) return falha(401, 'nao_autorizado');

  const escopos = Array.isArray(app.read_scopes) ? app.read_scopes : [];
  if (!escopos.includes(escopo)) {
    try {
      await registrarAcesso(pool, {
        app_id: appId, rota_template: template, metodo: 'GET', status: 403, itens: null, ip_hmac: hmac,
      });
    } catch (err) {
      console.error('[crm/leitura] log', template, err.message);
    }
    return { erro: true, feito: responderErro(res, 403, 'escopo_insuficiente') };
  }

  const limite = Number(app.read_rate_per_min) > 0 ? Number(app.read_rate_per_min) : 60;
  const taxa = consumirTaxa(`app:${appId}`, limite);
  if (!taxa.ok) {
    try {
      await registrarAcesso(pool, {
        app_id: appId, rota_template: template, metodo: 'GET', status: 429, itens: null, ip_hmac: hmac,
      });
    } catch (err) {
      console.error('[crm/leitura] log', template, err.message);
    }
    return { erro: true, feito: responderErro(res, 429, 'limite_excedido', { 'Retry-After': String(taxa.retry) }) };
  }
  return { erro: false, app, appId, hmac, limite };
}

function metaComum(periodos, filtros, ambiente, atualizado, extra) {
  return {
    periodo_publicacao: periodos.publicacao,
    periodo_eventos: {
      desde: iso(periodos.eventos.desde),
      ate: iso(periodos.eventos.ate),
      padrao_90_dias: Boolean(periodos.eventos.padrao),
    },
    periodo_anterior: periodos.anterior
      ? { desde: iso(periodos.anterior.desde), ate: iso(periodos.anterior.ate) }
      : null,
    fuso: FUSO,
    filtros,
    ambiente,
    atualizado_em: atualizado,
    coleta_desde: extra.coleta_desde || null,
    definicoes_versao: DEFINICOES,
    trafego_incluido: ['real', 'desconhecido'],
    excluidos: excluidosMeta(extra.robo_previa),
    total: extra.total ?? null,
    entregues: extra.entregues ?? null,
    cursor: extra.cursor === undefined ? null : extra.cursor,
  };
}

function montarEtapas(sistema, contagens, temLink) {
  const plano = etapasDo(sistema);
  const saida = {};
  if (!temLink) {
    for (const etapa of plano.coletadas) saida[etapa.chave] = null;
    for (const etapa of plano.ausentes) saida[etapa.chave] = null;
    return saida;
  }
  for (const etapa of plano.coletadas) {
    let n = 0;
    if (etapa.codigos.includes('*nao_pageview')) {
      for (const [codigo, valor] of contagens) {
        if (!String(codigo).startsWith('page')) n += Number(valor) || 0;
      }
    }
    for (const codigo of etapa.codigos) {
      if (codigo === '*nao_pageview') continue;
      n += Number(contagens.get(codigo) || 0);
    }
    saida[etapa.chave] = n;
  }
  for (const etapa of plano.ausentes) saida[etapa.chave] = null;
  return saida;
}

function montarConversoes(sistema, contagens, temLink) {
  const saida = {};
  for (const item of conversoesDo(sistema)) {
    if (!temLink || !item.codigos) {
      saida[item.chave] = null;
      continue;
    }
    let n = 0;
    for (const codigo of item.codigos) n += Number(contagens.get(codigo) || 0);
    saida[item.chave] = n;
  }
  return saida;
}

function fecharNovosRetornos(metricas, temLink) {
  if (!temLink) return { novos: null, retornos: null, motivo_novos_retornos: null };
  const visitantes = Number(metricas.visitantes || 0);
  const novos = Number(metricas.novos || 0);
  const retornos = Number(metricas.retornos || 0);
  if (novos + retornos === visitantes) {
    return { novos, retornos, motivo_novos_retornos: null };
  }
  return { novos: null, retornos: null, motivo_novos_retornos: 'visitante_sem_identidade' };
}

function pecaPublica(row, metricas) {
  const temLink = Boolean(row.link_slug);
  const contagens = metricas.contagens || new Map();
  const sistema = sistemaDe(row.sistema);
  const canalPublico = contaCanal(row.conta);
  const colaborador = contaCanal(row.parceiro);
  return {
    content_id: row.content_id,
    titulo: row.titulo || null,
    sistema: sistema || null,
    marca: MARCAS[sistema] || sistema || null,
    canal: row.canal || null,
    conta_canal: canalPublico,
    formato: row.formato || null,
    tema: row.tema || null,
    publico: row.publico || null,
    cta: row.cta || null,
    estado: row.estado || null,
    ambiente: row.ambiente || 'producao',
    plataforma_id: row.id_plataforma || null,
    permalink: row.permalink || null,
    publicado_em: iso(row.publicado_em),
    atualizado_em: iso(row.atualizado_em),
    organico_ou_pago: row.organico_ou_pago || null,
    gasto_midia_centavos: null,
    campanha_id: row.campaign_id || null,
    campanha_nome: row.campaign_nome || null,
    link_id: row.link_slug || null,
    utm_source: row.utm_source || null,
    utm_medium: row.utm_medium || null,
    utm_campaign: row.utm_campaign || null,
    utm_content: row.utm_content || null,
    utm_term: row.utm_term || null,
    destino_sistema: sistema || null,
    destino_tipo: row.destino_tipo || null,
    colaboracao: colaborador ? { contas: [colaborador], estado: 'informada' } : null,
    hipotese: row.hipotese || null,
    gancho: row.gancho || null,
    article_id: null,
    secao: null,
    idioma: null,
    promessa: null,
    receita_relacionada: null,
    produto_relacionado: null,
    cliques: temLink ? Number(metricas.cliques || 0) : null,
    cliques_por_via: temLink ? (metricas.cliques_por_via || { bio: 0, dm: 0, story: 0, post: 0 }) : null,
    sessoes: temLink ? Number(metricas.sessoes || 0) : null,
    visitantes_unicos: temLink ? Number(metricas.visitantes || 0) : null,
    ...fecharNovosRetornos(metricas, temLink),
    etapas: montarEtapas(sistema, contagens, temLink),
    conversoes: montarConversoes(sistema, contagens, temLink),
    conversao_principal: PRINCIPAL[planoDe(sistema)] || null,
    atribuicao: atribuicao(temLink),
    sinal_temporal: null,
    qualidade: {
      coleta: metricas.coleta ? 'disponivel' : 'sem_eventos_no_periodo',
      etapas_sem_cobertura: etapasDo(sistema).ausentes.map((e) => e.chave),
      excluidos: excluidosMeta(metricas.robo_previa),
    },
  };
}

const SQL_PECAS = `
  SELECT p.content_id, p.titulo, p.sistema, p.canal, p.formato, p.tema, p.publico, p.cta,
         p.estado, p.ambiente, p.publicado_em, p.atualizado_em, p.organico_ou_pago,
         p.id_plataforma, p.gancho, p.hipotese, p.conta, p.parceiro,
         CASE
           WHEN p.url_publica ~ '^https://(www\\.)?(instagram\\.com|facebook\\.com|youtube\\.com|tiktok\\.com|linkedin\\.com)/[^?#]*$'
           THEN p.url_publica
           ELSE NULL
         END AS permalink,
         CASE
           WHEN p.destino_url ILIKE '%/cadastro%' THEN 'cadastro'
           WHEN p.destino_url ILIKE '%/plano%' OR p.destino_url ILIKE '%/pagamento%' THEN 'comercial'
           WHEN p.destino_url ILIKE '%/pedido%' THEN 'pedido'
           WHEN p.destino_url IS NULL OR btrim(p.destino_url) = '' THEN NULL
           ELSE 'outro'
         END AS destino_tipo,
         l.slug AS link_slug,
         l.utm_source, l.utm_medium, l.utm_campaign, l.utm_content, l.utm_term,
         c.campaign_id, c.nome AS campaign_nome, c.gasto_centavos
    FROM crm_content_pieces p
    LEFT JOIN LATERAL (
      SELECT slug, utm_source, utm_medium, utm_campaign, utm_content, utm_term, campaign_id
        FROM crm_tracking_links
       WHERE content_id = p.content_id AND ativo IS TRUE
       ORDER BY criado_em ASC
       LIMIT 1
    ) l ON TRUE
    LEFT JOIN crm_campaigns c ON c.campaign_id = l.campaign_id
   WHERE p.ambiente = $1
     AND ($2::text IS NULL OR p.sistema = $2)
     AND ($3::text IS NULL OR p.canal = $3)
     AND ($4::text IS NULL OR p.formato = $4)
     AND ($5::text IS NULL OR p.estado = $5)
     AND ($6::text IS NULL OR l.campaign_id = $6 OR c.campaign_id = $6)
     AND ($7::timestamptz IS NULL OR p.publicado_em >= $7)
     AND ($8::timestamptz IS NULL OR p.publicado_em < $8)
     AND ($9::text IS NULL OR lower(regexp_replace(COALESCE(p.conta, ''), '^@', '')) = lower(regexp_replace($9, '^@', '')))
     AND ($13::text IS NULL OR p.content_id = $13)
     AND (
       $11::text IS NULL
       OR (
         $10::timestamptz IS NOT NULL AND (
           p.publicado_em < $10::timestamptz
           OR (p.publicado_em = $10::timestamptz AND p.content_id > $11)
           OR p.publicado_em IS NULL
         )
       )
       OR ($10::timestamptz IS NULL AND p.publicado_em IS NULL AND p.content_id > $11)
     )
   ORDER BY p.publicado_em DESC NULLS LAST, p.content_id ASC
   LIMIT $12
   /* leitura-pecas */`;

const SQL_PECAS_TOTAL = `
  SELECT COUNT(*)::int AS total
    FROM crm_content_pieces p
    LEFT JOIN LATERAL (
      SELECT campaign_id
        FROM crm_tracking_links
       WHERE content_id = p.content_id AND ativo IS TRUE
       ORDER BY criado_em ASC
       LIMIT 1
    ) l ON TRUE
    LEFT JOIN crm_campaigns c ON c.campaign_id = l.campaign_id
   WHERE p.ambiente = $1
     AND ($2::text IS NULL OR p.sistema = $2)
     AND ($3::text IS NULL OR p.canal = $3)
     AND ($4::text IS NULL OR p.formato = $4)
     AND ($5::text IS NULL OR p.estado = $5)
     AND ($6::text IS NULL OR l.campaign_id = $6 OR c.campaign_id = $6)
     AND ($7::timestamptz IS NULL OR p.publicado_em >= $7)
     AND ($8::timestamptz IS NULL OR p.publicado_em < $8)
     AND ($9::text IS NULL OR lower(regexp_replace(COALESCE(p.conta, ''), '^@', '')) = lower(regexp_replace($9, '^@', '')))
   /* leitura-pecas-total */`;

function sqlCodigoPagina() {
  return `
    CASE
      WHEN e.tipo_evento <> 'pageview' THEN e.tipo_evento
      WHEN s.sistema_origem = 'lojadepaes' AND split_part(regexp_replace(COALESCE(e.url_pagina, ''), '^https?://[^/]+', ''), '?', 1) ~ '/p$' THEN 'page:produto'
      WHEN s.sistema_origem = 'lojadepaes' AND (
        split_part(regexp_replace(COALESCE(e.url_pagina, ''), '^https?://[^/]+', ''), '?', 1) LIKE '/pedido%'
        OR split_part(regexp_replace(COALESCE(e.url_pagina, ''), '^https?://[^/]+', ''), '?', 1) LIKE '/carrinho%'
      ) THEN 'page:carrinho'
      WHEN s.sistema_origem = 'lojadepaes' THEN 'page:vitrine'
      WHEN s.sistema_origem = 'inove4us' AND split_part(regexp_replace(COALESCE(e.url_pagina, ''), '^https?://[^/]+', ''), '?', 1) ~ '^/treinamento(/|$)' THEN 'page:treinamento'
      WHEN s.sistema_origem IN ('inove4us', 'inove4us-school') AND (
        split_part(regexp_replace(COALESCE(e.url_pagina, ''), '^https?://[^/]+', ''), '?', 1) IN ('/', '')
        OR split_part(regexp_replace(COALESCE(e.url_pagina, ''), '^https?://[^/]+', ''), '?', 1) LIKE '/acesso%'
        OR split_part(regexp_replace(COALESCE(e.url_pagina, ''), '^https?://[^/]+', ''), '?', 1) LIKE '/mesa-do-inovador%'
      ) THEN 'page:acesso'
      ELSE 'page:visita'
    END`;
}

async function metricasDasPecas(pool, ids, desde, ate) {
  const vazio = new Map();
  if (!ids.length) return vazio;
  const [sessoes, cliques, vias, etapas] = await Promise.all([
    pool.query(
      `SELECT s.content_id,
              COUNT(*)::int AS sessoes,
              COUNT(DISTINCT COALESCE(s.visitante_id::text, NULLIF(btrim(s.usuario_origem_ref), ''), s.id_sessao::text))::int AS visitantes,
              COUNT(*) FILTER (
                WHERE COALESCE(s.visitante_id::text, NULLIF(btrim(s.usuario_origem_ref), '')) IS NOT NULL
                  AND NOT EXISTS (
                    SELECT 1 FROM crm_sessoes prev
                     WHERE COALESCE(prev.visitante_id::text, NULLIF(btrim(prev.usuario_origem_ref), '')) = COALESCE(s.visitante_id::text, NULLIF(btrim(s.usuario_origem_ref), ''))
                       AND prev.sistema_origem = s.sistema_origem
                       AND COALESCE(prev.sessao_iniciada_em, prev.criado_em) < $2
                  )
              )::int AS novos,
              COUNT(*) FILTER (
                WHERE COALESCE(s.visitante_id::text, NULLIF(btrim(s.usuario_origem_ref), '')) IS NOT NULL
                  AND EXISTS (
                    SELECT 1 FROM crm_sessoes prev
                     WHERE COALESCE(prev.visitante_id::text, NULLIF(btrim(prev.usuario_origem_ref), '')) = COALESCE(s.visitante_id::text, NULLIF(btrim(s.usuario_origem_ref), ''))
                       AND prev.sistema_origem = s.sistema_origem
                       AND COALESCE(prev.sessao_iniciada_em, prev.criado_em) < $2
                  )
              )::int AS retornos
         FROM crm_sessoes s
        WHERE s.content_id = ANY($1::text[])
          AND COALESCE(s.sessao_iniciada_em, s.criado_em) >= $2
          AND COALESCE(s.sessao_iniciada_em, s.criado_em) < $3
          AND ${FILTRO_PRODUCAO}
        GROUP BY s.content_id
        /* leitura-sessoes */`,
      [ids, desde.toISOString(), ate.toISOString()]
    ),
    pool.query(
      `SELECT e.dados->>'content_id' AS content_id, COUNT(*)::int AS cliques
         FROM crm_eventos e
        WHERE e.tipo_evento = 'link_clicado'
          AND e.dados->>'content_id' = ANY($1::text[])
          AND e.criado_em >= $2
          AND e.criado_em < $3
          AND COALESCE(e.dados->>'robo', '') <> 'true'
        GROUP BY 1
        /* leitura-cliques */`,
      [ids, desde.toISOString(), ate.toISOString()]
    ),
    pool.query(
      `SELECT e.dados->>'content_id' AS content_id, e.dados->>'via' AS via, COUNT(*)::int AS n
         FROM crm_eventos e
        WHERE e.tipo_evento = 'link_clicado'
          AND e.dados->>'content_id' = ANY($1::text[])
          AND e.criado_em >= $2
          AND e.criado_em < $3
          AND COALESCE(e.dados->>'robo', '') <> 'true'
          AND e.dados->>'via' IN ('bio', 'dm', 'story', 'post')
        GROUP BY 1, 2
        /* leitura-cliques-via */`,
      [ids, desde.toISOString(), ate.toISOString()]
    ),
    pool.query(
      `SELECT s.content_id, ${sqlCodigoPagina()} AS codigo, COUNT(DISTINCT s.id_sessao)::int AS n
         FROM crm_eventos e
         JOIN crm_sessoes s ON s.id_sessao = e.id_sessao
        WHERE s.content_id = ANY($1::text[])
          AND e.criado_em >= $2
          AND e.criado_em < $3
          AND e.tipo_evento <> 'conta_snapshot'
          AND ${FILTRO_PRODUCAO}
        GROUP BY s.content_id, 2
        /* leitura-etapas */`,
      [ids, desde.toISOString(), ate.toISOString()]
    ),
  ]);
  for (const id of ids) {
    vazio.set(id, { sessoes: 0, visitantes: 0, novos: 0, retornos: 0, cliques: 0, cliques_por_via: { bio: 0, dm: 0, story: 0, post: 0 }, contagens: new Map(), coleta: false });
  }
  for (const row of sessoes.rows) {
    const item = vazio.get(row.content_id);
    if (!item) continue;
    item.sessoes = Number(row.sessoes) || 0;
    item.visitantes = Number(row.visitantes) || 0;
    item.novos = Number(row.novos) || 0;
    item.retornos = Number(row.retornos) || 0;
    item.coleta = true;
  }
  for (const row of cliques.rows) {
    const item = vazio.get(row.content_id);
    if (!item) continue;
    item.cliques = Number(row.cliques) || 0;
    item.coleta = true;
  }
  for (const row of vias.rows) {
    const item = vazio.get(row.content_id);
    if (!item || !item.cliques_por_via || !row.via) continue;
    item.cliques_por_via[row.via] = Number(row.n) || 0;
    item.coleta = true;
  }
  for (const row of etapas.rows) {
    const item = vazio.get(row.content_id);
    if (!item) continue;
    item.contagens.set(row.codigo, Number(row.n) || 0);
    item.coleta = true;
  }
  return vazio;
}

async function coletaDesde(pool) {
  const found = await pool.query(
    `SELECT MIN(criado_em) AS desde FROM crm_eventos WHERE tipo_evento <> 'conta_snapshot' /* leitura-coleta */`
  );
  return iso(found.rows[0] && found.rows[0].desde);
}

function dicionario() {
  const sistemas = Object.keys(FUNIS).map((chave) => ({
    codigo: chave,
    nome: MARCAS[chave] || chave,
    definicao: `Funil ${FUNIS[chave].modelo || chave}.`,
    sistema: chave,
    coletado_desde: null,
    versao: DEFINICOES,
  }));
  const etapas = [];
  for (const [sistema, plano] of Object.entries(ETAPAS)) {
    for (const etapa of plano.coletadas) {
      etapas.push({
        codigo: etapa.chave, nome: etapa.chave, definicao: `Coletada por ${etapa.codigos.join(', ')}.`,
        sistema, coletado_desde: null, versao: DEFINICOES, coleta: 'coletada',
      });
    }
    for (const etapa of plano.ausentes) {
      etapas.push({
        codigo: etapa.chave, nome: etapa.chave, definicao: 'Não coletado.',
        sistema, coletado_desde: null, versao: DEFINICOES, coleta: etapa.motivo,
      });
    }
  }
  return {
    ok: true,
    versao: DEFINICOES,
    fuso: FUSO,
    sistemas,
    canais: CANAIS.map((codigo) => ({ codigo, nome: codigo, definicao: 'Canal declarado na peça.', versao: DEFINICOES })),
    estados: ESTADOS.map((codigo) => ({ codigo, nome: codigo, definicao: 'Estado da peça no filtro do Sponge.', versao: DEFINICOES })),
    etapas,
    conversoes: Object.entries(CONVERSOES).flatMap(([sistema, lista]) => lista.map((item) => ({
      codigo: item.chave,
      nome: item.chave,
      definicao: item.codigos ? `Contagem de ${item.codigos.join(', ')}.` : item.motivo,
      sistema,
      coleta: item.codigos ? 'coletada' : item.motivo,
      versao: DEFINICOES,
    }))),
    qualidade_trafego: [
      { codigo: 'real', nome: 'Real', definicao: 'Entra na métrica de produção.' },
      { codigo: 'desconhecido', nome: 'Desconhecido', definicao: 'Entra na métrica de produção; a origem não foi declarada.' },
      ...QUALIDADES_FORA.map((codigo) => ({
        codigo,
        nome: codigo,
        definicao: codigo === 'muse' ? 'Não há marcador de visita do Muse. Não é filtrado por qualidade inexistente.' : 'Fica fora da métrica de produção.',
      })),
    ],
    atribuicao: [
      { codigo: 'forte', definicao: 'Sessão com content_id do link rastreado. Modelo primeiro toque.' },
      { codigo: 'fraca', definicao: 'Não usada como conversão. Coincidência temporal não é somada.' },
      { codigo: 'sem_rastreio', definicao: 'Peça sem link. Conversão fica null, não zero.' },
    ],
    leitura_engajada: { codigo: 'leitura_engajada', definicao: 'Não coletado.', coleta: 'nao_coletado' },
    ativacao: { codigo: 'ativacao', definicao: 'Não coletado.', coleta: 'nao_coletado' },
    receita: {
      codigo: 'receita_liquida_centavos',
      definicao: 'Soma de assinaturas authorized/active/approved do Action-Pay no Hub, em centavos, só para inove4us, inove4us-school e recipes. Menos de 5 conversões pagas suprime o valor. Loja de Pães: fora_do_hub. Reembolso em centavos não está no pedido.',
      moeda: 'BRL',
    },
    campos_sem_fonte: [
      'article_id', 'secao', 'idioma', 'promessa', 'receita_relacionada', 'produto_relacionado', 'marca_coluna',
    ],
  };
}

async function receber(req, res, pool, opts, escopo, template, produzir) {
  const auth = await autorizarLeitura(req, res, pool, escopo, template);
  if (!auth || auth.erro) return auth && auth.feito;
  const atualizadoCache = new Date();
  const cacheChave = chaveCache(auth.appId, template, req.query || {});
  const guardado = cache.get(cacheChave);
  if (guardado && agoraMs() - guardado.em < (opts.cacheMs || CACHE_MS)) {
    try {
      await registrarAcesso(pool, {
        app_id: auth.appId, rota_template: template, metodo: 'GET', status: 200, itens: guardado.itens, ip_hmac: auth.hmac,
      });
      await tocarLeitura(pool, auth.appId);
    } catch (err) {
      console.error('[crm/leitura] log', template, err.message);
    }
    return enviar(res, 200, guardado.body);
  }
  try {
    const produzido = await produzir(req);
    if (produzido.status !== 200) {
      await registrarAcesso(pool, {
        app_id: auth.appId, rota_template: template, metodo: 'GET', status: produzido.status, itens: null, ip_hmac: auth.hmac,
      });
      return enviar(res, produzido.status, produzido.body);
    }
    cache.set(cacheChave, { em: atualizadoCache.getTime(), body: produzido.body, itens: produzido.itens });
    await registrarAcesso(pool, {
      app_id: auth.appId, rota_template: template, metodo: 'GET', status: 200, itens: produzido.itens, ip_hmac: auth.hmac,
    });
    await tocarLeitura(pool, auth.appId);
    return enviar(res, 200, produzido.body);
  } catch (err) {
    console.error('[crm/leitura]', template, err.message);
    try {
      await registrarAcesso(pool, {
        app_id: auth.appId, rota_template: template, metodo: 'GET', status: 500, itens: null, ip_hmac: auth.hmac,
      });
    } catch (logErr) {
      console.error('[crm/leitura] log', template, logErr.message);
    }
    return responderErro(res, 500, 'falha_leitura');
  }
}

function validarComuns(query, permitidos, granularidade) {
  const extra = filtroDesconhecido(query, permitidos);
  if (extra) return { error: 'filtro_desconhecido' };
  const ambiente = query.ambiente || 'producao';
  const foraAmbiente = valorFora('ambiente', ambiente, AMBIENTES);
  const foraCanal = valorFora('canal', query.canal, CANAIS);
  const foraEstado = valorFora('estado', query.estado, ESTADOS);
  const foraFormato = valorFora('formato', query.formato, FORMATOS);
  if (foraAmbiente || foraCanal || foraEstado || foraFormato) return { error: 'valor_fora_do_dicionario' };
  if (query.marca && !Object.values(MARCAS).includes(query.marca) && !MARCAS[query.marca]) {
    return { error: 'valor_fora_do_dicionario' };
  }
  const periodos = resolverPeriodos(query, granularidade);
  if (periodos.error) return { error: periodos.error };
  const limit = lerLimit(query);
  if (limit.error) return { error: limit.error };
  let cursor = null;
  if (query.cursor) {
    cursor = decodificarCursor(query.cursor);
    if (!cursor || cursor.erro) return { error: 'cursor_invalido' };
  }
  let sistema = query.sistema || null;
  if (query.marca) {
    const peloNome = Object.keys(MARCAS).find((k) => MARCAS[k] === query.marca) || (MARCAS[query.marca] ? query.marca : null);
    if (sistema && peloNome && sistema !== peloNome) return { error: 'filtro_contraditorio' };
    sistema = sistema || peloNome;
  }
  return { ambiente, periodos, limit: limit.value, cursor, sistema };
}

const PERMITIDOS_PECAS = new Set([
  'sistema', 'marca', 'canal', 'conta_canal', 'campanha_id', 'formato', 'estado', 'ambiente',
  'limit', 'cursor', 'publicado_desde', 'publicado_ate', 'eventos_desde', 'eventos_ate',
]);

function registerCrmLeituraRoutes(app, pool, opts = {}) {
  const base = '/api/crm/leitura/v1';

  app.get(`${base}/status`, (req, res) => receber(req, res, pool, opts, 'crm:qualidade:read', `${base}/status`, async () => {
    const coleta = await pool.query(
      `SELECT s.sistema_origem AS sistema, MIN(e.criado_em) AS desde, MAX(e.criado_em) AS ultima_em, COUNT(*)::int AS eventos
         FROM crm_eventos e
         JOIN crm_sessoes s ON s.id_sessao = e.id_sessao
        WHERE e.tipo_evento <> 'conta_snapshot'
        GROUP BY s.sistema_origem
        /* leitura-status */`
    );
    const agora = new Date().toISOString();
    const robos = await contarRobosPrevia(pool, null, null);
    const body = {
      ok: true,
      api: 'crm-leitura',
      versao: VERSAO,
      ambiente: 'producao',
      fuso: FUSO,
      atualizado_em: agora,
      cobertura: coleta.rows.map((row) => ({
        sistema: row.sistema,
        desde: iso(row.desde),
        ultima_em: iso(row.ultima_em),
        eventos: Number(row.eventos) || 0,
      })),
      excluidos: excluidosMeta(robos),
      meta: metaComum(resolverPeriodos({}), {}, 'producao', agora, {
        entregues: coleta.rows.length,
        total: coleta.rows.length,
        robo_previa: robos,
      }),
    };
    return { status: 200, body, itens: body.cobertura.length };
  }));

  app.get(`${base}/dicionario`, (req, res) => receber(req, res, pool, opts, 'crm:qualidade:read', `${base}/dicionario`, async () => {
    const body = dicionario();
    body.meta = metaComum(resolverPeriodos({}), {}, 'producao', new Date().toISOString(), {
      entregues: body.etapas.length,
      total: body.etapas.length,
      robo_previa: await contarRobosPrevia(pool, null, null),
    });
    return { status: 200, body, itens: body.etapas.length };
  }));

  app.get(`${base}/pecas`, (req, res) => receber(req, res, pool, opts, 'crm:pecas:read', `${base}/pecas`, async (pedido) => {
    const parsed = validarComuns(pedido.query, PERMITIDOS_PECAS);
    if (parsed.error) return { status: 400, body: { ok: false, error: parsed.error } };
    const cursorPub = parsed.cursor && parsed.cursor.publicado_em ? parsed.cursor.publicado_em : null;
    const cursorId = parsed.cursor ? parsed.cursor.content_id : null;
    const found = await pool.query(SQL_PECAS, [
      parsed.ambiente,
      parsed.sistema,
      pedido.query.canal || null,
      pedido.query.formato || null,
      pedido.query.estado || null,
      pedido.query.campanha_id || null,
      parsed.periodos.publicacao.desde,
      parsed.periodos.publicacao.ate,
      pedido.query.conta_canal || null,
      cursorPub,
      cursorId,
      parsed.limit + 1,
      null,
    ]);
    const extra = found.rows.length > parsed.limit;
    const pagina = found.rows.slice(0, parsed.limit);
    const contagem = await pool.query(SQL_PECAS_TOTAL, [
      parsed.ambiente,
      parsed.sistema,
      pedido.query.canal || null,
      pedido.query.formato || null,
      pedido.query.estado || null,
      pedido.query.campanha_id || null,
      parsed.periodos.publicacao.desde,
      parsed.periodos.publicacao.ate,
      pedido.query.conta_canal || null,
    ]);
    const total = contagem.rows[0] ? Number(contagem.rows[0].total) : null;
    const metricas = await metricasDasPecas(pool, pagina.map((row) => row.content_id), parsed.periodos.eventos.desde, parsed.periodos.eventos.ate);
    const desdeColeta = await coletaDesde(pool);
    const pecas = pagina.map((row) => pecaPublica(row, metricas.get(row.content_id) || {}));
    const body = {
      ok: true,
      pecas,
      meta: metaComum(parsed.periodos, {
        sistema: parsed.sistema, canal: pedido.query.canal || null, ambiente: parsed.ambiente,
      }, parsed.ambiente, new Date().toISOString(), {
        coleta_desde: desdeColeta,
        total: Number.isFinite(total) ? total : null,
        entregues: pecas.length,
        cursor: extra && pecas.length ? codificarCursor(pagina[pagina.length - 1]) : null,
        robo_previa: await contarRobosPrevia(pool, parsed.periodos.eventos.desde, parsed.periodos.eventos.ate),
      }),
    };
    return { status: 200, body, itens: pecas.length };
  }));

  app.get(`${base}/pecas/:content_id/funil`, (req, res) => receber(req, res, pool, opts, 'crm:pecas:read', `${base}/pecas/:content_id/funil`, async (pedido) => {
    if (!CONTENT_RE.test(pedido.params.content_id)) return { status: 400, body: { ok: false, error: 'content_id_invalido' } };
    const parsed = validarComuns(pedido.query, PERMITIDOS_PECAS);
    if (parsed.error) return { status: 400, body: { ok: false, error: parsed.error } };
    const found = await pool.query(SQL_PECAS, [
      parsed.ambiente, null, null, null, null, null, null, null, null, null, null, 2, pedido.params.content_id,
    ]);
    const row = found.rows[0];
    if (!row) return { status: 404, body: { ok: false, error: 'nao_encontrado' } };
    const metricasMap = await metricasDasPecas(pool, [row.content_id], parsed.periodos.eventos.desde, parsed.periodos.eventos.ate);
    const ficha = pecaPublica(row, metricasMap.get(row.content_id) || {});
    const janelas = row.publicado_em ? await janelasDaPeca(pool, row, parsed.periodos) : null;
    const body = {
      ok: true,
      peca: {
        content_id: ficha.content_id,
        titulo: ficha.titulo,
        sistema: ficha.sistema,
        marca: ficha.marca,
        atribuicao: ficha.atribuicao,
      },
      cliques: ficha.cliques,
      sessoes: ficha.sessoes,
      visitantes_unicos: ficha.visitantes_unicos,
      novos: ficha.novos,
      retornos: ficha.retornos,
      motivo_novos_retornos: ficha.motivo_novos_retornos,
      etapas: ficha.etapas,
      conversoes: ficha.conversoes,
      conversao_principal: ficha.conversao_principal,
      tempo_mediano_entre_etapas_s: null,
      janelas,
      cobertura: ficha.qualidade,
      desconhecidos: etapasDo(row.sistema).ausentes.map((e) => e.chave),
      meta: metaComum(parsed.periodos, { content_id: row.content_id, ambiente: parsed.ambiente }, parsed.ambiente, new Date().toISOString(), {
        entregues: 1, total: 1, cursor: null,
        robo_previa: await contarRobosPrevia(pool, parsed.periodos.eventos.desde, parsed.periodos.eventos.ate),
      }),
    };
    return { status: 200, body, itens: 1 };
  }));

  app.get(`${base}/pecas/:content_id/serie`, (req, res) => receber(req, res, pool, opts, 'crm:pecas:read', `${base}/pecas/:content_id/serie`, async (pedido) => {
    if (!CONTENT_RE.test(pedido.params.content_id)) return { status: 400, body: { ok: false, error: 'content_id_invalido' } };
    const granularidade = pedido.query.granularidade || 'dia';
    if (!['hora', 'dia'].includes(granularidade)) return { status: 400, body: { ok: false, error: 'valor_fora_do_dicionario' } };
    const parsed = validarComuns(pedido.query, new Set([...PERMITIDOS_PECAS, 'granularidade']), granularidade);
    if (parsed.error) return { status: 400, body: { ok: false, error: parsed.error } };
    const peca = await pool.query(SQL_PECAS, [
      parsed.ambiente, null, null, null, null, null, null, null, null, null, null, 2, pedido.params.content_id,
    ]);
    if (!peca.rows[0]) return { status: 404, body: { ok: false, error: 'nao_encontrado' } };
    const baldes = await pool.query(
      `SELECT date_trunc($4, COALESCE(s.sessao_iniciada_em, s.criado_em) AT TIME ZONE 'America/Fortaleza') AS inicio,
              COUNT(*)::int AS sessoes
         FROM crm_sessoes s
        WHERE s.content_id = $1
          AND COALESCE(s.sessao_iniciada_em, s.criado_em) >= $2
          AND COALESCE(s.sessao_iniciada_em, s.criado_em) < $3
          AND ${FILTRO_PRODUCAO}
        GROUP BY 1
        ORDER BY 1
        /* leitura-serie */`,
      [pedido.params.content_id, parsed.periodos.eventos.desde.toISOString(), parsed.periodos.eventos.ate.toISOString(), granularidade]
    );
    const desdeColeta = await coletaDesde(pool);
    const series = preencherBaldes(parsed.periodos.eventos, granularidade, baldes.rows, desdeColeta);
    const body = {
      ok: true,
      content_id: pedido.params.content_id,
      granularidade,
      baldes: series,
      meta: metaComum(parsed.periodos, { granularidade, ambiente: parsed.ambiente }, parsed.ambiente, new Date().toISOString(), {
        coleta_desde: desdeColeta, entregues: series.length, total: series.length, cursor: null,
        robo_previa: await contarRobosPrevia(pool, parsed.periodos.eventos.desde, parsed.periodos.eventos.ate),
      }),
    };
    return { status: 200, body, itens: series.length };
  }));

  app.get(`${base}/campanhas`, (req, res) => receber(req, res, pool, opts, 'crm:campanhas:read', `${base}/campanhas`, async (pedido) => {
    const parsed = validarComuns(pedido.query, PERMITIDOS_PECAS);
    if (parsed.error) return { status: 400, body: { ok: false, error: parsed.error } };
    const found = await pool.query(
      `SELECT c.campaign_id, c.nome, c.canal, c.inicio_em, c.fim_em, c.gasto_centavos, c.estado,
              COUNT(DISTINCT p.content_id)::int AS pecas,
              COUNT(DISTINCT l.slug)::int AS links
         FROM crm_campaigns c
         LEFT JOIN crm_tracking_links l ON l.campaign_id = c.campaign_id
         LEFT JOIN crm_content_pieces p ON p.content_id = l.content_id AND p.ambiente = $1
        WHERE ($2::text IS NULL OR p.sistema = $2)
        GROUP BY c.campaign_id, c.nome, c.canal, c.inicio_em, c.fim_em, c.gasto_centavos, c.estado
        ORDER BY c.inicio_em DESC NULLS LAST, c.campaign_id ASC
        LIMIT 200
        /* leitura-campanhas */`,
      [parsed.ambiente, parsed.sistema]
    );
    const receita = await receitaPorSistema(pool, parsed.periodos.eventos);
    const body = {
      ok: true,
      campanhas: found.rows.map((row) => ({
        campaign_id: row.campaign_id,
        nome: row.nome,
        canal: row.canal || null,
        inicio_em: iso(row.inicio_em),
        fim_em: iso(row.fim_em),
        pecas: Number(row.pecas) || 0,
        links: Number(row.links) || 0,
        gasto_midia_centavos: row.gasto_centavos == null ? null : Number(row.gasto_centavos),
        estado: row.estado || null,
        atribuicao: { nivel: Number(row.links) > 0 ? 'forte' : 'sem_rastreio', metodo: Number(row.links) > 0 ? 'link' : 'nenhum', modelo: 'primeiro_toque', janela_horas: null, cobertura: 'campanha' },
        cliques: null,
        sessoes: null,
        visitantes_unicos: null,
        etapas: null,
        conversoes: null,
        receita: { receita_liquida_centavos: null, moeda: 'BRL', conversoes_pagas: null, reembolsos_centavos: null, receita_suprimida: false, motivo: 'receita_agregada_por_sistema' },
      })),
      receita_por_sistema: receita,
      meta: metaComum(parsed.periodos, { sistema: parsed.sistema, ambiente: parsed.ambiente }, parsed.ambiente, new Date().toISOString(), {
        entregues: found.rows.length,
        total: found.rows.length < 200 ? found.rows.length : null,
        cursor: null,
        robo_previa: await contarRobosPrevia(pool, parsed.periodos.eventos.desde, parsed.periodos.eventos.ate),
      }),
    };
    return { status: 200, body, itens: found.rows.length };
  }));

  app.get(`${base}/canais`, (req, res) => receber(req, res, pool, opts, 'crm:canais:read', `${base}/canais`, async (pedido) => {
    const parsed = validarComuns(pedido.query, PERMITIDOS_PECAS);
    if (parsed.error) return { status: 400, body: { ok: false, error: parsed.error } };
    const atual = await agregarCanais(pool, parsed.periodos.eventos, parsed.sistema);
    const anterior = await agregarCanais(pool, parsed.periodos.anterior, parsed.sistema);
    const robosCanais = await contarRobosPrevia(pool, parsed.periodos.eventos.desde, parsed.periodos.eventos.ate);
    const chaves = new Set([...atual.keys(), ...anterior.keys()]);
    const receita = await receitaPorSistema(pool, parsed.periodos.eventos);
    const canais = [...chaves].sort().map((chave) => {
      const a = atual.get(chave) || zeroCanal();
      const b = anterior.get(chave) || zeroCanal();
      return {
        canal: chave,
        sessoes: a.sessoes,
        visitantes_unicos: a.visitantes,
        novos: null,
        retornos: null,
        cliques: null,
        anterior: { sessoes: b.sessoes, visitantes_unicos: b.visitantes },
        variacao_absoluta: a.sessoes - b.sessoes,
        variacao_percentual: b.sessoes === 0 ? null : Math.round(((a.sessoes - b.sessoes) / b.sessoes) * 1000) / 10,
        receita: { receita_liquida_centavos: null, moeda: 'BRL', conversoes_pagas: null, reembolsos_centavos: null, receita_suprimida: false, motivo: 'receita_agregada_por_sistema' },
        qualidade: { excluidos: excluidosMeta(robosCanais), etapas_sem_cobertura: [] },
      };
    });
    const body = {
      ok: true,
      canais,
      receita_por_sistema: receita,
      meta: metaComum(parsed.periodos, { sistema: parsed.sistema, ambiente: parsed.ambiente }, parsed.ambiente, new Date().toISOString(), {
        entregues: canais.length, total: canais.length, cursor: null,
        robo_previa: robosCanais,
      }),
    };
    return { status: 200, body, itens: canais.length };
  }));

  app.get(`${base}/qualidade`, (req, res) => receber(req, res, pool, opts, 'crm:qualidade:read', `${base}/qualidade`, async (pedido) => {
    const parsed = validarComuns(pedido.query, PERMITIDOS_PECAS);
    if (parsed.error) return { status: 400, body: { ok: false, error: parsed.error } };
    const [qualidades, naoMapeados, coleta] = await Promise.all([
      pool.query(
        `SELECT s.sistema_origem AS sistema,
                COALESCE(NULLIF(btrim(s.traffic_quality), ''), 'desconhecido') AS qualidade,
                COUNT(*)::int AS sessoes
           FROM crm_sessoes s
          WHERE COALESCE(s.sessao_iniciada_em, s.criado_em) >= $1
            AND COALESCE(s.sessao_iniciada_em, s.criado_em) < $2
          GROUP BY 1, 2
          /* leitura-qualidade */`,
        [parsed.periodos.eventos.desde.toISOString(), parsed.periodos.eventos.ate.toISOString()]
      ),
      pool.query(
        `SELECT sistema_origem AS sistema, tipo_evento, qtd
           FROM crm_eventos_nao_mapeados
          WHERE resolvido = FALSE
          /* leitura-nao-mapeados */`
      ),
      pool.query(
        `SELECT s.sistema_origem AS sistema, MIN(e.criado_em) AS desde, MAX(e.criado_em) AS ultima_em
           FROM crm_eventos e
           JOIN crm_sessoes s ON s.id_sessao = e.id_sessao
          WHERE e.tipo_evento <> 'conta_snapshot'
          GROUP BY s.sistema_origem
          /* leitura-coleta-sistema */`
      ),
    ]);
    const porSistema = new Map();
    for (const row of coleta.rows) {
      porSistema.set(row.sistema, {
        sistema: row.sistema,
        coleta_desde: iso(row.desde),
        ultima_em: iso(row.ultima_em),
        reais: 0,
        excluidos: {},
      });
    }
    for (const row of qualidades.rows) {
      const item = porSistema.get(row.sistema) || { sistema: row.sistema, coleta_desde: null, ultima_em: null, reais: 0, excluidos: {} };
      if (QUALIDADES_FORA.includes(row.qualidade)) item.excluidos[row.qualidade] = Number(row.sessoes) || 0;
      else item.reais += Number(row.sessoes) || 0;
      porSistema.set(row.sistema, item);
    }
    const body = {
      ok: true,
      sistemas: [...porSistema.values()],
      conversoes_nao_mapeadas: naoMapeados.rows.map((row) => ({
        sistema: row.sistema,
        tipo_evento: row.tipo_evento,
        qtd: Number(row.qtd) || 0,
      })),
      reconciliacao: { estado: 'nao_executada', divergencias: null, motivo: 'sem_conciliacao_automatica' },
      definicoes_versao: DEFINICOES,
      lacunas: Object.entries(ETAPAS).flatMap(([sistema, plano]) => plano.ausentes.map((etapa) => ({
        sistema, etapa: etapa.chave, motivo: etapa.motivo,
      }))),
      meta: metaComum(parsed.periodos, { ambiente: parsed.ambiente }, parsed.ambiente, new Date().toISOString(), {
        entregues: porSistema.size, total: porSistema.size, cursor: null,
        robo_previa: await contarRobosPrevia(pool, parsed.periodos.eventos.desde, parsed.periodos.eventos.ate),
      }),
    };
    return { status: 200, body, itens: porSistema.size };
  }));
}

async function janelasDaPeca(pool, row, periodos) {
  const publicado = new Date(row.publicado_em);
  const cortes = [
    ['de_0_a_2h', 0, 2],
    ['de_2_a_6h', 2, 6],
    ['de_6_a_24h', 6, 24],
    ['de_24_a_72h', 24, 72],
    ['de_7d', 72, 24 * 7],
    ['de_30d', 24 * 7, 24 * 30],
  ];
  const found = await pool.query(
    `SELECT ${cortes.map(([nome, a, b], i) => `
      COUNT(*) FILTER (
        WHERE COALESCE(s.sessao_iniciada_em, s.criado_em) >= $2::timestamptz + (${a} || ' hours')::interval
          AND COALESCE(s.sessao_iniciada_em, s.criado_em) < $2::timestamptz + (${b} || ' hours')::interval
      )::int AS ${nome}`).join(',')}
       FROM crm_sessoes s
      WHERE s.content_id = $1
        AND ${FILTRO_PRODUCAO}
      /* leitura-janelas */`,
    [row.content_id, publicado.toISOString()]
  );
  const linha = found.rows[0] || {};
  const saida = {};
  for (const [nome] of cortes) {
    saida[nome] = {
      sessoes: Number(linha[nome] || 0),
      cliques: null,
      conversoes: null,
      motivo_conversoes: 'contagem_da_janela_ainda_e_so_sessao',
    };
  }
  return saida;
}

function zeroCanal() {
  return { sessoes: 0, visitantes: 0, novos: 0, retornos: 0 };
}

async function agregarCanais(pool, intervalo, sistema) {
  const found = await pool.query(
    `SELECT COALESCE(NULLIF(btrim(s.channel_group), ''), 'desconhecido') AS canal,
            COUNT(*)::int AS sessoes,
            COUNT(DISTINCT COALESCE(NULLIF(btrim(s.usuario_origem_ref), ''), s.id_sessao::text))::int AS visitantes,
            COUNT(*) FILTER (WHERE NULLIF(btrim(s.usuario_origem_ref), '') IS NOT NULL)::int AS identificados
       FROM crm_sessoes s
      WHERE COALESCE(s.sessao_iniciada_em, s.criado_em) >= $1
        AND COALESCE(s.sessao_iniciada_em, s.criado_em) < $2
        AND ($3::text IS NULL OR s.sistema_origem = $3)
        AND ${FILTRO_PRODUCAO}
      GROUP BY 1
      /* leitura-canais */`,
    [intervalo.desde.toISOString(), intervalo.ate.toISOString(), sistema]
  );
  const mapa = new Map();
  for (const row of found.rows) {
    mapa.set(row.canal, {
      sessoes: Number(row.sessoes) || 0,
      visitantes: Number(row.visitantes) || 0,
      novos: null,
      retornos: null,
    });
  }
  return mapa;
}

async function receitaPorSistema(pool, intervalo) {
  let rows = [];
  try {
    const found = await pool.query(
      `SELECT c.app_id,
              COUNT(*)::int AS n,
              COALESCE(SUM(ROUND(s.amount * 100)), 0)::bigint AS centavos
         FROM subscriptions s
         JOIN contracts c ON c.subscription_id = s.id
        WHERE c.app_id = ANY($1::text[])
          AND s.status IN ('authorized', 'active', 'approved')
          AND s.created_at >= $2
          AND s.created_at < $3
        GROUP BY c.app_id
        /* leitura-receita */`,
      [APPS_RECEITA, intervalo.desde.toISOString(), intervalo.ate.toISOString()]
    );
    rows = found.rows;
  } catch (err) {
    console.error('[crm/leitura] receita', err.message);
  }
  const porId = new Map(rows.map((row) => [row.app_id, row]));
  const saida = {};
  for (const appId of APPS_RECEITA) {
    const row = porId.get(appId);
    saida[appId] = revelarReceita(row ? Number(row.centavos) : 0, row ? Number(row.n) : 0);
  }
  saida.lojadepaes = receitaLoja();
  return saida;
}

function preencherBaldes(eventos, granularidade, rows, desdeColeta) {
  const passo = granularidade === 'hora' ? 60 * 60 * 1000 : DIA_MS;
  const inicio = new Date(eventos.desde);
  const fim = new Date(eventos.ate);
  const cobertura = desdeColeta ? new Date(desdeColeta).getTime() : null;
  const porInicio = new Map(rows.map((row) => [new Date(row.inicio).toISOString(), Number(row.sessoes) || 0]));
  const baldes = [];
  for (let t = inicio.getTime(); t < fim.getTime() && baldes.length < 400; t += passo) {
    const de = new Date(t);
    const ate = new Date(Math.min(t + passo, fim.getTime()));
    const fora = cobertura != null && ate.getTime() <= cobertura;
    const chave = de.toISOString();
    const sessoes = porInicio.get(chave) || 0;
    baldes.push({
      inicio: de.toISOString(),
      fim: ate.toISOString(),
      cliques: null,
      sessoes: fora ? null : sessoes,
      visitantes_unicos: fora ? null : null,
      etapas: null,
      conversoes: null,
      sem_coleta: fora,
    });
  }
  return baldes;
}

function startCrmLeituraRetencao(pool) {
  if (retencaoTimer) return;
  const limpar = () => {
    pool.query(
      `DELETE FROM crm_api_access_log WHERE criado_em < NOW() - INTERVAL '180 days' /* leitura-retencao */`
    ).catch((err) => {
      console.error('[crm/leitura] retencao', err.message);
    });
  };
  const primeiro = setTimeout(limpar, 60 * 1000);
  if (primeiro.unref) primeiro.unref();
  retencaoTimer = setInterval(limpar, DIA_MS);
  if (retencaoTimer.unref) retencaoTimer.unref();
}

function aplicarRegistroAgente(existente) {
  const escopos = [...ESCOPOS];
  if (!existente) {
    return {
      acao: 'inserido',
      row: {
        app_id: 'agente-conteudo',
        name: 'Muse — conteúdo, redes e estratégia',
        active: true,
        read_scopes: escopos,
        read_rate_per_min: 60,
      },
    };
  }
  const scopesAtuais = [...(existente.read_scopes || [])];
  const iguais = scopesAtuais.length === escopos.length && escopos.every((item, i) => item === scopesAtuais[i]);
  if (existente.name !== 'Muse — conteúdo, redes e estratégia' || !iguais || Number(existente.read_rate_per_min) !== 60) {
    const err = new Error('agente-conteudo diverge');
    err.code = 'DIVERGENCIA';
    throw err;
  }
  return { acao: 'inalterado', row: existente };
}

module.exports = {
  VERSAO,
  DEFINICOES,
  ESCOPOS,
  FILTRO_PRODUCAO,
  registerCrmLeituraRoutes,
  startCrmLeituraRetencao,
  autorizarLeitura,
  hashSegredo,
  buffersIguais,
  resolverPeriodos,
  paginarEstavel,
  codificarCursor,
  revelarReceita,
  aplicarRegistroAgente,
  pecaPublica,
  varrerProibidos,
  limparEstadoLeitura,
  contaCanal,
  excluidosMeta,
};
