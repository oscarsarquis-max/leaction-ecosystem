import { useEffect, useState } from "react";
import { formatCents, formatDateTime, formatDay, formatShortDay, notificationStatusLabel, paes, statusLabel } from "./format";
import type { AcceptPreview, CatalogChoice, DateRequestDetail } from "./types";
import "./detail2.css";

const EVENT_LABELS: Record<string, string> = {
  created: "Solicitação recebida",
  available: "Disponibilidade informada",
  proposed: "Outra data proposta ao cliente",
  closed: "Encerrada com justificativa ao cliente",
  closed_silent: "Encerrada no registro",
  awaiting_details: "Aceite autorizado; faltam dados",
  converted: "Pedido formalizado e data reservada",
  fulfilled: "Encerrada: já atendida por pedido existente",
  accepted_notice: "Comunicação corretiva de aceite e pagamento",
};

type Address = {
  delivery_street: string;
  delivery_number: string;
  delivery_complement: string;
  delivery_district: string;
  delivery_city: string;
  delivery_state: string;
  delivery_postal_code: string;
};

const EMPTY_ADDRESS: Address = {
  delivery_street: "",
  delivery_number: "",
  delivery_complement: "",
  delivery_district: "",
  delivery_city: "",
  delivery_state: "",
  delivery_postal_code: "",
};

type CommercialLine = { variant_id: string; quantity: number; kit_choices?: string[] };

type ActPayload = {
  proposed_date?: string | null;
  note?: string | null;
  address?: Address | null;
  lines?: CommercialLine[];
  order_id?: string;
  notify_customer?: boolean;
  confirm_different_order?: boolean;
  /** O gestor aceita passando por cima das regras da agenda (exceção registrada). */
  operator_override?: boolean;
};

type DraftLine = { key: string; variant_id: string; quantity: string; kit_choices: string[] };

function kitUnitsOf(choices: CatalogChoice[], variantId: string): number {
  return choices.find((choice) => choice.variant_id === variantId)?.kit_units ?? 0;
}

/** Linhas completas do rascunho; kit só entra com todos os sabores escolhidos. */
function completeLines(draft: DraftLine[], choices: CatalogChoice[]): CommercialLine[] {
  const lines: CommercialLine[] = [];
  for (const row of draft) {
    if (!row.variant_id || !/^[1-9]\d*$/.test(row.quantity.trim())) {
      continue;
    }
    const units = kitUnitsOf(choices, row.variant_id);
    if (units > 0) {
      const flavors = row.kit_choices.slice(0, units);
      if (flavors.length !== units || flavors.some((slug) => !slug)) {
        continue;
      }
      lines.push({ variant_id: row.variant_id, quantity: Number(row.quantity), kit_choices: flavors });
    } else {
      lines.push({ variant_id: row.variant_id, quantity: Number(row.quantity) });
    }
  }
  return lines;
}

type Props = {
  request: DateRequestDetail | null;
  loading: boolean;
  error: string | null;
  busyAction: string | null;
  onBack: () => void;
  onReload: () => void;
  onAct: (
    action:
      | "propose"
      | "close"
      | "close_silent"
      | "accept"
      | "request_completion"
      | "move_existing_order"
      | "close_as_fulfilled",
    payload: ActPayload,
  ) => void;
  onRetry?: (outboxId: string) => void;
  onQuote?: (lines: CommercialLine[]) => Promise<AcceptPreview>;
};

function communicationLabel(status: string): string {
  if (status === "pending" || status === "skipped") {
    return "Encerramento registrado — comunicação pendente";
  }
  if (status === "failed") {
    return "Falha no envio da justificativa";
  }
  if (status === "sent") {
    return "Justificativa aceita pelo serviço de e-mail — não comprova entrega na caixa";
  }
  return notificationStatusLabel(status);
}

export function DateRequestDetailView({
  request,
  loading,
  error,
  busyAction,
  onBack,
  onReload,
  onAct,
  onRetry,
  onQuote,
}: Props) {
  const [note, setNote] = useState("");
  const [proposed, setProposed] = useState("");
  const [acceptDate, setAcceptDate] = useState("");
  const [silentOpen, setSilentOpen] = useState(false);
  const [silentReason, setSilentReason] = useState("");
  const [proposeOpen, setProposeOpen] = useState(false);
  const [closeOpen, setCloseOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [addressOpen, setAddressOpen] = useState(false);
  const [address, setAddress] = useState<Address>(EMPTY_ADDRESS);
  const [draft, setDraft] = useState<DraftLine[]>([]);
  const [quoted, setQuoted] = useState<AcceptPreview | null>(null);
  const [quoteError, setQuoteError] = useState<string | null>(null);

  useEffect(() => {
    if (!request?.accept_preview?.needs_catalog_choice) {
      return;
    }
    const informed = request.accept_preview.informed_quantity;
    const suggestion = request.accept_preview.suggestion;
    setQuoted(null);
    setQuoteError(null);
    setDraft([
      {
        key: "linha-1",
        variant_id: suggestion?.variant_id ?? "",
        quantity: informed ? String(informed) : "",
        kit_choices: [],
      },
    ]);
  }, [request?.id, request?.accept_preview?.needs_catalog_choice, request?.accept_preview?.informed_quantity, request?.accept_preview?.suggestion?.variant_id]);

  useEffect(() => {
    if (!onQuote || !request?.accept_preview?.needs_catalog_choice) {
      return;
    }
    const complete = completeLines(draft, request.accept_preview.catalog_choices ?? []);
    if (complete.length === 0 || complete.length !== draft.length) {
      setQuoted(null);
      return;
    }
    let cancelled = false;
    onQuote(complete)
      .then((preview) => {
        if (!cancelled) {
          setQuoted(preview);
          setQuoteError(null);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setQuoted(null);
          setQuoteError("Não foi possível calcular o preço vigente.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [draft, onQuote, request?.id, request?.accept_preview?.needs_catalog_choice, request?.accept_preview?.catalog_choices]);

  if (loading && !request) {
    return (
      <section className="admin-page">
        <p className="admin-muted">Carregando solicitação…</p>
      </section>
    );
  }
  if (!request) {
    return (
      <section className="admin-page">
        <p className="admin-error" role="alert">
          {error ?? "Solicitação não encontrada."}{" "}
          <button type="button" className="admin-link" onClick={onReload}>
            Tentar de novo
          </button>
        </p>
        <button type="button" className="admin-secondary" onClick={onBack}>
          Voltar à fila
        </button>
      </section>
    );
  }

  const open = request.allowed_actions.length > 0;
  const serverPreview = request.accept_preview;
  const preview = quoted ?? serverPreview;
  const existing = preview?.existing_orders ?? [];
  const existingCount = existing.length;
  const warnings = preview?.warnings ?? [];
  const catalogChoices = serverPreview?.catalog_choices ?? [];
  const kitFlavors = serverPreview?.kit_flavors ?? [];
  const needsChoice = Boolean(serverPreview?.needs_catalog_choice);
  const draftLines = needsChoice ? completeLines(draft, catalogChoices) : undefined;
  const choiceMissing = needsChoice && !quoted;
  const acceptLabel =
    existingCount > 0
      ? "Criar outro pedido para ela"
      : warnings.length > 0
        ? "Aceitar mesmo assim e enviar o pagamento"
        : "Aceitar e enviar o pagamento";
  const declined = request.notifications.filter((row) => row.kind === "date_request_declined");
  const closePreview = `A Loja avaliou sua solicitação de data ${formatDay(request.desired_date)} e não poderá atender.\n\n${note.trim()}`;
  const contactHref = (value: string) => `mailto:${value}`;
  const chip =
    request.status === "converted"
      ? { label: "Virou pedido", cls: "d2-chip is-ok" }
      : request.status === "closed"
        ? { label: "Encerrada", cls: "d2-chip is-off" }
        : { label: statusLabel(request.status), cls: "d2-chip" };
  function openOnly(panel: "propose" | "close" | "silent" | "address" | null) {
    setProposeOpen(panel === "propose");
    setCloseOpen(panel === "close");
    setSilentOpen(panel === "silent");
    setAddressOpen(panel === "address");
    if (panel !== null) {
      setMenuOpen(false);
    }
  }
  function accept() {
    onAct("accept", {
      note: note || null,
      operator_override: true,
      proposed_date: acceptDate || null,
      confirm_different_order: existingCount > 0,
      address: address.delivery_street.trim() ? address : null,
      lines: draftLines,
    });
  }

  return (
    <section className="admin-page d2 admin-date-request-detail">
      <header className="d2-head">
        <button type="button" className="d2-back" aria-label="Voltar à fila" onClick={onBack}>
          ←
        </button>
        <div className="d2-headtext">
          <span className="d2-eyebrow">Solicitação · {request.public_reference}</span>
          <span className="d2-when">Pede {formatShortDay(request.desired_date)}</span>
        </div>
        <span className={chip.cls}>{chip.label}</span>
      </header>
      {error ? (
        <p className="admin-error" role="alert">
          {error}
        </p>
      ) : null}

      <div className="d2-who">
        <h1>{request.customer_name}</h1>
        <div className="d2-contacts">
          <a href={contactHref(request.customer_email)}>{request.customer_email}</a>
        </div>
        {request.message ? (
          <blockquote className="d2-quote">
            <small>Ela escreveu</small>
            {request.message}
          </blockquote>
        ) : null}
        {request.cart_context && request.cart_context.length > 0 ? (
          <p className="d2-quote">
            <small>Escolheu na vitrine</small>
            {request.cart_context.map((line) => `${line.quantity}× ${line.product_name} (${line.variant_name})`).join("; ")}
          </p>
        ) : null}
        {request.proposed_date ? <p className="d2-note">Você propôs {formatDay(request.proposed_date)}.</p> : null}
        {request.converted_order_href ? (
          <p>
            <a className="admin-link" href={request.converted_order_href}>
              Abrir o pedido
            </a>
          </p>
        ) : null}
      </div>

      {open && existingCount > 0 ? (
        <div className="d2-card">
          <h2>Ela já tem pedido</h2>
          {existing.map((row) => {
            const sameDate = row.production_local_date === preview?.accepted_date;
            const canClose = row.can_close_as_fulfilled !== false;
            const close = canClose ? (
              <button
                key={`close-${row.id}`}
                type="button"
                className={sameDate ? "admin-primary" : "admin-secondary"}
                disabled={busyAction !== null}
                onClick={() => onAct("close_as_fulfilled", { order_id: row.id, lines: draftLines })}
              >
                Encerrar: já atendida por {row.public_reference}
              </button>
            ) : null;
            const move =
              sameDate || !preview ? null : (
                <button
                  key={`move-${row.id}`}
                  type="button"
                  className="admin-primary"
                  disabled={busyAction !== null}
                  onClick={() =>
                    onAct("move_existing_order", { order_id: row.id, notify_customer: true, lines: draftLines })
                  }
                >
                  Mover {row.public_reference} para {formatShortDay(preview.accepted_date)}
                </button>
              );
            return (
              <div key={row.id} className="d2-actions">
                <p className="d2-line">
                  <span>
                    {row.public_reference}
                    {row.production_local_date ? ` · ${formatShortDay(row.production_local_date)}` : ""}
                    <small>{row.items_summary}</small>
                  </span>
                  <span>{row.payment}</span>
                </p>
                {sameDate ? [close, move] : [move, close]}
              </div>
            );
          })}
        </div>
      ) : null}

      {open && preview ? (
        <>
          <div className="d2-card">
            <h2>O que ela vai levar</h2>
            {needsChoice ? (
              <>
                {draft.map((row, index) => (
                  <div key={row.key} className="admin-catalog-row d2-actions">
                    <label>
                      Produto
                      <select
                        aria-label={draft.length > 1 ? `Pão ${index + 1}` : "Pão do catálogo"}
                        value={row.variant_id}
                        onChange={(event) =>
                          setDraft((current) =>
                            current.map((item) =>
                              item.key === row.key ? { ...item, variant_id: event.target.value, kit_choices: [] } : item,
                            ),
                          )
                        }
                      >
                        <option value="">Escolha o produto</option>
                        {catalogChoices.map((choice) => (
                          <option key={choice.variant_id} value={choice.variant_id}>
                            {choice.product_name} ({choice.variant_name}) · {formatCents(choice.unit_cents)}
                          </option>
                        ))}
                      </select>
                    </label>
                    {kitUnitsOf(catalogChoices, row.variant_id) > 0 ? (
                      <div className="d2-pair">
                        {Array.from({ length: kitUnitsOf(catalogChoices, row.variant_id) }, (_, slot) => (
                          <label key={`${row.key}-sabor-${slot}`}>
                            Sabor do {slot + 1}º pão
                            <select
                              aria-label={
                                draft.length > 1 ? `Sabor ${slot + 1} do item ${index + 1}` : `Sabor do pão ${slot + 1}`
                              }
                              value={row.kit_choices[slot] ?? ""}
                              onChange={(event) =>
                                setDraft((current) =>
                                  current.map((item) => {
                                    if (item.key !== row.key) {
                                      return item;
                                    }
                                    const next = [...item.kit_choices];
                                    next[slot] = event.target.value;
                                    return { ...item, kit_choices: next };
                                  }),
                                )
                              }
                            >
                              <option value="">Escolha</option>
                              {kitFlavors.map((flavor) => (
                                <option key={flavor.slug} value={flavor.slug}>
                                  {flavor.name}
                                </option>
                              ))}
                            </select>
                          </label>
                        ))}
                      </div>
                    ) : null}
                    <label>
                      Quantidade
                      <input
                        aria-label={draft.length > 1 ? `Quantidade ${index + 1}` : "Quantidade"}
                        inputMode="numeric"
                        value={row.quantity}
                        onChange={(event) =>
                          setDraft((current) =>
                            current.map((item) =>
                              item.key === row.key ? { ...item, quantity: event.target.value } : item,
                            ),
                          )
                        }
                      />
                    </label>
                  </div>
                ))}
                <div className="d2-row">
                  <button
                    type="button"
                    className="d2-link"
                    onClick={() =>
                      setDraft((current) => [
                        ...current,
                        { key: `linha-${current.length + 1}`, variant_id: "", quantity: "", kit_choices: [] },
                      ])
                    }
                  >
                    + Outro item
                  </button>
                  {draft.length > 1 ? (
                    <button
                      type="button"
                      className="d2-link"
                      onClick={() => setDraft((current) => current.slice(0, -1))}
                    >
                      Tirar o último
                    </button>
                  ) : null}
                </div>
              </>
            ) : preview.items.length > 0 ? (
              preview.items.map((item) => (
                <p key={`${item.product_name}-${item.variant_name}`} className="d2-line">
                  <span>
                    {item.quantity}× {item.product_name}
                    <small>{item.variant_name}</small>
                  </span>
                  <span>{formatCents(item.line_cents)}</span>
                </p>
              ))
            ) : (
              <p className="admin-muted">
                {request.intended_quantity ? paes(request.intended_quantity) : "Quantidade não informada"}
              </p>
            )}
            {choiceMissing ? <p className="admin-muted">Escolha o produto para ver o preço.</p> : null}
            {!needsChoice && preview.gaps.length > 0 ? (
              <p className="d2-alert" role="status">
                Falta para montar o pedido: {preview.gaps.join("; ")}.
              </p>
            ) : null}
            {quoteError ? (
              <p className="d2-alert" role="alert">
                {quoteError}
              </p>
            ) : null}
          </div>

          <div className="d2-card">
            <h2>Data da fornada</h2>
            <input
              type="date"
              aria-label="Data da fornada"
              value={acceptDate || preview.accepted_date}
              onChange={(event) => setAcceptDate(event.target.value === preview.accepted_date ? "" : event.target.value)}
            />
            {acceptDate ? (
              <p className="admin-muted">
                Data combinada com a cliente: o pedido sai para {formatDay(acceptDate)} (ela pediu{" "}
                {formatDay(preview.accepted_date)}).
              </p>
            ) : null}
            {warnings.length > 0 ? (
              <div className="d2-note" role="status">
                <strong>Aceite por exceção.</strong> Você pode aceitar mesmo assim; fica registrado no histórico.
                <ul>
                  {warnings.map((text) => (
                    <li key={text}>{text}</li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>

          <div className="d2-total">
            {preview.items.map((item) => (
              <p key={`t-${item.product_name}-${item.variant_name}`} className="d2-line">
                <span>
                  {item.quantity}× {item.variant_name}
                </span>
                <span>{formatCents(item.line_cents)}</span>
              </p>
            ))}
            <p className="d2-line">
              <span>Entrega</span>
              <span>{preview.has_address ? "endereço informado" : "ela informa no pagamento"}</span>
            </p>
            <p className="d2-line is-sum">
              <span>Total</span>
              <span>{preview.total_cents != null ? formatCents(preview.total_cents, preview.currency) : "—"}</span>
            </p>
          </div>

          <div className="d2-actions">
            <button
              type="button"
              className={existingCount > 0 ? "admin-secondary" : "admin-primary"}
              disabled={busyAction !== null || !preview.can_accept}
              onClick={accept}
            >
              {acceptLabel}
            </button>
            <div className="d2-row">
              <button
                type="button"
                className="admin-secondary"
                disabled={busyAction !== null}
                aria-expanded={proposeOpen}
                onClick={() => openOnly(proposeOpen ? null : "propose")}
              >
                Propor outra data
              </button>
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
                {request.allowed_actions.includes("close_silent") ? (
                  <button type="button" className="is-danger" onClick={() => openOnly("silent")}>
                    <strong>Cancelar</strong>
                    <small>Sai da fila. A cliente não recebe mensagem.</small>
                  </button>
                ) : null}
                <button type="button" onClick={() => openOnly("close")}>
                  <strong>Recusar e avisar a cliente</strong>
                  <small>Você escreve a mensagem; ela recebe por e-mail.</small>
                </button>
                {preview.ask_customer ? (
                  <button
                    type="button"
                    onClick={() => {
                      setMenuOpen(false);
                      onAct("request_completion", { note: note || null });
                    }}
                  >
                    <strong>Pedir os dados à cliente</strong>
                    <small>Ela recebe um link para completar o pedido.</small>
                  </button>
                ) : null}
                {!preview.has_address ? (
                  <button type="button" onClick={() => openOnly("address")}>
                    <strong>Informar o endereço agora</strong>
                    <small>Se você já tem o endereço de entrega.</small>
                  </button>
                ) : null}
              </div>
            ) : null}
            {proposeOpen ? (
              <div className="d2-panel">
                <p className="admin-muted">A cliente recebe a proposta e precisa responder. A fornada só é reservada no aceite.</p>
                <label>
                  Data alternativa
                  <input type="date" value={proposed} onChange={(event) => setProposed(event.target.value)} />
                </label>
                <label>
                  Mensagem opcional à cliente
                  <textarea value={note} onChange={(event) => setNote(event.target.value)} maxLength={2000} />
                </label>
                <button
                  type="button"
                  className="admin-primary"
                  disabled={busyAction !== null || !proposed}
                  onClick={() => onAct("propose", { proposed_date: proposed, note: note || null })}
                >
                  Enviar proposta
                </button>
              </div>
            ) : null}
            {silentOpen ? (
              <div className="d2-panel">
                <label>
                  Motivo interno (não vai para a cliente)
                  <input
                    value={silentReason}
                    onChange={(event) => setSilentReason(event.target.value)}
                    maxLength={120}
                    placeholder="Ex.: duplicada; cliente refez pela vitrine"
                  />
                </label>
                <button
                  type="button"
                  className="admin-danger"
                  disabled={busyAction !== null || !silentReason.trim()}
                  onClick={() => onAct("close_silent", { note: silentReason.trim() })}
                >
                  Cancelar solicitação
                </button>
              </div>
            ) : null}
            {closeOpen ? (
              <div className="d2-panel">
                <label>
                  Justificativa ao cliente
                  <textarea value={note} onChange={(event) => setNote(event.target.value)} maxLength={2000} required />
                </label>
                {note.trim() ? (
                  <blockquote className="d2-quote">
                    <small>Mensagem que será enviada</small>
                    <pre style={{ whiteSpace: "pre-wrap", margin: 0, font: "inherit" }}>{closePreview}</pre>
                  </blockquote>
                ) : (
                  <p className="admin-muted">Escreva a mensagem para liberar o envio.</p>
                )}
                <button
                  type="button"
                  className="admin-danger"
                  disabled={busyAction !== null || !note.trim()}
                  onClick={() => onAct("close", { note: note.trim() })}
                >
                  Enviar justificativa e encerrar
                </button>
              </div>
            ) : null}
            {addressOpen && !preview.has_address ? (
              <fieldset className="admin-address d2-panel">
                <legend>Endereço de entrega</legend>
                {(
                  [
                    ["delivery_street", "Rua"],
                    ["delivery_number", "Número"],
                    ["delivery_complement", "Complemento"],
                    ["delivery_district", "Bairro"],
                    ["delivery_city", "Cidade"],
                    ["delivery_state", "UF"],
                    ["delivery_postal_code", "CEP"],
                  ] as Array<[keyof Address, string]>
                ).map(([key, label]) => (
                  <label key={key}>
                    {label}
                    <input
                      value={address[key]}
                      maxLength={key === "delivery_state" ? 2 : undefined}
                      onChange={(event) => setAddress({ ...address, [key]: event.target.value })}
                    />
                  </label>
                ))}
              </fieldset>
            ) : null}
          </div>
        </>
      ) : null}

      {!open ? (
        <p className="admin-muted">
          {request.status === "converted"
            ? "Esta solicitação já virou pedido."
            : "Esta solicitação já foi encerrada."}
        </p>
      ) : null}

      <details className="d2-details">
        <summary>Ver detalhes (histórico e e-mails)</summary>
        <p>Recebida em {formatDateTime(request.created_at)} · situação: {statusLabel(request.status)}</p>
        {(preview?.complementary_pending?.length ?? 0) > 0 ? (
          <p>Ainda falta (não impede o aceite): {preview?.complementary_pending?.join(", ")}.</p>
        ) : null}
        <h3>Histórico</h3>
        {request.events.length === 0 ? <p>Sem eventos ainda.</p> : null}
        <ol>
          {request.events.map((event) => (
            <li key={`${event.created_at}-${event.action}`}>
              {formatDateTime(event.created_at)} — {EVENT_LABELS[event.action] ?? event.action}
              {event.detail && event.action !== "created" && event.action !== "closed" ? ` · ${event.detail}` : ""}
            </li>
          ))}
        </ol>
        <h3>E-mails</h3>
        {request.notifications.length === 0 ? <p>Nenhum e-mail enfileirado.</p> : null}
        <ul>
          {request.notifications.map((row) => (
            <li key={row.id || `${row.kind}-${row.status}`}>
              {row.kind === "date_request_declined" ? communicationLabel(row.status) : notificationStatusLabel(row.status)}
              {row.last_error ? ` · ${row.last_error}` : ""}
              {row.id && row.status === "failed" && onRetry ? (
                <>
                  {" "}
                  <button
                    type="button"
                    className="admin-link"
                    disabled={busyAction !== null}
                    onClick={() => onRetry(row.id as string)}
                  >
                    Tentar envio de novo
                  </button>
                </>
              ) : null}
            </li>
          ))}
        </ul>
        {request.status === "closed" && declined.length === 0 ? <p>Encerrada sem e-mail de justificativa.</p> : null}
      </details>
    </section>
  );
}
