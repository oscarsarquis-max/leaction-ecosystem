export type Money = {
  cents: number | null;
  currency: string;
};

export type PublicVariant = {
  id: string;
  display_name: string;
  presentation_type: "weight" | "pack" | string;
  net_weight_grams: number | null;
  units_per_pack: number | null;
  pack_label: string | null;
  price: Money;
};

export type PublicIngredient = {
  name: string;
};

export type PublicProduct = {
  name: string;
  slug: string;
  short_description: string;
  long_description?: string | null;
  image_url: string | null;
  image_alt: string;
  image_caption?: string;
  is_available: boolean;
  from_price: Money;
  price_is_from: boolean;
  variants: PublicVariant[];
  ingredients?: PublicIngredient[];
  allergen_note?: string;
  /** KIT1: "kit" = kit promocional (escolha de sabores); ausente = pão da vitrine. */
  kind?: "bread" | "kit";
  /** Moldura do kit na vitrine: "natal" ou "padrao". */
  promo_theme?: string | null;
};

/** Sabor da vitrine que pode entrar num kit (a Focaccia não entra). */
export type KitFlavor = {
  slug: string;
  name: string;
};

export type PublicKitList = {
  items: PublicProduct[];
  flavors: KitFlavor[];
};

export type PublicProductList = {
  items: PublicProduct[];
  page: number;
  page_size: number;
  total: number;
};

export type CustomSelection = {
  doughTypeId: string;
  breadShapeId: string;
  ingredientIds: string[];
  doughName: string;
  shapeName: string;
  ingredientNames: string[];
  flourId?: string;
  flourName?: string;
  weightGrams: number;
  unitCents: number;
};

export type SelectionLine = {
  key: string;
  slug: string;
  variantId: string;
  quantity: number;
  adaptation?: AdaptationDraft | null;
  custom?: CustomSelection | null;
  /** KIT1: um sabor por pão do kit, na ordem escolhida. */
  kitChoices?: KitFlavor[] | null;
};

export type AdaptationDraft = {
  text: string;
  reason: "" | "preference" | "dietary_restriction";
};

export type ResolvedLine = {
  key: string;
  slug: string;
  variantId: string;
  quantity: number;
  productName: string;
  variantName: string;
  packLabel: string | null;
  unitCents: number;
  lineCents: number;
  available: boolean;
  notice: string | null;
  reviewTarget?: "flour" | "preparation" | null;
  adaptation?: AdaptationDraft | null;
  custom?: CustomSelection | null;
  kitChoices?: KitFlavor[] | null;
};
