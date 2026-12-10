'use client';

import axios, { type AxiosInstance } from 'axios';
import { getHubApiBase } from '@/lib/hub-api';

export type AdminApp = {
  app_id: string;
  name: string;
  webhook_url: string | null;
  return_origins: string[];
  active: boolean;
  created_at?: string;
  has_secret: boolean;
  secret_hint: string | null;
};

export type CatalogPlanType = 'plan' | 'credit_pack' | 'addon' | 'seat';

export type CatalogPlan = {
  id: string;
  app_id: string;
  name: string;
  type: CatalogPlanType;
  sku: string;
  price: number;
  currency: string;
  features: unknown;
  meta_json: Record<string, unknown>;
  active: boolean;
  created_at?: string;
  updated_at?: string;
};

export type PlanUpsertBody = {
  app_id?: string;
  name: string;
  type: CatalogPlanType;
  sku: string;
  price: number;
  currency?: string;
  features?: unknown[];
  meta_json?: Record<string, unknown>;
  active?: boolean;
};

function createAdminClient(token: string): AxiosInstance {
  return axios.create({
    baseURL: getHubApiBase(),
    timeout: 20000,
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
  });
}

export async function fetchAdminApps(token: string): Promise<AdminApp[]> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ apps: AdminApp[] }>('/admin/apps');
  return Array.isArray(data?.apps) ? data.apps : [];
}

export async function updateAdminApp(
  token: string,
  appId: string,
  body: Partial<{ name: string; active: boolean; webhook_url: string | null }>
): Promise<AdminApp> {
  const client = createAdminClient(token);
  const { data } = await client.put<{ app: AdminApp }>(
    `/admin/apps/${encodeURIComponent(appId)}`,
    body
  );
  return data.app;
}

export async function fetchAdminPlans(
  token: string,
  appId: string
): Promise<CatalogPlan[]> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ plans: CatalogPlan[] }>('/admin/plans', {
    params: { app_id: appId },
  });
  return Array.isArray(data?.plans) ? data.plans : [];
}

export async function createAdminPlan(
  token: string,
  body: PlanUpsertBody & { app_id: string }
): Promise<CatalogPlan> {
  const client = createAdminClient(token);
  const { data } = await client.post<{ plan: CatalogPlan }>('/admin/plans', body);
  return data.plan;
}

export async function updateAdminPlan(
  token: string,
  planId: string,
  body: PlanUpsertBody
): Promise<CatalogPlan> {
  const client = createAdminClient(token);
  const { data } = await client.put<{ plan: CatalogPlan }>(
    `/admin/plans/${encodeURIComponent(planId)}`,
    body
  );
  return data.plan;
}

export type InjectCreditsBody = {
  app_id: string;
  subject_id: string;
  amount: number;
  reason: string;
};

export type InjectCreditsResult = {
  success?: boolean;
  message?: string;
  app_id: string;
  subject_id: string;
  credits_added: number;
  credits_balance?: number;
  reason: string;
  idempotency_key?: string;
  event_type?: string;
};

export async function injectAdminCredits(
  token: string,
  body: InjectCreditsBody
): Promise<InjectCreditsResult> {
  const client = createAdminClient(token);
  const { data } = await client.post<InjectCreditsResult>(
    '/admin/credits/inject',
    body
  );
  return data;
}

export type AdminPayment = {
  id: string;
  status: string;
  payment_status?: string | null;
  created_at: string;
  paid_at?: string | null;
  gateway_reference?: string | null;
  payer_email?: string | null;
  product_name?: string | null;
  product_sku?: string | null;
  product_type?: string | null;
  app_id?: string | null;
  subject_id?: string | null;
  plan_name?: string | null;
  plan_sku?: string | null;
  amount?: number | null;
  charged_amount_cents?: number | null;
  paid_amount_cents?: number | null;
  paid_amount_absent?: boolean;
  currency?: string | null;
  method?: string | null;
  provider_status?: string | null;
  contract_id?: string | null;
  contract_status?: string | null;
  latest_notice?: string | null;
};

export type AdminPaymentCounts = {
  total: number;
  pending: number;
  paid: number;
  other: number;
};

export type AdminPaymentStatPoint = {
  day: string;
  plan_name: string;
  app_id: string;
  orders_total: number;
  orders_paid: number;
  orders_pending: number;
  charged_amount_cents?: number | null;
  charged_missing?: number;
  paid_amount_cents?: number | null;
  revenue?: number;
};

export async function fetchAdminPayments(
  token: string,
  params?: {
    status?: string;
    app_id?: string;
    limit?: number;
    include_test?: boolean;
  }
): Promise<{ payments: AdminPayment[]; counts: AdminPaymentCounts }> {
  const client = createAdminClient(token);
  const { data } = await client.get<{
    payments: AdminPayment[];
    counts: AdminPaymentCounts;
  }>('/admin/payments', {
    params: {
      status: params?.status,
      app_id: params?.app_id,
      limit: params?.limit,
      ...(params?.include_test ? { include_test: '1' } : {}),
    },
  });
  return {
    payments: Array.isArray(data?.payments) ? data.payments : [],
    counts: data?.counts || { total: 0, pending: 0, paid: 0, other: 0 },
  };
}

export async function fetchAdminPaymentStats(
  token: string,
  params?: { days?: number; app_id?: string; include_test?: boolean }
): Promise<AdminPaymentStatPoint[]> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ series: AdminPaymentStatPoint[] }>(
    '/admin/payments/stats',
    {
      params: {
        days: params?.days,
        app_id: params?.app_id,
        ...(params?.include_test ? { include_test: '1' } : {}),
      },
    }
  );
  return Array.isArray(data?.series) ? data.series : [];
}

export async function postAdminPaymentNotice(
  token: string,
  orderId: string,
  body: { message: string; status_label?: string }
): Promise<{ success?: boolean; notice?: { id: string } }> {
  const client = createAdminClient(token);
  const { data } = await client.post(
    `/admin/payments/${encodeURIComponent(orderId)}/notice`,
    body
  );
  return data;
}

export function planTypeLabel(type: string): string {
  switch (type) {
    case 'plan':
      return 'Assinatura mensal';
    case 'credit_pack':
      return 'Pacote de créditos';
    case 'addon':
      return 'Complemento';
    case 'seat':
      return 'Licença (vaga)';
    default:
      return type;
  }
}

export function formatBrl(price: number, currency = 'BRL'): string {
  try {
    return new Intl.NumberFormat('pt-BR', {
      style: 'currency',
      currency: currency || 'BRL',
    }).format(Number(price) || 0);
  } catch {
    return `R$ ${Number(price || 0).toFixed(2)}`;
  }
}

export type CmsSistemaDestino =
  | 'hub-publico'
  | 'actionhub'
  | 'inove4us'
  | 'paneldx'
  | 'todos'
  | 'lepain'
  | 'comercial_publico';
export type CmsPostStatus = 'rascunho' | 'publicado';
export type CmsSecao = 'insights' | 'right_now';
export type CmsIdioma = 'pt' | 'en';
export type CmsSentido = 'olhar' | 'toque' | 'aroma' | 'sabor' | 'som' | 'memoria';
export type CmsRightNowTipo = 'promocao' | 'evento' | 'noticia' | 'curiosidade' | 'parceiro';

export type CmsPost = {
  id: number;
  slug: string;
  titulo: string;
  resumo: string | null;
  conteudo_html: string | null;
  imagem_capa: string | null;
  sistema_destino: CmsSistemaDestino | string;
  status: CmsPostStatus | string;
  publicado_em: string | null;
  criado_em: string;
  secao?: CmsSecao | null;
  idioma?: CmsIdioma | null;
  grupo_id?: number | null;
  sentidos?: CmsSentido[] | null;
  resumo_instagram?: string | null;
  right_now_tipo?: CmsRightNowTipo | null;
  data_evento?: string | null;
  valido_ate?: string | null;
  instagram_url?: string | null;
  atualizado_em?: string | null;
  link_url?: string | null;
  fonte?: string | null;
  origem?: 'manual' | 'auto' | string | null;
  sugestao_expira_em?: string | null;
  trecho_base?: string | null;
  data_materia?: string | null;
  quero_count?: number;
};

export type CmsPostUpsertBody = {
  titulo: string;
  slug?: string;
  resumo?: string;
  conteudo_html?: string;
  imagem_capa?: string | null;
  sistema_destino: CmsSistemaDestino | string;
  status: CmsPostStatus | string;
  secao?: CmsSecao | null;
  idioma?: CmsIdioma | null;
  grupo_id?: number | null;
  sentidos?: CmsSentido[] | null;
  resumo_instagram?: string | null;
  right_now_tipo?: CmsRightNowTipo | null;
  data_evento?: string | null;
  valido_ate?: string | null;
  instagram_url?: string | null;
  link_url?: string | null;
  fonte?: string | null;
};

export async function fetchCmsPostsAdmin(token: string): Promise<CmsPost[]> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ posts: CmsPost[] }>('/api/cms/posts/admin');
  return Array.isArray(data?.posts) ? data.posts : [];
}

export async function fetchCmsPostAdmin(token: string, id: number): Promise<CmsPost> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ post: CmsPost }>(
    `/api/cms/posts/admin/${encodeURIComponent(String(id))}`
  );
  return data.post;
}

export async function createCmsPost(
  token: string,
  body: CmsPostUpsertBody
): Promise<CmsPost> {
  const client = createAdminClient(token);
  const { data } = await client.post<{ post: CmsPost }>('/api/cms/posts', body);
  return data.post;
}

export async function updateCmsPost(
  token: string,
  id: number,
  body: CmsPostUpsertBody
): Promise<CmsPost> {
  const client = createAdminClient(token);
  const { data } = await client.put<{ post: CmsPost }>(
    `/api/cms/posts/${encodeURIComponent(String(id))}`,
    body
  );
  return data.post;
}

export type CmsEnqueteOpcao = {
  id: string;
  pt: string;
  en: string;
  detalhe_pt?: string;
  detalhe_en?: string;
  produto_id?: string;
  produto_nome?: string;
  produto_url?: string;
  pct?: number;
};

export type CmsEnquete = {
  id: number;
  pergunta_pt: string;
  pergunta_en: string;
  opcoes: CmsEnqueteOpcao[];
  abre_em: string;
  fecha_em: string;
  status: 'rascunho' | 'publicada' | 'sugerida' | 'encerrada' | string;
  fornada_post_id?: number | null;
  encerrada_em?: string | null;
  resultado?: { id: string; pct: number }[];
  total?: number;
};

export type CmsEnqueteBody = {
  pergunta_pt: string;
  pergunta_en: string;
  opcoes: {
    id: string;
    pt: string;
    en: string;
    detalhe_pt?: string;
    detalhe_en?: string;
    produto_id?: string;
    produto_nome?: string;
    produto_url?: string;
  }[];
  abre_em: string;
  fecha_em: string;
  status: 'rascunho' | 'publicada' | 'sugerida' | 'encerrada';
};

export async function fetchCmsEnquetes(token: string): Promise<CmsEnquete[]> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ enquetes: CmsEnquete[] }>('/api/cms/enquetes/admin');
  return Array.isArray(data?.enquetes) ? data.enquetes : [];
}

export async function saveCmsEnquete(
  token: string,
  body: CmsEnqueteBody,
  id?: number
): Promise<number> {
  const client = createAdminClient(token);
  if (id) {
    await client.put(`/api/cms/enquetes/${encodeURIComponent(String(id))}`, body);
    return id;
  }
  const { data } = await client.post<{ id: number }>('/api/cms/enquetes', body);
  return data.id;
}

export async function sugerirCmsEnquete(token: string): Promise<number> {
  const client = createAdminClient(token);
  const { data } = await client.post<{ id: number }>('/api/cms/enquetes/sugerir');
  return data.id;
}

export async function publicarCmsEnquete(token: string, id: number): Promise<void> {
  const client = createAdminClient(token);
  await client.post(`/api/cms/enquetes/${encodeURIComponent(String(id))}/publicar`);
}

export type CmsReceitaRevisao = {
  correcoes_pt?: string[] | Record<string, string>;
  alerta_dado_pessoal?: boolean;
  alerta_motivo?: string;
  en?: {
    titulo?: string;
    historia?: string;
    ingredientes?: string;
    preparo?: string;
    dica?: string;
    tempo?: string;
    rendimento?: string;
    nivel?: string;
  };
  dica?: string;
  tempo?: string;
  rendimento?: string;
  nivel?: string;
  erro?: string;
};

export type CmsReceita = {
  id: number;
  nome: string;
  cidade: string;
  instagram?: string | null;
  telefone_mascarado?: string | null;
  tem_telefone?: boolean;
  titulo: string;
  historia: string;
  ingredientes: string;
  preparo: string;
  foto_url?: string | null;
  idioma: string;
  consentimento?: boolean;
  status: 'recebida' | 'publicada' | 'recusada' | string;
  cliente_loja?: boolean;
  ponto_creditado_em?: string | null;
  revisao?: CmsReceitaRevisao | null;
  post_grupo_id?: number | null;
  criado_em?: string | null;
  decidido_em?: string | null;
};

export async function fetchCmsReceitas(token: string): Promise<CmsReceita[]> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ receitas: CmsReceita[] }>('/api/cms/receitas');
  return Array.isArray(data?.receitas) ? data.receitas : [];
}

export async function publicarCmsReceita(token: string, id: number): Promise<void> {
  const client = createAdminClient(token);
  await client.post(`/api/cms/receitas/${encodeURIComponent(String(id))}/publicar`, {});
}

export async function recusarCmsReceita(token: string, id: number): Promise<void> {
  const client = createAdminClient(token);
  await client.post(`/api/cms/receitas/${encodeURIComponent(String(id))}/recusar`, {});
}

export async function fetchCmsReceitaWhatsapp(
  token: string,
  id: number,
  tipo: 'ajuste' | 'publicou'
): Promise<string> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ url: string }>(
    `/api/cms/receitas/${encodeURIComponent(String(id))}/whatsapp?tipo=${encodeURIComponent(tipo)}`
  );
  return data.url;
}

export type CmsSugestaoPair = {
  grupo_id: number;
  tipo?: string | null;
  fonte?: string | null;
  link_url?: string | null;
  trecho_base?: string | null;
  data_materia?: string | null;
  data_evento?: string | null;
  sentidos?: string[];
  sugestao_expira_em?: string | null;
  criado_em?: string | null;
  pt: { id: number; slug: string; titulo: string; resumo: string | null; conteudo_html: string | null };
  en: { id: number; slug: string; titulo: string; resumo: string | null; conteudo_html: string | null } | null;
};

export type CmsSugestaoPublishBody = {
  titulo_pt: string;
  resumo_pt: string;
  markdown_pt: string;
  titulo_en: string;
  resumo_en: string;
  markdown_en: string;
  link_url?: string;
  ignorar_link?: boolean;
};

export type CmsSugestoesGrupoDia = {
  data: string;
  hoje: boolean;
  total: number;
  grupo_ids: number[];
};

export type CmsSugestaoRodadaProgress = {
  phase?: string;
  materias?: number;
  com_texto?: number;
  aprovadas?: number;
  message?: string;
};

export type CmsSugestaoQuase = {
  titulo?: string;
  fonte?: string;
  url: string;
  score?: number;
  motivo?: string;
  data_materia?: string | null;
};

export type CmsSugestaoRodada = {
  id: number;
  status: 'running' | 'done' | 'error';
  trigger?: string;
  started_at?: string | null;
  finished_at?: string | null;
  progress?: CmsSugestaoRodadaProgress;
  result?: {
    created?: number;
    discarded_summary?: Array<string | { motivo?: string; rotulo?: string; total?: number }>;
    shortfall_message?: string | null;
    skipped?: string | null;
    wikipedia_falha?: string | null;
    quase?: CmsSugestaoQuase[];
  } | null;
  error?: { code?: string; message?: string } | null;
};

export async function fetchCmsSugestoes(
  token: string,
  destino = 'lepain'
): Promise<{
  sugestoes: CmsSugestaoPair[];
  pending_count: number;
  pending_today_count: number;
  grupos: CmsSugestoesGrupoDia[];
  ultima_rodada: CmsSugestaoRodada | null;
}> {
  const client = createAdminClient(token);
  const { data } = await client.get<{
    sugestoes: CmsSugestaoPair[];
    pending_count: number;
    pending_today_count?: number;
    grupos?: CmsSugestoesGrupoDia[];
    ultima_rodada?: CmsSugestaoRodada | null;
  }>(`/api/cms/sugestoes?destino=${encodeURIComponent(destino)}`);
  return {
    sugestoes: Array.isArray(data?.sugestoes) ? data.sugestoes : [],
    pending_count: Number(data?.pending_count) || 0,
    pending_today_count: Number(data?.pending_today_count) || 0,
    grupos: Array.isArray(data?.grupos) ? data.grupos : [],
    ultima_rodada: data?.ultima_rodada?.status === 'done' ? data.ultima_rodada : null,
  };
}

export async function bringCmsSugestaoQuase(
  token: string,
  body: { rodada_id: number; url: string }
): Promise<{ id: number }> {
  const client = createAdminClient(token);
  const { data } = await client.post<{ id: number }>('/api/cms/sugestoes/quase', body);
  return data;
}

export async function publishCmsSugestao(
  token: string,
  grupoId: number,
  body: CmsSugestaoPublishBody
): Promise<void> {
  const client = createAdminClient(token);
  await client.post(`/api/cms/sugestoes/${encodeURIComponent(String(grupoId))}/publicar`, body);
}

export async function discardCmsSugestao(token: string, grupoId: number): Promise<void> {
  const client = createAdminClient(token);
  await client.post(`/api/cms/sugestoes/${encodeURIComponent(String(grupoId))}/descartar`);
}

export async function generateCmsSugestoes(
  token: string
): Promise<{ rodada_id: number; status: string; reused?: boolean }> {
  const client = createAdminClient(token);
  const { data } = await client.post<{ rodada_id: number; status: string; reused?: boolean }>(
    '/api/cms/sugestoes/gerar',
    {},
    { validateStatus: (s) => (s >= 200 && s < 300) || s === 202 }
  );
  return data;
}

export async function fetchCmsSugestaoRodada(
  token: string,
  rodadaId: number
): Promise<CmsSugestaoRodada> {
  const client = createAdminClient(token);
  const { data } = await client.get<CmsSugestaoRodada>(
    `/api/cms/sugestoes/rodadas/${encodeURIComponent(String(rodadaId))}`
  );
  return data;
}

export async function fetchCmsSugestaoRodadaAtual(
  token: string
): Promise<CmsSugestaoRodada | null> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ rodada: CmsSugestaoRodada | null }>(
    '/api/cms/sugestoes/rodadas/atual'
  );
  return data?.rodada ?? null;
}

export async function deleteCmsPost(token: string, id: number): Promise<number[]> {
  const client = createAdminClient(token);
  const { data } = await client.delete<{ deleted: number[] }>(
    `/api/cms/posts/${encodeURIComponent(String(id))}`
  );
  return Array.isArray(data?.deleted) ? data.deleted : [];
}

export type CmsUploadResult = {
  success: boolean;
  url: string;
  public_url?: string;
  storage?: 's3' | 'local' | string;
  error?: string;
};

/** Upload Multer → S3 (mesmo contrato do PanelDX: field `imagem`). */
export async function uploadCmsImage(
  token: string,
  file: File
): Promise<CmsUploadResult> {
  const form = new FormData();
  form.append('imagem', file);
  const res = await fetch(`${getHubApiBase()}/api/admin/cms/upload`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  });
  const data = (await res.json().catch(() => ({}))) as CmsUploadResult;
  if (!res.ok || !data.success) {
    throw new Error(data.error || `Falha no upload (HTTP ${res.status})`);
  }
  return data;
}

export type CmsSiteConfig = {
  success?: boolean;
  config_key?: string;
  landing_page_data: Record<string, unknown>;
  instructions_data: string;
  updated_at?: string | null;
};

export type CmsSiteConfigKey =
  | 'default'
  | 'inove4us'
  | 'inove4us-school'
  | 'panne-demo'
  | 'panne';

export async function fetchCmsSiteAdmin(
  token: string,
  configKey: CmsSiteConfigKey = 'default'
): Promise<CmsSiteConfig> {
  const client = createAdminClient(token);
  const { data } = await client.get<CmsSiteConfig>('/api/admin/cms', {
    params: { config_key: configKey },
  });
  return data;
}

export async function saveCmsSiteAdmin(
  token: string,
  body: {
    config_key?: CmsSiteConfigKey;
    landing_page_data?: Record<string, unknown>;
    instructions_data?: string;
  }
): Promise<CmsSiteConfig> {
  const client = createAdminClient(token);
  const { data } = await client.put<CmsSiteConfig>('/api/admin/cms', body);
  return data;
}

export type CmsAssistenteChatRecord = {
  id: number;
  sistema_destino: CmsSistemaDestino | string;
  status: CmsPostStatus | string;
  tree: Record<string, unknown>;
  publicado_em: string | null;
  atualizado_em: string | null;
  atualizado_por: string | null;
  created_at: string | null;
};

export type CmsAssistenteChatAdminResponse = {
  rascunho: CmsAssistenteChatRecord | null;
  publicado: CmsAssistenteChatRecord | null;
};

export type CmsAssistenteChatUpsertBody = {
  sistema_destino: CmsSistemaDestino | string;
  tree: Record<string, unknown>;
  status: CmsPostStatus | string;
};

export async function fetchCmsAssistenteChatAdmin(
  token: string,
  sistemaDestino: string
): Promise<CmsAssistenteChatAdminResponse> {
  const client = createAdminClient(token);
  const { data } = await client.get<CmsAssistenteChatAdminResponse>(
    '/api/cms/assistente-chat/admin',
    { params: { sistema_destino: sistemaDestino } }
  );
  return {
    rascunho: data?.rascunho ?? null,
    publicado: data?.publicado ?? null,
  };
}

export async function saveCmsAssistenteChat(
  token: string,
  body: CmsAssistenteChatUpsertBody
): Promise<CmsAssistenteChatRecord> {
  const client = createAdminClient(token);
  const { data } = await client.put<{ assistente_chat: CmsAssistenteChatRecord }>(
    '/api/cms/assistente-chat',
    body
  );
  return data.assistente_chat;
}

export type IdentidadeNivel = 'admin' | 'gestor_produtivo' | 'usuario_executor';
export type IdentidadeStatus = 'ativo' | 'inativo';

export type IdentidadeUsuario = {
  id: number;
  nome: string;
  email: string;
  sistema: string;
  nivel: IdentidadeNivel | string;
  funcao: string | null;
  status: IdentidadeStatus | string;
  criado_em?: string;
  atualizado_em?: string;
};

export type IdentidadeFuncao = {
  id: number;
  sistema: string;
  nome: string;
  nivel_associado: IdentidadeNivel | string;
  permissoes: string[];
};

export type IdentidadePermissao = {
  id: number;
  sistema: string;
  chave: string;
  descricao: string;
};

export const IDENTIDADE_NIVEIS: IdentidadeNivel[] = [
  'admin',
  'gestor_produtivo',
  'usuario_executor',
];

/** Extrai mensagens da API admin em lista (nunca JSON cru). */
export function parseAdminApiErrors(err: unknown): string[] {
  const data = (err as { response?: { data?: unknown } })?.response?.data;
  const out: string[] = [];

  const push = (value: unknown) => {
    if (typeof value === 'string') {
      const text = value.trim();
      if (text && text !== '[object Object]') out.push(text);
      return;
    }
    if (Array.isArray(value)) {
      value.forEach(push);
      return;
    }
    if (value && typeof value === 'object') {
      const rec = value as Record<string, unknown>;
      if (typeof rec.error === 'string') push(rec.error);
      else if (typeof rec.message === 'string') push(rec.message);
    }
  };

  if (data && typeof data === 'object') {
    const rec = data as Record<string, unknown>;
    push(rec.error);
    push(rec.errors);
    if (rec.message !== rec.error) push(rec.message);
  }

  const unique = [...new Set(out)];
  if (unique.length) return unique;

  const fallback = err instanceof Error ? err.message.trim() : '';
  return [fallback || 'Falha inesperada na API'];
}

export async function fetchIdentidadeUsuarios(
  token: string,
  sistema: string
): Promise<IdentidadeUsuario[]> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ usuarios: IdentidadeUsuario[] }>(
    '/api/identidade/usuarios',
    { params: { sistema } }
  );
  return Array.isArray(data?.usuarios) ? data.usuarios : [];
}

export async function updateIdentidadeUsuario(
  token: string,
  id: number,
  body: Partial<{ nivel: string; funcao: string | null; status: string }>
): Promise<IdentidadeUsuario> {
  const client = createAdminClient(token);
  const { data } = await client.put<{ usuario: IdentidadeUsuario }>(
    `/api/identidade/usuarios/${encodeURIComponent(String(id))}`,
    body
  );
  return data.usuario;
}

export async function fetchIdentidadeFuncoes(
  token: string,
  sistema: string
): Promise<IdentidadeFuncao[]> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ funcoes: IdentidadeFuncao[] }>(
    '/api/identidade/funcoes',
    { params: { sistema } }
  );
  return Array.isArray(data?.funcoes) ? data.funcoes : [];
}

export async function upsertIdentidadeFuncao(
  token: string,
  body: {
    sistema: string;
    nome: string;
    nivel_associado: string;
    permissoes: string[];
  }
): Promise<IdentidadeFuncao> {
  const client = createAdminClient(token);
  const { data } = await client.post<{ funcao: IdentidadeFuncao }>(
    '/api/identidade/funcoes',
    body
  );
  return data.funcao;
}

export async function fetchIdentidadePermissoes(
  token: string,
  sistema: string
): Promise<IdentidadePermissao[]> {
  const client = createAdminClient(token);
  const { data } = await client.get<{ permissoes: IdentidadePermissao[] }>(
    '/api/identidade/permissoes',
    { params: { sistema } }
  );
  return Array.isArray(data?.permissoes) ? data.permissoes : [];
}

export async function createIdentidadePermissao(
  token: string,
  body: { sistema: string; chave: string; descricao: string }
): Promise<IdentidadePermissao> {
  const client = createAdminClient(token);
  const { data } = await client.post<{ permissao: IdentidadePermissao }>(
    '/api/identidade/permissoes',
    body
  );
  return data.permissao;
}
