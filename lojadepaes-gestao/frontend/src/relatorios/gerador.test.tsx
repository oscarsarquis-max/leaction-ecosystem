import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GestaoContext } from "../contexto";
import * as api from "../lib/api";
import type { SessaoInfo } from "../lib/api";
import dadosExemplo from "./dados-modelo-exemplo.json";
import { EditorModelo } from "./EditorModelo";
import { ListaRelatorios } from "./ListaRelatorios";
import { MODELO_VAZIO, mover, problemas, type DadosModelo, type ModeloSalvo } from "./modelos";
import { periodoPadrao } from "./periodo";
import { valorTexto } from "./Visao";

const SESSAO: SessaoInfo = {
  usuario: "ana", nome: "Ana", admin_plataforma: false, papel: "dono", permissoes: ["ver_estoque", "lancar", "gerenciar_usuarios"], csrf: "c",
  fuso: "America/Sao_Paulo", organizacao: null, organizacoes: [], precisa_escolher_organizacao: false,
};
const DADOS = dadosExemplo as unknown as DadosModelo;

function montar(no: React.ReactNode, navegar = vi.fn(), dono = true) {
  render(
    <GestaoContext.Provider value={{ sessao: SESSAO, search: "", navegar, atualizarFluxo: () => {}, pode: (a) => a !== "gerenciar_usuarios" || dono }}>
      {no}
    </GestaoContext.Provider>,
  );
  return navegar;
}

afterEach(() => vi.restoreAllMocks());

describe("RECIPO-09 · regras do modelo", () => {
  it("período padrão é o último fechado", () => {
    expect(periodoPadrao("diaria", "2026-12-16")).toEqual({ de: "2026-12-15", ate: "2026-12-15" });
    expect(periodoPadrao("semanal", "2026-12-16")).toEqual({ de: "2026-12-07", ate: "2026-12-13" });
    expect(periodoPadrao("mensal", "2026-12-16")).toEqual({ de: "2026-11-01", ate: "2026-11-30" });
    expect(periodoPadrao("semanal", "2026-12-14")).toEqual({ de: "2026-12-07", ate: "2026-12-13" });
  });
  it("mover troca a ordem das colunas", () => {
    expect(mover(["a", "b", "c"], 2, 0)).toEqual(["c", "a", "b"]);
    expect(mover(["a", "b"], 0, 5)).toEqual(["a", "b"]);
  });
  it("pede título, campo e gráfico de uma unidade só", () => {
    expect(problemas({ ...MODELO_VAZIO, titulo: "" })).toContain("Dê um título.");
    expect(problemas({ ...MODELO_VAZIO, titulo: "X", campos: [{ id: "produzido", grafico: true }, { id: "vendido_valor", grafico: true }] })).toContain(
      "O gráfico junta só campos da mesma unidade.",
    );
    expect(problemas({ ...MODELO_VAZIO, titulo: "X", agrupar: "produto", campos: [{ id: "compras", grafico: false }] })[0]).toMatch(/não se separa por produto/);
    expect(problemas({ ...MODELO_VAZIO, titulo: "Fechamento" })).toEqual([]);
  });
  it("formata só para mostrar", () => {
    expect(valorTexto("vendido_valor", "7555.3")).toBe("R$ 7.555,30");
    expect(valorTexto("produzido", "2819")).toBe("2.819");
    expect(valorTexto("diferenca", "-12")).toBe("−12");
    expect(valorTexto("diferenca", "3")).toBe("+3");
    expect(valorTexto("sobra", "2.5")).toBe("2,5");
    expect(valorTexto("sobra", null)).toBe("—");
  });
});

describe("RECIPO-09 · telas", () => {
  it("lista mostra o Resumo do dia e os personalizados com selo e autor", async () => {
    const salvo = { ...DADOS.modelo, id: "7b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d", criado_por: "Ana", criado_em: "2026-12-16T10:10:00-03:00", atualizado_em: "", editavel: true } as ModeloSalvo;
    vi.spyOn(api, "listarModelos").mockResolvedValue({ modelos: [salvo] });
    montar(<ListaRelatorios />);
    expect(await screen.findByText("Fechamento da semana")).toBeInTheDocument();
    expect(screen.getByText("Resumo do dia")).toBeInTheDocument();
    expect(screen.getByText("Personalizado")).toBeInTheDocument();
    expect(screen.getByText("criado por Ana em 16/12")).toBeInTheDocument();
    expect(screen.getByText("Dono e operador")).toBeInTheDocument();
  });

  it("monta, reordena pelas setas, agrupa e salva o modelo", async () => {
    vi.spyOn(api, "previaModelo").mockResolvedValue(DADOS);
    const criar = vi.spyOn(api, "criarModelo").mockResolvedValue({ ...DADOS.modelo, id: "novo-id" } as unknown as ModeloSalvo);
    const navegar = montar(<EditorModelo />);
    fireEvent.change(screen.getByLabelText("Como ele aparece na lista"), { target: { value: "Fechamento da semana" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "Compras (R$)" }));
    fireEvent.click(screen.getByRole("button", { name: "Mover Vendido (R$) para a esquerda" }));
    fireEvent.click(screen.getByLabelText("Produto", { exact: true }));
    expect(screen.getByRole("status")).toHaveTextContent("Compras (R$) saiu");
    fireEvent.click(screen.getByRole("checkbox", { name: "Operador" }));
    fireEvent.click(screen.getByRole("button", { name: "Salvar relatório" }));
    await waitFor(() => expect(criar).toHaveBeenCalled());
    expect(criar.mock.calls[0][0]).toEqual({
      titulo: "Fechamento da semana",
      periodicidade: "semanal",
      campos: [
        { id: "produzido", grafico: false },
        { id: "vendido_valor", grafico: true },
        { id: "custo_ingredientes", grafico: true },
      ],
      agrupar: "produto",
      grafico: "barras",
      papeis: ["dono", "operador"],
    });
    expect(navegar).toHaveBeenCalledWith("/relatorios/novo-id");
  });

  it("quem não é dono não monta relatório", () => {
    montar(<EditorModelo />, vi.fn(), false);
    expect(screen.getByText("Só o dono monta e edita relatórios.")).toBeInTheDocument();
  });
});
