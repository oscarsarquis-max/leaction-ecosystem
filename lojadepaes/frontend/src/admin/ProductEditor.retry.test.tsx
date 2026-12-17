import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AdminApiError, adminRequest } from "./api";
import { ProductEditor } from "./ProductEditor";

vi.mock("./api", async (orig) => {
  const real = await orig<typeof import("./api")>();
  return { ...real, adminRequest: vi.fn() };
});

const created = {
  id: "kit-1",
  name: "Kit de Natal",
  slug: "kit-de-natal",
  short_description: "Pãezinhos",
  long_description: null,
  featured_image: null,
  featured_image_alt: "",
  featured_image_caption: "",
  editorial_status: "draft",
  is_available: true,
  fidelity_eligible: true,
  kind: "kit",
  promo_theme: "natal",
  kit_eligible: false,
  sort_order: 0,
  recipe_base_id: null,
  created_at: "2026-12-17T12:00:00Z",
  updated_at: "2026-12-17T12:00:00Z",
  published_at: null,
  ingredients: [],
  variants: [],
  publication_gaps: [],
  from_price: { cents: null, currency: "BRL" },
};

describe("KIT1-B: produto novo que falha ao publicar não vira outro produto", () => {
  it("a segunda tentativa atualiza o mesmo cadastro (PUT), sem criar outro (POST)", async () => {
    const calls: Array<[string, string]> = [];
    let publishTries = 0;
    vi.mocked(adminRequest).mockImplementation(async (path: string, init?: RequestInit) => {
      calls.push([init?.method ?? "GET", path]);
      if (path.endsWith("/publish")) {
        publishTries += 1;
        if (publishTries === 1) throw new AdminApiError(422, "para publicar, complete: somente opções do tipo pacote");
        return { ...created, editorial_status: "published" };
      }
      return created;
    });
    const user = userEvent.setup();
    render(<ProductEditor productId={null} onBack={() => undefined} onSaved={() => undefined} onDeleted={() => undefined} />);
    await user.selectOptions(screen.getByLabelText("Tipo de item"), "kit");
    await user.type(screen.getByRole("textbox", { name: "Nome do kit" }), "Kit de Natal");
    await user.click(screen.getByRole("button", { name: "Publicar produto" }));
    expect(await screen.findByText(/O rascunho foi salvo/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Publicar produto" }));
    await waitFor(() => expect(publishTries).toBe(2));
    const posts = calls.filter(([method, path]) => method === "POST" && path === "/api/v1/admin/products");
    const puts = calls.filter(([method, path]) => method === "PUT" && path === "/api/v1/admin/products/kit-1");
    expect(posts).toHaveLength(1);
    expect(puts).toHaveLength(1);
  });
});
