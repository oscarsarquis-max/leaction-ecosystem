import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CartProvider } from "./CartContext";
import { KitPromo } from "./KitPromo";
import { applyKitAddition, readSelection, resolveSelection, storefrontItemsFromLines } from "./selection";
import type { PublicProduct } from "./types";

const kit: PublicProduct = {
  name: "Kit de Natal",
  slug: "kit-de-natal",
  short_description: "Pãezinhos de 250 g embalados para presente.",
  image_url: "/kit.jpg",
  image_alt: "Dois pães embrulhados em papel kraft numa caixa de Natal",
  is_available: true,
  from_price: { cents: 3500, currency: "BRL" },
  price_is_from: true,
  kind: "kit",
  promo_theme: "natal",
  variants: [
    { id: "v1", display_name: "1 pão de 250 g", presentation_type: "pack", net_weight_grams: null, units_per_pack: 1, pack_label: null, price: { cents: 3500, currency: "BRL" } },
    { id: "v2", display_name: "2 pães de 250 g", presentation_type: "pack", net_weight_grams: null, units_per_pack: 2, pack_label: null, price: { cents: 6500, currency: "BRL" } },
  ],
};
const flavors = [
  { slug: "pao-de-limao", name: "Pão de Limão" },
  { slug: "pao-de-azeitona", name: "Pão de Azeitona" },
];

function stubApi() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/catalog/kits")) return new Response(JSON.stringify({ items: [kit], flavors }), { status: 200 });
      if (url.includes("/catalog/products/kit-de-natal")) return new Response(JSON.stringify(kit), { status: 200 });
      return new Response("{}", { status: 404 });
    }),
  );
}

describe("KIT1 — kit promocional no topo da vitrine", () => {
  beforeEach(() => {
    localStorage.clear();
    stubApi();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("mostra o kit com moldura de Natal, os dois tamanhos e um sabor por pão", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <CartProvider>
        <KitPromo />
      </CartProvider>,
    );
    expect(await screen.findByRole("heading", { name: "Kit de Natal" })).toBeInTheDocument();
    expect(container.querySelector(".kit-card--natal")).not.toBeNull();
    expect(screen.getByRole("radio", { name: /2 pães de 250 g/ })).toHaveAttribute("aria-checked", "true");
    expect(screen.getAllByRole("combobox")).toHaveLength(2);
    await user.click(screen.getByRole("radio", { name: /1 pão de 250 g/ }));
    expect(screen.getAllByRole("combobox")).toHaveLength(1);
    // Só a lista do servidor: a Focaccia não vem, então não aparece.
    expect(screen.queryByRole("option", { name: /Focaccia/ })).toBeNull();
  });

  it("não deixa pôr no carrinho sem sabor; com os sabores, guarda a escolha na linha", async () => {
    const user = userEvent.setup();
    render(
      <CartProvider>
        <KitPromo />
      </CartProvider>,
    );
    const add = await screen.findByRole("button", { name: /Pôr no carrinho/ });
    await user.click(add);
    expect(screen.getByRole("alert")).toHaveTextContent("Escolha o sabor de cada pão.");
    expect(readSelection()).toHaveLength(0);
    const [first, second] = screen.getAllByRole("combobox");
    await user.selectOptions(first, "pao-de-limao");
    await user.selectOptions(second, "pao-de-azeitona");
    await user.click(add);
    await waitFor(() => expect(readSelection()).toHaveLength(1));
    const [line] = readSelection();
    expect(line.variantId).toBe("v2");
    expect(line.kitChoices?.map((c) => c.slug)).toEqual(["pao-de-limao", "pao-de-azeitona"]);
  });

  it("carrinho mostra os sabores e o pedido leva kit_choices; outra escolha vira outra linha", async () => {
    const a = applyKitAddition([], "kit-de-natal", "v2", flavors, 1).lines;
    const b = applyKitAddition(a, "kit-de-natal", "v2", flavors, 1).lines;
    expect(b).toHaveLength(1);
    expect(b[0].quantity).toBe(2);
    const c = applyKitAddition(b, "kit-de-natal", "v2", [flavors[1], flavors[0]], 1).lines;
    expect(c).toHaveLength(2);

    const resolved = await resolveSelection(a);
    expect(resolved.lines[0].packLabel).toBe("Sabores: Pão de Limão e Pão de Azeitona");
    expect(resolved.totalCents).toBe(6500);
    expect(storefrontItemsFromLines(resolved.lines)[0]).toMatchObject({
      variant_id: "v2",
      quantity: 1,
      kit_choices: ["pao-de-limao", "pao-de-azeitona"],
    });
  });

  it("sem kit publicado, nada aparece no topo", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ items: [], flavors: [] }), { status: 200 })));
    const { container } = render(
      <CartProvider>
        <KitPromo />
      </CartProvider>,
    );
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(container.querySelector(".kit-promo")).toBeNull();
  });
});
