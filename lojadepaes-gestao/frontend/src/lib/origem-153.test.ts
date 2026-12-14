import { describe, expect, it } from "vitest";
import { capturarOrigemSessao, QA_MAX_AGE, type MemoriaOrigem } from "./origem-sessao.ts";

function memoria(extra: Partial<MemoriaOrigem> = {}): MemoriaOrigem {
  return {
    origem: null,
    cookie: "",
    cookieGravado: "",
    ...extra,
  };
}

const HOST = "https://gestao.lojadepaes.com.br";

describe("origem da sessão do Recipes", () => {
  it("a UTM da primeira página sobrevive à navegação na sessão", () => {
    const guarda = memoria();
    const primeira = capturarOrigemSessao(guarda, {
      href: `${HOST}/?utm_source=teste&utm_medium=verificacao&utm_campaign=p153&token=segredo`,
      referrer: "https://news.example/a?email=pessoa%40padaria.com&ok=1",
    });
    const seguinte = capturarOrigemSessao(guarda, {
      href: `${HOST}/entradas`,
      referrer: `${HOST}/`,
    });
    expect(seguinte.utm.source).toBe("teste");
    expect(seguinte.utm.medium).toBe("verificacao");
    expect(seguinte.utm.campaign).toBe("p153");
    expect(seguinte.landing_page).toBe(primeira.landing_page);
    expect(seguinte.landing_page.includes("token")).toBe(false);
    expect(seguinte.referrer_url).toBe("https://news.example/a?ok=1");
  });

  it("sem UTM e sem referrer as três chaves ainda saem", () => {
    const bloco = capturarOrigemSessao(memoria(), { href: `${HOST}/`, referrer: "" });
    expect(bloco.utm).toEqual({ source: "", medium: "", campaign: "", content: "", term: "" });
    expect(bloco.referrer_url).toBe("");
    expect(bloco.landing_page).toBe(`${HOST}/`);
    expect(Object.prototype.hasOwnProperty.call(bloco, "utm")).toBe(true);
    expect(Object.prototype.hasOwnProperty.call(bloco, "referrer_url")).toBe(true);
    expect(Object.prototype.hasOwnProperty.call(bloco, "landing_page")).toBe(true);
  });

  it("qa=1 marca a sessão e grava o cookie por 30 dias", () => {
    const guarda = memoria();
    const bloco = capturarOrigemSessao(guarda, { href: `${HOST}/?qa=1`, referrer: "" });
    expect(bloco.qa).toBe(true);
    expect(guarda.cookieGravado).toContain(`qa=1; Max-Age=${QA_MAX_AGE}`);
    const depois = capturarOrigemSessao(memoria({ cookie: "qa=1" }), {
      href: `${HOST}/entradas`,
      referrer: "",
    });
    expect(depois.qa).toBe(true);
  });
});
