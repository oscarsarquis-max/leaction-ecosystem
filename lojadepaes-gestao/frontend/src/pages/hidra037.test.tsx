import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GestaoContext } from "../contexto";
import type { HidratacaoReceita, ReceitaFicha, SessaoInfo } from "../lib/api";
import { fonteCompleta, gramas1, normalizarPct, pctTexto } from "../lib/agua";
import { AguaTaco } from "../shell/AguaTaco";
import { EditorReceita } from "./Receitas";

vi.mock("../lib/api", async () => {
  const atual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return {
    ...atual,
    detalheReceita: vi.fn(),
    salvarReceita: vi.fn(),
    situacaoGigio: vi.fn(async () => ({ disponivel: false, motivo: "desligado", usadas: 0, limite: 30 })),
    publicarReceita: vi.fn(),
    buscarIngredientes: vi.fn(),
    sugerirIngrediente: vi.fn(async () => []),
    editarIngrediente: vi.fn(),
    buscarUmidade: vi.fn(),
  };
});

import { buscarUmidade, detalheReceita, editarIngrediente, salvarReceita } from "../lib/api";

const SESSAO: SessaoInfo = {
  usuario: "ana",
  nome: "Ana",
  admin_plataforma: false,
  papel: "dono",
  permissoes: ["ver_estoque", "lancar"],
  csrf: "c",
  fuso: "America/Sao_Paulo",
  organizacao: null,
  organizacoes: [],
  precisa_escolher_organizacao: false,
};

const OVOS_TACO = { pct: "75.60", fonte: "TACO 4ª ed.", numero: 489, descricao: "Ovo, de galinha, inteiro, cru" };

/** O Bolo de fubá da demo, com os números que o HIDRA-02 devolveu (leite 86,70 e ovos 75,60). */
const BOLO: HidratacaoReceita = {
  farinha_g: 450,
  agua_g: 463.32,
  percentual: 103,
  agua_so_agua_g: 0,
  percentual_so_agua: 0,
  origens: [
    { nome: "Fubá mimoso", agua_g: 0, tipo: "ingrediente" },
    { nome: "Leite integral", agua_g: 312.12, tipo: "ingrediente" },
    { nome: "Ovos", agua_g: 151.2, tipo: "ingrediente" },
  ],
  pendentes: [],
};

function ficha(hidratacao: HidratacaoReceita): ReceitaFicha {
  return {
    id: "r1",
    produto_id: "p1",
    produto: "Bolo de fubá",
    cultura_viva: false,
    ingrediente_id: null,
    situacao: "rascunho",
    versao: 1,
    rendimento_quantidade: 1,
    rendimento_unidade: "un",
    rendimento: null,
    peso_unidade_g: null,
    perda_percentual: 0,
    formato: null,
    unidades_desejadas: null,
    modo_fazer: [""],
    selos: ["rascunho"],
    linhas: [],
    total_massa_g: 1500,
    custo_total: null,
    custo_parcial: false,
    linhas_sem_custo: 0,
    custo_por_unidade: null,
    perdas: null,
    modo_rendimento: "unidades",
    rendimento_massa: null,
    hidratacao,
  } as unknown as ReceitaFicha;
}

function renderizar() {
  return render(
    <GestaoContext.Provider
      value={{ sessao: SESSAO, search: "", navegar: vi.fn(), atualizarFluxo: () => {}, pode: () => true, definirTitulo: () => {} }}
    >
      <EditorReceita produtoId="p1" />
    </GestaoContext.Provider>,
  );
}

async function abrirAba(usuario: ReturnType<typeof userEvent.setup>, nome: string) {
  const abas = await screen.findByRole("group", { name: "Partes da receita" });
  await usuario.click(within(abas).getByRole("button", { name: nome }));
}

beforeEach(() => {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: String(query).includes("1024"),
    media: query,
    onchange: null,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    addListener: () => undefined,
    removeListener: () => undefined,
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia;
});

afterEach(() => {
  vi.clearAllMocks();
});

describe("teor de água em texto, sem ponto flutuante (GESTAO-037)", () => {
  it("normaliza vírgula, aceita até 2 casas e recusa a 3ª sem arredondar", () => {
    expect(normalizarPct("75,6")).toBe("75.6");
    expect(normalizarPct("75.60")).toBe("75.60");
    expect(normalizarPct(" 86,7 % ")).toBe("86.7");
    expect(normalizarPct("0,1")).toBe("0.1");
    expect(normalizarPct("100")).toBe("100");
    expect(normalizarPct("100,00")).toBe("100.00");
    expect(normalizarPct("75,605")).toBeNull();
    expect(normalizarPct("100,01")).toBeNull();
    expect(normalizarPct("101")).toBeNull();
    expect(normalizarPct("-1")).toBeNull();
    expect(normalizarPct("abc")).toBeNull();
  });

  it("mostra o mesmo valor, só sem zeros à direita", () => {
    expect(pctTexto("75.60")).toBe("75,6 %");
    expect(pctTexto("86.70")).toBe("86,7 %");
    expect(pctTexto("100.00")).toBe("100 %");
    expect(pctTexto("0.10")).toBe("0,1 %");
    expect(pctTexto("90")).toBe("90 %");
    expect(pctTexto("2.75")).toBe("2,75 %");
    expect(gramas1(312.12)).toBe("312,1 g");
    expect(fonteCompleta("TACO 4ª ed.", 489)).toBe("TACO 4ª ed., nº 489");
    expect(fonteCompleta("TBCA-USP C0044G", null)).toBe("TBCA-USP C0044G");
  });
});

describe("hidratação com a origem da água (GESTAO-037)", () => {
  it("o Revisar mostra o total, de onde vem a água e a hidratação só com a água lançada", async () => {
    vi.mocked(detalheReceita).mockResolvedValue(ficha(BOLO));
    vi.mocked(salvarReceita).mockImplementation(async () => ficha(BOLO));
    const usuario = userEvent.setup();
    renderizar();
    await abrirAba(usuario, "Revisar");
    const fato = screen.getByText("Hidratação", { selector: "dt" }).parentElement as HTMLElement;
    expect(fato).toHaveTextContent("103 %");
    expect(fato).toHaveTextContent("463,3 g de água para 450 g de farinha");
    const origens = within(fato).getByRole("list", { name: "De onde vem a água" });
    const itens = within(origens).getAllByRole("listitem");
    expect(itens).toHaveLength(2);
    expect(itens[0]).toHaveTextContent("Leite integral312,1 g");
    expect(itens[1]).toHaveTextContent("Ovos151,2 g");
    expect(fato).toHaveTextContent("Só a água lançada: 0 %");
  });

  it("só com água lançada, não repete a lista nem o 'só a água'", async () => {
    const pao: HidratacaoReceita = {
      farinha_g: 1000,
      agua_g: 670,
      percentual: 67,
      agua_so_agua_g: 670,
      percentual_so_agua: 67,
      origens: [{ nome: "Água", agua_g: 670, tipo: "agua" }],
      pendentes: [],
    };
    vi.mocked(detalheReceita).mockResolvedValue(ficha(pao));
    vi.mocked(salvarReceita).mockImplementation(async () => ficha(pao));
    const usuario = userEvent.setup();
    renderizar();
    await abrirAba(usuario, "Revisar");
    const fato = screen.getByText("Hidratação", { selector: "dt" }).parentElement as HTMLElement;
    expect(fato).toHaveTextContent("67 %");
    expect(within(fato).queryByRole("list")).not.toBeInTheDocument();
    expect(fato).not.toHaveTextContent("Só a água lançada");
  });

  it("na formulação, a TACO sugere; 'Usar' grava o texto exato da tabela e a hidratação se atualiza", async () => {
    const antes: HidratacaoReceita = {
      farinha_g: 450,
      agua_g: 312.12,
      percentual: 69.4,
      agua_so_agua_g: 0,
      percentual_so_agua: 0,
      origens: [{ nome: "Leite integral", agua_g: 312.12, tipo: "ingrediente" }],
      pendentes: [{ ingrediente_id: "ing-ovos", nome: "Ovos", sugerida: OVOS_TACO }],
    };
    vi.mocked(detalheReceita).mockResolvedValueOnce(ficha(antes)).mockResolvedValue(ficha(BOLO));
    vi.mocked(salvarReceita).mockImplementation(async () => ficha(antes));
    vi.mocked(editarIngrediente).mockResolvedValue({} as never);
    const usuario = userEvent.setup();
    renderizar();
    const rodape = await screen.findByRole("region", { name: "Resumo da receita" });
    expect(rodape).toHaveTextContent("Hidratação 69,4 %");
    const bloco = screen.getByText("1 ingrediente sem água informada").closest("details") as HTMLElement;
    await usuario.click(within(bloco).getByText("1 ingrediente sem água informada"));
    expect(bloco).toHaveTextContent("TACO sugere 75,6 %");
    expect(bloco).toHaveTextContent("Ovo, de galinha, inteiro, cru (nº 489)");
    await usuario.click(within(bloco).getByRole("button", { name: "Usar 75,6 %" }));
    expect(editarIngrediente).toHaveBeenCalledWith("ing-ovos", { agua_pct: "75.60", agua_fonte: "TACO 4ª ed., nº 489" });
    await waitFor(() => expect(rodape).toHaveTextContent("Hidratação 103 %"));
    expect(screen.queryByText("1 ingrediente sem água informada")).not.toBeInTheDocument();
  });
});

describe("teor de água no ingrediente (GESTAO-037)", () => {
  function montar(props: Partial<Parameters<typeof AguaTaco>[0]> = {}) {
    const onGravado = vi.fn();
    render(
      <AguaTaco
        ingredienteId="i1"
        nome="Iogurte natural"
        atual={null}
        fonte={null}
        sugerida={null}
        podeEditar
        onGravado={onGravado}
        {...props}
      />,
    );
    return onGravado;
  }

  it("escolher uma linha da TACO grava o valor e a fonte dela, sem passar por número", async () => {
    vi.mocked(buscarUmidade).mockResolvedValue([
      { numero: 448, descricao: "Iogurte, natural", umidade_pct: "90.00", fonte: "TACO 4ª ed." },
      { numero: 449, descricao: "Iogurte, natural, desnatado", umidade_pct: "89.20", fonte: "TACO 4ª ed." },
    ]);
    vi.mocked(editarIngrediente).mockResolvedValue({ id: "i1" } as never);
    const usuario = userEvent.setup();
    const onGravado = montar();
    expect(screen.getByText("Não informado: não entra na hidratação.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Informar" }));
    const linha = await screen.findByRole("button", { name: /Iogurte, natural, desnatado/ });
    await usuario.click(linha);
    expect(screen.getByLabelText("Água (%)")).toHaveValue("89,20");
    expect(screen.getByText("Fonte: TACO 4ª ed., nº 449.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Gravar" }));
    expect(editarIngrediente).toHaveBeenCalledWith("i1", { agua_pct: "89.20", agua_fonte: "TACO 4ª ed., nº 449" });
    expect(buscarUmidade).toHaveBeenCalledWith("Iogurte natural");
    await waitFor(() => expect(onGravado).toHaveBeenCalled());
  });

  it("valor à mão vira 'manual'; a 3ª casa é recusada antes de enviar", async () => {
    vi.mocked(buscarUmidade).mockResolvedValue([]);
    vi.mocked(editarIngrediente).mockResolvedValue({ id: "i1" } as never);
    const usuario = userEvent.setup();
    montar({ sugerida: { pct: "90.00", fonte: "TACO 4ª ed.", numero: 448, descricao: "Iogurte, natural" } });
    await usuario.click(screen.getByRole("button", { name: "Escolher outro" }));
    const campo = screen.getByLabelText("Água (%)");
    await usuario.type(campo, "88,555");
    expect(screen.getByText("Use um número de 0 a 100 com até 2 casas, como 75,6.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Gravar" })).toBeDisabled();
    await usuario.clear(campo);
    await usuario.type(campo, "88,5");
    await usuario.click(screen.getByRole("button", { name: "Gravar" }));
    expect(editarIngrediente).toHaveBeenCalledWith("i1", { agua_pct: "88.5", agua_fonte: "manual" });
  });

  it("farinha, água e preparo explicam por que o teor não se aplica e não oferecem botão", () => {
    const { rerender } = render(
      <AguaTaco ingredienteId="i1" nome="Farinha" atual={null} fonte={null} sugerida={null} papel="farinha" podeEditar onGravado={vi.fn()} />,
    );
    expect(screen.getByText("Farinha conta como seca na hidratação.")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    rerender(<AguaTaco ingredienteId="i1" nome="Levain" atual={null} fonte={null} sugerida={null} papel="preparo" podeEditar onGravado={vi.fn()} />);
    expect(screen.getByText("A água vem da receita deste preparo.")).toBeInTheDocument();
  });

  it("valor gravado mostra a fonte e deixa tirar da hidratação", async () => {
    vi.mocked(buscarUmidade).mockResolvedValue([]);
    vi.mocked(editarIngrediente).mockResolvedValue({ id: "i1" } as never);
    const usuario = userEvent.setup();
    montar({ atual: "75.60", fonte: "TACO 4ª ed., nº 489" });
    expect(screen.getByText("75,6 %")).toBeInTheDocument();
    expect(screen.getByText(/TACO 4ª ed., nº 489/)).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Alterar" }));
    expect(screen.getByLabelText("Água (%)")).toHaveValue("75,60");
    expect(screen.getByText("Fonte: TACO 4ª ed., nº 489.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Gravar" }));
    expect(editarIngrediente).toHaveBeenCalledWith("i1", { agua_pct: "75.60", agua_fonte: "TACO 4ª ed., nº 489" });
    await usuario.click(await screen.findByRole("button", { name: "Alterar" }));
    await usuario.click(screen.getByRole("button", { name: "Tirar da hidratação" }));
    expect(editarIngrediente).toHaveBeenCalledWith("i1", { agua_pct: null, agua_fonte: null });
  });
});
