import type { Money } from "./types";

export type AdminProductListItem = {
  id: string;
  name: string;
  slug: string;
  editorial_status: string;
  is_available: boolean;
  updated_at: string;
  thumbnail_url: string | null;
  from_price: Money;
  showcase_position?: number | null;
  /** "kit" fica no destaque do topo da loja e nunca ocupa posição da vitrine. */
  kind?: "bread" | "kit";
  promo_theme?: string | null;
};

export type AdminProductList = {
  items: AdminProductListItem[];
  page: number;
  page_size: number;
  total: number;
};

export type AdminIngredient = {
  id: string;
  name: string;
  sort_order: number;
  catalog_ingredient_id: string | null;
};

export type AdminVariant = {
  id: string;
  display_name: string;
  presentation_type: string;
  net_weight_grams: number | null;
  units_per_pack: number | null;
  price: Money;
  is_active: boolean;
  sort_order: number;
  physical_units: number | null;
};

export type AdminMedia = {
  id: string;
  content_type: string;
  width: number;
  height: number;
  url: string;
  public_url: string;
};

export type AdminProductDetail = {
  id: string;
  name: string;
  slug: string;
  short_description: string;
  long_description: string | null;
  featured_image: AdminMedia | null;
  featured_image_alt: string;
  featured_image_caption: string;
  editorial_status: string;
  is_available: boolean;
  fidelity_eligible: boolean;
  /** KIT1 */
  kind?: "bread" | "kit";
  promo_theme?: string | null;
  kit_eligible?: boolean;
  sort_order: number;
  recipe_base_id: string | null;
  created_at: string;
  updated_at: string;
  published_at: string | null;
  ingredients: AdminIngredient[];
  variants: AdminVariant[];
  publication_gaps: string[];
  from_price: Money;
  showcase_position?: number | null;
};

export type VariantDraft = {
  key: string;
  id?: string;
  display_name: string;
  presentation_type: "weight" | "pack";
  net_weight_grams: string;
  units_per_pack: string;
  price_text: string;
  is_active: boolean;
  physical_units: string;
};

export type ProductDraft = {
  name: string;
  slug: string;
  short_description: string;
  long_description: string;
  featured_image_alt: string;
  featured_image_caption: string;
  is_available: boolean;
  fidelity_eligible: boolean;
  kind: "bread" | "kit";
  promo_theme: "natal" | "padrao";
  kit_eligible: boolean;
  sort_order: string;
  recipe_base_id: string;
  ingredients: string[];
  variants: VariantDraft[];
};
