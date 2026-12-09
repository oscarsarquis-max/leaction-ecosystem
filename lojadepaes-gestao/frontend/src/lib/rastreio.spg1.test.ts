import { afterEach, describe, expect, it, vi } from "vitest";
import { comRastro, telaDoEndereco } from "./rastreio";

describe("SPG1 — uso do Recipes no Sponge", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("cada endereço vira uma tela, sem pageview (o funil de cadastro não muda)", () => {
    expect(telaDoEndereco("/")).toBe("hoje");
    expect(telaDoEndereco("/entradas/sem-nota")).toBe("entradas");
    expect(telaDoEndereco("/receitas/abc-123")).toBe("receitas");
    expect(telaDoEndereco("/producao/comanda")).toBe("producao");
    expect(telaDoEndereco("/gestao/custos")).toBe("custos");
    expect(telaDoEndereco("/gestao/plano")).toBe("plano");
    expect(telaDoEndereco("/gestao/usuarios")).toBe("configuracoes");
  });

  it("a ação só conta depois de dar certo e não leva dados da padaria", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const resposta = await comRastro(Promise.resolve({ id: "r1", nome: "Pão da casa" }), "receita_salvar");
    expect(resposta).toEqual({ id: "r1", nome: "Pão da casa" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const corpo = JSON.parse(String((fetchMock.mock.calls[0] as unknown[])[1] && ((fetchMock.mock.calls[0] as unknown[])[1] as RequestInit).body));
    expect(corpo.tipo_evento).toBe("receita_salvar");
    expect(corpo.dados).toBeUndefined();
    expect(JSON.stringify(corpo)).not.toContain("Pão da casa");

    fetchMock.mockClear();
    await expect(comRastro(Promise.reject(new Error("409")), "receita_salvar")).rejects.toThrow("409");
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
