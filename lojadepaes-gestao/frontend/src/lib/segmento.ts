import { useContext } from "react";
import { GestaoContext } from "../contexto";

export type Segmento = "padaria" | "restaurante";

/**
 * RECIPO-10: o tipo de negócio da organização da sessão. Sem a informação (servidor antigo, fora do contexto), vale padaria,
 * que é como tudo funcionava antes. Em restaurante, somem só os campos que são de panificação (% do padeiro, formato do pão,
 * inóculo, padrões de massa); nenhuma conta muda.
 */
export function usePanificacao(): boolean {
  const ctx = useContext(GestaoContext);
  return ctx?.sessao.organizacao?.segmento !== "restaurante";
}
