import { useEffect, useMemo, useState } from "react";
import { formatCents } from "../lib/money";
import { AdminApiError, adminRequest } from "./api";
import type { AdminProductList, AdminProductListItem } from "./productTypes";
import type { ShowcaseSlot } from "./ShowcasePanel";
import "./detail2.css";

const SLOTS = 10;

const STATUS: Record<string, string> = {
  draft: "rascunho",
  published: "publicado",
  archived: "arquivado",
};

type Props = {
  onOpen: (id: string) => void;
  /** Muda quando a lista de fora precisa recarregar (ex.: depois de salvar um produto). */
  refreshToken?: string | number;
  onChanged?: () => void;
};

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof AdminApiError ? error.message : fallback;
}

function priceLabel(item: AdminProductListItem | undefined): string {
  if (!item || !item.from_price.cents) return "sem preço à venda";
  return `a partir de ${formatCents(item.from_price.cents)}`;
}

function stateLabel(item: AdminProductListItem | undefined): string {
  if (!item) return "";
  if (item.editorial_status !== "published") return STATUS[item.editorial_status] ?? item.editorial_status;
  return item.is_available ? "no ar" : "indisponível";
}

/**
 * Uma visão só, na ordem em que a cliente vê a loja:
 * 1. destaque do topo (kits e promoções), 2. vitrine 1–10, 3. fora da vitrine.
 */
export function CatalogOverview({ onOpen, refreshToken, onChanged }: Props) {
  const [slots, setSlots] = useState<ShowcaseSlot[] | null>(null);
  const [products, setProducts] = useState<AdminProductListItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  async function refresh() {
    setError(null);
    try {
      const [showcase, list] = await Promise.all([
        adminRequest<{ slots: ShowcaseSlot[] }>("/api/v1/admin/showcase"),
        adminRequest<AdminProductList>("/api/v1/admin/products?page=1&page_size=50"),
      ]);
      setSlots(showcase.slots);
      setProducts(list.items);
    } catch (reason) {
      setError(errorMessage(reason, "Não foi possível carregar a vitrine."));
    }
  }

  useEffect(() => {
    void refresh();
  }, [refreshToken]);

  const byId = useMemo(() => new Map(products.map((item) => [item.id, item])), [products]);
  const inShowcase = useMemo(
    () => new Set((slots ?? []).map((slot) => slot.product_id).filter(Boolean) as string[]),
    [slots],
  );
  const kits = products.filter((item) => item.kind === "kit" && item.editorial_status !== "archived");
  const breads = products.filter((item) => item.kind !== "kit");
  const candidates = breads.filter((item) => item.editorial_status === "published" && !inShowcase.has(item.id));
  const freeSlots = (slots ?? []).filter((slot) => !slot.product_id).map((slot) => slot.position);
  const filled = (slots ?? []).filter((slot) => slot.product_id).length;
  const needle = query.trim().toLowerCase();
  const outsideAll = products
    .filter((item) => !inShowcase.has(item.id) && !(item.kind === "kit" && item.editorial_status !== "archived"))
    .filter((item) => !needle || item.name.toLowerCase().includes(needle))
    .sort((a, b) => {
      const rank = (item: AdminProductListItem) => (item.editorial_status === "published" ? 0 : 1);
      return rank(a) - rank(b) || a.name.localeCompare(b.name, "pt-BR");
    });
  const outside = outsideAll.filter((item) => item.editorial_status !== "archived");
  const archived = outsideAll.filter((item) => item.editorial_status === "archived");

  async function run(key: string, action: () => Promise<{ slots: ShowcaseSlot[] } | void>) {
    setBusy(key);
    setError(null);
    try {
      const result = await action();
      if (result && "slots" in result) setSlots(result.slots);
      onChanged?.();
    } catch (reason) {
      setError(errorMessage(reason, "Não foi possível atualizar a vitrine."));
    } finally {
      setBusy(null);
    }
  }

  const assign = (position: number, productId: string | null) =>
    run(`assign-${position}`, () =>
      adminRequest<{ slots: ShowcaseSlot[] }>(`/api/v1/admin/showcase/slots/${position}`, {
        method: "PUT",
        body: JSON.stringify({ product_id: productId }),
      }),
    );

  const move = (position: number, direction: "up" | "down") =>
    run(`move-${position}`, () =>
      adminRequest<{ slots: ShowcaseSlot[] }>(`/api/v1/admin/showcase/slots/${position}/move`, {
        method: "POST",
        body: JSON.stringify({ direction }),
      }),
    );

  async function remove(item: AdminProductListItem) {
    const message =
      item.editorial_status === "archived"
        ? `Apagar de vez “${item.name}”? Isso não pode ser desfeito.`
        : `Apagar “${item.name}”? Se ele já entrou em algum pedido, ele sai da loja e fica arquivado, para não perder o histórico dos pedidos.`;
    if (!window.confirm(message)) return;
    setNotice(null);
    await run(`delete-${item.id}`, async () => {
      const result = await adminRequest<{ result?: string } | undefined>(`/api/v1/admin/products/${item.id}`, {
        method: "DELETE",
      });
      setNotice(
        result && result.result === "archived"
          ? `“${item.name}” já tinha pedidos: saiu da loja e foi arquivado.`
          : `“${item.name}” foi apagado.`,
      );
      await refresh();
    });
  }

  return (
    <div className="cat">
      {error ? (
        <p className="d2-alert" role="alert">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="d2-note" role="status">
          {notice}
        </p>
      ) : null}
      {!slots && !error ? <p className="admin-muted">Carregando a vitrine…</p> : null}

      <section className="cat-block" aria-labelledby="cat-destaque">
        <h2 id="cat-destaque" className="cat-title">
          1 · Destaque no topo da loja
        </h2>
        {kits.length === 0 ? (
          <p className="admin-muted">Nenhum kit ou promoção. Crie um em “Novo produto” e escolha o tipo Kit.</p>
        ) : null}
        {kits.map((kit) => (
          <div key={kit.id} className={`cat-promo${kit.promo_theme === "natal" ? " is-natal" : ""}`}>
            {kit.thumbnail_url ? <img src={kit.thumbnail_url} alt="" className="cat-thumb is-big" /> : <span className="cat-thumb is-big" />}
            <button type="button" className="cat-main" onClick={() => onOpen(kit.id)}>
              <strong>{kit.name}</strong>
              <small>{priceLabel(kit)}</small>
              <span className={`d2-chip${kit.editorial_status === "published" && kit.is_available ? " is-ok" : " is-off"}`}>
                {kit.editorial_status === "published" ? (kit.is_available ? "No ar" : "Indisponível") : "Rascunho"}
              </span>
            </button>
            <button
              type="button"
              className="cat-del"
              aria-label={`Apagar ${kit.name}`}
              disabled={busy !== null}
              onClick={() => void remove(kit)}
            >
              Apagar
            </button>
          </div>
        ))}
        <p className="cat-hint">Kits e promoções aparecem acima da vitrine e não ocupam posição.</p>
      </section>

      {slots ? (
        <section className="cat-block" aria-labelledby="cat-vitrine">
          <h2 id="cat-vitrine" className="cat-title">
            2 · Vitrine, na ordem da loja ({filled} de {SLOTS})
          </h2>
          <ol className="cat-list">
            {slots.map((slot) => {
              const item = slot.product_id ? byId.get(slot.product_id) : undefined;
              if (!slot.product_id) {
                return (
                  <li key={slot.position} className="cat-row is-free">
                    <span className="cat-pos">{slot.position}</span>
                    <label className="cat-pick">
                      <span>Posição livre</span>
                      <select
                        aria-label={`Escolher pão para a posição ${slot.position}`}
                        value=""
                        disabled={busy !== null || candidates.length === 0}
                        onChange={(event) => event.target.value && void assign(slot.position, event.target.value)}
                      >
                        <option value="">{candidates.length ? "Escolher pão" : "Nenhum pão publicado fora da vitrine"}</option>
                        {candidates.map((candidate) => (
                          <option key={candidate.id} value={candidate.id}>
                            {candidate.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  </li>
                );
              }
              const name = item?.name ?? slot.product?.name ?? "Produto";
              const thumb = item?.thumbnail_url ?? slot.product?.thumbnail_url ?? null;
              return (
                <li key={slot.position} className="cat-row">
                  <span className="cat-pos">{slot.position}</span>
                  {thumb ? <img src={thumb} alt="" className="cat-thumb" /> : <span className="cat-thumb" />}
                  <div className="cat-main">
                    <button type="button" className="cat-name" onClick={() => slot.product_id && onOpen(slot.product_id)}>
                      {name}
                    </button>
                    <small>
                      {priceLabel(item)} · {stateLabel(item)}
                    </small>
                    <button
                      type="button"
                      className="cat-out"
                      disabled={busy !== null}
                      onClick={() => void assign(slot.position, null)}
                    >
                      Tirar da vitrine
                    </button>
                  </div>
                  <div className="cat-arrows">
                    <button
                      type="button"
                      aria-label={`Subir ${name}`}
                      disabled={slot.position === 1 || busy !== null}
                      onClick={() => void move(slot.position, "up")}
                    >
                      ▲
                    </button>
                    <button
                      type="button"
                      aria-label={`Descer ${name}`}
                      disabled={slot.position === SLOTS || busy !== null}
                      onClick={() => void move(slot.position, "down")}
                    >
                      ▼
                    </button>
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      ) : null}

      <section className="cat-block" aria-labelledby="cat-fora">
        <h2 id="cat-fora" className="cat-title">
          3 · Fora da vitrine
        </h2>
        <input
          type="search"
          aria-label="Buscar produto"
          placeholder="Buscar produto"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        {outside.length === 0 ? <p className="admin-muted">Nada fora da vitrine.</p> : null}
        <ul className="cat-list">
          {outside.map((item) => (
            <OutsideRow
              key={item.id}
              item={item}
              busy={busy}
              freeSlot={freeSlots[0]}
              onOpen={onOpen}
              onPlace={(position) => void assign(position, item.id)}
              onRemove={() => void remove(item)}
            />
          ))}
        </ul>
        {archived.length > 0 ? (
          <details className="d2-details">
            <summary>Arquivados ({archived.length})</summary>
            <ul className="cat-list">
              {archived.map((item) => (
                <OutsideRow
                  key={item.id}
                  item={item}
                  busy={busy}
                  freeSlot={undefined}
                  onOpen={onOpen}
                  onPlace={() => undefined}
                  onRemove={() => void remove(item)}
                />
              ))}
            </ul>
          </details>
        ) : null}
      </section>
    </div>
  );
}

function OutsideRow({
  item,
  busy,
  freeSlot,
  onOpen,
  onPlace,
  onRemove,
}: {
  item: AdminProductListItem;
  busy: string | null;
  freeSlot: number | undefined;
  onOpen: (id: string) => void;
  onPlace: (position: number) => void;
  onRemove: () => void;
}) {
  const canPlace = item.editorial_status === "published" && item.kind !== "kit";
  return (
    <li className="cat-row">
      {item.thumbnail_url ? <img src={item.thumbnail_url} alt="" className="cat-thumb" /> : <span className="cat-thumb" />}
      <div className="cat-main">
        <button type="button" className="cat-name" onClick={() => onOpen(item.id)}>
          {item.name}
        </button>
        <small>
          {item.kind === "kit" ? "kit · " : ""}
          {item.editorial_status === "published"
            ? `${priceLabel(item)} · ${item.is_available ? "publicado" : "indisponível"}`
            : STATUS[item.editorial_status] ?? item.editorial_status}
        </small>
        <button
          type="button"
          className="cat-del"
          aria-label={`Apagar ${item.name}`}
          disabled={busy !== null}
          onClick={onRemove}
        >
          {busy === `delete-${item.id}` ? "Apagando…" : "Apagar"}
        </button>
      </div>
      {canPlace ? (
        <button
          type="button"
          className="admin-secondary cat-act"
          disabled={busy !== null || freeSlot === undefined}
          title={freeSlot === undefined ? "A vitrine está cheia: tire um pão antes." : undefined}
          onClick={() => freeSlot !== undefined && onPlace(freeSlot)}
        >
          {freeSlot === undefined ? "Vitrine cheia" : "Pôr na vitrine"}
        </button>
      ) : null}
    </li>
  );
}
