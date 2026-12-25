/**
 * RECIPO-12 — Cadastro › Clientes e fornecedores: uma tela, duas abas.
 * Fornecedores mostra o que cada um vendeu à casa no período, a partir das entradas que já existem
 * (nada novo é gravado). As telas de Clientes e de Fornecedores de antes entram aqui como estão.
 */
import { useEffect, useMemo, useState } from "react";
import { useGestao } from "../contexto";
import { detalheFornecedor, listarFornecedores, textoDoErro, type FornecedorDetalhe } from "../lib/api";
import { comparar, dividirPor, numero, percentual, reais, somar } from "../lib/decimal";
import { dataBr } from "../lib/format";
import { hojeNoFuso } from "../lib/useNarrow";
import { CabecalhoContext } from "../shell/PageHeader";
import { Clientes, Fornecedores } from "./Cadastros";
import "./catalogo.css";

type Aba = "fornecedores" | "clientes";
type Periodo = "30" | "90" | "tudo";

export function abaParceiros(search: string): Aba {
  return new URLSearchParams(search).get("aba") === "clientes" ? "clientes" : "fornecedores";
}

/** Dia ISO menos n dias (no calendário, sem fuso). */
function menosDias(iso: string, n: number): string {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() - n);
  return d.toISOString().slice(0, 10);
}

export type ResumoFornecedor = { id: string; nome: string; total: string; compras: number; ultima: string | null; media: string | null };

/** Soma as entradas de cada fornecedor a partir de `desde` (inclusive); sem `desde`, tudo. Maior total primeiro. */
export function resumirFornecedores(detalhes: FornecedorDetalhe[], desde: string | null): ResumoFornecedor[] {
  return detalhes
    .map((f) => {
      const entradas = f.entradas.filter((e) => !desde || e.data.slice(0, 10) >= desde);
      const total = somar(entradas.map((e) => e.valor));
      const ultima = entradas.map((e) => e.data.slice(0, 10)).sort().at(-1) ?? null;
      return { id: f.id, nome: f.nome, total, compras: entradas.length, ultima, media: dividirPor(total, entradas.length) };
    })
    .sort((a, b) => comparar(b.total, a.total) || a.nome.localeCompare(b.nome, "pt-BR"));
}

function Abas({ aba }: { aba: Aba }) {
  const { navegar } = useGestao();
  return (
    <div className="prod-abas" role="tablist" aria-label="Clientes e fornecedores">
      {(
        [
          ["fornecedores", "Fornecedores"],
          ["clientes", "Clientes"],
        ] as const
      ).map(([id, nome]) => (
        <button
          key={id}
          type="button"
          role="tab"
          aria-selected={aba === id}
          className={aba === id ? "prod-aba on" : "prod-aba"}
          onClick={() => navegar(id === "fornecedores" ? "/parceiros" : "/parceiros?aba=clientes", true)}
        >
          {nome}
        </button>
      ))}
    </div>
  );
}

function ResumoCompras() {
  const { sessao } = useGestao();
  const [detalhes, setDetalhes] = useState<FornecedorDetalhe[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [periodo, setPeriodo] = useState<Periodo>("90");

  useEffect(() => {
    let ativo = true;
    listarFornecedores()
      .then((lista) => Promise.all(lista.filter((f) => f.ativo).map((f) => detalheFornecedor(f.id))))
      .then((d) => {
        if (ativo) setDetalhes(d);
      })
      .catch((falha) => {
        if (ativo) setErro(textoDoErro(falha, "Não foi possível somar as compras agora."));
      });
    return () => {
      ativo = false;
    };
  }, []);

  const hoje = hojeNoFuso(sessao.fuso);
  const desde = periodo === "tudo" ? null : menosDias(hoje, Number(periodo) - 1);
  const resumo = useMemo(() => (detalhes ? resumirFornecedores(detalhes, desde) : []), [detalhes, desde]);
  const comCompra = resumo.filter((r) => r.compras > 0);
  const total = somar(comCompra.map((r) => r.total));
  const compras = comCompra.reduce((n, r) => n + r.compras, 0);
  const maior = comCompra[0] ?? null;

  if (erro) return <p role="alert" className="form-erro">{erro}</p>;
  if (!detalhes) return <p className="fluxo-estado">Somando as compras.</p>;
  if (detalhes.length === 0) return null;

  return (
    <section className="parc-resumo" aria-labelledby="parc-resumo-titulo">
      <div className="parc-resumo-topo">
        <h2 id="parc-resumo-titulo">Compras por fornecedor</h2>
        <div className="gestao-chips" role="group" aria-label="Período">
          {(
            [
              ["30", "30 dias"],
              ["90", "90 dias"],
              ["tudo", "Tudo"],
            ] as const
          ).map(([v, r]) => (
            <button key={v} type="button" className={periodo === v ? "chip-filtro on" : "chip-filtro"} aria-pressed={periodo === v} onClick={() => setPeriodo(v)}>
              {r}
            </button>
          ))}
        </div>
      </div>
      {comCompra.length === 0 ? (
        <p className="ficha-nota">Nenhuma entrada com fornecedor neste período. Ao lançar uma entrada, escolha o fornecedor para ele aparecer aqui.</p>
      ) : (
        <>
          <dl className="parc-numeros">
            <div>
              <dt>Total comprado</dt>
              <dd>{reais(total)}</dd>
            </div>
            <div>
              <dt>Compras</dt>
              <dd>{compras}</dd>
            </div>
            <div>
              <dt>Fornecedores com compra</dt>
              <dd>{comCompra.length}</dd>
            </div>
            {maior ? (
              <div>
                <dt>Quem mais vendeu</dt>
                <dd>
                  {maior.nome} <span className="sub">{numero(percentual(maior.total, total), 0)} %</span>
                </dd>
              </div>
            ) : null}
          </dl>
          <table className="ficha-tabela parc-tabela" aria-label="Compras por fornecedor no período">
            <thead>
              <tr>
                <th scope="col" className="esq">Fornecedor</th>
                <th scope="col" className="esq">Parte do total</th>
                <th scope="col">Total</th>
                <th scope="col">Compras</th>
                <th scope="col">Valor médio</th>
                <th scope="col">Última compra</th>
              </tr>
            </thead>
            <tbody>
              {comCompra.map((r) => {
                const parte = percentual(r.total, total);
                return (
                  <tr key={r.id}>
                    <td className="esq">{r.nome}</td>
                    <td className="esq">
                      <span className="parc-barra" aria-hidden="true">
                        <span style={{ width: `${Math.max(2, Number(parte ?? 0))}%` }} />
                      </span>
                      <span className="parc-pct">{numero(parte, 0)} %</span>
                    </td>
                    <td>{reais(r.total)}</td>
                    <td>{r.compras}</td>
                    <td>{reais(r.media)}</td>
                    <td>{r.ultima ? dataBr(r.ultima) : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}

export function Parceiros() {
  const { search } = useGestao();
  const aba = abaParceiros(search);
  const abaixo = (
    <>
      <Abas aba={aba} />
      {aba === "fornecedores" ? <ResumoCompras /> : null}
      {aba === "clientes" ? (
        <p className="ficha-nota parc-nota">O que cada cliente comprou aparece aqui quando os pedidos de revenda forem lançados no Recipo.</p>
      ) : null}
    </>
  );
  return (
    <CabecalhoContext.Provider value={{ titulo: "Clientes e fornecedores", descricao: "Quem vende para a casa e quem compra dela.", abaixo }}>
      {aba === "fornecedores" ? <Fornecedores key="f" /> : <Clientes key="c" />}
    </CabecalhoContext.Provider>
  );
}
