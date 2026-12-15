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

/** Staff added by email before they signed up; they join on first sign-in. */
export interface Invite {
  id: string;
  email: string;
  invited_at: string;
  status: "invited";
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
/** credit = sold on udhaaro (sales only); the customer pays later. */
export type PaymentMethod = "cash" | "qr_wallet" | "bank" | "other" | "credit";
/** How a credit payment came in. */
export type PaidBy = Exclude<PaymentMethod, "credit">;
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
  /** Sale only: taken off the line totals. */
  discount?: string;
  /** Sale only: also issue a PAN bill, in the same step. */
  bill?: BillCustomer;
  /** Credit sales only: who owes the money. */
  customer_id?: string;
  /** Purchase only: paid now. Omit = paid in full; less leaves the rest to pay later. */
  amount_paid?: string;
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
  /** Sales: line totals − discount. */
  total_amount: string;
  discount_amount: string;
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
  /** The sale's valid PAN bill, if any. */
  bill_id: string | null;
  bill_number: string | null;
  /** Credit sales: the customer who owes it. */
  credit_customer_id?: string | null;
  credit_customer_name?: string | null;
}

export interface TransactionDetail extends Transaction {
  items: TransactionItem[];
  /** Purchases paid in part; null when paid in full. */
  purchase_unpaid?: string | null;
  purchase_paid_later?: string | null;
  purchase_still_owed?: string | null;
}

export interface Payable {
  transaction_id: string;
  occurred_at: string;
  occurred_bs: string;
  party_name: string | null;
  description: string | null;
  total_amount: string;
  unpaid_at_purchase: string;
  paid_later: string;
  still_owed: string;
}

export interface Payables {
  total_owed: string;
  items: Payable[];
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

/**
 * Today's profit and cash for the owner's dashboard. Every field is null for staff.
 *   gross_profit = sales − cost_of_goods_sold; operating_profit = gross_profit + income − expenses
 *   cash_in = cash_sales (sales not on credit) + income + credit_received
 *   cash_out = purchases + expenses; net_cash = cash_in − cash_out
 */
export interface TodayProfitCash {
  purchases: string | null;
  /** Part of today's purchases left to pay later. */
  purchases_unpaid?: string | null;
  /** Paid today on earlier unpaid purchases. */
  purchase_payments?: string | null;
  /** All still owed on purchases. */
  payables?: string | null;
  cost_of_goods_sold: string | null;
  gross_profit: string | null;
  operating_profit: string | null;
  unpriced_items: number | null;
  cash_sales: string | null;
  credit_sales: string | null;
  credit_received: string | null;
  cash_in: string | null;
  cash_out: string | null;
  net_cash: string | null;
}

export interface Dashboard {
  stock: StockSummary;
  money: {
    today: Summary;
    recent: Transaction[];
    today_profit_cash: TodayProfitCash;
  };
  credit: CreditSummary;
}

// ── customer credit (udhaaro / बाँकी) ──

export interface Customer {
  id: string;
  name: string;
  phone: string | null;
  address: string | null;
  note: string | null;
  /** What the customer owes now (negative: the shop owes them). */
  balance: string;
  last_entry_at: string | null;
  created_at: string;
}

export type CreditKind = "given" | "received";

export interface CreditEntry {
  id: string;
  customer_id: string;
  kind: CreditKind;
  amount: string;
  occurred_at: string;
  occurred_bs: string;
  payment_method: PaidBy | null;
  note: string | null;
  transaction_id: string | null;
  transaction_description: string | null;
  status: "posted" | "voided";
  voided_at: string | null;
  void_reason: string | null;
  created_by_name: string | null;
  created_via: CreatedVia;
  /** Balance right after this entry; null when voided. */
  running_balance: string | null;
}

export interface CustomerDetail extends Customer {
  total_given: string;
  total_received: string;
  entries: CreditEntry[];
}

export interface CustomerList {
  items: Customer[];
  total_receivable: string;
  customers_owing: number;
}

export interface CreditSummary {
  total_receivable: string;
  customers_owing: number;
  top: Customer[];
}

export interface CustomerInput {
  name: string;
  phone?: string | null;
  address?: string | null;
  note?: string | null;
}

export interface CreditEntryInput {
  kind: CreditKind;
  amount: string;
  payment_method?: PaidBy;
  note?: string | null;
  occurred_at?: string;
}

// ── PAN bills (Phase 5) ──

/** All optional. Without a name, the sale's customer name is used. */
export interface BillCustomer {
  customer_name?: string | null;
  customer_pan?: string | null;
  customer_address?: string | null;
  customer_phone?: string | null;
}

export type BillStatus = "issued" | "cancelled";
export type BillLanguage = "ne" | "en";
export type PaperSize = "a4" | "a5";

export interface Bill {
  id: string;
  transaction_id: string;
  /** "2083/84-000001" */
  bill_number: string;
  fiscal_year: string;
  bill_date: string;
  /** "2083-08-27" */
  bill_date_bs: string;
  issued_at: string;
  issued_by_name: string | null;
  customer_name: string | null;
  total_amount: string;
  status: BillStatus;
  cancelled_at: string | null;
  cancel_reason: string | null;
}

export interface BillItem {
  line_no: number;
  product_id: string | null;
  description: string;
  unit: Unit;
  quantity: string;
  unit_price: string;
  line_total: string;
}

/** No VAT fields — PAN bills only. */
export interface BillDetail extends Bill {
  seller_name: string;
  seller_name_ne: string | null;
  seller_pan: string;
  seller_address: string | null;
  seller_phone: string | null;
  customer_pan: string | null;
  customer_address: string | null;
  customer_phone: string | null;
  payment_method: PaymentMethod;
  subtotal: string;
  discount_amount: string;
  cancelled_by_name: string | null;
  created_via: CreatedVia;
  amount_in_words_en: string;
  amount_in_words_ne: string;
  items: BillItem[];
}

export interface BillPage {
  items: Bill[];
  next_cursor: string | null;
}

// ── AI assistant (Phase 6) ──

export interface AssistantProduct {
  product_id: string;
  name: string;
  name_ne: string | null;
  unit: Unit;
  selling_price: string | null;
  /** null when stock isn't tracked. */
  quantity_on_hand: string | null;
  low_stock: boolean;
}

export interface AssistantTransaction {
  id: string;
  type: TransactionType;
  date_bs: string;
  total_amount: string;
  description: string | null;
  category: string | null;
  party_name: string | null;
  payment_method: PaymentMethod;
}

/** Data straight from the backend's tools — figures are shown from here, not from the model's text. */
export type AssistantCard =
  | { type: "products"; low_stock?: boolean; products: AssistantProduct[] }
  | ({ type: "summary" } & Partial<Omit<Summary, "days">> &
      Pick<Summary, "period" | "sales" | "income" | "expenses" | "transaction_count" | "bs_year" | "bs_month">)
  | { type: "transactions"; transactions: AssistantTransaction[] };

export interface PreviewLine {
  /** null for an item not in the product list (recorded without stock). */
  product_id: string | null;
  unlisted?: boolean;
  name: string;
  name_ne: string | null;
  unit: Unit;
  quantity: string;
  unit_price: string;
  usual_price: string | null;
  line_total: string;
  on_hand: string | null;
  short_of_stock: boolean;
}

/** The customer of a credit record; customer_id is null for one added on confirm. */
export interface PreviewCustomer {
  customer_id: string | null;
  name: string;
  new: boolean;
  balance_before: string;
  balance_after: string;
}

export type ActionPreview =
  | {
      kind: "sale" | "purchase";
      lines: PreviewLine[];
      subtotal: string;
      discount: string;
      total: string;
      payment_method: PaymentMethod;
      party_name: string | null;
      /** Credit sales only. */
      customer?: PreviewCustomer | null;
      day: "today" | "yesterday";
    }
  | {
      kind: "credit_given";
      customer: PreviewCustomer;
      amount: string;
      note: string | null;
      day: "today" | "yesterday";
    }
  | {
      kind: "credit_payment";
      customer: PreviewCustomer;
      amount: string;
      payment_method: PaidBy;
      day: "today" | "yesterday";
    }
  | {
      kind: "expense" | "income";
      amount: string;
      total: string;
      category: string;
      note: string | null;
      payment_method: PaymentMethod;
      day: "today" | "yesterday";
    }
  | {
      kind: "stock";
      product_id: string;
      name: string;
      name_ne: string | null;
      unit: Unit;
      change: "in" | "out";
      quantity: string;
      reason: string;
      note: string | null;
      on_hand_before: string;
      on_hand_after: string;
    }
  | {
      kind: "product";
      name: string;
      name_ne: string | null;
      unit: Unit;
      selling_price: string | null;
      purchase_price: string | null;
      opening_stock: string;
    };

export type ActionStatus = "pending" | "confirmed" | "cancelled" | "expired";

export interface PendingAction {
  id: string;
  tool_name: string;
  status: ActionStatus;
  preview: ActionPreview;
  expires_at: string;
  result_type: "transaction" | "product" | "customer" | null;
  result_id: string | null;
}

export interface AssistantReply {
  conversation_id: string;
  message_id: string;
  text: string;
  guarded: boolean;
  cards: AssistantCard[];
  /** Records this message prepared, each waiting for Confirm. */
  pending_actions: PendingAction[];
  /** Unconfirmed records from earlier messages that these replaced. */
  replaced_action_ids: string[];
  remaining_today: number;
}

/** Voice: what was heard (empty when nothing was). Not stored. */
export interface Transcript {
  text: string;
  seconds: number;
}

export interface AssistantStatus {
  configured: boolean;
  daily_limit: number;
  used_today: number;
  remaining_today: number;
}
