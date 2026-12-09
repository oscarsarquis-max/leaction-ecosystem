import { useId, useRef, useState, type FormEvent } from "react";
import { identifyLibrary, verifyLibrary } from "../features/baker-library/libraryApi";
import { trackEvent } from "../shop/tracking";
import "./code-sign-in.css";

/**
 * Entrada do cliente por código, em dois passos:
 *  1. e-mail ou CPF → "Receber código" (o código vai só para o e-mail do cadastro);
 *  2. digitar o código → "Entrar".
 * Quem já tem um código do e-mail pode pular direto para o passo 2.
 * Usada no "Identifique-se" do topo e no carrinho (para a compra contar ponto).
 */

type IdKind = "email" | "cpf";

export function onlyDigits(value: string): string {
  return value.replace(/\D/g, "").slice(0, 11);
}

export function isValidCpf(value: string): boolean {
  const digits = onlyDigits(value);
  if (digits.length !== 11 || new Set(digits).size === 1) {
    return false;
  }
  const numbers = digits.split("").map(Number);
  const check = (limit: number) => {
    const total = numbers.slice(0, limit).reduce((sum, item, index) => sum + item * (limit + 1 - index), 0);
    const rest = (total * 10) % 11;
    return (rest === 10 ? 0 : rest) === numbers[limit];
  };
  return check(9) && check(10);
}

function formatCpf(digits: string): string {
  return digits
    .replace(/^(\d{3})(\d)/, "$1.$2")
    .replace(/^(\d{3})\.(\d{3})(\d)/, "$1.$2.$3")
    .replace(/\.(\d{3})(\d{1,2})$/, ".$1-$2");
}

type Props = {
  onSignedIn: () => void | Promise<void>;
  /** Texto do botão final; no carrinho, "Entrar e pontuar". */
  enterLabel?: string;
  /** Onde a pessoa entrou, só para o rastro do Sponge. */
  onde?: "topo" | "carrinho";
};

export function CodeSignIn({ onSignedIn, enterLabel = "Entrar", onde = "topo" }: Props) {
  const [step, setStep] = useState<"who" | "code">("who");
  const [idKind, setIdKind] = useState<IdKind>("email");
  const [email, setEmail] = useState("");
  const [cpf, setCpf] = useState("");
  const [code, setCode] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"send" | "enter" | null>(null);
  const whoId = useId();
  const codeId = useId();
  const codeRef = useRef<HTMLInputElement | null>(null);

  function who(): { email: string } | { cpf: string } | null {
    if (idKind === "cpf") {
      if (!isValidCpf(cpf)) {
        setError("Confira o CPF: ele precisa ter 11 números válidos.");
        return null;
      }
      return { cpf: onlyDigits(cpf) };
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError("Confira o e-mail do cadastro.");
      return null;
    }
    return { email: email.trim() };
  }

  async function sendCode(event?: FormEvent) {
    event?.preventDefault();
    const target = who();
    if (!target) return;
    setBusy("send");
    setError(null);
    try {
      const result = await identifyLibrary(target);
      trackEvent("entrar_codigo_pedir", { dados: { onde } });
      setSentTo(result.email_masked ?? null);
      setCode("");
      setStep("code");
      window.requestAnimationFrame(() => codeRef.current?.focus());
    } catch {
      setError("Não conseguimos enviar o código agora. Tente de novo em instantes.");
    } finally {
      setBusy(null);
    }
  }

  async function enter(event: FormEvent) {
    event.preventDefault();
    const target = who();
    if (!target) {
      setStep("who");
      return;
    }
    if (code.trim().length < 4) {
      setError("Digite o código de 6 números que chegou no seu e-mail.");
      codeRef.current?.focus();
      return;
    }
    setBusy("enter");
    setError(null);
    try {
      await verifyLibrary({ ...target, code: code.trim() });
      trackEvent("entrar_codigo_sucesso", { dados: { onde } });
      await onSignedIn();
    } catch {
      setError("Esse código não vale mais (errado, vencido ou já usado). Peça outro em Reenviar código.");
    } finally {
      setBusy(null);
    }
  }

  const whoLabel = idKind === "email" ? "Seu e-mail do cadastro" : "Seu CPF";

  return (
    <div className="code-sign-in">
      <ol className="csi-steps" aria-label="Passos para entrar">
        <li className={step === "who" ? "is-current" : "is-done"}>
          <span aria-hidden="true">1</span> Receber código
        </li>
        <li className={step === "code" ? "is-current" : ""}>
          <span aria-hidden="true">2</span> Digitar código
        </li>
      </ol>

      {step === "who" ? (
        <form onSubmit={(event) => void sendCode(event)} noValidate>
          <div className="csi-kind" role="group" aria-label="Entrar com">
            <button
              type="button"
              aria-pressed={idKind === "email"}
              onClick={() => {
                setIdKind("email");
                setError(null);
              }}
            >
              E-mail
            </button>
            <button
              type="button"
              aria-pressed={idKind === "cpf"}
              onClick={() => {
                setIdKind("cpf");
                setError(null);
              }}
            >
              CPF
            </button>
          </div>
          <label htmlFor={whoId}>{whoLabel}</label>
          {idKind === "email" ? (
            <input
              id={whoId}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              type="email"
              inputMode="email"
              autoComplete="email"
              name="customer-email"
            />
          ) : (
            <input
              id={whoId}
              value={formatCpf(cpf)}
              onChange={(event) => setCpf(onlyDigits(event.target.value))}
              inputMode="numeric"
              autoComplete="off"
              name="cpf"
              placeholder="000.000.000-00"
            />
          )}
          <button type="submit" className="primary csi-main" disabled={busy !== null}>
            {busy === "send" ? "Enviando…" : "Receber código no e-mail"}
          </button>
          <button
            type="button"
            className="text-button csi-skip"
            onClick={() => {
              if (!who()) return;
              setError(null);
              setSentTo(null);
              setStep("code");
              window.requestAnimationFrame(() => codeRef.current?.focus());
            }}
          >
            Já tenho um código
          </button>
        </form>
      ) : (
        <form onSubmit={(event) => void enter(event)} noValidate>
          <p className="csi-sent" role="status">
            {sentTo
              ? `Enviamos um código para ${sentTo}. Ele vale 15 minutos. Se não aparecer, olhe também o spam.`
              : "Digite o código que chegou no e-mail do seu cadastro. Se não aparecer, olhe também o spam."}
          </p>
          <label htmlFor={codeId}>Código do e-mail</label>
          <input
            id={codeId}
            ref={codeRef}
            className="csi-code"
            value={code}
            onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
            inputMode="numeric"
            autoComplete="one-time-code"
            name="one-time-code"
            placeholder="6 números"
          />
          <button type="submit" className="primary csi-main" disabled={busy !== null}>
            {busy === "enter" ? "Entrando…" : enterLabel}
          </button>
          <div className="csi-links">
            <button type="button" className="text-button" disabled={busy !== null} onClick={() => void sendCode()}>
              Reenviar código
            </button>
            <button
              type="button"
              className="text-button"
              onClick={() => {
                setStep("who");
                setError(null);
              }}
            >
              {idKind === "email" ? "Trocar e-mail" : "Trocar CPF"}
            </button>
          </div>
        </form>
      )}
      {error ? (
        <p className="csi-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
