import { createContext, useContext, type ReactNode } from "react";

type Props = {
  title: string;
  description?: string;
  actions?: ReactNode;
};

/**
 * RECIPO-12: uma tela que junta outras (o produto com abas, Clientes e fornecedores) passa por aqui
 * o título que vale e o que vem logo abaixo do cabeçalho (as abas). As telas de dentro não mudam.
 */
export type Cabecalho = { titulo?: string; descricao?: string; abaixo?: ReactNode };
export const CabecalhoContext = createContext<Cabecalho | null>(null);

export function PageHeader({ title, description, actions }: Props) {
  const extra = useContext(CabecalhoContext);
  const descricao = extra?.descricao ?? description;
  return (
    <>
      <header className="gestao-page-header">
        <div>
          <h1>{extra?.titulo ?? title}</h1>
          {descricao ? <p>{descricao}</p> : null}
        </div>
        {actions ? <div>{actions}</div> : null}
      </header>
      {extra?.abaixo ?? null}
    </>
  );
}
