import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { adminRequest } from "./api";
import { TodayPanel, type TodayData } from "./TodayPanel";

vi.mock("./api", () => ({
  AdminApiError: class AdminApiError extends Error {
    status = 400;
  },
  adminRequest: vi.fn(),
}));

const request = vi.mocked(adminRequest);

function day(kind: "today" | "tomorrow"): TodayData {
  return kind === "today"
    ? {
        day: "today",
        date: "2026-12-23",
        date_label: "qua 23/12",
        bread_units: 3,
        bake: [{ name: "Pão de Café 500 g", qty: 2 }],
        deliveries: [
          {
            order_id: "o-late",
            reference: "LP1",
            href: "/admin/pedidos/o-late",
            time: "14:00",
            customer: "Carla M.",
            modality: "delivery",
            summary: "1× Pão de Canela",
            payment_label: "pago",
            paid: true,
            late: true,
            delivered: false,
          },
          {
            order_id: "o-ok",
            reference: "LP2",
            href: "/admin/pedidos/o-ok",
            time: "18:00",
            customer: "Rui P.",
            modality: "pickup",
            summary: "2× Pão de Café",
            payment_label: "pago",
            paid: true,
            late: false,
            delivered: false,
          },
        ],
        pending: [{ kind: "unanswered", label: "1 solicitação sem resposta", href: "/admin/pedidos?lens=solicitacoes" }],
      }
    : {
        day: "tomorrow",
        date: "2026-12-24",
        date_label: "qui 24/12",
        bread_units: 16,
        bake: [
          { name: "Pão de Canela 250 g (kit)", qty: 2 },
          { name: "Pão de Café 250 g (kit)", qty: 2 },
        ],
        deliveries: [
          {
            order_id: "o-ana",
            reference: "LP31F63CCEBA",
            href: "/admin/pedidos/o-ana",
            time: "09:00",
            customer: "Ana S.",
            modality: "pickup",
            summary: "2× Kit Natal · Canela + Café",
            payment_label: "pago",
            paid: true,
            late: false,
            delivered: false,
          },
        ],
        pending: [{ kind: "unpaid", label: "Bruno T. · aceito, ainda sem pagamento", href: "/admin/pedidos/o-b" }],
      };
}

beforeEach(() => {
  request.mockReset();
  request.mockImplementation(async (path: string) => {
    if (path.includes("day=tomorrow")) return day("tomorrow");
    if (path.includes("day=today")) return day("today");
    if (path.endsWith("/confirm-delivery")) return {};
    if (path.endsWith("/reminders")) {
      return {
        evening_enabled: true,
        evening_time: "20:00",
        morning_enabled: true,
        morning_time: "06:00",
        before_enabled: true,
        before_minutes: 60,
        late_enabled: true,
      };
    }
    throw new Error(`inesperado: ${path}`);
  });
});

describe("Hoje e amanhã", () => {
  it("hoje: atraso no topo, entrega marcada direto na lista", async () => {
    const onOpen = vi.fn();
    render(<TodayPanel onOpen={onOpen} initialDay="today" />);
    expect(await screen.findByRole("heading", { name: "Atrasado" })).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Marcar LP1 como entregue" }));
    expect(request).toHaveBeenCalledWith(
      "/api/v1/admin/orders/o-late/confirm-delivery",
      expect.objectContaining({ method: "POST" }),
    );
    await user.click(screen.getByRole("button", { name: /1 solicitação sem resposta/ }));
    expect(onOpen).toHaveBeenCalledWith("/admin/pedidos?lens=solicitacoes");
  });

  it("amanhã: o que produzir somado e o que resolver ainda hoje, sem botão de entregue", async () => {
    render(<TodayPanel onOpen={vi.fn()} initialDay="tomorrow" />);
    expect(await screen.findByText(/O que produzir · 16 pães/)).toBeInTheDocument();
    expect(screen.getByText("Pão de Canela 250 g (kit)")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Resolver ainda hoje" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /como entregue/ })).not.toBeInTheDocument();
  });

  it("troca de dia pelas abas e salva os horários dos avisos", async () => {
    render(<TodayPanel onOpen={vi.fn()} initialDay="today" />);
    const user = userEvent.setup();
    await screen.findByText("Rui P. · retirada");
    await user.click(screen.getByRole("tab", { name: /Amanhã/ }));
    expect(await screen.findByText("Ana S. · retirada")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Horários dos avisos/ }));
    const evening = await screen.findByLabelText("Horário do resumo da véspera");
    expect(evening).toHaveValue("20:00");
    await user.click(screen.getByRole("button", { name: "Salvar horários" }));
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith("/api/v1/admin/ops/reminders", expect.objectContaining({ method: "PUT" })),
    );
  });
});
