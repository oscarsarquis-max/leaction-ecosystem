/**
 * GESTAO-030 — eventos de funil para o Sponge (origem `recipes`), como o tracking.js do inove4us.
 * Vai para o próprio servidor do Gestão (`/api/v1/tracking/enviar`), que repassa ao Hub.
 * Nunca quebra a tela: qualquer falha é silenciosa.
 */
import { capturarOrigemSessao, memoriaDoNavegador } from "./origem-sessao.ts";

const CHAVE = "recipo_crm_sessao";
const VALIDADE_MS = 30 * 24 * 60 * 60 * 1000;

export type EventoFunil =
  | "pageview"
  | "cadastro_concluir"
  | "checkout_iniciar"
  // SPG1: uso dentro do sistema (telas e ações), sem nenhum dado da padaria.
  | `tela_${TelaGestao}`
  | "receita_salvar"
  | "entrada_lancar"
  | "produto_criar"
  | "producao_programar"
  | "gigio_sugerir"
  | "ficha_imprimir"
  | "kit_salvar"
  | "cliente_salvar"
  | "fornecedor_salvar";

export type TelaGestao =
  | "hoje"
  | "entradas"
  | "ingredientes"
  | "produtos"
  | "receitas"
  | "producao"
  | "custos"
  | "ficha"
  | "itens"
  | "clientes"
  | "fornecedores"
  | "plano"
  | "configuracoes";

/** Tela do sistema pelo endereço. Não usa "pageview" para não mexer no funil de cadastro do Recipes. */
export function telaDoEndereco(path: string): TelaGestao {
  if (path.startsWith("/entradas")) return "entradas";
  if (path.startsWith("/ingredientes")) return "ingredientes";
  if (path.startsWith("/produtos")) return "produtos";
  if (path.startsWith("/receitas")) return "receitas";
  if (path.startsWith("/producao")) return "producao";
  if (path === "/ficha" || path.startsWith("/ficha/")) return "ficha";
  if (path === "/itens" || path === "/unidades") return "itens";
  if (path === "/clientes") return "clientes";
  if (path === "/fornecedores") return "fornecedores";
  if (path.startsWith("/gestao/custos")) return "custos";
  if (path.startsWith("/gestao/plano")) return "plano";
  // Relatórios fica no grupo Gestão: conta como as outras telas de gestão até o Sponge ter uma funcionalidade própria.
  if (path.startsWith("/gestao/") || path.startsWith("/relatorios")) return "configuracoes";
  return "hoje";
}

/** Registra a ação só quando ela deu certo; devolve a mesma resposta. */
export function comRastro<T>(promessa: Promise<T>, tipo: EventoFunil): Promise<T> {
  return promessa.then((resposta) => {
    registrarEvento(tipo);
    return resposta;
  });
}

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
    const origem = capturarOrigemSessao(memoriaDoNavegador("recipo_origem"), {
      href: window.location.href,
      referrer: document.referrer || "",
    });
    const corpo: Record<string, unknown> = {
      id_sessao: idDaSessaoDeRastreio(),
      tipo_evento: tipo,
      url_pagina: `${window.location.pathname}${window.location.search}`,
      utm: origem.utm,
      referrer_url: origem.referrer_url,
      landing_page: origem.landing_page,
    };
    if (origem.qa) corpo.qa = true;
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
