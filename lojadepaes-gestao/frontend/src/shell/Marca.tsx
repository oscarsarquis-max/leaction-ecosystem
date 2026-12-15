import horizontal from "../assets/recipo-horizontal.svg";
import horizontalEscuro from "../assets/recipo-horizontal-escuro.svg";
import simbolo from "../assets/recipo-simbolo.svg";
import simboloEscuro from "../assets/recipo-simbolo-escuro.svg";
import logoImpressao from "../assets/recipo-horizontal-1200.png";

type Props = {
  /** Altura em px: 64 na lateral, 40 (símbolo) na barra do celular, 96 no login. O desenho é largo (2,93 : 1). */
  altura: number;
  className?: string;
  /** Menu recolhido: só o símbolo, na mesma altura. */
  simbolo?: boolean;
  /** Fundo escuro: a versão clara do desenho. */
  escuro?: boolean;
};

/** Marca do Recipo. Os arquivos antigos da Loja de Pães continuam no repositório. */
export function Marca({ altura, className, simbolo: soSimbolo = false, escuro = false }: Props) {
  const src = soSimbolo ? (escuro ? simboloEscuro : simbolo) : escuro ? horizontalEscuro : horizontal;
  return (
    <img
      className={["gestao-logo", className].filter(Boolean).join(" ")}
      src={src}
      alt="Recipo"
      height={altura}
      style={{ height: altura, width: "auto" }}
      draggable={false}
    />
  );
}

/** Cabeçalho de impressão: o PNG de 1200 px, na altura do logo que a folha já usava. */
export function MarcaImpressao({ altura }: { altura: number }) {
  return (
    <img
      className="gestao-logo"
      src={logoImpressao}
      alt="Recipo"
      height={altura}
      style={{ height: altura, width: "auto" }}
      draggable={false}
    />
  );
}
