'use strict';

const fs = require('fs');
const path = require('path');
const { crmSecretAuthorized } = require('./crm-tracking');

const CANAIS = ['instagram', 'blog', 'email', 'whatsapp', 'qr', 'impresso', 'parceiro', 'outro'];
const FORMATOS = ['reel', 'carrossel', 'story', 'post', 'artigo', 'receita', 'anuncio'];
const ORGANICO_OU_PAGO = ['organico', 'pago'];
const ESTADOS = ['rascunho', 'aprovado', 'agendado', 'publicado', 'corrigido', 'arquivado'];
const ESTADOS_COM_DATA = ['publicado', 'corrigido'];
const HOME_PADRAO = 'https://centraldopadeiro.com.br/';

const CONVERSOES = [
  'pagamento_aprovado',
  'escola_gratuita_criada',
  'professor_cadastrar',
  'pedido_aceitar',
];

function normalizarChave(value, max) {
  const text = String(value == null ? '' : value).trim().toLowerCase();
  if (!text || text.length > max) return null;
  if (!/^[a-z0-9][a-z0-9_-]*$/.test(text)) return null;
  return text;
}

function texto(value, max) {
  if (value == null) return null;
  const text = String(value).trim();
  if (!text) return null;
  return max ? text.slice(0, max) : text;
}

function enumerado(value, permitidos) {
  if (value == null || value === '') return { value: null };
  const text = String(value).trim().toLowerCase();
  if (!permitidos.includes(text)) {
    return { error: `valor fora da lista: ${permitidos.join(', ')}` };
  }
  return { value: text };
}

function inteiroOpcional(value, nome) {
  if (value == null || value === '') return { value: null };
  const n = Number(value);
  if (!Number.isSafeInteger(n) || n < 0) return { error: `${nome} deve ser inteiro >= 0` };
  return { value: n };
}

function dataOpcional(value, nome) {
  if (value == null || value === '') return { value: null };
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return { error: `${nome} deve ser data válida` };
  return { value: d.toISOString() };
}

function booleano(value, padrao) {
  if (value == null || value === '') return padrao;
  if (value === true || value === 'true' || value === 1 || value === '1') return true;
  if (value === false || value === 'false' || value === 0 || value === '0') return false;
  return padrao;
}

function homePadrao() {
  const raw = String(process.env.CRM_LINK_HOME || HOME_PADRAO).trim() || HOME_PADRAO;
  try {
    const url = new URL(raw);
    if (url.protocol !== 'http:' && url.protocol !== 'https:') return HOME_PADRAO;
    return `${url.origin}/`;
  } catch {
    return HOME_PADRAO;
  }
}

function homeDoDestino(destino) {
  try {
    const url = new URL(String(destino || ''));
    if (url.protocol !== 'http:' && url.protocol !== 'https:') return homePadrao();
    return `${url.origin}/`;
  } catch {
    return homePadrao();
  }
}

function anexarUtms(destino, link) {
  let url;
  try {
    url = new URL(String(destino || ''));
  } catch {
    return null;
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return null;
  for (const campo of ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term']) {
    const valor = texto(link[campo], 255);
    if (valor) url.searchParams.set(campo, valor);
  }
  return url.toString();
}

async function ensureCrmConteudo(pool) {
  const arquivo = path.join(__dirname, '..', '..', 'shared', 'database', 'patch_crm_conteudo.sql');
  const sql = fs.readFileSync(arquivo, 'utf8');
  await pool.query(sql);
}

function exigirSecret(req, res) {
  if (crmSecretAuthorized(req)) return true;
  res.status(401).json({ ok: false, error: 'x-crm-secret inválido ou ausente' });
  return false;
}

function lerPeca(body, { exigido }) {
  const contentId = normalizarChave(body.content_id, 32);
  if (exigido && !contentId) return { error: 'content_id inválido' };
  const canal = enumerado(body.canal, CANAIS);
  if (canal.error) return { error: `canal: ${canal.error}` };
  const formato = enumerado(body.formato, FORMATOS);
  if (formato.error) return { error: `formato: ${formato.error}` };
  const pago = enumerado(body.organico_ou_pago, ORGANICO_OU_PAGO);
  if (pago.error) return { error: `organico_ou_pago: ${pago.error}` };
  const publicado = dataOpcional(body.publicado_em, 'publicado_em');
  if (publicado.error) return publicado;
  const estadoLido = enumerado(body.estado, ESTADOS);
  if (estadoLido.error) return { error: `estado: ${estadoLido.error}` };
  const estado = estadoLido.value || 'rascunho';
  if (ESTADOS_COM_DATA.includes(estado) && !publicado.value) return { error: 'publicado_em_obrigatorio' };
  return {
    value: {
      content_id: contentId,
      sistema: texto(body.sistema, 64),
      conta: texto(body.conta, 64),
      canal: canal.value,
      formato: formato.value,
      titulo: texto(body.titulo),
      gancho: texto(body.gancho),
      tema: texto(body.tema, 64),
      publico: texto(body.publico, 64),
      hipotese: texto(body.hipotese),
      cta: texto(body.cta),
      destino_url: texto(body.destino_url),
      organico_ou_pago: pago.value,
      parceiro: texto(body.parceiro, 160),
      publicado_em: publicado.value,
      url_publica: texto(body.url_publica),
      id_plataforma: texto(body.id_plataforma, 128),
      estado,
    },
  };
}

const PECA_CAMPOS = [
  'content_id', 'sistema', 'canal', 'formato', 'titulo', 'gancho', 'tema', 'publico',
  'hipotese', 'cta', 'organico_ou_pago', 'estado', 'publicado_em', 'url_publica',
  'id_plataforma', 'destino_url', 'conta', 'na_bio',
];

function pecaPublica(row) {
  const out = {};
  for (const campo of PECA_CAMPOS) {
    let valor = row[campo] == null ? null : row[campo];
    if (campo === 'publicado_em' && valor instanceof Date) valor = valor.toISOString();
    out[campo] = valor;
  }
  return out;
}

function lerCampoPatch(campo, valor) {
  if (campo === 'na_bio') {
    if (typeof valor !== 'boolean') return { error: 'na_bio deve ser booleano' };
    return { value: valor };
  }
  if (campo === 'conta') {
    const bruto = texto(valor, 64);
    if (!bruto) return { value: null };
    return { value: bruto.replace(/^@+/, '').toLowerCase() };
  }
  if (campo === 'canal') {
    const lido = enumerado(valor, CANAIS);
    return lido.error ? { error: `canal: ${lido.error}` } : lido;
  }
  if (campo === 'formato') {
    const lido = enumerado(valor, FORMATOS);
    return lido.error ? { error: `formato: ${lido.error}` } : lido;
  }
  if (campo === 'organico_ou_pago') {
    const lido = enumerado(valor, ORGANICO_OU_PAGO);
    return lido.error ? { error: `organico_ou_pago: ${lido.error}` } : lido;
  }
  if (campo === 'estado') {
    const lido = enumerado(valor, ESTADOS);
    if (lido.error || lido.value == null) {
      return { error: `estado: valor fora da lista: ${ESTADOS.join(', ')}` };
    }
    return lido;
  }
  if (campo === 'publicado_em') return dataOpcional(valor, 'publicado_em');
  const limites = { sistema: 64, conta: 64, tema: 64, publico: 64, parceiro: 160, id_plataforma: 128 };
  if (Object.prototype.hasOwnProperty.call(limites, campo)) return { value: texto(valor, limites[campo]) };
  if (['titulo', 'gancho', 'hipotese', 'cta', 'destino_url', 'url_publica'].includes(campo)) {
    return { value: texto(valor) };
  }
  return { ignorar: true };
}

function lerCampanha(body, { exigido }) {
  const campaignId = normalizarChave(body.campaign_id, 64);
  if (exigido && !campaignId) return { error: 'campaign_id inválido' };
  const nome = texto(body.nome);
  if (exigido && !nome) return { error: 'nome obrigatório' };
  const inicio = dataOpcional(body.inicio_em, 'inicio_em');
  if (inicio.error) return inicio;
  const fim = dataOpcional(body.fim_em, 'fim_em');
  if (fim.error) return fim;
  const verba = inteiroOpcional(body.verba_centavos, 'verba_centavos');
  if (verba.error) return verba;
  const gasto = inteiroOpcional(body.gasto_centavos, 'gasto_centavos');
  if (gasto.error) return gasto;
  const moeda = texto(body.moeda, 3);
  if (moeda && !/^[A-Za-z]{3}$/.test(moeda)) return { error: 'moeda deve ter 3 letras' };
  return {
    value: {
      campaign_id: campaignId,
      nome,
      objetivo: texto(body.objetivo),
      canal: texto(body.canal, 32),
      inicio_em: inicio.value,
      fim_em: fim.value,
      verba_centavos: verba.value,
      gasto_centavos: gasto.value,
      moeda: moeda ? moeda.toUpperCase() : 'BRL',
      estado: texto(body.estado, 24) || 'rascunho',
    },
  };
}

function lerLink(body, { exigido }) {
  const slug = normalizarChave(body.slug, 32);
  if (exigido && !slug) return { error: 'slug inválido' };
  const destino = texto(body.destino_url);
  if (exigido && !destino) return { error: 'destino_url obrigatório' };
  if (destino && !anexarUtms(destino, {})) return { error: 'destino_url deve ser http(s)' };
  return {
    value: {
      slug,
      destino_url: destino,
      content_id: normalizarChave(body.content_id, 32),
      campaign_id: normalizarChave(body.campaign_id, 64),
      utm_source: texto(body.utm_source, 255),
      utm_medium: texto(body.utm_medium, 255),
      utm_campaign: texto(body.utm_campaign, 255),
      utm_content: texto(body.utm_content, 255),
      utm_term: texto(body.utm_term, 255),
      ativo: booleano(body.ativo, true),
    },
  };
}

const RE_ROBO_PREVIA = /facebookexternalhit|facebot|meta-externalagent|whatsapp|twitterbot|linkedinbot|slackbot|telegrambot|discordbot|skypeuripreview|googlebot|bingbot|applebot|pinterest|redditbot|embedly|iframely|bot\b|crawler|spider|preview/i;

function classificarPedidoClique(req) {
  const metodo = String((req && req.method) || '').toUpperCase();
  const ua = String((req && typeof req.get === 'function' && req.get('user-agent')) || (req && req.headers && req.headers['user-agent']) || '');
  const achado = ua.match(RE_ROBO_PREVIA);
  if (metodo === 'HEAD' || achado) {
    return { robo: true, ua_familia: achado ? String(achado[0]).toLowerCase() : 'head' };
  }
  return { robo: false, ua_familia: null };
}

async function registrarClique(pool, link, req) {
  const classe = classificarPedidoClique(req);
  if (!classe.robo) {
    await pool.query(
      `UPDATE crm_tracking_links
          SET cliques = cliques + 1,
              primeiro_clique_em = COALESCE(primeiro_clique_em, NOW()),
              ultimo_clique_em = NOW(),
              atualizado_em = NOW()
        WHERE slug = $1`,
      [link.slug]
    );
  }
  const dados = {
    slug: link.slug,
    content_id: link.content_id || null,
    campaign_id: link.campaign_id || null,
  };
  const via = String((req && req.query && req.query.o) || '').trim().toLowerCase();
  if (via === 'bio' || via === 'dm' || via === 'story' || via === 'post') dados.via = via;
  if (classe.robo) {
    dados.robo = true;
    dados.ua_familia = classe.ua_familia;
  }
  await pool.query(
    `INSERT INTO crm_eventos (id_sessao, tipo_evento, url_pagina, tempo_gasto_segundos, dados)
     VALUES (NULL, 'link_clicado', NULL, 0, $1::jsonb)`,
    [JSON.stringify(dados)]
  );
}

function agendarClique(pool, link, req) {
  registrarClique(pool, link, req).catch((err) => {
    console.error('❌ [crm/r] clique não gravado:', err.message);
  });
}

function linkPublico(slug) {
  const base = String(process.env.CRM_LINK_PUBLIC_BASE || 'https://api.actionhub.com.br').replace(/\/$/, '');
  return `${base}/r/${encodeURIComponent(slug)}`;
}

function etapasDoFunil({ cliques, sessoes, leituras, comerciais, conversoes }) {
  const base = Number(cliques) || 0;
  const taxa = (valor) => (base > 0 ? `${Math.round((Number(valor) / base) * 1000) / 10}%` : null);
  return [
    { chave: 'cliques', rotulo: 'Cliques no link', valor: base, conv: null, nota: null },
    { chave: 'sessoes', rotulo: 'Sessões atribuídas', valor: Number(sessoes) || 0, conv: taxa(sessoes), nota: null },
    { chave: 'leituras', rotulo: 'Leituras engajadas', valor: Number(leituras) || 0, conv: taxa(leituras), nota: null },
    { chave: 'comerciais', rotulo: 'Cliques comerciais', valor: Number(comerciais) || 0, conv: taxa(comerciais), nota: null },
    { chave: 'conversoes', rotulo: 'Conversões', valor: Number(conversoes) || 0, conv: taxa(conversoes), nota: null },
  ];
}

function parsePeriodo(query) {
  const ate = query.ate ? new Date(query.ate) : new Date();
  const desde = query.desde ? new Date(query.desde) : new Date(ate.getTime() - 7 * 24 * 60 * 60 * 1000);
  if (Number.isNaN(desde.getTime()) || Number.isNaN(ate.getTime())) {
    return { error: 'desde e ate devem ser datas válidas' };
  }
  if (desde.getTime() >= ate.getTime()) return { error: 'desde deve ser anterior a ate' };
  return { desde, ate };
}

async function contar(pool, sql, params) {
  const result = await pool.query(sql, params);
  return Number(result.rows[0] && result.rows[0].n) || 0;
}

/**
 * Peças, campanhas, links rastreados e o redirecionador público /r/:slug.
 * @param {import('express').Express} app
 * @param {import('pg').Pool} pool
 */
function registerCrmLinksRoutes(app, pool) {
  ensureCrmConteudo(pool).catch((err) => {
    console.warn('⚠️ [crm] ensureCrmConteudo:', err.message);
  });

  app.get('/r/:slug', async (req, res) => {
    const slug = normalizarChave(req.params.slug, 32);
    if (!slug) return res.redirect(302, homePadrao());
    let link = null;
    try {
      const found = await pool.query(
        `SELECT slug, destino_url, content_id, campaign_id,
                utm_source, utm_medium, utm_campaign, utm_content, utm_term, ativo
           FROM crm_tracking_links
          WHERE slug = $1`,
        [slug]
      );
      link = found.rows[0] || null;
    } catch (err) {
      console.error('❌ [crm/r] resolve:', err.message);
      return res.redirect(302, homePadrao());
    }
    if (!link || link.ativo === false) {
      return res.redirect(302, link ? homeDoDestino(link.destino_url) : homePadrao());
    }
    const destino = anexarUtms(link.destino_url, link) || homeDoDestino(link.destino_url);
    agendarClique(pool, link, req);
    return res.redirect(302, destino);
  });

  app.get('/api/crm/bio/:perfil', async (req, res) => {
    const perfil = String(req.params.perfil || '').trim().toLowerCase().replace(/^@+/, '');
    if (!/^[a-z0-9._-]{1,64}$/.test(perfil)) {
      return res.status(404).json({ ok: false, error: 'perfil não encontrado' });
    }
    try {
      const found = await pool.query(
        `SELECT p.content_id, p.titulo, p.gancho, p.formato, p.publicado_em, l.slug
           FROM crm_content_pieces p
           JOIN crm_tracking_links l
             ON l.content_id = p.content_id AND l.ativo IS TRUE
          WHERE p.na_bio IS TRUE
            AND lower(p.conta) = $1
            AND p.estado = 'publicado'
            AND COALESCE(p.ambiente, 'producao') = 'producao'
          ORDER BY p.publicado_em DESC NULLS LAST
          LIMIT 12`,
        [perfil]
      );
      res.set('Cache-Control', 'public, max-age=300');
      return res.json({
        ok: true,
        perfil,
        pecas: found.rows.map((row) => ({
          content_id: row.content_id,
          titulo: row.titulo || null,
          gancho: row.gancho || null,
          formato: row.formato || null,
          publicado_em: row.publicado_em instanceof Date ? row.publicado_em.toISOString() : (row.publicado_em || null),
          link: `https://api.actionhub.com.br/r/${encodeURIComponent(row.slug)}?o=bio`,
        })),
      });
    } catch (err) {
      console.error('❌ [crm/bio]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao ler a página de bio' });
    }
  });

  app.get('/api/crm/conteudo', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    try {
      const canalRaw = String(req.query.canal || '').trim().toLowerCase();
      const canal = CANAIS.includes(canalRaw) ? canalRaw : null;
      const estado = texto(req.query.estado, 24);
      const sistema = texto(req.query.sistema, 64);
      const rows = await pool.query(
        `SELECT p.content_id, p.sistema, p.conta, p.canal, p.formato, p.titulo, p.gancho,
                p.tema, p.publico, p.hipotese, p.cta, p.destino_url, p.organico_ou_pago,
                p.parceiro, p.publicado_em, p.url_publica, p.id_plataforma, p.estado,
                p.criado_em, p.atualizado_em,
                l.slug AS tracking_link_slug,
                CASE WHEN l.slug IS NULL THEN NULL ELSE COALESCE(cl.n, 0) END AS cliques,
                CASE WHEN l.slug IS NULL THEN NULL ELSE COALESCE(ss.n, 0) END AS sessoes,
                CASE WHEN l.slug IS NULL THEN NULL ELSE COALESCE(cv.n, 0) END AS conversoes
           FROM crm_content_pieces p
           LEFT JOIN LATERAL (
             SELECT slug
               FROM crm_tracking_links
              WHERE content_id = p.content_id AND ativo IS TRUE
              ORDER BY criado_em ASC
              LIMIT 1
           ) l ON TRUE
           LEFT JOIN LATERAL (
             SELECT COUNT(*)::int AS n
               FROM crm_eventos e
              WHERE e.tipo_evento = 'link_clicado'
                AND e.dados->>'content_id' = p.content_id
                AND e.criado_em >= NOW() - INTERVAL '7 days'
                AND COALESCE(e.dados->>'robo', '') <> 'true'
           ) cl ON TRUE
           LEFT JOIN LATERAL (
             SELECT COUNT(*)::int AS n
               FROM crm_sessoes s
              WHERE s.content_id = p.content_id
                AND (
                  COALESCE(s.sessao_iniciada_em, s.criado_em) >= NOW() - INTERVAL '7 days'
                  OR EXISTS (
                    SELECT 1 FROM crm_eventos ev
                     WHERE ev.id_sessao = s.id_sessao
                       AND ev.criado_em >= NOW() - INTERVAL '7 days'
                  )
                )
           ) ss ON TRUE
           LEFT JOIN LATERAL (
             SELECT COUNT(*)::int AS n
               FROM crm_eventos e
               INNER JOIN crm_sessoes s ON s.id_sessao = e.id_sessao
              WHERE s.content_id = p.content_id
                AND e.criado_em >= NOW() - INTERVAL '7 days'
                AND e.tipo_evento IN (${CONVERSOES.map((tipo) => `'${tipo}'`).join(', ')})
           ) cv ON TRUE
          WHERE ($1::text IS NULL OR p.canal = $1)
            AND ($2::text IS NULL OR p.estado = $2)
            AND ($3::text IS NULL OR p.sistema = $3)
          ORDER BY p.criado_em DESC`,
        [canal, estado, sistema]
      );
      return res.json({ ok: true, pecas: rows.rows });
    } catch (err) {
      console.error('❌ [crm/conteudo GET]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao listar peças' });
    }
  });

  app.post('/api/crm/conteudo', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    const lido = lerPeca(req.body || {}, { exigido: true });
    if (lido.error) return res.status(400).json({ ok: false, error: lido.error });
    const p = lido.value;
    try {
      const inserted = await pool.query(
        `INSERT INTO crm_content_pieces (
           content_id, sistema, conta, canal, formato, titulo, gancho, tema, publico,
           hipotese, cta, destino_url, organico_ou_pago, parceiro, publicado_em,
           url_publica, id_plataforma, estado
         ) VALUES (
           $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18
         )
         RETURNING content_id, sistema, canal, formato, titulo, estado, criado_em`,
        [
          p.content_id, p.sistema, p.conta, p.canal, p.formato, p.titulo, p.gancho, p.tema,
          p.publico, p.hipotese, p.cta, p.destino_url, p.organico_ou_pago, p.parceiro,
          p.publicado_em, p.url_publica, p.id_plataforma, p.estado,
        ]
      );
      let link = null;
      if (booleano((req.body || {}).criar_link, false) && p.destino_url && anexarUtms(p.destino_url, {})) {
        const criado = await pool.query(
          `INSERT INTO crm_tracking_links (
             slug, destino_url, content_id, campaign_id, utm_source, utm_medium,
             utm_campaign, utm_content, utm_term, ativo
           ) VALUES ($1, $2, $3, NULL, $4, $5, $1, $1, NULL, TRUE)
           RETURNING slug, destino_url, content_id, utm_content, ativo, cliques`,
          [p.content_id, p.destino_url, p.content_id, p.canal, p.formato]
        );
        link = criado.rows[0];
      }
      return res.status(201).json({ ok: true, peca: inserted.rows[0], link });
    } catch (err) {
      if (err.code === '23505') return res.status(409).json({ ok: false, error: 'content_id já existe' });
      console.error('❌ [crm/conteudo POST]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao criar peça' });
    }
  });

  app.put('/api/crm/conteudo', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    const lido = lerPeca(req.body || {}, { exigido: true });
    if (lido.error) return res.status(400).json({ ok: false, error: lido.error });
    const p = lido.value;
    try {
      const updated = await pool.query(
        `UPDATE crm_content_pieces
            SET sistema = $2, conta = $3, canal = $4, formato = $5, titulo = $6, gancho = $7,
                tema = $8, publico = $9, hipotese = $10, cta = $11, destino_url = $12,
                organico_ou_pago = $13, parceiro = $14, publicado_em = $15, url_publica = $16,
                id_plataforma = $17, estado = $18, atualizado_em = NOW()
          WHERE content_id = $1
          RETURNING content_id, estado, atualizado_em`,
        [
          p.content_id, p.sistema, p.conta, p.canal, p.formato, p.titulo, p.gancho, p.tema,
          p.publico, p.hipotese, p.cta, p.destino_url, p.organico_ou_pago, p.parceiro,
          p.publicado_em, p.url_publica, p.id_plataforma, p.estado,
        ]
      );
      if (!updated.rows[0]) return res.status(404).json({ ok: false, error: 'peça não encontrada' });
      return res.json({ ok: true, peca: updated.rows[0] });
    } catch (err) {
      console.error('❌ [crm/conteudo PUT]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao atualizar peça' });
    }
  });

  app.get('/api/crm/conteudo/:content_id', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    const contentId = normalizarChave(req.params.content_id, 32);
    if (!contentId) return res.status(400).json({ ok: false, error: 'content_id inválido' });
    try {
      const peca = await pool.query(
        `SELECT content_id, sistema, canal, formato, titulo, gancho, tema, publico, hipotese, cta,
                organico_ou_pago, estado, publicado_em, url_publica, id_plataforma, destino_url,
                conta, na_bio
           FROM crm_content_pieces WHERE content_id = $1`,
        [contentId]
      );
      if (!peca.rows[0]) return res.status(404).json({ ok: false, error: 'peça não encontrada' });
      const links = await pool.query(
        `SELECT slug, destino_url
           FROM crm_tracking_links
          WHERE content_id = $1 AND ativo IS TRUE
          ORDER BY criado_em ASC
          LIMIT 1`,
        [contentId]
      );
      const link = links.rows[0]
        ? { slug: links.rows[0].slug, destino_url: links.rows[0].destino_url }
        : null;
      return res.json({ ok: true, peca: pecaPublica(peca.rows[0]), link });
    } catch (err) {
      console.error('❌ [crm/conteudo GET id]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao ler peça' });
    }
  });

  app.patch('/api/crm/conteudo/:content_id', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    const body = req.body || {};
    if (Object.prototype.hasOwnProperty.call(body, 'content_id')) {
      return res.status(400).json({ ok: false, error: 'content_id não muda' });
    }
    const contentId = normalizarChave(req.params.content_id, 32);
    if (!contentId) return res.status(400).json({ ok: false, error: 'content_id inválido' });
    const alteracoes = [];
    for (const campo of Object.keys(body)) {
      const lido = lerCampoPatch(campo, body[campo]);
      if (lido.ignorar) continue;
      if (lido.error) return res.status(400).json({ ok: false, error: lido.error });
      alteracoes.push({ campo, valor: lido.value });
    }
    const client = await pool.connect();
    try {
      await client.query('BEGIN');
      const atual = await client.query(
        `SELECT content_id, sistema, canal, formato, titulo, gancho, tema, publico, hipotese, cta,
                organico_ou_pago, estado, publicado_em, url_publica, id_plataforma, destino_url,
                conta, na_bio
           FROM crm_content_pieces WHERE content_id = $1 FOR UPDATE`,
        [contentId]
      );
      if (!atual.rows[0]) {
        await client.query('ROLLBACK');
        return res.status(404).json({ ok: false, error: 'peça não encontrada' });
      }
      const row = atual.rows[0];
      const porCampo = Object.fromEntries(alteracoes.map((item) => [item.campo, item.valor]));
      const estadoEfetivo = Object.prototype.hasOwnProperty.call(porCampo, 'estado') ? porCampo.estado : row.estado;
      const publicadoEfetivo = Object.prototype.hasOwnProperty.call(porCampo, 'publicado_em')
        ? porCampo.publicado_em
        : (row.publicado_em instanceof Date ? row.publicado_em.toISOString() : row.publicado_em);
      if (ESTADOS_COM_DATA.includes(estadoEfetivo) && !publicadoEfetivo) {
        await client.query('ROLLBACK');
        return res.status(400).json({ ok: false, error: 'publicado_em_obrigatorio' });
      }
      const destinoNovo = Object.prototype.hasOwnProperty.call(porCampo, 'destino_url') ? porCampo.destino_url : undefined;
      const destinoMudou = destinoNovo !== undefined && texto(destinoNovo) !== texto(row.destino_url);
      if (!alteracoes.length) {
        await client.query('ROLLBACK');
        return res.json({ ok: true, peca: pecaPublica(row) });
      }
      const params = [contentId];
      const sets = alteracoes.map((item) => {
        params.push(item.valor);
        return `${item.campo} = $${params.length}`;
      });
      const updated = await client.query(
        `UPDATE crm_content_pieces /* patch_peca */
            SET ${sets.join(', ')}, atualizado_em = NOW()
          WHERE content_id = $1
          RETURNING content_id, sistema, canal, formato, titulo, gancho, tema, publico, hipotese, cta,
                    organico_ou_pago, estado, publicado_em, url_publica, id_plataforma, destino_url,
                    conta, na_bio`,
        params
      );
      if (destinoMudou) {
        await client.query(
          `UPDATE crm_tracking_links
              SET destino_url = $2
            WHERE content_id = $1 AND ativo IS TRUE`,
          [contentId, destinoNovo]
        );
      }
      await client.query('COMMIT');
      return res.json({ ok: true, peca: pecaPublica(updated.rows[0]) });
    } catch (err) {
      try { await client.query('ROLLBACK'); } catch { /* já revertida */ }
      console.error('❌ [crm/conteudo PATCH]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao atualizar peça' });
    } finally {
      client.release();
    }
  });

  app.get('/api/crm/conteudo/:content_id/funil', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    const contentId = normalizarChave(req.params.content_id, 32);
    if (!contentId) return res.status(400).json({ ok: false, error: 'content_id inválido' });
    const periodo = parsePeriodo(req.query || {});
    if (periodo.error) return res.status(400).json({ ok: false, error: periodo.error });
    try {
      const peca = await pool.query(
        `SELECT content_id, titulo, gancho, canal, formato, tema, estado, publicado_em, url_publica
           FROM crm_content_pieces WHERE content_id = $1`,
        [contentId]
      );
      if (!peca.rows[0]) return res.status(404).json({ ok: false, error: 'peça não encontrada' });
      const links = await pool.query(
        `SELECT slug, destino_url, utm_source, utm_medium, utm_campaign, utm_content, utm_term
           FROM crm_tracking_links
          WHERE content_id = $1 AND ativo IS TRUE
          ORDER BY criado_em ASC
          LIMIT 1`,
        [contentId]
      );
      const ficha = peca.rows[0];
      const janela = {
        desde: periodo.desde.toISOString(),
        ate: periodo.ate.toISOString(),
      };
      if (!links.rows.length) {
        return res.json({
          ok: true,
          content_id: contentId,
          titulo: ficha.titulo || null,
          gancho: ficha.gancho || null,
          canal: ficha.canal || null,
          formato: ficha.formato || null,
          tema: ficha.tema || null,
          estado: ficha.estado || null,
          publicado_em: ficha.publicado_em || null,
          url_publica: ficha.url_publica || null,
          atribuicao: 'fraca',
          periodo: janela,
        });
      }
      const link = links.rows[0];
      const params = [contentId, periodo.desde.toISOString(), periodo.ate.toISOString()];
      const [cliques, sessoes, leituras, comerciais, conversoes] = await Promise.all([
        contar(
          pool,
          `SELECT COUNT(*)::int AS n
             FROM crm_eventos
            WHERE tipo_evento = 'link_clicado'
              AND dados->>'content_id' = $1
              AND criado_em >= $2
              AND criado_em < $3
              AND COALESCE(dados->>'robo', '') <> 'true'`,
          params
        ),
        contar(
          pool,
          `SELECT COUNT(*)::int AS n
             FROM crm_sessoes s
            WHERE s.content_id = $1
              AND (
                (COALESCE(s.sessao_iniciada_em, s.criado_em) >= $2
                  AND COALESCE(s.sessao_iniciada_em, s.criado_em) < $3)
                OR EXISTS (
                  SELECT 1 FROM crm_eventos ev
                   WHERE ev.id_sessao = s.id_sessao
                     AND ev.criado_em >= $2
                     AND ev.criado_em < $3
                )
              )`,
          params
        ),
        contar(
          pool,
          `SELECT COUNT(DISTINCT s.id_sessao)::int AS n
             FROM crm_sessoes s
             INNER JOIN crm_eventos e ON e.id_sessao = s.id_sessao
            WHERE s.content_id = $1
              AND s.criado_em >= $2
              AND s.criado_em < $3
              AND e.tipo_evento = 'pageview'
              AND e.tempo_gasto_segundos > 0`,
          params
        ),
        contar(
          pool,
          `SELECT COUNT(*)::int AS n
             FROM crm_eventos e
             INNER JOIN crm_sessoes s ON s.id_sessao = e.id_sessao
            WHERE s.content_id = $1
              AND e.criado_em >= $2
              AND e.criado_em < $3
              AND (e.tipo_evento LIKE 'cta_%' OR e.tipo_evento LIKE 'checkout_%')`,
          params
        ),
        contar(
          pool,
          `SELECT COUNT(*)::int AS n
             FROM crm_eventos e
             INNER JOIN crm_sessoes s ON s.id_sessao = e.id_sessao
            WHERE s.content_id = $1
              AND e.criado_em >= $2
              AND e.criado_em < $3
              AND e.tipo_evento IN (${CONVERSOES.map((tipo) => `'${tipo}'`).join(', ')})`,
          params
        ),
      ]);
      return res.json({
        ok: true,
        content_id: contentId,
        titulo: ficha.titulo || null,
        gancho: ficha.gancho || null,
        canal: ficha.canal || null,
        formato: ficha.formato || null,
        tema: ficha.tema || null,
        estado: ficha.estado || null,
        publicado_em: ficha.publicado_em || null,
        url_publica: ficha.url_publica || null,
        atribuicao: 'forte',
        tracking_link_slug: link.slug,
        link_publico: linkPublico(link.slug),
        utm: {
          utm_source: link.utm_source || null,
          utm_medium: link.utm_medium || null,
          utm_campaign: link.utm_campaign || null,
          utm_content: link.utm_content || null,
          utm_term: link.utm_term || null,
        },
        periodo: janela,
        etapas: etapasDoFunil({ cliques, sessoes, leituras, comerciais, conversoes }),
      });
    } catch (err) {
      console.error('❌ [crm/conteudo/funil]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao ler funil da peça' });
    }
  });

  app.get('/api/crm/campanhas', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    try {
      const rows = await pool.query(
        `SELECT campaign_id, nome, objetivo, canal, inicio_em, fim_em, verba_centavos,
                gasto_centavos, moeda, estado, criado_em, atualizado_em
           FROM crm_campaigns
          ORDER BY criado_em DESC`
      );
      return res.json({ ok: true, campanhas: rows.rows });
    } catch (err) {
      console.error('❌ [crm/campanhas GET]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao listar campanhas' });
    }
  });

  app.post('/api/crm/campanhas', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    const lido = lerCampanha(req.body || {}, { exigido: true });
    if (lido.error) return res.status(400).json({ ok: false, error: lido.error });
    const c = lido.value;
    try {
      const inserted = await pool.query(
        `INSERT INTO crm_campaigns (
           campaign_id, nome, objetivo, canal, inicio_em, fim_em,
           verba_centavos, gasto_centavos, moeda, estado
         ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
         RETURNING campaign_id, nome, estado, criado_em`,
        [
          c.campaign_id, c.nome, c.objetivo, c.canal, c.inicio_em, c.fim_em,
          c.verba_centavos, c.gasto_centavos, c.moeda, c.estado,
        ]
      );
      return res.status(201).json({ ok: true, campanha: inserted.rows[0] });
    } catch (err) {
      if (err.code === '23505') return res.status(409).json({ ok: false, error: 'campaign_id já existe' });
      console.error('❌ [crm/campanhas POST]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao criar campanha' });
    }
  });

  app.put('/api/crm/campanhas', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    const lido = lerCampanha(req.body || {}, { exigido: true });
    if (lido.error) return res.status(400).json({ ok: false, error: lido.error });
    const c = lido.value;
    try {
      const updated = await pool.query(
        `UPDATE crm_campaigns
            SET nome = $2, objetivo = $3, canal = $4, inicio_em = $5, fim_em = $6,
                verba_centavos = $7, gasto_centavos = $8, moeda = $9, estado = $10,
                atualizado_em = NOW()
          WHERE campaign_id = $1
          RETURNING campaign_id, nome, estado, atualizado_em`,
        [
          c.campaign_id, c.nome, c.objetivo, c.canal, c.inicio_em, c.fim_em,
          c.verba_centavos, c.gasto_centavos, c.moeda, c.estado,
        ]
      );
      if (!updated.rows[0]) return res.status(404).json({ ok: false, error: 'campanha não encontrada' });
      return res.json({ ok: true, campanha: updated.rows[0] });
    } catch (err) {
      console.error('❌ [crm/campanhas PUT]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao atualizar campanha' });
    }
  });

  app.get('/api/crm/links', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    try {
      const rows = await pool.query(
        `SELECT slug, destino_url, content_id, campaign_id, utm_source, utm_medium,
                utm_campaign, utm_content, utm_term, cliques, primeiro_clique_em,
                ultimo_clique_em, ativo, criado_em, atualizado_em
           FROM crm_tracking_links
          ORDER BY criado_em DESC`
      );
      return res.json({ ok: true, links: rows.rows });
    } catch (err) {
      console.error('❌ [crm/links GET]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao listar links' });
    }
  });

  app.post('/api/crm/links', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    const lido = lerLink(req.body || {}, { exigido: true });
    if (lido.error) return res.status(400).json({ ok: false, error: lido.error });
    const l = lido.value;
    try {
      const inserted = await pool.query(
        `INSERT INTO crm_tracking_links (
           slug, destino_url, content_id, campaign_id, utm_source, utm_medium,
           utm_campaign, utm_content, utm_term, ativo
         ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
         RETURNING slug, destino_url, content_id, campaign_id, utm_content, ativo, cliques`,
        [
          l.slug, l.destino_url, l.content_id, l.campaign_id, l.utm_source, l.utm_medium,
          l.utm_campaign, l.utm_content, l.utm_term, l.ativo,
        ]
      );
      return res.status(201).json({ ok: true, link: inserted.rows[0] });
    } catch (err) {
      if (err.code === '23505') return res.status(409).json({ ok: false, error: 'slug já existe' });
      if (err.code === '23503') return res.status(400).json({ ok: false, error: 'peça ou campanha inexistente' });
      console.error('❌ [crm/links POST]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao criar link' });
    }
  });

  app.put('/api/crm/links', async (req, res) => {
    if (!exigirSecret(req, res)) return undefined;
    const lido = lerLink(req.body || {}, { exigido: true });
    if (lido.error) return res.status(400).json({ ok: false, error: lido.error });
    const l = lido.value;
    try {
      const updated = await pool.query(
        `UPDATE crm_tracking_links
            SET destino_url = $2, content_id = $3, campaign_id = $4, utm_source = $5,
                utm_medium = $6, utm_campaign = $7, utm_content = $8, utm_term = $9,
                ativo = $10, atualizado_em = NOW()
          WHERE slug = $1
          RETURNING slug, destino_url, content_id, campaign_id, ativo, atualizado_em`,
        [
          l.slug, l.destino_url, l.content_id, l.campaign_id, l.utm_source, l.utm_medium,
          l.utm_campaign, l.utm_content, l.utm_term, l.ativo,
        ]
      );
      if (!updated.rows[0]) return res.status(404).json({ ok: false, error: 'link não encontrado' });
      return res.json({ ok: true, link: updated.rows[0] });
    } catch (err) {
      if (err.code === '23503') return res.status(400).json({ ok: false, error: 'peça ou campanha inexistente' });
      console.error('❌ [crm/links PUT]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao atualizar link' });
    }
  });
}

module.exports = {
  registerCrmLinksRoutes,
  anexarUtms,
  homeDoDestino,
  homePadrao,
  normalizarChave,
  CONVERSOES,
};
