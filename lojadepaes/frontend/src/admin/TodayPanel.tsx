import { useCallback, useEffect, useState } from "react";
import { adminRequest } from "./api";
import "./detail2.css";

/** Uma entrega ou retirada do dia, já com o horário a cumprir. */
export type TodayDelivery = {
  order_id: string;
  reference: string;
  href: string;
  time: string | null;
  customer: string;
  modality: "pickup" | "delivery" | string;
  summary: string;
  payment_label: string;
  paid: boolean;
  late: boolean;
  delivered: boolean;
};

export type TodayPending = { kind: string; label: string; href: string };

export type TodayData = {
  day: "today" | "tomorrow";
  date: string;
  date_label: string;
  bread_units: number;
  bake: Array<{ name: string; qty: number }>;
  deliveries: TodayDelivery[];
  pending: TodayPending[];
};

export type ReminderSettings = {
  evening_enabled: boolean;
  evening_time: string;
  morning_enabled: boolean;
  morning_time: string;
  before_enabled: boolean;
  before_minutes: number;
  late_enabled: boolean;
};

type Props = {
  onOpen: (href: string) => void;
  /** Só para testes: dia aberto ao carregar. */
  initialDay?: "today" | "tomorrow";
};

function eveningNow(): boolean {
  const hour = Number(
    new Intl.DateTimeFormat("en-US", { hour: "numeric", hour12: false, timeZone: "America/Sao_Paulo" }).format(new Date()),
  );
  return hour >= 15;
}

function modalityWord(modality: string): string {
  return modality === "delivery" ? "entrega" : "retirada";
}

export function TodayPanel({ onOpen, initialDay }: Props) {
  const [day, setDay] = useState<"today" | "tomorrow">(initialDay ?? (eveningNow() ? "tomorrow" : "today"));
  const [data, setData] = useState<TodayData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settings, setSettings] = useState<ReminderSettings | null>(null);
  const [settingsNote, setSettingsNote] = useState<string | null>(null);

  const load = useCallback(() => {
    let cancelled = false;
    adminRequest<TodayData>(`/api/v1/admin/ops/today?day=${day}`)
      .then((payload) => {
        if (cancelled) return;
        if (!payload || !Array.isArray(payload.deliveries) || !Array.isArray(payload.bake) || !Array.isArray(payload.pending)) {
          setError("Não foi possível carregar o dia.");
          return;
        }
        setData(payload);
        setError(null);
      })
      .catch(() => {
        if (!cancelled) {
          setError("Não foi possível carregar o dia.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [day]);

  useEffect(() => load(), [load]);

  async function markDelivered(row: TodayDelivery) {
    setBusy(row.order_id);
    try {
      await adminRequest(`/api/v1/admin/orders/${row.order_id}/confirm-delivery`, {
        method: "POST",
        body: JSON.stringify({ align_date_to_delivery: false, align_origin: "store" }),
      });
      load();
    } catch {
      setError(`Não foi possível marcar ${row.reference} como entregue. Abra o pedido para ver o motivo.`);
    } finally {
      setBusy(null);
    }
  }

  async function openSettings() {
    setSettingsOpen((current) => !current);
    if (!settings) {
      try {
        setSettings(await adminRequest<ReminderSettings>("/api/v1/admin/ops/reminders"));
      } catch {
        setSettingsNote("Não foi possível carregar os horários dos avisos.");
      }
    }
  }

  async function saveSettings() {
    if (!settings) return;
    setSettingsNote(null);
    try {
      setSettings(
        await adminRequest<ReminderSettings>("/api/v1/admin/ops/reminders", {
          method: "PUT",
          body: JSON.stringify(settings),
        }),
      );
      setSettingsNote("Horários salvos.");
    } catch {
      setSettingsNote("Não foi possível salvar os horários.");
    }
  }

  const late = data?.deliveries.filter((row) => row.late && !row.delivered) ?? [];
  const onTime = data?.deliveries.filter((row) => !(row.late && !row.delivered)) ?? [];
  const isToday = day === "today";

  return (
    <section className="admin-page d2 admin-today" aria-label="Hoje e amanhã">
      <div className="d2-who">
        <h1>{isToday ? "Hoje" : "Amanhã"}</h1>
      </div>
      <div role="tablist" aria-label="Dia" className="d2-tabs">
        <button type="button" role="tab" aria-selected={isToday} className={isToday ? "is-on" : undefined} onClick={() => setDay("today")}>
          Hoje{data && isToday ? ` · ${data.date_label}` : ""}
        </button>
        <button type="button" role="tab" aria-selected={!isToday} className={!isToday ? "is-on" : undefined} onClick={() => setDay("tomorrow")}>
          Amanhã{data && !isToday ? ` · ${data.date_label}` : ""}
        </button>
      </div>
      {error ? (
        <p className="d2-alert" role="alert">
          {error}
        </p>
      ) : null}
      {!data && !error ? <p className="admin-muted">Carregando…</p> : null}

      {data ? (
        <>
          {late.length > 0 ? (
            <div className="d2-card d2-late">
              <h2>Atrasado</h2>
              {late.map((row) => (
                <DeliveryRow key={row.order_id} row={row} busy={busy === row.order_id} onOpen={onOpen} onDone={markDelivered} />
              ))}
            </div>
          ) : null}

          {!isToday || data.bake.length > 0 ? (
            <div className="d2-total">
              <h2>
                O que produzir{data.bread_units > 0 ? ` · ${data.bread_units} pães` : ""}
              </h2>
              {data.bake.length === 0 ? <p className="admin-muted">Nenhum pão para esta fornada.</p> : null}
              {data.bake.map((row) => (
                <p key={row.name} className="d2-line">
                  <span>{row.name}</span>
                  <strong>{row.qty}</strong>
                </p>
              ))}
            </div>
          ) : null}

          <div className="d2-card">
            <h2>Entregas e retiradas</h2>
            {onTime.length === 0 ? <p className="admin-muted">Nenhuma {isToday ? "hoje" : "amanhã"}.</p> : null}
            {onTime.map((row) => (
              <DeliveryRow
                key={row.order_id}
                row={row}
                busy={busy === row.order_id}
                onOpen={onOpen}
                onDone={isToday ? markDelivered : undefined}
              />
            ))}
          </div>

          <div className="d2-card">
            <h2>{isToday ? "Precisa de você" : "Resolver ainda hoje"}</h2>
            {data.pending.length === 0 ? <p className="admin-muted">Nada pendente.</p> : null}
            {data.pending.map((row) => (
              <button key={`${row.kind}-${row.href}`} type="button" className="d2-pending" onClick={() => onOpen(row.href)}>
                <span>{row.label}</span>
                <span aria-hidden="true">›</span>
              </button>
            ))}
          </div>
        </>
      ) : null}

      <button type="button" className="d2-link" aria-expanded={settingsOpen} onClick={() => void openSettings()}>
        Horários dos avisos no celular {settingsOpen ? "▴" : "▾"}
      </button>
      {settingsOpen && settings ? (
        <div className="d2-panel">
          <label className="admin-check">
            <input
              type="checkbox"
              checked={settings.evening_enabled}
              onChange={(event) => setSettings({ ...settings, evening_enabled: event.target.checked })}
            />
            Resumo na véspera
          </label>
          <label>
            Horário do resumo da véspera
            <input
              type="time"
              value={settings.evening_time}
              onChange={(event) => setSettings({ ...settings, evening_time: event.target.value })}
            />
          </label>
          <label className="admin-check">
            <input
              type="checkbox"
              checked={settings.morning_enabled}
              onChange={(event) => setSettings({ ...settings, morning_enabled: event.target.checked })}
            />
            Lembrete na manhã do dia
          </label>
          <label>
            Horário do lembrete da manhã
            <input
              type="time"
              value={settings.morning_time}
              onChange={(event) => setSettings({ ...settings, morning_time: event.target.value })}
            />
          </label>
          <label className="admin-check">
            <input
              type="checkbox"
              checked={settings.before_enabled}
              onChange={(event) => setSettings({ ...settings, before_enabled: event.target.checked })}
            />
            Aviso antes de cada entrega
          </label>
          <label>
            Minutos antes
            <input
              type="number"
              min={10}
              max={240}
              step={5}
              value={settings.before_minutes}
              onChange={(event) => setSettings({ ...settings, before_minutes: Number(event.target.value) })}
            />
          </label>
          <label className="admin-check">
            <input
              type="checkbox"
              checked={settings.late_enabled}
              onChange={(event) => setSettings({ ...settings, late_enabled: event.target.checked })}
            />
            Alerta quando o horário passar sem "Entregue"
          </label>
          <button type="button" className="admin-primary" onClick={() => void saveSettings()}>
            Salvar horários
          </button>
          {settingsNote ? <p role="status">{settingsNote}</p> : null}
        </div>
      ) : settingsOpen && settingsNote ? (
        <p className="d2-alert">{settingsNote}</p>
      ) : null}
    </section>
  );
}

function DeliveryRow({
  row,
  busy,
  onOpen,
  onDone,
}: {
  row: TodayDelivery;
  busy: boolean;
  onOpen: (href: string) => void;
  onDone?: (row: TodayDelivery) => void;
}) {
  return (
    <div className="d2-delivery">
      <span className="d2-time">{row.time ?? "—"}</span>
      <button type="button" className="d2-delivery-main" onClick={() => onOpen(row.href)}>
        <strong>
          {row.customer} · {modalityWord(row.modality)}
        </strong>
        <small>
          {row.summary} · {row.payment_label}
          {row.time ? "" : " · sem horário"}
        </small>
      </button>
      {row.delivered ? (
        <span className="d2-chip is-ok">Entregue</span>
      ) : onDone ? (
        <button
          type="button"
          className={row.late ? "admin-primary" : "admin-secondary"}
          disabled={busy}
          aria-label={`Marcar ${row.reference} como entregue`}
          onClick={() => onDone(row)}
        >
          {busy ? "…" : "Entregue"}
        </button>
      ) : null}
    </div>
  );
}
