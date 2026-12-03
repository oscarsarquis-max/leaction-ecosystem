import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useGestao } from "../contexto";
import {
  ApiError,
  carregarAssinatura,
  carregarPadaria,
  salvarPadaria,
  textoDoErro,
  urlDosPlanos,
  type Assinatura,
  type DadosPadaria,
} from "../lib/api";
import { dataBr, dinheiro } from "../lib/format";
import { registrarEvento } from "../lib/rastreio";
import { Button } from "../shell/Button";
import { Card } from "../shell/Card";
import { PageHeader } from "../shell/PageHeader";
import "./pages.css";

type InfoPlano = {
  id: string;
  nome: string;
  preco: number;
  receitas: number | null;
  usuarios: number | null;
  nota?: string;
};

/** O que a vitrine do Hub vende (HUB-RECIPES-01). O Gratuito só existe aqui. */
export const PLANOS: InfoPlano[] = [
  { id: "gratuito", nome: "Gratuito", preco: 0, receitas: 5, usuarios: 1 },
  { id: "individual", nome: "Individual", preco: 29.9, receitas: 20, usuarios: 1 },
  { id: "site", nome: "Site", preco: 139.9, receitas: 100, usuarios: 5 },
  { id: "rede", nome: "Rede", preco: 329, receitas: null, usuarios: null, nota: "Várias unidades em breve" },
];

export function nomeDoPlano(plano: string): string {
  if (plano === "casa") return "Plano da casa";
  return PLANOS.find((p) => p.id === plano)?.nome ?? plano;
}

const VAZIO: DadosPadaria = { nome: "", razao_social: "", documento: "", endereco: "", telefone: "", responsavel: "" };

const CAMPOS: { chave: keyof DadosPadaria; rotulo: string; auto?: string; dica?: string; largo?: boolean }[] = [
  { chave: "nome", rotulo: "Nome da padaria", auto: "organization" },
  { chave: "razao_social", rotulo: "Razão social ou nome completo" },
  { chave: "documento", rotulo: "CPF ou CNPJ", dica: "CPF se você trabalha como pessoa física; CNPJ se for empresa ou MEI." },
  { chave: "telefone", rotulo: "Telefone", auto: "tel" },
  { chave: "endereco", rotulo: "Endereço", auto: "street-address", largo: true },
  { chave: "responsavel", rotulo: "Responsável", auto: "name" },
];

/**
 * O GET devolve também `dados_completos` (booleano) e outros campos.
 * Só os do formulário entram no estado e no PUT: chamar `.trim()` no booleano
 * quebrava o "Gravar dados" antes do pedido sair (GESTAO-033).
 */
function soFormulario(origem: object): DadosPadaria {
  const registro = origem as Record<string, unknown>;
  return Object.fromEntries(
    CAMPOS.map(({ chave }) => [chave, typeof registro[chave] === "string" ? registro[chave] : ""]),
  ) as DadosPadaria;
}

/** Nunca um "não foi possível" mudo: sem mensagem do servidor, diz o que houve e o código. */
function erroAoGravar(falha: unknown): string {
  if (falha instanceof ApiError) {
    if (falha.message) return falha.message;
    if (falha.status >= 500) return `O servidor falhou ao gravar (erro ${falha.status}). Seus dados continuam na tela: tente de novo em instantes.`;
    if (falha.status === 403) return "Só o dono da padaria pode gravar estes dados.";
    return `Não foi possível gravar (erro ${falha.status}). Confira os campos e tente de novo.`;
  }
  return "Sem conexão com o servidor. Seus dados continuam na tela: tente de novo em instantes.";
}

const ESPERA_CONFIRMACAO_MS = 5000;
const TENTATIVAS_CONFIRMACAO = 24; // ~2 minutos

function Medidor({ rotulo, usado, limite, avisar = true }: { rotulo: string; usado: number; limite: number | null; avisar?: boolean }) {
  const pct = limite ? Math.min(100, Math.round((usado / limite) * 100)) : 0;
  // 1 de 1 usuário é o normal do plano, não um alerta: só as receitas avisam.
  const cheio = avisar && limite !== null && usado >= limite;
  return (
    <div className="plano-medidor">
      <div className="plano-medidor-linha">
        <span>{rotulo}</span>
        <strong>{limite === null ? `${usado} · sem limite` : `${usado} de ${limite}`}</strong>
      </div>
      {limite !== null ? (
        <div
          className={["plano-medidor-barra", cheio ? "is-cheio" : ""].filter(Boolean).join(" ")}
          role="meter"
          aria-label={rotulo}
          aria-valuemin={0}
          aria-valuemax={limite}
          aria-valuenow={Math.min(usado, limite)}
        >
          <span style={{ width: `${pct}%` }} />
        </div>
      ) : null}
      {cheio ? <p className="plano-medidor-aviso">Limite atingido. Para criar mais, mude de plano.</p> : null}
    </div>
  );
}

export function Plano() {
  const { search, navegar } = useGestao();
  const pago = new URLSearchParams(search).get("pago") === "1";
  const [assinatura, setAssinatura] = useState<Assinatura | null>(null);
  const [dados, setDados] = useState<DadosPadaria>(VAZIO);
  const [salvo, setSalvo] = useState<DadosPadaria>(VAZIO);
  const [erro, setErro] = useState<string | null>(null);
  const [erroDados, setErroDados] = useState<string | null>(null);
  const [okDados, setOkDados] = useState(false);
  const [salvando, setSalvando] = useState(false);
  const [indo, setIndo] = useState(false);
  const [confirmacao, setConfirmacao] = useState<"esperando" | "ativo" | "demorou" | null>(pago ? "esperando" : null);

  const recarregar = useCallback(async () => {
    const a = await carregarAssinatura();
    setAssinatura(a);
    return a;
  }, []);

  useEffect(() => {
    let vivo = true;
    Promise.all([carregarAssinatura(), carregarPadaria()])
      .then(([a, p]) => {
        if (!vivo) return;
        setAssinatura(a);
        const limpo = soFormulario(p);
        setDados(limpo);
        setSalvo(limpo);
      })
      .catch((falha) => vivo && setErro(textoDoErro(falha, "Não foi possível carregar o plano agora.")));
    return () => {
      vivo = false;
    };
  }, []);

  // Volta do pagamento: o Hub avisa o Gestão em segundos ou minutos. Confere de tempos em tempos.
  useEffect(() => {
    if (confirmacao !== "esperando") return;
    let tentativas = 0;
    let vivo = true;
    const id = window.setInterval(() => {
      tentativas += 1;
      recarregar()
        .then((a) => {
          if (!vivo) return;
          if (a.plano !== "gratuito") {
            setConfirmacao("ativo");
            window.clearInterval(id);
          } else if (tentativas >= TENTATIVAS_CONFIRMACAO) {
            setConfirmacao("demorou");
            window.clearInterval(id);
          }
        })
        .catch(() => undefined);
    }, ESPERA_CONFIRMACAO_MS);
    return () => {
      vivo = false;
      window.clearInterval(id);
    };
  }, [confirmacao, recarregar]);

  const mudou = (Object.keys(VAZIO) as (keyof DadosPadaria)[]).some((k) => (dados[k] ?? "") !== (salvo[k] ?? ""));

  async function gravar(event: FormEvent) {
    event.preventDefault();
    if (salvando || !mudou) return;
    setSalvando(true);
    setErroDados(null);
    setOkDados(false);
    try {
      const corpo = Object.fromEntries(
        CAMPOS.map(({ chave }) => {
          const valor = dados[chave];
          const texto = typeof valor === "string" ? valor.trim() : "";
          return [chave, texto === "" && chave !== "nome" ? null : texto];
        }),
      ) as DadosPadaria;
      const volta = await salvarPadaria(corpo);
      const limpo = soFormulario(volta);
      setDados(limpo);
      setSalvo(limpo);
      setOkDados(true);
      await recarregar();
    } catch (falha) {
      setErroDados(erroAoGravar(falha));
    } finally {
      setSalvando(false);
    }
  }

  async function assinar() {
    if (indo) return;
    setIndo(true);
    setErro(null);
    try {
      const { url } = await urlDosPlanos();
      registrarEvento("checkout_iniciar", { plano_atual: assinatura?.plano ?? null });
      window.location.assign(url);
    } catch (falha) {
      setErro(textoDoErro(falha, "Não foi possível abrir os planos agora."));
      setIndo(false);
    }
  }

  if (!assinatura) {
    return (
      <main className="plano">
        <PageHeader title="Plano" description="O que a sua padaria usa e como assinar." />
        {erro ? (
          <p role="alert" className="gestao-login-erro">
            {erro}
          </p>
        ) : (
          <p role="status">Carregando…</p>
        )}
      </main>
    );
  }

  const gratuito = assinatura.plano === "gratuito";
  const atual = PLANOS.find((p) => p.id === assinatura.plano);

  return (
    <main className="plano">
      <PageHeader title="Plano" description="O que a sua padaria usa e como assinar." />

      {confirmacao === "esperando" ? (
        <p role="status" className="plano-faixa">
          Pagamento enviado. O plano muda assim que o Mercado Pago confirmar; em geral, em poucos minutos. Pode continuar usando o Recipes.
        </p>
      ) : null}
      {confirmacao === "ativo" ? (
        <p role="status" className="plano-faixa is-ok">
          Pronto: o plano {nomeDoPlano(assinatura.plano)} está ativo.{" "}
          <button type="button" className="gestao-link" onClick={() => navegar("/gestao/plano", true)}>
            Fechar
          </button>
        </p>
      ) : null}
      {confirmacao === "demorou" ? (
        <p role="status" className="plano-faixa is-aviso">
          A confirmação do pagamento ainda não chegou. Ela pode levar mais alguns minutos: recarregue esta página daqui a pouco.
        </p>
      ) : null}
      {erro ? (
        <p role="alert" className="gestao-login-erro">
          {erro}
        </p>
      ) : null}

      <div className="plano-topo">
        <Card className="plano-cartao">
          <p className="plano-rotulo">Seu plano</p>
          <p className="plano-nome">{nomeDoPlano(assinatura.plano)}</p>
          {assinatura.isenta ? (
            <p className="plano-sub">Sem limite e sem cobrança.</p>
          ) : atual && atual.preco > 0 ? (
            <p className="plano-sub">
              {dinheiro(atual.preco)} por mês
              {assinatura.valido_ate ? ` · pago até ${dataBr(assinatura.valido_ate)}` : ""}
            </p>
          ) : (
            <p className="plano-sub">Sem prazo e sem cobrança.</p>
          )}
          <div className="plano-medidores">
            <Medidor rotulo="Receitas" usado={assinatura.uso.receitas} limite={assinatura.limites.receitas} />
            <Medidor rotulo="Usuários" usado={assinatura.uso.usuarios} limite={assinatura.limites.usuarios} avisar={false} />
          </div>
          <p className="plano-nota">Preparos da casa (levain, PFF, massa-base) não contam como receita.</p>
        </Card>

        {!assinatura.isenta ? (
          <Card className="plano-cartao plano-assinar">
            <p className="plano-rotulo">{gratuito ? "Assinar" : "Mudar de plano"}</p>
            <p className="plano-chamada">
              {gratuito
                ? "Mais receitas e mais pessoas da equipe, com pagamento mensal pelo Mercado Pago (Pix ou cartão)."
                : "Troque de plano quando quiser. O pagamento é mensal, pelo Mercado Pago."}
            </p>
            <Button variant="primary" className="plano-botao" disabled={!assinatura.dados_completos || indo} onClick={() => void assinar()}>
              {indo ? "Abrindo…" : gratuito ? "Escolher plano e assinar" : "Ver planos"}
            </Button>
            {!assinatura.dados_completos ? (
              <p className="plano-nota" id="plano-falta-dados">
                Para assinar, complete os dados da padaria abaixo.
              </p>
            ) : (
              <p className="plano-nota">Você escolhe o plano na página segura do ActionHub e volta para cá.</p>
            )}
          </Card>
        ) : null}
      </div>

      <Card className="plano-cartao">
        <h2 className="plano-titulo">Planos</h2>
        <ul className="plano-grade" aria-label="Planos do Recipes">
          {PLANOS.map((p) => {
            const eAtual = p.id === assinatura.plano;
            return (
              <li key={p.id} className={["plano-opcao", eAtual ? "is-atual" : ""].filter(Boolean).join(" ")} aria-current={eAtual ? "true" : undefined}>
                <div className="plano-opcao-topo">
                  <strong>{p.nome}</strong>
                  {eAtual ? <span className="plano-selo">Atual</span> : null}
                </div>
                <p className="plano-opcao-preco">
                  {p.preco === 0 ? "Grátis" : dinheiro(p.preco)}
                  {p.preco > 0 ? <span>/mês</span> : null}
                </p>
                <ul className="plano-opcao-itens">
                  <li>{p.receitas === null ? "Receitas sem limite" : `Até ${p.receitas} receitas`}</li>
                  <li>{p.usuarios === null ? "Usuários sem limite" : p.usuarios === 1 ? "1 usuário" : `Até ${p.usuarios} usuários`}</li>
                  {p.nota ? <li>{p.nota}</li> : null}
                </ul>
              </li>
            );
          })}
        </ul>
      </Card>

      <Card className="plano-cartao">
        <form onSubmit={gravar} noValidate className="plano-dados">
          <h2 className="plano-titulo">Dados da padaria</h2>
          <p className="plano-nota">Pedidos só para assinar. O CPF e o cartão de quem paga ficam com o Mercado Pago, não aqui.</p>
          <div className="plano-campos">
            {CAMPOS.map((c) => (
              <div key={c.chave} className={["gestao-field", c.largo ? "is-largo" : ""].filter(Boolean).join(" ")}>
                <label htmlFor={`padaria-${c.chave}`}>{c.rotulo}</label>
                <input
                  id={`padaria-${c.chave}`}
                  name={c.chave}
                  type={c.chave === "telefone" ? "tel" : "text"}
                  autoComplete={c.auto}
                  value={dados[c.chave] ?? ""}
                  onChange={(event) => {
                    setOkDados(false);
                    setDados((d) => ({ ...d, [c.chave]: event.target.value }));
                  }}
                  aria-describedby={c.dica ? `dica-${c.chave}` : undefined}
                />
                {c.dica ? (
                  <small id={`dica-${c.chave}`} className="plano-dica">
                    {c.dica}
                  </small>
                ) : null}
              </div>
            ))}
          </div>
          {erroDados ? (
            <p role="alert" className="gestao-login-erro">
              {erroDados}
            </p>
          ) : null}
          <div className="plano-dados-acoes">
            <Button type="submit" variant="primary" disabled={!mudou || salvando}>
              {salvando ? "Gravando…" : "Gravar dados"}
            </Button>
            {okDados ? (
              <span role="status" className="plano-gravado">
                Dados gravados.
              </span>
            ) : null}
          </div>
        </form>
      </Card>
    </main>
  );
}
