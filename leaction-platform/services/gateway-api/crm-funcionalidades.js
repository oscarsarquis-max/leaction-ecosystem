'use strict';

/**
 * Taxonomia de funcionalidades do Sponge (prompt 138).
 * Único arquivo a editar quando a classificação mudar.
 *
 * Cada evento cai em exatamente uma funcionalidade do mesmo sistema_origem.
 * tipo_evento conta_snapshot fica fora (filtrado antes).
 * O que não casar → chave `outros`.
 */

/** Intervalo máximo atribuído a uma ação. Acima disso = inatividade (não conta). */
const TETO_INATIVIDADE_MS = 10 * 60 * 1000;

const FUNCIONALIDADES = [
  // —— Inove4us ————————————————————————————————————————————————
  {
    chave: 'dia_a_dia',
    rotulo: 'Dia a Dia (aula diária)',
    sistema: 'inove4us',
    tipos: [
      'aula_*',
      'roteiro_*',
      'metodologia_aplicar',
      'conteudo_sugerido_gerar',
    ],
    paginas: ['/dia-a-dia', '/dashboard', '/execucao'],
  },
  {
    chave: 'desafio',
    rotulo: 'Desafio (Mesa, EduScrum)',
    sistema: 'inove4us',
    tipos: ['desafio_*', 'caminho_selecionar'],
    paginas: ['/desafio', '/desafios'],
  },
  {
    chave: 'wizard_ia',
    rotulo: 'Wizard / geração por IA',
    sistema: 'inove4us',
    tipos: ['wizard_gerar', 'plano_gerar', 'ia_fallback'],
    paginas: [],
  },
  {
    chave: 'kanban',
    rotulo: 'Kanban',
    sistema: 'inove4us',
    tipos: ['kanban_card_*'],
    paginas: [],
  },
  {
    chave: 'pei_aee',
    rotulo: 'PEI/AEE (professor)',
    sistema: 'inove4us',
    tipos: ['pei_aplicar'],
    paginas: [],
  },
  {
    chave: 'agenda',
    rotulo: 'Agenda',
    sistema: 'inove4us',
    tipos: ['agenda_evento_criar'],
    paginas: [],
  },
  {
    chave: 'creditos',
    rotulo: 'Créditos de IA',
    sistema: 'inove4us',
    tipos: ['credito_consumir'],
    paginas: [],
  },
  {
    chave: 'comercial',
    rotulo: 'Checkout/pagamento',
    sistema: 'inove4us',
    tipos: ['checkout_*', 'pagamento_*'],
    paginas: ['/planos', '/plans', '/pagamento'],
  },
  {
    chave: 'acesso',
    rotulo: 'Acesso/Home',
    sistema: 'inove4us',
    tipos: ['login_sucesso', 'convite_escola_aceitar'],
    paginas: ['/acesso', '/mesa', '/mesa-do-inovador', '/'],
  },
  {
    chave: 'treinamento',
    rotulo: 'Treinamento',
    sistema: 'inove4us',
    tipos: [],
    paginas: ['/treinamento'],
  },
  {
    chave: 'escola',
    rotulo: 'Escola',
    sistema: 'inove4us',
    tipos: [],
    paginas: ['/escola'],
  },
  {
    chave: 'instituicoes',
    rotulo: 'Instituições',
    sistema: 'inove4us',
    tipos: [],
    paginas: ['/instituicoes'],
  },
  {
    chave: 'site',
    rotulo: 'Site',
    sistema: 'inove4us',
    tipos: [],
    paginas: ['/site'],
  },
  // —— School ————————————————————————————————————————————————
  {
    chave: 'secretaria',
    rotulo: 'Secretaria',
    sistema: 'inove4us-school',
    tipos: [
      'turma_criar',
      'aluno_matricular',
      'professor_cadastrar',
      'professor_convidar',
      'convite_revogar',
      'alocacao_*',
    ],
    paginas: ['/secretaria'],
  },
  {
    chave: 'pei_aee_gestor',
    rotulo: 'PEI/AEE (editor pedagógico)',
    sistema: 'inove4us-school',
    tipos: ['aee_condicao_*', 'pei_criar', 'pei_atualizar', 'pei_assinar'],
    paginas: ['/editor-pedagogico'],
  },
  {
    chave: 'comunicados',
    rotulo: 'Comunicados',
    sistema: 'inove4us-school',
    tipos: ['comunicado_publicar'],
    paginas: [],
  },
  {
    chave: 'equipe',
    rotulo: 'Equipe/convites',
    sistema: 'inove4us-school',
    tipos: [],
    paginas: ['/equipe'],
  },
  {
    chave: 'comercial',
    rotulo: 'Checkout/licenças',
    sistema: 'inove4us-school',
    tipos: ['checkout_*', 'pagamento_*'],
    paginas: ['/market'],
  },
  {
    chave: 'acesso',
    rotulo: 'Acesso/Home',
    sistema: 'inove4us-school',
    tipos: ['login_sucesso', 'senha_alterar'],
    paginas: ['/acesso', '/'],
  },
  {
    chave: 'escola_gratuita',
    rotulo: 'Escola gratuita criada',
    sistema: 'inove4us-school',
    tipos: ['escola_gratuita_criada'],
    paginas: [],
  },
  // —— Loja de Pães (SPG1) — a página decide a funcionalidade; a ordem importa (1ª que casar).
  {
    chave: 'vitrine',
    rotulo: 'Vitrine',
    sistema: 'lojadepaes',
    tipos: ['fornada_escolher', 'data_solicitar'],
    paginas: ['/paes', '/'],
  },
  {
    chave: 'crie_seu_pao',
    rotulo: 'Crie seu pão',
    sistema: 'lojadepaes',
    tipos: ['criar_pao_*'],
    paginas: [],
  },
  {
    chave: 'pedido',
    rotulo: 'Carrinho e pedido',
    sistema: 'lojadepaes',
    tipos: ['carrinho_*', 'pedido_enviar', 'pedido_aceitar'],
    paginas: ['/pedido', '/solicitacao', '/acompanhar'],
  },
  {
    chave: 'financeiro',
    rotulo: 'Pagamento',
    sistema: 'lojadepaes',
    tipos: ['pagamento_registrar'],
    paginas: [],
  },
  {
    chave: 'fidelidade',
    rotulo: 'Fidelidade e entrada por código',
    sistema: 'lojadepaes',
    tipos: ['entrar_codigo_*', 'fidelidade_*'],
    paginas: [],
  },
  {
    chave: 'biblioteca',
    rotulo: 'Biblioteca e receitas',
    sistema: 'lojadepaes',
    tipos: [],
    paginas: ['/biblioteca', '/receitas'],
  },
  {
    chave: 'gigio',
    rotulo: 'Gigio',
    sistema: 'lojadepaes',
    tipos: ['gigio_*'],
    paginas: [],
  },
  {
    chave: 'combos',
    rotulo: 'Combos e parceiros',
    sistema: 'lojadepaes',
    tipos: [],
    paginas: ['/combo', '/parceiros'],
  },
  {
    chave: 'b2b',
    rotulo: 'B2B (quero ser parceiro)',
    sistema: 'lojadepaes',
    tipos: ['b2b_*'],
    paginas: ['/b2b'],
  },
  {
    chave: 'categoria',
    rotulo: 'Categoria',
    sistema: 'lojadepaes',
    tipos: [],
    paginas: ['*/c'],
  },
  {
    chave: 'produto',
    rotulo: 'Produto',
    sistema: 'lojadepaes',
    tipos: [],
    paginas: ['*/p'],
  },
  {
    chave: 'senha_cliente',
    rotulo: 'Esqueci a senha',
    sistema: 'lojadepaes',
    tipos: [],
    paginas: ['/customer/forgot'],
  },
  {
    chave: 'chave_acesso',
    rotulo: 'Chave de acesso',
    sistema: 'lojadepaes',
    tipos: [],
    paginas: ['/customer/accesskey'],
  },
  {
    chave: 'contato',
    rotulo: 'Fale conosco',
    sistema: 'lojadepaes',
    tipos: [],
    paginas: ['/fale-conosco'],
  },
  // —— Recipes (Gestão, gestao.lojadepaes.com.br) — SPG1-C: telas (tela_*) e ações dentro do sistema.
  {
    chave: 'hoje',
    rotulo: 'Hoje (painel)',
    sistema: 'recipes',
    tipos: ['tela_hoje'],
    paginas: [],
  },
  {
    chave: 'entradas',
    rotulo: 'Entradas de estoque',
    sistema: 'recipes',
    tipos: ['tela_entradas', 'entrada_*'],
    paginas: [],
  },
  {
    chave: 'ingredientes',
    rotulo: 'Ingredientes',
    sistema: 'recipes',
    tipos: ['tela_ingredientes', 'ingrediente_*'],
    paginas: [],
  },
  {
    chave: 'produtos',
    rotulo: 'Produtos',
    sistema: 'recipes',
    tipos: ['tela_produtos', 'produto_*'],
    paginas: [],
  },
  {
    chave: 'receitas',
    rotulo: 'Receitas',
    sistema: 'recipes',
    tipos: ['tela_receitas', 'receita_*'],
    paginas: ['/receitas', '/gestao/receitas'],
  },
  {
    chave: 'gigio',
    rotulo: 'Gigio (sugestões na receita)',
    sistema: 'recipes',
    tipos: ['gigio_*'],
    paginas: [],
  },
  {
    chave: 'producao',
    rotulo: 'Produção',
    sistema: 'recipes',
    tipos: ['tela_producao', 'producao_*'],
    paginas: [],
  },
  {
    chave: 'custos',
    rotulo: 'Custos e preço',
    sistema: 'recipes',
    tipos: ['tela_custos'],
    paginas: [],
  },
  {
    chave: 'configuracoes',
    rotulo: 'Configurações (padrões, locais, usuários)',
    sistema: 'recipes',
    tipos: ['tela_configuracoes'],
    paginas: [],
  },
  {
    chave: 'comercial',
    rotulo: 'Checkout/pagamento',
    sistema: 'recipes',
    tipos: ['checkout_*', 'pagamento_*', 'tela_plano'],
    paginas: ['/plano', '/gestao/plano'],
  },
  {
    chave: 'acesso',
    rotulo: 'Acesso/Cadastro',
    sistema: 'recipes',
    tipos: ['cadastro_*', 'login_sucesso'],
    paginas: ['/cadastro', '/login', '/'],
  },
  // —— LePain · Bread & Sense (SPG1) — mais específicas primeiro: /pt casa com /pt/qualquer-coisa.
  {
    chave: 'insights',
    rotulo: 'Insights (ensaios)',
    sistema: 'lepain',
    tipos: [],
    paginas: ['/pt/insights', '/en/insights'],
  },
  {
    chave: 'right_now',
    rotulo: 'Right Now e enquete',
    sistema: 'lepain',
    tipos: ['rn_quero', 'enquete_votar', 'compartilhar'],
    paginas: ['/pt/right-now', '/en/right-now'],
  },
  {
    chave: 'saidas',
    rotulo: 'Ida à Loja, ao Recipes e às redes',
    sistema: 'lepain',
    tipos: ['cta_*'],
    paginas: [],
  },
  {
    chave: 'inicio',
    rotulo: 'Capa do blog',
    sistema: 'lepain',
    tipos: [],
    paginas: ['/pt', '/en', '/'],
  },
  // —— Central do Padeiro (SPG1) — portal de uma página: o clique diz para onde a pessoa foi.
  {
    chave: 'visita',
    rotulo: 'Visita ao portal',
    sistema: 'centraldopadeiro',
    tipos: [],
    paginas: ['/'],
  },
  {
    chave: 'recipes',
    rotulo: 'Ida ao Recipes (cadastro e planos)',
    sistema: 'centraldopadeiro',
    tipos: ['cta_recipes'],
    paginas: [],
  },
  {
    chave: 'loja',
    rotulo: 'Ida à Loja de Pães',
    sistema: 'centraldopadeiro',
    tipos: ['cta_loja'],
    paginas: [],
  },
  {
    chave: 'lepain',
    rotulo: 'Ida ao LePain',
    sistema: 'centraldopadeiro',
    tipos: ['cta_lepain'],
    paginas: [],
  },
  {
    chave: 'parceiros',
    rotulo: 'Quero ser parceiro',
    sistema: 'centraldopadeiro',
    tipos: ['cta_parceiro'],
    paginas: [],
  },
  {
    chave: 'gigio',
    rotulo: 'Gigio (perguntas comerciais)',
    sistema: 'centraldopadeiro',
    tipos: ['gigio_*'],
    paginas: [],
  },
  {
    chave: 'contato',
    rotulo: 'WhatsApp e redes',
    sistema: 'centraldopadeiro',
    tipos: ['cta_whatsapp', 'cta_instagram', 'cta_externo'],
    paginas: [],
  },
];

FUNCIONALIDADES.push(
  ...FUNCIONALIDADES.filter((item) => item.sistema === 'recipes').map((item) => ({
    ...item,
    sistema: 'recipo',
    tipos: item.tipos.slice(),
    paginas: item.paginas.slice(),
  })),
);

const OUTROS = {
  chave: 'outros',
  rotulo: 'Não mapeado',
  sistema: null,
};

function tipoCasa(tipo, regra) {
  const t = String(tipo || '').toLowerCase();
  const r = String(regra || '').toLowerCase();
  if (!t || !r) return false;
  if (r.endsWith('*')) return t.startsWith(r.slice(0, -1));
  return t === r;
}

function normalizarPath(url) {
  let raw = String(url || '').trim();
  if (!raw) return '';
  if (/^https?:\/\//i.test(raw)) {
    try {
      raw = new URL(raw).pathname || '/';
    } catch {
      /* keep raw */
    }
  }
  let path = raw.split('?')[0].split('#')[0].toLowerCase();
  if (!path.startsWith('/')) path = `/${path}`;
  if (path.length > 1 && path.endsWith('/')) path = path.slice(0, -1);
  return path || '/';
}

function paginaCasa(path, padrao) {
  const p = String(path || '');
  let pat = String(padrao || '').toLowerCase();
  if (!p || !pat) return false;
  // Sufixo: `*/c` categoria e `*/p` produto da Loja.
  if (pat.startsWith('*/')) {
    const sufixo = pat.slice(1);
    return sufixo.length > 1 && p.endsWith(sufixo);
  }
  if (pat.length > 1 && pat.endsWith('/')) pat = pat.slice(0, -1);
  if (pat === '/') return p === '/';
  return p === pat || p.startsWith(`${pat}/`);
}

function catalogoDoSistema(sistema) {
  const s = String(sistema || '');
  return FUNCIONALIDADES.filter((f) => f.sistema === s);
}

/**
 * @returns {{ chave: string, rotulo: string, sistema: string|null, mapeado: boolean }}
 */
function classificarEvento(row) {
  const tipo = String(row.tipo_evento || '').toLowerCase();
  if (tipo === 'conta_snapshot') {
    return { chave: null, rotulo: null, sistema: null, mapeado: false, excluido: true };
  }
  const sistema = String(row.sistema_origem || '');
  const catalogo = catalogoDoSistema(sistema);
  if (tipo && tipo !== 'pageview') {
    for (const feat of catalogo) {
      if ((feat.tipos || []).some((regra) => tipoCasa(tipo, regra))) {
        return {
          chave: feat.chave,
          rotulo: feat.rotulo,
          sistema: feat.sistema,
          mapeado: true,
        };
      }
    }
  }
  if (tipo === 'pageview') {
    for (const feat of catalogo) {
      if ((feat.tipos || []).some((regra) => regra === 'pageview')) {
        return {
          chave: feat.chave,
          rotulo: feat.rotulo,
          sistema: feat.sistema,
          mapeado: true,
        };
      }
    }
  }
  if (tipo === 'pageview' || !tipo) {
    const path = normalizarPath(row.url_pagina);
    for (const feat of catalogo) {
      if ((feat.paginas || []).some((pat) => paginaCasa(path, pat))) {
        return {
          chave: feat.chave,
          rotulo: feat.rotulo,
          sistema: feat.sistema,
          mapeado: true,
        };
      }
    }
  }
  return {
    chave: OUTROS.chave,
    rotulo: OUTROS.rotulo,
    sistema: sistema || null,
    mapeado: false,
  };
}

/** Definição da taxonomia para o evento, com as propriedades obrigatórias se houver. */
function definicaoDoEvento(row) {
  const tipo = String(row.tipo_evento || '').toLowerCase();
  if (tipo === 'conta_snapshot') {
    return { excluido: true, mapeado: false, obrigatorios: [], chave: null };
  }
  const catalogo = catalogoDoSistema(row.sistema_origem);
  if (tipo && tipo !== 'pageview') {
    for (const feat of catalogo) {
      if ((feat.tipos || []).some((regra) => tipoCasa(tipo, regra))) {
        return {
          excluido: false,
          mapeado: true,
          obrigatorios: feat.obrigatorios || [],
          chave: feat.chave,
        };
      }
    }
  }
  const cls = classificarEvento(row);
  if (cls.excluido) return { excluido: true, mapeado: false, obrigatorios: [], chave: null };
  if (!cls.mapeado) return { excluido: false, mapeado: false, obrigatorios: [], chave: cls.chave };
  const feat = catalogo.find((item) => item.chave === cls.chave);
  return {
    excluido: false,
    mapeado: true,
    obrigatorios: (feat && feat.obrigatorios) || [],
    chave: cls.chave,
  };
}

function validarDadosEvento(definicao, dados) {
  if (!definicao || definicao.excluido || !definicao.mapeado) {
    return { schema_valid: null, ingestion_error: null };
  }
  const obj = dados && typeof dados === 'object' && !Array.isArray(dados) ? dados : {};
  const faltando = (definicao.obrigatorios || []).filter((campo) => {
    const valor = obj[campo];
    return valor == null || valor === '';
  });
  if (faltando.length) {
    return {
      schema_valid: false,
      ingestion_error: `falta propriedade obrigatória: ${faltando.join(', ')}`,
    };
  }
  return { schema_valid: true, ingestion_error: null };
}

function roundPct(part, total) {
  const p = Number(part) || 0;
  const t = Number(total) || 0;
  if (t <= 0) return 0;
  return Math.round((p / t) * 1000) / 10;
}

/** Ajusta décimos para a soma fechar em 100.0 (maior resto). */
function pctsFecham100(parts, total) {
  const n = parts.length;
  if (n === 0 || !total || total <= 0) return parts.map(() => 0);
  const exact = parts.map((p) => (Number(p) / total) * 100);
  const tenths = exact.map((x) => Math.floor(x * 10 + 1e-9));
  let used = tenths.reduce((a, b) => a + b, 0);
  let rem = 1000 - used;
  const order = exact
    .map((x, i) => ({ i, frac: x * 10 - tenths[i], val: Number(parts[i]) }))
    .filter((x) => x.val > 0)
    .sort((a, b) => b.frac - a.frac || b.val - a.val);
  let k = 0;
  while (rem > 0 && order.length) {
    tenths[order[k % order.length].i] += 1;
    rem -= 1;
    k += 1;
  }
  while (rem < 0 && order.length) {
    const idx = order[(order.length + rem) % order.length].i;
    if (tenths[idx] > 0) {
      tenths[idx] -= 1;
      rem += 1;
    } else {
      break;
    }
  }
  return tenths.map((t) => t / 10);
}

function pessoaKey(ref) {
  const r = String(ref || '').trim();
  return r || null;
}

function featureKey(chave, sistema) {
  return `${chave}\u0000${sistema || ''}`;
}

function emptyBucket(meta) {
  return {
    chave: meta.chave,
    rotulo: meta.rotulo,
    sistema: meta.sistema,
    eventos: 0,
    pessoas: new Set(),
    sessoes: new Set(),
    tempo_s: 0,
  };
}

function shapeBucket(bucket, totais) {
  const eventos = bucket.eventos;
  const pessoas = bucket.pessoas.size;
  const sessoes = bucket.sessoes.size;
  const tempoS = Math.round(bucket.tempo_s * 10) / 10;
  return {
    chave: bucket.chave,
    rotulo: bucket.rotulo,
    sistema: bucket.sistema,
    eventos,
    pct_eventos: roundPct(eventos, totais.eventos),
    pessoas,
    pct_pessoas: roundPct(pessoas, totais.pessoas),
    sessoes,
    pct_sessoes: roundPct(sessoes, totais.sessoes),
    tempo_s: tempoS,
    pct_tempo: roundPct(tempoS, totais.tempo_s),
    tempo_medio_por_sessao_s:
      sessoes > 0 ? Math.round((tempoS / sessoes) * 10) / 10 : 0,
  };
}

/**
 * @param {Array<{id_sessao:string, sistema_origem:string, usuario_origem_ref?:string|null, tipo_evento:string, url_pagina?:string, criado_em: Date|string}>} events
 * @param {{ agruparDia?: boolean, topOutros?: number }} [opts]
 */
function computeUso(events, opts) {
  const agruparDia = Boolean(opts && opts.agruparDia);
  const topOutros = (opts && opts.topOutros) || 12;
  const mapped = new Map();
  const outros = emptyBucket(OUTROS);
  outros.tipos = new Map();
  outros.paginas = new Map();
  const bySessao = new Map();
  const serieMap = new Map();

  const classified = [];
  for (const row of events) {
    const cls = classificarEvento(row);
    if (cls.excluido) continue;
    classified.push({ row, cls });
  }

  for (const { row, cls } of classified) {
    const sessao = String(row.id_sessao);
    const pessoa = pessoaKey(row.usuario_origem_ref);
    let bucket;
    if (cls.mapeado) {
      const k = featureKey(cls.chave, cls.sistema);
      if (!mapped.has(k)) {
        mapped.set(k, emptyBucket(cls));
      }
      bucket = mapped.get(k);
    } else {
      bucket = outros;
      const tipo = String(row.tipo_evento || 'pageview');
      outros.tipos.set(tipo, (outros.tipos.get(tipo) || 0) + 1);
      const path = normalizarPath(row.url_pagina) || '(sem página)';
      outros.paginas.set(path, (outros.paginas.get(path) || 0) + 1);
    }
    bucket.eventos += 1;
    bucket.sessoes.add(sessao);
    if (pessoa) bucket.pessoas.add(pessoa);

    if (!bySessao.has(sessao)) bySessao.set(sessao, []);
    bySessao.get(sessao).push({ row, cls, bucket });

    if (agruparDia) {
      const stamp = row.criado_em instanceof Date ? row.criado_em : new Date(row.criado_em);
      const day = Number.isNaN(stamp.getTime())
        ? 'unknown'
        : stamp.toLocaleDateString('en-CA', { timeZone: 'America/Sao_Paulo' });
      const sk = `${day}\u0000${cls.chave}\u0000${cls.sistema || ''}`;
      if (!serieMap.has(sk)) {
        serieMap.set(sk, {
          data: day,
          chave: cls.chave,
          rotulo: cls.rotulo,
          sistema: cls.sistema,
          eventos: 0,
          pessoas: new Set(),
        });
      }
      const s = serieMap.get(sk);
      s.eventos += 1;
      if (pessoa) s.pessoas.add(pessoa);
    }
  }

  for (const list of bySessao.values()) {
    list.sort((a, b) => {
      const ta = new Date(a.row.criado_em).getTime();
      const tb = new Date(b.row.criado_em).getTime();
      if (ta !== tb) return ta - tb;
      return Number(a.row.id || 0) - Number(b.row.id || 0);
    });
    for (let i = 0; i < list.length - 1; i += 1) {
      const t0 = new Date(list[i].row.criado_em).getTime();
      const t1 = new Date(list[i + 1].row.criado_em).getTime();
      const dt = t1 - t0;
      if (dt > 0 && dt <= TETO_INATIVIDADE_MS) {
        list[i].bucket.tempo_s += dt / 1000;
      }
    }
  }

  const pessoasRecorte = new Set();
  const sessoesRecorte = new Set();
  let eventosRecorte = 0;
  for (const { row } of classified) {
    eventosRecorte += 1;
    sessoesRecorte.add(String(row.id_sessao));
    const pessoa = pessoaKey(row.usuario_origem_ref);
    if (pessoa) pessoasRecorte.add(pessoa);
  }

  let tempoTotal = 0;
  for (const b of mapped.values()) tempoTotal += b.tempo_s;
  tempoTotal += outros.tempo_s;

  const totais = {
    eventos: eventosRecorte,
    pessoas: pessoasRecorte.size,
    sessoes: sessoesRecorte.size,
    tempo_s: Math.round(tempoTotal * 10) / 10,
  };

  const funcionalidades = [...mapped.values()]
    .map((b) => shapeBucket(b, totais))
    .sort(
      (a, b) =>
        b.pct_tempo - a.pct_tempo ||
        b.eventos - a.eventos ||
        a.rotulo.localeCompare(b.rotulo, 'pt-BR')
    );

  const topList = (mapa) =>
    [...mapa.entries()]
      .sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])))
      .slice(0, topOutros)
      .map(([valor, count]) => ({ valor, count }));

  const outrosShaped = shapeBucket(outros, totais);
  const mixEventos = [...funcionalidades.map((f) => f.eventos), outrosShaped.eventos];
  const mixTempo = [...funcionalidades.map((f) => f.tempo_s), outrosShaped.tempo_s];
  const pctEv = pctsFecham100(mixEventos, totais.eventos);
  const pctTm = pctsFecham100(mixTempo, totais.tempo_s);
  funcionalidades.forEach((f, i) => {
    f.pct_eventos = pctEv[i];
    f.pct_tempo = pctTm[i];
  });
  outrosShaped.pct_eventos = pctEv[pctEv.length - 1];
  outrosShaped.pct_tempo = pctTm[pctTm.length - 1];
  funcionalidades.sort(
    (a, b) =>
      b.pct_tempo - a.pct_tempo ||
      b.eventos - a.eventos ||
      a.rotulo.localeCompare(b.rotulo, 'pt-BR')
  );

  const outrosOut = {
    ...outrosShaped,
    tipos_frequentes: topList(outros.tipos).map((x) => ({
      tipo_evento: x.valor,
      count: x.count,
    })),
    paginas_frequentes: topList(outros.paginas).map((x) => ({
      url: x.valor,
      count: x.count,
    })),
  };

  const result = { totais, funcionalidades, outros: outrosOut };
  if (agruparDia) {
    result.serie = [...serieMap.values()]
      .map((s) => ({
        data: s.data,
        chave: s.chave,
        rotulo: s.rotulo,
        sistema: s.sistema,
        eventos: s.eventos,
        pessoas: s.pessoas.size,
      }))
      .sort(
        (a, b) =>
          a.data.localeCompare(b.data) ||
          a.chave.localeCompare(b.chave) ||
          String(a.sistema || '').localeCompare(String(b.sistema || ''))
      );
  }
  return result;
}

/**
 * Páginas cujas ações caem em `outros` no uso. Rota sem query string.
 * @param {Array<{sistema_origem?:string, tipo_evento?:string, url_pagina?:string, criado_em?: Date|string}>} eventos
 * @param {number} [limite]
 */
function paginasSemClassificacao(eventos, limite) {
  const topo = Number.isInteger(limite) && limite > 0 ? limite : 30;
  const mapa = new Map();
  for (const row of eventos || []) {
    const cls = classificarEvento(row);
    if (cls.excluido || cls.mapeado || cls.chave !== OUTROS.chave) continue;
    const sistema = String(row.sistema_origem || '');
    const pagina = normalizarPath(row.url_pagina) || '(sem página)';
    const key = `${sistema}\u0000${pagina}`;
    const stamp = row.criado_em instanceof Date ? row.criado_em : new Date(row.criado_em);
    const ms = Number.isNaN(stamp.getTime()) ? 0 : stamp.getTime();
    const atual = mapa.get(key) || { sistema, pagina, eventos: 0, ultima_ms: 0 };
    atual.eventos += 1;
    if (ms >= atual.ultima_ms) atual.ultima_ms = ms;
    mapa.set(key, atual);
  }
  return [...mapa.values()]
    .sort((a, b) => b.eventos - a.eventos || b.ultima_ms - a.ultima_ms || a.pagina.localeCompare(b.pagina))
    .slice(0, topo)
    .map((item) => ({
      sistema: item.sistema,
      pagina: item.pagina,
      eventos: item.eventos,
      ultima_em: item.ultima_ms ? new Date(item.ultima_ms).toISOString() : null,
    }));
}

module.exports = {
  TETO_INATIVIDADE_MS,
  FUNCIONALIDADES,
  OUTROS,
  classificarEvento,
  definicaoDoEvento,
  validarDadosEvento,
  computeUso,
  normalizarPath,
  paginasSemClassificacao,
};
