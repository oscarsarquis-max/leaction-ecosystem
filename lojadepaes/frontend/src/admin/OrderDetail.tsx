import { useEffect, useRef, useState } from "react";
import {
  financialKindLabel,
  formatCents,
  formatDateTime,
  formatDay,
  formatMoney,
  historyEventName,
  isoDatesToBr,
  modalityLabel,
  statusLabel,
} from "./format";

const VOIDED_TEXT = "Cancelado — registro anulado por duplicidade";
import { ReschedulePanel, ScheduleLine, VoidPanel, bakeryToday, deliverySense } from "./orders/DateException";
import type { OrderDetail, UnpaidProductionPrompt } from "./types";
import "./detail2.css";

const ACTION_LABELS: Record<string, string> = {
  confirm: "Confirmar pedido",
  start_production: "Iniciar produção",
  confirm_delivery: "Confirmar entrega",
  mark_ready: "Marcar pronto",
  complete: "Marcar como entregue",
  cancel: "Cancelar",
};

function actionLabel(action: string, status: string, custom: boolean, modality?: string | null): string {
  if (action === "confirm" && status === "submitted") {
    return custom ? "Aceitar e liberar pagamento" : "Aceitar e reservar a data";
  }
  if (action === "complete") {
    return modality === "pickup" ? "Marcar como retirado" : "Marcar como entregue";
  }
  return ACTION_LABELS[action] ?? action;
}

const ADAPTATION_STATUS: Record<string, string> = {
  pending: "Pendente de avaliação",
  accepted: "Aceita conforme solicitada",
  alternative_proposed: "Alternativa proposta",
  alternative_accepted: "Alternativa acordada com o cliente",
  declined: "Não atendida",
};

const REASON_LABEL: Record<string, string> = {
  preference: "Preferência",
  dietary_restriction: "Intolerância ou restrição alimentar",
};

function AdaptationPanel({
  itemId,
  quantity,
  adaptation,
  disabled,
  onEvaluate,
}: {
  itemId: string;
  quantity: number;
  adaptation: NonNullable<OrderDetail["items"][number]["adaptation"]>;
  disabled: boolean;
  onEvaluate: (itemId: string, decision: string, response: string) => void;
}) {
  const [decision, setDecision] = useState("accept");
  const [response, setResponse] = useState(adaptation.bakery_response);

  return (
    <div className="admin-adaptation">
      <p>
        <strong>Solicitação de adaptação</strong> · {ADAPTATION_STATUS[adaptation.status] ?? adaptation.status}
      </p>
      <p>
        Aplica-se às {quantity} {quantity === 1 ? "unidade" : "unidades"} desta linha.
        {adaptation.reason ? ` Motivo informado: ${REASON_LABEL[adaptation.reason] ?? adaptation.reason}.` : ""}
      </p>
      <blockquote>{adaptation.customer_text}</blockquote>
      {adaptation.bakery_response ? <p>Resposta registrada: {adaptation.bakery_response}</p> : null}
      {adaptation.client_decision === "accepted_alternative" ? (
        <p>O cliente concordou com a alternativa.</p>
      ) : null}
      {adaptation.client_decision === "declined" ? (
        <p>O cliente recusou a alternativa. Silêncio não confirma. Não transforme este item em pão sem alteração.</p>
      ) : null}
      {adaptation.status === "accepted" ? (
        <p className="admin-muted">
          A aceitação registra a avaliação de A Loja, não uma certificação de ausência de alergênicos.
        </p>
      ) : null}
      {!adaptation.resolved && !disabled ? (
        <form
          className="admin-adaptation-form"
          onSubmit={(event) => {
            event.preventDefault();
            onEvaluate(itemId, decision, response);
          }}
        >
          <fieldset>
            <legend>Avaliar esta solicitação</legend>
            <label>
              <input
                type="radio"
                name={`adapt-${itemId}`}
                checked={decision === "accept"}
                onChange={() => setDecision("accept")}
              />
              Consegue atender conforme solicitado
            </label>
            <label>
              <input
                type="radio"
                name={`adapt-${itemId}`}
                checked={decision === "propose_alternative"}
                onChange={() => setDecision("propose_alternative")}
              />
              Propor uma alternativa
            </label>
            <label>
              <input
                type="radio"
                name={`adapt-${itemId}`}
                checked={decision === "decline"}
                onChange={() => setDecision("decline")}
              />
              Não consegue atender
            </label>
          </fieldset>
          <label>
            Resposta à cliente
            <textarea
              value={response}
              onChange={(event) => setResponse(event.target.value)}
              maxLength={2000}
              rows={3}
              required={decision !== "accept"}
            />
          </label>
          <p className="admin-muted">
            Uma alternativa em texto não muda preço, quantidade nem receita-base. Se isso for necessário,
            explique na resposta e só aceite o pedido depois de um acordo explícito; não cobre diferença
            automaticamente.
          </p>
          <button className="admin-secondary" type="submit">
            Registrar avaliação
          </button>
        </form>
      ) : null}
    </div>
  );
}

type DetailProps = {
  order: OrderDetail | null;
  loading: boolean;
  error: string | null;
  conflict: boolean;
  busyAction: string | null;
  noteError: string | null;
  onBack: () => void;
  onReload: () => void;
  onAction: (action: string, reason?: string) => void;
  onNote: (body: string) => void;
  onEvaluateAdaptation: (itemId: string, decision: string, response: string) => void;
  productionPrompt?: UnpaidProductionPrompt | null;
  onDismissProduction?: () => void;
  onConfirmUnpaidProduction?: () => void;
  onReschedule?: (body: {
    date: string;
    reason: string;
    origin: "customer" | "store";
    notify_customer: boolean;
    allow_closed_day: boolean;
  }) => Promise<void>;
  onVoidDuplicate?: (body: { original_order_id: string; reason: string }) => Promise<void>;
  onConfirmDelivery?: (body: ConfirmDeliveryBody) => Promise<void>;
  onUpdateDeliveryInfo?: (body: DeliveryInfoBody) => Promise<void>;
  /** Horário combinado de entrega ou retirada (HH:MM), usado na lista do dia e nos avisos. */
  onSetTime?: (time: string) => Promise<void>;
};

export type DeliveryInfoBody = { received_by: string | null; note: string | null };
export type ConfirmDeliveryBody = {
  align_date_to_delivery: boolean;
  align_origin: "customer" | "store";
} & Partial<DeliveryInfoBody>;

function cleanText(value: string): string | null {
  const text = value.replace(/\s+/g, " ").trim();
  return text ? text : null;
}

function DeliveryFields({
  receivedBy,
  note,
  onReceivedBy,
  onNote,
}: {
  receivedBy: string;
  note: string;
  onReceivedBy: (value: string) => void;
  onNote: (value: string) => void;
}) {
  return (
    <>
      <label>
        Quem recebeu (opcional)
        <input
          value={receivedBy}
          maxLength={80}
          placeholder="Ex.: Maria (portaria)"
          onChange={(event) => onReceivedBy(event.target.value)}
        />
      </label>
      <label>
        Observação da entrega (opcional)
        <input
          value={note}
          maxLength={280}
          placeholder="Ex.: deixado com o porteiro às 10h20"
          onChange={(event) => onNote(event.target.value)}
        />
      </label>
      <p className="admin-muted">O cliente vê essas informações ao consultar o pedido.</p>
    </>
  );
}

export function OrderDetailView({
  order,
  loading,
  error,
  conflict,
  busyAction,
  noteError,
  onBack,
  onReload,
  onAction,
  onNote,
  onEvaluateAdaptation,
  productionPrompt = null,
  onDismissProduction = () => undefined,
  onConfirmUnpaidProduction = () => undefined,
  onReschedule,
  onVoidDuplicate,
  onConfirmDelivery,
  onUpdateDeliveryInfo,
  onSetTime,
}: DetailProps) {
  const [cancelOpen, setCancelOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [rescheduleOpen, setRescheduleOpen] = useState(false);
  const [voidOpen, setVoidOpen] = useState(false);
  const [deliveryOpen, setDeliveryOpen] = useState(false);
  const [gapOpen, setGapOpen] = useState(false);
  const [alignDelivery, setAlignDelivery] = useState(true);
  const [alignOrigin, setAlignOrigin] = useState<"customer" | "store">("customer");
  const [receivedBy, setReceivedBy] = useState("");
  const [deliveryNote, setDeliveryNote] = useState("");
  const [infoOpen, setInfoOpen] = useState(false);
  const [infoBusy, setInfoBusy] = useState(false);
  const [infoError, setInfoError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [noteOpen, setNoteOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [timeOpen, setTimeOpen] = useState(false);
  const [timeValue, setTimeValue] = useState("");
  const [timeError, setTimeError] = useState<string | null>(null);
  const dismissProductionRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (productionPrompt) {
      dismissProductionRef.current?.focus();
    }
  }, [productionPrompt]);

  if (loading && !order) {
    return (
      <section className="admin-page">
        <p className="admin-muted">Carregando pedido…</p>
      </section>
    );
  }

  if (error && !order) {
    return (
      <section className="admin-page">
        <p className="admin-error" role="alert">{error}</p>
        <button type="button" className="admin-secondary" onClick={onBack}>
          Voltar à lista
        </button>
      </section>
    );
  }

  if (!order) {
    return null;
  }

  const busy = Boolean(busyAction);
  const voided = Boolean(order.void_banner);
  const paidRecords = order.payment_records.filter((record) =>
    ["paid", "partially_refunded", "refunded"].includes(record.financial_status)
    && record.amount_paid_cents !== null,
  );
  const paymentMethods = [...new Set(paidRecords.map((record) =>
    record.method === "pix" ? "Pix" : record.method === "card" ? "Cartão" : "Não informada",
  ))];
  const paidTotal = paidRecords.reduce((sum, record) => sum + (record.amount_paid_cents ?? 0), 0);
  const refundedTotal = paidRecords.reduce((sum, record) => sum + (record.amount_refunded_cents ?? 0), 0);
  const paymentError = !order.financially_settled
    ? order.payment_records.find((record) => ["pending", "unknown"].includes(record.financial_status) && record.sanitized_error)?.sanitized_error
    : null;
  const unresolvedAdaptations =
    order.has_unresolved_adaptations ?? order.items.some((item) => item.adaptation && !item.adaptation.resolved);

  const stageLabel = order.visible_label || statusLabel(order.status, order.fulfillment_modality);
  const done = (statuses: string[]) => statuses.includes(order.status);
  const steps = [
    { key: "aceito", label: "Aceito", done: done(["confirmed", "in_production", "ready", "completed"]) },
    { key: "pago", label: "Pago", done: order.financially_settled || order.total.cents === 0 },
    { key: "producao", label: "Produção", done: done(["ready", "completed"]), now: order.status === "in_production" },
    { key: "pronto", label: "Pronto", done: done(["completed"]), now: order.status === "ready" },
    { key: "entregue", label: order.fulfillment_modality === "pickup" ? "Retirado" : "Entregue", done: done(["completed"]) },
  ];
  const firstOpen = steps.findIndex((step) => !step.done);
  const paymentText = voided
    ? VOIDED_TEXT
    : order.total.cents === 0
      ? "Sem valor a pagar"
      : order.financially_settled
        ? "Pago"
        : refundedTotal > 0
          ? "Pagamento com estorno — conferir saldo"
          : paymentError
            ? "Pagamento em verificação"
            : "Aguardando confirmação do pagamento";
  const chipClass = voided || order.status === "cancelled" ? "d2-chip is-off" : order.financially_settled ? "d2-chip is-ok" : "d2-chip";
  const mainActions = voided ? [] : order.allowed_actions.filter((action) => action !== "cancel");
  const canReschedule = !voided && ["confirmed", "in_production", "ready", "completed"].includes(order.status);
  const canVoid = !voided && (order.status === "completed" || Boolean(order.duplicate_candidates && order.duplicate_candidates.length > 0));
  const canCancel = !voided && order.allowed_actions.includes("cancel");
  const hasAddress = Boolean(
    order.address.street || order.address.number || order.address.district || order.address.city || order.address.postal_code,
  );
  const addressText = hasAddress
    ? `${[order.address.street, order.address.number].filter(Boolean).join(" ")}${order.address.complement ? `, ${order.address.complement}` : ""}${
        order.address.district || order.address.city ? ` — ${[order.address.district, [order.address.city, order.address.state].filter(Boolean).join("/")].filter(Boolean).join(", ")}` : ""
      }`
    : null;
  const phoneDigits = (order.customer_phone ?? "").replace(/\D/g, "");
  function runAction(action: string) {
    if (action === "confirm_delivery") {
      setAlignDelivery(true);
      setAlignOrigin("customer");
      setReceivedBy("");
      setDeliveryNote("");
      setDeliveryOpen(true);
      return;
    }
    if (action === "start_production" && order?.production_date_notice) {
      setGapOpen(true);
      return;
    }
    onAction(action);
  }

  return (
    <section className="admin-page d2">
      <header className="d2-head">
        <button type="button" className="d2-back" aria-label="Voltar aos pedidos" onClick={onBack}>
          ←
        </button>
        <div className="d2-headtext">
          <span className="d2-eyebrow">Pedido · {order.public_reference}</span>
          <span className="d2-when">
            {order.production_local_date ? `Fornada ${formatDay(order.production_local_date)}` : "Sem data de fornada"}
          </span>
        </div>
        <span className={chipClass}>{stageLabel}</span>
      </header>

      {voided || order.status === "cancelled" ? null : (
        <ol className="d2-steps" aria-label="Andamento do pedido">
          {steps.map((step, index) => (
            <li
              key={step.key}
              className={step.done ? "is-done" : step.now || index === firstOpen ? "is-now" : undefined}
            >
              {step.label}
            </li>
          ))}
        </ol>
      )}

      {conflict ? (
        <p className="d2-alert" role="status">
          O pedido mudou. Atualize o pedido para ver o estado atual antes de agir de novo.{" "}
          <button type="button" className="admin-text" onClick={onReload} disabled={busy}>
            Atualizar pedido
          </button>
        </p>
      ) : null}
      {order.void_banner ? (
        <p className="d2-alert" role="status">
          Registro anulado como duplicado de {order.void_banner.original_reference}
          {order.void_banner.at ? ` em ${formatDateTime(order.void_banner.at)}` : ""}
          {order.void_banner.actor ? `, por ${order.void_banner.actor}` : ""}. Motivo: {isoDatesToBr(order.void_banner.reason ?? "")}
          {order.void_banner.original_id ? (
            <>
              {" "}
              <a href={`/admin/pedidos/${order.void_banner.original_id}`}>{order.void_banner.original_reference}</a>
            </>
          ) : null}
        </p>
      ) : null}
      {order.duplicate_links?.map((link) => (
        <p key={link.id} className="d2-note">
          O pedido <a href={`/admin/pedidos/${link.id}`}>{link.public_reference}</a> foi anulado como duplicado deste.
        </p>
      ))}
      {order.action_notice ? <p className="d2-note" role="status">{order.action_notice}</p> : null}
      {error ? <p className="admin-error" role="alert">{error}</p> : null}
      {!voided && order.payment_attention ? <p className="d2-alert">{order.payment_attention}</p> : null}
      {order.has_custom && order.status === "submitted" ? (
        <p className="d2-note">Nova solicitação de pão personalizado.</p>
      ) : null}
      {unresolvedAdaptations ? (
        <p className="d2-note" role="status">
          Adaptação: Aguardando avaliação. Avalie cada pedido de adaptação abaixo antes de aceitar; se houver
          alternativa, espere a cliente concordar.
        </p>
      ) : null}

      <div className="d2-who">
        <h1>{order.customer_name ?? "Nome não informado"}</h1>
        <div className="d2-contacts">
          {order.customer_email ? <a href={`mailto:${order.customer_email}`}>{order.customer_email}</a> : <span>E-mail não informado</span>}
          {phoneDigits ? (
            <a href={`https://wa.me/55${phoneDigits.replace(/^55/, "")}`} target="_blank" rel="noreferrer">
              WhatsApp {order.customer_phone}
            </a>
          ) : (
            <span>Telefone não informado</span>
          )}
        </div>
        {order.fidelity_opt_in ? (
          <p className="admin-muted">
            Participa da fidelidade
            {order.fidelity_cpf_masked ? ` · CPF ${order.fidelity_cpf_masked}` : ""}
            {order.order_kind === "redemption" ? " · pedido de resgate" : ""}
          </p>
        ) : null}
      </div>

      <div className="d2-card">
        <h2>O que vai na fornada</h2>
        {!order.snapshots_locked ? <p className="admin-muted">Rascunho: nomes e preços ainda são provisórios.</p> : null}
        <ul className="admin-items" style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 12 }}>
          {order.items.map((item) => {
            const flour = item.extras.filter((extra) => extra.assistant_role === "flour");
            const inclusions = item.extras.filter((extra) => extra.assistant_role !== "flour");
            return (
              <li key={item.id}>
                <div className="d2-line">
                  <span>
                    <strong>
                      {item.origin === "custom" ? "Pão personalizado · " : ""}
                      {item.quantity}× {item.origin === "custom" ? item.shape_name : item.dough_name}
                      {item.weight_grams ? ` · ${item.weight_grams} g` : ""}
                    </strong>
                    {item.origin === "custom" ? null : <small>{item.shape_name}</small>}
                    {item.origin === "custom" ? <small>Fermentação e preparo: {item.dough_name}</small> : null}
                    {flour.length > 0 ? <small>Farinha: {flour.map((extra) => extra.name).join(", ")}</small> : null}
                    {inclusions.length > 0 ? (
                      <small>
                        Inclusões:{" "}
                        {inclusions
                          .map((extra) =>
                            extra.included_in_loaf_price || !extra.surcharge
                              ? `${extra.name} (incluso no preço do pão)`
                              : `${extra.name} (${formatMoney(extra.surcharge)})`,
                          )
                          .join(", ")}
                      </small>
                    ) : null}
                    {item.provisional ? <span className="admin-tag">provisório</span> : null}
                  </span>
                  <span style={{ whiteSpace: "nowrap" }}>{formatMoney(item.line_total)}</span>
                </div>
                {item.adaptation ? (
                  <AdaptationPanel
                    itemId={item.id}
                    quantity={item.quantity}
                    adaptation={item.adaptation}
                    disabled={busy || order.status !== "submitted"}
                    onEvaluate={onEvaluateAdaptation}
                  />
                ) : null}
              </li>
            );
          })}
        </ul>
        {order.customer_note ? <p className="d2-note">Pedido da cliente: “{order.customer_note}”</p> : null}
      </div>

      <div className="d2-card d2-facts">
        <div>
          <span>Recebimento</span>
          <strong>{modalityLabel(order.fulfillment_modality)}</strong>
          {order.fulfillment_modality === "delivery" ? (
            <small>{addressText ?? "Nenhum endereço foi enviado neste pedido."}</small>
          ) : null}
        </div>
        <div>
          <span>Quando</span>
          <strong>{order.production_local_date ? formatDay(order.production_local_date) : "—"}</strong>
          <small>{order.preferred_time ? `às ${order.preferred_time.slice(0, 5)}` : "Sem horário combinado"}</small>
          {onSetTime && !voided && order.status !== "cancelled" && order.status !== "completed" ? (
            <button
              type="button"
              className="d2-link"
              onClick={() => {
                setTimeValue(order.preferred_time ? order.preferred_time.slice(0, 5) : "");
                setTimeError(null);
                setTimeOpen((current) => !current);
              }}
            >
              {order.preferred_time ? "Mudar horário" : "Definir horário"}
            </button>
          ) : null}
        </div>
        <div>
          <span>Pagamento</span>
          <strong>{paymentText}</strong>
          {paidRecords.length > 0 ? <small>{paymentMethods.join(" / ")} · {formatCents(paidTotal, order.currency)}</small> : null}
        </div>
        <div>
          <span>Total</span>
          <strong>{formatMoney(order.total)}</strong>
          {order.delivery_fee.cents || order.discount.cents ? (
            <small>
              Subtotal {formatMoney(order.subtotal)} · Entrega {formatMoney(order.delivery_fee)} · Desconto {formatMoney(order.discount)}
            </small>
          ) : null}
        </div>
      </div>
      {timeOpen && onSetTime ? (
        <form
          className="d2-panel"
          aria-label="Horário combinado"
          onSubmit={(event) => {
            event.preventDefault();
            if (!timeValue) return;
            setTimeError(null);
            onSetTime(timeValue)
              .then(() => setTimeOpen(false))
              .catch(() => setTimeError("Não foi possível salvar o horário."));
          }}
        >
          <label>
            Horário combinado de {order.fulfillment_modality === "delivery" ? "entrega" : "retirada"}
            <input type="time" value={timeValue} onChange={(event) => setTimeValue(event.target.value)} required />
          </label>
          <p className="admin-muted">Vale para a lista do dia e para os avisos no celular. A cliente não recebe mensagem.</p>
          {timeError ? <p className="admin-error" role="alert">{timeError}</p> : null}
          <div className="admin-actions">
            <button className="admin-primary" type="submit" disabled={busy || !timeValue}>
              Salvar horário
            </button>
            <button type="button" className="admin-secondary" onClick={() => setTimeOpen(false)}>
              Voltar
            </button>
          </div>
        </form>
      ) : null}
      {order.schedule_exception ? <ScheduleLine exception={order.schedule_exception} /> : null}
      {order.proposed_production_date ? (
        <p className="d2-note">Data alternativa proposta: {formatDay(order.proposed_production_date)}</p>
      ) : null}
      {order.fulfillment_modality === "delivery" && order.delivery_pending ? (
        <p className="d2-note" role="status">
          {order.delivery_missing_fields?.length
            ? `Dados de entrega incompletos: falta ${order.delivery_missing_fields.join(", ")}.`
            : "Dados de entrega pendentes"}
          {order.linked_delivery_filled_fields?.length
            ? ` Na solicitação vinculada há rascunho de ${order.linked_delivery_filled_fields.join(", ")}; isso não foi gravado no pedido.`
            : ""}
        </p>
      ) : null}
      {paymentError ? <p className="d2-alert" role="alert">{paymentError}</p> : null}
      {order.total.cents !== null && paidTotal - refundedTotal > order.total.cents ? (
        <p className="d2-alert" role="alert">Valor recebido superior ao total. Conferir no financeiro.</p>
      ) : null}
      {order.delivery_confirmed_at ? (
        <div className="d2-card">
          <p className="admin-muted" style={{ margin: 0 }}>
            {order.fulfillment_modality === "pickup" ? "Retirada confirmada" : "Entrega confirmada"} em{" "}
            {formatDateTime(order.delivery_confirmed_at)}
            {order.delivery_received_by ? ` · Recebido por ${order.delivery_received_by}` : ""}
          </p>
          {order.delivery_note ? <p className="admin-muted" style={{ margin: 0 }}>Observação da entrega: {order.delivery_note}</p> : null}
          {onUpdateDeliveryInfo && !infoOpen ? (
            <button
              type="button"
              className="d2-link"
              onClick={() => {
                setReceivedBy(order.delivery_received_by ?? "");
                setDeliveryNote(order.delivery_note ?? "");
                setInfoError(null);
                setInfoOpen(true);
              }}
            >
              {order.delivery_received_by || order.delivery_note ? "Editar dados da entrega" : "Informar quem recebeu"}
            </button>
          ) : null}
          {onUpdateDeliveryInfo && infoOpen ? (
            <form
              className="d2-panel"
              aria-label="Dados da entrega"
              onSubmit={(event) => {
                event.preventDefault();
                setInfoBusy(true);
                setInfoError(null);
                onUpdateDeliveryInfo({ received_by: cleanText(receivedBy), note: cleanText(deliveryNote) })
                  .then(() => setInfoOpen(false))
                  .catch(() => setInfoError("Não foi possível salvar os dados da entrega."))
                  .finally(() => setInfoBusy(false));
              }}
            >
              <DeliveryFields receivedBy={receivedBy} note={deliveryNote} onReceivedBy={setReceivedBy} onNote={setDeliveryNote} />
              {infoError ? (
                <p className="admin-error" role="alert">
                  {infoError}
                </p>
              ) : null}
              <div className="admin-actions">
                <button className="admin-primary" type="submit" disabled={infoBusy}>
                  {infoBusy ? "Salvando…" : "Salvar dados da entrega"}
                </button>
                <button type="button" className="admin-secondary" onClick={() => setInfoOpen(false)}>
                  Voltar
                </button>
              </div>
            </form>
          ) : null}
        </div>
      ) : order.completed_at ? (
        <p className="admin-muted">
          Finalizado em {formatDateTime(order.completed_at)}. Este registro não tem confirmação de entrega.
        </p>
      ) : null}

      {voided ? null : (
        <div className="d2-actions">
          {mainActions.map((action, index) => (
            <button
              key={action}
              type="button"
              className={index === 0 ? "admin-primary" : "admin-secondary"}
              disabled={busy || (action === "confirm" && unresolvedAdaptations)}
              onClick={() => runAction(action)}
            >
              {busyAction === action
                ? "Enviando…"
                : actionLabel(action, order.status, order.items.some((item) => item.origin === "custom"), order.fulfillment_modality)}
            </button>
          ))}
          <div className="d2-row">
            {canReschedule ? (
              <button type="button" className="admin-secondary" disabled={busy} onClick={() => setRescheduleOpen(true)}>
                {order.status === "completed" ? "Corrigir a data registrada" : "Mudar a data da fornada"}
              </button>
            ) : (
              <button type="button" className="admin-secondary" onClick={onReload} disabled={busy}>
                Recarregar
              </button>
            )}
            <button
              type="button"
              className="admin-secondary"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((current) => !current)}
            >
              Mais ações {menuOpen ? "▴" : "▾"}
            </button>
          </div>
          {menuOpen ? (
            <div className="d2-menu">
              <button
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  setNoteOpen(true);
                }}
              >
                <strong>Nota interna</strong>
                <small>Só a equipe vê.</small>
              </button>
              {canCancel ? (
                <button
                  type="button"
                  className="is-danger"
                  onClick={() => {
                    setMenuOpen(false);
                    setCancelOpen(true);
                  }}
                >
                  <strong>Cancelar</strong>
                  <small>Sai da fila e libera a fornada. A cliente não recebe mensagem.</small>
                </button>
              ) : null}
              {canVoid ? (
                <button
                  type="button"
                  className="is-danger"
                  onClick={() => {
                    setMenuOpen(false);
                    setVoidOpen(true);
                  }}
                >
                  <strong>Anular por duplicidade…</strong>
                  <small>Anula este e mantém o pedido original.</small>
                </button>
              ) : null}
              {canReschedule ? (
                <button
                  type="button"
                  onClick={() => {
                    setMenuOpen(false);
                    onReload();
                  }}
                >
                  <strong>Recarregar</strong>
                  <small>Busca a situação mais recente do pedido.</small>
                </button>
              ) : null}
            </div>
          ) : null}
        </div>
      )}

      {cancelOpen ? (
        <form
          className="d2-panel"
          onSubmit={(event) => {
            event.preventDefault();
            if (!reason.trim()) {
              return;
            }
            onAction("cancel", reason.trim());
            setCancelOpen(false);
            setReason("");
          }}
        >
          <label>
            Motivo do cancelamento (obrigatório)
            <textarea value={reason} onChange={(event) => setReason(event.target.value)} required maxLength={280} rows={3} />
          </label>
          <p className="admin-muted">Fica no histórico. A cliente não recebe mensagem.</p>
          <div className="admin-actions">
            <button className="admin-danger" type="submit" disabled={busy || !reason.trim()}>
              Confirmar cancelamento
            </button>
            <button type="button" className="admin-secondary" onClick={() => setCancelOpen(false)}>
              Voltar
            </button>
          </div>
        </form>
      ) : null}
      {rescheduleOpen && onReschedule ? (
        <ReschedulePanel
          order={order}
          busy={busy}
          onClose={() => setRescheduleOpen(false)}
          onSubmit={async (body) => {
            await onReschedule(body);
            setRescheduleOpen(false);
          }}
        />
      ) : null}
      {voidOpen && onVoidDuplicate ? (
        <VoidPanel
          order={order}
          busy={busy}
          onClose={() => setVoidOpen(false)}
          onSubmit={async (body) => {
            await onVoidDuplicate(body);
            setVoidOpen(false);
          }}
        />
      ) : null}
      {deliveryOpen ? (
        <form
          className="d2-panel"
          onSubmit={(event) => {
            event.preventDefault();
            const dateGap = Boolean(order.production_local_date && order.production_local_date !== bakeryToday());
            const body: ConfirmDeliveryBody = {
              align_date_to_delivery: dateGap && alignDelivery,
              align_origin: alignOrigin,
            };
            const who = cleanText(receivedBy);
            const extra = cleanText(deliveryNote);
            if (who) body.received_by = who;
            if (extra) body.note = extra;
            setDeliveryOpen(false);
            if (onConfirmDelivery) {
              void onConfirmDelivery(body);
            } else {
              onAction("confirm_delivery");
            }
          }}
        >
          <DeliveryFields receivedBy={receivedBy} note={deliveryNote} onReceivedBy={setReceivedBy} onNote={setDeliveryNote} />
          {order.production_local_date && order.production_local_date !== bakeryToday() ? (
            <>
              <p>
                A fornada registrada é {formatDay(order.production_local_date)}. Você está confirmando a entrega em{" "}
                {formatDay(bakeryToday())}.
              </p>
              <label className="admin-check">
                <input
                  type="checkbox"
                  checked={alignDelivery && alignOrigin === "customer"}
                  onChange={(event) => {
                    setAlignDelivery(event.target.checked);
                    setAlignOrigin("customer");
                  }}
                />
                Registrar como entrega {deliverySense(order, bakeryToday())} a pedido do cliente
              </label>
              <label className="admin-check">
                <input
                  type="checkbox"
                  checked={alignDelivery && alignOrigin === "store"}
                  onChange={(event) => {
                    setAlignDelivery(event.target.checked);
                    setAlignOrigin("store");
                  }}
                />
                Registrar como entrega {deliverySense(order, bakeryToday())} pela loja
              </label>
            </>
          ) : null}
          <div className="admin-actions">
            <button className="admin-primary" type="submit" disabled={busy}>
              Confirmar entrega
            </button>
            <button type="button" className="admin-secondary" onClick={() => setDeliveryOpen(false)}>
              Voltar
            </button>
          </div>
        </form>
      ) : null}
      {gapOpen ? (
        <div className="d2-panel" role="dialog" aria-label="Data da fornada">
          <p>{order.production_date_notice}</p>
          <div className="admin-actions">
            <button
              type="button"
              className="admin-secondary"
              onClick={() => {
                setGapOpen(false);
                setRescheduleOpen(true);
              }}
            >
              Mudar a data da fornada
            </button>
            <button
              type="button"
              className="admin-primary"
              onClick={() => {
                setGapOpen(false);
                onAction("start_production");
              }}
            >
              Iniciar produção
            </button>
          </div>
        </div>
      ) : null}
      {noteOpen && !voided ? (
        <form
          className="d2-panel admin-note-form"
          onSubmit={(event) => {
            event.preventDefault();
            if (!note.trim()) {
              return;
            }
            onNote(note.trim());
            setNote("");
            setNoteOpen(false);
          }}
        >
          <label>
            Nova nota
            <textarea value={note} onChange={(event) => setNote(event.target.value)} maxLength={2000} rows={3} />
          </label>
          <p className="admin-muted">Não aparece na vitrine nem para a cliente.</p>
          <div className="admin-actions">
            <button className="admin-primary" type="submit" disabled={busy || !note.trim()}>
              Registrar nota
            </button>
            <button type="button" className="admin-secondary" onClick={() => setNoteOpen(false)}>
              Voltar
            </button>
          </div>
        </form>
      ) : null}
      {noteError ? <p className="admin-error">{noteError}</p> : null}
      {order.notes.length > 0 ? (
        <div className="d2-card">
          <h2>Notas internas</h2>
          <ul className="admin-timeline">
            {order.notes.map((entry) => (
              <li key={entry.id}>
                <strong>{entry.author_ref ?? "sem autoria"}</strong> · {formatDateTime(entry.created_at)}
                <p>{entry.body}</p>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <details className="d2-details">
        <summary>Ver detalhes (histórico, e-mails, pagamento)</summary>
        <p>Criado em {formatDateTime(order.created_at)}</p>
        <p>Encomenda: {stageLabel}</p>
        <p>{voided ? VOIDED_TEXT : order.financially_settled ? "Pagamento: Pago" : financialKindLabel(order.financial_kind)}</p>
        <h3>Fornada e janela</h3>
        <p>
          Fornada{" "}
          {order.production_batch_code ? order.production_batch_code : "não vinculada neste fluxo — a data pedida é o que o aceite reserva"}
        </p>
        <p>
          Janela{" "}
          {order.slot_starts_at || order.slot_ends_at
            ? `${formatDateTime(order.slot_starts_at)} – ${formatDateTime(order.slot_ends_at)}`
            : "ausente; o horário solicitado é preferência, não uma janela confirmada"}
        </p>
        <p>Reserva de capacidade: {order.holds_capacity ? "sim" : "não"}</p>
        <article>
        <h3>Pagamento do pedido</h3>
        <p>
          Pedido {order.public_reference} · Total {formatMoney(order.total)}
        </p>
        <p>
          <strong>{paymentText}</strong>
        </p>
        {paidRecords.length > 0 ? (
          <>
            <p>Forma de pagamento: {paymentMethods.join(" / ")}</p>
            <p>Valor recebido: {formatCents(paidTotal, order.currency)}</p>
            {refundedTotal > 0 ? <p>Valor estornado: {formatCents(refundedTotal, order.currency)}</p> : null}
            {paidRecords.map((record) => (
              <p key={record.id}>
                Confirmação: {formatDateTime(record.confirmed_at)} · Referência do pagamento: {record.external_reference ?? "não informada"}
              </p>
            ))}
          </>
        ) : voided ? null : (
          <p>Forma e valor recebido serão exibidos após a confirmação financeira.</p>
        )}
        </article>
        {order.notifications?.length ? (
          <>
            <h3>E-mails</h3>
            <ul>
              {order.notifications.map((row, index) => (
                <li key={row.id ?? `${row.kind}-${row.status}-${index}`}>
                  Aviso {row.kind}: {row.status}
                  {row.sent_at ? " — aceito pelo serviço de e-mail (não comprova entrega na caixa)" : ""}
                  {row.status !== "sent" && row.last_error ? ` — ${row.last_error}` : ""}
                </li>
              ))}
            </ul>
          </>
        ) : null}
        <h3>Histórico</h3>
        <ul className="admin-timeline">
          {order.history.map((entry) => (
            <li key={entry.id}>
              {entry.from_status && entry.from_status === entry.to_status ? (
                historyEventName(entry.reason)
              ) : (
                <>
                  {statusLabel(entry.from_status ?? "—")} →{" "}
                  {entry.reason === "entrega confirmada pelo gestor" && entry.to_status === "completed"
                    ? "Entregue"
                    : statusLabel(entry.to_status)}
                </>
              )}{" "}
              · {formatDateTime(entry.created_at)}
              {entry.actor_ref ? ` · ${entry.actor_ref}` : ""}
              {entry.reason ? <p>{isoDatesToBr(entry.reason)}</p> : null}
            </li>
          ))}
        </ul>
      </details>
      {productionPrompt ? (
        // O plugin trata o clique fora como elemento estático. O diálogo e o Escape continuam no elemento seguinte.
        // eslint-disable-next-line jsx-a11y/no-static-element-interactions
        <div
          className="admin-dialog-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              onDismissProduction();
            }
          }}
        >
          {/* eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions -- role=dialog num div não entra na exceção do plugin, que só libera a tag dialog */}
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="unpaid-production-title"
            className="admin-dialog"
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                event.preventDefault();
                onDismissProduction();
              }
            }}
          >
            <h2 id="unpaid-production-title">
              {productionPrompt.uncertain
                ? "O pagamento deste pedido não pôde ser confirmado. Deseja iniciar a produção mesmo assim?"
                : "Este pedido ainda não está pago. Deseja iniciar a produção mesmo assim?"}
            </h2>
            <p>Referência {productionPrompt.public_reference}</p>
            <p>Total: {formatCents(productionPrompt.total_cents, productionPrompt.currency)}</p>
            <p>Condição financeira: {productionPrompt.financial_label}</p>
            {order.duplicate_paid ? (
              <p>
                Este cliente tem o pedido{" "}
                <a href={`/admin/pedidos/${order.duplicate_paid.id}`}>{order.duplicate_paid.public_reference}</a> pago
                com os mesmos itens. Pode ser o mesmo pedido.
              </p>
            ) : null}
            {order.production_date_notice ? <p>{order.production_date_notice}</p> : null}
            <div className="admin-dialog-actions">
              <button
                type="button"
                className="admin-secondary"
                ref={dismissProductionRef}
                onClick={onDismissProduction}
                disabled={busy}
              >
                Voltar
              </button>
              <button type="button" className="admin-primary" onClick={onConfirmUnpaidProduction} disabled={busy}>
                Iniciar mesmo sem pagamento
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
