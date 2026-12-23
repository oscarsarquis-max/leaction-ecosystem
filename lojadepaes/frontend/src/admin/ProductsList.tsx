import type { FormEvent } from "react";
import { CatalogOverview } from "./CatalogOverview";
import type { AdminProductList } from "./productTypes";

type Filters = { query: string; status: string; available: string };

type ListProps = {
  filters: Filters;
  data: AdminProductList | null;
  loading: boolean;
  error: string | null;
  onChange: (filters: Filters) => void;
  onSubmit: (event: FormEvent) => void;
  onNew: () => void;
  onOpen: (id: string) => void;
  onPage: (page: number) => void;
  onRefresh: () => void;
};

/**
 * Produtos numa visão só, na ordem da loja: destaque (kits), vitrine 1–10 e fora da vitrine.
 * Filtros e paginação antigos deram lugar à busca dentro de "Fora da vitrine".
 */
export function ProductsList({ data, error, onNew, onOpen, onRefresh }: ListProps) {
  return (
    <section className="admin-page d2 cat-page">
      <header className="cat-head">
        <h1>Produtos</h1>
        <button type="button" className="admin-primary" onClick={onNew}>
          + Novo produto
        </button>
      </header>
      {error ? (
        <p className="d2-alert" role="alert">
          {error}
        </p>
      ) : null}
      <CatalogOverview onOpen={onOpen} refreshToken={data?.total ?? 0} onChanged={onRefresh} />
    </section>
  );
}
