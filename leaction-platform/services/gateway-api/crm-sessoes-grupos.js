'use strict';

/**
 * Visão do Action-Sponge: sessões agrupadas (prompt 162).
 * Uma CTE por sessão; a ferramenta predominante sai da taxonomia e o grupo agrega depois.
 */

const { classificarEvento } = require('./crm-funcionalidades');
const { CATEGORIA_SESSAO_SQL } = require('./crm-marcacoes');

const DIMS = new Set(['sistema', 'canal', 'ferramenta', 'instituicao', 'trafego']);
const DIA_MS = 24 * 60 * 60 * 1000;
const MAX_DIAS = 366;
const SEM = '_sem';

const CANAIS = {
  desconhecido: 'Desconhecido',
  direto: 'Direto',
  busca_organica: 'Busca orgânica',
  referencia: 'Indicação',
  proprio: 'Próprio',
  campanha_outros: 'Campanha',
  instagram: 'Instagram',
  whatsapp: 'WhatsApp',
};

const TRAFEGO = {
  real: 'Real',
  desconhecido: 'Desconhecido',
  interno: 'Interno',
  teste: 'Teste',
  robo_provavel: 'Robô',
  monitoramento: 'Monitoramento',
  muse: 'Muse',
};

const SISTEMAS = {
  paneldx: 'PanelDX',
  inove4us: 'inove4us',
  'inove4us-school': 'inove4us School',
  lojadepaes: 'Loja de Pães',
  lepain: 'LePain',
  centraldopadeiro: 'Central do Padeiro',
  recipes: 'Recipes',
  chamelleon: 'Chamelleon',
};

let indicePronto = null;

function garantirIndiceInicio(pool) {
  if (!indicePronto) {
    indicePronto = pool
      .query(
        `CREATE INDEX IF NOT EXISTS idx_crm_sessoes_inicio_em
           ON crm_sessoes ((COALESCE(sessao_iniciada_em, criado_em)))`
      )
      .catch((err) => {
        indicePronto = null;
        throw err;
      });
  }
  return indicePronto;
}

function parseIso(raw, label) {
  const s = String(raw || '').trim();
  if (!s) return { value: null };
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return { error: `${label} deve ser ISO válido` };
  return { value: d };
}

function flagInterno(raw) {
  const s = String(raw == null ? '' : raw).trim().toLowerCase();
  return s === '1' || s === 'true' || s === 'yes' || s === 'on';
}

function texto(valor) {
  const s = String(valor == null ? '' : valor).trim();
  return s || null;
}

function rotuloCanal(chave) {
  if (CANAIS[chave]) return CANAIS[chave];
  const pago = String(chave).match(/^([a-z0-9]+)_pago$/);
  if (pago) return `${pago[1].charAt(0).toUpperCase()}${pago[1].slice(1)} pago`;
  const organico = String(chave).match(/^([a-z0-9]+)_organico$/);
  if (organico) return `${organico[1].charAt(0).toUpperCase()}${organico[1].slice(1)}`;
  return String(chave).replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());
}

function rotuloTrafego(chave) {
  return TRAFEGO[chave] || String(chave).replace(/_/g, ' ');
}

function rotuloSistema(slug, nome) {
  const n = texto(nome);
  if (n) return n;
  return SISTEMAS[slug] || slug || 'Sem sistema';
}

function iso(valor) {
  if (!valor) return null;
  const d = valor instanceof Date ? valor : new Date(valor);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

function ferramentaDaSessao(eventos, sistema) {
  const acc = new Map();
  for (const ev of eventos || []) {
    const cls = classificarEvento({
      sistema_origem: sistema,
      tipo_evento: ev.tipo_evento,
      url_pagina: ev.url_pagina,
    });
    if (cls.excluido) continue;
    const mapeado = cls.mapeado === true && cls.chave && cls.chave !== 'outros';
    const chave = mapeado ? cls.chave : SEM;
    const rotulo = mapeado ? cls.rotulo : 'Sem classificação';
    const t = new Date(ev.criado_em).getTime() || 0;
    const cur = acc.get(chave) || { chave, rotulo, n: 0, ultima: 0 };
    cur.n += 1;
    if (t >= cur.ultima) {
      cur.ultima = t;
      cur.rotulo = rotulo;
    }
    acc.set(chave, cur);
  }
  if (!acc.size) return { chave: SEM, rotulo: 'Sem classificação' };
  const ranked = [...acc.values()].sort(
    (a, b) => b.n - a.n || b.ultima - a.ultima || a.rotulo.localeCompare(b.rotulo, 'pt-BR')
  );
  if (ranked[0].chave === SEM) return { chave: SEM, rotulo: 'Sem classificação' };
  return { chave: ranked[0].chave, rotulo: ranked[0].rotulo };
}

function dimDaSessao(sessao, dim) {
  if (dim === 'sistema') return { chave: sessao.sistema, rotulo: sessao.sistemaRotulo };
  if (dim === 'canal') return { chave: sessao.canal, rotulo: rotuloCanal(sessao.canal) };
  if (dim === 'ferramenta') return { chave: sessao.ferramenta, rotulo: sessao.ferramentaRotulo };
  if (dim === 'instituicao') return { chave: sessao.instituicao, rotulo: sessao.instituicaoRotulo };
  return { chave: sessao.trafego, rotulo: rotuloTrafego(sessao.trafego) };
}

function agregar(sessoes, dim) {
  const grupos = new Map();
  let totalEventos = 0;
  let identificadas = 0;
  let comOrigem = 0;
  for (const sessao of sessoes) {
    totalEventos += sessao.eventos;
    if (sessao.identificada) identificadas += 1;
    if (sessao.comOrigem) comOrigem += 1;
    const alvo = dimDaSessao(sessao, dim);
    const chave = alvo.chave || SEM;
    const atual = grupos.get(chave) || {
      chave,
      rotulo: alvo.rotulo || chave,
      sessoes: 0,
      eventos: 0,
      identificadas: 0,
      ultima_em: null,
      amostra: [],
    };
    atual.sessoes += 1;
    atual.eventos += sessao.eventos;
    if (sessao.identificada) atual.identificadas += 1;
    if (!atual.ultima_em || (sessao.inicio_em && sessao.inicio_em > atual.ultima_em)) {
      atual.ultima_em = sessao.inicio_em;
    }
    atual.amostra.push({
      inicio_em: sessao.inicio_em,
      sistema: sessao.sistemaRotulo,
      canal: rotuloCanal(sessao.canal),
      ferramenta: sessao.ferramentaRotulo,
      instituicao: sessao.instituicaoRotulo,
      trafego: rotuloTrafego(sessao.trafego),
      eventos: sessao.eventos,
    });
    grupos.set(chave, atual);
  }
  const lista = [...grupos.values()].map((g) => {
    g.amostra.sort((a, b) => String(b.inicio_em || '').localeCompare(String(a.inicio_em || '')));
    g.amostra = g.amostra.slice(0, 5);
    return g;
  });
  lista.sort((a, b) => b.sessoes - a.sessoes || String(b.ultima_em || '').localeCompare(String(a.ultima_em || '')));
  return {
    total_sessoes: sessoes.length,
    total_eventos: totalEventos,
    identificadas,
    com_origem: comOrigem,
    grupos: lista,
  };
}

function sqlSessoes() {
  return `
    WITH sessoes AS (
      SELECT
        s.id_sessao,
        COALESCE(s.sessao_iniciada_em, s.criado_em) AS inicio_em,
        s.sistema_origem,
        COALESCE(NULLIF(btrim(s.channel_group), ''), 'desconhecido') AS canal,
        CASE
          WHEN s.instituicao_id IS NULL THEN '${SEM}'
          ELSE lower(s.instituicao_id::text)
        END AS instituicao,
        COALESCE(NULLIF(btrim(ident.nome), ''), NULLIF(btrim(s.instituicao_nome), '')) AS instituicao_nome,
        COALESCE(NULLIF(btrim(s.traffic_quality), ''), 'desconhecido') AS trafego,
        (
          (s.usuario_origem_ref IS NOT NULL AND btrim(s.usuario_origem_ref) <> '')
          OR s.id_usuario_origem IS NOT NULL
          OR s.instituicao_id IS NOT NULL
        ) AS identificada,
        (COALESCE(NULLIF(btrim(s.traffic_quality), ''), 'desconhecido') <> 'desconhecido') AS com_origem,
        o.nome AS sistema_nome
      FROM crm_sessoes s
      LEFT JOIN crm_origens o ON o.slug = s.sistema_origem
      LEFT JOIN crm_identidades ident
        ON ident.tipo = 'instituicao'
       AND ident.chave = s.instituicao_id::text
      WHERE COALESCE(s.sessao_iniciada_em, s.criado_em) >= $1::timestamptz
        AND COALESCE(s.sessao_iniciada_em, s.criado_em) < $2::timestamptz
        AND ($3::text IS NULL OR s.sistema_origem = $3)
        AND ($4::text IS NULL OR COALESCE(NULLIF(btrim(s.channel_group), ''), 'desconhecido') = $4)
        AND (
          $5::text IS NULL
          OR ($5 = '${SEM}' AND s.instituicao_id IS NULL)
          OR ($5 <> '${SEM}' AND lower(s.instituicao_id::text) = lower($5))
        )
        AND ($6::text IS NULL OR COALESCE(NULLIF(btrim(s.traffic_quality), ''), 'desconhecido') = $6)
        AND (
          $7::boolean
          OR (
            COALESCE(NULLIF(btrim(s.traffic_quality), ''), 'desconhecido') NOT IN ('interno', 'teste', 'robo_provavel')
            AND (${CATEGORIA_SESSAO_SQL}) NOT IN ('interno', 'teste')
          )
        )
    ),
    eventos AS (
      SELECT
        e.id_sessao,
        jsonb_agg(
          jsonb_build_object(
            'tipo_evento', e.tipo_evento,
            'url_pagina', e.url_pagina,
            'criado_em', e.criado_em
          )
          ORDER BY e.criado_em, e.id
        ) AS evs
      FROM crm_eventos e
      JOIN sessoes s ON s.id_sessao = e.id_sessao
      WHERE e.tipo_evento <> 'conta_snapshot'
      GROUP BY e.id_sessao
    )
    SELECT
      s.*,
      COALESCE(ev.evs, '[]'::jsonb) AS eventos
    FROM sessoes s
    LEFT JOIN eventos ev ON ev.id_sessao = s.id_sessao
  `;
}

function montarSessao(row) {
  const eventos = Array.isArray(row.eventos) ? row.eventos : [];
  const sistema = String(row.sistema_origem || '');
  const ferramenta = ferramentaDaSessao(eventos, sistema);
  const instituicao = String(row.instituicao || SEM);
  return {
    inicio_em: iso(row.inicio_em),
    sistema,
    sistemaRotulo: rotuloSistema(sistema, row.sistema_nome),
    canal: String(row.canal || 'desconhecido'),
    instituicao,
    instituicaoRotulo: instituicao === SEM ? 'Visitante não identificado' : (texto(row.instituicao_nome) || 'Conta sem nome'),
    trafego: String(row.trafego || 'desconhecido'),
    identificada: row.identificada === true,
    comOrigem: row.com_origem === true,
    eventos: eventos.length,
    ferramenta: ferramenta.chave,
    ferramentaRotulo: ferramenta.rotulo,
  };
}

/**
 * @param {{ crmSecretAuthorized: (req: import('express').Request) => boolean }} auth
 */
function registerCrmSessoesGruposRoutes(app, pool, auth) {
  const crmSecretAuthorized = auth && auth.crmSecretAuthorized;
  if (typeof crmSecretAuthorized !== 'function') {
    throw new Error('crm-sessoes-grupos: crmSecretAuthorized é obrigatório');
  }

  app.get('/api/crm/sessoes/grupos', async (req, res) => {
    if (!crmSecretAuthorized(req)) {
      return res.status(401).json({ ok: false, error: 'x-crm-secret inválido ou ausente' });
    }
    const dim = String(req.query.dim || 'sistema').trim().toLowerCase();
    if (!DIMS.has(dim)) {
      return res.status(400).json({
        ok: false,
        error: 'dim deve ser sistema, canal, ferramenta, instituicao ou trafego',
      });
    }
    const desdeParsed = parseIso(req.query.desde, 'desde');
    if (desdeParsed.error) return res.status(400).json({ ok: false, error: desdeParsed.error });
    const ateParsed = parseIso(req.query.ate, 'ate');
    if (ateParsed.error) return res.status(400).json({ ok: false, error: ateParsed.error });

    const agora = new Date();
    let ate = ateParsed.value || agora;
    if (ate.getTime() > agora.getTime()) ate = agora;
    const desde = desdeParsed.value || new Date(ate.getTime() - 7 * DIA_MS);
    if (desde.getTime() >= ate.getTime()) {
      return res.status(400).json({ ok: false, error: 'desde deve ser anterior a ate' });
    }
    if (ate.getTime() - desde.getTime() > MAX_DIAS * DIA_MS) {
      return res.status(400).json({ ok: false, error: 'período máximo é 366 dias' });
    }

    const ferramentaFiltro = texto(req.query.ferramenta);
    const params = [
      desde.toISOString(),
      ate.toISOString(),
      texto(req.query.sistema),
      texto(req.query.canal),
      texto(req.query.instituicao),
      texto(req.query.trafego),
      flagInterno(req.query.incluir_interno),
    ];

    try {
      try {
        await garantirIndiceInicio(pool);
      } catch (err) {
        console.warn('⚠️ [crm/sessoes/grupos] índice inicio:', err.message);
      }
      const found = await pool.query(sqlSessoes(), params);
      let sessoes = found.rows.map(montarSessao);
      if (ferramentaFiltro) sessoes = sessoes.filter((s) => s.ferramenta === ferramentaFiltro);
      const agregado = agregar(sessoes, dim);
      return res.json({
        ok: true,
        periodo: { desde: desde.toISOString(), ate: ate.toISOString() },
        dim,
        ...agregado,
      });
    } catch (err) {
      console.error('❌ [crm/sessoes/grupos]', err.message);
      return res.status(500).json({ ok: false, error: 'Falha ao agrupar sessões' });
    }
  });
}

module.exports = {
  registerCrmSessoesGruposRoutes,
  garantirIndiceInicio,
  ferramentaDaSessao,
  agregar,
};
