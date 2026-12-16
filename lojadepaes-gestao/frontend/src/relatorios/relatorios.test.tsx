import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GestaoContext } from "../contexto";
import * as api from "../lib/api";
import type { SessaoInfo } from "../lib/api";
import { decimalDigitado, quantidade } from "./formato";
import { atalhoDe, intervaloDo, tituloPeriodo } from "./periodo";
import { RelatoriosPage } from "./RelatoriosPage";
import exemplo from "./resumo-exemplo.json";
import type { ResumoRelatorio, VendasDia } from "./tipos";

const SESSAO: SessaoInfo = {
  usuario: "ana", nome: "Ana", admin_plataforma: false, papel: "dono", permissoes: ["ver_estoque", "lancar"], csrf: "c",
  fuso: "America/Sao_Paulo", organizacao: null, organizacoes: [], precisa_escolher_organizacao: false,
};
const RESUMO = exemplo as unknown as ResumoRelatorio;

function abrir(pode = true) {
  return render(
    <GestaoContext.Provider value={{ sessao: SESSAO, search: "", navegar: () => {}, atualizarFluxo: () => {}, pode: () => pode }}>
      <RelatoriosPage />
    </GestaoContext.Provider>,
  );
}

afterEach(() => vi.restoreAllMocks());

describe("REL-01 · formatação sem perder precisão", () => {
  it("quantidade só arredonda para mostrar", () => {
    expect(quantidade("154242.2756498616154881828722", "g")).toBe("154,242 kg");
    expect(quantidade("2488.7", "ml")).toBe("2,489 L");
    expect(quantidade("390", "g")).toBe("390 g");
    expect(quantidade("12.5", "g")).toBe("12,5 g");
    expect(quantidade("26", "un")).toBe("26 un");
  });
  it("texto digitado vira decimal", () => {
    expect(decimalDigitado("9,50")).toBe("9.50");
    expect(decimalDigitado("1.250,5")).toBe("1250.5");
    expect(decimalDigitado("0.95")).toBe("0.95");
    expect(decimalDigitado("abc")).toBeNull();
  });
  it("períodos", () => {
    expect(intervaloDo("ontem", "2026-12-16")).toEqual({ de: "2026-12-15", ate: "2026-12-15" });
    expect(intervaloDo("7dias", "2026-12-16")).toEqual({ de: "2026-12-09", ate: "2026-12-15" });
    expect(intervaloDo("mes", "2026-12-16")).toEqual({ de: "2026-12-01", ate: "2026-12-16" });
    expect(atalhoDe("2026-12-15", "2026-12-15", "2026-12-16")).toBe("ontem");
    expect(tituloPeriodo("2026-12-15", "2026-12-15")).toBe("terça, 15 de dezembro");
    expect(tituloPeriodo("2026-12-01", "2026-12-15")).toBe("1 a 15 de dezembro");
    expect(tituloPeriodo("2026-11-28", "2026-12-04")).toBe("28 de novembro a 4 de dezembro");
  });
});

describe("REL-01 · tela", () => {
  it("mostra o resumo com os totais que vieram do servidor", async () => {
    vi.spyOn(api, "carregarResumo").mockResolvedValue(RESUMO);
    abrir();
    expect(await screen.findByRole("heading", { name: "Resumo de terça, 15 de dezembro" })).toBeInTheDocument();
    expect(screen.getAllByText("R$ 497,07").length).toBeGreaterThan(1);
    expect(screen.getAllByText("R$ 555,00").length).toBeGreaterThan(1);
    expect(screen.getByText("1 ordem ainda não foi concluída.")).toBeInTheDocument();
    expect(screen.getByText("98,000 kg de 154,242 kg")).toBeInTheDocument();
  });

  it("lança as vendas do dia como texto decimal", async () => {
    vi.spyOn(api, "carregarResumo").mockResolvedValue(RESUMO);
    const dia: VendasDia = {
      data: "2026-12-15", editavel: true, lancado_por: null, lancado_em: null,
      linhas: [{ produto_id: "fr", produto: "Pão francês", produzido: 406, vendido: null, preco: null, preco_sugerido: "0.95" }],
    };
    vi.spyOn(api, "carregarVendasDia").mockResolvedValue(dia);
    const salvar = vi.spyOn(api, "salvarVendasDia").mockResolvedValue(dia);
    abrir();
    fireEvent.click(await screen.findByRole("button", { name: "Corrigir vendas do dia" }));
    const vendido = await screen.findByRole("textbox", { name: /Vendido/ });
    expect(screen.getByRole("textbox", { name: /Preço/ })).toHaveValue("0,95");
    fireEvent.change(vendido, { target: { value: "380" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar vendas" }));
    await waitFor(() => expect(salvar).toHaveBeenCalledWith({ data: "2026-12-15", linhas: [{ produto_id: "fr", vendido: "380", preco: "0.95" }] }));
  });

  it("quem só consulta não lança vendas", async () => {
    vi.spyOn(api, "carregarResumo").mockResolvedValue(RESUMO);
    abrir(false);
    await screen.findByRole("heading", { name: "Resumo de terça, 15 de dezembro" });
    expect(screen.queryByRole("button", { name: "Corrigir vendas do dia" })).toBeNull();
  });
});
