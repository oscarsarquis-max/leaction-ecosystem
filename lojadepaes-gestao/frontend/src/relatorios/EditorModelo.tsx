import { useEffect, useRef, useState } from "react";
import { useGestao } from "../contexto";
import { apagarModelo, carregarModelo, criarModelo, editarModelo, previaModelo, textoDoErro } from "../lib/api";
import { Button } from "../shell/Button";
import { Card } from "../shell/Card";
import { PageHeader } from "../shell/PageHeader";
import {
  AGRUPAMENTOS,
  ASSUNTOS,
  CAMPO,
  CATALOGO,
  compativel,
  MODELO_VAZIO,
  mover,
  PAPEIS,
  PERIODICIDADES,
  problemas,
  rotuloCampo,
  unidadeDoGrafico,
  type Agrupar,
  type CampoId,
  type DadosModelo,
  type Modelo,
} from "./modelos";
import { tituloPeriodo } from "./periodo";
import { Grafico, Tabelas } from "./Visao";
import "./relatorios.css";

function Passo({ n, titulo, children }: { n: number; titulo: string; children: React.ReactNode }) {
  return (
    <fieldset className="rel-passo">
      <legend><span aria-hidden="true" className="rel-num">{n}</span>{titulo}</legend>
      {children}
    </fieldset>
  );
}

/** Novo relatório e Editar: o modelo é montado uma vez; quem abre só escolhe a data. */
export function EditorModelo({ id }: { id?: string }) {
  const { navegar, pode } = useGestao();
  const [modelo, setModelo] = useState<Modelo | null>(id ? null : MODELO_VAZIO);
  const [falha, setFalha] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [previa, setPrevia] = useState<DadosModelo | null>(null);
  const [previaFalhou, setPreviaFalhou] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [apagando, setApagando] = useState(false);
  const [arrastando, setArrastando] = useState<number | null>(null);
  const [sobre, setSobre] = useState<number | null>(null);
  const ultimo = useRef(0);

  useEffect(() => {
    if (!id) return;
    carregarModelo(id)
      .then((m) => setModelo({ titulo: m.titulo, periodicidade: m.periodicidade, campos: m.campos, agrupar: m.agrupar, grafico: m.grafico, papeis: m.papeis }))
      .catch((erro) => setFalha(textoDoErro(erro)));
  }, [id]);

  // Prévia com o último período fechado; espera 400 ms depois da última mudança e descarta respostas velhas.
  useEffect(() => {
    if (!modelo || modelo.campos.length === 0) {
      setPrevia(null);
      return;
    }
    const pedido = ++ultimo.current;
    const espera = window.setTimeout(() => {
      previaModelo(modelo)
        .then((r) => {
          if (pedido === ultimo.current) {
            setPrevia(r);
            setPreviaFalhou(false);
          }
        })
        .catch(() => {
          if (pedido === ultimo.current) setPreviaFalhou(true);
        });
    }, 400);
    return () => window.clearTimeout(espera);
  }, [modelo]);

  if (!pode("gerenciar_usuarios")) {
    return (
      <main className="fluxo-pagina rel-pagina">
        <PageHeader title="Relatórios" />
        <Card className="fluxo-vazio"><p>Só o dono monta e edita relatórios.</p></Card>
      </main>
    );
  }
  if (falha) {
    return (
      <main className="fluxo-pagina rel-pagina">
        <PageHeader title="Relatórios" />
        <Card className="fluxo-vazio"><p role="alert">{falha}</p></Card>
      </main>
    );
  }
  if (!modelo) return <main className="fluxo-pagina rel-pagina"><p className="fluxo-estado">Abrindo o relatório.</p></main>;

  const m = modelo;
  const pendencias = problemas(m);
  const unidade = unidadeDoGrafico(m.campos);
  const noGrafico = m.campos.filter((c) => c.grafico).length;
  const mudar = (parcial: Partial<Modelo>) => setModelo({ ...m, ...parcial });

  function alternarCampo(campo: CampoId, ligado: boolean) {
    setAviso(null);
    if (ligado) mudar({ campos: [...m.campos, { id: campo, grafico: false }] });
    else mudar({ campos: m.campos.filter((c) => c.id !== campo) });
  }

  function alternarGrafico(campo: CampoId, ligado: boolean) {
    mudar({ campos: m.campos.map((c) => (c.id === campo ? { ...c, grafico: ligado } : c)) });
  }

  function agruparPor(agrupar: Agrupar) {
    const fora = m.campos.filter((c) => !compativel(c.id, agrupar));
    setAviso(
      fora.length
        ? `${fora.map((c) => rotuloCampo(c.id)).join(", ")} ${fora.length === 1 ? "saiu" : "saíram"}: não se separa${fora.length === 1 ? "" : "m"} por ${AGRUPAMENTOS.find((a) => a.id === agrupar)?.rotulo.toLowerCase()}.`
        : null,
    );
    mudar({ agrupar, campos: m.campos.filter((c) => compativel(c.id, agrupar)) });
  }

  function soltar(destino: number) {
    if (arrastando !== null) mudar({ campos: mover(m.campos, arrastando, destino) });
    setArrastando(null);
    setSobre(null);
  }

  async function salvar() {
    setOcupado(true);
    setFalha(null);
    try {
      const salvo = id ? await editarModelo(id, m) : await criarModelo(m);
      navegar(`/relatorios/${salvo.id}`);
    } catch (erro) {
      setAviso(textoDoErro(erro));
    } finally {
      setOcupado(false);
    }
  }

  async function apagar() {
    if (!id) return;
    setOcupado(true);
    try {
      await apagarModelo(id);
      navegar("/relatorios");
    } catch (erro) {
      setAviso(textoDoErro(erro));
      setOcupado(false);
    }
  }

  return (
    <main className="fluxo-pagina rel-pagina">
      <PageHeader
        title={id ? "Editar relatório" : "Novo relatório"}
        description="Monte uma vez. Quem abrir só escolhe a data, e o relatório vem pronto: uma linha por dia e o total do período."
      />
      <div className="rel-editor">
        <form className="rel-modelo" aria-label="Modelo do relatório" onSubmit={(e) => { e.preventDefault(); if (!pendencias.length) void salvar(); }}>
          <Passo n={1} titulo="Título">
            <label className="gestao-field"><span>Como ele aparece na lista</span>
              <input type="text" value={m.titulo} maxLength={80} placeholder="Fechamento da semana" onChange={(e) => mudar({ titulo: e.target.value })} />
            </label>
          </Passo>

          <Passo n={2} titulo="Periodicidade">
            <div className="rel-opcoes duas" role="radiogroup" aria-label="Periodicidade">
              {PERIODICIDADES.map((p) => (
                <label key={p.id} className={m.periodicidade === p.id ? "rel-opcao ligada" : "rel-opcao"}>
                  <input type="radio" name="periodicidade" checked={m.periodicidade === p.id} onChange={() => mudar({ periodicidade: p.id })} />
                  <strong>{p.rotulo}</strong><small>{p.ajuda}</small>
                </label>
              ))}
            </div>
          </Passo>

          <Passo n={3} titulo="Campos">
            <p className="rel-ajuda">Cada campo marcado vira uma coluna. As linhas são sempre os dias, e a última soma o período.</p>
            {ASSUNTOS.map((assunto) => (
              <div key={assunto} className="rel-assunto">
                <p className="rel-assunto-nome">{assunto}</p>
                {CATALOGO.filter((c) => c.assunto === assunto).map((c) => {
                  const marcado = m.campos.find((x) => x.id === c.id);
                  const pode = compativel(c.id, m.agrupar);
                  const graficoOk = Boolean(marcado) && (marcado?.grafico || ((unidade === null || unidade === c.unidade) && noGrafico < 4));
                  return (
                    <div key={c.id} className={marcado ? "rel-campo marcado" : "rel-campo"}>
                      <label>
                        <input type="checkbox" checked={Boolean(marcado)} disabled={!pode} onChange={(e) => alternarCampo(c.id, e.target.checked)} />
                        {rotuloCampo(c.id)}
                        {!pode ? <small> não se separa por {AGRUPAMENTOS.find((a) => a.id === m.agrupar)?.rotulo.toLowerCase()}</small> : null}
                      </label>
                      <label className="rel-no-grafico">
                        <input type="checkbox" checked={Boolean(marcado?.grafico)} disabled={!graficoOk} onChange={(e) => alternarGrafico(c.id, e.target.checked)} />
                        no gráfico
                      </label>
                    </div>
                  );
                })}
              </div>
            ))}
            {unidade ? <p className="rel-ajuda">O gráfico junta só campos em {unidade}, até 4.</p> : null}
            {m.campos.length > 0 ? (
              <div className="rel-ordem">
                <p className="rel-assunto-nome">Ordem das colunas</p>
                <ol aria-label="Ordem das colunas">
                  {m.campos.map((c, i) => (
                    <li
                      key={c.id}
                      draggable
                      className={[arrastando === i ? "arrastando" : "", sobre === i && arrastando !== i ? "sobre" : ""].join(" ").trim() || undefined}
                      onDragStart={(e) => {
                        setArrastando(i);
                        e.dataTransfer.effectAllowed = "move";
                        e.dataTransfer.setData("text/plain", c.id);
                      }}
                      onDragOver={(e) => {
                        e.preventDefault();
                        setSobre(i);
                      }}
                      onDragEnd={() => {
                        setArrastando(null);
                        setSobre(null);
                      }}
                      onDrop={(e) => {
                        e.preventDefault();
                        soltar(i);
                      }}
                    >
                      <span className="alca" aria-hidden="true">⋮⋮</span>
                      <span className="nome">{CAMPO[c.id].rotulo} ({CAMPO[c.id].unidade})</span>
                      <button type="button" aria-label={`Mover ${rotuloCampo(c.id)} para a esquerda`} disabled={i === 0} onClick={() => mudar({ campos: mover(m.campos, i, i - 1) })}>‹</button>
                      <button type="button" aria-label={`Mover ${rotuloCampo(c.id)} para a direita`} disabled={i === m.campos.length - 1} onClick={() => mudar({ campos: mover(m.campos, i, i + 1) })}>›</button>
                    </li>
                  ))}
                </ol>
                <p className="rel-ajuda">Arraste pela alça para mudar a ordem. As setas fazem o mesmo, para quem usa teclado. O dia é sempre a primeira coluna.</p>
              </div>
            ) : null}
          </Passo>

          <Passo n={4} titulo="Agrupar">
            <p className="rel-ajuda">Separa as linhas em blocos, com o total de cada bloco antes do total do período.</p>
            <div className="rel-opcoes chips" role="radiogroup" aria-label="Agrupar por">
              {AGRUPAMENTOS.map((a) => (
                <label key={a.id} className={m.agrupar === a.id ? "rel-chip ligada" : "rel-chip"} aria-disabled={!a.disponivel || undefined}>
                  <input type="radio" name="agrupar" disabled={!a.disponivel} checked={m.agrupar === a.id} onChange={() => agruparPor(a.id)} />
                  {a.rotulo}
                  {!a.disponivel ? <small> em breve, para redes</small> : null}
                </label>
              ))}
            </div>
          </Passo>

          <Passo n={5} titulo="Gráfico">
            <p className="rel-ajuda">Os campos com "no gráfico" marcado aparecem juntos, dia a dia.</p>
            <div className="rel-opcoes duas" role="radiogroup" aria-label="Tipo de gráfico">
              {(["barras", "linha"] as const).map((t) => (
                <label key={t} className={m.grafico === t ? "rel-opcao ligada" : "rel-opcao"}>
                  <input type="radio" name="grafico" checked={m.grafico === t} onChange={() => mudar({ grafico: t })} />
                  <strong>{t === "barras" ? "Barras" : "Linha"}</strong><small>{t === "barras" ? "Compara os dias lado a lado" : "Mostra a tendência no período"}</small>
                </label>
              ))}
            </div>
          </Passo>

          <Passo n={6} titulo="Quem vê">
            {PAPEIS.map((p) => (
              <label key={p.id} className="rel-papel">
                <input
                  type="checkbox"
                  checked={m.papeis.includes(p.id)}
                  disabled={p.id === "dono"}
                  onChange={(e) => mudar({ papeis: e.target.checked ? [...m.papeis, p.id] : m.papeis.filter((x) => x !== p.id) })}
                />
                {p.rotulo}
                {p.id === "dono" ? <small> sempre vê</small> : null}
              </label>
            ))}
            <p className="rel-ajuda">Só esses papéis veem o relatório na lista. Só o dono edita ou apaga.</p>
          </Passo>

          {aviso ? <p role="status" className="rel-aviso-form">{aviso}</p> : null}
          {pendencias.length ? <ul className="rel-pendencias" aria-label="O que falta">{pendencias.map((p) => <li key={p}>{p}</li>)}</ul> : null}
          <div className="rel-rodape-form">
            {id ? (
              apagando ? (
                <span className="rel-apagar">
                  Apagar de vez?{" "}
                  <Button variant="danger" disabled={ocupado} onClick={() => void apagar()}>Apagar</Button>{" "}
                  <Button onClick={() => setApagando(false)}>Não</Button>
                </span>
              ) : (
                <Button onClick={() => setApagando(true)}>Apagar relatório</Button>
              )
            ) : null}
            <span className="rel-rodape-dir">
              <Button onClick={() => navegar(id ? `/relatorios/${id}` : "/relatorios")}>Cancelar</Button>
              <Button type="submit" variant="primary" disabled={ocupado || pendencias.length > 0}>Salvar relatório</Button>
            </span>
          </div>
        </form>

        <section className="rel-previa" aria-label="Prévia">
          <p className="rel-org">{previa ? `Prévia com ${tituloPeriodo(previa.de, previa.ate)}` : "Prévia"}</p>
          <h2>{m.titulo.trim() || "Sem título"}</h2>
          {m.campos.length === 0 ? <p className="rel-vazio">Marque um campo para ver a prévia.</p> : null}
          {previaFalhou ? <p className="rel-vazio">A prévia não abriu agora. O relatório salva assim mesmo.</p> : null}
          {previa && m.campos.length ? (
            <>
              <Grafico dados={previa} campos={m.campos} tipo={m.grafico} largura={560} />
              <Tabelas dados={previa} campos={m.campos} />
            </>
          ) : null}
        </section>
      </div>
    </main>
  );
}
