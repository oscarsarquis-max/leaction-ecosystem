import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CodeSignIn } from "../components/CodeSignIn";
import { CartProvider, useCart } from "./CartContext";
import { trackEvent } from "./tracking";

vi.mock("./tracking", () => ({
  trackEvent: vi.fn(),
  trackPageview: vi.fn(),
  getTrackingSessionId: () => "00000000-0000-4000-8000-000000000000",
}));

vi.mock("../features/baker-library/libraryApi", () => ({
  identifyLibrary: vi.fn(async () => ({ ok: true, email_masked: "c***@exemplo.com" })),
  verifyLibrary: vi.fn(async () => ({ ok: true })),
}));

describe("eventos novos da Loja para o Sponge", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ items: [], lines: [] }), { status: 404 })),
    );
  });
  afterEach(() => {
    vi.mocked(trackEvent).mockClear();
    vi.unstubAllGlobals();
  });

  it("entrar por código: conta o pedido de código e a entrada, com o lugar, sem e-mail nem CPF", async () => {
    const user = userEvent.setup();
    render(<CodeSignIn onde="carrinho" onSignedIn={vi.fn()} />);
    await user.type(screen.getByLabelText("Seu e-mail do cadastro"), "cliente@exemplo.com");
    await user.click(screen.getByRole("button", { name: "Receber código no e-mail" }));
    await user.type(await screen.findByLabelText("Código do e-mail"), "123456");
    await user.click(screen.getByRole("button", { name: "Entrar" }));
    await waitFor(() => {
      expect(trackEvent).toHaveBeenCalledWith("entrar_codigo_sucesso", { dados: { onde: "carrinho" } });
    });
    expect(trackEvent).toHaveBeenCalledWith("entrar_codigo_pedir", { dados: { onde: "carrinho" } });
    expect(JSON.stringify(vi.mocked(trackEvent).mock.calls)).not.toContain("exemplo.com");
  });

  it("pôr no carrinho conta o pão e a quantidade", () => {
    const wrapper = ({ children }: { children: ReactNode }) => <CartProvider>{children}</CartProvider>;
    const { result } = renderHook(() => useCart(), { wrapper });
    act(() => {
      result.current.add("pao-rustico", "v1", 2);
    });
    expect(trackEvent).toHaveBeenCalledWith("carrinho_adicionar", {
      dados: { produto_id: "pao-rustico", quantidade: 2 },
    });
  });
});
