import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DateRequestDetailView } from "./DateRequestDetail";
import type { DateRequestDetail } from "./types";

function request(preview: Record<string, unknown>): DateRequestDetail {
  return {
    id: "req-1",
    public_reference: "SDE2CAB35E",
    status: "pending",
    desired_date: "2026-12-24",
    proposed_date: null,
    customer_name: "Cliente",
    customer_email: "cliente@example.test",
    intended_quantity: 2,
    message: null,
    admin_note: null,
    cart_context: [{ product_name: "Kit", variant_name: "2 pães de 250 g", quantity: 1 }],
    created_at: "2026-12-23T12:00:00Z",
    events: [],
    notifications: [],
    allowed_actions: ["accept", "propose", "close", "request_completion"],
    reply_preview: null,
    accept_preview: {
      can_accept: true,
      gaps: [],
      desired_date: "2026-12-24",
      accepted_date: "2026-12-24",
      items: [{ product_name: "Kit", variant_name: "2 pães de 250 g", quantity: 1, unit_cents: 6500, line_cents: 6500 }],
      total_cents: 6500,
      currency: "BRL",
      has_address: true,
      delivery_pending: false,
      converted_order_id: null,
      awaiting_details: false,
      ...preview,
    },
  } as unknown as DateRequestDetail;
}

function show(detail: DateRequestDetail) {
  const onAct = vi.fn();
  render(
    <DateRequestDetailView
      request={detail}
      loading={false}
      error={null}
      busyAction={null}
      onBack={() => undefined}
      onReload={() => undefined}
      onAct={onAct}
    />,
  );
  return onAct;
}

describe("aceite do gestor por exceção", () => {
  it("dia fechado na agenda não trava: avisa e aceita mesmo assim", async () => {
    const onAct = show(
      request({ warnings: ["quinta-feira, 24 de dezembro está em um período fechado na Agenda"] }),
    );
    expect(screen.getByText(/Aceite por exceção/)).toBeInTheDocument();
    expect(screen.getByText(/Ela escreveu|Escolheu na vitrine/)).toBeInTheDocument();
    expect(screen.getByText(/período fechado na Agenda/)).toBeInTheDocument();
    const accept = screen.getByRole("button", { name: "Aceitar mesmo assim e enviar o pagamento" });
    expect(accept).toBeEnabled();
    await userEvent.setup().click(accept);
    expect(onAct).toHaveBeenCalledWith("accept", expect.objectContaining({ operator_override: true }));
  });

  it("pedido existente da cliente não desliga o aceite", async () => {
    const onAct = show(
      request({
        existing_orders: [
          {
            id: "order-1",
            public_reference: "LP0001",
            status: "submitted",
            production_local_date: "2026-12-24",
            items_summary: "1× Kit",
            payment: "pendente",
            match_reason: "mesmo e-mail",
            can_close_as_fulfilled: false,
          },
        ],
      }),
    );
    const accept = screen.getByRole("button", { name: "Criar outro pedido para ela" });
    expect(accept).toBeEnabled();
    await userEvent.setup().click(accept);
    expect(onAct).toHaveBeenCalledWith(
      "accept",
      expect.objectContaining({ operator_override: true, confirm_different_order: true }),
    );
  });

  it("sem aviso, o botão mantém o texto de sempre", () => {
    show(request({}));
    expect(screen.getByRole("button", { name: "Aceitar e enviar o pagamento" })).toBeEnabled();
  });

  it("kit escrito na mensagem: escolhe o kit e os sabores, e o aceite leva os sabores", async () => {
    const onQuote = vi.fn(async () => ({
      can_accept: true,
      gaps: [],
      desired_date: "2026-12-24",
      accepted_date: "2026-12-24",
      items: [{ product_name: "Kit Natal", variant_name: "2 pães de 250 g · Canela + Café", quantity: 1, unit_cents: 6500, line_cents: 6500 }],
      total_cents: 6500,
      currency: "BRL",
      has_address: true,
      converted_order_id: null,
      awaiting_details: false,
    }));
    const detail = request({
      can_accept: false,
      gaps: ["A quantidade 1 está informada."],
      items: [],
      total_cents: null,
      needs_catalog_choice: true,
      informed_quantity: 1,
      catalog_choices: [
        { product_id: "p1", variant_id: "v-canela", product_name: "Canela", variant_name: "500 g", unit_cents: 4000 },
        { product_id: "k1", variant_id: "v-kit2", product_name: "Kit Natal", variant_name: "2 pães de 250 g", unit_cents: 6500, kit_units: 2 },
      ],
      kit_flavors: [
        { slug: "canela", name: "Canela" },
        { slug: "cafe", name: "Café" },
      ],
    });
    const onAct = vi.fn();
    render(
      <DateRequestDetailView
        request={detail}
        loading={false}
        error={null}
        busyAction={null}
        onBack={() => undefined}
        onReload={() => undefined}
        onAct={onAct}
        onQuote={onQuote}
      />,
    );
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Pão do catálogo"), "v-kit2");
    expect(onQuote).not.toHaveBeenCalled();
    await user.selectOptions(screen.getByLabelText("Sabor do pão 1"), "canela");
    await user.selectOptions(screen.getByLabelText("Sabor do pão 2"), "cafe");
    expect(onQuote).toHaveBeenLastCalledWith([{ variant_id: "v-kit2", quantity: 1, kit_choices: ["canela", "cafe"] }]);
    const accept = await screen.findByRole("button", { name: "Aceitar e enviar o pagamento" });
    await user.click(accept);
    expect(onAct).toHaveBeenCalledWith(
      "accept",
      expect.objectContaining({ lines: [{ variant_id: "v-kit2", quantity: 1, kit_choices: ["canela", "cafe"] }] }),
    );
  });

  it("aceita direto na data combinada, diferente da pedida", async () => {
    const onAct = show(request({}));
    const user = userEvent.setup();
    fireEvent.change(screen.getByLabelText("Data da fornada"), { target: { value: "2026-12-26" } });
    expect(screen.getByText(/Data combinada com a cliente/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Aceitar e enviar o pagamento" }));
    expect(onAct).toHaveBeenCalledWith("accept", expect.objectContaining({ proposed_date: "2026-12-26" }));
  });

  it("cancela sem avisar a cliente, com motivo interno", async () => {
    const detail = request({});
    detail.allowed_actions = [...detail.allowed_actions, "close_silent"];
    const onAct = show(detail);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /Mais ações/ }));
    await user.click(screen.getByRole("button", { name: /^Cancelar Sai da fila/ }));
    const cancel = screen.getByRole("button", { name: "Cancelar solicitação" });
    expect(cancel).toBeDisabled();
    await user.type(screen.getByLabelText(/Motivo interno/), "duplicada");
    await user.click(cancel);
    expect(onAct).toHaveBeenCalledWith("close_silent", { note: "duplicada" });
  });
});
