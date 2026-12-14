/*
 * Origem da sessão para o Sponge. Captura uma vez (sessionStorage) e reenvia igual.
 * Chaves sempre presentes: ausência no Hub vira desconhecido; vazio vira direto.
 */
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.SpongeOrigem = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
  var SENSIVEIS = {
    token: true,
    key: true,
    secret: true,
    password: true,
    senha: true,
    email: true,
    cpf: true,
    access_key: true,
  };
  var QA_MAX_AGE = 30 * 24 * 60 * 60;

  function sanitizarUrlRastreio(valor) {
    var texto = String(valor || "");
    if (!texto) return "";
    var hash = "";
    var hashAt = texto.indexOf("#");
    if (hashAt >= 0) {
      hash = texto.slice(hashAt);
      texto = texto.slice(0, hashAt);
      if (hash.indexOf("@") >= 0) hash = "";
    }
    var q = texto.indexOf("?");
    if (q < 0) return (texto + hash).slice(0, 2048);
    var base = texto.slice(0, q);
    var partes = texto.slice(q + 1).split("&").filter(function (part) {
      if (!part) return false;
      var eq = part.indexOf("=");
      var rawKey = eq >= 0 ? part.slice(0, eq) : part;
      var rawVal = eq >= 0 ? part.slice(eq + 1) : "";
      var key = rawKey;
      var val = rawVal;
      try { key = decodeURIComponent(rawKey); } catch (e) { /* keep */ }
      try { val = decodeURIComponent(String(rawVal).replace(/\+/g, " ")); } catch (e) { /* keep */ }
      if (SENSIVEIS[String(key).toLowerCase()]) return false;
      if (String(val).indexOf("@") >= 0) return false;
      return true;
    });
    return (base + (partes.length ? "?" + partes.join("&") : "") + hash).slice(0, 2048);
  }

  function campoUtm(params, nome) {
    var valor = params.get(nome);
    if (valor == null || String(valor).indexOf("@") >= 0) return "";
    return String(valor);
  }

  function utmDaUrl(url) {
    return {
      source: campoUtm(url.searchParams, "utm_source"),
      medium: campoUtm(url.searchParams, "utm_medium"),
      campaign: campoUtm(url.searchParams, "utm_campaign"),
      content: campoUtm(url.searchParams, "utm_content"),
      term: campoUtm(url.searchParams, "utm_term"),
    };
  }

  function temQa(cookie) {
    return /(?:^|; )qa=1(?:;|$)/.test(String(cookie || ""));
  }

  function capturarOrigemSessao(memoria, pagina) {
    var url = new URL(pagina.href);
    var qaNaUrl = url.searchParams.get("qa") === "1";
    if (qaNaUrl && !temQa(memoria.cookie)) {
      memoria.cookieGravado = "qa=1; Max-Age=" + QA_MAX_AGE + "; Path=/; SameSite=Lax";
      memoria.cookie = String(memoria.cookie || "") + (memoria.cookie ? "; " : "") + "qa=1";
    }
    var qa = qaNaUrl || temQa(memoria.cookie);
    if (memoria.origem && memoria.origem.utm && "referrer_url" in memoria.origem && "landing_page" in memoria.origem) {
      return {
        utm: memoria.origem.utm,
        referrer_url: memoria.origem.referrer_url,
        landing_page: memoria.origem.landing_page,
        qa: qa,
      };
    }
    var origem = {
      utm: utmDaUrl(url),
      referrer_url: sanitizarUrlRastreio(pagina.referrer || ""),
      landing_page: sanitizarUrlRastreio(url.origin + url.pathname + url.search),
    };
    memoria.origem = origem;
    return {
      utm: origem.utm,
      referrer_url: origem.referrer_url,
      landing_page: origem.landing_page,
      qa: qa,
    };
  }

  function memoriaDoNavegador(chave) {
    return {
      get origem() {
        try {
          var raw = sessionStorage.getItem(chave);
          if (raw) return JSON.parse(raw);
        } catch (e) { /* segue a cópia em memória */ }
        return (typeof window !== "undefined" && window.__spongeOrigem) || null;
      },
      set origem(valor) {
        if (typeof window !== "undefined") window.__spongeOrigem = valor;
        try { sessionStorage.setItem(chave, JSON.stringify(valor)); } catch (e) { /* modo privado */ }
      },
      get cookie() {
        return typeof document !== "undefined" ? document.cookie || "" : "";
      },
      set cookie(valor) {
        this._cookie = valor;
      },
      set cookieGravado(valor) {
        if (typeof document === "undefined") return;
        var seguro = location.protocol === "https:" ? "; Secure" : "";
        document.cookie = valor + seguro;
      },
    };
  }

  return {
    sanitizarUrlRastreio: sanitizarUrlRastreio,
    capturarOrigemSessao: capturarOrigemSessao,
    memoriaDoNavegador: memoriaDoNavegador,
    QA_MAX_AGE: QA_MAX_AGE,
  };
});
