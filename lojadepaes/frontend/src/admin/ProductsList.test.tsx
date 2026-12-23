import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProductsList } from "./ProductsList";

function json(data: unknown, status = 200) {
  return { ok: status < 400, status, text: async () => JSON.stringify(data) };
}

const money = (cents: number) => ({ cents, currency: "BRL" });
const base = { is_available: true, updated_at: "2026-12-23T00:00:00Z", thumbnail_url: null };
const items = [
  { ...base, id: "kit-1", name: "Kit Natal", slug: "kit", editorial_status: "published", from_price: money(6500), kind: "kit", promo_theme: "natal" },
  { ...base, id: "p-1", name: "Pão de Canela", slug: "canela", editorial_status: "published", from_price: money(7000), kind: "bread", showcase_position: 1 },
  { ...base, id: "p-2", name: "Pão de Café", slug: "cafe", editorial_status: "published", from_price: money(7000), kind: "bread", is_available: false, showcase_position: 2 },
  { ...base, id: "p-3", name: "Pão de Frutas", slug: "frutas", editorial_status: "published", from_price: money(7000), kind: "bread" },
  { ...base, id: "p-4", name: "Pão rascunho", slug: "rasc", editorial_status: "draft", from_price: money(0), kind: "bread" },
];
const slots = Array.from({ length: 10 }, (_, index) => ({
  position: index + 1,
  product_id: index === 0 ? "p-1" : index === 1 ? "p-2" : null,
  product: null,
}));

function setup() {
  const fetchMock = vi.fn(async (input: RequestInfo, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/admin/showcase")) return json({ slots });
    if (url.includes("/admin/showcase/slots/3") && init?.method === "PUT") {
      return json({ slots: slots.map((slot) => (slot.position === 3 ? { ...slot, product_id: "p-3" } : slot)) });
    }
    if (url.includes("/admin/showcase/slots/2/move")) {
      return json({ slots: slots.map((slot) => (slot.position === 1 ? { ...slot, product_id: "p-2" } : slot.position === 2 ? { ...slot, product_id: "p-1" } : slot)) });
    }
    if (url.includes("/admin/products/p-4") && init?.method === "DELETE") return json({ result: "deleted" });
    if (url.includes("/admin/products/p-3") && init?.method === "DELETE") return json({ result: "archived" });
    if (url.includes("/admin/products")) return json({ items, page: 1, page_size: 50, total: items.length });
    return json({ detail: "x" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  const onOpen = vi.fn();
  render(
    <ProductsList
      filters={{ query: "", status: "", available: "" }}
      data={null}
      loading={false}
      error={null}
      onChange={() => undefined}
      onSubmit={(event) => event.preventDefault()}
      onNew={() => undefined}
      onOpen={onOpen}
      onPage={() => undefined}
      onRefresh={() => undefined}
    />,
  );
  return { fetchMock, onOpen };
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("produtos numa visão só", () => {
  it("kit no destaque, vitrine na ordem com detalhe, e o resto fora da vitrine", async () => {
    const { onOpen } = setup();
    const destaque = (await screen.findByRole("heading", { name: /Destaque no topo da loja/ })).closest("section")!;
    expect(within(destaque).getByText("Kit Natal")).toBeInTheDocument();
    const vitrine = screen.getByRole("heading", { name: /Vitrine, na ordem da loja \(2 de 10\)/ }).closest("section")!;
    expect(within(vitrine).queryByText("Kit Natal")).not.toBeInTheDocument();
    expect(within(vitrine).getByText(/a partir de .*70,00 · indisponível/)).toBeInTheDocument();
    const fora = screen.getByRole("heading", { name: /Fora da vitrine/ }).closest("section")!;
    expect(within(fora).getByText("Pão de Frutas")).toBeInTheDocument();
    expect(within(fora).queryByText("Kit Natal")).not.toBeInTheDocument();
    await userEvent.setup().click(within(vitrine).getByRole("button", { name: "Pão de Canela" }));
    expect(onOpen).toHaveBeenCalledWith("p-1");
  });

  it("põe na vitrine na primeira posição livre e sobe um pão", async () => {
    const { fetchMock } = setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Pôr na vitrine" }));
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/admin/showcase/slots/3"),
      expect.objectContaining({ method: "PUT" }),
    );
    await user.click(screen.getByRole("button", { name: "Subir Pão de Café" }));
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/admin/showcase/slots/2/move"),
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("apaga rascunho com confirmação e filtra pela busca", async () => {
    const { fetchMock } = setup();
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Apagar Pão rascunho" }));
    expect(confirmSpy).toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/admin/products/p-4"), expect.objectContaining({ method: "DELETE" }));
    await user.type(screen.getByRole("searchbox", { name: "Buscar produto" }), "frutas");
    const fora = screen.getByRole("heading", { name: /Fora da vitrine/ }).closest("section")!;
    expect(within(fora).queryByText("Pão rascunho")).not.toBeInTheDocument();
    expect(within(fora).getByText("Pão de Frutas")).toBeInTheDocument();
  });

  it("publicado fora da vitrine também pode ser apagado; com pedidos, vira arquivado", async () => {
    const { fetchMock } = setup();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Apagar Pão de Frutas" }));
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/admin/products/p-3"), expect.objectContaining({ method: "DELETE" }));
    expect(await screen.findByText(/já tinha pedidos: saiu da loja e foi arquivado/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Apagar Kit Natal" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Apagar Pão de Canela" })).not.toBeInTheDocument();
  });
});
