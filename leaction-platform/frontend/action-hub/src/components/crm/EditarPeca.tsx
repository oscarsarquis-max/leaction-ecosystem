'use client';

import { useEffect, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { crmFetch } from '@/lib/crm-fetch';
import { normalizarUrl } from '@/lib/url-destino';

/*
 * Edição da peça. Contrato (prompt 164):
 *   GET   /api/crm/conteudo/:content_id → { ok, peca: Peca, link: { slug, destino_url } | null }
 *   PATCH /api/crm/conteudo/:content_id → corpo só com os campos alterados → { ok, peca }
 * O content_id não muda: é o slug do link e o utm_content já publicados.
 */
type Peca = {
  content_id: string;
  sistema: string | null;
  canal: string | null;
  formato: string | null;
  titulo: string | null;
  gancho: string | null;
  tema: string | null;
  publico: string | null;
  hipotese: string | null;
  cta: string | null;
  organico_ou_pago: string | null;
  estado: string | null;
  publicado_em: string | null;
  url_publica: string | null;
  id_plataforma: string | null;
  destino_url: string | null;
  conta: string | null;
  na_bio: boolean | null;
};

type Campos = Record<keyof Omit<Peca, 'content_id'>, string>;

const CANAIS = ['instagram', 'blog', 'email', 'whatsapp', 'qr', 'impresso', 'parceiro', 'outro'];
const FORMATOS = ['reel', 'carrossel', 'story', 'post', 'artigo', 'receita', 'anuncio'];
const SISTEMAS = ['lepain', 'lojadepaes', 'inove4us', 'inove4us-school', 'centraldopadeiro', 'recipes', 'recipo'];
/** Mesma lista do filtro "Estado" da tela Peças e da API de leitura. */
const ESTADOS = [
  { v: 'rascunho', r: 'Rascunho' },
  { v: 'aprovado', r: 'Aprovado' },
  { v: 'agendado', r: 'Agendado' },
  { v: 'publicado', r: 'Publicado' },
  { v: 'corrigido', r: 'Corrigido' },
  { v: 'arquivado', r: 'Arquivado' },
];
/** Perfis com página de bio (mesma lista de app/bio/[perfil]). */
const PERFIS = ['loja.de.paes', 'leaction.oficial'];

/** Estados que exigem a data da publicação. */
const COM_DATA = ['publicado', 'corrigido'];

const FORTALEZA_MS = 3 * 60 * 60 * 1000; // UTC−3, sem horário de verão

/** ISO → valor de <input type="datetime-local"> no horário de Fortaleza. */
function isoParaLocal(iso: string | null): string {
  if (!iso) return '';
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return '';
  return new Date(t - FORTALEZA_MS).toISOString().slice(0, 16);
}

/** Valor do datetime-local (Fortaleza) → ISO com fuso explícito. */
function localParaIso(v: string): string | null {
  return v ? `${v}:00-03:00` : null;
}

function paraCampos(p: Peca, destino: string | null): Campos {
  return {
    sistema: p.sistema || '',
    canal: p.canal || '',
    formato: p.formato || '',
    titulo: p.titulo || '',
    gancho: p.gancho || '',
    tema: p.tema || '',
    publico: p.publico || '',
    hipotese: p.hipotese || '',
    cta: p.cta || '',
    organico_ou_pago: p.organico_ou_pago || 'organico',
    estado: p.estado || 'rascunho',
    publicado_em: isoParaLocal(p.publicado_em),
    url_publica: p.url_publica || '',
    id_plataforma: p.id_plataforma || '',
    destino_url: destino || p.destino_url || '',
    conta: p.conta || '',
    na_bio: p.na_bio ? 'sim' : 'nao',
  };
}

const entrada =
  'mt-1 w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400';
const rotulo = 'text-xs font-semibold uppercase tracking-wide text-stone-500';

export function EditarPeca({
  contentId,
  onFechar,
  onSalvo,
}: {
  contentId: string;
  onFechar: () => void;
  onSalvo: () => void;
}) {
  const [original, setOriginal] = useState<Campos | null>(null);
  const [campos, setCampos] = useState<Campos | null>(null);
  const [temLink, setTemLink] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    let cancelado = false;
    (async () => {
      try {
        const resp = await crmFetch(`/api/crm/conteudo/${encodeURIComponent(contentId)}`, { cache: 'no-store' });
        const data = await resp.json();
        if (cancelado) return;
        if (!resp.ok || !data.ok || !data.peca) {
          setErro(data.error || `não foi possível abrir a peça (${resp.status})`);
          return;
        }
        const c = paraCampos(data.peca as Peca, data.link?.destino_url ?? null);
        setTemLink(Boolean(data.link));
        setOriginal(c);
        setCampos(c);
      } catch (err) {
        if (!cancelado) setErro(err instanceof Error ? err.message : 'falha de rede');
      }
    })();
    return () => {
      cancelado = true;
    };
  }, [contentId]);

  function mudar<K extends keyof Campos>(k: K, v: string) {
    setCampos((c) => (c ? { ...c, [k]: v } : c));
  }

  const alterados = (() => {
    if (!campos || !original) return {};
    const out: Record<string, string | boolean | null> = {};
    for (const k of Object.keys(campos) as (keyof Campos)[]) {
      if (campos[k] === original[k]) continue;
      if (k === 'publicado_em') out[k] = localParaIso(campos[k]);
      else if (k === 'destino_url' || k === 'url_publica') out[k] = normalizarUrl(campos[k]) || null;
      else if (k === 'na_bio') out[k] = campos[k] === 'sim';
      else out[k] = campos[k].trim() || null;
    }
    return out;
  })();
  const nAlterados = Object.keys(alterados).length;
  const publicadaSemData = Boolean(campos && COM_DATA.includes(campos.estado) && !campos.publicado_em);
  const urlRuim = (v: string) => v.trim() !== '' && normalizarUrl(v) === null;
  const enderecoInvalido = Boolean(campos && (urlRuim(campos.destino_url) || urlRuim(campos.url_publica)));
  const podeSalvar = Boolean(
    campos && campos.titulo.trim() && nAlterados > 0 && !salvando && !publicadaSemData && !enderecoInvalido
  );

  async function salvar(e: React.FormEvent) {
    e.preventDefault();
    if (!podeSalvar) return;
    setSalvando(true);
    setErro(null);
    try {
      const resp = await crmFetch(`/api/crm/conteudo/${encodeURIComponent(contentId)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(alterados),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        setErro(data.error || `não foi possível salvar (${resp.status})`);
        return;
      }
      onSalvo();
    } catch (err) {
      setErro(err instanceof Error ? err.message : 'falha de rede');
    } finally {
      setSalvando(false);
    }
  }

  if (!campos) {
    return (
      <div className="mb-5 rounded-xl border border-stone-200 bg-white px-6 py-8 text-center text-sm text-stone-500">
        {erro ? (
          <>
            <p className="text-rose-800">{erro}</p>
            <button type="button" onClick={onFechar} className="mt-3 font-semibold text-emerald-700">
              Voltar à ficha
            </button>
          </>
        ) : (
          <Loader2 className="mx-auto size-5 animate-spin text-stone-400" aria-hidden />
        )}
      </div>
    );
  }

  return (
    <form onSubmit={salvar} className="mb-5 space-y-4 rounded-xl border border-emerald-200 bg-white px-6 py-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-bold text-stone-900">Editar peça</h2>
        <span className="text-[11px] tabular-nums text-stone-400">
          identificador <strong className="text-stone-600">{contentId}</strong> · não muda depois de criado
        </span>
      </div>

      {erro && (
        <div className="rounded-lg border border-rose-300 bg-rose-50 px-3 py-2 text-sm text-rose-900">{erro}</div>
      )}

      <label className="block">
        <span className={rotulo}>Título</span>
        <input value={campos.titulo} onChange={(e) => mudar('titulo', e.target.value)} required className={entrada} />
      </label>
      <label className="block">
        <span className={rotulo}>Gancho</span>
        <textarea value={campos.gancho} onChange={(e) => mudar('gancho', e.target.value)} rows={2} className={entrada} />
      </label>

      <div className="grid gap-4 sm:grid-cols-3">
        <label className="block">
          <span className={rotulo}>Sistema</span>
          <select value={campos.sistema} onChange={(e) => mudar('sistema', e.target.value)} className={entrada}>
            {!SISTEMAS.includes(campos.sistema) && <option value={campos.sistema}>{campos.sistema || '—'}</option>}
            {SISTEMAS.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className={rotulo}>Canal</span>
          <select value={campos.canal} onChange={(e) => mudar('canal', e.target.value)} className={entrada}>
            {CANAIS.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className={rotulo}>Formato</span>
          <select value={campos.formato} onChange={(e) => mudar('formato', e.target.value)} className={entrada}>
            {FORMATOS.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </label>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <label className="block">
          <span className={rotulo}>Tema</span>
          <input value={campos.tema} onChange={(e) => mudar('tema', e.target.value)} maxLength={64} className={entrada} />
        </label>
        <label className="block">
          <span className={rotulo}>Público</span>
          <input value={campos.publico} onChange={(e) => mudar('publico', e.target.value)} maxLength={64} className={entrada} />
        </label>
        <label className="block">
          <span className={rotulo}>Orgânico ou pago</span>
          <select value={campos.organico_ou_pago} onChange={(e) => mudar('organico_ou_pago', e.target.value)} className={entrada}>
            <option value="organico">orgânico</option>
            <option value="pago">pago</option>
          </select>
        </label>
      </div>

      <label className="block">
        <span className={rotulo}>Hipótese</span>
        <input value={campos.hipotese} onChange={(e) => mudar('hipotese', e.target.value)} className={entrada} />
      </label>
      <label className="block">
        <span className={rotulo}>Chamada (CTA)</span>
        <input value={campos.cta} onChange={(e) => mudar('cta', e.target.value)} className={entrada} />
      </label>

      <div className="rounded-lg bg-stone-50 p-4">
        <p className="mb-3 text-xs font-bold uppercase tracking-wide text-stone-600">Publicação</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className={rotulo}>Estado</span>
            <select value={campos.estado} onChange={(e) => mudar('estado', e.target.value)} className={entrada}>
              {!ESTADOS.some((x) => x.v === campos.estado) && <option value={campos.estado}>{campos.estado}</option>}
              {ESTADOS.map((x) => (
                <option key={x.v} value={x.v}>{x.r}</option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className={rotulo}>Publicada em (Fortaleza)</span>
            <input
              type="datetime-local"
              value={campos.publicado_em}
              onChange={(e) => mudar('publicado_em', e.target.value)}
              className={entrada}
            />
          </label>
          <label className="block">
            <span className={rotulo}>Endereço da publicação</span>
            <input
              type="text"
              inputMode="url"
              value={campos.url_publica}
              onChange={(e) => mudar('url_publica', e.target.value)}
              placeholder="https://www.instagram.com/reel/…"
              className={entrada}
            />
          </label>
          <label className="block">
            <span className={rotulo}>Id na plataforma</span>
            <input value={campos.id_plataforma} onChange={(e) => mudar('id_plataforma', e.target.value)} maxLength={128} className={entrada} />
          </label>
        </div>
        {enderecoInvalido && (
          <p className="mt-2 text-xs text-rose-700">Um dos endereços não parece um site. Exemplo: inove4us.com.br/treinamento</p>
        )}
        {publicadaSemData && (
          <p className="mt-2 text-xs text-amber-800">Para marcar como publicado, informe a data e a hora da publicação.</p>
        )}
      </div>

      <div className="rounded-lg bg-stone-50 p-4">
        <p className="mb-3 text-xs font-bold uppercase tracking-wide text-stone-600">Perfil e página de bio</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className={rotulo}>Perfil</span>
            <select value={campos.conta} onChange={(e) => mudar('conta', e.target.value)} className={entrada}>
              <option value="">—</option>
              {PERFIS.map((x) => (
                <option key={x} value={x}>@{x}</option>
              ))}
              {campos.conta && !PERFIS.includes(campos.conta) && <option value={campos.conta}>{campos.conta}</option>}
            </select>
          </label>
          <label className="flex items-end gap-2.5 pb-2">
            <input
              type="checkbox"
              checked={campos.na_bio === 'sim'}
              disabled={!campos.conta}
              onChange={(e) => mudar('na_bio', e.target.checked ? 'sim' : 'nao')}
              className="size-4 rounded border-stone-300"
            />
            <span className="text-sm text-stone-700">Mostrar na página de bio</span>
          </label>
        </div>
        <p className="mt-2 text-[11px] text-stone-400">
          {campos.conta
            ? `Aparece em actionhub.com.br/bio/${campos.conta} quando estiver publicada.`
            : 'Escolha o perfil para poder pôr a peça na página de bio.'}
        </p>
      </div>

      <label className="block">
        <span className={rotulo}>Destino do link</span>
        <input
          type="text"
          inputMode="url"
          value={campos.destino_url}
          onChange={(e) => mudar('destino_url', e.target.value)}
          className={entrada}
        />
        <span className="mt-1 block text-[11px] text-stone-400">
          {temLink
            ? 'O link rastreado continua o mesmo; muda só para onde ele leva. Quem já clicou foi para o destino antigo.'
            : 'Esta peça não tem link rastreado.'}
        </span>
      </label>

      <div className="flex flex-wrap items-center gap-3 pt-1">
        <button
          type="submit"
          disabled={!podeSalvar}
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-stone-300"
        >
          {salvando && <Loader2 className="size-4 animate-spin" aria-hidden />}
          {salvando ? 'Salvando' : nAlterados ? `Salvar ${nAlterados} ${nAlterados === 1 ? 'alteração' : 'alterações'}` : 'Nada alterado'}
        </button>
        <button type="button" onClick={onFechar} className="text-sm font-medium text-stone-500 hover:text-stone-800">
          Cancelar
        </button>
      </div>
    </form>
  );
}
