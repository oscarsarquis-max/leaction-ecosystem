import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, entrarComCodigo, pedirCodigo, type SessaoInfo } from "../lib/api";
import { registrarEvento } from "../lib/rastreio";
import { Button } from "../shell/Button";
import { Card } from "../shell/Card";
import { Marca } from "../shell/Marca";
import "../shell/tokens.css";
import "./pages.css";

type Props = {
  onEntrou: (sessao: SessaoInfo) => void;
};

/** Espera entre um envio de código e o próximo (o servidor também limita). */
const ESPERA_REENVIO_S = 60;

/** Validade do código no servidor (GESTAO-031: 30 minutos). Só para o texto da tela. */
const VALIDADE_CODIGO_MIN = 30;

/** Respostas do servidor que pedem um código novo (não adianta tentar o mesmo de novo). */
const PEDE_CODIGO_NOVO = new Set(["codigo_vencido", "tentativas_esgotadas"]);

/** E-mail ou usuário de login (o admin da plataforma entra com um nome, não com um e-mail). */
const LOGIN_VALIDO = /^(?:[^\s@]+@[^\s@]+\.[^\s@]+|[a-z0-9._-]{3,})$/;

function erroDoEnvio(erro: unknown): string {
  if (erro instanceof ApiError) {
    if (erro.status === 429) return "Muitos pedidos de código. Aguarde alguns minutos e tente de novo.";
    if (erro.status === 422) return "Confira o e-mail digitado.";
    if (erro.message) return erro.message;
  }
  return "Não foi possível enviar o código agora. Tente de novo em instantes.";
}

function erroDoCodigo(erro: unknown): string {
  if (erro instanceof ApiError) {
    if (erro.status === 429) return "Muitas tentativas. Peça um código novo daqui a alguns minutos.";
    if (erro.codigo === "codigo_vencido") return "Este código venceu. Peça um código novo: ele chega em instantes.";
    if (erro.codigo === "tentativas_esgotadas") return "Foram muitas tentativas com este código. Peça um código novo.";
    if (erro.status === 401 || erro.status === 400) return erro.message || "Código inválido. Confira os dígitos ou peça outro.";
    if (erro.message) return erro.message;
  }
  return "Não foi possível entrar agora. Tente de novo em instantes.";
}

/**
 * GESTAO-030 — um jeito só de entrar: e-mail → código no e-mail → dentro.
 * Quem ainda não tem conta entra do mesmo jeito; a conta grátis nasce no primeiro acesso.
 */
export function Login({ onEntrou }: Props) {
  const [passo, setPasso] = useState<"email" | "codigo">("email");
  const [email, setEmail] = useState("");
  const [codigo, setCodigo] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [espera, setEspera] = useState(0);
  const [precisaNovo, setPrecisaNovo] = useState(false);
  const codigoRef = useRef<HTMLInputElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    registrarEvento("pageview");
  }, []);

  useEffect(() => {
    if (espera <= 0) return;
    const t = window.setTimeout(() => setEspera((s) => s - 1), 1000);
    return () => window.clearTimeout(t);
  }, [espera]);

  useEffect(() => {
    if (passo === "codigo") codigoRef.current?.focus();
    else emailRef.current?.focus();
  }, [passo]);

  const emailLimpo = email.trim().toLowerCase();
  const emailOk = LOGIN_VALIDO.test(emailLimpo);

  async function enviarCodigo(event?: FormEvent) {
    event?.preventDefault();
    if (enviando || !emailOk) return;
    setEnviando(true);
    setErro(null);
    try {
      await pedirCodigo(emailLimpo);
      setCodigo("");
      setPrecisaNovo(false);
      setPasso("codigo");
      setEspera(ESPERA_REENVIO_S);
    } catch (falha) {
      setErro(erroDoEnvio(falha));
    } finally {
      setEnviando(false);
    }
  }

  async function entrar(event: FormEvent) {
    event.preventDefault();
    const limpo = codigo.trim().toUpperCase();
    if (enviando || !limpo) return;
    setEnviando(true);
    setErro(null);
    try {
      onEntrou(await entrarComCodigo(emailLimpo, limpo));
    } catch (falha) {
      setErro(erroDoCodigo(falha));
      if (falha instanceof ApiError && PEDE_CODIGO_NOVO.has(falha.codigo)) {
        // Código morto: o reenvio fica liberado na hora, sem a espera de 60 s.
        setPrecisaNovo(true);
        setEspera(0);
      } else {
        codigoRef.current?.select();
      }
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="gestao-frame gestao-login-frame">
      <main className="gestao-login">
        <p className="gestao-login-brand">
          <Marca altura={72} />
        </p>
        <Card className="gestao-login-card">
          {passo === "email" ? (
            <form onSubmit={enviarCodigo} noValidate>
              <h1>Entrar</h1>
              <p className="gestao-login-help">Digite seu e-mail ou o seu usuário. Enviamos um código de acesso para o seu e-mail, sem senha.</p>
              <label className="gestao-field">
                <span>E-mail ou usuário</span>
                <input
                  ref={emailRef}
                  name="email"
                  type="text"
                  inputMode="email"
                  autoComplete="email"
                  autoCapitalize="none"
                  autoCorrect="off"
                  spellCheck={false}
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  aria-invalid={erro ? true : undefined}
                  aria-describedby={erro ? "login-erro" : undefined}
                  required
                />
              </label>
              {erro ? (
                <p id="login-erro" role="alert" className="gestao-login-erro">
                  {erro}
                </p>
              ) : null}
              <Button type="submit" variant="primary" className="gestao-login-submit" disabled={enviando || !emailOk}>
                {enviando ? "Enviando…" : "Enviar código"}
              </Button>
              <p className="gestao-login-novo">
                <strong>Primeira vez?</strong> Use o mesmo caminho: a conta grátis nasce no primeiro acesso, com até 5 receitas.
              </p>
            </form>
          ) : (
            <form onSubmit={entrar} noValidate>
              <h1>Digite o código</h1>
              <p className="gestao-login-help" aria-live="polite">
                {emailLimpo.includes("@") ? (
                  <>
                    Enviamos um código para <strong className="gestao-login-email">{emailLimpo}</strong>.
                  </>
                ) : (
                  <>
                    Enviamos um código para o e-mail do usuário <strong className="gestao-login-email">{emailLimpo}</strong>.
                  </>
                )} Ele vale por {VALIDADE_CODIGO_MIN} minutos e serve
                uma vez. Se não aparecer, olhe também o spam.
              </p>
              <p className="gestao-login-novo">
                Depois de entrar, este aparelho fica conectado por <strong>30 dias</strong>. Em computador de uso comum, clique em Sair ao
                terminar.
              </p>
              <label className="gestao-field">
                <span>Código de acesso</span>
                <input
                  ref={codigoRef}
                  name="codigo"
                  type="text"
                  className="gestao-login-codigo"
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  maxLength={12}
                  autoCapitalize="characters"
                  autoCorrect="off"
                  spellCheck={false}
                  value={codigo}
                  onChange={(event) => setCodigo(event.target.value.toUpperCase())}
                  aria-invalid={erro ? true : undefined}
                  aria-describedby={erro ? "login-erro" : undefined}
                  required
                />
              </label>
              {erro ? (
                <p id="login-erro" role="alert" className="gestao-login-erro">
                  {erro}
                </p>
              ) : null}
              {precisaNovo ? (
                <Button type="button" variant="primary" className="gestao-login-submit" disabled={enviando} onClick={() => void enviarCodigo()}>
                  {enviando ? "Enviando…" : "Enviar código novo"}
                </Button>
              ) : (
                <Button type="submit" variant="primary" className="gestao-login-submit" disabled={enviando || !codigo.trim()}>
                  {enviando ? "Entrando…" : "Entrar"}
                </Button>
              )}
              <div className="gestao-login-acoes">
                <button
                  type="button"
                  className="gestao-link"
                  onClick={() => {
                    setPasso("email");
                    setErro(null);
                  }}
                >
                  Trocar e-mail
                </button>
                {precisaNovo ? null : (
                  <button type="button" className="gestao-link" disabled={espera > 0 || enviando} onClick={() => void enviarCodigo()}>
                    {espera > 0 ? `Reenviar código (${espera} s)` : "Reenviar código"}
                  </button>
                )}
              </div>
            </form>
          )}
        </Card>
      </main>
    </div>
  );
}
