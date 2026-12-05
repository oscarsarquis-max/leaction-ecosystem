import { useEffect, useRef, useState } from "react";
import {
  buscarUmidade,
  editarIngrediente,
  textoDoErro,
  type AguaSugerida,
  type IngredienteDetalhe,
  type PapelAgua,
  type UmidadeReferencia,
} from "../lib/api";
import { fonteCompleta, normalizarPct, pctTexto } from "../lib/agua";
import { Button } from "./Button";

type Props = {
  ingredienteId: string;
  nome: string;
  atual: string | null;
  fonte: string | null;
  sugerida: AguaSugerida | null;
  papel?: PapelAgua;
  podeEditar: boolean;
  onGravado: (novo: IngredienteDetalhe) => void;
};

/** Teor de água do ingrediente: mostra o gravado ou a sugestão da TACO, e deixa usar, escolher outra linha ou informar. */
export function AguaTaco({ ingredienteId, nome, atual, fonte, sugerida, papel = null, podeEditar, onGravado }: Props) {
  const [editando, setEditando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  async function gravar(agua_pct: string | null, agua_fonte: string | null) {
    setEnviando(true);
    setErro(null);
    try {
      const novo = await editarIngrediente(ingredienteId, { agua_pct, agua_fonte });
      setEditando(false);
      onGravado(novo);
    } catch (falha) {
      setErro(textoDoErro(falha));
    } finally {
      setEnviando(false);
    }
  }

  if (papel === "agua") return <p className="agua-taco sub">Conta inteira: é água.</p>;
  if (papel === "farinha") return <p className="agua-taco sub">Farinha conta como seca na hidratação.</p>;
  if (papel === "preparo") return <p className="agua-taco sub">A água vem da receita deste preparo.</p>;

  if (editando) {
    return (
      <EditarAgua
        nome={nome}
        atual={atual}
        fonteAtual={fonte}
        sugerida={sugerida}
        enviando={enviando}
        erro={erro}
        onCancelar={() => {
          setEditando(false);
          setErro(null);
        }}
        onGravar={gravar}
      />
    );
  }

  return (
    <div className="agua-taco">
      {atual != null ? (
        <p>
          <strong>{pctTexto(atual)}</strong>
          {fonte ? <span className="sub"> · {fonte === "manual" ? "informado à mão" : fonte}</span> : null}
        </p>
      ) : sugerida ? (
        <p>
          <span className="agua-sugere">TACO sugere</span> <strong>{pctTexto(sugerida.pct)}</strong>
          <span className="sub"> · {sugerida.descricao}{sugerida.numero != null ? ` (nº ${sugerida.numero})` : ` (${sugerida.fonte})`}</span>
        </p>
      ) : (
        <p className="sub">Não informado: não entra na hidratação.</p>
      )}
      {erro ? (
        <p role="alert" className="form-erro">
          {erro}
        </p>
      ) : null}
      {podeEditar ? (
        <div className="agua-acoes">
          {atual == null && sugerida ? (
            <Button
              variant="primary"
              disabled={enviando}
              onClick={() => void gravar(sugerida.pct, fonteCompleta(sugerida.fonte, sugerida.numero))}
            >
              {`Usar ${pctTexto(sugerida.pct)}`}
            </Button>
          ) : null}
          <Button disabled={enviando} onClick={() => setEditando(true)}>
            {atual != null ? "Alterar" : sugerida ? "Escolher outro" : "Informar"}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function EditarAgua({
  nome,
  atual,
  fonteAtual,
  sugerida,
  enviando,
  erro,
  onCancelar,
  onGravar,
}: {
  nome: string;
  atual: string | null;
  fonteAtual: string | null;
  sugerida: AguaSugerida | null;
  enviando: boolean;
  erro: string | null;
  onCancelar: () => void;
  onGravar: (pct: string | null, fonte: string | null) => void;
}) {
  const [busca, setBusca] = useState(nome);
  const [resultados, setResultados] = useState<UmidadeReferencia[] | null>(null);
  const [buscaFalhou, setBuscaFalhou] = useState(false);
  const [escolhida, setEscolhida] = useState<UmidadeReferencia | null>(null);
  const [texto, setTexto] = useState(atual != null ? atual.replace(".", ",") : "");
  const pedido = useRef(0);

  useEffect(() => {
    const termo = busca.trim();
    if (termo.length < 2) {
      setResultados(null);
      return;
    }
    const meu = ++pedido.current;
    const espera = window.setTimeout(() => {
      buscarUmidade(termo)
        .then((lista) => {
          if (meu !== pedido.current) return;
          setResultados(lista);
          setBuscaFalhou(false);
        })
        .catch(() => {
          if (meu === pedido.current) setBuscaFalhou(true);
        });
    }, 250);
    return () => window.clearTimeout(espera);
  }, [busca]);

  const normalizado = texto.trim() === "" ? null : normalizarPct(texto);
  const invalido = texto.trim() !== "" && normalizado == null;
  // A fonte só é da TACO se o número digitado for exatamente o da linha escolhida.
  const daReferencia = escolhida && normalizado != null && Number(escolhida.umidade_pct) === Number(normalizado);
  // Sem escolher outra linha e sem mudar o número, a fonte gravada continua a mesma.
  const mantem = !escolhida && atual != null && normalizado != null && Number(atual) === Number(normalizado);
  const fonte = daReferencia && escolhida ? fonteCompleta(escolhida.fonte, escolhida.numero) : mantem && fonteAtual ? fonteAtual : "manual";

  return (
    <form
      className="agua-editar"
      onSubmit={(event) => {
        event.preventDefault();
        if (normalizado == null || invalido) return;
        onGravar(daReferencia && escolhida ? escolhida.umidade_pct : mantem && atual != null ? atual : normalizado, fonte);
      }}
    >
      <label className="gestao-field">
        <span>Procurar na TACO</span>
        <input type="search" value={busca} onChange={(e) => setBusca(e.target.value)} autoComplete="off" />
      </label>
      {buscaFalhou ? <p className="sub">Não foi possível buscar na TACO agora. Dá para informar o valor à mão.</p> : null}
      {resultados && resultados.length === 0 ? <p className="sub">Nada na TACO com esse nome. Tente outra palavra.</p> : null}
      {resultados && resultados.length > 0 ? (
        <ul className="agua-resultados" aria-label="Linhas da TACO">
          {resultados.map((r) => {
            const marcada = escolhida?.descricao === r.descricao && escolhida?.numero === r.numero;
            return (
              <li key={`${r.numero ?? r.fonte}-${r.descricao}`}>
                <button
                  type="button"
                  className={`agua-resultado${marcada ? " marcada" : ""}`}
                  aria-pressed={marcada}
                  onClick={() => {
                    setEscolhida(r);
                    setTexto(r.umidade_pct.replace(".", ","));
                  }}
                >
                  <span>{r.descricao}</span>
                  <strong>{pctTexto(r.umidade_pct)}</strong>
                  <span className="sub">{r.numero != null ? `TACO nº ${r.numero}` : r.fonte}</span>
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
      <label className="gestao-field agua-campo">
        <span>Água (%)</span>
        <input
          type="text"
          inputMode="decimal"
          value={texto}
          aria-invalid={invalido}
          aria-describedby="agua-ajuda"
          onChange={(e) => setTexto(e.target.value)}
        />
      </label>
      <p id="agua-ajuda" className={invalido ? "form-erro" : "sub"}>
        {invalido
          ? "Use um número de 0 a 100 com até 2 casas, como 75,6."
          : (daReferencia && escolhida) || (mantem && fonte !== "manual")
            ? `Fonte: ${fonte}.`
            : normalizado != null
              ? "Valor informado à mão."
              : sugerida
                ? `A TACO sugere ${pctTexto(sugerida.pct)}.`
                : "Escolha uma linha da TACO ou digite o valor."}
      </p>
      {erro ? (
        <p role="alert" className="form-erro">
          {erro}
        </p>
      ) : null}
      <div className="agua-acoes">
        <Button type="submit" variant="primary" disabled={enviando || normalizado == null}>
          Gravar
        </Button>
        {atual != null ? (
          <Button disabled={enviando} onClick={() => onGravar(null, null)}>
            Tirar da hidratação
          </Button>
        ) : null}
        <Button disabled={enviando} onClick={onCancelar}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}
