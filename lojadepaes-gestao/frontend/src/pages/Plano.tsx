import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useGestao } from "../contexto";
import {
  ApiError,
  carregarAssinatura,
  carregarPadaria,
  carregarPlanos,
  iniciarAssinatura,
  salvarPadaria,
  textoDoErro,
  type Assinatura,
  type DadosPadaria,
  type PlanoCatalogo,
} from "../lib/api";
import { dataBr, dinheiro } from "../lib/format";
import { registrarEvento } from "../lib/rastreio";
import { Button } from "../shell/Button";
import { Card } from "../shell/Card";
import { Modal } from "../shell/Modal";
import { PageHeader } from "../shell/PageHeader";
import "./pages.css";

type InfoPlano = PlanoCatalogo;

/** Nome para mostrar. Os planos vêm do catálogo do Hub; "casa" é só do Gestão. */
export function nomeDoPlano(plano: string, planos: InfoPlano[] = []): string {
  if (plano === "casa") return "Plano da casa";
  return planos.find((p) => p.id === plano)?.nome ?? plano.charAt(0).toUpperCase() + plano.slice(1);
}

/** Itens do card: os do criador; se o criador não tiver itens, os limites. */
function itensDoPlano(p: InfoPlano): string[] {
  if (p.itens.length > 0) return p.itens;
  return [
    p.receitas === null ? "Receitas sem limite" : `Até ${p.receitas} receitas`,
    p.usuarios === null ? "Usuários sem limite" : p.usuarios === 1 ? "1 usuário" : `Até ${p.usuarios} usuários`,
  ];
}

const VAZIO: DadosPadaria = { nome: "", razao_social: "", documento: "", endereco: "", telefone: "", responsavel: "" };

type Campo = { chave: keyof DadosPadaria; rotulo: string; auto?: string; dica?: string; largo?: boolean };

const CAMPOS: Campo[] = [
  { chave: "nome", rotulo: "Nome do estabelecimento", auto: "organization" },
  { chave: "razao_social", rotulo: "Razão social ou nome completo" },
  { chave: "documento", rotulo: "CPF ou CNPJ", dica: "CPF se você trabalha como pessoa física; CNPJ se for empresa ou MEI." },
  { chave: "telefone", rotulo: "Telefone", auto: "tel" },
  { chave: "endereco", rotulo: "Endereço", auto: "street-address", largo: true },
  { chave: "responsavel", rotulo: "Responsável", auto: "name" },
];

/** O que a assinatura exige (o servidor confirma em `dados_completos`). */
const OBRIGATORIOS: (keyof DadosPadaria)[] = ["razao_social", "documento", "endereco", "telefone", "responsavel"];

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

function paraEnvio(dados: DadosPadaria): DadosPadaria {
  return Object.fromEntries(
    CAMPOS.map(({ chave }) => {
      const valor = dados[chave];
      const texto = typeof valor === "string" ? valor.trim() : "";
      return [chave, texto === "" && chave !== "nome" ? null : texto];
    }),
  ) as DadosPadaria;
}

/** Nunca um "não foi possível" mudo: sem mensagem do servidor, diz o que houve e o código. */
function erroAoGravar(falha: unknown): string {
  if (falha instanceof ApiError) {
    if (falha.message) return falha.message;
    if (falha.status >= 500) return `O servidor falhou ao gravar (erro ${falha.status}). Seus dados continuam na tela: tente de novo em instantes.`;
    if (falha.status === 403) return "Só o dono do estabelecimento pode gravar estes dados.";
    return `Não foi possível gravar (erro ${falha.status}). Confira os campos e tente de novo.`;
  }
  return "Sem conexão com o servidor. Seus dados continuam na tela: tente de novo em instantes.";
}

/**
 * O servidor pode mandar a validade como data ("2027-01-04") ou como data e hora em UTC
 * ("2027-01-04T15:20:00+00:00"). Sempre vira o dia em Brasília, no formato AAAA-MM-DD.
 */
export function diaDaValidade(valor: string | null | undefined): string | null {
  if (!valor) return null;
  if (/^\d{4}-\d{2}-\d{2}$/.test(valor)) return valor;
  const instante = new Date(valor);
  if (Number.isNaN(instante.getTime())) return null;
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo", year: "numeric", month: "2-digit", day: "2-digit" }).format(instante);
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

function CamposPadaria({
  dados,
  onMudar,
  prefixo,
}: {
  dados: DadosPadaria;
  onMudar: (chave: keyof DadosPadaria, valor: string) => void;
  prefixo: string;
}) {
  return (
    <div className="plano-campos">
      {CAMPOS.map((c) => (
        <div key={c.chave} className={["gestao-field", c.largo ? "is-largo" : ""].filter(Boolean).join(" ")}>
          <label htmlFor={`${prefixo}-${c.chave}`}>{c.rotulo}</label>
          <input
            id={`${prefixo}-${c.chave}`}
            name={c.chave}
            type={c.chave === "telefone" ? "tel" : "text"}
            autoComplete={c.auto}
            value={dados[c.chave] ?? ""}
            onChange={(event) => onMudar(c.chave, event.target.value)}
            aria-describedby={c.dica ? `${prefixo}-dica-${c.chave}` : undefined}
          />
          {c.dica ? (
            <small id={`${prefixo}-dica-${c.chave}`} className="plano-dica">
              {c.dica}
            </small>
          ) : null}
        </div>
      ))}
    </div>
  );
}

/**
 * GESTAO-035 — escolher o plano é aqui, não numa segunda vitrine.
 * O cartão do plano abre o passo de cobrança (dados da padaria, já preenchidos se houver)
 * e segue direto para o pagamento daquele plano no Hub, com nome, e-mail e documento preenchidos.
 */
function PassoCobranca({
  plano,
  dadosIniciais,
  renovacao,
  onFechar,
  onGravou,
}: {
  plano: InfoPlano;
  dadosIniciais: DadosPadaria;
  /** Renovar o mesmo plano pago por período: já sugere "pagar mais um mês". */
  renovacao?: boolean;
  onFechar: () => void;
  onGravou: (dados: DadosPadaria) => void;
}) {
  const faltando = OBRIGATORIOS.filter((k) => !(dadosIniciais[k] ?? "").trim());
  const [editando, setEditando] = useState(faltando.length > 0);
  const [dados, setDados] = useState<DadosPadaria>(dadosIniciais);
  const [indo, setIndo] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  // A recorrência é escolha de quem assina, nunca obrigação (decisão do Oscar).
  const aceitaMes = plano.permite_mensal_avulso;
  const aceitaRecorrente = plano.permite_recorrencia;
  const unica = aceitaMes && !aceitaRecorrente ? "mes" : aceitaRecorrente && !aceitaMes ? "recorrente" : null;
  const [forma, setForma] = useState<"recorrente" | "mes" | null>(unica ?? (renovacao && aceitaMes ? "mes" : null));
  const prontos = OBRIGATORIOS.every((k) => (dados[k] ?? "").trim()) && forma !== null;

  async function continuar(event?: FormEvent) {
    event?.preventDefault();
    if (indo || !prontos || !plano.sku) return;
    setIndo(true);
    setErro(null);
    try {
      if (editando) {
        const volta = soFormulario(await salvarPadaria(paraEnvio(dados)));
        setDados(volta);
        onGravou(volta);
      }
      const { url } = await iniciarAssinatura(plano.sku, forma === "recorrente");
      registrarEvento("checkout_iniciar", { sku: plano.sku, recorrente: forma === "recorrente" });
      window.location.assign(url);
    } catch (falha) {
      setErro(editando ? erroAoGravar(falha) : textoDoErro(falha, "Não foi possível abrir o pagamento agora. Tente de novo em instantes."));
      setIndo(false);
    }
  }

  return (
    <Modal
      titulo={renovacao ? `Renovar o plano ${plano.nome}` : `Assinar o plano ${plano.nome}`}
      subtitulo={`${dinheiro(plano.preco)} por mês`}
      onFechar={onFechar}
      rodape={
        <>
          <Button onClick={onFechar} disabled={indo}>
            Voltar
          </Button>
          <Button variant="primary" onClick={() => void continuar()} disabled={!prontos || indo}>
            {indo ? "Abrindo o pagamento…" : "Continuar para o pagamento"}
          </Button>
        </>
      }
    >
      <form onSubmit={continuar} noValidate className="plano-passo">
        <ol className="plano-etapas" aria-label="Etapas da assinatura">
          <li className="is-feito">Plano</li>
          <li className="is-atual" aria-current="step">
            Dados de cobrança
          </li>
          <li>Pagamento</li>
        </ol>
        {editando ? (
          <>
            <p className="plano-nota">
              {faltando.length > 0
                ? "Complete os dados do estabelecimento. Eles vão preenchidos para o pagamento: lá você digita só o cartão."
                : "Altere o que precisar. Os dados vão preenchidos para o pagamento."}
            </p>
            <CamposPadaria dados={dados} prefixo="cobranca" onMudar={(k, v) => setDados((d) => ({ ...d, [k]: v }))} />
          </>
        ) : (
          <>
            <dl className="plano-resumo">
              <div>
                <dt>Estabelecimento</dt>
                <dd>{dados.razao_social || dados.nome}</dd>
              </div>
              <div>
                <dt>CPF ou CNPJ</dt>
                <dd>{dados.documento}</dd>
              </div>
              <div>
                <dt>Responsável</dt>
                <dd>{dados.responsavel}</dd>
              </div>
              <div>
                <dt>Telefone</dt>
                <dd>{dados.telefone}</dd>
              </div>
            </dl>
            <button type="button" className="gestao-link" onClick={() => setEditando(true)}>
              Alterar dados
            </button>
            <p className="plano-nota">Esses dados vão preenchidos para o pagamento: lá você digita só o cartão.</p>
          </>
        )}
        <fieldset className="plano-forma">
          <legend>Como você quer pagar?</legend>
          {aceitaMes ? (
            <label htmlFor="forma-mes" className={["plano-forma-opcao", forma === "mes" ? "is-marcada" : ""].filter(Boolean).join(" ")}>
              <input id="forma-mes" type="radio" name="forma" value="mes" checked={forma === "mes"} onChange={() => setForma("mes")} />
              <strong>Pagar um mês</strong>
              <small>Pix ou cartão. Vale por 30 dias; você renova quando quiser, sem compromisso.</small>
            </label>
          ) : null}
          {aceitaRecorrente ? (
            <label htmlFor="forma-recorrente" className={["plano-forma-opcao", forma === "recorrente" ? "is-marcada" : ""].filter(Boolean).join(" ")}>
              <input id="forma-recorrente" type="radio" name="forma" value="recorrente" checked={forma === "recorrente"} onChange={() => setForma("recorrente")} />
              <strong>Renovar automaticamente todo mês</strong>
              <small>Cartão de crédito. Cobra todo mês até você cancelar, sem precisar lembrar.</small>
            </label>
          ) : null}
        </fieldset>
        {erro ? (
          <p role="alert" className="gestao-login-erro">
            {erro}
          </p>
        ) : null}
        {/* Enter no formulário segue para o pagamento */}
        <button type="submit" hidden aria-hidden="true" tabIndex={-1} />
      </form>
    </Modal>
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
  const [escolhido, setEscolhido] = useState<{ plano: InfoPlano; renovacao: boolean } | null>(null);
  const [verDados, setVerDados] = useState(false);
  const [confirmacao, setConfirmacao] = useState<"esperando" | "ativo" | "demorou" | null>(pago ? "esperando" : null);
  const [planos, setPlanos] = useState<InfoPlano[]>([]);
  const [erroPlanos, setErroPlanos] = useState<string | null>(null);

  const recarregar = useCallback(async () => {
    const a = await carregarAssinatura();
    setAssinatura(a);
    return a;
  }, []);

  useEffect(() => {
    let vivo = true;
    carregarPlanos()
      .then((lista) => vivo && setPlanos(lista))
      .catch((falha) => vivo && setErroPlanos(textoDoErro(falha, "Não foi possível carregar os planos agora. Tente de novo em instantes.")));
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
      const limpo = soFormulario(await salvarPadaria(paraEnvio(dados)));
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

  if (!assinatura) {
    return (
      <main className="plano">
        <PageHeader title="Plano" description="O que o seu estabelecimento usa e como assinar." />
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

  const atual = planos.find((p) => p.id === assinatura.plano);
  const ordemAtual = atual ? planos.indexOf(atual) : -1;
  const nomeAtual = nomeDoPlano(assinatura.plano, planos);
  const pagoPorPeriodo = Boolean(atual?.vendavel) && assinatura.recorrente === false;
  const validoAte = diaDaValidade(assinatura.valido_ate);
  const diasRestantes = validoAte
    ? Math.ceil((new Date(`${validoAte}T23:59:59-03:00`).getTime() - Date.now()) / 86_400_000)
    : null;
  const venceLogo = pagoPorPeriodo && diasRestantes !== null && diasRestantes <= 7;

  return (
    <main className="plano">
      <PageHeader title="Plano" description="O que o seu estabelecimento usa e como assinar." />

      {confirmacao === "esperando" ? (
        <p role="status" className="plano-faixa">
          Pagamento enviado. O plano muda assim que o Mercado Pago confirmar; em geral, em poucos minutos. Pode continuar usando o Recipo.
        </p>
      ) : null}
      {confirmacao === "ativo" ? (
        <p role="status" className="plano-faixa is-ok">
          Pronto: o plano {nomeAtual} está ativo.{" "}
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
      {venceLogo && atual ? (
        <p role="status" className="plano-faixa is-aviso">
          {diasRestantes !== null && diasRestantes < 0
            ? `O plano ${atual.nome} venceu. Renove para continuar criando acima do Gratuito.`
            : `O plano ${atual.nome} vale até ${validoAte ? dataBr(validoAte) : "o fim do período pago"}.`}{" "}
          <button type="button" className="gestao-link" onClick={() => setEscolhido({ plano: atual, renovacao: true })}>
            Renovar
          </button>
        </p>
      ) : null}

      <Card className="plano-cartao plano-atual">
        <div className="plano-atual-cabeca">
          <div>
            <p className="plano-rotulo">Seu plano</p>
            <p className="plano-nome">{nomeAtual}</p>
            {assinatura.isenta ? (
              <p className="plano-sub">Sem limite e sem cobrança.</p>
            ) : atual && atual.preco > 0 ? (
              <p className="plano-sub">
                {dinheiro(atual.preco)} por mês
                {validoAte ? ` · pago até ${dataBr(validoAte)}` : ""}
                {assinatura.recorrente === true ? " · renova sozinho" : assinatura.recorrente === false ? " · renovação manual" : ""}
              </p>
            ) : (
              <p className="plano-sub">Sem prazo e sem cobrança.</p>
            )}
          </div>
          <div className="plano-medidores">
            <Medidor rotulo="Receitas" usado={assinatura.uso.receitas} limite={assinatura.limites.receitas} />
            <Medidor rotulo="Usuários" usado={assinatura.uso.usuarios} limite={assinatura.limites.usuarios} avisar={false} />
          </div>
        </div>
        <p className="plano-nota">Preparos da casa (molhos, caldos, massas e outras bases) não contam como receita.</p>
      </Card>

      {!assinatura.isenta ? (
        <section className="plano-escolha" aria-labelledby="plano-escolha-titulo">
          <div className="plano-escolha-cabeca">
            <h2 id="plano-escolha-titulo" className="plano-titulo">
              {assinatura.plano === "gratuito" ? "Escolha um plano" : "Mudar de plano"}
            </h2>
            <p className="plano-nota">Pague um mês por vez (Pix ou cartão) ou deixe renovar sozinho no cartão. Você escolhe.</p>
          </div>
          {erroPlanos ? (
            <p role="alert" className="gestao-login-erro">
              {erroPlanos}
            </p>
          ) : planos.length === 0 ? (
            <p role="status" className="plano-nota">
              Carregando os planos…
            </p>
          ) : null}
          <ul className="plano-grade" aria-label="Planos do Recipo">
            {planos.map((p, indice) => {
              const eAtual = p.id === assinatura.plano;
              const acima = indice > ordemAtual;
              return (
                <li
                  key={p.id}
                  className={["plano-opcao", eAtual ? "is-atual" : "", p.destaque && !eAtual ? "is-destaque" : ""].filter(Boolean).join(" ")}
                  aria-current={eAtual ? "true" : undefined}
                >
                  <div className="plano-opcao-topo">
                    <strong>{p.nome}</strong>
                    {eAtual ? <span className="plano-selo">Atual</span> : p.destaque ? <span className="plano-selo is-claro">{p.destaque}</span> : null}
                  </div>
                  <p className="plano-opcao-preco">
                    {p.preco === 0 ? "Grátis" : dinheiro(p.preco)}
                    {p.preco > 0 ? <span>/mês</span> : null}
                  </p>
                  <ul className="plano-opcao-itens">
                    {itensDoPlano(p).map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                  <div className="plano-opcao-acao">
                    {eAtual && pagoPorPeriodo ? (
                      <Button className="plano-opcao-botao" onClick={() => setEscolhido({ plano: p, renovacao: true })}>
                        Renovar mais um mês
                      </Button>
                    ) : eAtual ? (
                      <span className="plano-opcao-estado">Seu plano hoje</span>
                    ) : p.vendavel ? (
                      <Button variant={acima ? "primary" : "secondary"} className="plano-opcao-botao" onClick={() => setEscolhido({ plano: p, renovacao: false })}>
                        {acima ? `Assinar ${p.nome}` : `Mudar para ${p.nome}`}
                      </Button>
                    ) : (
                      <span className="plano-opcao-estado">
                        {assinatura.recorrente ? "Para voltar, cancele a renovação no Mercado Pago" : "Volta sozinho quando o período pago acabar"}
                      </span>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      <Card className="plano-cartao">
        <div className="plano-dados-cabeca">
          <div>
            <h2 className="plano-titulo">Dados do estabelecimento</h2>
            <p className="plano-nota">
              {assinatura.dados_completos
                ? `${salvo.razao_social || salvo.nome} · ${salvo.documento}`
                : "Pedidos só para assinar. Vão preenchidos para o pagamento."}
            </p>
          </div>
          <Button onClick={() => setVerDados((v) => !v)} aria-expanded={verDados} aria-controls="plano-dados-form">
            {verDados ? "Fechar" : assinatura.dados_completos ? "Alterar" : "Preencher"}
          </Button>
        </div>
        {verDados ? (
          <form id="plano-dados-form" onSubmit={gravar} noValidate className="plano-dados">
            <CamposPadaria
              dados={dados}
              prefixo="padaria"
              onMudar={(k, v) => {
                setOkDados(false);
                setDados((d) => ({ ...d, [k]: v }));
              }}
            />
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
        ) : null}
      </Card>

      {escolhido ? (
        <PassoCobranca
          plano={escolhido.plano}
          renovacao={escolhido.renovacao}
          dadosIniciais={salvo}
          onFechar={() => setEscolhido(null)}
          onGravou={(novo) => {
            setDados(novo);
            setSalvo(novo);
            void recarregar();
          }}
        />
      ) : null}
    </main>
  );
}
