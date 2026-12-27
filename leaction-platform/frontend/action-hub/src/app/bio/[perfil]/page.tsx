import type { Metadata } from 'next';
import { notFound } from 'next/navigation';

import { requireHubGatewayInternalUrl } from '@/lib/hub-gateway-internal';

/*
 * Página de bio pública do Instagram: https://actionhub.com.br/bio/<perfil>
 * Contrato (prompt 169): GET {gateway}/api/crm/bio/:perfil, público, sem segredo →
 *   { ok, perfil, pecas: [{ content_id, titulo, gancho, formato, publicado_em, link }] }
 * `link` já é o link curto com a origem: https://api.actionhub.com.br/r/<slug>?o=bio
 */
type PecaBio = {
  content_id: string;
  titulo: string | null;
  gancho: string | null;
  formato: string | null;
  publicado_em: string | null;
  link: string;
};

type Perfil = {
  nome: string;
  handle: string;
  descricao: string;
  cor: string;
  fundo: string;
  site: string;
};

/** Só perfis daqui ganham página; o resto é 404. */
const PERFIS: Record<string, Perfil> = {
  'loja.de.paes': {
    nome: 'Loja de Pães',
    handle: '@loja.de.paes',
    descricao: 'Pães de fermentação natural · encomenda por fornada',
    cor: '#7c2d12',
    fundo: '#fdf8f3',
    site: 'https://lojadepaes.com.br',
  },
  'leaction.oficial': {
    nome: 'LeAction',
    handle: '@leaction.oficial',
    descricao: 'Transformação educacional · inove4us e School',
    cor: '#047857',
    fundo: '#f4faf7',
    site: 'https://mudaedu.com.br',
  },
};

const FORMATO_ROTULO: Record<string, string> = {
  reel: 'Reel',
  carrossel: 'Carrossel',
  story: 'Story',
  post: 'Post',
  artigo: 'Artigo',
  receita: 'Receita',
  anuncio: 'Anúncio',
};

export const revalidate = 300;

function gatewayBase(): string {
  return requireHubGatewayInternalUrl();
}

async function carregar(perfil: string): Promise<PecaBio[]> {
  try {
    const resp = await fetch(`${gatewayBase()}/api/crm/bio/${encodeURIComponent(perfil)}`, {
      next: { revalidate: 300 },
    });
    if (!resp.ok) return [];
    const data = (await resp.json()) as { ok?: boolean; pecas?: PecaBio[] };
    return data.ok && Array.isArray(data.pecas) ? data.pecas : [];
  } catch {
    return [];
  }
}

function dataCurta(iso: string | null): string | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  return new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: 'short', timeZone: 'America/Fortaleza' })
    .format(new Date(t))
    .replace('.', '');
}

export async function generateMetadata({ params }: { params: Promise<{ perfil: string }> }): Promise<Metadata> {
  const { perfil } = await params;
  const p = PERFIS[perfil.toLowerCase()];
  if (!p) return { title: 'Página não encontrada' };
  return {
    title: `${p.nome} · links`,
    description: p.descricao,
    robots: { index: false, follow: false },
  };
}

export default async function BioPage({ params }: { params: Promise<{ perfil: string }> }) {
  const { perfil: bruto } = await params;
  const perfil = bruto.toLowerCase();
  const p = PERFIS[perfil];
  if (!p) notFound();
  const pecas = await carregar(perfil);

  return (
    <main className="min-h-screen px-4 py-10" style={{ background: p.fundo }}>
      <div className="mx-auto flex max-w-md flex-col items-center">
        <div
          className="flex size-16 items-center justify-center rounded-full text-2xl font-extrabold text-white shadow-sm"
          style={{ background: p.cor }}
          aria-hidden
        >
          {p.nome.charAt(0)}
        </div>
        <h1 className="mt-3 text-xl font-extrabold tracking-tight text-stone-900">{p.nome}</h1>
        <p className="text-sm font-medium" style={{ color: p.cor }}>
          {p.handle}
        </p>
        <p className="mt-1 text-center text-sm text-stone-600">{p.descricao}</p>

        <ul className="mt-7 w-full space-y-3">
          {pecas.map((peca) => {
            const quando = dataCurta(peca.publicado_em);
            const formato = peca.formato ? FORMATO_ROTULO[peca.formato] || peca.formato : null;
            return (
              <li key={peca.content_id}>
                <a
                  href={peca.link}
                  className="block rounded-2xl border bg-white px-5 py-4 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"
                  style={{ borderColor: `${p.cor}33` }}
                >
                  <span className="block text-[15px] font-bold leading-snug text-stone-900">
                    {peca.titulo || 'Ver publicação'}
                  </span>
                  {peca.gancho && (
                    <span className="mt-1 block text-sm leading-snug text-stone-600">{peca.gancho}</span>
                  )}
                  {(formato || quando) && (
                    <span className="mt-2 block text-[11px] font-semibold uppercase tracking-wider" style={{ color: p.cor }}>
                      {[formato, quando].filter(Boolean).join(' · ')}
                    </span>
                  )}
                </a>
              </li>
            );
          })}
        </ul>

        {pecas.length === 0 && (
          <p className="mt-6 text-center text-sm text-stone-500">As novidades da semana aparecem aqui em breve.</p>
        )}

        <a
          href={p.site}
          className="mt-8 rounded-full px-5 py-2.5 text-sm font-semibold text-white shadow-sm"
          style={{ background: p.cor }}
        >
          Visitar o site
        </a>
      </div>
    </main>
  );
}
