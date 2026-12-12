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

export interface StockSummary {
  active_products: number;
  low_stock_count: number;
  out_of_stock_count: number;
  /** null for staff. */
  stock_value: string | null;
  unpriced_products: number;
  low_stock: Product[];
}

// ── bookkeeping (Phase 4) ───────────────────────────────────────────

export type TransactionType = "sale" | "purchase" | "income" | "expense";
export type PaymentMethod = "cash" | "qr_wallet" | "bank" | "other";
export type ExpenseCategory = "rent" | "salary" | "transport" | "utilities" | "supplies" | "repairs" | "marketing" | "other";
export type IncomeCategory = "service" | "commission" | "interest" | "other";
export type CreatedVia = "manual" | "assistant_text" | "assistant_voice";

export interface ItemInput {
  product_id?: string;
  /** Free-text line only. */
  name?: string;
  unit?: Unit;
  quantity: string;
  /** Product lines default to the product's price. */
  unit_price?: string;
}

/** The client never sends totals — the server computes them. */
export interface TransactionInput {
  type: TransactionType;
  items?: ItemInput[];
  amount?: string;
  category?: ExpenseCategory | IncomeCategory;
  payment_method: PaymentMethod;
  party_name?: string | null;
  note?: string | null;
  /** Omit for "now". */
  occurred_at?: string;
}

export interface TransactionItem {
  line_no: number;
  product_id: string | null;
  product_name: string;
  unit: Unit;
  quantity: string;
  unit_price: string;
  line_total: string;
  /** null for staff. */
  unit_cost_at_time: string | null;
}

export interface Transaction {
  id: string;
  type: TransactionType;
  occurred_at: string;
  /** BS date in Nepal time, "2083-08-27". */
  occurred_bs: string;
  total_amount: string;
  category: string | null;
  payment_method: PaymentMethod;
  party_name: string | null;
  note: string | null;
  status: "posted" | "voided";
  voided_at: string | null;
  void_reason: string | null;
  voided_by_name: string | null;
  created_by_name: string | null;
  created_via: CreatedVia;
  created_at: string;
  description: string | null;
  item_count: number;
}

export interface TransactionDetail extends Transaction {
  items: TransactionItem[];
}

export interface TransactionPage {
  items: Transaction[];
  next_cursor: string | null;
}

export interface DaySummary {
  date: string;
  bs_date: string;
  sales: string;
  income: string;
  expenses: string;
}

export interface Summary {
  period: "day" | "month";
  start_date: string;
  end_date: string;
  bs_year: number;
  bs_month: number;
  bs_day: number | null;
  sales: string;
  income: string;
  expenses: string;
  transaction_count: number;
  /** Owner only — null for staff. */
  purchases: string | null;
  money_in: string | null;
  money_out: string | null;
  cost_of_goods_sold: string | null;
  profit: string | null;
  unpriced_sale_lines: number | null;
  days: DaySummary[] | null;
}

export interface Dashboard {
  stock: StockSummary;
  money: {
    today: Summary;
    recent: Transaction[];
  };
}
