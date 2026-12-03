/**
 * GESTAO-030 — eventos de funil para o Sponge (origem `recipes`), como o tracking.js do inove4us.
 * Vai para o próprio servidor do Gestão (`/api/v1/tracking/enviar`), que repassa ao Hub.
 * Nunca quebra a tela: qualquer falha é silenciosa.
 */
const CHAVE = "recipes_crm_sessao";
const VALIDADE_MS = 30 * 24 * 60 * 60 * 1000;

export type EventoFunil = "pageview" | "cadastro_concluir" | "checkout_iniciar";

function novoId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

export function idDaSessaoDeRastreio(): string {
  try {
    const bruto = localStorage.getItem(CHAVE);
    if (bruto) {
      const salvo = JSON.parse(bruto) as { id?: string; vence?: number };
      if (salvo.id && salvo.vence && Date.now() < salvo.vence) {
        localStorage.setItem(CHAVE, JSON.stringify({ id: salvo.id, vence: Date.now() + VALIDADE_MS }));
        return salvo.id;
      }
    }
  } catch {
    // modo privado ou armazenamento bloqueado: segue com um id desta visita
  }
  const id = novoId();
  try {
    localStorage.setItem(CHAVE, JSON.stringify({ id, vence: Date.now() + VALIDADE_MS }));
  } catch {
    // idem
  }
  return id;
}

export function registrarEvento(tipo: EventoFunil, dados?: Record<string, unknown>): void {
  try {
    const corpo: Record<string, unknown> = {
      id_sessao: idDaSessaoDeRastreio(),
      tipo_evento: tipo,
      url_pagina: `${window.location.pathname}${window.location.search}`,
    };
    if (dados) corpo.dados = dados;
    void fetch("/api/v1/tracking/enviar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
      keepalive: true,
      credentials: "same-origin",
    }).catch(() => undefined);
  } catch {
    // sem rede ou sem fetch: o funil perde um ponto, a tela não
  }
}
