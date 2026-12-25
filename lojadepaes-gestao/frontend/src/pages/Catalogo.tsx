/**
 * RECIPO-12 — Produtos no menu novo (desenho aprovado em 25/12/2026).
 * Tudo é produto: feito em casa (com receita), revenda (comprado pronto) ou kit (junta produtos).
 * Feito em casa e revenda podem ser vendidos, virar ingrediente de outra receita, ou os dois.
 * Do produto feito em casa se chega aos ingredientes, à receita e à ficha técnica (abas da mesma página).
 * Nada novo é gravado: as telas e os endereços de antes continuam; números em texto decimal (lib/decimal).
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { useGestao } from "../contexto";
import {
  ApiError,
  carregarFicha,
  carregarItens,
  criarProduto,
  detalheProduto,
  enviarFoto,
  listarFamilias,
  listarProdutos,
  textoDoErro,
  type FamiliasLista,
  type FichaTecnica,
  type ItemResumo,
  type ProdutoDetalhe,
  type ProdutoEnvio,
  type ProdutoLinha,
} from "../lib/api";
import { casaBusca } from "../lib/buscaLista";
import { fator, margemPct, numero, reais } from "../lib/decimal";
import { usePanificacao } from "../lib/segmento";
import { selosDaReceita } from "../lib/situacaoReceita";
import { Button } from "../shell/Button";
import { Card } from "../shell/Card";
import { Modal } from "../shell/Modal";
import { CabecalhoContext, PageHeader } from "../shell/PageHeader";
import { StatusChip } from "../shell/StatusChip";
import { FichaProduto } from "./Ficha";
import { PainelKit } from "./Itens";
import { DialogoFamilias, FormProduto, PainelProduto } from "./Produtos";
import { EditorReceita } from "./Receitas";
import "./fluxo.css";
import "./ficha.css";
import "./cadastros.css";
import "./catalogo.css";

export type TipoProduto = "casa" | "revenda" | "kit";

export const TIPO_PRODUTO: Record<TipoProduto, { nome: string; explica: string }> = {
  casa: { nome: "Feito em casa", explica: "Tem receita: ingredientes, modo de preparo e ficha técnica." },
  revenda: { nome: "Revenda", explica: "Comprado pronto e vendido como chega. Liga a um item do estoque." },
  kit: { nome: "Kit", explica: "Junta outros produtos com quantidade. O custo é a soma deles." },
};

export type LinhaCatalogo = {
  id: string;
  nome: string;
  familia: string | null;
  tipo: TipoProduto;
  vendido: boolean;
  ingrediente: boolean;
  custo: ItemResumo["custo"];
  preco: string | null;
  produto: ProdutoLinha | null;
};

/** Junta a lista de produtos (tipo e uso) com a de itens (custo, preço e os kits). */
export function montarCatalogo(produtos: ProdutoLinha[], itens: ItemResumo[]): LinhaCatalogo[] {
  const porId = new Map(produtos.map((p) => [p.id, p]));
  const linhas: LinhaCatalogo[] = [];
  for (const item of itens) {
    if (item.tipo === "ingrediente") continue;
    const p = porId.get(item.id) ?? null;
    const tipo: TipoProduto = item.tipo === "kit" ? "kit" : item.tipo === "comprado" ? "revenda" : "casa";
    linhas.push({
      id: item.id,
      nome: item.nome,
      familia: p?.familia ?? null,
      tipo,
      vendido: tipo === "kit" ? true : p ? p.uso_venda : item.tipo !== "preparo",
      ingrediente: tipo === "kit" ? false : p ? p.uso_componente : item.tipo === "preparo",
      custo: item.custo,
      preco: item.preco_balcao,
      produto: p,
    });
  }
  return linhas;
}

export function usoTexto(l: Pick<LinhaCatalogo, "vendido" | "ingrediente">): string {
  if (l.vendido && l.ingrediente) return "Vendido e ingrediente";
  if (l.ingrediente) return "Ingrediente de outras receitas";
  return "Vendido";
}

const POR: Record<string, string> = { kg: "por kg", L: "por L", un: "por un", kit: "por kit" };

/** Padaria fala "por peça"; restaurante, "por porção" (RECIPO-10). */
function custoTexto(custo: ItemResumo["custo"], panificacao: boolean): string {
  if (!custo) return "—";
  const por = custo.por === "peca" ? (panificacao ? "por peça" : "por porção") : (POR[custo.por] ?? "");
  return `${reais(custo.valor)} ${por}`.trim();
}

/** A margem só faz sentido quando custo e preço são da mesma unidade (não para preparo por kg). */
function margemTexto(l: LinhaCatalogo): string {
  if (!l.preco || !l.custo || l.custo.por === "kg" || l.custo.por === "L") return "—";
  const m = margemPct(l.preco, l.custo.valor);
  return m == null ? "—" : `${numero(m, 0)} %`;
}

type Filtro = "todos" | TipoProduto;

type Aberto = { tipo: "revenda"; id: string } | { tipo: "kit"; id: string | null } | null;

export function Catalogo() {
  const { navegar, pode, atualizarFluxo } = useGestao();
  const panificacao = usePanificacao();
  const [linhas, setLinhas] = useState<LinhaCatalogo[] | null>(null);
  const [itens, setItens] = useState<ItemResumo[]>([]);
  const [familias, setFamilias] = useState<{ id: string; nome: string }[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<Filtro>("todos");
  const [busca, setBusca] = useState("");
  const [aberto, setAberto] = useState<Aberto>(null);
  const [novo, setNovo] = useState(false);
  const [familiasAberto, setFamiliasAberto] = useState(false);

  const recarregar = useCallback(() => {
    setErro(null);
    Promise.all([listarProdutos("todos"), carregarItens()])
      .then(([lista, todos]) => {
        setItens(todos);
        setFamilias(lista.familias);
        setLinhas(montarCatalogo(lista.produtos, todos));
      })
      .catch((falha) => {
        if (!(falha instanceof ApiError && falha.status === 401)) setErro(textoDoErro(falha, "Não foi possível carregar os produtos agora."));
      });
  }, []);
  useEffect(recarregar, [recarregar]);

  const contagem = useMemo(() => {
    const c: Record<Filtro, number> = { todos: linhas?.length ?? 0, casa: 0, revenda: 0, kit: 0 };
    for (const l of linhas ?? []) c[l.tipo] += 1;
    return c;
  }, [linhas]);

  const consulta = busca.trim();
  const visiveis = (linhas ?? []).filter((l) => (filtro === "todos" || l.tipo === filtro) && casaBusca(consulta, [l.nome, l.familia]));

  function abrir(l: LinhaCatalogo) {
    if (l.tipo === "casa") navegar(`/produtos/${encodeURIComponent(l.id)}`);
    else if (l.tipo === "kit") setAberto({ tipo: "kit", id: l.id });
    else setAberto({ tipo: "revenda", id: l.id });
  }

  const acoes = pode("lancar") ? (
    <div className="acoes-cabecalho">
      <Button variant="primary" onClick={() => setNovo(true)}>
        Novo produto
      </Button>
      <Button onClick={() => setFamiliasAberto(true)}>Famílias</Button>
    </div>
  ) : null;

  const FILTROS: [Filtro, string][] = [
    ["todos", "Todos"],
    ["casa", "Feito em casa"],
    ["revenda", "Revenda"],
    ["kit", "Kit"],
  ];

  return (
    <div className={aberto ? "itens com-painel" : "itens"}>
      <div className="itens-lista">
        <PageHeader title="Produtos" description="Tudo o que a casa faz, compra pronto ou monta em kit. Abra um produto para ver os ingredientes, a receita e a ficha técnica." actions={acoes} />
        {erro ? (
          <Card className="fluxo-vazio">
            <p role="alert">{erro}</p>
            <Button onClick={recarregar}>Tentar de novo</Button>
          </Card>
        ) : null}
        {!linhas && !erro ? <p className="fluxo-estado">Carregando os produtos.</p> : null}
        {linhas && linhas.length === 0 ? (
          <Card className="fluxo-vazio">
            <p>
              <strong>Nenhum produto ainda.</strong>
            </p>
            <p>Comece em “Novo produto”: escolha se ele é feito em casa, revenda ou kit.</p>
          </Card>
        ) : null}
        {linhas && linhas.length > 0 ? (
          <>
            <div className="ficha-filtros">
              <div className="gestao-chips" role="group" aria-label="Filtrar por tipo">
                {FILTROS.map(([valor, rotulo]) => (
                  <button key={valor} type="button" className={filtro === valor ? "chip-filtro on" : "chip-filtro"} aria-pressed={filtro === valor} onClick={() => setFiltro(valor)}>
                    {rotulo} ({contagem[valor]})
                  </button>
                ))}
              </div>
              <label className="ficha-busca">
                Buscar
                <input type="search" value={busca} placeholder="Nome ou família" onChange={(e) => setBusca(e.target.value)} />
              </label>
            </div>
            <div className="ficha-caixa ficha-rolagem">
              <table className="ficha-tabela cat-tabela" aria-label="Produtos">
                <thead>
                  <tr>
                    <th scope="col" className="esq">Produto</th>
                    <th scope="col" className="esq">Tipo</th>
                    <th scope="col" className="esq">Como é usado</th>
                    <th scope="col">Custo</th>
                    <th scope="col">Preço</th>
                    <th scope="col">Margem</th>
                  </tr>
                </thead>
                <tbody>
                  {visiveis.map((l) => {
                    const selos = l.tipo === "casa" && l.produto ? selosDaReceita(l.produto.receita).filter((s) => s.stage !== "ok") : [];
                    return (
                      <tr key={l.id}>
                        <td className="esq">
                          <button type="button" className="item-nome cat-nome" onClick={() => abrir(l)}>
                            {l.nome}
                          </button>
                          <span className="cat-sub">
                            {l.familia ?? "Sem família"}
                            {selos.map((s) => (
                              <StatusChip key={s.label} stage={s.stage} label={s.label} />
                            ))}
                          </span>
                        </td>
                        <td className="esq">
                          <span className={`cat-tipo t-${l.tipo}`}>{TIPO_PRODUTO[l.tipo].nome}</span>
                        </td>
                        <td className="esq sub">{usoTexto(l)}</td>
                        <td>{custoTexto(l.custo, panificacao)}</td>
                        <td>{l.preco ? reais(l.preco) : "—"}</td>
                        <td>{margemTexto(l)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {visiveis.length === 0 ? <p className="ficha-nota">Nenhum produto com esse filtro.</p> : null}
            </div>
            <p className="ficha-nota">
              Margem: quanto sobra do preço depois do custo total (ingredientes, custo fixo, embalagem e outros). Um produto que só vira ingrediente
              não tem preço; o custo dele aparece por kg.
            </p>
          </>
        ) : null}
      </div>

      {aberto?.tipo === "kit" ? (
        <PainelKit
          id={aberto.id}
          itens={itens}
          onFechar={() => setAberto(null)}
          onSalvo={(id) => {
            recarregar();
            if (id) setAberto({ tipo: "kit", id });
          }}
        />
      ) : null}
      {aberto?.tipo === "revenda" ? (
        <PainelProduto
          key={aberto.id}
          id={aberto.id}
          onFechar={() => setAberto(null)}
          aoMudar={() => {
            recarregar();
            atualizarFluxo();
          }}
          onAbrirIngrediente={(ingredienteId) => navegar(`/ingredientes?abrir=${ingredienteId}`)}
          onMontar={(produtoId) => navegar(`/produtos/${encodeURIComponent(produtoId)}?aba=receita`)}
        />
      ) : null}
      {novo ? (
        <NovoProduto
          familias={familias}
          onFechar={() => setNovo(false)}
          onKit={() => {
            setNovo(false);
            setAberto({ tipo: "kit", id: null });
          }}
          onCriado={(id, tipo) => {
            setNovo(false);
            atualizarFluxo();
            if (tipo === "casa") navegar(`/produtos/${encodeURIComponent(id)}?aba=receita`);
            else {
              recarregar();
              setAberto({ tipo: "revenda", id });
            }
          }}
        />
      ) : null}
      {familiasAberto ? (
        <DialogoFamilias
          onFechar={() => setFamiliasAberto(false)}
          aoMudar={() => {
            recarregar();
            void listarFamilias()
              .then((f: FamiliasLista) => setFamilias(f.familias))
              .catch(() => undefined);
          }}
        />
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------- novo produto: o tipo primeiro

export function NovoProduto({
  familias,
  onFechar,
  onKit,
  onCriado,
}: {
  familias: { id: string; nome: string }[];
  onFechar: () => void;
  onKit: () => void;
  onCriado: (id: string, tipo: TipoProduto) => void;
}) {
  const [tipo, setTipo] = useState<TipoProduto | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [parecidos, setParecidos] = useState<string[]>([]);
  const [aviso, setAviso] = useState<string | null>(null);

  async function cadastrar(corpo: ProdutoEnvio, confirmado: boolean, foto: File | null) {
    if (!tipo) return;
    setEnviando(true);
    setErro(null);
    try {
      const criado = await criarProduto({ ...corpo, confirmado_inexistente: confirmado });
      if (foto) {
        try {
          await enviarFoto(criado.id, foto, () => undefined);
        } catch (falha) {
          setAviso(`O produto entrou, mas a foto não: ${textoDoErro(falha)}`);
        }
      }
      onCriado(criado.id, tipo);
    } catch (falha) {
      setErro(textoDoErro(falha));
      const lista = falha instanceof ApiError ? (falha.detalhe as { parecidos?: { nome: string }[] } | null)?.parecidos : undefined;
      setParecidos(falha instanceof ApiError && falha.codigo === "produto_parecido" ? (lista ?? []).map((p) => p.nome) : []);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <Modal titulo={tipo ? `Novo produto: ${TIPO_PRODUTO[tipo].nome.toLowerCase()}` : "Novo produto"} onFechar={onFechar}>
      {!tipo ? (
        <div className="cat-tipos" role="group" aria-label="Que tipo de produto é?">
          <p className="cat-pergunta">Que tipo de produto é?</p>
          {(Object.keys(TIPO_PRODUTO) as TipoProduto[]).map((t) => (
            <button key={t} type="button" className={`cat-opcao t-${t}`} onClick={() => (t === "kit" ? onKit() : setTipo(t))}>
              <strong>{TIPO_PRODUTO[t].nome}</strong>
              <span>{TIPO_PRODUTO[t].explica}</span>
            </button>
          ))}
        </div>
      ) : (
        <>
          <p className="cat-voltar">
            <button type="button" className="cat-link" onClick={() => setTipo(null)}>
              Trocar o tipo
            </button>
            <span className="sub">{TIPO_PRODUTO[tipo].explica}</span>
          </p>
          {aviso ? <p role="alert" className="form-erro">{aviso}</p> : null}
          <FormProduto
            titulo="Novo produto"
            modalidadeFixa={tipo === "casa" ? "produzido" : "comprado"}
            tipoEscolhido
            inicial={{
              nome: "",
              modalidade: tipo === "casa" ? "produzido" : "comprado",
              uso_venda: true,
              uso_componente: false,
              cultura_viva: false,
              familia_id: null,
              unidade_venda: "un",
            }}
            familias={familias}
            enviando={enviando}
            erro={erro}
            parecidos={parecidos}
            onCancelar={onFechar}
            onEnviar={(corpo, confirmado, foto) => void cadastrar(corpo, confirmado, foto)}
          />
          <p className="ficha-nota">
            {tipo === "casa"
              ? "Depois de cadastrar, a página do produto abre na receita: ingredientes, rendimento e modo de preparo."
              : "Depois de cadastrar, ligue o produto ao item do estoque que ele é, se ainda não ligou."}
          </p>
        </>
      )}
    </Modal>
  );
}

// ---------------------------------------------------------------- página do produto feito em casa

export type AbaProduto = "ingredientes" | "receita" | "ficha";
const ABAS: [AbaProduto, string][] = [
  ["ingredientes", "Ingredientes"],
  ["receita", "Receita"],
  ["ficha", "Ficha técnica"],
];

export function abaDaUrl(search: string): AbaProduto {
  const v = new URLSearchParams(search).get("aba");
  return v === "receita" || v === "ficha" ? v : "ingredientes";
}

function descricaoDo(p: ProdutoDetalhe): string {
  const partes = [TIPO_PRODUTO[p.modalidade === "comprado" ? "revenda" : "casa"].nome, p.familia ?? "Sem família", usoTexto({ vendido: p.uso_venda, ingrediente: p.uso_componente })];
  return partes.join(" · ");
}

export function ProdutoPagina({ produtoId, abaFixa }: { produtoId: string; abaFixa?: AbaProduto }) {
  const { search, navegar, funcoes, atualizarFluxo, definirTitulo } = useGestao();
  const aba = abaFixa ?? abaDaUrl(search);
  const [produto, setProduto] = useState<ProdutoDetalhe | null>(null);
  const [falhou, setFalhou] = useState(false);
  const [cadastro, setCadastro] = useState(false);
  const temFicha = (funcoes ?? []).includes("ficha_tecnica");

  const carregar = useCallback(() => {
    setFalhou(false);
    detalheProduto(produtoId)
      .then(setProduto)
      .catch(() => setFalhou(true));
  }, [produtoId]);
  useEffect(carregar, [carregar]);
  // as telas de dentro limpam o título ao sair; a página põe de volta a cada troca de aba
  useEffect(() => {
    definirTitulo?.(produto?.nome ?? null);
  }, [produto?.nome, aba, definirTitulo]);
  useEffect(() => () => definirTitulo?.(null), [definirTitulo]);

  const irPara = (a: AbaProduto) => navegar(`/produtos/${encodeURIComponent(produtoId)}${a === "ingredientes" ? "" : `?aba=${a}`}`);

  const abas = (
    <div className="prod-abas" role="tablist" aria-label="Partes do produto">
      {ABAS.map(([id, nome]) => (
        <button key={id} type="button" role="tab" aria-selected={aba === id} className={aba === id ? "prod-aba on" : "prod-aba"} onClick={() => irPara(id)}>
          {nome}
        </button>
      ))}
    </div>
  );

  if (falhou) {
    return (
      <main className="fluxo-pagina">
        <Card className="fluxo-vazio">
          <p role="alert">Não foi possível abrir este produto.</p>
          <Button onClick={() => navegar("/produtos")}>Voltar para Produtos</Button>
        </Card>
      </main>
    );
  }
  if (!produto) return <p className="fluxo-estado">Carregando o produto.</p>;

  const publicada = Boolean(produto.receita?.publicada);
  const cabecalho = { titulo: produto.nome, descricao: descricaoDo(produto), abaixo: abas };

  return (
    <CabecalhoContext.Provider value={cabecalho}>
      {aba === "receita" ? <EditorReceita key={produtoId} produtoId={produtoId} /> : null}
      {aba === "ficha" && temFicha && publicada ? <FichaProduto key={produtoId} produtoId={produtoId} /> : null}
      {aba === "ficha" && !(temFicha && publicada) ? (
        <main className="fluxo-pagina">
          <PageHeader title={produto.nome} />
          <Card className="fluxo-vazio">
            <p>
              <strong>{temFicha ? "A ficha técnica sai da receita publicada." : "A ficha técnica não está ligada neste estabelecimento."}</strong>
            </p>
            {temFicha ? (
              <>
                <p>Monte e publique a receita: a ficha aparece aqui, com custos, preços e a impressão.</p>
                <Button variant="primary" onClick={() => irPara("receita")}>
                  Ir para a receita
                </Button>
              </>
            ) : null}
          </Card>
        </main>
      ) : null}
      {aba === "ingredientes" ? (
        <AbaIngredientes produto={produto} publicada={publicada} temFicha={temFicha} onReceita={() => irPara("receita")} onCadastro={() => setCadastro(true)} />
      ) : null}
      {cadastro ? (
        <PainelProduto
          id={produto.id}
          onFechar={() => setCadastro(false)}
          aoMudar={() => {
            carregar();
            atualizarFluxo();
          }}
          onAbrirIngrediente={(ingredienteId) => navegar(`/ingredientes?abrir=${ingredienteId}`)}
          onMontar={() => {
            setCadastro(false);
            irPara("receita");
          }}
        />
      ) : null}
    </CabecalhoContext.Provider>
  );
}

function AbaIngredientes({
  produto,
  publicada,
  temFicha,
  onReceita,
  onCadastro,
}: {
  produto: ProdutoDetalhe;
  publicada: boolean;
  temFicha: boolean;
  onReceita: () => void;
  onCadastro: () => void;
}) {
  const { navegar, pode } = useGestao();
  const [ficha, setFicha] = useState<FichaTecnica | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const verCustos = pode("ver_estoque");

  useEffect(() => {
    setFicha(null);
    setErro(null);
    if (!publicada || !temFicha) return;
    carregarFicha(produto.id)
      .then(setFicha)
      .catch((falha) => setErro(textoDoErro(falha)));
  }, [produto.id, publicada, temFicha]);

  const linhasRascunho = produto.receita?.linhas ?? [];
  const acoes = (
    <div className="ficha-acoes">
      <Button onClick={onCadastro}>Cadastro do produto</Button>
      {pode("lancar") ? (
        <Button variant="primary" onClick={onReceita}>
          {linhasRascunho.length || publicada ? "Editar ingredientes" : "Montar a receita"}
        </Button>
      ) : null}
    </div>
  );

  return (
    <main className="fluxo-pagina">
      <PageHeader title={produto.nome} actions={acoes} />
      {produto.receita && !publicada && linhasRascunho.length ? (
        <p className="ficha-aviso" role="status">
          A receita ainda é rascunho. Os ingredientes abaixo são do rascunho; custo e ficha aparecem depois de publicar.
        </p>
      ) : null}
      {erro ? <p role="alert" className="form-erro">{erro}</p> : null}

      {ficha ? (
        <section className="ficha-caixa" aria-label="Ingredientes da receita publicada">
          <div className="ficha-rolagem">
            <table className="ficha-tabela">
              <thead>
                <tr>
                  <th scope="col" className="esq">Ingrediente</th>
                  <th scope="col">Peso líquido</th>
                  <th scope="col">Fator de correção</th>
                  <th scope="col">Peso bruto</th>
                  {verCustos ? <th scope="col">Custo por kg ou L</th> : null}
                  {verCustos ? <th scope="col">Custo</th> : null}
                </tr>
              </thead>
              <tbody>
                {ficha.linhas.map((l, i) => (
                  <tr key={`${l.ingrediente_id ?? l.nome}-${i}`}>
                    <td className="esq">
                      {l.nome}
                      {l.preparo_da_casa ? <span className="ficha-sub">feito em casa</span> : null}
                    </td>
                    <td>
                      {numero(l.peso_liquido, 1)} {l.unidade}
                    </td>
                    <td>{fator(l.fator_correcao)}</td>
                    <td>
                      {numero(l.peso_bruto, 1)} {l.unidade}
                    </td>
                    {verCustos ? <td>{reais(l.custo_kg)}</td> : null}
                    {verCustos ? <td>{l.sem_custo ? <span className="ficha-parcial">sem custo</span> : reais(l.custo)}</td> : null}
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row" className="esq">
                    Total
                  </th>
                  <td>{numero(ficha.totais.peso_liquido, 1)} g</td>
                  <td />
                  <td>{numero(ficha.totais.peso_bruto, 1)} g</td>
                  {verCustos ? <td /> : null}
                  {verCustos ? (
                    <td>
                      {reais(ficha.totais.custo_ingredientes)}
                      {ficha.totais.custo_parcial ? <span className="ficha-parcial">custo parcial</span> : null}
                    </td>
                  ) : null}
                </tr>
              </tfoot>
            </table>
          </div>
        </section>
      ) : null}

      {!ficha && !erro && publicada && temFicha ? <p className="fluxo-estado">Carregando os ingredientes.</p> : null}

      {!ficha && (!publicada || !temFicha) && linhasRascunho.length ? (
        <section className="ficha-caixa" aria-label="Ingredientes da receita">
          <div className="ficha-rolagem">
            <table className="ficha-tabela">
              <thead>
                <tr>
                  <th scope="col" className="esq">Ingrediente</th>
                  <th scope="col">Quantidade</th>
                </tr>
              </thead>
              <tbody>
                {linhasRascunho.map((l) => (
                  <tr key={l.id}>
                    <td className="esq">
                      {l.nome}
                      {l.componente ? <span className="ficha-sub">feito em casa</span> : null}
                    </td>
                    <td>{l.quantidade == null ? "—" : `${numero(String(l.quantidade), 1)} ${l.unidade}`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {!linhasRascunho.length && !publicada ? (
        <Card className="fluxo-vazio">
          <p>
            <strong>Este produto ainda não tem ingredientes.</strong>
          </p>
          <p>Monte a receita: escolha os ingredientes, diga quanto rende e como se faz.</p>
        </Card>
      ) : null}

      {produto.uso_componente ? (
        <section className="ficha-caixa prod-usado" aria-labelledby="prod-usado-titulo">
          <h2 id="prod-usado-titulo">Ingrediente de outras receitas</h2>
          {produto.usado_em.length ? (
            <ul className="prod-usado-lista">
              {produto.usado_em.map((u) => (
                <li key={u.id}>
                  <button type="button" className="cat-link" onClick={() => navegar(`/produtos/${encodeURIComponent(u.id)}`)}>
                    {u.nome}
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="ficha-nota">Nenhuma receita usa este produto ainda. Ele aparece na busca de ingredientes de qualquer receita.</p>
          )}
        </section>
      ) : null}
    </main>
  );
}
