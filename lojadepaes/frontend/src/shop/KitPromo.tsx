import { useEffect, useId, useMemo, useState } from "react";
import { formatCents } from "../lib/money";
import { useCart } from "./CartContext";
import { fetchKits } from "./catalogApi";
import type { KitFlavor, PublicProduct, PublicVariant } from "./types";
import "./kit-promo.css";

/**
 * KIT1 — kit promocional no topo da vitrine (ex.: "Kit de Natal").
 * O cliente escolhe o tamanho (1 ou 2 pães) e um sabor da vitrine para cada pão.
 * Os sabores vêm do servidor, que já deixa de fora o que não pode entrar (a Focaccia).
 */

const ORDINAIS = ["1º", "2º", "3º", "4º", "5º", "6º"];

export function unitsOf(variant: PublicVariant | undefined): number {
  if (!variant) return 1;
  if (variant.presentation_type === "pack" && variant.units_per_pack && variant.units_per_pack > 0) {
    return Math.min(variant.units_per_pack, ORDINAIS.length);
  }
  return 1;
}

function themeOf(product: PublicProduct): "natal" | "padrao" {
  return product.promo_theme === "natal" ? "natal" : "padrao";
}

function Bow() {
  return (
    <svg className="kit-bow" viewBox="0 0 120 70" aria-hidden="true" focusable="false">
      <path d="M60 30 C 30 2, 4 18, 18 40 C 26 52, 48 42, 60 30 Z" fill="#9e1f18" />
      <path d="M60 30 C 90 2, 116 18, 102 40 C 94 52, 72 42, 60 30 Z" fill="#b3261e" />
      <path d="M56 34 L 40 68 L 50 62 L 56 70 L 62 36 Z" fill="#8f1b15" />
      <path d="M64 34 L 80 68 L 70 62 L 64 70 L 58 36 Z" fill="#a8281f" />
      <ellipse cx="60" cy="31" rx="9" ry="8" fill="#7e1712" />
      <path d="M30 22 C 40 16, 48 22, 56 28" stroke="#d9534a" strokeWidth="2" fill="none" opacity=".6" />
      <path d="M90 22 C 80 16, 72 22, 64 28" stroke="#d9534a" strokeWidth="2" fill="none" opacity=".6" />
    </svg>
  );
}

type KitCardProps = {
  product: PublicProduct;
  flavors: KitFlavor[];
};

export function KitCard({ product, flavors }: KitCardProps) {
  const cart = useCart();
  const id = useId();
  const variants = useMemo(
    () => product.variants.filter((variant) => (variant.price.cents ?? 0) > 0),
    [product.variants],
  );
  const [variantId, setVariantId] = useState(() => variants[variants.length - 1]?.id ?? "");
  const variant = variants.find((item) => item.id === variantId) ?? variants[0];
  const units = unitsOf(variant);
  const [choices, setChoices] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const theme = themeOf(product);

  const picked = Array.from({ length: units }, (_, index) => choices[index] ?? "");
  const complete = picked.every(Boolean);
  const soldOut = !product.is_available || !variant || flavors.length === 0;

  function addToCart() {
    if (!variant || soldOut) return;
    if (!complete) {
      setError(units === 1 ? "Escolha o sabor do pão." : "Escolha o sabor de cada pão.");
      return;
    }
    const chosen = picked
      .map((slug) => flavors.find((flavor) => flavor.slug === slug))
      .filter((flavor): flavor is KitFlavor => Boolean(flavor));
    setError(null);
    cart.addKit(product.slug, variant.id, chosen, 1);
  }

  return (
    <article className={`kit-card kit-card--${theme}`} aria-labelledby={`${id}-title`}>
      {theme === "natal" ? <Bow /> : null}
      <div className="kit-inner">
        <div className="kit-photo">
          {product.image_url ? (
            <img src={product.image_url} alt={product.image_alt} loading="eager" />
          ) : (
            <div className="kit-photo-empty" aria-hidden="true" />
          )}
        </div>
        <div className="kit-info">
          <p className="kit-eyebrow">{theme === "natal" ? "Presente de Natal" : "Promoção"}</p>
          <h2 id={`${id}-title`} className="kit-title">
            {product.name}
          </h2>
          {product.short_description ? <p className="kit-desc">{product.short_description}</p> : null}

          {variants.length > 1 ? (
            <div className="kit-sizes" role="radiogroup" aria-label="Tamanho do kit">
              {variants.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  role="radio"
                  aria-checked={item.id === variant?.id}
                  className="kit-size"
                  onClick={() => {
                    setVariantId(item.id);
                    setError(null);
                  }}
                >
                  <span>{item.display_name}</span>
                  <strong>{formatCents(item.price.cents ?? 0)}</strong>
                </button>
              ))}
            </div>
          ) : variant ? (
            <p className="kit-price-one">
              <span>{variant.display_name}</span>
              <strong>{formatCents(variant.price.cents ?? 0)}</strong>
            </p>
          ) : null}

          <fieldset className="kit-flavors" disabled={soldOut}>
            <legend>{units === 1 ? "Sabor do pão" : "Sabores dos pães"}</legend>
            {picked.map((value, index) => (
              <label key={index} className="kit-flavor">
                <span>{units === 1 ? "Pão" : `${ORDINAIS[index]} pão`}</span>
                <select
                  value={value}
                  onChange={(event) => {
                    const next = [...picked];
                    next[index] = event.target.value;
                    setChoices(next);
                    setError(null);
                  }}
                >
                  <option value="">Escolha o sabor</option>
                  {flavors.map((flavor) => (
                    <option key={flavor.slug} value={flavor.slug}>
                      {flavor.name}
                    </option>
                  ))}
                </select>
              </label>
            ))}
            <p className="kit-note">Qualquer pão da vitrine; cada pão pode ter um sabor.</p>
          </fieldset>

          <button type="button" className="kit-add" disabled={soldOut} onClick={addToCart}>
            {soldOut
              ? "Esgotado no momento"
              : `Pôr no carrinho · ${formatCents(variant?.price.cents ?? 0)}`}
          </button>
          {error ? (
            <p className="kit-error" role="alert">
              {error}
            </p>
          ) : null}
        </div>
      </div>
    </article>
  );
}

/** Página própria do kit (/paes/<slug>): o mesmo cartão, com os sabores do servidor. */
export function KitProductView({ product }: { product: PublicProduct }) {
  const [flavors, setFlavors] = useState<KitFlavor[] | null>(null);
  useEffect(() => {
    let cancelled = false;
    fetchKits()
      .then((data) => {
        if (!cancelled) setFlavors(data.flavors ?? []);
      })
      .catch(() => {
        if (!cancelled) setFlavors([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);
  if (flavors === null) return <p>Carregando o kit…</p>;
  return <KitCard product={product} flavors={flavors} />;
}

/** Faixa do topo da página principal: só aparece quando há kit publicado. */
export function KitPromo() {
  const [state, setState] = useState<{ items: PublicProduct[]; flavors: KitFlavor[] } | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchKits()
      .then((data) => {
        if (!cancelled) setState({ items: data.items ?? [], flavors: data.flavors ?? [] });
      })
      .catch(() => {
        if (!cancelled) setState({ items: [], flavors: [] });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!state || state.items.length === 0) return null;
  return (
    <section className="kit-promo" aria-label="Kits da estação">
      {state.items.map((product) => (
        <KitCard key={product.slug} product={product} flavors={state.flavors} />
      ))}
    </section>
  );
}
