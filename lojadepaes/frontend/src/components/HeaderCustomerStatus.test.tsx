import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HeaderCustomerStatus } from "./HeaderCustomerStatus";
import { identifyLibrary, verifyLibrary } from "../features/baker-library/libraryApi";
import { logoutHouseFidelity } from "../shop/houseFidelityApi";

vi.mock("../features/baker-library/libraryApi", () => ({
  identifyLibrary: vi.fn(),
  verifyLibrary: vi.fn(),
  cancelLibrarySubscription: vi.fn(),
}));

vi.mock("../shop/houseFidelityApi", () => ({
  fetchHouseFidelity: vi.fn(async () => null),
  logoutHouseFidelity: vi.fn(),
}));

function unidentifiedFetch() {
  return vi.fn(async (input: RequestInfo) => {
    if (String(input).includes("/api/v1/conta/situacao")) {
      return { ok: true, json: async () => ({ identified: false }) };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  });
}

describe("HeaderCustomerStatus", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.mocked(identifyLibrary).mockReset();
    vi.mocked(verifyLibrary).mockReset();
    vi.mocked(logoutHouseFidelity).mockReset();
  });

  it("abre no passo 1: avisa que comprar não exige entrar e não envia código ao abrir", async () => {
    vi.stubGlobal("fetch", unidentifiedFetch());
    const user = userEvent.setup();
    render(<HeaderCustomerStatus />);
    await user.click(await screen.findByRole("button", { name: "Identifique-se" }));
    expect(screen.getByText("Para comprar não precisa entrar.")).toBeInTheDocument();
    expect(screen.getByLabelText("Seu e-mail do cadastro")).toBeInTheDocument();
    expect(screen.queryByLabelText("Código do e-mail")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Receber código no e-mail" })).toBeEnabled();
    expect(screen.getByRole("link", { name: "Acesso administrativo" })).toHaveAttribute("href", "#acesso");
    expect(identifyLibrary).not.toHaveBeenCalled();
    expect(verifyLibrary).not.toHaveBeenCalled();
  });

  it("CPF → Receber código → código → Entrar (o caso da cliente)", async () => {
    vi.stubGlobal("fetch", unidentifiedFetch());
    vi.mocked(identifyLibrary).mockResolvedValue({ ok: true, email_masked: "r***@gmail.com" });
    vi.mocked(verifyLibrary).mockResolvedValue({ ok: true, identified: true } as never);
    const user = userEvent.setup();
    render(<HeaderCustomerStatus />);
    await user.click(await screen.findByRole("button", { name: "Identifique-se" }));
    await user.click(screen.getByRole("button", { name: "CPF" }));
    await user.type(screen.getByLabelText("Seu CPF"), "39053344705");
    await user.click(screen.getByRole("button", { name: "Receber código no e-mail" }));
    await waitFor(() => expect(identifyLibrary).toHaveBeenCalledWith({ cpf: "39053344705" }));
    expect(await screen.findByText(/Enviamos um código para r\*\*\*@gmail.com/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Código do e-mail"), "654321");
    await user.click(screen.getByRole("button", { name: "Entrar" }));
    await waitFor(() => {
      expect(verifyLibrary).toHaveBeenCalledWith({ cpf: "39053344705", code: "654321" });
    });
  });

  it("quem já tem o código entra sem pedir outro", async () => {
    vi.stubGlobal("fetch", unidentifiedFetch());
    vi.mocked(verifyLibrary).mockResolvedValue({ ok: true, identified: true } as never);
    const user = userEvent.setup();
    render(<HeaderCustomerStatus />);
    await user.click(await screen.findByRole("button", { name: "Identifique-se" }));
    await user.type(screen.getByLabelText("Seu e-mail do cadastro"), "ana@example.com");
    await user.click(screen.getByRole("button", { name: "Já tenho um código" }));
    await user.type(screen.getByLabelText("Código do e-mail"), "123456");
    await user.click(screen.getByRole("button", { name: "Entrar" }));
    await waitFor(() => {
      expect(verifyLibrary).toHaveBeenCalledWith({ email: "ana@example.com", code: "123456" });
    });
    expect(identifyLibrary).not.toHaveBeenCalled();
  });

  it("CPF inválido não envia código", async () => {
    vi.stubGlobal("fetch", unidentifiedFetch());
    const user = userEvent.setup();
    render(<HeaderCustomerStatus />);
    await user.click(await screen.findByRole("button", { name: "Identifique-se" }));
    await user.click(screen.getByRole("button", { name: "CPF" }));
    await user.type(screen.getByLabelText("Seu CPF"), "12345678900");
    await user.click(screen.getByRole("button", { name: "Receber código no e-mail" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Confira o CPF");
    expect(identifyLibrary).not.toHaveBeenCalled();
  });

  it("código errado explica e oferece reenviar sem disparar envio sozinho", async () => {
    vi.stubGlobal("fetch", unidentifiedFetch());
    vi.mocked(verifyLibrary).mockRejectedValue(new Error("código inválido"));
    const user = userEvent.setup();
    render(<HeaderCustomerStatus />);
    await user.click(await screen.findByRole("button", { name: "Identifique-se" }));
    await user.type(screen.getByLabelText("Seu e-mail do cadastro"), "ana@example.com");
    await user.click(screen.getByRole("button", { name: "Já tenho um código" }));
    await user.type(screen.getByLabelText("Código do e-mail"), "000000");
    await user.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Esse código não vale mais");
    expect(screen.getByRole("button", { name: "Reenviar código" })).toBeEnabled();
    expect(identifyLibrary).not.toHaveBeenCalled();
  });

  it("visitante autenticado sem assinatura não vê benefício inventado e pode sair", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo) => {
        if (String(input).includes("/api/v1/conta/situacao")) {
          return {
            ok: true,
            json: async () => ({
              identified: true,
              assinatura: { status: "none", status_label: "Sem assinatura", authorized: false },
              consultas_ia: { monthly_credits: 0, pack_credits: 0 },
              fidelidade: { enrolled: false, bread_credits: 0 },
            }),
          };
        }
        return { ok: false, status: 404, json: async () => ({}) };
      }),
    );
    vi.mocked(logoutHouseFidelity).mockResolvedValue({ ok: true });
    const user = userEvent.setup();
    render(<HeaderCustomerStatus />);
    await user.click(await screen.findByRole("button", { name: /Assinatura Sem assinatura/i }));
    expect(screen.getByRole("dialog", { name: "Situação da conta" })).toHaveTextContent(
      /Assinatura:\s*Sem assinatura/,
    );
    expect(screen.queryByText(/Assinatura ativa/i)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sair" }));
    await waitFor(() => {
      expect(logoutHouseFidelity).toHaveBeenCalled();
    });
  });
});
