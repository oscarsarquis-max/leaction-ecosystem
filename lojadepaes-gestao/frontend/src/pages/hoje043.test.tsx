import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GestaoContext } from "../contexto";
import type { Hoje as HojeDados, SessaoInfo } from "../lib/api";
import { Hoje } from "./Hoje";

const SESSAO: SessaoInfo = {
  usuario: "ana",
  nome: "Ana",
  admin_plataforma: false,
  papel: "dono",
  permissoes: ["ver_hoje", "ver_estoque", "lancar"],
  csrf: "c",
  fuso: "America/Sao_Paulo",
  organizacao: null,
  organizacoes: [],
  precisa_escolher_organizacao: false,
};

function dados(fonte_loja: boolean): HojeDados {
  return {
    hoje: "2026-12-15",
    ate: "2026-12-28",
    dias: 14,
    fonte_loja,
    producao_hoje: [],
    fluxo: { etapas: [], proximo_passo: null, entradas_total: 1, entradas_pendentes: 0 },
    vence_em_7_dias: [],
    sem_saldo: [],
    compatibilidade: { ok: true, versao_loja: null, versao_conhecida: true, mensagem: null },
    fornadas: [],
    total_paes_fisicos: 0,
  };
}

function abrir(fonte_loja: boolean) {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation(async (url: string) =>
      String(url).includes("/custos") ? { ok: false, status: 500, json: async () => ({}) } : { ok: true, status: 200, json: async () => dados(fonte_loja) },
    ),
  );
  return render(
    <GestaoContext.Provider value={{ sessao: SESSAO, search: "", navegar: () => {}, atualizarFluxo: () => {}, pode: () => true }}>
      <Hoje />
    </GestaoContext.Provider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("GESTAO-043 — Hoje sem vazio ao lado de Áreas", () => {
  it("sem Loja integrada, Áreas vai para a coluna principal, em grade", async () => {
    const { container } = abrir(false);
    await screen.findByRole("heading", { name: "Áreas" });
    expect(container.querySelector(".hoje-principal .hoje-atalhos-largo")).not.toBeNull();
    expect(container.querySelector(".hoje-lateral .hoje-ordem-atalhos")).toBeNull();
  });
  it("com Loja integrada (Boulangerie), fica como hoje: Áreas na lateral", async () => {
    const { container } = abrir(true);
    await screen.findByRole("heading", { name: "Áreas" });
    expect(container.querySelector(".hoje-lateral .hoje-ordem-atalhos")).not.toBeNull();
    expect(container.querySelector(".hoje-atalhos-largo")).toBeNull();
  });
});
