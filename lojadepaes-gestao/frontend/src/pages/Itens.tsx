/**
 * FICHA-05 — Itens (telas aprovadas em 15/12/2026): ingredientes, preparos, produtos, comprados e kits numa lista só.
 * Cada item abre ao lado. As telas de hoje (Ingredientes, Produtos, Receitas) continuam nos mesmos endereços.
 * Números em texto decimal; só se arredondam para mostrar (lib/decimal).
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { useGestao } from "../contexto";
import {
  carregarItemIngrediente,
  carregarItens,
  carregarKit,
  criarKit,
  editarIngrediente,
  editarKit,
  textoDoErro,
  type ItemIngrediente,
  type ItemResumo,
  type Kit,
  type TipoItem,
} from "../lib/api";
import { dataBr } from "../lib/format";
import { arredondar, numero, pct, pct1, reais } from "../lib/decimal";
import { Button } from "../shell/Button";
import { PageHeader } from "../shell/PageHeader";
import { SidePanel } from "../shell/SidePanel";
import "./fluxo.css";
import "./ficha.css";
import "./cadastros.css";
import { usePanificacao } from "../lib/segmento";

export const TIPO_ROTULO: Record<TipoItem, string> = {
  ingrediente: "Ingrediente",
  preparo: "Preparo da casa",
  venda: "Produto de venda",
  comprado: "Comprado para revenda",
  kit: "Kit",
};
const TIPO_PLURAL: Record<TipoItem, string> = {
  ingrediente: "Ingredientes",
  preparo: "Preparos da casa",
  venda: "Produtos de venda",
  comprado: "Comprados para revenda",
  kit: "Kits",
};
const ORDEM: TipoItem[] = ["ingrediente", "preparo", "venda", "comprado", "kit"];
const POR: Record<string, string> = { kg: "por kg", L: "por L", un: "por un", peca: "por peça", kit: "por kit" };

export function ChipTipo({ tipo }: { tipo: TipoItem }) {
  return <span className={`item-chip t-${tipo}`}>{TIPO_ROTULO[tipo]}</span>;
}

/** "18400" g → "18,4 kg"; ml → L; un fica un. */
export function saldoTexto(saldo: string, unidade: string): string {
  if (unidade === "g" || unidade === "ml") {
    const mil = arredondar(dividirPorMil(saldo), 1);
    return `${numero(mil, 1)} ${unidade === "g" ? "kg" : "L"}`;
  }
  return `${numero(saldo, 0)} ${unidade}`;
}

function dividirPorMil(valor: string): string {
  const [sinal, resto] = valor.startsWith("-") ? ["-", valor.slice(1)] : ["", valor];
  const [ip, fp = ""] = resto.split(".");
  const cheio = ip.padStart(4, "0");
  return `${sinal}${cheio.slice(0, -3)}.${cheio.slice(-3)}${fp}`;
}

function custoTexto(item: ItemResumo): string {
  return item.custo ? `${reais(item.custo.valor)} ${POR[item.custo.por] ?? ""}`.trim() : "—";
}

function usoTexto(item: ItemResumo): string {
  if (item.tipo === "kit") return item.kit_itens ? `${item.kit_itens} ${item.kit_itens === 1 ? "item" : "itens"}` : "—";
  if (item.receita_versao) return `receita versão ${item.receita_versao}`;
  if (item.usado_em) return `em ${item.usado_em} ${item.usado_em === 1 ? "receita" : "receitas"}`;
  return "—";
}

type Aberto = { tipo: TipoItem; id: string } | { tipo: "novo-kit" } | null;

export function Itens({ soIngredientes = false }: { soIngredientes?: boolean }) {
  const { navegar } = useGestao();
  const [itens, setItens] = useState<ItemResumo[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<TipoItem | "todos">(soIngredientes ? "ingrediente" : "todos");
  const [busca, setBusca] = useState("");
  const [aberto, setAberto] = useState<Aberto>(null);

  const recarregar = useCallback(() => {
    carregarItens()
      .then(setItens)
      .catch((falha) => setErro(textoDoErro(falha)));
  }, []);
  useEffect(recarregar, [recarregar]);

  const contagem = useMemo(() => {
    const c: Record<string, number> = { todos: itens?.length ?? 0 };
    for (const t of ORDEM) c[t] = (itens ?? []).filter((i) => i.tipo === t).length;
    return c;
  }, [itens]);

  const visiveis = useMemo(() => {
    const termo = busca.trim().toLocaleLowerCase("pt-BR");
    return (itens ?? []).filter(
      (i) => (filtro === "todos" || i.tipo === filtro) && (!termo || i.nome.toLocaleLowerCase("pt-BR").includes(termo)),
    );
  }, [itens, filtro, busca]);

  const compacto = aberto !== null;
  const selecionado = aberto && "id" in aberto ? aberto.id : null;

  function abrir(item: ItemResumo) {
    setAberto({ tipo: item.tipo, id: item.id });
  }

  return (
    <div className={compacto ? "itens com-painel" : "itens"}>
      <div className="itens-lista">
        <PageHeader
          title={soIngredientes ? "Unidades e conversões" : "Itens"}
          description={
            soIngredientes
              ? "Unidade de controle, fator de correção, densidade e peso por unidade de cada ingrediente. Sem esses dados, tudo continua como hoje."
              : "Tudo o que a casa compra, produz e vende num lugar só: ingredientes, preparos da casa, produtos, comprados para revenda e kits."
          }
          actions={
            soIngredientes ? null : (
              <div className="ficha-acoes">
                <Button onClick={() => navegar("/ingredientes")}>Novo ingrediente</Button>
                <Button onClick={() => navegar("/produtos")}>Novo produto</Button>
                <Button variant="primary" onClick={() => setAberto({ tipo: "novo-kit" })}>
                  Novo kit
                </Button>
              </div>
            )
          }
        />
        {erro ? <p role="alert" className="form-erro">{erro}</p> : null}
        {!itens && !erro ? <p className="fluxo-estado">Carregando os itens.</p> : null}
        {itens ? (
          <>
            <div className="ficha-filtros">
              {soIngredientes ? (
                <span />
              ) : (
                <div className="gestao-chips" role="group" aria-label="Filtrar por tipo">
                  {(["todos", ...ORDEM] as const).map((t) => (
                    <button
                      key={t}
                      type="button"
                      className={filtro === t ? "chip-filtro on" : "chip-filtro"}
                      aria-pressed={filtro === t}
                      onClick={() => setFiltro(t)}
                    >
                      {t === "todos" ? "Todos" : TIPO_PLURAL[t]} ({contagem[t]})
                    </button>
                  ))}
                </div>
              )}
              <label className="ficha-busca">
                Buscar
                <input type="search" value={busca} placeholder="Nome do item" onChange={(e) => setBusca(e.target.value)} />
              </label>
            </div>
            <div className="ficha-caixa ficha-rolagem">
              <table className="ficha-tabela">
                <thead>
                  <tr>
                    <th scope="col">Item</th>
                    <th scope="col" className="esq">Tipo</th>
                    <th scope="col">Estoque</th>
                    <th scope="col">Custo</th>
                    {compacto ? null : <th scope="col" className="esq">Receita ou uso</th>}
                    {compacto ? null : <th scope="col">Preço Balcão</th>}
                  </tr>
                </thead>
                <tbody>
                  {visiveis.map((item) => (
                    <tr key={`${item.tipo}-${item.id}`} className={selecionado === item.id ? "sel" : undefined}>
                      <td>
                        <button type="button" className="item-nome" onClick={() => abrir(item)}>
                          {item.nome}
                        </button>
                      </td>
                      <td className="esq">
                        <ChipTipo tipo={item.tipo} />
                      </td>
                      <td>
                        {item.estoque ? saldoTexto(item.estoque.saldo, item.estoque.unidade) : "—"}
                        {item.situacao_estoque === "acabando" ? <span className="ficha-parcial">acabando</span> : null}
                        {item.situacao_estoque === "falta" ? <span className="ficha-parcial">em falta</span> : null}
                      </td>
                      <td>{custoTexto(item)}</td>
                      {compacto ? null : <td className="esq sub">{usoTexto(item)}</td>}
                      {compacto ? null : <td>{reais(item.preco_balcao)}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
              {visiveis.length === 0 ? <p className="ficha-nota">Nenhum item com esse filtro.</p> : null}
            </div>
            <p className="ficha-nota">Ingredientes, Produtos e Receitas continuam nos mesmos endereços de hoje; esta tela junta tudo e abre cada item ao lado.</p>
          </>
        ) : null}
      </div>
      {aberto?.tipo === "ingrediente" ? (
        <PainelIngrediente id={aberto.id} inicial={soIngredientes ? "cadastro" : "estoque"} onFechar={() => setAberto(null)} onSalvo={recarregar} />
      ) : null}
      {aberto?.tipo === "kit" ? <PainelKit id={aberto.id} itens={itens ?? []} onFechar={() => setAberto(null)} onSalvo={recarregar} /> : null}
      {aberto?.tipo === "novo-kit" ? (
        <PainelKit
          id={null}
          itens={itens ?? []}
          onFechar={() => setAberto(null)}
          onSalvo={(novo) => {
            recarregar();
            if (novo) setAberto({ tipo: "kit", id: novo });
          }}
        />
      ) : null}
      {aberto && (aberto.tipo === "venda" || aberto.tipo === "preparo" || aberto.tipo === "comprado") ? (
        <PainelProduto item={(itens ?? []).find((i) => i.id === aberto.id) ?? null} onFechar={() => setAberto(null)} />
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------- ingrediente

/** Texto do usuário ("1,03") → "1.03"; vazio → null; inválido → undefined. */
function decimalDigitado(texto: string): string | null | undefined {
  const t = texto.trim().replace(",", ".");
  if (t === "") return null;
  return /^\d{1,6}(?:\.\d{1,4})?$/.test(t) ? t : undefined;
}

function PainelIngrediente({
  id,
  inicial,
  onFechar,
  onSalvo,
}: {
  id: string;
  inicial: "estoque" | "cadastro";
  onFechar: () => void;
  onSalvo: () => void;
}) {
  const panificacao = usePanificacao();
  const { navegar, pode } = useGestao();
  const [item, setItem] = useState<ItemIngrediente | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aba, setAba] = useState<"estoque" | "cadastro">(inicial);

  const carregar = useCallback(() => {
    carregarItemIngrediente(id)
      .then(setItem)
      .catch((falha) => setErro(textoDoErro(falha)));
  }, [id]);
  useEffect(carregar, [carregar]);

  return (
    <SidePanel titulo={item?.nome ?? "Ingrediente"} subtitulo="Ingrediente" onFechar={onFechar}>
      <div role="tablist" className="item-abas">
        <button type="button" role="tab" aria-selected={aba === "estoque"} onClick={() => setAba("estoque")}>
          Estoque e uso
        </button>
        <button type="button" role="tab" aria-selected={aba === "cadastro"} onClick={() => setAba("cadastro")}>
          Cadastro e conversões
        </button>
      </div>
      {erro ? <p role="alert" className="form-erro">{erro}</p> : null}
      {!item && !erro ? <p className="fluxo-estado">Carregando.</p> : null}
      {item && aba === "estoque" ? (
        <>
          <section>
            <h3 className="custos-sub">Estoque</h3>
            <div className="ficha-fatos item-fatos">
              <div>
                <p>Saldo</p>
                <p className="v">{saldoTexto(item.saldo, item.unidade)}</p>
              </div>
              <div>
                <p>Custo médio</p>
                <p className="v">
                  {item.custo_medio ? `${reais(item.custo_medio)}/${item.unidade === "g" ? "kg" : item.unidade === "ml" ? "L" : "un"}` : "—"}
                </p>
              </div>
              <div>
                <p>Vence primeiro</p>
                <p className="v">{item.vence_primeiro ? dataBr(item.vence_primeiro) : "—"}</p>
              </div>
            </div>
            {item.lotes.length ? (
              <div className="ficha-rolagem">
                <table className="ficha-tabela">
                  <thead>
                    <tr>
                      <th scope="col">Lote</th>
                      <th scope="col">Saldo</th>
                      <th scope="col">Validade</th>
                      <th scope="col">Custo</th>
                    </tr>
                  </thead>
                  <tbody>
                    {item.lotes.map((l) => (
                      <tr key={l.id}>
                        <td>{l.entrada_em ? `Entrada ${dataBr(l.entrada_em)}` : "Lote"}</td>
                        <td>{saldoTexto(l.saldo, l.unidade)}</td>
                        <td>{l.validade ? dataBr(l.validade) : "—"}</td>
                        <td>{l.custo ? reais(l.custo) : "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="ficha-nota">Sem saldo agora.</p>
            )}
            {pode("lancar") ? (
              <Button onClick={() => navegar("/entradas/nova")}>Lançar entrada</Button>
            ) : null}
          </section>
          <section>
            <h3 className="custos-sub">Usado em</h3>
            {item.usado_em.length ? (
              <table className="ficha-tabela">
                <thead>
                  <tr>
                    <th scope="col">Receita</th>
                    <th scope="col">Quantidade</th>
                    {panificacao ? <th scope="col">% do padeiro</th> : null}
                  </tr>
                </thead>
                <tbody>
                  {item.usado_em.map((u) => (
                    <tr key={u.produto_id}>
                      <td>
                        <a
                          href={`/receitas/${encodeURIComponent(u.produto_id)}`}
                          onClick={(e) => {
                            e.preventDefault();
                            navegar(`/receitas/${encodeURIComponent(u.produto_id)}`);
                          }}
                        >
                          {u.nome}
                        </a>
                        {u.preparo ? <span className="ficha-sub">preparo da casa</span> : null}
                      </td>
                      <td>
                        {numero(u.quantidade, 1)} {u.unidade}
                      </td>
                      {panificacao ? <td>{pct1(u.percentual_padeiro)}</td> : null}
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="ficha-nota">Nenhuma receita usa este ingrediente.</p>
            )}
          </section>
        </>
      ) : null}
      {item && aba === "cadastro" ? <CadastroIngrediente item={item} onSalvo={() => {
            carregar();
            onSalvo();
          }} /> : null}
    </SidePanel>
  );
}

function CadastroIngrediente({ item, onSalvo }: { item: ItemIngrediente; onSalvo: () => void }) {
  const { pode } = useGestao();
  const c = item.cadastro;
  const [fc, setFc] = useState(c.fator_correcao ? numero(c.fator_correcao, 2) : "");
  const [dens, setDens] = useState(c.densidade_g_ml ? numero(c.densidade_g_ml, 3).replace(/0+$/, "").replace(/,$/, "") : "");
  const [peso, setPeso] = useState(c.peso_unidade_g ? numero(c.peso_unidade_g, 1) : "");
  const [erro, setErro] = useState<string | null>(null);
  const [ok, setOk] = useState(false);
  const [salvando, setSalvando] = useState(false);
  const fcV = decimalDigitado(fc.replace(/\./g, ""));
  const densV = decimalDigitado(dens.replace(/\./g, ""));
  const pesoV = decimalDigitado(peso.replace(/\./g, ""));
  const invalido = fcV === undefined || densV === undefined || pesoV === undefined || (fcV != null && Number(fcV) < 1);
  const podeEditar = pode("lancar");

  async function salvar() {
    if (invalido) return;
    setSalvando(true);
    setErro(null);
    setOk(false);
    try {
      await editarIngrediente(item.id, { fator_correcao: fcV ?? null, densidade_g_ml: densV ?? null, peso_unidade_g: pesoV ?? null });
      setOk(true);
      onSalvo();
    } catch (falha) {
      setErro(textoDoErro(falha));
    } finally {
      setSalvando(false);
    }
  }

  return (
    <section className="item-cadastro">
      <dl className="ficha-dl">
        <dt>Unidade de controle</dt>
        <dd>{c.unidade_base}</dd>
        <dt>Fornecedor principal</dt>
        <dd>{c.fornecedor_principal ?? "—"}</dd>
      </dl>
      <label className="gestao-field">
        <span>Fator de correção padrão</span>
        <input type="text" inputMode="decimal" value={fc} placeholder="1,00" disabled={!podeEditar} onChange={(e) => setFc(e.target.value)} />
        <small className="sub">Peso bruto dividido pelo peso líquido: 1,00 quando não há perda no preparo (ex.: arroz). Nunca menor que 1.</small>
      </label>
      <label className="gestao-field">
        <span>Densidade (g por ml)</span>
        <input type="text" inputMode="decimal" value={dens} placeholder="ex.: 1,03 para leite" disabled={!podeEditar} onChange={(e) => setDens(e.target.value)} />
        <small className="sub">Permite usar ml ou L na receita de um ingrediente pesado em gramas, e o contrário.</small>
      </label>
      <label className="gestao-field">
        <span>Peso por unidade (g)</span>
        <input type="text" inputMode="decimal" value={peso} placeholder="ex.: 50 para um ovo sem casca" disabled={!podeEditar} onChange={(e) => setPeso(e.target.value)} />
        <small className="sub">Permite usar "un" na receita.</small>
      </label>
      {invalido ? <p role="alert" className="form-erro">Use números com até 4 casas; o fator não pode ser menor que 1.</p> : null}
      {erro ? <p role="alert" className="form-erro">{erro}</p> : null}
      {ok ? <p role="status" className="sub">Salvo. As receitas que usam este ingrediente já recalcularam.</p> : null}
      {podeEditar ? (
        <Button variant="primary" disabled={invalido || salvando} onClick={() => void salvar()}>
          Salvar
        </Button>
      ) : null}
    </section>
  );
}

// ---------------------------------------------------------------- produto (venda, preparo, comprado)

function PainelProduto({ item, onFechar }: { item: ItemResumo | null; onFechar: () => void }) {
  const { navegar, funcoes } = useGestao();
  if (!item) return null;
  const temFicha = (funcoes ?? []).includes("ficha_tecnica");
  return (
    <SidePanel titulo={item.nome} subtitulo={TIPO_ROTULO[item.tipo]} onFechar={onFechar}>
      <dl className="ficha-dl">
        <dt>Custo</dt>
        <dd>{custoTexto(item)}</dd>
        {item.estoque ? (
          <>
            <dt>Estoque</dt>
            <dd>{saldoTexto(item.estoque.saldo, item.estoque.unidade)}</dd>
          </>
        ) : null}
        <dt>Receita ou uso</dt>
        <dd>{usoTexto(item)}</dd>
        {item.tipo !== "preparo" ? (
          <>
            <dt>Preço Balcão</dt>
            <dd>{reais(item.preco_balcao)}</dd>
          </>
        ) : null}
      </dl>
      <div className="ficha-acoes">
        {item.tipo !== "comprado" ? (
          <Button onClick={() => navegar(`/receitas/${encodeURIComponent(item.id)}`)}>Abrir receita</Button>
        ) : null}
        {temFicha && item.receita_versao ? (
          <Button variant="primary" onClick={() => navegar(`/ficha/${encodeURIComponent(item.id)}`)}>
            Abrir ficha técnica
          </Button>
        ) : null}
        <Button onClick={() => navegar("/produtos")}>Cadastro do produto</Button>
        {item.tipo !== "preparo" ? <Button onClick={() => navegar("/gestao/custos")}>Custos e preço</Button> : null}
      </div>
    </SidePanel>
  );
}

// ---------------------------------------------------------------- kit

type LinhaKit = { item_id: string; nome: string; tipo: TipoItem; quantidade: string };

export function PainelKit({
  id,
  itens,
  onFechar,
  onSalvo,
}: {
  id: string | null;
  itens: ItemResumo[];
  onFechar: () => void;
  onSalvo: (novoId?: string) => void;
}) {
  const { pode, navegar } = useGestao();
  const [kit, setKit] = useState<Kit | null>(null);
  const [nome, setNome] = useState("");
  const [linhas, setLinhas] = useState<LinhaKit[]>([]);
  const [escolha, setEscolha] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const podeEditar = pode("lancar");

  useEffect(() => {
    if (!id) return;
    carregarKit(id)
      .then((k) => {
        setKit(k);
        setNome(k.nome);
        setLinhas(k.composicao.map((c) => ({ item_id: c.item_id, nome: c.nome, tipo: c.tipo, quantidade: c.quantidade })));
      })
      .catch((falha) => setErro(textoDoErro(falha)));
  }, [id]);

  const candidatos = itens.filter((i) => (i.tipo === "venda" || i.tipo === "comprado") && !linhas.some((l) => l.item_id === i.id));
  const quantidadesOk = linhas.every((l) => /^\d{1,5}(?:[.,]\d{1,3})?$/.test(l.quantidade.trim()) && Number(l.quantidade.replace(",", ".")) > 0);
  const mudou =
    !kit ||
    nome.trim() !== kit.nome ||
    JSON.stringify(linhas.map((l) => [l.item_id, l.quantidade.replace(",", ".")])) !==
      JSON.stringify(kit.composicao.map((c) => [c.item_id, c.quantidade]));
  const valido = nome.trim().length > 0 && linhas.length > 0 && quantidadesOk;

  async function salvar() {
    setSalvando(true);
    setErro(null);
    const corpo = {
      nome: nome.trim(),
      itens: linhas.map((l) => ({ item_id: l.item_id, quantidade: l.quantidade.trim().replace(",", ".") })),
    };
    try {
      if (id) {
        const k = await editarKit(id, corpo);
        setKit(k);
        setLinhas(k.composicao.map((c) => ({ item_id: c.item_id, nome: c.nome, tipo: c.tipo, quantidade: c.quantidade })));
        onSalvo();
      } else {
        const k = await criarKit(corpo);
        onSalvo(k.id);
      }
    } catch (falha) {
      setErro(textoDoErro(falha));
    } finally {
      setSalvando(false);
    }
  }

  const b = kit?.precos.balcao ?? null;
  const custoDe = (itemId: string) => kit?.composicao.find((c) => c.item_id === itemId);

  return (
    <SidePanel titulo={id ? (kit?.nome ?? "Kit") : "Novo kit"} subtitulo="Kit" onFechar={onFechar}>
      {erro ? <p role="alert" className="form-erro">{erro}</p> : null}
      {id && !kit && !erro ? <p className="fluxo-estado">Carregando o kit.</p> : null}
      {!id || kit ? (
        <>
          <label className="gestao-field">
            <span>Nome do kit</span>
            <input type="text" value={nome} maxLength={120} disabled={!podeEditar} onChange={(e) => setNome(e.target.value)} />
          </label>
          <section>
            <h3 className="custos-sub">Composição</h3>
            {linhas.length ? (
              <table className="ficha-tabela">
                <thead>
                  <tr>
                    <th scope="col">Item</th>
                    <th scope="col">Qtd.</th>
                    <th scope="col">Custo un.</th>
                    <th scope="col">Custo</th>
                    {podeEditar ? (
                      <th scope="col">
                        <span className="sr-only">Remover</span>
                      </th>
                    ) : null}
                  </tr>
                </thead>
                <tbody>
                  {linhas.map((l, i) => {
                    const c = custoDe(l.item_id);
                    const igual = c && c.quantidade === l.quantidade.replace(",", ".");
                    return (
                      <tr key={l.item_id}>
                        <td>{l.nome}</td>
                        <td>
                          <input
                            className="kit-qtd"
                            type="text"
                            inputMode="decimal"
                            aria-label={`Quantidade de ${l.nome}`}
                            value={l.quantidade.replace(".", ",")}
                            disabled={!podeEditar}
                            onChange={(e) => setLinhas(linhas.map((x, j) => (j === i ? { ...x, quantidade: e.target.value } : x)))}
                          />
                        </td>
                        <td>{c ? reais(c.custo_unidade) : "—"}</td>
                        <td>{igual ? reais(c?.custo) : "—"}</td>
                        {podeEditar ? (
                          <td>
                            <button
                              type="button"
                              className="kit-remover"
                              aria-label={`Remover ${l.nome}`}
                              onClick={() => setLinhas(linhas.filter((_, j) => j !== i))}
                            >
                              ×
                            </button>
                          </td>
                        ) : null}
                      </tr>
                    );
                  })}
                </tbody>
                {kit && !mudou ? (
                  <tfoot>
                    <tr>
                      <td>Custo dos itens</td>
                      <td />
                      <td />
                      <td>{reais(somaCustos(kit))}</td>
                      {podeEditar ? <td /> : null}
                    </tr>
                  </tfoot>
                ) : null}
              </table>
            ) : (
              <p className="ficha-nota">Escolha os produtos que vão juntos no kit.</p>
            )}
            {podeEditar ? (
              <div className="kit-adicionar">
                <label className="gestao-field">
                  <span>Adicionar item ao kit</span>
                  <select value={escolha} onChange={(e) => setEscolha(e.target.value)}>
                    <option value="">Escolha um produto</option>
                    {candidatos.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.nome} · {TIPO_ROTULO[c.tipo]}
                      </option>
                    ))}
                  </select>
                </label>
                <Button
                  disabled={!escolha}
                  onClick={() => {
                    const c = itens.find((i) => i.id === escolha);
                    if (c) setLinhas([...linhas, { item_id: c.id, nome: c.nome, tipo: c.tipo, quantidade: "1" }]);
                    setEscolha("");
                  }}
                >
                  Adicionar
                </Button>
              </div>
            ) : null}
            <p className="ficha-nota">O kit não tem receita. O custo é a soma dos itens e acompanha o custo deles. O kit conta no limite de receitas do plano.</p>
            {linhas.length > 0 && !quantidadesOk ? <p role="alert" className="form-erro">Quantidade maior que zero, com até 3 casas.</p> : null}
            {podeEditar ? (
              <Button variant="primary" disabled={!valido || !mudou || salvando} onClick={() => void salvar()}>
                {id ? "Salvar kit" : "Criar kit"}
              </Button>
            ) : null}
          </section>
          {kit && !mudou ? (
            <>
              <section>
                <h3 className="custos-sub">Custo por kit</h3>
                <dl className="ficha-dl">
                  <dt>Itens</dt>
                  <dd>{reais(somaCustos(kit))}</dd>
                  <dt>Embalagem</dt>
                  <dd>{reais(kit.custos_unidade.embalagem)}</dd>
                  <dt>Outros custos</dt>
                  <dd>{reais(kit.custos_unidade.outros)}</dd>
                  <dt className="tot">Custo total</dt>
                  <dd className="tot">{reais(kit.custos_unidade.total)}</dd>
                </dl>
              </section>
              <section>
                <h3 className="custos-sub">Preço Balcão</h3>
                {b ? (
                  <dl className="ficha-dl">
                    <dt>Regra</dt>
                    <dd>{b.regra ? `${b.regra.tipo === "markup" ? "Markup" : "Margem"} ${numero(b.regra.valor, 1)}${b.regra.tipo === "margem" ? " %" : ""}` : "sem regra"}</dd>
                    <dt>Preço sugerido</dt>
                    <dd>{reais(b.sugerido)}</dd>
                    <dt>Preço praticado</dt>
                    <dd>{reais(b.praticado)}</dd>
                    <dt>Resultado por kit</dt>
                    <dd>{reais(b.resultado)}</dd>
                    <dt className="tot">Margem real</dt>
                    <dd className="tot">{pct(b.margem_real)}</dd>
                  </dl>
                ) : (
                  <p className="ficha-nota">Sem regra de preço.</p>
                )}
                <Button onClick={() => navegar("/gestao/custos")}>Regra e preço em Custos e preço</Button>
              </section>
            </>
          ) : null}
          {kit && mudou ? <p className="ficha-nota">Salve para ver o custo e o preço com a composição nova.</p> : null}
        </>
      ) : null}
    </SidePanel>
  );
}

/** Soma dos custos da composição, em texto decimal, sem ponto flutuante. Algum sem custo → null. */
function somaCustos(kit: Kit): string | null {
  let casas = 0;
  for (const c of kit.composicao) {
    if (c.custo == null) return null;
    casas = Math.max(casas, (c.custo.split(".")[1] ?? "").length);
  }
  let total = 0n;
  for (const c of kit.composicao) {
    const [ip, fp = ""] = c.custo!.replace("-", "").split(".");
    const n = BigInt(ip + fp.padEnd(casas, "0"));
    total += c.custo!.startsWith("-") ? -n : n;
  }
  const neg = total < 0n;
  const abs = (neg ? -total : total).toString().padStart(casas + 1, "0");
  return (neg ? "-" : "") + (casas ? `${abs.slice(0, -casas)}.${abs.slice(-casas)}` : abs);
}

