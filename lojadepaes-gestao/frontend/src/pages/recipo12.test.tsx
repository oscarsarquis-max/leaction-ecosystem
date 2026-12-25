import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { GestaoContext, type GestaoCtx } from "../contexto";
import type { FornecedorDetalhe, ItemResumo, ProdutoLinha, SessaoInfo } from "../lib/api";
import { comparar, dividirPor, margemPct, percentual, somar } from "../lib/decimal";
import { Catalogo, montarCatalogo, usoTexto } from "./Catalogo";
import { resumirFornecedores } from "./Parceiros";

vi.mock("../lib/api", async (orig) => {
  const real = await orig<typeof import("../lib/api")>();
  return { ...real, listarProdutos: vi.fn(), carregarItens: vi.fn() };
});
import { carregarItens, listarProdutos } from "../lib/api";

const SESSAO = {
  usuario_id: "u",
  nome: "Dono",
  papel: "dono",
  permissoes: ["ver_estoque", "lancar"],
  organizacoes: [],
  organizacao: { id: "o", nome: "Casa", segmento: "restaurante" },
  fuso: "America/Sao_Paulo",
} as unknown as SessaoInfo;

function ctx(): GestaoCtx {
  return { sessao: SESSAO, search: "", navegar: vi.fn(), atualizarFluxo: vi.fn(), pode: (a) => SESSAO.permissoes.includes(a), funcoes: ["menu_novo", "ficha_tecnica"] };
}

const produto = (id: string, nome: string, modalidade: "produzido" | "comprado", venda: boolean, comp: boolean): ProdutoLinha =>
  ({ id, nome, codigo: null, modalidade, uso_venda: venda, uso_componente: comp, familia_id: null, familia: "Pratos", unidade_venda: "un", ativo: true, selos: [], pendente: false, foto_url: null, tem_foto: false, foto_enviada_em: null, receita: null }) as ProdutoLinha;
const item = (id: string, nome: string, tipo: ItemResumo["tipo"], custo: ItemResumo["custo"], preco: string | null): ItemResumo =>
  ({ id, nome, tipo, estoque: null, situacao_estoque: null, custo, receita_versao: 1, usado_em: null, kit_itens: null, preco_balcao: preco }) as ItemResumo;

const PRODUTOS = [
  produto("a", "Alcatra acebolada", "produzido", true, false),
  produto("m", "Molho de tomate", "produzido", false, true),
  produto("f", "Feijão da casa", "produzido", true, true),
  produto("r", "Refrigerante lata", "comprado", true, false),
];
const ITENS = [
  item("x", "Sal", "ingrediente", { valor: "2.5", por: "kg" }, null),
  item("a", "Alcatra acebolada", "venda", { valor: "25.43", por: "peca" }, "49.9"),
  item("m", "Molho de tomate", "preparo", { valor: "12.1", por: "kg" }, null),
  item("f", "Feijão da casa", "venda", { valor: "3.2", por: "peca" }, "9"),
  item("r", "Refrigerante lata", "comprado", { valor: "3", por: "un" }, "6"),
  item("k", "Combo almoço", "kit", { valor: "28.43", por: "kit" }, "52"),
];

describe("RECIPO-12 — contas exatas", () => {
  it("soma, divide, compara, percentual e margem sem ponto flutuante", () => {
    expect(somar(["3194.60", "3193.97", "1383.95", "636.94"])).toBe("8409.4600000000");
    expect(dividirPor("10", 3)).toBe("3.3333333333");
    expect(comparar("3194.6", "3193.97")).toBe(1);
    expect(comparar("1.0", "1")).toBe(0);
    expect(percentual("3194.60", "8409.46")?.slice(0, 5)).toBe("37.98");
    expect(margemPct("49.90", "25.43")?.slice(0, 5)).toBe("49.03");
    expect(margemPct(null, "1")).toBeNull();
  });
});

describe("RECIPO-12 — Produtos", () => {
  it("tudo é produto: os ingredientes ficam fora, o tipo e o uso de cada um", () => {
    const linhas = montarCatalogo(PRODUTOS, ITENS);
    expect(linhas.map((l) => [l.nome, l.tipo, usoTexto(l)])).toEqual([
      ["Alcatra acebolada", "casa", "Vendido"],
      ["Molho de tomate", "casa", "Ingrediente de outras receitas"],
      ["Feijão da casa", "casa", "Vendido e ingrediente"],
      ["Refrigerante lata", "revenda", "Vendido"],
      ["Combo almoço", "kit", "Vendido"],
    ]);
  });

  it("lista com filtro por tipo e margem; o novo produto pergunta o tipo primeiro", async () => {
    vi.mocked(listarProdutos).mockResolvedValue({ filtro: "todos", produtos: PRODUTOS, familias: [] });
    vi.mocked(carregarItens).mockResolvedValue(ITENS);
    render(
      <GestaoContext.Provider value={ctx()}>
        <Catalogo />
      </GestaoContext.Provider>,
    );
    expect(await screen.findByRole("button", { name: "Alcatra acebolada" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sal" })).not.toBeInTheDocument();
    expect(screen.getByText("49 %")).toBeInTheDocument();
    expect(screen.getByText("R$ 12,10 por kg")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Kit (1)" }));
    expect(screen.queryByRole("button", { name: "Alcatra acebolada" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Combo almoço" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Novo produto" }));
    expect(screen.getByText("Que tipo de produto é?")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Tem receita/ }));
    expect(screen.getByText("Como ele é usado? (pode ser os dois)")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Vendido" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Ingrediente de outras receitas" })).not.toBeChecked();
  });
});

describe("RECIPO-12 — Clientes e fornecedores", () => {
  it("soma as compras do período por fornecedor, maior primeiro", () => {
    const f = (id: string, nome: string, entradas: [string, string][]): FornecedorDetalhe =>
      ({ id, nome, documento: null, contato: null, telefone: null, email: null, prazo_entrega: null, observacao: null, ativo: true, itens: [], entradas: entradas.map(([data, valor], i) => ({ id: `${id}${i}`, data, itens: 1, valor })) }) as FornecedorDetalhe;
    const r = resumirFornecedores(
      [f("h", "Hortifrúti", [["2026-12-20", "100.10"], ["2026-12-01", "50"]]), f("c", "Carnes", [["2026-12-21", "300"]]), f("v", "Vazio", [])],
      "2026-12-10",
    );
    expect(r.map((x) => [x.nome, x.total.slice(0, 6), x.compras, x.ultima])).toEqual([
      ["Carnes", "300.00", 1, "2026-12-21"],
      ["Hortifrúti", "100.10", 1, "2026-12-20"],
      ["Vazio", "0.0000", 0, null],
    ]);
  });
});
