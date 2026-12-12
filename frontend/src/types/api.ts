// Mirrors backend/app/schemas. Money and quantities arrive as decimal STRINGS.

export type DatabaseStatus = "ok" | "not_configured" | "error";

export interface HealthResponse {
  status: "ok";
  version: string;
  environment: string;
  database: DatabaseStatus;
}

export type Language = "ne" | "en";
export type Role = "owner" | "staff";
export type BusinessType = "kirana" | "grocery" | "restaurant" | "hotel" | "service" | "other";

export interface User {
  id: string;
  email: string | null;
  full_name: string | null;
  phone: string | null;
  preferred_language: Language;
}

export interface Business {
  id: string;
  name: string;
  name_ne: string | null;
  pan_number: string | null;
  address: string | null;
  phone: string | null;
  business_type: BusinessType;
  default_low_stock_threshold: string;
  created_at: string;
  updated_at: string;
}

export interface Membership {
  business: Business;
  role: Role;
}

export interface Me {
  user: User;
  membership: Membership | null;
}

export interface Member {
  user_id: string;
  email: string | null;
  full_name: string | null;
  role: Role;
  is_active: boolean;
  joined_at: string;
}

export type BusinessInput = Partial<
  Pick<Business, "name" | "name_ne" | "pan_number" | "address" | "phone" | "business_type">
>;

// ── inventory (Phase 3) ─────────────────────────────────────────────

export type Unit = "pcs" | "kg" | "g" | "ltr" | "ml" | "packet" | "box" | "plate" | "service";
export type MovementReason = "opening" | "purchase" | "sale" | "adjustment" | "damage" | "return" | "void_reversal";
export type StockAction = "in" | "out" | "count";

export interface Category {
  id: string;
  name: string;
  name_ne: string | null;
  sort_order: number;
}

export interface Product {
  id: string;
  category_id: string | null;
  category_name: string | null;
  name: string;
  name_ne: string | null;
  aliases: string[];
  unit: Unit;
  selling_price: string | null;
  /** null for staff — cost prices are owner-only. */
  purchase_price: string | null;
  low_stock_threshold: string | null;
  effective_low_stock_threshold: string;
  track_stock: boolean;
  is_active: boolean;
  quantity_on_hand: string;
  is_low_stock: boolean;
  last_movement_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProductInput {
  name?: string;
  name_ne?: string | null;
  aliases?: string[];
  category_id?: string | null;
  unit?: Unit;
  selling_price?: string | null;
  purchase_price?: string | null;
  low_stock_threshold?: string | null;
  track_stock?: boolean;
  is_active?: boolean;
  /** Create only. */
  opening_stock?: string;
}

export interface ProductDeleteResult {
  result: "deleted" | "deactivated";
  product: Product | null;
}

export interface StockChangeInput {
  action: StockAction;
  quantity: string;
  reason?: "purchase" | "return" | "opening" | "damage" | "adjustment";
  unit_cost?: string | null;
  note?: string | null;
}

export interface Movement {
  id: string;
  quantity_delta: string;
  reason: MovementReason;
  unit_cost: string | null;
  note: string | null;
  created_via: "manual" | "assistant_text" | "assistant_voice";
  created_by_name: string | null;
  created_at: string;
}

export interface Dashboard {
  stock: {
    active_products: number;
    low_stock_count: number;
    out_of_stock_count: number;
    /** null for staff. */
    stock_value: string | null;
    unpriced_products: number;
    low_stock: Product[];
  };
}
