import { numero, reais } from "../lib/decimal";
import { CAMPO, type CampoDoModelo, type CampoId, type DadosModelo, type TipoGrafico, unidadeDoGrafico } from "./modelos";
import { diaCurto } from "./periodo";

/** Cores fixas por posição no gráfico (nunca recicladas): verde, âmbar, azul, roxo. */
export const CORES = ["#2f5d4b", "#c27a2c", "#3b6fa8", "#7a4fa0"];

export function valorTexto(campo: CampoId, valor: string | null | undefined): string {
  if (valor == null || valor === "") return "—";
  if (CAMPO[campo].unidade === "R$") return reais(valor);
  const t = numero(valor, 3).replace(/,?0+$/, "");
  const limpo = t === "" || t === "-" ? "0" : t;
  if (campo === "diferenca" && !limpo.startsWith("-") && limpo !== "0") return `+${limpo}`;
  return limpo.startsWith("-") ? `−${limpo.slice(1)}` : limpo;
}

function cabecalho(campo: CampoId): string {
  const c = CAMPO[campo];
  return `${c.rotulo} (${c.unidade})`;
}

/** Uma tabela por grupo (linhas = dias, rodapé = total do grupo) e, no fim, o total do período. */
export function Tabelas({ dados, campos }: { dados: DadosModelo; campos: CampoDoModelo[] }) {
  const ids = campos.map((c) => c.id);
  const agrupado = dados.modelo.agrupar !== "nenhum";
  const larg = `${Math.floor(78 / Math.max(ids.length, 1))}%`;
  return (
    <div className="rel-tabelas">
      {dados.grupos.map((grupo) => (
        <section key={grupo.chave} className="rel-grupo" aria-label={agrupado ? grupo.nome : "Período"}>
          {agrupado ? <h3>{grupo.nome}</h3> : null}
          <div className="rel-tabela">
            <table>
              <thead>
                <tr>
                  <th scope="col" style={{ width: "22%" }}>Dia</th>
                  {ids.map((id) => (
                    <th key={id} scope="col" className="num" style={{ width: larg }}>{cabecalho(id)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {grupo.linhas.map((linha) => (
                  <tr key={linha.data}>
                    <th scope="row">{diaCurto(linha.data)}</th>
                    {ids.map((id) => (
                      <td key={id} className={id === "diferenca" && (linha.valores[id] ?? "").startsWith("-") ? "num rel-menos" : "num"}>
                        {valorTexto(id, linha.valores[id])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">{agrupado ? `Total ${grupo.nome}` : "Total do período"}</th>
                  {ids.map((id) => (
                    <td key={id} className="num">{valorTexto(id, grupo.total[id])}</td>
                  ))}
                </tr>
              </tfoot>
            </table>
          </div>
        </section>
      ))}
      {agrupado ? (
        <div className="rel-tabela rel-total-geral">
          <table aria-label="Total do período, todos os grupos">
            <tbody>
              <tr>
                <th scope="row" style={{ width: "22%" }}>Total do período</th>
                {ids.map((id) => (
                  <td key={id} className="num" style={{ width: larg }}>{valorTexto(id, dados.total[id])}</td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      ) : null}
      {dados.grupos.length === 0 ? <p className="rel-vazio">Nada no período.</p> : null}
    </div>
  );
}

function teto(max: number): number {
  if (max <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(max));
  const passos = [1, 2, 2.5, 5, 10];
  for (const s of passos) if (s * p >= max) return s * p;
  return 10 * p;
}

/** Gráfico por dia dos campos marcados (mesma unidade). Só para ler: números exatos ficam na tabela. */
export function Grafico({ dados, campos, tipo, largura = 900 }: { dados: DadosModelo; campos: CampoDoModelo[]; tipo: TipoGrafico; largura?: number }) {
  const series = campos.filter((c) => c.grafico).slice(0, 4);
  const unidade = unidadeDoGrafico(campos);
  if (!series.length || !unidade || dados.grafico.length === 0) return null;
  const pontos = dados.grafico.map((d) => series.map((s) => Number(d.valores[s.id] ?? 0)));
  const max = teto(Math.max(0, ...pontos.flat()));
  const W = largura, H = 260, esq = 64, dir = 12, topo = 16, base = 220;
  const larguraDia = (W - esq - dir) / dados.grafico.length;
  const y = (v: number) => base - (v / max) * (base - topo);
  const marcas = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max);
  const cada = Math.ceil(dados.grafico.length / Math.max(4, Math.floor((W - esq) / 64)));
  const fmt = (v: number) =>
    unidade === "R$" ? `R$ ${new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 }).format(v)}` : new Intl.NumberFormat("pt-BR").format(v);
  const titulo = series.map((s) => CAMPO[s.id].rotulo.toLowerCase()).join(" e ");
  return (
    <figure className="rel-grafico">
      <figcaption>
        <span className="rel-grafico-titulo">{titulo.charAt(0).toUpperCase() + titulo.slice(1)}, por dia ({unidade})</span>
        <span className="rel-legenda">
          {series.map((s, i) => (
            <span key={s.id}><span aria-hidden="true" className="amostra" style={{ background: CORES[i] }} />{CAMPO[s.id].rotulo}</span>
          ))}
        </span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Gráfico de ${titulo} por dia. Os valores estão na tabela abaixo.`}>
        {marcas.map((m) => (
          <g key={m}>
            <line x1={esq} x2={W - dir} y1={y(m)} y2={y(m)} stroke={m === 0 ? "#c9d2c8" : "#e9eee8"} />
            <text x={esq - 8} y={y(m) + 4} textAnchor="end" fontSize="11" fill="#5b695f">{fmt(m)}</text>
          </g>
        ))}
        {dados.grafico.map((d, i) => {
          const cx = esq + larguraDia * i + larguraDia / 2;
          return (
            <g key={d.data}>
              {tipo === "barras"
                ? series.map((s, k) => {
                    const v = Number(d.valores[s.id] ?? 0);
                    const bw = Math.min(28, (larguraDia * 0.7) / series.length);
                    const x = cx - (bw * series.length + 2 * (series.length - 1)) / 2 + k * (bw + 2);
                    return v > 0 ? (
                      <rect key={s.id} x={x} y={y(v)} width={bw} height={base - y(v)} rx={Math.min(4, bw / 3)} fill={CORES[k]}>
                        <title>{`${CAMPO[s.id].rotulo} em ${diaCurto(d.data)}: ${valorTexto(s.id, d.valores[s.id])}`}</title>
                      </rect>
                    ) : null;
                  })
                : null}
              {i % cada === 0 ? (
                <text x={cx} y={base + 20} textAnchor="middle" fontSize="12" fill="#34403a">{diaCurto(d.data)}</text>
              ) : null}
            </g>
          );
        })}
        {tipo === "linha"
          ? series.map((s, k) => {
              const xy = dados.grafico.map((d, i) => [esq + larguraDia * i + larguraDia / 2, y(Number(d.valores[s.id] ?? 0))] as const);
              return (
                <g key={s.id}>
                  <polyline points={xy.map(([a, b]) => `${a},${b}`).join(" ")} fill="none" stroke={CORES[k]} strokeWidth={2} strokeLinejoin="round" />
                  {xy.map(([a, b], i) => (
                    <circle key={i} cx={a} cy={b} r={4} fill={CORES[k]} stroke="#ffffff" strokeWidth={2}>
                      <title>{`${CAMPO[s.id].rotulo} em ${diaCurto(dados.grafico[i].data)}: ${valorTexto(s.id, dados.grafico[i].valores[s.id])}`}</title>
                    </circle>
                  ))}
                </g>
              );
            })
          : null}
      </svg>
    </figure>
  );
}
