import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as api from "../lib/api";
import type { OrdemProducao } from "../lib/api";
import { ConcluirOrdens } from "./Producao";

function ordem(parcial: Partial<OrdemProducao>): OrdemProducao {
  return {
    id: "o1", data: "2026-12-15", fornada_id: "f1", produto_id: "p1", produto: "Pão rústico", unidades: 40,
    origem: "programada", origem_rotulo: "Programada", situacao: "impressa", situacao_rotulo: "Impressa",
    pecas: null, massa_necessaria_g: null, massa: null, sem_receita: false, aviso: null, demanda_diferenca: null,
    diferenca_texto: null, observacao: null, via: 1, comanda_numero: 3, unidades_produzidas: null, concluida_em: null,
    ...parcial,
  };
}

afterEach(() => vi.restoreAllMocks());

describe("RECIPO-07 · concluir ordens", () => {
  it("vem com o planejado e envia todas as ordens de uma vez", async () => {
    const espiao = vi.spyOn(api, "concluirOrdens").mockResolvedValue({ ordens: [] });
    const salvou = vi.fn().mockResolvedValue(undefined);
    render(<ConcluirOrdens titulo="Manhã · 06:00" ordens={[ordem({}), ordem({ id: "o2", produto: "Baguete", unidades: 60 })]} onFechar={() => {}} onSalvou={salvou} />);
    expect(screen.getByRole("textbox", { name: /Pão rústico/ })).toHaveValue("40");
    fireEvent.change(screen.getByRole("textbox", { name: /Pão rústico/ }), { target: { value: "38" } });
    expect(screen.getByText(/2 a menos/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Motivo (opcional)"), { target: { value: "2 queimaram" } });
    fireEvent.click(screen.getByRole("button", { name: "Concluir 2 ordens" }));
    await waitFor(() => expect(salvou).toHaveBeenCalled());
    expect(espiao).toHaveBeenCalledWith([
      { id: "o1", unidades_produzidas: 38, observacao: "2 queimaram" },
      { id: "o2", unidades_produzidas: 60 },
    ]);
  });

  it("campo vazio não deixa concluir; ordem concluída abre como correção", () => {
    render(<ConcluirOrdens titulo="Pão rústico" ordens={[ordem({ situacao: "concluida", unidades_produzidas: 38 })]} onFechar={() => {}} onSalvou={async () => {}} />);
    expect(screen.getByRole("textbox", { name: /Pão rústico/ })).toHaveValue("38");
    fireEvent.change(screen.getByRole("textbox", { name: /Pão rústico/ }), { target: { value: "" } });
    expect(screen.getByRole("button", { name: "Salvar correção" })).toBeDisabled();
  });
});
