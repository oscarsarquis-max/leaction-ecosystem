import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import type { Assinatura, Organizacao, SessaoInfo } from "../lib/api";

const ORG: Organizacao = {
  id: "org-9",
  nome: "Padaria da Ana",
  nome_curto: "padaria-da-ana",
  cnpj: null,
  cnpj_formatado: null,
  fonte_loja: false,
  papel: "dono",
};

function sessao(sobre: Partial<SessaoInfo> = {}): SessaoInfo {
  return {
    usuario: "ana@padaria.com",
    nome: "Ana",
    admin_plataforma: false,
    papel: "dono",
    permissoes: ["ver_hoje", "ver_estoque", "lancar", "ajustar", "juntar", "gerenciar_usuarios"],
    csrf: "c",
    fuso: "America/Sao_Paulo",
    organizacao: ORG,
    organizacoes: [ORG],
    precisa_escolher_organizacao: false,
    ...sobre,
  };
}

function assinatura(sobre: Partial<Assinatura> = {}): Assinatura {
  return {
    plano: "gratuito",
    limites: { receitas: 5, usuarios: 1, unidades: 1 },
    uso: { receitas: 4, usuarios: 1 },
    valido_ate: null,
    isenta: false,
    dados_completos: false,
    ...sobre,
  };
}

/** O catálogo do Hub (HUB-RECIPES-05), como o Gestão devolve em GET /planos. */
const CATALOGO = [
  { id: "gratuito", sku: "RECIPES_GRATUITO", nome: "Gratuito", preco: 0, receitas: 5, usuarios: 1, unidades: 1, itens: ["Até 5 receitas", "1 usuário", "Sem prazo"], destaque: null, vendavel: false, permite_mensal_avulso: false, permite_recorrencia: false },
  { id: "individual", sku: "RECIPES_INDIVIDUAL", nome: "Individual", preco: 29.9, receitas: 20, usuarios: 1, unidades: 1, itens: ["Até 20 receitas", "1 usuário"], destaque: null, vendavel: true, permite_mensal_avulso: true, permite_recorrencia: true },
  { id: "site", sku: "RECIPES_SITE", nome: "Site", preco: 139.9, receitas: 100, usuarios: 5, unidades: 1, itens: ["Até 100 receitas", "Até 5 usuários"], destaque: "Para equipes", vendavel: true, permite_mensal_avulso: true, permite_recorrencia: true },
  { id: "rede", sku: "RECIPES_REDE", nome: "Rede", preco: 329, receitas: null, usuarios: null, unidades: null, itens: ["Receitas sem limite", "Usuários sem limite", "Várias unidades em breve"], destaque: null, vendavel: true, permite_mensal_avulso: true, permite_recorrencia: true },
];

const FLUXO = { entradas_total: 0, entradas_pendentes: 0, proximo_passo: null, etapas: [] };
const PADARIA = { nome: "Padaria da Ana", razao_social: null, documento: null, endereco: null, telefone: null, responsavel: null };

type Resp = { status?: number; corpo: unknown };

function servir(rotas: Record<string, unknown | Resp | (() => unknown)>) {
  const fetchMock = vi.fn(async (url: string, init?: { method?: string; body?: string }) => {
    const caminho = url.split("?")[0];
    const chave = `${init?.method ?? "GET"} ${caminho}`;
    if (caminho === "/api/v1/tracking/enviar") return { ok: true, status: 204, json: async () => ({}) };
    const bruto = chave in rotas ? rotas[chave] : caminho in rotas ? rotas[caminho] : caminho === "/api/v1/planos" ? CATALOGO : undefined;
    if (bruto === undefined) return { ok: false, status: 404, json: async () => ({ detail: "não achei" }) };
    const valor = typeof bruto === "function" ? (bruto as () => unknown)() : bruto;
    if (valor && typeof valor === "object" && "corpo" in (valor as Resp)) {
      const r = valor as Resp;
      const status = r.status ?? 200;
      return { ok: status < 300, status, json: async () => r.corpo };
    }
    return { ok: true, status: 200, json: async () => valor };
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function mediaQuery(estreito: boolean) {
  vi.stubGlobal("matchMedia", (consulta: string) => ({
    matches: estreito && consulta.includes("max-width: 959px"),
    media: consulta,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
}

beforeEach(() => {
  window.history.replaceState(null, "", "/");
  mediaQuery(false);
});
afterEach(() => vi.unstubAllGlobals());

describe("Primeira padaria", () => {
  it("quem entrou sem padaria informa o nome e a padaria nasce no Gratuito", async () => {
    const semPadaria = sessao({ nome: "ana@padaria.com", organizacao: null, organizacoes: [], papel: null, permissoes: [], precisa_padaria: true });
    let criada = false;
    const fetchMock = servir({
      "/api/v1/auth/sessao": () => (criada ? sessao() : semPadaria),
      "POST /api/v1/padarias": () => {
        criada = true;
        return { corpo: { id: ORG.id } };
      },
      "/api/v1/fluxo": FLUXO,
      "/api/v1/hoje": { corpo: { detail: "x" }, status: 500 },
      "/api/v1/assinatura": assinatura({ uso: { receitas: 0, usuarios: 1 } }),
    });
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Bem-vindo ao Recipo" })).toBeInTheDocument();
    // o login (um e-mail) não vira sugestão de nome
    expect(screen.getByLabelText("Seu nome")).toHaveValue("");
    expect(await screen.findByText(/até 5 receitas e 1 usuário, sem prazo/)).toBeInTheDocument();
    const comecar = screen.getByRole("button", { name: "Começar" });
    expect(comecar).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Seu nome"), "Ana Souza");
    await userEvent.type(screen.getByLabelText("Nome do estabelecimento"), "Padaria da Ana");
    // RECIPO-10: sem o tipo de negócio, ainda não dá para começar
    expect(comecar).toBeDisabled();
    await userEvent.click(screen.getByRole("radio", { name: "Padaria ou confeitaria" }));
    await userEvent.click(comecar);
    expect(await screen.findByLabelText("Organização atual")).toHaveTextContent("Padaria da Ana");
    const post = fetchMock.mock.calls.find(([u, i]) => String(u).endsWith("/padarias") && i?.method === "POST");
    expect(JSON.parse(post![1]!.body!)).toEqual({ nome: "Padaria da Ana", nome_pessoa: "Ana Souza", segmento: "padaria" });
    // sem CNPJ, a barra não mostra "CNPJ null"
    expect(screen.getByLabelText("Organização atual")).not.toHaveTextContent("CNPJ");
    const track = fetchMock.mock.calls.find(([u, i]) => String(u).endsWith("/tracking/enviar") && String(i?.body).includes("cadastro_concluir"));
    expect(track).toBeTruthy();
  });

  it("o admin da plataforma continua vendo que não opera organização", async () => {
    servir({ "/api/v1/auth/sessao": sessao({ admin_plataforma: true, papel: null, permissoes: [], organizacao: null, organizacoes: [] }) });
    render(<App />);
    expect(await screen.findByText("Sua conta não opera nenhuma organização")).toBeInTheDocument();
  });
});

describe("Assinar no topo", () => {
  it("o dono no Gratuito vê o convite com o uso; perto do limite ele muda de cor", async () => {
    servir({ "/api/v1/auth/sessao": sessao(), "/api/v1/fluxo": FLUXO, "/api/v1/hoje": { status: 500, corpo: {} }, "/api/v1/assinatura": assinatura() });
    render(<App />);
    const botao = await screen.findByRole("button", { name: "Assinar. Plano Gratuito: 4 de 5 receitas." });
    expect(botao).toHaveTextContent("4/5 receitas");
    expect(botao).toHaveClass("is-perto");
    await userEvent.click(botao);
    expect(await screen.findByRole("heading", { name: "Plano", level: 1 })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/gestao/plano");
  });

  it("plano pago ou da casa não mostra o convite; operador nem carrega o plano", async () => {
    servir({ "/api/v1/auth/sessao": sessao(), "/api/v1/fluxo": FLUXO, "/api/v1/hoje": { status: 500, corpo: {} }, "/api/v1/assinatura": assinatura({ plano: "casa", isenta: true }) });
    const { unmount } = render(<App />);
    await screen.findByLabelText("Organização atual");
    await waitFor(() => expect(screen.queryByRole("button", { name: /Assinar/ })).not.toBeInTheDocument());
    unmount();

    const fetchMock = servir({
      "/api/v1/auth/sessao": sessao({ papel: "operador", permissoes: ["ver_hoje", "ver_estoque", "lancar"] }),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/hoje": { status: 500, corpo: {} },
    });
    render(<App />);
    const menu = await screen.findByRole("navigation", { name: "Menu da Gestão" });
    expect(within(menu).queryByRole("link", { name: "Plano" })).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes("/assinatura"))).toBe(false);
  });
});

describe("Tela Plano", () => {
  it("escolhe o plano aqui: sem dados, o passo pede os dados, grava e abre o pagamento daquele plano", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    const fetchMock = servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura(),
      "GET /api/v1/padaria": PADARIA,
      "PUT /api/v1/padaria": () => ({ ...PADARIA, razao_social: "Ana Pães LTDA", documento: "11.222.333/0001-81", endereco: "Rua A, 1", telefone: "11 99999-0000", responsavel: "Ana" }),
      "POST /api/v1/assinatura/checkout": { url: "https://actionhub.com.br/dashboard?checkout=abc" },
    });
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign, pathname: "/gestao/plano", search: "", origin: "http://localhost" });
    render(<App />);
    expect(await screen.findByText("Gratuito", { selector: ".plano-nome" })).toBeInTheDocument();
    expect(screen.getByRole("meter", { name: "Receitas" })).toHaveAttribute("aria-valuenow", "4");
    expect(screen.getByRole("heading", { name: "Escolha um plano" })).toBeInTheDocument();
    const grade = screen.getByRole("list", { name: "Planos do Recipo" });
    expect(within(grade).getByText("R$ 29,90")).toBeInTheDocument();
    expect(within(grade).getByText("R$ 139,90")).toBeInTheDocument();
    expect(within(grade).getByText("R$ 329,00")).toBeInTheDocument();
    expect(within(grade).getByText("Várias unidades em breve")).toBeInTheDocument();
    expect(within(grade).getByText("Seu plano hoje")).toBeInTheDocument();
    // o formulário não fica aberto no fim da página
    expect(screen.queryByRole("button", { name: "Gravar dados" })).not.toBeInTheDocument();

    await userEvent.click(within(grade).getByRole("button", { name: "Assinar Individual" }));
    const passo = await screen.findByRole("dialog");
    expect(passo).toHaveTextContent("Assinar o plano Individual");
    expect(passo).toHaveTextContent("R$ 29,90 por mês");
    expect(within(passo).getByRole("list", { name: "Etapas da assinatura" })).toHaveTextContent("PlanoDados de cobrançaPagamento");
    const seguir = within(passo).getByRole("button", { name: "Continuar para o pagamento" });
    expect(seguir).toBeDisabled();
    await userEvent.type(within(passo).getByLabelText("Razão social ou nome completo"), "Ana Pães LTDA");
    await userEvent.type(within(passo).getByLabelText("CPF ou CNPJ"), "11222333000181");
    await userEvent.type(within(passo).getByLabelText("Endereço"), "Rua A, 1");
    await userEvent.type(within(passo).getByLabelText("Telefone"), "11 99999-0000");
    await userEvent.type(within(passo).getByLabelText("Responsável"), "Ana");
    // a recorrência é escolha: sem escolher a forma de pagar, não segue
    expect(seguir).toBeDisabled();
    expect(within(passo).getByRole("group", { name: "Como você quer pagar?" })).toBeInTheDocument();
    expect(within(passo).getByRole("radio", { name: /Pagar um mês/ })).not.toBeChecked();
    expect(within(passo).getByRole("radio", { name: /Renovar automaticamente/ })).not.toBeChecked();
    await userEvent.click(within(passo).getByRole("radio", { name: /Pagar um mês/ }));
    expect(seguir).toBeEnabled();
    await userEvent.click(seguir);

    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://actionhub.com.br/dashboard?checkout=abc"));
    const put = fetchMock.mock.calls.find(([u, i]) => String(u).endsWith("/padaria") && i?.method === "PUT");
    expect(JSON.parse(put![1]!.body!)).toMatchObject({ razao_social: "Ana Pães LTDA", documento: "11222333000181", endereco: "Rua A, 1" });
    const checkout = fetchMock.mock.calls.find(([u, i]) => String(u).endsWith("/assinatura/checkout") && i?.method === "POST");
    expect(JSON.parse(checkout![1]!.body!)).toEqual({ sku: "RECIPES_INDIVIDUAL", recorrente: false });
    // gravar vem antes de abrir o pagamento
    expect(fetchMock.mock.calls.indexOf(put!)).toBeLessThan(fetchMock.mock.calls.indexOf(checkout!));
    expect(fetchMock.mock.calls.some(([u, i]) => String(u).endsWith("/tracking/enviar") && String(i?.body).includes("checkout_iniciar"))).toBe(true);
  });

  it("com os dados completos, o passo só confirma (sem gravar de novo) e abre o pagamento", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    const COMPLETA = { ...PADARIA, razao_social: "Ana Pães LTDA", documento: "529.982.247-25", endereco: "Rua A, 1", telefone: "11 99999-0000", responsavel: "Ana" };
    const fetchMock = servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura({ dados_completos: true }),
      "GET /api/v1/padaria": COMPLETA,
      "POST /api/v1/assinatura/checkout": { url: "https://actionhub.com.br/dashboard?checkout=site" },
    });
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign, pathname: "/gestao/plano", search: "", origin: "http://localhost" });
    render(<App />);
    expect(await screen.findByText("Ana Pães LTDA · 529.982.247-25")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Assinar Site" }));
    const passo = await screen.findByRole("dialog");
    expect(passo).toHaveTextContent("529.982.247-25");
    expect(within(passo).queryByLabelText("CPF ou CNPJ")).not.toBeInTheDocument();
    await userEvent.click(within(passo).getByRole("radio", { name: /Renovar automaticamente/ }));
    await userEvent.click(within(passo).getByRole("button", { name: "Continuar para o pagamento" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://actionhub.com.br/dashboard?checkout=site"));
    const checkout = fetchMock.mock.calls.find(([u, i]) => String(u).endsWith("/assinatura/checkout") && i?.method === "POST");
    expect(JSON.parse(checkout![1]!.body!)).toEqual({ sku: "RECIPES_SITE", recorrente: true });
    expect(fetchMock.mock.calls.some(([u, i]) => String(u).endsWith("/padaria") && i?.method === "PUT")).toBe(false);
  });

  it("no plano pago: mudar para baixo é secundário, para cima é principal; Gratuito explica o cancelamento", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura({ plano: "site", limites: { receitas: 100, usuarios: 5, unidades: 1 }, uso: { receitas: 12, usuarios: 3 }, valido_ate: "2027-01-02", dados_completos: true }),
      "GET /api/v1/padaria": PADARIA,
    });
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Mudar de plano" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mudar para Individual" })).not.toHaveClass("is-primary");
    expect(screen.getByRole("button", { name: "Assinar Rede" })).toHaveClass("is-primary");
    // recorrente indefinido: o Gratuito diz que volta quando o período acabar
    expect(screen.getByText("Volta sozinho quando o período pago acabar")).toBeInTheDocument();
  });

  it("pago por período e perto de vencer: aviso com Renovar e o passo já sugere pagar mais um mês", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    const em3dias = new Date(Date.now() + 3 * 86_400_000).toISOString().slice(0, 10);
    const COMPLETA = { ...PADARIA, razao_social: "Ana Pães LTDA", documento: "529.982.247-25", endereco: "Rua A, 1", telefone: "11 99999-0000", responsavel: "Ana" };
    servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura({ plano: "individual", limites: { receitas: 20, usuarios: 1, unidades: 1 }, valido_ate: em3dias, recorrente: false, dados_completos: true }),
      "GET /api/v1/padaria": COMPLETA,
    });
    render(<App />);
    expect(await screen.findByText(/renovação manual/)).toBeInTheDocument();
    expect(screen.getByText(/O plano Individual vale até/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Renovar mais um mês" }));
    const passo = await screen.findByRole("dialog");
    expect(passo).toHaveTextContent("Renovar o plano Individual");
    expect(within(passo).getByRole("radio", { name: /Pagar um mês/ })).toBeChecked();
    expect(within(passo).getByRole("button", { name: "Continuar para o pagamento" })).toBeEnabled();
  });

  it("na volta do pagamento confere até o plano mudar", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    window.history.replaceState(null, "", "/gestao/plano?pago=1");
    let vezes = 0;
    servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": () => {
        vezes += 1;
        return vezes < 4
          ? assinatura({ dados_completos: true })
          : assinatura({ plano: "site", limites: { receitas: 100, usuarios: 5, unidades: 1 }, valido_ate: "2027-01-02", dados_completos: true });
      },
      "GET /api/v1/padaria": PADARIA,
    });
    render(<App />);
    expect(await screen.findByText(/Pagamento enviado/)).toBeInTheDocument();
    await vi.advanceTimersByTimeAsync(16000);
    expect(await screen.findByText(/o plano Site está ativo/)).toBeInTheDocument();
    expect(screen.getByText(/R\$ 139,90 por mês · pago até 02\/01\/2027/)).toBeInTheDocument();
    vi.useRealTimers();
  });

  it("plano da casa não oferece assinar", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura({ plano: "casa", isenta: true, limites: { receitas: null, usuarios: null, unidades: null }, uso: { receitas: 12, usuarios: 2 } }),
      "GET /api/v1/padaria": PADARIA,
    });
    render(<App />);
    expect(await screen.findByText("Plano da casa", { selector: ".plano-nome" })).toBeInTheDocument();
    expect(screen.getByText("Sem limite e sem cobrança.")).toBeInTheDocument();
    expect(screen.getByText("12 · sem limite")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /assinar/i })).not.toBeInTheDocument();
  });

  it("operador que abre /gestao/plano volta para Hoje", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    servir({
      "/api/v1/auth/sessao": sessao({ papel: "operador", permissoes: ["ver_hoje", "ver_estoque", "lancar"] }),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/hoje": { status: 500, corpo: {} },
    });
    render(<App />);
    await waitFor(() => expect(window.location.pathname).toBe("/"));
  });
});

describe("Limite do plano", () => {
  it("um 409 limite_plano em qualquer tela abre o aviso com Ver planos", async () => {
    window.history.replaceState(null, "", "/gestao/locais");
    servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura(),
      "/api/v1/locais": {
        status: 409,
        corpo: { detail: { codigo: "limite_plano", mensagem: "Seu plano permite até 5 receitas." } },
      },
    });
    render(<App />);
    const dialogo = await screen.findByRole("dialog");
    expect(dialogo).toHaveTextContent("Seu plano permite até 5 receitas.");
    expect(dialogo).toHaveTextContent("O que já existe continua funcionando.");
    await userEvent.click(within(dialogo).getByRole("button", { name: "Ver planos" }));
    await waitFor(() => expect(window.location.pathname).toBe("/gestao/plano"));
  });
});

describe("Validade do plano", () => {
  it("validade com data e hora (UTC) aparece como o dia em Brasília, sem NaN", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura({ plano: "individual", limites: { receitas: 20, usuarios: 1, unidades: 1 }, valido_ate: "2027-01-04T02:30:00+00:00", recorrente: false, dados_completos: true }),
      "GET /api/v1/padaria": PADARIA,
    });
    render(<App />);
    expect(await screen.findByText(/pago até 03\/01\/2027 · renovação manual/)).toBeInTheDocument();
    expect(screen.queryByText(/NaN/)).not.toBeInTheDocument();
  });
});

describe("Dados da padaria: CPF e erros", () => {
  it("GET com campos extras (booleano, tipo do documento) não quebra o Gravar e não vão no PUT", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    const fetchMock = servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura(),
      "GET /api/v1/padaria": { ...PADARIA, dados_completos: false, documento_tipo: null },
      "PUT /api/v1/padaria": { ...PADARIA, telefone: "85 99999-0000", dados_completos: false, documento_tipo: null },
    });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Preencher" }));
    await userEvent.type(screen.getByLabelText("Telefone"), "85 99999-0000");
    await userEvent.click(screen.getByRole("button", { name: "Gravar dados" }));
    expect(await screen.findByText("Dados gravados.")).toBeInTheDocument();
    const put = fetchMock.mock.calls.find(([u, i]) => String(u).endsWith("/padaria") && i?.method === "PUT");
    const corpo = JSON.parse(put![1]!.body!);
    expect(Object.keys(corpo).sort()).toEqual(["documento", "endereco", "nome", "razao_social", "responsavel", "telefone"]);
    expect(corpo.telefone).toBe("85 99999-0000");
  });

  it("aceita CPF (pessoa física) e mostra a mensagem do servidor quando recusa", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    let vez = 0;
    const fetchMock = servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura(),
      "GET /api/v1/padaria": PADARIA,
      "PUT /api/v1/padaria": () => {
        vez += 1;
        return vez === 1
          ? { status: 422, corpo: { detail: { codigo: "documento_invalido", mensagem: "CPF inválido: confira os dígitos." } } }
          : { corpo: { ...PADARIA, razao_social: "Ana Souza", documento: "529.982.247-25" } };
      },
    });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Preencher" }));
    const campo = screen.getByLabelText("CPF ou CNPJ");
    expect(screen.getByText(/CPF se você trabalha como pessoa física/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Razão social ou nome completo"), "Ana Souza");
    await userEvent.type(campo, "52998224700");
    await userEvent.click(screen.getByRole("button", { name: "Gravar dados" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("CPF inválido: confira os dígitos.");
    await userEvent.clear(campo);
    await userEvent.type(campo, "52998224725");
    await userEvent.click(screen.getByRole("button", { name: "Gravar dados" }));
    expect(await screen.findByText("Dados gravados.")).toBeInTheDocument();
    expect(campo).toHaveValue("529.982.247-25");
    const puts = fetchMock.mock.calls.filter(([u, i]) => String(u).endsWith("/padaria") && i?.method === "PUT");
    expect(JSON.parse(puts[1][1]!.body!)).toMatchObject({ documento: "52998224725" });
  });

  it("erro do servidor sem mensagem diz o código e que os dados continuam na tela", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura(),
      "GET /api/v1/padaria": PADARIA,
      "PUT /api/v1/padaria": { status: 500, corpo: {} },
    });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Preencher" }));
    await userEvent.type(screen.getByLabelText("Responsável"), "Ana");
    await userEvent.click(screen.getByRole("button", { name: "Gravar dados" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("O servidor falhou ao gravar (erro 500). Seus dados continuam na tela");
    expect(screen.getByLabelText("Responsável")).toHaveValue("Ana");
  });
});

describe("Planos vindos do Hub (GESTAO-036)", () => {
  it("um plano criado no Hub aparece sozinho, com os itens e o destaque escritos no criador", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    const comNovo = [
      ...CATALOGO.slice(0, 2),
      { id: "padaria_plus", sku: "RECIPES_PLUS", nome: "Padaria Plus", preco: 59.9, receitas: 40, usuarios: 2, unidades: 1, itens: ["Até 40 receitas", "2 usuários", "Suporte por WhatsApp"], destaque: "Novo", vendavel: true, permite_mensal_avulso: true, permite_recorrencia: true },
      ...CATALOGO.slice(2),
    ];
    servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura(),
      "GET /api/v1/padaria": PADARIA,
      "/api/v1/planos": comNovo,
    });
    render(<App />);
    const grade = await screen.findByRole("list", { name: "Planos do Recipo" });
    await within(grade).findByText("Padaria Plus");
    expect(within(grade).getByText("R$ 59,90")).toBeInTheDocument();
    expect(within(grade).getByText("Suporte por WhatsApp")).toBeInTheDocument();
    expect(within(grade).getByText("Novo")).toBeInTheDocument();
    expect(within(grade).getByText("Para equipes")).toBeInTheDocument();
    expect(within(grade).getByRole("button", { name: "Assinar Padaria Plus" })).toBeInTheDocument();
  });

  it("plano que só aceita renovação automática: a forma já vem marcada e não há Pix", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    const soRecorrente = CATALOGO.map((p) => (p.id === "site" ? { ...p, permite_mensal_avulso: false } : p));
    const COMPLETA = { ...PADARIA, razao_social: "Ana Pães LTDA", documento: "529.982.247-25", endereco: "Rua A, 1", telefone: "11 99999-0000", responsavel: "Ana" };
    servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura({ dados_completos: true }),
      "GET /api/v1/padaria": COMPLETA,
      "/api/v1/planos": soRecorrente,
    });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Assinar Site" }));
    const passo = await screen.findByRole("dialog");
    expect(within(passo).queryByRole("radio", { name: /Pagar um mês/ })).not.toBeInTheDocument();
    expect(within(passo).getByRole("radio", { name: /Renovar automaticamente/ })).toBeChecked();
    expect(within(passo).getByRole("button", { name: "Continuar para o pagamento" })).toBeEnabled();
  });

  it("se o catálogo não carregar, avisa e mantém o plano atual na tela", async () => {
    window.history.replaceState(null, "", "/gestao/plano");
    servir({
      "/api/v1/auth/sessao": sessao(),
      "/api/v1/fluxo": FLUXO,
      "/api/v1/assinatura": assinatura(),
      "GET /api/v1/padaria": PADARIA,
      "/api/v1/planos": { status: 503, corpo: { detail: { codigo: "catalogo_indisponivel", mensagem: "Os planos estão indisponíveis agora." } } },
    });
    render(<App />);
    expect(await screen.findByText("Os planos estão indisponíveis agora.")).toBeInTheDocument();
    expect(screen.getByText("Gratuito", { selector: ".plano-nome" })).toBeInTheDocument();
  });
});
