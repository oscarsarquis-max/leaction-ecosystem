import { useEffect, useState } from "react";
import { useGestao } from "../contexto";
import { listarModelos, textoDoErro } from "../lib/api";
import { Button } from "../shell/Button";
import { Card } from "../shell/Card";
import { PageHeader } from "../shell/PageHeader";
import { PAPEIS, PERIODICIDADES, type ModeloSalvo } from "./modelos";
import "./relatorios.css";

function quemVe(papeis: string[]): string {
  if (papeis.length === PAPEIS.length) return "Todos";
  const nomes = PAPEIS.filter((p) => papeis.includes(p.id)).map((p, i) => (i === 0 ? p.rotulo : p.rotulo.toLowerCase()));
  return nomes.join(" e ");
}

function dataCurtaDe(iso: string): string {
  const [, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}`;
}

/** Relatórios: os prontos do Recipo e os que a padaria montou, no mesmo nível. */
export function ListaRelatorios() {
  const { navegar, pode } = useGestao();
  const [modelos, setModelos] = useState<ModeloSalvo[] | null>(null);
  const [falha, setFalha] = useState<string | null>(null);
  const podeCriar = pode("gerenciar_usuarios");

  useEffect(() => {
    listarModelos()
      .then((r) => setModelos(r.modelos))
      .catch((erro) => setFalha(textoDoErro(erro)));
  }, []);

  function ir(e: React.MouseEvent, para: string) {
    e.preventDefault();
    navegar(para);
  }

  return (
    <main className="fluxo-pagina rel-pagina">
      <PageHeader
        title="Relatórios"
        description="Os prontos do Recipo e os que a padaria montou, lado a lado. Ao abrir, você escolhe a data."
        actions={podeCriar ? <Button variant="primary" onClick={() => navegar("/relatorios/novo")}>Novo relatório</Button> : undefined}
      />
      {falha ? <Card className="fluxo-vazio"><p role="alert">{falha}</p></Card> : null}
      <div className="rel-tabela rel-lista-tabela">
        <table>
          <thead>
            <tr>
              <th scope="col" style={{ width: "42%" }}>Relatório</th>
              <th scope="col" style={{ width: "18%" }}>Origem</th>
              <th scope="col" style={{ width: "12%" }}>Período</th>
              <th scope="col" style={{ width: "16%" }}>Quem vê</th>
              <th scope="col" style={{ width: "12%" }}>Ações</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">
                <a href="/relatorios/resumo" onClick={(e) => ir(e, "/relatorios/resumo")} className="rel-nome">Resumo do dia</a>
                <span className="rel-desc">Produção, ingredientes gastos, vendas, compras e estoque.</span>
              </th>
              <td><span className="rel-selo recipo">Pronto do Recipo</span></td>
              <td>Diária</td>
              <td>Todos</td>
              <td><a href="/relatorios/resumo" onClick={(e) => ir(e, "/relatorios/resumo")}>Abrir</a></td>
            </tr>
            {(modelos ?? []).map((m) => (
              <tr key={m.id}>
                <th scope="row">
                  <a href={`/relatorios/${m.id}`} onClick={(e) => ir(e, `/relatorios/${m.id}`)} className="rel-nome">{m.titulo}</a>
                  <span className="rel-desc">{m.campos.length} {m.campos.length === 1 ? "campo" : "campos"}{m.agrupar !== "nenhum" ? " · agrupado" : ""}</span>
                </th>
                <td>
                  <span className="rel-selo personalizado">Personalizado</span>
                  <span className="rel-autor">criado por {m.criado_por} em {dataCurtaDe(m.criado_em)}</span>
                </td>
                <td>{PERIODICIDADES.find((p) => p.id === m.periodicidade)?.rotulo ?? m.periodicidade}</td>
                <td>{quemVe(m.papeis)}</td>
                <td className="rel-acoes-linha">
                  <a href={`/relatorios/${m.id}`} onClick={(e) => ir(e, `/relatorios/${m.id}`)}>Abrir</a>
                  {m.editavel ? (
                    <>
                      {" "}<span aria-hidden="true">·</span>{" "}
                      <a href={`/relatorios/${m.id}/editar`} onClick={(e) => ir(e, `/relatorios/${m.id}/editar`)}>Editar</a>
                    </>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {modelos && modelos.length === 0 ? (
        <p className="rel-vazio">
          {podeCriar ? "Nenhum relatório da padaria ainda. Use Novo relatório para montar o primeiro." : "Nenhum relatório da padaria para o seu papel."}
        </p>
      ) : (
        <p className="rel-vazio">Cada pessoa vê só os relatórios do seu papel. Os personalizados só o dono edita ou apaga.</p>
      )}
    </main>
  );
}
