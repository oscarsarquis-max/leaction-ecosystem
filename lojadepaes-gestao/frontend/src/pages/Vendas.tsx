/**
 * RECIPO-12 — Operação › Vendas do dia: o fechamento é trabalho do dia, não relatório.
 * Usa o mesmo lançamento de Relatórios (LancarVendas); nada novo é gravado.
 */
import { useCallback, useEffect, useState } from "react";
import { useGestao } from "../contexto";
import { carregarVendasDia, textoDoErro } from "../lib/api";
import { numero, reais } from "../lib/decimal";
import { dataBr } from "../lib/format";
import { hojeNoFuso } from "../lib/useNarrow";
import { LancarVendas } from "../relatorios/RelatoriosPage";
import type { VendasDia } from "../relatorios/tipos";
import { Button } from "../shell/Button";
import { Card } from "../shell/Card";
import { PageHeader } from "../shell/PageHeader";
import "./fluxo.css";
import "./ficha.css";
import "./catalogo.css";

export function Vendas() {
  const { sessao, pode, navegar } = useGestao();
  const hoje = hojeNoFuso(sessao.fuso);
  const [data, setData] = useState(hoje);
  const [dia, setDia] = useState<VendasDia | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [lancando, setLancando] = useState(false);
  const [salvo, setSalvo] = useState(false);

  const carregar = useCallback(async () => {
    setErro(null);
    try {
      setDia(await carregarVendasDia(data));
    } catch (falha) {
      setDia(null);
      setErro(textoDoErro(falha));
    }
  }, [data]);
  useEffect(() => {
    setSalvo(false);
    void carregar();
  }, [carregar]);

  const lancadas = (dia?.linhas ?? []).filter((l) => l.vendido != null);
  const podeLancar = pode("lancar") && Boolean(dia?.editavel);

  return (
    <main className="fluxo-pagina">
      <PageHeader
        title="Vendas do dia"
        description="O fechamento: quanto saiu de cada produto e a que preço."
        actions={
          podeLancar ? (
            <Button variant="primary" onClick={() => setLancando(true)}>
              {lancadas.length ? "Corrigir vendas" : "Lançar vendas"}
            </Button>
          ) : null
        }
      />
      <label className="gestao-field vendas-dia-campo">
        <span>Dia</span>
        <input type="date" value={data} max={hoje} onChange={(e) => e.target.value && setData(e.target.value)} />
      </label>
      {salvo ? <p role="status" className="sub">Vendas salvas.</p> : null}
      {erro ? <p role="alert" className="form-erro">{erro}</p> : null}
      {!dia && !erro ? <p className="fluxo-estado">Carregando o dia.</p> : null}
      {dia && lancadas.length === 0 ? (
        <Card className="fluxo-vazio">
          <p>
            <strong>Nenhuma venda lançada em {dataBr(data)}.</strong>
          </p>
          <p>
            {podeLancar
              ? "Em “Lançar vendas”, diga quanto saiu de cada produto. O preço já vem com o de balcão."
              : "Este dia não pode mais ser lançado por aqui."}
          </p>
        </Card>
      ) : null}
      {dia && lancadas.length > 0 ? (
        <section className="ficha-caixa" aria-label={`Vendas de ${dataBr(data)}`}>
          <div className="ficha-rolagem">
            <table className="ficha-tabela">
              <thead>
                <tr>
                  <th scope="col" className="esq">Produto</th>
                  <th scope="col">Produzido</th>
                  <th scope="col">Vendido</th>
                  <th scope="col">Preço</th>
                </tr>
              </thead>
              <tbody>
                {lancadas.map((l) => (
                  <tr key={l.produto_id}>
                    <td className="esq">{l.produto}</td>
                    <td>{l.produzido == null ? "—" : numero(String(l.produzido), 0)}</td>
                    <td>{numero(l.vendido, 0)}</td>
                    <td>{reais(l.preco)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {dia.lancado_por ? <p className="ficha-nota">Lançado por {dia.lancado_por}.</p> : null}
        </section>
      ) : null}
      <p className="ficha-nota">
        O resultado do dia, com o que vendeu e o que sobrou, está em{" "}
        <button type="button" className="cat-link" onClick={() => navegar(`/relatorios/resumo?de=${data}&ate=${data}`)}>
          Relatórios › Resumo do dia
        </button>
        .
      </p>
      {lancando ? (
        <LancarVendas
          data={data}
          onFechar={() => setLancando(false)}
          onSalvou={async () => {
            setLancando(false);
            setSalvo(true);
            await carregar();
          }}
        />
      ) : null}
    </main>
  );
}
