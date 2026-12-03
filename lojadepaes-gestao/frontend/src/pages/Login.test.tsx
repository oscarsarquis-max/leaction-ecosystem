import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Login } from "./Login";

const SESSAO = {
  usuario: "ana@padaria.com",
  nome: "Ana",
  admin_plataforma: false,
  papel: "dono",
  permissoes: [],
  csrf: "c",
  fuso: "America/Sao_Paulo",
  organizacao: null,
  organizacoes: [],
  precisa_escolher_organizacao: false,
  precisa_padaria: true,
};

type Rota = { status: number; corpo?: unknown };

function servir(rotas: Record<string, Rota | Rota[]>) {
  const fila: Record<string, Rota[]> = Object.fromEntries(
    Object.entries(rotas).map(([k, v]) => [k, Array.isArray(v) ? [...v] : [v]]),
  );
  const fetchMock = vi.fn(async (url: string, _init?: { body?: string }) => {
    const caminho = url.split("?")[0];
    if (caminho === "/api/v1/tracking/enviar") return { ok: true, status: 204, json: async () => ({}) };
    const lista = fila[caminho];
    const r = lista && lista.length > 1 ? lista.shift()! : lista?.[0];
    if (!r) return { ok: false, status: 404, json: async () => ({ detail: "não achei" }) };
    return { ok: r.status >= 200 && r.status < 300, status: r.status, json: async () => r.corpo ?? {} };
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function chamadas(fetchMock: ReturnType<typeof servir>, caminho: string) {
  return fetchMock.mock.calls.filter(([url]) => String(url).split("?")[0] === caminho);
}

afterEach(() => vi.unstubAllGlobals());

describe("Entrar por código (GESTAO-030)", () => {
  it("não tem senha: pede só o e-mail e explica a conta grátis", () => {
    servir({});
    render(<Login onEntrou={vi.fn()} />);
    expect(screen.queryByLabelText(/senha/i)).not.toBeInTheDocument();
    expect(screen.getByLabelText("E-mail ou usuário")).toBeInTheDocument();
    expect(screen.getByText(/conta grátis nasce no primeiro acesso/)).toBeInTheDocument();
  });

  it("o admin entra pelo usuário (sem @): o código vai para o e-mail dele", async () => {
    const fetchMock = servir({ "/api/v1/auth/codigo": { status: 204 } });
    render(<Login onEntrou={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("E-mail ou usuário"), "Oscar");
    await userEvent.click(screen.getByRole("button", { name: "Enviar código" }));
    expect(await screen.findByText(/para o e-mail do usuário/)).toBeInTheDocument();
    expect(JSON.parse(chamadas(fetchMock, "/api/v1/auth/codigo")[0][1]!.body!)).toEqual({ email: "oscar" });
  });

  it("só envia com e-mail válido", async () => {
    servir({});
    render(<Login onEntrou={vi.fn()} />);
    const botao = screen.getByRole("button", { name: "Enviar código" });
    expect(botao).toBeDisabled();
    await userEvent.type(screen.getByLabelText("E-mail ou usuário"), "ana@padaria");
    expect(botao).toBeDisabled();
    await userEvent.type(screen.getByLabelText("E-mail ou usuário"), ".com");
    expect(botao).toBeEnabled();
  });

  it("pede o código, recebe e entra com a sessão", async () => {
    const fetchMock = servir({
      "/api/v1/auth/codigo": { status: 204 },
      "/api/v1/auth/entrar-codigo": { status: 200, corpo: SESSAO },
    });
    const aoEntrar = vi.fn();
    render(<Login onEntrou={aoEntrar} />);
    await userEvent.type(screen.getByLabelText("E-mail ou usuário"), "  Ana@Padaria.com ");
    await userEvent.click(screen.getByRole("button", { name: "Enviar código" }));

    expect(await screen.findByRole("heading", { name: "Digite o código" })).toBeInTheDocument();
    expect(screen.getByText("ana@padaria.com")).toBeInTheDocument();
    expect(JSON.parse(chamadas(fetchMock, "/api/v1/auth/codigo")[0][1]!.body!)).toEqual({ email: "ana@padaria.com" });

    await userEvent.type(screen.getByLabelText("Código de acesso"), "la-7k2p9q");
    expect(screen.getByLabelText("Código de acesso")).toHaveValue("LA-7K2P9Q");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    await waitFor(() => expect(aoEntrar).toHaveBeenCalledWith(SESSAO));
    expect(JSON.parse(chamadas(fetchMock, "/api/v1/auth/entrar-codigo")[0][1]!.body!)).toEqual({
      email: "ana@padaria.com",
      codigo: "LA-7K2P9Q",
    });
  });

  it("código errado mostra o erro e não entra", async () => {
    servir({
      "/api/v1/auth/codigo": { status: 204 },
      "/api/v1/auth/entrar-codigo": { status: 401, corpo: { detail: "Código inválido ou vencido." } },
    });
    const aoEntrar = vi.fn();
    render(<Login onEntrou={aoEntrar} />);
    await userEvent.type(screen.getByLabelText("E-mail ou usuário"), "ana@padaria.com");
    await userEvent.click(screen.getByRole("button", { name: "Enviar código" }));
    await userEvent.type(await screen.findByLabelText("Código de acesso"), "123");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Código inválido ou vencido.");
    expect(aoEntrar).not.toHaveBeenCalled();
  });

  it("código vencido: explica e libera um código novo na hora, sem esperar os 60 s", async () => {
    const fetchMock = servir({
      "/api/v1/auth/codigo": { status: 204 },
      "/api/v1/auth/entrar-codigo": {
        status: 401,
        corpo: { detail: { codigo: "codigo_vencido", mensagem: "Código vencido." } },
      },
    });
    render(<Login onEntrou={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("E-mail ou usuário"), "homologador@leaction.com.br");
    await userEvent.click(screen.getByRole("button", { name: "Enviar código" }));
    expect(await screen.findByText(/vale por 30 minutos/)).toBeInTheDocument();
    expect(screen.getByText(/este aparelho fica conectado por/)).toHaveTextContent("30 dias");
    await userEvent.type(screen.getByLabelText("Código de acesso"), "482913");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Este código venceu.");
    expect(screen.queryByRole("button", { name: /Reenviar código/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Enviar código novo" }));
    await waitFor(() => expect(chamadas(fetchMock, "/api/v1/auth/codigo")).toHaveLength(2));
    expect(await screen.findByRole("button", { name: "Entrar" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("reenviar espera 60 s; trocar e-mail volta ao começo", async () => {
    servir({ "/api/v1/auth/codigo": { status: 204 } });
    render(<Login onEntrou={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("E-mail ou usuário"), "ana@padaria.com");
    await userEvent.click(screen.getByRole("button", { name: "Enviar código" }));
    expect(await screen.findByRole("button", { name: /Reenviar código \(\d+ s\)/ })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Trocar e-mail" }));
    expect(screen.getByLabelText("E-mail ou usuário")).toHaveValue("ana@padaria.com");
  });

  it("muitos pedidos (429) avisam para esperar", async () => {
    servir({ "/api/v1/auth/codigo": { status: 429, corpo: { detail: "muitas tentativas" } } });
    render(<Login onEntrou={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("E-mail ou usuário"), "ana@padaria.com");
    await userEvent.click(screen.getByRole("button", { name: "Enviar código" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Aguarde alguns minutos");
  });
});
