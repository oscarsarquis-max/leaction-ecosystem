/*
 * Rastro de uso para o Sponge do ActionHub (LePain e Central do Padeiro).
 * - Manda só: sessão anônima (UUID guardado 30 dias), tipo do evento, página e
 *   poucos rótulos curtos. Nunca e-mail, CPF, nome ou texto digitado.
 * - O endereço vem de data-endpoint no <script>; o servidor de destino fixa o
 *   sistema de origem e repassa ao Hub com o segredo (o navegador nunca o vê).
 * - Falhou? Nada acontece na página.
 * Uso: <script src=".../sponge.js" data-endpoint="/api/tracking/enviar" defer></script>
 *      window.spongeTrack("tipo_evento", { rotulo: "..." }) para eventos da página.
 */
(function () {
  "use strict";
  var script = document.currentScript;
  var endpoint = script && script.getAttribute("data-endpoint");
  if (!endpoint || !window.fetch) {
    window.spongeTrack = function () {};
    return;
  }
  var KEY = "sponge_sessao";
  var TTL = 30 * 24 * 60 * 60 * 1000;

  function uuid() {
    if (window.crypto && crypto.randomUUID) { return crypto.randomUUID(); }
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
      var r = (Math.random() * 16) | 0;
      return (c === "x" ? r : (r & 3) | 8).toString(16);
    });
  }

  function sessao() {
    try {
      var raw = JSON.parse(localStorage.getItem(KEY) || "null");
      if (raw && raw.id && raw.ate > Date.now()) {
        raw.ate = Date.now() + TTL;
        localStorage.setItem(KEY, JSON.stringify(raw));
        return raw.id;
      }
      var id = uuid();
      localStorage.setItem(KEY, JSON.stringify({ id: id, ate: Date.now() + TTL }));
      return id;
    } catch (e) {
      if (!window.__spongeSessao) { window.__spongeSessao = uuid(); }
      return window.__spongeSessao;
    }
  }

  // Rótulo curto e sem nada que pareça pessoal (e-mail, CPF ou telefone).
  function rotuloSeguro(texto) {
    var t = String(texto || "").replace(/\s+/g, " ").trim().slice(0, 60);
    if (!t || t.indexOf("@") >= 0 || t.replace(/\D/g, "").length >= 10) {
      return "";
    }
    return t;
  }

  function enviar(tipo, dados) {
    var limpos = {};
    if (dados) {
      for (var k in dados) {
        if (Object.prototype.hasOwnProperty.call(dados, k)) {
          var v = rotuloSeguro(dados[k]);
          if (v) { limpos[k] = v; }
        }
      }
    }
    var corpo = { id_sessao: sessao(), tipo_evento: tipo, url_pagina: location.pathname || "/" };
    if (window.SpongeOrigem) {
      var origem = window.SpongeOrigem.capturarOrigemSessao(
        window.SpongeOrigem.memoriaDoNavegador("sponge_origem"),
        { href: location.href, referrer: document.referrer || "" }
      );
      corpo.utm = origem.utm;
      corpo.referrer_url = origem.referrer_url;
      corpo.landing_page = origem.landing_page;
      if (origem.qa) { corpo.qa = true; }
    }
    if (Object.keys(limpos).length) { corpo.dados = limpos; }
    try {
      fetch(endpoint, {
        method: "POST",
        mode: "cors",
        credentials: "omit",
        keepalive: true,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(corpo)
      }).catch(function () {});
    } catch (e) { /* o site não depende do rastro */ }
  }

  // Para onde o link leva → tipo do evento. Links internos (#ancora) não contam.
  function tipoDoLink(a) {
    var host = (a.hostname || "").replace(/^www\./, "");
    if (!host || host === location.hostname.replace(/^www\./, "")) { return null; }
    if (host === "gestao.lojadepaes.com.br") { return "cta_recipes"; }
    // O Recipo (recipo.com.br) segue no mesmo tipo: o Hub já classifica cta_recipes como Recipes.
    if (host === "recipo.com.br") { return "cta_recipes"; }
    if (host === "lepain.lojadepaes.com.br") { return "cta_lepain"; }
    if (host === "lojadepaes.com.br") { return a.pathname.indexOf("/b2b") === 0 ? "cta_parceiro" : "cta_loja"; }
    if (host === "centraldopadeiro.com.br") { return "cta_central"; }
    if (host === "wa.me" || host === "api.whatsapp.com") { return "cta_whatsapp"; }
    if (host === "instagram.com") { return "cta_instagram"; }
    return "cta_externo";
  }

  function secaoDe(el) {
    var s = el.closest("[id], section[aria-labelledby]");
    if (!s) { return ""; }
    return s.getAttribute("aria-labelledby") || s.id || "";
  }

  document.addEventListener("click", function (ev) {
    var alvo = ev.target && ev.target.closest ? ev.target.closest("a[href], [data-sponge]") : null;
    if (!alvo) { return; }
    var tipo = alvo.getAttribute("data-sponge") || (alvo.tagName === "A" ? tipoDoLink(alvo) : null);
    if (!tipo) { return; }
    enviar(tipo, { rotulo: alvo.textContent, secao: secaoDe(alvo) });
  }, true);

  window.spongeTrack = enviar;
  enviar("pageview");
})();
