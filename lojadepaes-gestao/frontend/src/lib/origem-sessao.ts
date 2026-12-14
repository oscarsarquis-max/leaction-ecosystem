/**
 * Origem da sessão para o Sponge. Uma captura no sessionStorage, reenviada igual.
 * As três chaves saem mesmo vazias: o Hub distingue "não perguntamos" de "veio direto".
 */

const SENSIVEIS = new Set([
  "token",
  "key",
  "secret",
  "password",
  "senha",
  "email",
  "cpf",
  "access_key",
]);

export const QA_MAX_AGE = 30 * 24 * 60 * 60;

export type UtmSessao = {
  source: string;
  medium: string;
  campaign: string;
  content: string;
  term: string;
};

export type OrigemGuardada = {
  utm: UtmSessao;
  referrer_url: string;
  landing_page: string;
};

export type MemoriaOrigem = {
  origem: OrigemGuardada | null;
  cookie: string;
  cookieGravado: string;
};

export type PaginaOrigem = {
  href: string;
  referrer: string;
};

export function sanitizarUrlRastreio(valor: string): string {
  const textoInicial = String(valor || "");
  if (!textoInicial) return "";
  let texto = textoInicial;
  let hash = "";
  const hashAt = texto.indexOf("#");
  if (hashAt >= 0) {
    hash = texto.slice(hashAt);
    texto = texto.slice(0, hashAt);
    if (hash.includes("@")) hash = "";
  }
  const q = texto.indexOf("?");
  if (q < 0) return (texto + hash).slice(0, 2048);
  const base = texto.slice(0, q);
  const partes = texto
    .slice(q + 1)
    .split("&")
    .filter((part) => {
      if (!part) return false;
      const eq = part.indexOf("=");
      const rawKey = eq >= 0 ? part.slice(0, eq) : part;
      const rawVal = eq >= 0 ? part.slice(eq + 1) : "";
      let key = rawKey;
      let val = rawVal;
      try {
        key = decodeURIComponent(rawKey);
      } catch {
        /* keep */
      }
      try {
        val = decodeURIComponent(String(rawVal).replace(/\+/g, " "));
      } catch {
        /* keep */
      }
      if (SENSIVEIS.has(String(key).toLowerCase())) return false;
      if (String(val).includes("@")) return false;
      return true;
    });
  return (base + (partes.length ? `?${partes.join("&")}` : "") + hash).slice(0, 2048);
}

function campoUtm(params: URLSearchParams, nome: string): string {
  const valor = params.get(nome);
  if (valor == null || valor.includes("@")) return "";
  return valor;
}

function utmDaUrl(url: URL): UtmSessao {
  return {
    source: campoUtm(url.searchParams, "utm_source"),
    medium: campoUtm(url.searchParams, "utm_medium"),
    campaign: campoUtm(url.searchParams, "utm_campaign"),
    content: campoUtm(url.searchParams, "utm_content"),
    term: campoUtm(url.searchParams, "utm_term"),
  };
}

function temQa(cookie: string): boolean {
  return /(?:^|; )qa=1(?:;|$)/.test(cookie || "");
}

export function capturarOrigemSessao(memoria: MemoriaOrigem, pagina: PaginaOrigem) {
  const url = new URL(pagina.href);
  const qaNaUrl = url.searchParams.get("qa") === "1";
  if (qaNaUrl && !temQa(memoria.cookie)) {
    memoria.cookieGravado = `qa=1; Max-Age=${QA_MAX_AGE}; Path=/; SameSite=Lax`;
    memoria.cookie = `${memoria.cookie || ""}${memoria.cookie ? "; " : ""}qa=1`;
  }
  const qa = qaNaUrl || temQa(memoria.cookie);
  if (memoria.origem && "referrer_url" in memoria.origem && "landing_page" in memoria.origem) {
    return {
      utm: memoria.origem.utm,
      referrer_url: memoria.origem.referrer_url,
      landing_page: memoria.origem.landing_page,
      qa,
    };
  }
  const origem: OrigemGuardada = {
    utm: utmDaUrl(url),
    referrer_url: sanitizarUrlRastreio(pagina.referrer || ""),
    landing_page: sanitizarUrlRastreio(url.origin + url.pathname + url.search),
  };
  memoria.origem = origem;
  return {
    utm: origem.utm,
    referrer_url: origem.referrer_url,
    landing_page: origem.landing_page,
    qa,
  };
}

export function memoriaDoNavegador(chave: string): MemoriaOrigem {
  return {
    get origem() {
      try {
        const raw = sessionStorage.getItem(chave);
        if (raw) return JSON.parse(raw) as OrigemGuardada;
      } catch {
        /* segue a cópia em memória */
      }
      return window.__spongeOrigem ?? null;
    },
    set origem(valor: OrigemGuardada | null) {
      window.__spongeOrigem = valor;
      try {
        sessionStorage.setItem(chave, JSON.stringify(valor));
      } catch {
        /* modo privado */
      }
    },
    get cookie() {
      return document.cookie || "";
    },
    set cookie(valor: string) {
      void valor;
    },
    get cookieGravado() {
      return "";
    },
    set cookieGravado(valor: string) {
      const seguro = location.protocol === "https:" ? "; Secure" : "";
      document.cookie = valor + seguro;
    },
  };
}

declare global {
  interface Window {
    __spongeOrigem?: OrigemGuardada | null;
  }
}
