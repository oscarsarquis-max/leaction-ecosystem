import { createRef } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GestaoContext, type GestaoCtx } from "../contexto";
import type { FichaTecnica, SessaoInfo } from "../lib/api";
import { arredondar, gramas, numero, pct, reais, valorRegra } from "../lib/decimal";
import { activeNavId, trailFor } from "../shell/nav";
import { Sidebar } from "../shell/Sidebar";
import { FichaImpressao, FichaProduto } from "./Ficha";

vi.mock("../lib/api", async () => {
  const atual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return { ...atual, carregarFicha: vi.fn(), carregarFichas: vi.fn() };
});
vi.mock("../lib/rastreio", async () => {
  const atual = await vi.importActual<typeof import("../lib/rastreio")>("../lib/rastreio");
  return { ...atual, registrarEvento: vi.fn() };
});

import { carregarFicha } from "../lib/api";

const SESSAO: SessaoInfo = {
  usuario: "ana",
  nome: "Ana",
  admin_plataforma: false,
  papel: "dono",
  permissoes: ["ver_estoque", "lancar", "gerenciar_usuarios"],
  csrf: "c",
  fuso: "America/Sao_Paulo",
  organizacao: { id: "o1", nome: "Padaria Demonstração", nome_curto: "demo", cnpj: null, cnpj_formatado: null } as SessaoInfo["organizacao"],
  organizacoes: [],
  precisa_escolher_organizacao: false,
};

function ctx(extra: Partial<GestaoCtx> = {}): GestaoCtx {
  return {
    sessao: SESSAO,
    search: "",
    navegar: vi.fn(),
    atualizarFluxo: vi.fn(),
    pode: (acao: string) => SESSAO.permissoes.includes(acao),
    definirTitulo: vi.fn(),
    funcoes: ["ficha_tecnica"],
    ...extra,
  };
}

/** O Pão rústico das telas aprovadas, no contrato do servidor (valores sem arredondar). */
const PAO: FichaTecnica = {
  produto: { id: "p1", nome: "Pão rústico", familia: "Pão Rústico", tipo: "venda" },
  versao: { numero: 3, publicada_em: "2026-12-10", tem_rascunho: false },
  ultimo_custo_em: "2026-12-12",
  linhas: [
    { ingrediente_id: "f", nome: "Farinha de trigo T65", preparo_da_casa: false, unidade: "g", peso_bruto: "2800", fator_correcao: "1", peso_liquido: "2800", percentual_padeiro: "100", custo_kg: "6.50", custo: "18.20", sem_custo: false },
    { ingrediente_id: "a", nome: "Água", preparo_da_casa: false, unidade: "g", peso_bruto: "1960", fator_correcao: "1", peso_liquido: "1960", percentual_padeiro: "70", custo_kg: "0", custo: "0", sem_custo: false },
    { ingrediente_id: "l", nome: "Levain", preparo_da_casa: true, unidade: "g", peso_bruto: "560", fator_correcao: "1", peso_liquido: "560", percentual_padeiro: "20", custo_kg: "3.25", custo: "1.82", sem_custo: false },
    { ingrediente_id: "s", nome: "Sal", preparo_da_casa: false, unidade: "g", peso_bruto: "56", fator_correcao: "1", peso_liquido: "56", percentual_padeiro: "2", custo_kg: "3.00", custo: "0.168", sem_custo: false },
  ],
  totais: { peso_bruto: "5376", peso_liquido: "5376", custo_ingredientes: "20.188", custo_parcial: false },
  hidratacao: { total: "72.7272", so_agua: "70" },
  rendimento: {
    massa_total_g: "5376",
    perda_processo_pct: "5",
    perda_processo_g: "268.8",
    massa_dividir_g: "5107.2",
    pecas: 10,
    massa_peca_g: "510.72",
    perda_coccao_pct: "14",
    peso_final_peca_g: "439.2192",
    gramas: null,
  },
  custos_unidade: { ingredientes: "2.0188", fixo_por_kg: "4.20", fixo_rateado: "2.145024", embalagem: "0", outros: "0", total: "4.163824" },
  precos: {
    balcao: { regra: { tipo: "markup", valor: "3" }, origem: "familia", sugerido: "12.49", praticado: "14.00", praticado_origem: "loja", resultado: "9.836176", margem_real: "70.25840" },
    revenda: null,
  },
  modo_de_preparo: ["Misture a farinha e a água.", "Asse a 250 °C."],
  escala: null,
};

const PAO_24: FichaTecnica = {
  ...PAO,
  escala: {
    pedido: { pecas: 24 },
    fator: "2.4",
    linhas: [
      { ingrediente_id: "f", peso_bruto: "6720.0", peso_liquido: "6720.0", custo: "43.68" },
      { ingrediente_id: "a", peso_bruto: "4704.0", peso_liquido: "4704.0", custo: "0" },
      { ingrediente_id: "l", peso_bruto: "1344.0", peso_liquido: "1344.0", custo: "4.368" },
      { ingrediente_id: "s", peso_bruto: "134.4", peso_liquido: "134.4", custo: "0.4032" },
    ],
    massa_total_g: "12902.4",
    custo_ingredientes: "48.4512",
    custo_unidade: "4.163824",
  },
};

afterEach(() => vi.clearAllMocks());

describe("FICHA — números em texto decimal", () => {
  it("arredonda meia para cima sem ponto flutuante", () => {
    expect(arredondar("2.145024", 2)).toBe("2.15");
    expect(arredondar("17.525", 2)).toBe("17.53");
    expect(arredondar("0.005", 2)).toBe("0.01");
    expect(arredondar("1.005", 2)).toBe("1.01"); // em float daria 1,00
    expect(arredondar("439.2192", 1)).toBe("439.2");
    expect(arredondar("-0.004", 2)).toBe("0.00");
    expect(arredondar("abc", 2)).toBeNull();
  });
  it("formata no padrão brasileiro", () => {
    expect(gramas("5376")).toBe("5.376,0 g");
    expect(reais("4.163824")).toBe("R$ 4,16");
    expect(reais("1234567.891")).toBe("R$ 1.234.567,89");
    expect(pct("72.7272")).toBe("72,7 %");
    expect(numero(null, 2)).toBe("—");
    expect(valorRegra("3")).toBe("3,0");
    expect(valorRegra("2.50")).toBe("2,5");
  });
});

describe("FICHA — menu", () => {
  it("rota e título", () => {
    expect(activeNavId("/ficha")).toBe("ficha");
    expect(activeNavId("/ficha/p1")).toBe("ficha");
    expect(trailFor("/ficha/p1")).toEqual({ group: "Ficha técnica", page: "Ficha", secao: "Ficha técnica" });
  });

  function menu(funcoes: string[]) {
    return render(
      <GestaoContext.Provider value={ctx({ funcoes })}>
        <Sidebar
          path="/"
          open
          etapas={null}
          sessao={SESSAO}
          onNavigate={vi.fn()}
          onSair={vi.fn()}
          onTrocarOrganizacao={vi.fn()}
          sidebarRef={createRef<HTMLElement>()}
        />
      </GestaoContext.Provider>,
    );
  }

  it("sem a função ligada o menu é o de hoje", () => {
    menu([]);
    expect(screen.queryByRole("link", { name: "Ficha técnica" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Custos" })).toBeInTheDocument();
  });

  it("com a função ligada aparece Ficha técnica", () => {
    menu(["ficha_tecnica"]);
    expect(screen.getByRole("link", { name: "Ficha técnica" })).toHaveAttribute("href", "/ficha");
  });
});

describe("FICHA — ficha do produto", () => {
  it("mostra os números da ficha arredondados só na tela", async () => {
    vi.mocked(carregarFicha).mockResolvedValue(PAO);
    render(
      <GestaoContext.Provider value={ctx()}>
        <FichaProduto produtoId="p1" />
      </GestaoContext.Provider>,
    );
    expect(await screen.findByRole("heading", { name: "Pão rústico", level: 1 })).toBeInTheDocument();
    expect(screen.getAllByText("R$ 20,19").length).toBeGreaterThan(0);
    expect(screen.getAllByText("R$ 4,16").length).toBeGreaterThan(0);
    expect(screen.getByText("R$ 2,15")).toBeInTheDocument();
    expect(screen.getByText("R$ 12,49")).toBeInTheDocument();
    expect(screen.getByText("R$ 9,84")).toBeInTheDocument();
    expect(screen.getByText("70,3 %")).toBeInTheDocument();
    expect(screen.getAllByText("439,2 g").length).toBeGreaterThan(0);
    expect(screen.getByText("71,5 g por peça")).toBeInTheDocument();
    expect(screen.getByText("Markup 3,0 · da família")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Definir regra de revenda" })).toBeInTheDocument();
  });

  it("variação de porções pede ao servidor e mostra o resultado", async () => {
    vi.mocked(carregarFicha).mockResolvedValueOnce(PAO).mockResolvedValueOnce(PAO_24);
    render(
      <GestaoContext.Provider value={ctx()}>
        <FichaProduto produtoId="p1" />
      </GestaoContext.Provider>,
    );
    const campo = await screen.findByLabelText("Quero produzir");
    await userEvent.clear(campo);
    await userEvent.type(campo, "24");
    await userEvent.click(screen.getByRole("button", { name: "Calcular" }));
    await waitFor(() => expect(carregarFicha).toHaveBeenLastCalledWith("p1", { pecas: 24 }));
    expect(await screen.findByText("6.720,0 g")).toBeInTheDocument();
    expect(screen.getByText("12.902,4 g")).toBeInTheDocument();
    expect(screen.getByText("R$ 48,45")).toBeInTheDocument();
  });

  it("recusa quantidade inválida sem chamar o servidor", async () => {
    vi.mocked(carregarFicha).mockResolvedValue(PAO);
    render(
      <GestaoContext.Provider value={ctx()}>
        <FichaProduto produtoId="p1" />
      </GestaoContext.Provider>,
    );
    const campo = await screen.findByLabelText("Quero produzir");
    await userEvent.clear(campo);
    await userEvent.type(campo, "0");
    await userEvent.click(screen.getByRole("button", { name: "Calcular" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("maior que zero");
    expect(carregarFicha).toHaveBeenCalledTimes(1);
  });
});

describe("FICHA — impressão", () => {
  it("a resumida não tem nenhum valor em dinheiro", async () => {
    vi.mocked(carregarFicha).mockResolvedValue(PAO);
    const { container } = render(
      <GestaoContext.Provider value={ctx({ search: "?produto=p1&tipo=resumida" })}>
        <FichaImpressao />
      </GestaoContext.Provider>,
    );
    await screen.findByRole("heading", { name: "Pão rústico", level: 1 });
    const folha = container.querySelector(".ficha-folha");
    expect(folha).not.toBeNull();
    expect(folha!.textContent).not.toMatch(/R\$|custo|preço|margem/i);
    expect(folha!.textContent).toContain("2.800,0 g");
  });

  it("a completa traz custos e preços; a escala vai para a folha", async () => {
    vi.mocked(carregarFicha).mockResolvedValue(PAO_24);
    const { container } = render(
      <GestaoContext.Provider value={ctx({ search: "?produto=p1&tipo=completa&pecas=24" })}>
        <FichaImpressao />
      </GestaoContext.Provider>,
    );
    await screen.findByRole("heading", { name: "Pão rústico", level: 1 });
    expect(carregarFicha).toHaveBeenCalledWith("p1", { pecas: 24 });
    const texto = container.querySelector(".ficha-folha")!.textContent ?? "";
    expect(texto).toContain("Escala: 24 peças");
    expect(texto).toContain("6.720,0 g");
    expect(texto).toContain("R$ 48,45");
    expect(texto).toContain("R$ 12,49");
  });

  it("sem ver_estoque a completa vira resumida", async () => {
    vi.mocked(carregarFicha).mockResolvedValue(PAO);
    const { container } = render(
      <GestaoContext.Provider value={ctx({ search: "?produto=p1&tipo=completa", pode: () => false })}>
        <FichaImpressao />
      </GestaoContext.Provider>,
    );
    await screen.findByRole("heading", { name: "Pão rústico", level: 1 });
    expect(container.querySelector(".ficha-folha")!.textContent).not.toMatch(/R\$/);
  });
});

describe("FICHA-03 — sobra, negativo e escala pela Produção", () => {
  it("dinheiro negativo com sinal antes do R$", () => {
    expect(reais("-0.0859")).toBe("−R$ 0,09");
    expect(reais("-0.004")).toBe("R$ 0,00");
  });

  it("mostra a sobra de massa quando a divisão não é exata", async () => {
    vi.mocked(carregarFicha).mockResolvedValue({
      ...PAO,
      rendimento: { ...PAO.rendimento, perda_processo_g: "420", massa_dividir_g: "7980", pecas: 135, massa_peca_g: "59", sobra_g: "15" },
    });
    render(
      <GestaoContext.Provider value={ctx()}>
        <FichaProduto produtoId="p1" />
      </GestaoContext.Provider>,
    );
    expect(await screen.findByText("Sobra de massa")).toBeInTheDocument();
    expect(screen.getByText("15,0 g")).toBeInTheDocument();
  });

  it("sem sobra a linha não aparece", async () => {
    vi.mocked(carregarFicha).mockResolvedValue({ ...PAO, rendimento: { ...PAO.rendimento, sobra_g: "0" } });
    render(
      <GestaoContext.Provider value={ctx()}>
        <FichaProduto produtoId="p1" />
      </GestaoContext.Provider>,
    );
    await screen.findByRole("heading", { name: "Pão rústico", level: 1 });
    expect(screen.queryByText("Sobra de massa")).not.toBeInTheDocument();
  });
});
