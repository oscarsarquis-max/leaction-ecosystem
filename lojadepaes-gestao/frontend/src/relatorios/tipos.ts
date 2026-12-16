/**
 * RECIPO-REL-01 · contrato do Resumo do dia ou do período.
 * Todo número que soma ou tem centavos chega como string decimal, sem arredondar; a tela só formata.
 * Quantidades na unidade base do ingrediente (g, ml, un). Contagens de unidades de produto são inteiras.
 */

export type ProducaoItem = {
  produto_id: string;
  produto: string;
  /** Soma das unidades planejadas das ordens não canceladas. */
  planejado: number;
  /** Soma do que saiu do forno nas ordens concluídas; null se nenhuma ordem do produto foi concluída. */
  produzido: number | null;
  /** produzido − planejado das ordens concluídas. */
  diferenca: number | null;
  /** Ingredientes das ordens concluídas, pela escala da comanda × custo do lote (R$). */
  custo: string | null;
  /** custo ÷ produzido: já inclui o que se perdeu. */
  custo_unidade: string | null;
  custo_parcial: boolean;
};

export type OrdemPendente = {
  ordem_id: string;
  data: string;
  fornada: string;
  produto: string;
  unidades: number;
  situacao_rotulo: string;
};

export type ConsumoItem = {
  ingrediente_id: string;
  nome: string;
  unidade_base: "g" | "ml" | "un" | string;
  quantidade: string;
  /** null quando o ingrediente não tem custo nos lotes. */
  custo: string | null;
};

export type VendaItem = {
  produto_id: string;
  produto: string;
  produzido: number | null;
  vendido: string;
  preco: string;
  valor: string;
  /** produzido − vendido, só quando há os dois. */
  sobra: string | null;
};

export type CompraItem = {
  entrada_id: string;
  data: string;
  fornecedor: string | null;
  linhas: number;
  valor: string | null;
};

export type AbaixoMinimo = { ingrediente_id: string; nome: string; unidade_base: string; saldo: string; minimo: string };
export type Vencendo = { ingrediente_id: string; nome: string; lote: string; validade: string; saldo: string; unidade_base: string };

export type ResumoRelatorio = {
  de: string;
  ate: string;
  hoje: string;
  /** O período inclui hoje: os números ainda mudam. */
  dia_aberto: boolean;
  organizacao: string;
  gerado_em: string;
  destaques: {
    planejado: number;
    produzido: number;
    ordens_concluidas: number;
    ordens_pendentes: number;
    custo_producao: string | null;
    custo_parcial: boolean;
    vendido: string | null;
    compras: string;
    abaixo_minimo: number;
    vencendo: number;
  };
  producao: { itens: ProducaoItem[]; pendentes: OrdemPendente[] };
  consumo: { itens: ConsumoItem[]; total_custo: string | null; custo_parcial: boolean; avisos: string[] };
  /** null: a padaria não lança vendas no Recipo (ex.: vendas vêm da Loja). */
  vendas: { dias_lancados: number; dias_no_periodo: number; itens: VendaItem[]; total: string | null } | null;
  compras: { itens: CompraItem[]; total: string; sem_valor: number };
  /** Foto de agora, não do período. */
  estoque: { abaixo_minimo: AbaixoMinimo[]; vencendo: Vencendo[] };
  avisos: string[];
};

export type VendasDiaLinha = {
  produto_id: string;
  produto: string;
  produzido: number | null;
  vendido: string | null;
  preco: string | null;
  preco_sugerido: string | null;
};

export type VendasDia = { data: string; editavel: boolean; lancado_por: string | null; lancado_em: string | null; linhas: VendasDiaLinha[] };

export type VendasDiaEnvio = { data: string; linhas: { produto_id: string; vendido: string; preco: string }[] };
