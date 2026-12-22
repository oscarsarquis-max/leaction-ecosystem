/**
 * FICHA-05 — Clientes e Fornecedores (telas aprovadas em 15/12/2026).
 * Só cadastro: o cliente escolhe o preço (Balcão ou Revenda); o fornecedor aparece, opcional, na entrada de estoque.
 */
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useGestao } from "../contexto";
import {
  criarCliente,
  criarFornecedor,
  detalheCliente,
  detalheFornecedor,
  editarCliente,
  editarFornecedor,
  listarClientes,
  listarFornecedores,
  textoDoErro,
  type Cliente,
  type ClienteDetalhe,
  type ClienteEnvio,
  type Fornecedor,
  type FornecedorDetalhe,
  type FornecedorEnvio,
} from "../lib/api";
import { dataBr } from "../lib/format";
import { reais } from "../lib/decimal";
import { saldoTexto } from "./Itens";
import { Button } from "../shell/Button";
import { PageHeader } from "../shell/PageHeader";
import { SidePanel } from "../shell/SidePanel";
import "./fluxo.css";
import "./ficha.css";
import "./cadastros.css";

/** Só dígitos; 11 = CPF, 14 = CNPJ; mostra com pontuação. Outro tamanho volta como veio. */
export function documentoTexto(doc: string | null): string {
  if (!doc) return "—";
  const d = doc.replace(/\D/g, "");
  if (d.length === 11) return `${d.slice(0, 3)}.${d.slice(3, 6)}.${d.slice(6, 9)}-${d.slice(9)}`;
  if (d.length === 14) return `${d.slice(0, 2)}.${d.slice(2, 5)}.${d.slice(5, 8)}/${d.slice(8, 12)}-${d.slice(12)}`;
  return doc;
}

export function documentoValido(texto: string): boolean {
  const d = texto.replace(/\D/g, "");
  return d.length === 0 || d.length === 11 || d.length === 14;
}

function ChipTipoCliente({ tipo }: { tipo: Cliente["tipo"] }) {
  return <span className={`item-chip ${tipo === "revenda" ? "t-revenda" : "t-balcao"}`}>{tipo === "revenda" ? "Revenda" : "Balcão"}</span>;
}

function Campo({ rotulo, ajuda, children }: { rotulo: string; ajuda?: string; children: ReactNode }) {
  return (
    <label className="gestao-field">
      <span>{rotulo}</span>
      {children}
      {ajuda ? <small className="sub">{ajuda}</small> : null}
    </label>
  );
}

const vazio = (t: string) => (t.trim() === "" ? null : t.trim());

// ---------------------------------------------------------------- clientes

type FormCliente = { tipo: Cliente["tipo"]; nome: string; documento: string; telefone: string; email: string; contato: string; entrega: string; observacao: string };

function formDe(c?: Cliente | null): FormCliente {
  return {
    tipo: c?.tipo ?? "balcao",
    nome: c?.nome ?? "",
    documento: c?.documento ? documentoTexto(c.documento) : "",
    telefone: c?.telefone ?? "",
    email: c?.email ?? "",
    contato: c?.contato ?? "",
    entrega: c?.entrega ?? "",
    observacao: c?.observacao ?? "",
  };
}

function envioDe(f: FormCliente): ClienteEnvio {
  return {
    tipo: f.tipo,
    nome: f.nome.trim(),
    documento: vazio(f.documento.replace(/\D/g, "")),
    telefone: vazio(f.telefone),
    email: vazio(f.email),
    contato: vazio(f.contato),
    entrega: vazio(f.entrega),
    observacao: vazio(f.observacao),
  };
}

function FormularioCliente({ inicial, onSalvar, onCancelar }: { inicial: FormCliente; onSalvar: (f: FormCliente) => Promise<void>; onCancelar: () => void }) {
  const [f, setF] = useState(inicial);
  const [salvando, setSalvando] = useState(false);
  const docOk = documentoValido(f.documento);
  const valido = f.nome.trim().length > 0 && docOk;
  const muda = (campo: keyof FormCliente) => (e: { target: { value: string } }) => setF({ ...f, [campo]: e.target.value });
  return (
    <form
      className="cad-form"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!valido) return;
        setSalvando(true);
        try {
          await onSalvar(f);
        } finally {
          setSalvando(false);
        }
      }}
    >
      <fieldset className="cad-tipo">
        <legend>Tipo</legend>
        {(["balcao", "revenda"] as const).map((t) => (
          <label key={t} className={f.tipo === t ? "on" : undefined}>
            <input type="radio" name="tipo-cliente" checked={f.tipo === t} onChange={() => setF({ ...f, tipo: t })} />
            {t === "revenda" ? "Revenda" : "Balcão"}
          </label>
        ))}
      </fieldset>
      <Campo rotulo="Nome ou razão social">
        <input type="text" value={f.nome} maxLength={160} onChange={muda("nome")} required />
      </Campo>
      <Campo rotulo="CPF ou CNPJ" ajuda="Aceita os dois, com ou sem pontuação.">
        <input type="text" inputMode="numeric" value={f.documento} maxLength={18} onChange={muda("documento")} aria-invalid={!docOk} />
      </Campo>
      {!docOk ? <p role="alert" className="form-erro">CPF tem 11 números e CNPJ tem 14.</p> : null}
      <div className="cad-duas">
        <Campo rotulo="Telefone">
          <input type="tel" value={f.telefone} maxLength={30} onChange={muda("telefone")} />
        </Campo>
        <Campo rotulo="E-mail">
          <input type="email" value={f.email} maxLength={160} onChange={muda("email")} />
        </Campo>
      </div>
      <Campo rotulo="Contato" ajuda="Quem fala pela empresa (opcional).">
        <input type="text" value={f.contato} maxLength={120} onChange={muda("contato")} />
      </Campo>
      <Campo rotulo="Entrega" ajuda="Dias e horário (opcional).">
        <input type="text" value={f.entrega} maxLength={160} onChange={muda("entrega")} />
      </Campo>
      <Campo rotulo="Observação">
        <textarea rows={3} value={f.observacao} maxLength={1000} onChange={muda("observacao")} />
      </Campo>
      <div className="cad-acoes">
        <Button onClick={onCancelar}>Cancelar</Button>
        <Button variant="primary" type="submit" disabled={!valido || salvando}>
          Salvar cliente
        </Button>
      </div>
    </form>
  );
}

export function Clientes() {
  const { pode } = useGestao();
  const [lista, setLista] = useState<Cliente[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<"todos" | "revenda" | "balcao">("todos");
  const [busca, setBusca] = useState("");
  const [aberto, setAberto] = useState<string | "novo" | null>(null);
  const [detalhe, setDetalhe] = useState<ClienteDetalhe | null>(null);
  const [editando, setEditando] = useState(false);
  const [erroPainel, setErroPainel] = useState<string | null>(null);

  const recarregar = useCallback(() => {
    listarClientes()
      .then(setLista)
      .catch((falha) => setErro(textoDoErro(falha)));
  }, []);
  useEffect(recarregar, [recarregar]);

  useEffect(() => {
    setDetalhe(null);
    setEditando(false);
    setErroPainel(null);
    if (!aberto || aberto === "novo") return;
    detalheCliente(aberto)
      .then(setDetalhe)
      .catch((falha) => setErroPainel(textoDoErro(falha)));
  }, [aberto]);

  const visiveis = useMemo(() => {
    const termo = busca.trim().toLocaleLowerCase("pt-BR");
    const digitos = busca.replace(/\D/g, "");
    return (lista ?? []).filter(
      (c) =>
        (filtro === "todos" || c.tipo === filtro) &&
        (!termo || c.nome.toLocaleLowerCase("pt-BR").includes(termo) || (digitos.length > 2 && (c.documento ?? "").includes(digitos))),
    );
  }, [lista, filtro, busca]);

  const n = (t: string) => (lista ?? []).filter((c) => t === "todos" || c.tipo === t).length;

  async function salvar(f: FormCliente) {
    setErroPainel(null);
    try {
      if (aberto === "novo") {
        const novo = await criarCliente(envioDe(f));
        recarregar();
        setAberto(novo.id);
      } else if (aberto) {
        setDetalhe(await editarCliente(aberto, envioDe(f)));
        setEditando(false);
        recarregar();
      }
    } catch (falha) {
      setErroPainel(textoDoErro(falha));
    }
  }

  return (
    <div className={aberto ? "itens com-painel" : "itens"}>
      <div className="itens-lista">
        <PageHeader
          title="Clientes"
          description="Quem compra do estabelecimento. O tipo diz qual preço vale para o cliente: Balcão ou Revenda. Os pedidos da Loja continuam vindo da Loja."
          actions={
            pode("lancar") ? (
              <Button variant="primary" onClick={() => setAberto("novo")}>
                Novo cliente
              </Button>
            ) : null
          }
        />
        {erro ? <p role="alert" className="form-erro">{erro}</p> : null}
        {!lista && !erro ? <p className="fluxo-estado">Carregando os clientes.</p> : null}
        {lista && lista.length === 0 ? <p className="fluxo-estado">Nenhum cliente cadastrado ainda.</p> : null}
        {lista && lista.length > 0 ? (
          <>
            <div className="ficha-filtros">
              <div className="gestao-chips" role="group" aria-label="Filtrar por tipo">
                {(
                  [
                    ["todos", "Todos"],
                    ["revenda", "Revenda"],
                    ["balcao", "Balcão"],
                  ] as const
                ).map(([t, r]) => (
                  <button key={t} type="button" className={filtro === t ? "chip-filtro on" : "chip-filtro"} aria-pressed={filtro === t} onClick={() => setFiltro(t)}>
                    {r} ({n(t)})
                  </button>
                ))}
              </div>
              <label className="ficha-busca">
                Buscar
                <input type="search" value={busca} placeholder="Nome, CPF ou CNPJ" onChange={(e) => setBusca(e.target.value)} />
              </label>
            </div>
            <div className="ficha-caixa ficha-rolagem">
              <table className="ficha-tabela">
                <thead>
                  <tr>
                    <th scope="col">Cliente</th>
                    <th scope="col">CPF ou CNPJ</th>
                    <th scope="col" className="esq">Tipo</th>
                    {aberto ? null : <th scope="col">Telefone</th>}
                  </tr>
                </thead>
                <tbody>
                  {visiveis.map((c) => (
                    <tr key={c.id} className={aberto === c.id ? "sel" : undefined}>
                      <td>
                        <button type="button" className="item-nome" onClick={() => setAberto(c.id)}>
                          {c.nome}
                        </button>
                      </td>
                      <td>{documentoTexto(c.documento)}</td>
                      <td className="esq">
                        <ChipTipoCliente tipo={c.tipo} />
                      </td>
                      {aberto ? null : <td>{c.telefone ?? "—"}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : null}
      </div>
      {aberto === "novo" ? (
        <SidePanel titulo="Novo cliente" onFechar={() => setAberto(null)}>
          {erroPainel ? <p role="alert" className="form-erro">{erroPainel}</p> : null}
          <FormularioCliente inicial={formDe(null)} onSalvar={salvar} onCancelar={() => setAberto(null)} />
        </SidePanel>
      ) : null}
      {aberto && aberto !== "novo" ? (
        <SidePanel titulo={detalhe?.nome ?? "Cliente"} subtitulo={detalhe ? (detalhe.tipo === "revenda" ? "Revenda" : "Balcão") : undefined} onFechar={() => setAberto(null)}>
          {erroPainel ? <p role="alert" className="form-erro">{erroPainel}</p> : null}
          {!detalhe && !erroPainel ? <p className="fluxo-estado">Carregando.</p> : null}
          {detalhe && editando ? <FormularioCliente inicial={formDe(detalhe)} onSalvar={salvar} onCancelar={() => setEditando(false)} /> : null}
          {detalhe && !editando ? (
            <>
              <section>
                <h3 className="custos-sub">Dados</h3>
                <dl className="ficha-dl">
                  <dt>CPF ou CNPJ</dt>
                  <dd>{documentoTexto(detalhe.documento)}</dd>
                  <dt>Contato</dt>
                  <dd>{detalhe.contato ?? "—"}</dd>
                  <dt>Telefone</dt>
                  <dd>{detalhe.telefone ?? "—"}</dd>
                  <dt>E-mail</dt>
                  <dd>{detalhe.email ?? "—"}</dd>
                  <dt>Entrega</dt>
                  <dd>{detalhe.entrega ?? "—"}</dd>
                </dl>
              </section>
              <section>
                <h3 className="custos-sub">Preço que vale para este cliente</h3>
                {detalhe.precos.length ? (
                  <dl className="ficha-dl">
                    {detalhe.precos.map((p) => (
                      <div key={p.produto_id} className="dl-linha">
                        <dt>{p.nome}</dt>
                        <dd>{reais(p.preco)}</dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <p className="ficha-nota">Nenhum produto com preço ainda.</p>
                )}
                <p className="ficha-nota">
                  {detalhe.tipo === "revenda" ? "Preços de Revenda" : "Preços de Balcão"}: o praticado; sem ele, o sugerido pela regra (Custos e preço).
                </p>
              </section>
              {detalhe.observacao ? (
                <section>
                  <h3 className="custos-sub">Observação</h3>
                  <p className="cad-obs">{detalhe.observacao}</p>
                </section>
              ) : null}
              {pode("lancar") ? <Button onClick={() => setEditando(true)}>Editar</Button> : null}
            </>
          ) : null}
        </SidePanel>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------- fornecedores

type FormFornecedor = { nome: string; documento: string; telefone: string; email: string; contato: string; prazo_entrega: string; observacao: string };

function formFornecedor(f?: Fornecedor | null): FormFornecedor {
  return {
    nome: f?.nome ?? "",
    documento: f?.documento ? documentoTexto(f.documento) : "",
    telefone: f?.telefone ?? "",
    email: f?.email ?? "",
    contato: f?.contato ?? "",
    prazo_entrega: f?.prazo_entrega ?? "",
    observacao: f?.observacao ?? "",
  };
}

function envioFornecedor(f: FormFornecedor): FornecedorEnvio {
  return {
    nome: f.nome.trim(),
    documento: vazio(f.documento.replace(/\D/g, "")),
    telefone: vazio(f.telefone),
    email: vazio(f.email),
    contato: vazio(f.contato),
    prazo_entrega: vazio(f.prazo_entrega),
    observacao: vazio(f.observacao),
  };
}

function FormularioFornecedor({ inicial, onSalvar, onCancelar }: { inicial: FormFornecedor; onSalvar: (f: FormFornecedor) => Promise<void>; onCancelar: () => void }) {
  const [f, setF] = useState(inicial);
  const [salvando, setSalvando] = useState(false);
  const docOk = documentoValido(f.documento);
  const valido = f.nome.trim().length > 0 && docOk;
  const muda = (campo: keyof FormFornecedor) => (e: { target: { value: string } }) => setF({ ...f, [campo]: e.target.value });
  return (
    <form
      className="cad-form"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!valido) return;
        setSalvando(true);
        try {
          await onSalvar(f);
        } finally {
          setSalvando(false);
        }
      }}
    >
      <Campo rotulo="Nome ou razão social">
        <input type="text" value={f.nome} maxLength={160} onChange={muda("nome")} required />
      </Campo>
      <Campo rotulo="CNPJ ou CPF" ajuda="Aceita os dois, com ou sem pontuação.">
        <input type="text" inputMode="numeric" value={f.documento} maxLength={18} onChange={muda("documento")} aria-invalid={!docOk} />
      </Campo>
      {!docOk ? <p role="alert" className="form-erro">CPF tem 11 números e CNPJ tem 14.</p> : null}
      <div className="cad-duas">
        <Campo rotulo="Telefone">
          <input type="tel" value={f.telefone} maxLength={30} onChange={muda("telefone")} />
        </Campo>
        <Campo rotulo="E-mail">
          <input type="email" value={f.email} maxLength={160} onChange={muda("email")} />
        </Campo>
      </div>
      <Campo rotulo="Contato">
        <input type="text" value={f.contato} maxLength={120} onChange={muda("contato")} />
      </Campo>
      <Campo rotulo="Prazo de entrega" ajuda='Ex.: "2 dias úteis" (opcional).'>
        <input type="text" value={f.prazo_entrega} maxLength={80} onChange={muda("prazo_entrega")} />
      </Campo>
      <Campo rotulo="Observação">
        <textarea rows={3} value={f.observacao} maxLength={1000} onChange={muda("observacao")} />
      </Campo>
      <div className="cad-acoes">
        <Button onClick={onCancelar}>Cancelar</Button>
        <Button variant="primary" type="submit" disabled={!valido || salvando}>
          Salvar fornecedor
        </Button>
      </div>
    </form>
  );
}

export function Fornecedores() {
  const { pode, navegar } = useGestao();
  const [lista, setLista] = useState<Fornecedor[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [busca, setBusca] = useState("");
  const [aberto, setAberto] = useState<string | "novo" | null>(null);
  const [detalhe, setDetalhe] = useState<FornecedorDetalhe | null>(null);
  const [editando, setEditando] = useState(false);
  const [erroPainel, setErroPainel] = useState<string | null>(null);

  const recarregar = useCallback(() => {
    listarFornecedores()
      .then(setLista)
      .catch((falha) => setErro(textoDoErro(falha)));
  }, []);
  useEffect(recarregar, [recarregar]);

  useEffect(() => {
    setDetalhe(null);
    setEditando(false);
    setErroPainel(null);
    if (!aberto || aberto === "novo") return;
    detalheFornecedor(aberto)
      .then(setDetalhe)
      .catch((falha) => setErroPainel(textoDoErro(falha)));
  }, [aberto]);

  const visiveis = useMemo(() => {
    const termo = busca.trim().toLocaleLowerCase("pt-BR");
    const digitos = busca.replace(/\D/g, "");
    return (lista ?? []).filter(
      (f) => !termo || f.nome.toLocaleLowerCase("pt-BR").includes(termo) || (digitos.length > 2 && (f.documento ?? "").includes(digitos)),
    );
  }, [lista, busca]);

  async function salvar(f: FormFornecedor) {
    setErroPainel(null);
    try {
      if (aberto === "novo") {
        const novo = await criarFornecedor(envioFornecedor(f));
        recarregar();
        setAberto(novo.id);
      } else if (aberto) {
        setDetalhe(await editarFornecedor(aberto, envioFornecedor(f)));
        setEditando(false);
        recarregar();
      }
    } catch (falha) {
      setErroPainel(textoDoErro(falha));
    }
  }

  return (
    <div className={aberto ? "itens com-painel" : "itens"}>
      <div className="itens-lista">
        <PageHeader
          title="Fornecedores"
          description="Quem vende para o estabelecimento. Na entrada de estoque, o fornecedor é opcional: entradas antigas ficam sem fornecedor, sem erro."
          actions={
            pode("lancar") ? (
              <Button variant="primary" onClick={() => setAberto("novo")}>
                Novo fornecedor
              </Button>
            ) : null
          }
        />
        {erro ? <p role="alert" className="form-erro">{erro}</p> : null}
        {!lista && !erro ? <p className="fluxo-estado">Carregando os fornecedores.</p> : null}
        {lista && lista.length === 0 ? <p className="fluxo-estado">Nenhum fornecedor cadastrado ainda.</p> : null}
        {lista && lista.length > 0 ? (
          <>
            <div className="ficha-filtros">
              <span />
              <label className="ficha-busca">
                Buscar
                <input type="search" value={busca} placeholder="Nome, CPF ou CNPJ" onChange={(e) => setBusca(e.target.value)} />
              </label>
            </div>
            <div className="ficha-caixa ficha-rolagem">
              <table className="ficha-tabela">
                <thead>
                  <tr>
                    <th scope="col">Fornecedor</th>
                    <th scope="col">CNPJ ou CPF</th>
                    {aberto ? null : <th scope="col">Telefone</th>}
                    {aberto ? null : <th scope="col" className="esq">Contato</th>}
                  </tr>
                </thead>
                <tbody>
                  {visiveis.map((f) => (
                    <tr key={f.id} className={aberto === f.id ? "sel" : undefined}>
                      <td>
                        <button type="button" className="item-nome" onClick={() => setAberto(f.id)}>
                          {f.nome}
                        </button>
                      </td>
                      <td>{documentoTexto(f.documento)}</td>
                      {aberto ? null : <td>{f.telefone ?? "—"}</td>}
                      {aberto ? null : <td className="esq">{f.contato ?? "—"}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : null}
      </div>
      {aberto === "novo" ? (
        <SidePanel titulo="Novo fornecedor" onFechar={() => setAberto(null)}>
          {erroPainel ? <p role="alert" className="form-erro">{erroPainel}</p> : null}
          <FormularioFornecedor inicial={formFornecedor(null)} onSalvar={salvar} onCancelar={() => setAberto(null)} />
        </SidePanel>
      ) : null}
      {aberto && aberto !== "novo" ? (
        <SidePanel titulo={detalhe?.nome ?? "Fornecedor"} subtitulo="Fornecedor" onFechar={() => setAberto(null)}>
          {erroPainel ? <p role="alert" className="form-erro">{erroPainel}</p> : null}
          {!detalhe && !erroPainel ? <p className="fluxo-estado">Carregando.</p> : null}
          {detalhe && editando ? <FormularioFornecedor inicial={formFornecedor(detalhe)} onSalvar={salvar} onCancelar={() => setEditando(false)} /> : null}
          {detalhe && !editando ? (
            <>
              <section>
                <h3 className="custos-sub">Dados</h3>
                <dl className="ficha-dl">
                  <dt>CNPJ ou CPF</dt>
                  <dd>{documentoTexto(detalhe.documento)}</dd>
                  <dt>Contato</dt>
                  <dd>{detalhe.contato ?? "—"}</dd>
                  <dt>Telefone</dt>
                  <dd>{detalhe.telefone ?? "—"}</dd>
                  <dt>E-mail</dt>
                  <dd>{detalhe.email ?? "—"}</dd>
                  <dt>Prazo de entrega</dt>
                  <dd>{detalhe.prazo_entrega ?? "—"}</dd>
                </dl>
              </section>
              <section>
                <h3 className="custos-sub">O que fornece</h3>
                {detalhe.itens.length ? (
                  <table className="ficha-tabela">
                    <thead>
                      <tr>
                        <th scope="col">Item</th>
                        <th scope="col">Último custo</th>
                        <th scope="col">Saldo hoje</th>
                      </tr>
                    </thead>
                    <tbody>
                      {detalhe.itens.map((i) => (
                        <tr key={i.ingrediente_id}>
                          <td>{i.nome}</td>
                          <td>{i.ultimo_custo ? `${reais(i.ultimo_custo)}/${i.unidade === "g" ? "kg" : i.unidade === "ml" ? "L" : "un"}` : "—"}</td>
                          <td>{i.saldo ? saldoTexto(i.saldo, i.unidade) : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="ficha-nota">Nenhuma entrada deste fornecedor ainda.</p>
                )}
              </section>
              <section>
                <h3 className="custos-sub">Entradas recentes</h3>
                {detalhe.entradas.length ? (
                  <table className="ficha-tabela">
                    <thead>
                      <tr>
                        <th scope="col">Data</th>
                        <th scope="col">Itens</th>
                        <th scope="col">Valor</th>
                      </tr>
                    </thead>
                    <tbody>
                      {detalhe.entradas.map((e) => (
                        <tr key={e.id}>
                          <td>{dataBr(e.data)}</td>
                          <td>{e.itens}</td>
                          <td>{reais(e.valor)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : null}
                {pode("lancar") ? (
                  <Button onClick={() => navegar(`/entradas/nova?fornecedor=${encodeURIComponent(detalhe.id)}`)}>Lançar entrada deste fornecedor</Button>
                ) : null}
              </section>
              {detalhe.observacao ? (
                <section>
                  <h3 className="custos-sub">Observação</h3>
                  <p className="cad-obs">{detalhe.observacao}</p>
                </section>
              ) : null}
              {pode("lancar") ? <Button onClick={() => setEditando(true)}>Editar</Button> : null}
            </>
          ) : null}
        </SidePanel>
      ) : null}
    </div>
  );
}
