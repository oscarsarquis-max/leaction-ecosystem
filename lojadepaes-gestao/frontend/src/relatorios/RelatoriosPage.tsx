import { useCallback, useEffect, useMemo, useState } from "react";
import { useGestao } from "../contexto";
import { carregarResumo, carregarVendasDia, salvarVendasDia, textoDoErro } from "../lib/api";
import { reais } from "../lib/decimal";
import { dataCurta } from "../lib/format";
import { Button } from "../shell/Button";
import { Card } from "../shell/Card";
import { PageHeader } from "../shell/PageHeader";
import { SidePanel } from "../shell/SidePanel";
import { decimalDigitado, inteiro, paraCampo, quantidade, sinal } from "./formato";
import { ATALHOS, atalhoDe, intervaloDo, tituloPeriodo } from "./periodo";
import type { ResumoRelatorio, VendasDia } from "./tipos";
import "./relatorios.css";

function periodoDaUrl(search: string): { de?: string; ate?: string } {
  const q = new URLSearchParams(search);
  const de = q.get("de") ?? undefined;
  const ate = q.get("ate") ?? undefined;
  return de && ate ? { de, ate } : {};
}

function hora(iso: string): string {
  return new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}

/** Relatórios · Resumo do dia ou do período (RECIPO-REL-01). */
export function RelatoriosPage() {
  const { search, navegar, pode } = useGestao();
  const pedido = useMemo(() => periodoDaUrl(search), [search]);
  const [dados, setDados] = useState<ResumoRelatorio | null>(null);
  const [falha, setFalha] = useState<string | null>(null);
  const [de, setDe] = useState(pedido.de ?? "");
  const [ate, setAte] = useState(pedido.ate ?? "");
  const [vendas, setVendas] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    setFalha(null);
    try {
      const resposta = await carregarResumo(pedido.de, pedido.ate);
      setDados(resposta);
      setDe(resposta.de);
      setAte(resposta.ate);
    } catch (erro) {
      setFalha(textoDoErro(erro));
    }
  }, [pedido.de, pedido.ate]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  function ir(novoDe: string, novoAte: string) {
    navegar(`/relatorios/resumo?de=${novoDe}&ate=${novoAte}`);
  }

  const atalho = dados ? atalhoDe(dados.de, dados.ate, dados.hoje) : null;
  const umDia = dados ? dados.de === dados.ate : false;
  const podeLancarVendas = Boolean(dados?.vendas) && umDia && pode("lancar");

  return (
    <main className="fluxo-pagina rel-pagina">
      <PageHeader
        title="Relatórios"
        description="O que a cozinha fez no dia ou no período: produção, ingredientes gastos, vendas, compras e estoque."
        actions={dados ? <Button onClick={() => window.print()}>Baixar PDF</Button> : undefined}
      />

      <form
        className="rel-periodo"
        aria-label="Período"
        onSubmit={(e) => {
          e.preventDefault();
          if (de && ate) ir(de, ate);
        }}
      >
        <div role="group" aria-label="Período rápido" className="rel-atalhos">
          {ATALHOS.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={atalho === item.id}
              disabled={!dados}
              onClick={() => {
                if (!dados) return;
                const i = intervaloDo(item.id, dados.hoje);
                ir(i.de, i.ate);
              }}
            >
              {item.rotulo}
            </button>
          ))}
        </div>
        <div className="rel-datas">
          <label className="gestao-field"><span>De</span><input type="date" value={de} max={dados?.hoje} onChange={(e) => setDe(e.target.value)} /></label>
          <label className="gestao-field"><span>Até</span><input type="date" value={ate} max={dados?.hoje} onChange={(e) => setAte(e.target.value)} /></label>
          <Button type="submit" disabled={!de || !ate}>Ver</Button>
        </div>
      </form>

      {falha ? (
        <Card className="fluxo-vazio">
          <p role="alert">{falha}</p>
          <Button onClick={() => void carregar()}>Tentar de novo</Button>
        </Card>
      ) : null}
      {!dados && !falha ? <p className="fluxo-estado">Montando o relatório.</p> : null}

      {dados ? (
        <article className="rel-folha" aria-labelledby="rel-titulo">
          <header className="rel-cab">
            <div>
              <p className="rel-org">{dados.organizacao}</p>
              <h2 id="rel-titulo">Resumo de {tituloPeriodo(dados.de, dados.ate)}</h2>
              <p className="rel-sub">
                Gerado às {hora(dados.gerado_em)}
                {dados.dia_aberto ? " · o dia de hoje ainda está aberto, os números podem mudar" : ""}
              </p>
            </div>
          </header>

          <section className="rel-destaques" aria-label="Destaques">
            <div className="rel-destaque">
              <p className="rotulo">Produzido</p>
              <p className="valor">{inteiro(dados.destaques.produzido)} <span>de {inteiro(dados.destaques.planejado)} un</span></p>
              <p className="nota">
                {dados.destaques.ordens_pendentes === 0
                  ? `${dados.destaques.ordens_concluidas} ${dados.destaques.ordens_concluidas === 1 ? "ordem concluída" : "ordens concluídas"}`
                  : `${dados.destaques.ordens_pendentes} ${dados.destaques.ordens_pendentes === 1 ? "ordem sem concluir" : "ordens sem concluir"}`}
              </p>
            </div>
            <div className="rel-destaque">
              <p className="rotulo">Ingredientes gastos</p>
              <p className="valor">{reais(dados.destaques.custo_producao)}</p>
              <p className="nota">{dados.destaques.custo_parcial ? "parcial: há ingrediente sem custo" : "pela ficha das ordens concluídas"}</p>
            </div>
            <div className="rel-destaque">
              <p className="rotulo">Vendido</p>
              {dados.vendas === null ? (
                <p className="nota">As vendas não são lançadas no Recipo.</p>
              ) : dados.destaques.vendido === null ? (
                <>
                  <p className="valor vazio">Não lançado</p>
                  {podeLancarVendas ? <Button onClick={() => setVendas(dados.de)}>Lançar vendas do dia</Button> : <p className="nota">Lance as vendas abrindo um dia só.</p>}
                </>
              ) : (
                <>
                  <p className="valor">{reais(dados.destaques.vendido)}</p>
                  <p className="nota">
                    {umDia ? "lançado no fechamento do dia" : `${dados.vendas.dias_lancados} de ${dados.vendas.dias_no_periodo} dias lançados`}
                  </p>
                </>
              )}
            </div>
            <div className="rel-destaque">
              <p className="rotulo">Compras</p>
              <p className="valor">{reais(dados.destaques.compras)}</p>
              <p className="nota">{dados.compras.itens.length} {dados.compras.itens.length === 1 ? "entrada" : "entradas"}</p>
            </div>
          </section>

          {dados.avisos.length ? (
            <ul className="rel-avisos" aria-label="Avisos">
              {dados.avisos.map((aviso) => <li key={aviso}>{aviso}</li>)}
            </ul>
          ) : null}

          <section className="rel-secao" aria-labelledby="rel-producao">
            <div className="rel-secao-cab">
              <h3 id="rel-producao">Produção</h3>
              <p>O que ficou pronto nas ordens concluídas. O custo é o dos ingredientes pesados, dividido pelo que saiu.</p>
            </div>
            {dados.producao.itens.length === 0 ? (
              <p className="rel-vazio">Nenhuma ordem de produção no período.</p>
            ) : (
              <div className="rel-tabela">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Produto</th>
                      <th scope="col" className="num">Planejado</th>
                      <th scope="col" className="num">Produzido</th>
                      <th scope="col" className="num">Diferença</th>
                      <th scope="col" className="num">Ingredientes</th>
                      <th scope="col" className="num">Por unidade</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dados.producao.itens.map((item) => (
                      <tr key={item.produto_id}>
                        <th scope="row">{item.produto}</th>
                        <td className="num">{inteiro(item.planejado)}</td>
                        <td className="num">{item.produzido === null ? <span className="rel-fraco">sem concluir</span> : inteiro(item.produzido)}</td>
                        <td className={item.diferenca && item.diferenca < 0 ? "num rel-menos" : "num"}>{item.diferenca === null ? "—" : sinal(item.diferenca)}</td>
                        <td className="num">{reais(item.custo)}{item.custo_parcial ? <span className="rel-fraco"> parcial</span> : null}</td>
                        <td className="num">{reais(item.custo_unidade)}</td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot>
                    <tr>
                      <th scope="row">Total</th>
                      <td className="num">{inteiro(dados.destaques.planejado)}</td>
                      <td className="num">{inteiro(dados.destaques.produzido)}</td>
                      <td className="num"><br /></td>
                      <td className="num">{reais(dados.destaques.custo_producao)}</td>
                      <td className="num"><br /></td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            )}
            {dados.producao.pendentes.length ? (
              <div className="rel-pendentes no-print-bg">
                <p><strong>{dados.producao.pendentes.length === 1 ? "1 ordem ainda não foi concluída." : `${dados.producao.pendentes.length} ordens ainda não foram concluídas.`}</strong> O que elas gastariam não entra acima.</p>
                <ul>
                  {dados.producao.pendentes.map((p) => (
                    <li key={p.ordem_id}>
                      {p.produto} · {inteiro(p.unidades)} un · {p.fornada}, {dataCurta(p.data)} · {p.situacao_rotulo}{" "}
                      <a className="no-print" href={`/producao/dia?data=${p.data}`} onClick={(e) => { e.preventDefault(); navegar(`/producao/dia?data=${p.data}`); }}>Concluir</a>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </section>

          <section className="rel-secao" aria-labelledby="rel-consumo">
            <div className="rel-secao-cab">
              <h3 id="rel-consumo">Ingredientes gastos</h3>
              <p>Pela ficha técnica das ordens concluídas, na quantidade da comanda. O estoque só baixa na conciliação.</p>
            </div>
            {dados.consumo.itens.length === 0 ? (
              <p className="rel-vazio">Nada gasto: nenhuma ordem concluída no período.</p>
            ) : (
              <div className="rel-tabela">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Ingrediente</th>
                      <th scope="col" className="num">Quantidade</th>
                      <th scope="col" className="num">Custo</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dados.consumo.itens.map((item) => (
                      <tr key={item.ingrediente_id}>
                        <th scope="row">{item.nome}</th>
                        <td className="num">{quantidade(item.quantidade, item.unidade_base)}</td>
                        <td className="num">{item.custo === null ? <span className="rel-fraco">sem custo</span> : reais(item.custo)}</td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot>
                    <tr>
                      <th scope="row">Total</th>
                      <td className="num"><br /></td>
                      <td className="num">{reais(dados.consumo.total_custo)}</td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            )}
            {dados.consumo.avisos.length ? (
              <ul className="rel-avisos fracos">{dados.consumo.avisos.map((a) => <li key={a}>{a}</li>)}</ul>
            ) : null}
          </section>

          {dados.vendas ? (
            <section className="rel-secao" aria-labelledby="rel-vendas">
              <div className="rel-secao-cab rel-secao-com-acao">
                <div>
                  <h3 id="rel-vendas">Vendas</h3>
                  <p>Lançadas no fechamento de cada dia. Sobra é o que ficou pronto e não foi vendido.</p>
                </div>
                {podeLancarVendas && dados.vendas.itens.length ? <Button className="no-print" onClick={() => setVendas(dados.de)}>Corrigir vendas do dia</Button> : null}
              </div>
              {dados.vendas.itens.length === 0 ? (
                <p className="rel-vazio">Nenhuma venda lançada no período.</p>
              ) : (
                <div className="rel-tabela">
                  <table>
                    <thead>
                      <tr>
                        <th scope="col">Produto</th>
                        <th scope="col" className="num">Produzido</th>
                        <th scope="col" className="num">Vendido</th>
                        <th scope="col" className="num">Sobra</th>
                        <th scope="col" className="num">Preço</th>
                        <th scope="col" className="num">Valor</th>
                      </tr>
                    </thead>
                    <tbody>
                      {dados.vendas.itens.map((item) => (
                        <tr key={item.produto_id}>
                          <th scope="row">{item.produto}</th>
                          <td className="num">{item.produzido === null ? "—" : inteiro(item.produzido)}</td>
                          <td className="num">{quantidade(item.vendido, "un")}</td>
                          <td className="num">{item.sobra === null ? "—" : quantidade(item.sobra, "un")}</td>
                          <td className="num">{reais(item.preco)}</td>
                          <td className="num">{reais(item.valor)}</td>
                        </tr>
                      ))}
                    </tbody>
                    <tfoot>
                      <tr>
                        <th scope="row">Total</th>
                        <td className="num"><br /></td>
                        <td className="num"><br /></td>
                        <td className="num"><br /></td>
                        <td className="num"><br /></td>
                        <td className="num">{reais(dados.vendas.total)}</td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              )}
            </section>
          ) : null}

          <section className="rel-secao" aria-labelledby="rel-compras">
            <div className="rel-secao-cab">
              <h3 id="rel-compras">Compras</h3>
              <p>Entradas de estoque no período.</p>
            </div>
            {dados.compras.itens.length === 0 ? (
              <p className="rel-vazio">Nenhuma entrada no período.</p>
            ) : (
              <div className="rel-tabela">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Data</th>
                      <th scope="col">Fornecedor</th>
                      <th scope="col" className="num">Itens</th>
                      <th scope="col" className="num">Valor</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dados.compras.itens.map((item) => (
                      <tr key={item.entrada_id}>
                        <th scope="row">{dataCurta(item.data)}</th>
                        <td>{item.fornecedor ?? <span className="rel-fraco">sem fornecedor</span>}</td>
                        <td className="num">{item.linhas}</td>
                        <td className="num">{item.valor === null ? <span className="rel-fraco">sem valor</span> : reais(item.valor)}</td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot>
                    <tr>
                      <th scope="row">Total</th>
                      <td><br /></td>
                      <td className="num"><br /></td>
                      <td className="num">{reais(dados.compras.total)}{dados.compras.sem_valor ? <span className="rel-fraco"> + {dados.compras.sem_valor} sem valor</span> : null}</td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            )}
          </section>

          <section className="rel-secao" aria-labelledby="rel-estoque">
            <div className="rel-secao-cab">
              <h3 id="rel-estoque">Estoque agora</h3>
              <p>A posição de hoje, não a do período.</p>
            </div>
            <div className="rel-duas">
              <div>
                <h4>Abaixo do mínimo</h4>
                {dados.estoque.abaixo_minimo.length === 0 ? (
                  <p className="rel-vazio">Nenhum ingrediente abaixo do mínimo.</p>
                ) : (
                  <ul className="rel-lista">
                    {dados.estoque.abaixo_minimo.map((i) => (
                      <li key={i.ingrediente_id}>
                        <strong>{i.nome}</strong>
                        <span>{quantidade(i.saldo, i.unidade_base)} de {quantidade(i.minimo, i.unidade_base)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div>
                <h4>Vencem em 7 dias</h4>
                {dados.estoque.vencendo.length === 0 ? (
                  <p className="rel-vazio">Nenhum lote vence nos próximos 7 dias.</p>
                ) : (
                  <ul className="rel-lista">
                    {dados.estoque.vencendo.map((i) => (
                      <li key={`${i.ingrediente_id}-${i.lote}`}>
                        <strong>{i.nome}</strong>
                        <span>lote {i.lote} · {dataCurta(i.validade)} · {quantidade(i.saldo, i.unidade_base)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </section>
        </article>
      ) : null}

      {vendas ? (
        <LancarVendas
          data={vendas}
          onFechar={() => setVendas(null)}
          onSalvou={async () => {
            setVendas(null);
            await carregar();
          }}
        />
      ) : null}
    </main>
  );
}

/** Fechamento do dia: quanto vendeu de cada produto e a que preço. Começa com o preço de balcão. */
export function LancarVendas({ data, onFechar, onSalvou }: { data: string; onFechar: () => void; onSalvou: () => Promise<void> }) {
  const [dia, setDia] = useState<VendasDia | null>(null);
  const [vendido, setVendido] = useState<Record<string, string>>({});
  const [preco, setPreco] = useState<Record<string, string>>({});
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    carregarVendasDia(data)
      .then((resposta) => {
        setDia(resposta);
        setVendido(Object.fromEntries(resposta.linhas.map((l) => [l.produto_id, paraCampo(l.vendido, 0)])));
        setPreco(Object.fromEntries(resposta.linhas.map((l) => [l.produto_id, paraCampo(l.preco ?? l.preco_sugerido, 2)])));
      })
      .catch((falha) => setErro(textoDoErro(falha)));
  }, [data]);

  const linhas = dia?.linhas ?? [];
  const preenchidas = linhas.filter((l) => (vendido[l.produto_id] ?? "") !== "");
  const invalidas = preenchidas.filter((l) => decimalDigitado(vendido[l.produto_id]) === null || decimalDigitado(preco[l.produto_id] ?? "") === null);

  async function gravar() {
    setOcupado(true);
    setErro(null);
    try {
      await salvarVendasDia({
        data,
        linhas: preenchidas.map((l) => ({
          produto_id: l.produto_id,
          vendido: decimalDigitado(vendido[l.produto_id]) as string,
          preco: decimalDigitado(preco[l.produto_id]) as string,
        })),
      });
      await onSalvou();
    } catch (falha) {
      setErro(textoDoErro(falha));
    } finally {
      setOcupado(false);
    }
  }

  return (
    <SidePanel
      titulo="Vendas do dia"
      subtitulo={tituloPeriodo(data, data)}
      onFechar={onFechar}
      rodape={
        <div className="painel-acoes">
          <Button onClick={onFechar}>Cancelar</Button>
          <Button variant="primary" disabled={!dia || !dia.editavel || ocupado || invalidas.length > 0} onClick={() => void gravar()}>Salvar vendas</Button>
        </div>
      }
    >
      {erro ? <p role="alert" className="form-erro">{erro}</p> : null}
      {!dia && !erro ? <p>Carregando.</p> : null}
      {dia && linhas.length === 0 ? <p>Nenhum produto ficou pronto neste dia.</p> : null}
      {dia && linhas.length ? (
        <>
          <p className="concluir-ajuda">Escreva quanto vendeu de cada produto. O preço já vem com o de balcão; mude se vendeu por outro. Deixe vazio o que não vendeu.</p>
          <ul className="rel-vendas-lista">
            {linhas.map((l) => {
              const id = `venda-${l.produto_id}`;
              const ruim = (vendido[l.produto_id] ?? "") !== "" && (decimalDigitado(vendido[l.produto_id]) === null || decimalDigitado(preco[l.produto_id] ?? "") === null);
              return (
                <li key={l.produto_id}>
                  <div className="rel-vendas-nome">
                    <strong id={`${id}-nome`}>{l.produto}</strong>
                    <span>{l.produzido === null ? "sem produção concluída" : `${inteiro(l.produzido)} ${l.produzido === 1 ? "ficou pronto" : "ficaram prontos"}`}</span>
                  </div>
                  <label className="gestao-field">
                    <span>Vendido</span>
                    <input id={id} inputMode="decimal" aria-describedby={`${id}-nome`} value={vendido[l.produto_id] ?? ""} disabled={!dia.editavel} onChange={(e) => setVendido((a) => ({ ...a, [l.produto_id]: e.target.value }))} />
                  </label>
                  <label className="gestao-field">
                    <span>Preço (R$)</span>
                    <input inputMode="decimal" aria-describedby={`${id}-nome`} value={preco[l.produto_id] ?? ""} disabled={!dia.editavel} onChange={(e) => setPreco((a) => ({ ...a, [l.produto_id]: e.target.value }))} />
                  </label>
                  {ruim ? <p className="form-erro rel-vendas-erro">Use só números, como 38 e 9,50.</p> : null}
                </li>
              );
            })}
          </ul>
        </>
      ) : null}
    </SidePanel>
  );
}
