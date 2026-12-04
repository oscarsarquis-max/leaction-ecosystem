import { useEffect, useId, useState, type MouseEvent } from "react";
import { cancelLibrarySubscription } from "../features/baker-library/libraryApi";
import { fetchHouseFidelity, logoutHouseFidelity } from "../shop/houseFidelityApi";
import { CodeSignIn } from "./CodeSignIn";

type Situation = {
  identified: boolean;
  name?: string | null;
  assinatura?: {
    label: string;
    status: string;
    status_label: string;
    authorized: boolean;
    cancelable?: boolean;
    cancel_policy?: string | null;
  };
  consultas_ia?: {
    label: string;
    credits?: number | null;
    monthly_credits?: number | null;
    pack_credits?: number | null;
    pack_expires?: boolean;
  };
  fidelidade?: { label: string; enrolled: boolean; bread_credits: number; stamps_label?: string | null };
  plans_href?: string | null;
  message?: string | null;
};

const STATUS_LABEL: Record<string, string> = {
  active: "ativa",
  pending: "pendente",
  cancelled_with_access: "renovação cancelada, acesso vigente",
  none: "sem assinatura",
};

export function HeaderCustomerStatus() {
  const [situation, setSituation] = useState<Situation | null>(null);
  const [open, setOpen] = useState(false);
  const [hint, setHint] = useState<string | null>(null);
  const [busy, setBusy] = useState<"cancel" | "logout" | null>(null);
  const panelId = useId();

  useEffect(() => {
    let cancelled = false;
    if (typeof fetch !== "function") {
      setSituation({ identified: false });
      return;
    }
    fetch("/api/v1/conta/situacao", { credentials: "include" })
      .then((response) => (response.ok ? response.json() : null))
      .then((payload) => {
        if (!cancelled && payload) setSituation(payload);
      })
      .catch(() => {
        if (!cancelled) setSituation({ identified: false });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function refreshSituation() {
    const [next, fidelity] = await Promise.all([
      fetch("/api/v1/conta/situacao", { credentials: "include" }).then((response) => response.json()),
      fetchHouseFidelity().catch(() => null),
    ]);
    setSituation(next);
    if (fidelity && next) {
      setSituation({
        ...next,
        fidelidade: {
          ...next.fidelidade,
          enrolled: Boolean(fidelity.participant) || next.fidelidade?.enrolled,
          bread_credits: fidelity.participant?.credits ?? next.fidelidade?.bread_credits ?? 0,
          stamps_label: fidelity.participant?.progress_label ?? next.fidelidade?.stamps_label,
        },
      });
    }
  }

  async function onCancelRenewal() {
    if (!situation?.assinatura?.cancelable) {
      return;
    }
    if (!window.confirm("Cancelar só a renovação automática? O período já pago continua até o vencimento.")) {
      return;
    }
    setBusy("cancel");
    setHint(null);
    try {
      const result = await cancelLibrarySubscription();
      setHint(result.message || "A renovação automática foi cancelada.");
      await refreshSituation();
    } catch {
      setHint("Não foi possível cancelar a renovação agora. Tente de novo em instantes.");
    } finally {
      setBusy(null);
    }
  }

  async function onLogout() {
    setBusy("logout");
    setHint(null);
    try {
      await logoutHouseFidelity();
      setSituation({ identified: false });
      setOpen(false);
    } catch {
      setHint("Não foi possível sair agora. Tente de novo em instantes.");
    } finally {
      setBusy(null);
    }
  }

  function goToAdmin(event: MouseEvent<HTMLAnchorElement>) {
    event.preventDefault();
    setOpen(false);
    window.location.hash = "acesso";
    window.requestAnimationFrame(() => {
      const form = document.getElementById("acesso");
      const field = form?.querySelector<HTMLElement>("input:not([aria-hidden='true']), button[type='submit']");
      field?.focus();
    });
  }

  const identified = Boolean(situation?.identified);
  const status = situation?.assinatura?.status || "none";
  const statusLabel = situation?.assinatura?.status_label || STATUS_LABEL[status] || STATUS_LABEL.none;
  const ai = situation?.consultas_ia?.credits;
  const monthly = situation?.consultas_ia?.monthly_credits;
  const pack = situation?.consultas_ia?.pack_credits;
  const bread = situation?.fidelidade?.bread_credits ?? 0;
  const enrolled = Boolean(situation?.fidelidade?.enrolled);

  return (
    <div className={`header-customer${identified ? " is-identified" : ""}`}>
      <button
        type="button"
        className="header-customer-toggle"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
      >
        {identified ? (
          <span className="header-customer-summary">
            <span>
              <strong>Assinatura</strong> {statusLabel}
            </span>
            <span>
              <strong>Mensal</strong> {typeof monthly === "number" ? monthly : typeof ai === "number" ? ai : "—"}
            </span>
            <span>
              <strong>Avulso</strong> {typeof pack === "number" ? pack : "—"}
            </span>
            <span>
              <strong>Fidelidade</strong> {enrolled ? `${bread} crédito${bread === 1 ? "" : "s"} de pão` : "sem adesão"}
            </span>
          </span>
        ) : (
          "Identifique-se"
        )}
      </button>
      {open ? (
        <div id={panelId} className="header-customer-panel" role="dialog" aria-label="Situação da conta">
          {identified ? (
            <>
              <p>
                <strong>Assinatura:</strong> {statusLabel}
              </p>
              <p>
                <strong>Consultas do mês:</strong>{" "}
                {typeof monthly === "number" ? monthly : typeof ai === "number" ? ai : "indisponível agora"}
              </p>
              <p>
                <strong>Pacote avulso:</strong> {typeof pack === "number" ? pack : "indisponível agora"}
                {typeof pack === "number" ? " · sem vencimento" : ""}
              </p>
              <p>
                <strong>Fidelidade / créditos de pão:</strong>{" "}
                {enrolled ? `${bread} crédito${bread === 1 ? "" : "s"} de pão` : "sem adesão à fidelidade"}
              </p>
              {situation?.assinatura?.cancelable ? (
                <button type="button" className="text-button" disabled={busy === "cancel"} onClick={() => void onCancelRenewal()}>
                  {busy === "cancel" ? "Cancelando renovação…" : "Gerenciar assinatura"}
                </button>
              ) : null}
              {situation?.plans_href ? (
                <a href={situation.plans_href}>Ver planos</a>
              ) : null}
              <button type="button" className="text-button" disabled={busy !== null} onClick={() => void onLogout()}>
                {busy === "logout" ? "Saindo…" : "Sair"}
              </button>
            </>
          ) : (
            <>
              <p className="header-customer-note">
                <strong>Para comprar não precisa entrar.</strong> Entre para a compra contar ponto na
                fidelidade e para usar a sua assinatura.
              </p>
              <CodeSignIn
                onSignedIn={async () => {
                  await refreshSituation();
                  setOpen(false);
                }}
              />
              <a className="header-admin-link" href="#acesso" onClick={goToAdmin}>
                Acesso administrativo
              </a>
            </>
          )}
          {hint ? <p role="status">{hint}</p> : null}
        </div>
      ) : null}
    </div>
  );
}
