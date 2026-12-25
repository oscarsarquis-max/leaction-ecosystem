import { createRef } from "react";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GestaoContext, type GestaoCtx } from "../contexto";
import type { CustosVisao, ItemIngrediente, ItemResumo, Kit, SessaoInfo } from "../lib/api";
import { Sidebar } from "../shell/Sidebar";
import { Clientes, documentoTexto, documentoValido } from "./Cadastros";
import { Custos } from "./Custos";
import { Itens, saldoTexto } from "./Itens";

vi.mock("../lib/api", async () => {
  const atual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return {
    ...atual,
    carregarItens: vi.fn(),
    carregarItemIngrediente: vi.fn(),
    editarIngrediente: vi.fn(),
    carregarKit: vi.fn(),
    editarKit: vi.fn(),
    criarKit: vi.fn(),
    listarClientes: vi.fn(),
    criarCliente: vi.fn(),
    detalheCliente: vi.fn(),
    carregarCustos: vi.fn(),
  };
});
vi.mock("../lib/rastreio", async () => {
  const atual = await vi.importActual<typeof import("../lib/rastreio")>("../lib/rastreio");
  return { ...atual, registrarEvento: vi.fn() };
});

import { carregarCustos, carregarItemIngrediente, carregarItens, carregarKit, criarCliente, detalheCliente, editarIngrediente, editarKit, listarClientes } from "../lib/api";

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

function ctx(funcoes: string[] = ["ficha_tecnica", "menu_novo", "precos_duplos"]): GestaoCtx {
  return {
    sessao: SESSAO,
    search: "",
    navegar: vi.fn(),
    atualizarFluxo: vi.fn(),
    pode: (acao: string) => SESSAO.permissoes.includes(acao),
    definirTitulo: vi.fn(),
    funcoes,
  };
}

const ITENS: ItemResumo[] = [
  { id: "f", nome: "Farinha de trigo T65", tipo: "ingrediente", estoque: { saldo: "18400", unidade: "g" }, situacao_estoque: "ok", custo: { valor: "6.4978", por: "kg" }, receita_versao: null, usado_em: 4, kit_itens: null, preco_balcao: null },
  { id: "m", nome: "Manteiga sem sal", tipo: "ingrediente", estoque: { saldo: "800", unidade: "g" }, situacao_estoque: "acabando", custo: { valor: "48", por: "kg" }, receita_versao: null, usado_em: 3, kit_itens: null, preco_balcao: null },
  { id: "p", nome: "Pão rústico", tipo: "venda", estoque: null, situacao_estoque: null, custo: { valor: "4.163824", por: "peca" }, receita_versao: 3, usado_em: null, kit_itens: null, preco_balcao: "14.00" },
  { id: "b", nome: "Baguete", tipo: "venda", estoque: null, situacao_estoque: null, custo: { valor: "2.31", por: "peca" }, receita_versao: 2, usado_em: null, kit_itens: null, preco_balcao: "9.00" },
  { id: "g", nome: "Geleia 240 g", tipo: "comprado", estoque: { saldo: "12", unidade: "un" }, situacao_estoque: "ok", custo: { valor: "9.5", por: "un" }, receita_versao: null, usado_em: null, kit_itens: null, preco_balcao: "18.00" },
  { id: "k", nome: "Cesta de domingo", tipo: "kit", estoque: null, situacao_estoque: null, custo: { valor: "18.283824", por: "kit" }, receita_versao: null, usado_em: null, kit_itens: 3, preco_balcao: "39.90" },
];

const KIT: Kit = {
  id: "k",
  nome: "Cesta de domingo",
  familia_id: null,
  composicao: [
    { item_id: "p", nome: "Pão rústico", tipo: "venda", quantidade: "1", custo_unidade: "4.163824", custo: "4.163824" },
    { item_id: "b", nome: "Baguete", tipo: "venda", quantidade: "2", custo_unidade: "2.31", custo: "4.62" },
    { item_id: "g", nome: "Geleia 240 g", tipo: "comprado", quantidade: "1", custo_unidade: "9.5", custo: "9.5" },
  ],
  custos_unidade: { ingredientes: null, fixo_por_kg: null, fixo_rateado: null, embalagem: "0", outros: "0", total: "18.283824" },
  precos: {
    balcao: { regra: { tipo: "markup", valor: "2" }, origem: "produto", sugerido: "36.57", praticado: "39.90", praticado_origem: "manual", resultado: "21.616176", margem_real: "54.18" },
    revenda: null,
  },
};

afterEach(() => vi.clearAllMocks());

describe("FICHA-05 — textos", () => {
  it("saldo em kg, L ou un sem ponto flutuante", () => {
    expect(saldoTexto("18400", "g")).toBe("18,4 kg");
    expect(saldoTexto("850", "g")).toBe("0,9 kg");
    expect(saldoTexto("1500.5", "ml")).toBe("1,5 L");
    expect(saldoTexto("12", "un")).toBe("12 un");
  });
  it("CPF e CNPJ", () => {
    expect(documentoTexto("12345678000190")).toBe("12.345.678/0001-90");
    expect(documentoTexto("12345678900")).toBe("123.456.789-00");
    expect(documentoValido("123.456.789-00")).toBe(true);
    expect(documentoValido("1234")).toBe(false);
    expect(documentoValido("")).toBe(true);
  });
});

describe("FICHA-05 — menu novo", () => {
  function menu(funcoes: string[], path = "/itens") {
    return render(
      <GestaoContext.Provider value={ctx(funcoes)}>
        <Sidebar path={path} open etapas={null} sessao={SESSAO} onNavigate={vi.fn()} onSair={vi.fn()} onTrocarOrganizacao={vi.fn()} sidebarRef={createRef<HTMLElement>()} />
      </GestaoContext.Provider>,
    );
  }
  it("sem a chave, o menu de hoje", () => {
    menu([]);
    expect(screen.queryByText("Cadastro")).not.toBeInTheDocument();
    expect(screen.getByText("Fluxo da cozinha")).toBeInTheDocument();
  });
  it("RECIPO-12: com a chave, Hoje e os 6 grupos na ordem; Itens cai em Produtos", () => {
    menu(["menu_novo", "ficha_tecnica"]);
    const nomes = [...document.querySelectorAll(".nm > .nm-grupo, .nm > .nm-bloco > .nm-grupo")].map((e) => e.textContent?.trim());
    expect(nomes).toEqual(["Hoje", "Cadastro", "Produtos", "Operação", "Custos e preços", "Administrativo", "Relatórios"]);
    expect(screen.getByRole("link", { name: /Produtos/ })).toHaveAttribute("aria-current", "page");
    expect(screen.queryByText("Ajuda")).not.toBeInTheDocument();
  });
  it("RECIPO-12: o grupo da tela atual abre; os outros abrem no clique", async () => {
    menu(["menu_novo"], "/ingredientes");
    expect(screen.getByRole("link", { name: /Estoque/ })).toHaveAttribute("href", "/ingredientes");
    expect(screen.getByRole("link", { name: /Estoque/ })).toHaveAttribute("aria-current", "page");
    expect(screen.queryByRole("link", { name: /Clientes e fornecedores/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Cadastro/ }));
    expect(screen.getByRole("link", { name: /Clientes e fornecedores/ })).toHaveAttribute("href", "/parceiros");
  });
});

describe("FICHA-05 — Itens", () => {
  it("lista tudo, filtra por tipo e avisa o que está acabando", async () => {
    vi.mocked(carregarItens).mockResolvedValue(ITENS);
    render(
      <GestaoContext.Provider value={ctx()}>
        <Itens />
      </GestaoContext.Provider>,
    );
    expect(await screen.findByRole("button", { name: "Farinha de trigo T65" })).toBeInTheDocument();
    expect(screen.getByText("18,4 kg")).toBeInTheDocument();
    expect(screen.getByText("R$ 6,50 por kg")).toBeInTheDocument();
    expect(screen.getByText("acabando")).toBeInTheDocument();
    expect(screen.getByText("R$ 18,28 por kit")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Kits (1)" }));
    expect(screen.queryByRole("button", { name: "Farinha de trigo T65" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cesta de domingo" })).toBeInTheDocument();
  });

  it("kit: composição, custo somado sem float e salvar com quantidade em texto", async () => {
    vi.mocked(carregarItens).mockResolvedValue(ITENS);
    vi.mocked(carregarKit).mockResolvedValue(KIT);
    vi.mocked(editarKit).mockResolvedValue(KIT);
    render(
      <GestaoContext.Provider value={ctx()}>
        <Itens />
      </GestaoContext.Provider>,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Cesta de domingo" }));
    const painel = await screen.findByRole("dialog", { name: "Cesta de domingo" });
    expect(within(painel).getAllByText("R$ 18,28").length).toBeGreaterThan(0);
    expect(within(painel).getByText("R$ 36,57")).toBeInTheDocument();
    expect(within(painel).getByText("54,2 %")).toBeInTheDocument();
    const qtd = within(painel).getByLabelText("Quantidade de Baguete");
    await userEvent.clear(qtd);
    await userEvent.type(qtd, "0,5");
    await userEvent.click(within(painel).getByRole("button", { name: "Salvar kit" }));
    await waitFor(() =>
      expect(editarKit).toHaveBeenCalledWith("k", {
        nome: "Cesta de domingo",
        itens: [
          { item_id: "p", quantidade: "1" },
          { item_id: "b", quantidade: "0.5" },
          { item_id: "g", quantidade: "1" },
        ],
      }),
    );
  });

  it("ingrediente: fator, densidade e peso salvos em texto; fator menor que 1 é recusado", async () => {
    const ing: ItemIngrediente = {
      id: "f",
      nome: "Farinha de trigo T65",
      lotes: [],
      saldo: "18400",
      unidade: "g",
      custo_medio: "6.4978",
      vence_primeiro: null,
      usado_em: [],
      cadastro: { unidade_base: "g", fator_correcao: null, densidade_g_ml: null, peso_unidade_g: null, fornecedor_principal: "Moinho do Vale" },
    };
    vi.mocked(carregarItens).mockResolvedValue(ITENS);
    vi.mocked(carregarItemIngrediente).mockResolvedValue(ing);
    vi.mocked(editarIngrediente).mockResolvedValue({} as never);
    render(
      <GestaoContext.Provider value={ctx()}>
        <Itens soIngredientes />
      </GestaoContext.Provider>,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Farinha de trigo T65" }));
    const fc = await screen.findByLabelText(/Fator de correção padrão/);
    await userEvent.type(fc, "0,9");
    expect(screen.getByRole("alert")).toHaveTextContent("não pode ser menor que 1");
    await userEvent.clear(fc);
    await userEvent.type(fc, "1,25");
    await userEvent.type(screen.getByLabelText(/Densidade/), "1,03");
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(editarIngrediente).toHaveBeenCalledWith("f", { fator_correcao: "1.25", densidade_g_ml: "1.03", peso_unidade_g: null }));
  });
});

describe("FICHA-05 — Clientes", () => {
  it("cria cliente de revenda com o documento só em números", async () => {
    vi.mocked(listarClientes).mockResolvedValue([]);
    vi.mocked(criarCliente).mockResolvedValue({ id: "c1", nome: "Café Aurora", tipo: "revenda", documento: "56789012000134", contato: null, telefone: null, email: null, entrega: null, observacao: null, ativo: true, precos: [] });
    vi.mocked(detalheCliente).mockResolvedValue({ id: "c1", nome: "Café Aurora", tipo: "revenda", documento: "56789012000134", contato: null, telefone: null, email: null, entrega: null, observacao: null, ativo: true, precos: [] });
    render(
      <GestaoContext.Provider value={ctx()}>
        <Clientes />
      </GestaoContext.Provider>,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Novo cliente" }));
    await userEvent.click(screen.getByLabelText("Revenda"));
    await userEvent.type(screen.getByLabelText("Nome ou razão social"), "Café Aurora");
    await userEvent.type(screen.getByLabelText(/CPF ou CNPJ/), "56.789.012/0001-34");
    await userEvent.click(screen.getByRole("button", { name: "Salvar cliente" }));
    await waitFor(() =>
      expect(criarCliente).toHaveBeenCalledWith(expect.objectContaining({ tipo: "revenda", nome: "Café Aurora", documento: "56789012000134", telefone: null })),
    );
  });
});

describe("FICHA-05 — Custos com revenda", () => {
  const VISAO: CustosVisao = {
    parametros: { massa_mensal_kg: 100, regra: { tipo: "markup", valor: 3 }, regra_revenda: null, custo_fixo_total: 420, custo_fixo_por_kg: 4.2 },
    custos_fixos: [],
    familias: [],
    produtos: [],
  };
  it("sem a chave, nada de revenda", async () => {
    vi.mocked(carregarCustos).mockResolvedValue(VISAO);
    render(<Custos />);
    await screen.findByText("Regra de preço");
    expect(screen.queryByText("Regra de revenda")).not.toBeInTheDocument();
  });
  it("com precos_duplos, aparece a regra de revenda", async () => {
    vi.mocked(carregarCustos).mockResolvedValue(VISAO);
    render(
      <GestaoContext.Provider value={ctx()}>
        <Custos />
      </GestaoContext.Provider>,
    );
    expect(await screen.findByText("Regra de revenda")).toBeInTheDocument();
  });
});

describe("FICHA-05 — sobra negativa não aparece", () => {
  it("receita com peças informadas: sobra negativa vinda do arredondamento do peso cru fica escondida", async () => {
    const { FichaProduto } = await import("./Ficha");
    const spy = vi.spyOn(await import("../lib/api"), "carregarFicha");
    spy.mockResolvedValue({
      produto: { id: "p", nome: "Pão francês", familia: "Pães de sal", tipo: "venda" },
      versao: { numero: 1, publicada_em: "2026-12-02", tem_rascunho: false },
      ultimo_custo_em: null,
      linhas: [],
      totais: { peso_bruto: "8400", peso_liquido: "8400", custo_ingredientes: "27.845", custo_parcial: false },
      hidratacao: { total: null, so_agua: null },
      rendimento: { massa_total_g: "8400", perda_processo_pct: "5", perda_processo_g: "420", massa_dividir_g: "7980", sobra_g: "-44", pecas: 136, massa_peca_g: "59", perda_coccao_pct: "14", peso_final_peca_g: "50", gramas: null },
      custos_unidade: { ingredientes: "0.2", fixo_por_kg: null, fixo_rateado: null, embalagem: "0", outros: "0", total: "1.04" },
      precos: { balcao: null, revenda: null },
      modo_de_preparo: [],
      escala: null,
    });
    render(
      <GestaoContext.Provider value={ctx()}>
        <FichaProduto produtoId="p" />
      </GestaoContext.Provider>,
    );
    await screen.findByRole("heading", { name: "Pão francês", level: 1 });
    expect(screen.queryByText("Sobra")).not.toBeInTheDocument();
  });
});
