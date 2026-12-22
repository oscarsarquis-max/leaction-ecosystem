/**
 * FICHA — ficha técnica (telas aprovadas em 15/12/2026, canvas "Recipes: telas da ficha técnica").
 * Só leitura: tudo vem de GET /fichas e /fichas/{id}, montados sobre a versão publicada.
 * Os números chegam em texto decimal e só se arredondam aqui, na hora de mostrar (lib/decimal).
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { useGestao } from "../contexto";
import {
  carregarFicha,
  carregarFichas,
  textoDoErro,
  type FichaPreco,
  type FichaResumo,
  type FichaTecnica,
} from "../lib/api";
import { dataBr } from "../lib/format";
import { arredondar, fator, gramas, pct, pct1, reais, valorRegra } from "../lib/decimal";
import { registrarEvento } from "../lib/rastreio";
import { Button } from "../shell/Button";
import { MarcaImpressao } from "../shell/Marca";
import { PageHeader } from "../shell/PageHeader";
import "./fluxo.css";
import "./ficha.css";
import { usePanificacao } from "../lib/segmento";

type Filtro = "todas" | "venda" | "preparo";

const ORIGEM: Record<string, string> = { geral: "geral", familia: "da família", produto: "do produto" };

function regraTexto(preco: FichaPreco): string {
  if (!preco.regra) return "sem regra";
  const valor = valorRegra(preco.regra.valor);
  const regra = preco.regra.tipo === "markup" ? `Markup ${valor}` : `Margem ${valor} %`;
  return preco.origem ? `${regra} · ${ORIGEM[preco.origem] ?? preco.origem}` : regra;
}

function custoDaLista(f: FichaResumo): string {
  if (!f.custo_unidade) return "—";
  return f.unidade_custo === "kg" ? `${reais(f.custo_unidade)} por kg` : reais(f.custo_unidade);
}

function rendimentoDaLista(f: FichaResumo): string {
  if (f.rendimento.pecas != null) return `${f.rendimento.pecas} ${f.rendimento.pecas === 1 ? "porção" : "porções"}`;
  return gramas(f.rendimento.gramas);
}

// ---------------------------------------------------------------- lista

export function Fichas() {
  const { navegar } = useGestao();
  const [fichas, setFichas] = useState<FichaResumo[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<Filtro>("todas");
  const [busca, setBusca] = useState("");

  useEffect(() => {
    carregarFichas()
      .then(setFichas)
      .catch((falha) => setErro(textoDoErro(falha)));
  }, []);

  const contagem = useMemo(() => {
    const lista = fichas ?? [];
    return {
      todas: lista.length,
      venda: lista.filter((f) => f.tipo === "venda").length,
      preparo: lista.filter((f) => f.tipo === "preparo").length,
    };
  }, [fichas]);

  const visiveis = useMemo(() => {
    const termo = busca.trim().toLocaleLowerCase("pt-BR");
    return (fichas ?? []).filter(
      (f) => (filtro === "todas" || f.tipo === filtro) && (!termo || f.nome.toLocaleLowerCase("pt-BR").includes(termo)),
    );
  }, [fichas, filtro, busca]);

  const chips: { id: Filtro; rotulo: string }[] = [
    { id: "todas", rotulo: `Todas (${contagem.todas})` },
    { id: "venda", rotulo: `Produtos de venda (${contagem.venda})` },
    { id: "preparo", rotulo: `Preparos da casa (${contagem.preparo})` },
  ];

  return (
    <div className="ficha">
      <PageHeader
        title="Ficha técnica"
        description="Uma ficha por produto com receita publicada: ingredientes, rendimento, custos, preços e modo de preparo, pronta para imprimir."
      />
      {erro ? <p role="alert" className="form-erro">{erro}</p> : null}
      {!fichas && !erro ? <p className="fluxo-estado">Carregando as fichas.</p> : null}
      {fichas && fichas.length === 0 ? (
        <div className="ficha-vazia">
          <p>Nenhuma receita publicada ainda. Publique uma receita e a ficha dela aparece aqui.</p>
          <Button onClick={() => navegar("/receitas")}>Ir para Receitas</Button>
        </div>
      ) : null}
      {fichas && fichas.length > 0 ? (
        <>
          <div className="ficha-filtros">
            <div className="gestao-chips" role="group" aria-label="Filtrar por tipo">
              {chips.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  className={filtro === c.id ? "chip-filtro on" : "chip-filtro"}
                  aria-pressed={filtro === c.id}
                  onClick={() => setFiltro(c.id)}
                >
                  {c.rotulo}
                </button>
              ))}
            </div>
            <label className="ficha-busca">
              Buscar
              <input type="search" value={busca} placeholder="Nome do produto" onChange={(e) => setBusca(e.target.value)} />
            </label>
          </div>
          <div className="ficha-caixa ficha-rolagem">
            <table className="ficha-tabela">
              <thead>
                <tr>
                  <th scope="col">Produto</th>
                  <th scope="col" className="esq">Família</th>
                  <th scope="col">Versão</th>
                  <th scope="col">Rendimento</th>
                  <th scope="col">Custo por porção</th>
                  <th scope="col">Preço Balcão</th>
                </tr>
              </thead>
              <tbody>
                {visiveis.map((f) => (
                  <tr key={f.produto_id}>
                    <td>
                      <a
                        href={`/ficha/${encodeURIComponent(f.produto_id)}`}
                        className="ficha-nome"
                        onClick={(e) => {
                          e.preventDefault();
                          navegar(`/ficha/${encodeURIComponent(f.produto_id)}`);
                        }}
                      >
                        {f.nome}
                      </a>
                      {f.tem_rascunho ? <span className="ficha-selo rascunho">Rascunho em edição</span> : null}
                    </td>
                    <td className="esq">{f.tipo === "preparo" ? "Preparo da casa" : (f.familia ?? "—")}</td>
                    <td>{f.versao}</td>
                    <td>{rendimentoDaLista(f)}</td>
                    <td>
                      {custoDaLista(f)}
                      {f.custo_parcial ? <span className="ficha-parcial">parcial</span> : null}
                    </td>
                    <td>{reais(f.preco_balcao)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {visiveis.length === 0 ? <p className="ficha-nota">Nenhuma ficha com esse filtro.</p> : null}
          </div>
          <p className="ficha-nota">
            A ficha mostra sempre a versão publicada. &quot;Rascunho em edição&quot; avisa que há mudanças ainda não publicadas.
            &quot;Parcial&quot; marca custo com ingrediente sem preço lançado.
          </p>
        </>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------- ficha de um produto

function Fatos({ ficha }: { ficha: FichaTecnica }) {
  const r = ficha.rendimento;
  const venda = ficha.produto.tipo === "venda";
  return (
    <div className="ficha-fatos">
      <div>
        <p>Rendimento</p>
        <p className="v">{r.pecas != null ? `${r.pecas} ${r.pecas === 1 ? "porção" : "porções"}` : gramas(r.gramas)}</p>
      </div>
      {venda ? (
        <div>
          <p>Peso final por porção</p>
          <p className="v">{gramas(r.peso_final_peca_g)}</p>
        </div>
      ) : (
        <div>
          <p>Peso total</p>
          <p className="v">{gramas(r.massa_total_g)}</p>
        </div>
      )}
      <div>
        <p>{venda ? "Custo por porção" : "Custo dos ingredientes"}</p>
        <p className="v">{venda ? reais(ficha.custos_unidade.total) : reais(ficha.totais.custo_ingredientes)}</p>
      </div>
      {venda ? (
        <div>
          <p>Preço Balcão praticado</p>
          <p className="v">{reais(ficha.precos.balcao?.praticado)}</p>
        </div>
      ) : null}
    </div>
  );
}

function TabelaIngredientes({ ficha, comCusto }: { ficha: FichaTecnica; comCusto: boolean }) {
  const panificacao = usePanificacao();
  return (
    <table className="ficha-tabela">
      <thead>
        <tr>
          <th scope="col">Ingrediente</th>
          <th scope="col">Unid.</th>
          <th scope="col">Peso bruto</th>
          <th scope="col">Fator de correção</th>
          <th scope="col">Peso líquido</th>
          {panificacao ? <th scope="col">% do padeiro</th> : null}
          {comCusto ? <th scope="col">Custo por kg</th> : null}
          {comCusto ? <th scope="col">Custo</th> : null}
        </tr>
      </thead>
      <tbody>
        {ficha.linhas.map((l, i) => (
          <tr key={`${l.ingrediente_id ?? l.nome}-${i}`}>
            <td>
              {l.nome}
              {l.preparo_da_casa ? <span className="ficha-sub">preparo da casa</span> : null}
            </td>
            <td>{l.unidade}</td>
            <td>{gramas(l.peso_bruto).replace(" g", "")}</td>
            <td>{fator(l.fator_correcao)}</td>
            <td>{gramas(l.peso_liquido).replace(" g", "")}</td>
            {panificacao ? <td>{pct1(l.percentual_padeiro)}</td> : null}
            {comCusto ? <td>{reais(l.custo_kg)}</td> : null}
            {comCusto ? <td>{l.sem_custo ? <span className="ficha-parcial">sem custo</span> : reais(l.custo)}</td> : null}
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr>
          <td>Total</td>
          <td />
          <td>{gramas(ficha.totais.peso_bruto).replace(" g", "")}</td>
          <td />
          <td>{gramas(ficha.totais.peso_liquido).replace(" g", "")}</td>
          {panificacao ? <td /> : null}
          {comCusto ? <td /> : null}
          {comCusto ? (
            <td>
              {reais(ficha.totais.custo_ingredientes)}
              {ficha.totais.custo_parcial ? <span className="ficha-selo parcial">Custo parcial</span> : null}
            </td>
          ) : null}
        </tr>
      </tfoot>
    </table>
  );
}

function Rendimento({ ficha }: { ficha: FichaTecnica }) {
  const r = ficha.rendimento;
  if (r.pecas == null) {
    return (
      <dl className="ficha-dl">
        <dt>Peso total</dt>
        <dd>{gramas(r.massa_total_g)}</dd>
        <dt className="tot">Rendimento</dt>
        <dd className="tot">{gramas(r.gramas)}</dd>
      </dl>
    );
  }
  return (
    <dl className="ficha-dl">
      <dt>Peso total</dt>
      <dd>{gramas(r.massa_total_g)}</dd>
      <dt>Perda de processo ({pct(r.perda_processo_pct).replace(",0 %", " %")})</dt>
      <dd>{gramas(r.perda_processo_g)}</dd>
      <dt>Peso para porcionar</dt>
      <dd>{gramas(r.massa_dividir_g)}</dd>
      <dt>Porções</dt>
      <dd>
        {r.pecas} de {gramas(r.massa_peca_g)}
      </dd>
      {r.sobra_g && !r.sobra_g.startsWith("-") && arredondar(r.sobra_g, 1) !== "0.0" ? (
        <>
          <dt>Sobra</dt>
          <dd>{gramas(r.sobra_g)}</dd>
        </>
      ) : null}
      <dt>Perda de cocção ({pct(r.perda_coccao_pct).replace(",0 %", " %")})</dt>
      <dd>{perdaCoccaoPorPeca(r.massa_peca_g, r.peso_final_peca_g)}</dd>
      <dt className="tot">Peso final por porção</dt>
      <dd className="tot">{gramas(r.peso_final_peca_g)}</dd>
    </dl>
  );
}

/** Diferença entre a peça crua e a final, em texto decimal (sem ponto flutuante). */
function perdaCoccaoPorPeca(crua: string | null, final: string | null): string {
  if (!crua || !final) return "—";
  const casas = Math.max((crua.split(".")[1] ?? "").length, (final.split(".")[1] ?? "").length);
  const escala = (t: string) => BigInt(t.replace(".", "") + "0".repeat(casas - (t.split(".")[1] ?? "").length));
  const d = escala(crua) - escala(final);
  const neg = d < 0n;
  const abs = (neg ? -d : d).toString().padStart(casas + 1, "0");
  const txt = casas ? `${abs.slice(0, -casas)}.${abs.slice(-casas)}` : abs;
  return `${gramas((neg ? "-" : "") + txt)} por porção`;
}

function Custos({ ficha }: { ficha: FichaTecnica }) {
  const c = ficha.custos_unidade;
  return (
    <>
      <dl className="ficha-dl">
        <dt>Ingredientes</dt>
        <dd>{reais(c.ingredientes)}</dd>
        <dt>
          Custo fixo rateado{c.fixo_por_kg ? <span className="ficha-sub"> ({reais(c.fixo_por_kg)} por kg produzido)</span> : null}
        </dt>
        <dd>{reais(c.fixo_rateado)}</dd>
        <dt>Embalagem</dt>
        <dd>{reais(c.embalagem)}</dd>
        <dt>Outros custos</dt>
        <dd>{reais(c.outros)}</dd>
        <dt className="tot">Custo total</dt>
        <dd className="tot">{reais(c.total)}</dd>
      </dl>
      <p className="ficha-nota">O total soma os valores antes de arredondar.</p>
    </>
  );
}

function Precos({ ficha }: { ficha: FichaTecnica }) {
  const { navegar } = useGestao();
  const b = ficha.precos.balcao;
  const rv = ficha.precos.revenda;
  return (
    <div className="ficha-precos">
      <div>
        <h3>Balcão</h3>
        {b ? (
          <dl className="ficha-dl">
            <dt>Regra</dt>
            <dd>{regraTexto(b)}</dd>
            <dt>Preço sugerido</dt>
            <dd>{reais(b.sugerido)}</dd>
            <dt>
              Preço praticado
              {b.praticado_origem === "loja" ? <span className="ficha-sub"> (lido da Loja)</span> : null}
            </dt>
            <dd>{reais(b.praticado)}</dd>
            <dt>Resultado por porção</dt>
            <dd>{reais(b.resultado)}</dd>
            <dt className="tot">Margem real</dt>
            <dd className="tot">{pct(b.margem_real)}</dd>
          </dl>
        ) : (
          <p className="ficha-nota">Sem preço de balcão.</p>
        )}
      </div>
      <div className="ficha-revenda">
        <h3>Revenda</h3>
        {rv ? (
          <dl className="ficha-dl">
            <dt>Regra</dt>
            <dd>{regraTexto(rv)}</dd>
            <dt>Preço sugerido</dt>
            <dd>{reais(rv.sugerido)}</dd>
            <dt>Preço praticado</dt>
            <dd>{reais(rv.praticado)}</dd>
            <dt>Resultado por porção</dt>
            <dd>{reais(rv.resultado)}</dd>
            <dt className="tot">Margem real</dt>
            <dd className="tot">{pct(rv.margem_real)}</dd>
          </dl>
        ) : (
          <>
            <p>Este produto ainda não tem regra de revenda. Defina um markup ou uma margem para o produto, a família ou a casa toda.</p>
            <Button onClick={() => navegar("/gestao/custos")}>Definir regra de revenda</Button>
          </>
        )}
      </div>
    </div>
  );
}

function Escala({ ficha, aoPedir, ocupado }: { ficha: FichaTecnica; aoPedir: (valor: string) => void; ocupado: boolean }) {
  const porPeca = ficha.rendimento.pecas != null;
  const inicial = ficha.escala
    ? String(ficha.escala.pedido.pecas ?? ficha.escala.pedido.massa_g ?? "")
    : porPeca
      ? String(ficha.rendimento.pecas)
      : "";
  const [valor, setValor] = useState(inicial);
  const e = ficha.escala;
  const base = porPeca ? `Hoje (${ficha.rendimento.pecas} ${ficha.rendimento.pecas === 1 ? "peça" : "peças"})` : "Hoje";
  const alvo = e ? (porPeca ? `Para ${e.pedido.pecas} peças` : `Para ${gramas(e.pedido.massa_g ?? null)}`) : "";
  return (
    <section className="ficha-caixa" aria-labelledby="ficha-escala">
      <div className="ficha-escala-topo">
        <div>
          <h2 id="ficha-escala">Variação de porções</h2>
          <p className="ficha-nota">Veja as quantidades para outra produção. Nada é gravado: a receita publicada não muda.</p>
        </div>
        <form
          className="ficha-escala-form"
          onSubmit={(ev) => {
            ev.preventDefault();
            aoPedir(valor.trim().replace(",", "."));
          }}
        >
          <label>
            Quero produzir
            <input
              type="text"
              inputMode={porPeca ? "numeric" : "decimal"}
              value={valor}
              onChange={(ev) => setValor(ev.target.value)}
              aria-describedby="ficha-escala-un"
            />
          </label>
          <span id="ficha-escala-un">{porPeca ? "porções" : "g no total"}</span>
          <Button type="submit" disabled={ocupado}>
            Calcular
          </Button>
        </form>
      </div>
      {e ? (
        <div className="ficha-rolagem">
          <table className="ficha-tabela">
            <thead>
              <tr>
                <th scope="col">Ingrediente</th>
                <th scope="col">{base}</th>
                <th scope="col">{alvo}</th>
              </tr>
            </thead>
            <tbody>
              {ficha.linhas.map((l, i) => (
                <tr key={`${l.ingrediente_id ?? l.nome}-${i}`}>
                  <td>{l.nome}</td>
                  <td>{gramas(l.peso_liquido)}</td>
                  <td className="forte">{gramas(e.linhas[i]?.peso_liquido ?? null)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <td>Peso total</td>
                <td>{gramas(ficha.rendimento.massa_total_g)}</td>
                <td>{gramas(e.massa_total_g)}</td>
              </tr>
              <tr>
                <td>Custo dos ingredientes</td>
                <td>{reais(ficha.totais.custo_ingredientes)}</td>
                <td>{reais(e.custo_ingredientes)}</td>
              </tr>
              {porPeca ? (
                <tr>
                  <td>Custo por porção</td>
                  <td>{reais(ficha.custos_unidade.total)}</td>
                  <td>{reais(e.custo_unidade)}</td>
                </tr>
              ) : null}
            </tfoot>
          </table>
        </div>
      ) : (
        <p className="ficha-nota">Digite a quantidade e toque em Calcular.</p>
      )}
      {e && e.modo === "producao" ? (
        <p className="ficha-nota">O peso total sai da mesma conta da Produção: porções × peso cru, mais a perda de processo.</p>
      ) : null}
    </section>
  );
}

function linkImpressao(produtoId: string, tipo: "resumida" | "completa", escala: FichaTecnica["escala"]): string {
  const q = new URLSearchParams({ produto: produtoId, tipo });
  if (escala?.pedido.pecas != null) q.set("pecas", String(escala.pedido.pecas));
  if (escala?.pedido.massa_g != null) q.set("massa_g", escala.pedido.massa_g);
  return `/ficha/imprimir?${q.toString()}`;
}

export function FichaProduto({ produtoId }: { produtoId: string }) {
  const panificacao = usePanificacao();
  const { navegar, definirTitulo, pode } = useGestao();
  const [ficha, setFicha] = useState<FichaTecnica | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [erroEscala, setErroEscala] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const pedido = useRef(0);

  useEffect(() => {
    let ativo = true;
    carregarFicha(produtoId)
      .then((f) => {
        if (!ativo) return;
        setFicha(f);
        definirTitulo?.(f.produto.nome);
      })
      .catch((falha) => ativo && setErro(textoDoErro(falha)));
    return () => {
      ativo = false;
      definirTitulo?.(null);
    };
  }, [produtoId, definirTitulo]);

  async function escalar(valor: string) {
    if (!ficha) return;
    const porPeca = ficha.rendimento.pecas != null;
    const valido = porPeca ? /^[1-9]\d{0,5}$/.test(valor) : /^\d{1,7}(?:\.\d{1,3})?$/.test(valor) && Number(valor) > 0;
    if (!valido) {
      setErroEscala(porPeca ? "Digite um número inteiro de porções, maior que zero." : "Digite o peso total em gramas, maior que zero.");
      return;
    }
    setErroEscala(null);
    setOcupado(true);
    const meu = ++pedido.current;
    try {
      const nova = await carregarFicha(produtoId, porPeca ? { pecas: Number(valor) } : { massaG: valor });
      if (meu === pedido.current) setFicha(nova);
    } catch (falha) {
      if (meu === pedido.current) setErroEscala(textoDoErro(falha));
    } finally {
      if (meu === pedido.current) setOcupado(false);
    }
  }

  if (erro) {
    return (
      <div className="ficha">
        <p role="alert" className="form-erro">{erro}</p>
        <Button onClick={() => navegar("/ficha")}>Voltar às fichas</Button>
      </div>
    );
  }
  if (!ficha) return <p className="fluxo-estado">Carregando a ficha.</p>;

  const ehKit = Boolean(ficha.composicao?.length);
  const venda = ficha.produto.tipo === "venda" || ehKit;
  const verCustos = pode("ver_estoque");
  const linha = [
    ficha.produto.tipo === "preparo" ? "Preparo da casa" : ficha.produto.familia ? `Família ${ficha.produto.familia}` : null,
    `versão ${ficha.versao.numero}, publicada em ${dataBr(ficha.versao.publicada_em)}`,
    ficha.ultimo_custo_em ? `último custo lançado em ${dataBr(ficha.ultimo_custo_em)}` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <div className="ficha">
      <PageHeader
        title={ficha.produto.nome}
        description={linha}
        actions={
          <div className="ficha-acoes">
            <Button onClick={() => navegar(`/receitas/${encodeURIComponent(ficha.produto.id)}`)}>Editar receita</Button>
            <Button onClick={() => navegar(linkImpressao(ficha.produto.id, "resumida", ficha.escala))}>Imprimir resumida</Button>
            {verCustos ? (
              <Button variant="primary" onClick={() => navegar(linkImpressao(ficha.produto.id, "completa", ficha.escala))}>
                Imprimir completa
              </Button>
            ) : null}
          </div>
        }
      />
      {ficha.versao.tem_rascunho ? (
        <p className="ficha-aviso" role="status">
          Esta receita tem um rascunho ainda não publicado. A ficha mostra a versão publicada.
        </p>
      ) : null}
      <Fatos ficha={ficha} />

      {ficha.composicao && ficha.composicao.length ? (
        <section className="ficha-caixa" aria-labelledby="ficha-kit">
          <h2 id="ficha-kit">Composição do kit</h2>
          <div className="ficha-rolagem">
            <table className="ficha-tabela">
              <thead>
                <tr>
                  <th scope="col">Item</th>
                  <th scope="col">Quantidade</th>
                  {verCustos ? <th scope="col">Custo un.</th> : null}
                  {verCustos ? <th scope="col">Custo</th> : null}
                </tr>
              </thead>
              <tbody>
                {ficha.composicao.map((c) => (
                  <tr key={c.item_id}>
                    <td>{c.nome}</td>
                    <td>{c.quantidade.replace(".", ",")}</td>
                    {verCustos ? <td>{reais(c.custo_unidade)}</td> : null}
                    {verCustos ? <td>{reais(c.custo)}</td> : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
      {ficha.linhas.length ? (
      <section className="ficha-caixa" aria-labelledby="ficha-ing">
        <div className="ficha-cab">
          <h2 id="ficha-ing">Ingredientes</h2>
          {ficha.hidratacao.total ? (
            <p>
              Hidratação <strong>{pct(ficha.hidratacao.total)}</strong>
              {ficha.hidratacao.so_agua ? ` · só água ${pct(ficha.hidratacao.so_agua)}` : null}
            </p>
          ) : null}
        </div>
        <div className="ficha-rolagem">
          <TabelaIngredientes ficha={ficha} comCusto={verCustos} />
        </div>
        <p className="ficha-nota">
          {panificacao ? "O peso líquido é o que entra na receita e é a base da hidratação e do % do padeiro." : "O peso líquido é o que entra na receita."} O custo usa o peso bruto, que é o que se compra.
        </p>
      </section>
      ) : null}

      <div className="ficha-duas">
        {ehKit ? null : (
          <section className="ficha-caixa" aria-labelledby="ficha-rend">
            <h2 id="ficha-rend">Rendimento</h2>
            <Rendimento ficha={ficha} />
          </section>
        )}
        {verCustos && venda ? (
          <section className="ficha-caixa" aria-labelledby="ficha-custo">
            <h2 id="ficha-custo">Custo por porção</h2>
            <Custos ficha={ficha} />
          </section>
        ) : null}
      </div>

      {verCustos && venda ? (
        <section className="ficha-caixa" aria-labelledby="ficha-precos">
          <h2 id="ficha-precos">Preços</h2>
          <Precos ficha={ficha} />
        </section>
      ) : null}

      {ehKit ? null : <Escala key={ficha.produto.id} ficha={ficha} aoPedir={(v) => void escalar(v)} ocupado={ocupado} />}
      {erroEscala ? <p role="alert" className="form-erro">{erroEscala}</p> : null}

      <section className="ficha-caixa" aria-labelledby="ficha-modo">
        <h2 id="ficha-modo">Modo de preparo</h2>
        {ficha.modo_de_preparo.length ? (
          <ol className="ficha-modo">
            {ficha.modo_de_preparo.map((passo, i) => (
              <li key={i}>{passo}</li>
            ))}
          </ol>
        ) : (
          <p className="ficha-nota">A receita ainda não tem modo de fazer. Escreva na aba Modo de fazer da receita.</p>
        )}
      </section>
    </div>
  );
}

// ---------------------------------------------------------------- impressão

export function FichaImpressao() {
  const { search, navegar, sessao, pode } = useGestao();
  const params = new URLSearchParams(search);
  const produtoId = params.get("produto") ?? "";
  const pedida = params.get("tipo") === "completa" ? "completa" : "resumida";
  const tipo = pedida === "completa" && pode("ver_estoque") ? "completa" : "resumida";
  const pecas = params.get("pecas");
  const massaG = params.get("massa_g");
  const [ficha, setFicha] = useState<FichaTecnica | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [agora] = useState(() => new Date());

  useEffect(() => {
    if (!produtoId) return;
    const escala = pecas ? { pecas: Number(pecas) } : massaG ? { massaG } : undefined;
    carregarFicha(produtoId, escala)
      .then(setFicha)
      .catch((falha) => setErro(textoDoErro(falha)));
  }, [produtoId, pecas, massaG]);

  const impressa = `${agora.toLocaleDateString("pt-BR")}, ${agora.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}`;

  return (
    <div className="gestao-frame">
      <main className="ficha-impressao">
        <div className="comanda-barra no-print">
          <Button onClick={() => navegar(`/ficha/${encodeURIComponent(produtoId)}`)}>Voltar à ficha</Button>
          <Button
            variant="primary"
            disabled={!ficha}
            onClick={() => {
              registrarEvento("ficha_imprimir");
              window.print();
            }}
          >
            Imprimir
          </Button>
        </div>
        {erro ? <p role="alert" className="form-erro no-print">{erro}</p> : null}
        {!ficha && !erro ? <p className="fluxo-estado no-print">Carregando a ficha.</p> : null}
        {ficha ? <Folha ficha={ficha} tipo={tipo} organizacao={sessao.organizacao?.nome ?? ""} impressa={impressa} /> : null}
      </main>
    </div>
  );
}

function Folha({
  ficha,
  tipo,
  organizacao,
  impressa,
}: {
  ficha: FichaTecnica;
  tipo: "resumida" | "completa";
  organizacao: string;
  impressa: string;
}) {
  const panificacao = usePanificacao();
  const completa = tipo === "completa";
  const e = ficha.escala;
  const r = ficha.rendimento;
  const venda = ficha.produto.tipo === "venda";
  // Com escala, a folha mostra as quantidades da produção pedida; sem ela, a receita publicada.
  const linhas = ficha.linhas.map((l, i) => ({
    ...l,
    peso_bruto: e?.linhas[i]?.peso_bruto ?? l.peso_bruto,
    peso_liquido: e?.linhas[i]?.peso_liquido ?? l.peso_liquido,
    custo: e ? (e.linhas[i]?.custo ?? null) : l.custo,
  }));
  const massaTotal = e?.massa_total_g ?? r.massa_total_g;
  const escalaTexto = e
    ? e.pedido.pecas != null
      ? `Escala: ${e.pedido.pecas} porções`
      : `Escala: ${gramas(e.pedido.massa_g ?? null)} no total`
    : "Escala: receita publicada";
  const b = ficha.precos.balcao;
  const rv = ficha.precos.revenda;
  return (
    <article className={`ficha-folha ${tipo}`}>
      <header className="ficha-folha-topo">
        <div>
          <MarcaImpressao altura={52} />
          <p>
            {organizacao} · Ficha técnica {tipo}
          </p>
          <h1>{ficha.produto.nome}</h1>
          <p>
            {venda && ficha.produto.familia ? `Família ${ficha.produto.familia} · ` : ""}versão {ficha.versao.numero}, publicada em{" "}
            {dataBr(ficha.versao.publicada_em)}
          </p>
        </div>
        <div className="dir">
          <p>Impressa em {impressa}</p>
          <p>{escalaTexto}</p>
        </div>
      </header>
      <div className="ficha-folha-fatos">
        <div>
          <p>Rendimento</p>
          <p className="v">{e?.pedido.pecas != null ? `${e.pedido.pecas} porções` : r.pecas != null ? `${r.pecas} porções` : gramas(r.gramas)}</p>
        </div>
        <div>
          <p>Peso total</p>
          <p className="v">{gramas(massaTotal)}</p>
        </div>
        {r.pecas != null ? (
          <>
            <div>
              <p>Porção crua</p>
              <p className="v">{gramas(r.massa_peca_g)}</p>
            </div>
            <div>
              <p>Peso final</p>
              <p className="v">{gramas(r.peso_final_peca_g)}</p>
            </div>
          </>
        ) : null}
      </div>
      <section>
        <h2>Ingredientes</h2>
        <table className="ficha-folha-tabela">
          <thead>
            <tr>
              <th scope="col">Ingrediente</th>
              <th scope="col">{completa ? "Bruto" : "Peso bruto"}</th>
              <th scope="col">Fator</th>
              <th scope="col">{completa ? "Líquido" : "Peso líquido"}</th>
              {panificacao ? <th scope="col">{completa ? "% pad." : "% do padeiro"}</th> : null}
              {completa ? <th scope="col">R$ por kg</th> : null}
              {completa ? <th scope="col">Custo</th> : null}
            </tr>
          </thead>
          <tbody>
            {linhas.map((l, i) => (
              <tr key={`${l.ingrediente_id ?? l.nome}-${i}`}>
                <td>{l.nome}</td>
                <td>{gramas(l.peso_bruto)}</td>
                <td>{fator(l.fator_correcao)}</td>
                <td>{gramas(l.peso_liquido)}</td>
                {panificacao ? <td>{pct1(l.percentual_padeiro)}</td> : null}
                {completa ? <td>{l.custo_kg ? reais(l.custo_kg).replace("R$ ", "") : "—"}</td> : null}
                {completa ? <td>{l.sem_custo ? "sem custo" : l.custo ? reais(l.custo).replace("R$ ", "") : "—"}</td> : null}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <td>Total</td>
              <td>{gramas(e ? massaTotal : ficha.totais.peso_bruto)}</td>
              <td />
              <td>{gramas(e ? massaTotal : ficha.totais.peso_liquido)}</td>
              {panificacao ? <td /> : null}
              {completa ? <td /> : null}
              {completa ? <td>{reais(e ? e.custo_ingredientes : ficha.totais.custo_ingredientes)}</td> : null}
            </tr>
          </tfoot>
        </table>
        <p className="ficha-folha-linha">
          {[
            ficha.hidratacao.total
              ? `Hidratação ${pct(ficha.hidratacao.total)}${ficha.hidratacao.so_agua ? ` (só água ${pct(ficha.hidratacao.so_agua)})` : ""}`
              : null,
            r.perda_processo_pct ? `perda de processo ${pct(r.perda_processo_pct).replace(",0 %", " %")}` : null,
            r.perda_coccao_pct ? `perda de cocção ${pct(r.perda_coccao_pct).replace(",0 %", " %")}` : null,
            completa && ficha.totais.custo_parcial ? "custo parcial" : null,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </section>
      {completa && venda ? (
        <div className="ficha-folha-duas">
          <section>
            <h2>Custo por porção</h2>
            <table className="ficha-folha-tabela">
              <tbody>
                <tr>
                  <td>Ingredientes</td>
                  <td>{reais(ficha.custos_unidade.ingredientes)}</td>
                </tr>
                <tr>
                  <td>Custo fixo{ficha.custos_unidade.fixo_por_kg ? ` (${reais(ficha.custos_unidade.fixo_por_kg)} por kg)` : ""}</td>
                  <td>{reais(ficha.custos_unidade.fixo_rateado)}</td>
                </tr>
                <tr>
                  <td>Embalagem</td>
                  <td>{reais(ficha.custos_unidade.embalagem)}</td>
                </tr>
                <tr>
                  <td>Outros custos</td>
                  <td>{reais(ficha.custos_unidade.outros)}</td>
                </tr>
              </tbody>
              <tfoot>
                <tr>
                  <td>Custo total</td>
                  <td>{reais(ficha.custos_unidade.total)}</td>
                </tr>
              </tfoot>
            </table>
          </section>
          <section>
            <h2>Preços por porção</h2>
            <table className="ficha-folha-tabela">
              <thead>
                <tr>
                  <th scope="col">
                    <span className="sr-only">Item</span>
                  </th>
                  <th scope="col">Balcão</th>
                  <th scope="col">Revenda</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Regra</td>
                  <td>{b?.regra ? regraTexto({ ...b, origem: null }) : "sem regra"}</td>
                  <td>{rv?.regra ? regraTexto({ ...rv, origem: null }) : "sem regra"}</td>
                </tr>
                <tr>
                  <td>Sugerido</td>
                  <td>{reais(b?.sugerido)}</td>
                  <td>{reais(rv?.sugerido)}</td>
                </tr>
                <tr>
                  <td>Praticado</td>
                  <td>{reais(b?.praticado)}</td>
                  <td>{reais(rv?.praticado)}</td>
                </tr>
                <tr>
                  <td>Resultado</td>
                  <td>{reais(b?.resultado)}</td>
                  <td>{reais(rv?.resultado)}</td>
                </tr>
              </tbody>
              <tfoot>
                <tr>
                  <td>Margem real</td>
                  <td>{pct(b?.margem_real)}</td>
                  <td>{pct(rv?.margem_real)}</td>
                </tr>
              </tfoot>
            </table>
          </section>
        </div>
      ) : null}
      <section>
        <h2>Modo de preparo</h2>
        {ficha.modo_de_preparo.length ? (
          <ol className="ficha-folha-modo">
            {ficha.modo_de_preparo.map((passo, i) => (
              <li key={i}>{passo}</li>
            ))}
          </ol>
        ) : (
          <p>—</p>
        )}
      </section>
      {completa ? null : (
        <section className="ficha-folha-notas">
          <h2>Anotações da produção</h2>
          <div className="linhas" aria-hidden="true" />
        </section>
      )}
      <footer className="ficha-folha-rodape">
        <span>Recipo · Gestão de cozinha</span>
        <span>{completa ? "Contém custos e preços: uso interno" : "Sem valores em dinheiro: folha para a bancada"}</span>
      </footer>
    </article>
  );
}
