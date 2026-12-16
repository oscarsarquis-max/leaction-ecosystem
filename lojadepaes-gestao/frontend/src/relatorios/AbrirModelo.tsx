import { useCallback, useEffect, useMemo, useState } from "react";
import { useGestao } from "../contexto";
import { dadosModelo, textoDoErro } from "../lib/api";
import { Button } from "../shell/Button";
import { Card } from "../shell/Card";
import { PageHeader } from "../shell/PageHeader";
import { type DadosModelo, type Periodicidade } from "./modelos";
import { nomeMes, periodoPadrao, segunda, somarDias, somarMeses, tituloPeriodo, ultimoDiaDoMes } from "./periodo";
import { Grafico, Tabelas } from "./Visao";
import "./relatorios.css";

function opcoes(periodicidade: Periodicidade, hoje: string): { de: string; ate: string; rotulo: string }[] {
  if (periodicidade === "semanal") {
    const atual = segunda(hoje);
    return Array.from({ length: 13 }, (_, i) => {
      const de = somarDias(atual, -7 * i);
      return { de, ate: somarDias(de, 6), rotulo: `${tituloPeriodo(de, somarDias(de, 6))}${i === 0 ? " (esta semana)" : ""}` };
    });
  }
  if (periodicidade === "mensal") {
    const atual = `${hoje.slice(0, 8)}01`;
    return Array.from({ length: 13 }, (_, i) => {
      const de = somarMeses(atual, -i);
      return { de, ate: ultimoDiaDoMes(de), rotulo: `${nomeMes(de)}${i === 0 ? " (este mês)" : ""}` };
    });
  }
  return [];
}

/** Abrir um relatório personalizado: a pessoa só escolhe a data, conforme a periodicidade. */
export function AbrirModelo({ id }: { id: string }) {
  const { search, navegar } = useGestao();
  const pedido = useMemo(() => {
    const q = new URLSearchParams(search);
    return { de: q.get("de") ?? undefined, ate: q.get("ate") ?? undefined };
  }, [search]);
  const [dados, setDados] = useState<DadosModelo | null>(null);
  const [falha, setFalha] = useState<string | null>(null);
  const [de, setDe] = useState("");
  const [ate, setAte] = useState("");

  const carregar = useCallback(async () => {
    setFalha(null);
    try {
      const r = await dadosModelo(id, pedido.de, pedido.ate);
      setDados(r);
      setDe(r.de);
      setAte(r.ate);
    } catch (erro) {
      setFalha(textoDoErro(erro));
    }
  }, [id, pedido.de, pedido.ate]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const ir = (novoDe: string, novoAte: string) => navegar(`/relatorios/${id}?de=${novoDe}&ate=${novoAte}`);

  if (falha) {
    return (
      <main className="fluxo-pagina rel-pagina">
        <PageHeader title="Relatórios" />
        <Card className="fluxo-vazio"><p role="alert">{falha}</p><Button onClick={() => navegar("/relatorios")}>Voltar aos relatórios</Button></Card>
      </main>
    );
  }
  if (!dados) return <main className="fluxo-pagina rel-pagina"><p className="fluxo-estado">Montando o relatório.</p></main>;

  const m = dados.modelo;
  const lista = opcoes(m.periodicidade, dados.hoje);
  const indice = lista.findIndex((o) => o.de === dados.de && o.ate === dados.ate);
  const padrao = periodoPadrao(m.periodicidade, dados.hoje);
  const ehPadrao = padrao.de === dados.de && padrao.ate === dados.ate;

  return (
    <main className="fluxo-pagina rel-pagina">
      <PageHeader
        title={m.titulo}
        actions={<Button onClick={() => window.print()}>Baixar PDF</Button>}
      />
      <p className="rel-meta"><span className="rel-selo personalizado">Personalizado</span></p>

      <form className="rel-escolha" aria-label="Período" onSubmit={(e) => { e.preventDefault(); if (de && ate) ir(de, ate); }}>
        {m.periodicidade === "diaria" ? (
          <>
            <Button aria-label="Dia anterior" onClick={() => ir(somarDias(dados.de, -1), somarDias(dados.de, -1))}>‹</Button>
            <label className="gestao-field"><span>Dia</span>
              <input type="date" value={de} max={dados.hoje} onChange={(e) => { setDe(e.target.value); if (e.target.value) ir(e.target.value, e.target.value); }} />
            </label>
            <Button aria-label="Dia seguinte" disabled={dados.de >= dados.hoje} onClick={() => ir(somarDias(dados.de, 1), somarDias(dados.de, 1))}>›</Button>
          </>
        ) : null}
        {m.periodicidade === "semanal" || m.periodicidade === "mensal" ? (
          <>
            <Button aria-label={m.periodicidade === "semanal" ? "Semana anterior" : "Mês anterior"} disabled={indice === lista.length - 1} onClick={() => { const o = lista[indice + 1]; if (o) ir(o.de, o.ate); }}>‹</Button>
            <label className="gestao-field"><span>{m.periodicidade === "semanal" ? "Semana" : "Mês"}</span>
              <select value={indice} onChange={(e) => { const o = lista[Number(e.target.value)]; if (o) ir(o.de, o.ate); }}>
                {indice === -1 ? <option value={-1}>{tituloPeriodo(dados.de, dados.ate)}</option> : null}
                {lista.map((o, i) => <option key={o.de} value={i}>{o.rotulo}</option>)}
              </select>
            </label>
            <Button aria-label={m.periodicidade === "semanal" ? "Semana seguinte" : "Mês seguinte"} disabled={indice <= 0} onClick={() => { const o = lista[indice - 1]; if (o) ir(o.de, o.ate); }}>›</Button>
          </>
        ) : null}
        {m.periodicidade === "livre" ? (
          <>
            <label className="gestao-field"><span>De</span><input type="date" value={de} max={dados.hoje} onChange={(e) => setDe(e.target.value)} /></label>
            <label className="gestao-field"><span>Até</span><input type="date" value={ate} max={dados.hoje} onChange={(e) => setAte(e.target.value)} /></label>
            <Button type="submit" disabled={!de || !ate}>Ver</Button>
          </>
        ) : null}
        <span className="rel-escolha-nota">
          {ehPadrao ? "Já vem com o último período fechado." : dados.dia_aberto ? "O dia de hoje ainda está aberto: os números podem mudar." : ""}
        </span>
      </form>

      <article className="rel-folha" aria-labelledby="rel-titulo">
        <header className="rel-cab">
          <h2 id="rel-titulo">{m.titulo}</h2>
          <p className="rel-sub">{tituloPeriodo(dados.de, dados.ate)}</p>
        </header>
        {dados.avisos.length ? <ul className="rel-avisos">{dados.avisos.map((a) => <li key={a}>{a}</li>)}</ul> : null}
        <Grafico dados={dados} campos={m.campos} tipo={m.grafico} />
        <Tabelas dados={dados} campos={m.campos} />
      </article>
    </main>
  );
}
