# 01 — Database Schema

**Status:** Identity & tenancy (migration 0002), inventory (0003), bookkeeping (0004), PAN bills (0005) and the assistant (0006) are implemented; the rest is still a proposal. Per brief §9, every table's purpose and relationships are explained here **before** any DDL is written.

---

## 1. Conventions (apply to every table)

| Rule | Detail |
|---|---|
| Primary keys | `id UUID DEFAULT gen_random_uuid()` |
| Timestamps | `created_at`, `updated_at` — both `TIMESTAMPTZ NOT NULL DEFAULT now()`; `updated_at` maintained by trigger |
| Tenant scoping | Every business-owned row has `business_id UUID NOT NULL REFERENCES businesses(id)` and an index leading with `business_id` |
| Money | `NUMERIC(14,2)` — never `REAL`, `FLOAT` or `DOUBLE`. Max ≈ रु 999 billion; plenty |
| Quantities | `NUMERIC(14,3)` — kirana shops sell loose goods by weight (rice, dal, sugar): `2.5 kg` must be exact |
| Python side | `decimal.Decimal` end to end; rounding `ROUND_HALF_UP` to 2 dp; never `float()` on money |
| Time zone | Store UTC (`TIMESTAMPTZ`). "Today" / "this month" boundaries are computed in **Asia/Kathmandu (UTC+05:45)** — a sale at 11:30 pm Nepal time belongs to that Nepal day, not the UTC one |
| Deletion | Financial rows are **never hard-deleted**. They are voided (status change + audit entry). Products with history are deactivated, not deleted |
| Enums | Postgres `CHECK` constraints on text columns (easier to migrate than native enum types) |

## 2. Relationship overview

```mermaid
erDiagram
    users ||--o{ business_members : "belongs to"
    businesses ||--o{ business_members : "has"
    businesses ||--o{ product_categories : "has"
    businesses ||--o{ products : "has"
    product_categories ||--o{ products : "groups"
    products ||--|| inventory : "current stock"
    products ||--o{ stock_movements : "ledger"
    businesses ||--o{ transactions : "records"
    transactions ||--o{ transaction_items : "lines"
    products ||--o{ transaction_items : "sold/bought"
    transactions ||--o{ stock_movements : "causes"
    businesses ||--o{ bill_sequences : "numbers"
    businesses ||--o{ bills : "issues"
    bills ||--o{ bill_items : "lines"
    transactions |o--o| bills : "billed as"
    businesses ||--o{ assistant_conversations : "has"
    assistant_conversations ||--o{ assistant_messages : "contains"
    assistant_conversations ||--o{ pending_actions : "proposes"
    businesses ||--o{ audit_log : "trail"
    businesses ||--o{ idempotency_keys : "dedupe"
```

## 3. Tables — purpose, relationships, key columns

### Identity & tenancy

#### `users`
**Purpose:** App-level profile for a person. Supabase already owns credentials in `auth.users`; this table holds what *we* need.
**Relationships:** `id` = `auth.users.id` (1:1). A user can belong to several businesses via `business_members`.
**Key columns:** `id`, `full_name`, `phone`, `preferred_language` (`ne` | `en`), `created_at`, `updated_at`.

#### `businesses`
**Purpose:** The tenant. Every other business record hangs off this. Also the source of the seller details printed on PAN bills.
**Relationships:** Parent of almost everything; members via `business_members`.
**Key columns:** `name`, `name_ne`, `pan_number` (9 digits, `CHECK (pan_number ~ '^[0-9]{9}$')`), `address`, `phone`, `business_type` (kirana, grocery, restaurant, hotel, service, other), `default_low_stock_threshold`, `logo_path`.

#### `business_members`
**Purpose:** Who may access which business, and in what role. This is the table every Row Level Security policy checks.
**Relationships:** `business_id → businesses`, `user_id → users`. `UNIQUE (business_id, user_id)`.
**Key columns:** `role` (`owner` | `staff`), `is_active`.
**Note:** Role permissions are not defined by the brief — see `05-open-questions.md`. Proposed default: *owner* does everything; *staff* records sales and views stock, but cannot void, edit prices, or see profit.

### Inventory

#### `product_categories`
**Purpose:** Simple grouping for browsing ("Drinks", "Grains", "Snacks").
**Relationships:** `business_id → businesses`; parent of `products`. `UNIQUE (business_id, lower(name))`.
**Key columns:** `name`, `name_ne`, `sort_order`.

#### `products`
**Purpose:** The catalogue — what the business sells or stocks.
**Relationships:** `business_id → businesses`, `category_id → product_categories` (nullable). Referenced by `inventory`, `stock_movements`, `transaction_items`, `bill_items`.
**Key columns:** `name`, `name_ne`, `aliases TEXT[]` (spoken/colloquial names — "Coke", "कोक", "coca cola" — used by the assistant to match voice input), `unit` (`pcs`, `kg`, `g`, `ltr`, `ml`, `packet`, `box`, `plate`, `service`), `selling_price NUMERIC(14,2)`, `purchase_price NUMERIC(14,2)`, `low_stock_threshold NUMERIC(14,3)` (nullable → falls back to business default), `track_stock BOOLEAN` (false for services and restaurant dishes), `is_active`.
**Delete rule (§4 "delete when appropriate"):** hard delete allowed only if the product has **no** movements, transaction lines, or bill lines. Otherwise it is deactivated — hidden from pickers, preserved in history.

#### `inventory`
**Purpose:** Current on-hand quantity per product — a fast-read cache so the dashboard and assistant don't sum the whole ledger every time.
**Relationships:** 1:1 with `products` (`product_id` is `UNIQUE`); `business_id` duplicated for RLS and indexing.
**Key columns:** `quantity_on_hand NUMERIC(14,3)`, `last_movement_at`.
**Why a separate table rather than a column on `products`:** stock changes on every sale; product details change rarely. Keeping the hot, frequently-locked row apart from the catalogue row avoids lock contention and keeps product edits from colliding with sales.
**Reconciliation rule:** `inventory.quantity_on_hand` must always equal `SUM(stock_movements.quantity_delta)` for that product. It is only ever updated **in the same DB transaction** as the movement insert. A nightly check flags any drift.

#### `stock_movements`
**Purpose:** The append-only stock ledger. Answers "why is my rice count what it is?" and powers *product history* (§4).
**Relationships:** `product_id → products`; `transaction_id → transactions` (nullable — manual adjustments have no money attached).
**Key columns:** `quantity_delta NUMERIC(14,3)` (signed: `+20` received, `−5` sold), `reason` (`opening`, `purchase`, `sale`, `adjustment`, `damage`, `return`, `void_reversal`), `unit_cost NUMERIC(14,2)`, `note`, `created_by`, `created_via` (`manual` | `assistant_text` | `assistant_voice`).
**Rule:** Rows are never updated or deleted. Mistakes are corrected with a new, opposite movement.

#### As implemented (migration 0003)
- **Composite foreign keys.** Child rows reference `(business_id, id)` of their parent, so a product can't point at another business's category, and stock can't be booked against another business's product, even by a buggy query.
- **One door for stock.** App roles can only *read* `inventory` and `stock_movements`. Stock changes only through `record_stock_movement()` and `set_stock_count()`. These lock the product's inventory row, append the movement and update the cached total in the same transaction. Manual reasons are `opening`, `purchase`, `return`, `damage` and `adjustment`. `sale` and `void_reversal` are reserved for bookkeeping.
- **Append-only.** A trigger refuses `UPDATE` on `stock_movements` for every role, and app roles have no `DELETE`. Only deleting a whole business removes its movements, by cascade.
- **Delete vs deactivate.** The product foreign key on `stock_movements` blocks deleting a product with history. The API then deactivates the product instead. A deactivated product frees its name.
- **Owner-only changes** (D8, Q18). Staff can read products and stock. Purchase prices and stock value are hidden from staff by the API (D12).

### Bookkeeping

#### `transactions`
**Purpose:** The single money ledger. Every sale, purchase, other income, and expense is one row here.
**Relationships:** `business_id → businesses`. Parent of `transaction_items`. Can cause `stock_movements`. Can be referenced by one `bill`.
**Key columns:**

| Column | Notes |
|---|---|
| `type` | `sale` · `purchase` · `income` · `expense` |
| `occurred_at` | When it happened (user may back-date, e.g. "yesterday's sales") |
| `total_amount NUMERIC(14,2)` | **Computed by the backend** from items, never accepted from the client |
| `category` | For income/expense: `rent`, `transport`, `salary`, `utilities`, `supplies`, `other`… |
| `payment_method` | `cash` · `qr_wallet` · `bank` · `other` |
| `party_name` | Optional customer/supplier name |
| `note` | Free text |
| `status` | `posted` · `voided` |
| `voided_at`, `voided_by`, `void_reason` | Set when voided |
| `created_by`, `created_via` | Who, and through which channel (manual / assistant text / assistant voice) |

#### `transaction_items`
**Purpose:** Line items for sales and purchases ("5 × Coke @ रु 60").
**Relationships:** `transaction_id → transactions` (cascade), `product_id → products`.
**Key columns:** `quantity`, `unit_price`, `line_total`, and **snapshots** `product_name`, `unit`, `unit_cost_at_time` — so renaming a product or changing its price never rewrites history.
**Rule:** `line_total = ROUND(quantity × unit_price, 2)` computed server-side; `transactions.total_amount = SUM(line_total)`.

#### As implemented (migration 0004)
- **One door for money.** App roles can only *read* `transactions` and `transaction_items`. `record_transaction()` writes the row, its items, any stock movements, the inventory cache and the audit entry in one transaction, computing every line total and the total itself. `void_transaction()` is the only other write.
- **Immutable.** A trigger allows exactly one change to a transaction — posted → voided, touching only the void columns — for every role, including the database owner. Items can't be updated at all. Voiding books opposite `void_reversal` stock movements.
- **Duplicate protection.** `idempotency_keys` is keyed by (business, user, key) and stores the request fingerprint. Same key + same request → the original transaction; same key + different request → refused. Concurrent retries wait on the key's row lock, so they still record once. Keys older than 48 hours are cleared on the next write.
- **Purchases set the cost.** A purchase line updates the product's purchase price to what was just paid, so later sales are costed at the latest price.
- **Roles** (Q4, D12). Staff record sales and expenses. Purchases, other income and voiding are owner-only. Staff can't see purchase transactions at all (RLS), and the API hides sale-line costs and profit from them.
- **Days and months** are counted in Nepal time (UTC+05:45). Monthly totals use BS months (D16) from a built-in calendar table (`backend/app/core/bs_calendar.py`, BS 2063–2086), cross-checked against two published converters.
- `transaction_items.business_id` cascades directly from `businesses`, so deleting a whole business still works when it has sales.

#### `expenses` — decided: folded into `transactions` (D14)

The brief (§9) lists `expenses` as its own table. I recommend **folding it into `transactions` with `type = 'expense'`** rather than keeping a second money table. Reasons:

1. **One source of truth.** Daily/monthly summaries, profit, and the assistant's "how much did I spend?" all read one table instead of unioning two.
2. **Duplicate protection and audit** apply once, uniformly.
3. **Voiding** works identically for all money movement.

The brief explicitly permits refinement (*"You may refine the schema"*), but since it named this table, I'm flagging it rather than silently dropping it. If you'd prefer a separate table anyway, it would be a 1:1 detail table hanging off `transactions` — not a parallel ledger.

### PAN bills

#### `bill_sequences`
**Purpose:** Issues **gapless, never-reused** bill numbers per business per fiscal year. Required because bill numbers on legal documents must not skip or repeat.
**Relationships:** `business_id → businesses`. `PRIMARY KEY (business_id, fiscal_year)`.
**Key columns:** `fiscal_year` (e.g. `2082/83` — Nepali fiscal year runs Shrawan to Ashadh, roughly mid-July to mid-July), `last_number`.
**How:** `SELECT … FOR UPDATE` on the row, increment, insert the bill — all in one DB transaction. A Postgres `SEQUENCE` is *not* suitable: sequences skip numbers on rollback.

#### `bills`
**Purpose:** An issued PAN bill. Once issued, it is an **immutable** record.
**Relationships:** `business_id → businesses`; `transaction_id → transactions` (nullable, `UNIQUE` — one bill per sale); parent of `bill_items`.
**Key columns:**

| Group | Columns |
|---|---|
| Identity | `fiscal_year`, `sequence_no`, `bill_number` (display form, e.g. `2082/83-000123`); `UNIQUE (business_id, fiscal_year, sequence_no)` |
| Dates | `bill_date` (stored as a date), `issued_at` |
| Seller snapshot | `seller_name`, `seller_pan`, `seller_address`, `seller_phone` — copied at issue so later profile edits don't alter old bills |
| Buyer | `customer_name`, `customer_pan` (optional), `customer_address`, `customer_phone` |
| Amounts | `subtotal`, `discount_amount`, `total_amount`, `amount_in_words` — all backend-computed |
| Status | `issued` · `cancelled`, plus `cancelled_at`, `cancel_reason` |
| File | `pdf_storage_path` (Supabase Storage) |

**Scope note:** No VAT fields, no VAT computation. Per §4, PAN bill only.

#### As implemented (migration 0005)
Refinements to the design above, decided in Phase 5 (D19–D22 in `05-open-questions.md`):
- **Every bill belongs to a sale** (`transaction_id` is NOT NULL). You bill an existing sale, or tick "make a PAN bill" while recording one — the sale and its bill are then saved in one database transaction. Bills and the books therefore always agree.
- **Discount lives on the sale** (`transactions.discount_amount`, sales only; total = line totals − discount), so sales and profit include it. The bill copies `subtotal`, `discount_amount` and `total_amount` from the sale. That is the only bill-level charge (Q15).
- **Numbers and dates come from the database.** `create_bill()` takes today's date in Nepal time, finds its fiscal year in `bs_fiscal_years` (Shrawan 1 to Ashadh end, generated from the app's BS calendar), and increments `bill_sequences` under a row lock in the same transaction — a failure rolls back the number too. Format: `2083/84-000001`.
- **One valid bill per sale:** a partial unique index on `transaction_id where status = 'issued'`. A cancelled bill keeps its number; the sale can then be billed again under a new number.
- **Immutable.** A trigger allows only issued → cancelled (cancel columns only), for every role. `bill_items` can't be updated. App roles have SELECT only; `bill_sequences` isn't readable at all.
- **Cancel / void.** `cancel_bill()` is owner-only and needs a reason. `void_transaction()` now also cancels the sale's bill ("Sale voided: …").
- **Staff** can issue and view bills (they record sales); only the owner cancels.
- **Not stored:** `amount_in_words` is derived from the total when shown, in Nepali or English; `pdf_storage_path` is dropped — PDFs are rendered on request from the unchanging bill (D20), so no Storage bucket is needed.

#### `bill_items`
**Purpose:** Lines on a bill.
**Relationships:** `bill_id → bills`; `product_id → products` (nullable — a bill can carry a free-text service line).
**Key columns:** `description` (snapshot), `quantity`, `unit`, `unit_price`, `line_total`, `sort_order`.

### AI assistant

#### `assistant_conversations`
**Purpose:** Groups a chat session so the assistant can keep short-term context (§4 "maintain conversation context").
**Relationships:** `business_id`, `user_id`; parent of `assistant_messages` and `pending_actions`.
**Key columns:** `language_hint`, `started_at`, `last_message_at`.

#### `assistant_messages`
**Purpose:** The transcript — every user turn, assistant turn, and tool call/result. Needed for context, debugging, and evaluating Nepali recognition quality.
**Relationships:** `conversation_id → assistant_conversations`; `business_id`.
**Key columns:** `role` (`user` · `assistant` · `tool`), `content`, `input_mode` (`text` · `voice`), `stt_transcript`, `stt_confidence`, `tool_name`, `tool_args JSONB`, `tool_result JSONB`, `latency_ms`, `token_usage JSONB`.
**Not stored:** raw audio. Audio is processed and discarded unless you decide otherwise — see open questions.

#### `pending_actions` *(addition)*
**Purpose:** The confirmation step required by §4 and §12. When the assistant wants to write (record a sale, add stock), it creates a *proposed action* here instead of writing. Only an explicit **Confirm** from the user executes it.
**Relationships:** `conversation_id`, `business_id`, `user_id`; `result_transaction_id → transactions` once executed.
**Key columns:** `tool_name`, `validated_args JSONB` (already passed Pydantic), `preview JSONB` (what the user sees), `status` (`pending` · `confirmed` · `cancelled` · `expired`), `expires_at` (e.g. 10 minutes), `confirmed_at`.
**Why a table and not just chat memory:** the confirm button must execute *exactly* what was previewed. Storing the validated payload server-side means the client sends only "confirm action X" — it cannot alter the amount between preview and commit.

#### As implemented (migration 0006)
- Each table carries `business_id` **and** `user_id`; RLS shows rows only to the user who chatted, while they're still a member. Composite foreign keys keep messages and proposals in the same business and user as their conversation.
- `assistant_messages` has `seq` (ordering), `guarded` (the reply quoted a figure no tool returned and was replaced) and no `stt_*` columns yet (voice is Phase 7). It can't be edited; there's no delete grant.
- `pending_actions.tool_name` is one of the six write tools; `result_type` / `result_id` point at the transaction or product a confirm created. A trigger allows only one change — pending → confirmed / cancelled — and never to the arguments or preview, for every role. Migration 0007 dropped the one-live-proposal index: a message may prepare several; the service cancels earlier unconfirmed ones when a new message prepares any. Expiry is read from `expires_at` (10 minutes).
- `assistant_messages_today(business_id)` (security definer) counts the whole business's messages since Nepal midnight for the daily cap — RLS alone would only count the caller's own.
- Confirmed records link back through the idempotency key (= the action id) and `created_via = 'assistant_text'`; `audit_log.channel` says `assistant_text`.

### Integrity & safety *(additions — required by §12, absent from §9)*

#### `audit_log`
**Purpose:** Who changed what, when, and through which channel. Required by §9 ("audit trail") and §12.
**Relationships:** `business_id`, `actor_user_id`.
**Key columns:** `action` (`create` · `update` · `void` · `cancel` · `deactivate`…), `entity_type`, `entity_id`, `before JSONB`, `after JSONB`, `channel` (`manual` · `assistant_text` · `assistant_voice`), `pending_action_id`.
**Rule:** Append-only. No `UPDATE`/`DELETE` grants on this table for any app role.

#### `idempotency_keys`
**Purpose:** Prevent duplicate financial writes (§9, §12). The client generates a UUID per *intent* (one tap of Save, one Confirm) and sends it as `Idempotency-Key`. A retry with the same key returns the original result instead of writing twice.
**Relationships:** `business_id`.
**Key columns:** `key`, `endpoint`, `request_hash`, `response JSONB`, `created_at`. `UNIQUE (business_id, key)`. Expire after ~48 h.
**Why it matters here:** flaky mobile data causes retries; voice users often repeat a command when unsure it worked. Both would otherwise double-record a sale.

## 4. Row Level Security

One helper function, reused by every policy:

```sql
-- Illustrative; final version written in Phase 2.
create function public.is_member(bid uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (
    select 1 from business_members
    where business_id = bid and user_id = auth.uid() and is_active
  );
$$;

alter table products enable row level security;
create policy products_member_rw on products
  for all using (public.is_member(business_id))
  with check (public.is_member(business_id));
```

Applied the same way to every table carrying `business_id`. Ledger tables (`stock_movements`, `audit_log`) get `INSERT` + `SELECT` policies only — no update/delete.

### Important: making RLS actually apply to the backend

If FastAPI connects to Postgres as the `postgres` superuser or with the Supabase **service-role** key, **RLS is bypassed entirely**. That would make RLS decorative. So:

1. For each request, inside one DB transaction, the backend runs `set local role authenticated` — dropping to the same Postgres role Supabase uses for signed-in users, which does **not** bypass RLS.
2. In the same transaction it sets the caller's *verified* JWT claims (`set_config('request.jwt.claims', …, true)`), so `auth.uid()` resolves to the real user and RLS policies fire. Both settings are `local`, so a pooled connection never carries one user's identity into another request. (Implemented in `backend/app/database/dependencies.py`.)
3. The service-role key is used **only** for system jobs (e.g. nightly reconciliation), never on user request paths.
4. The application layer *also* filters by `business_id`. RLS is the second wall, not the only one.
5. Writes that must cross RLS atomically — creating a business together with its owner membership, adding staff — go through `SECURITY DEFINER` functions (`create_business`, `add_staff_member`, `set_member_active`) that check `auth.uid()` and role themselves. Those tables have no `INSERT` policies at all.
6. Column-level grants limit updates to safe columns: an owner can edit a business's name or PAN, but no one can change `created_by` through the API or directly.

## 5. Calculation rules (backend only)

| Figure | Definition |
|---|---|
| Line total | `ROUND(quantity × unit_price, 2)`, half-up |
| Transaction total | `SUM(line_total)` of its items; for income/expense, the single entered amount |
| Bill total | `subtotal − discount_amount` (no VAT) |
| Today's sales | `SUM(total_amount)` where `type='sale'`, `status='posted'`, `occurred_at` within today in Asia/Kathmandu |
| Money in | sales + other income |
| Money out | purchases + expenses |
| Basic profit | **Decided (D13), trading view:** sales − cost of goods sold + other income − expenses. Cost of goods sold = Σ ROUND(quantity × purchase price at the time of the sale, 2). Purchases are not an expense here — they become stock. Sale lines with no purchase price are counted and shown as a warning. Owner only |
| Low stock | `quantity_on_hand ≤ COALESCE(product.low_stock_threshold, business.default_low_stock_threshold)` and `track_stock` |

Voided rows are excluded from every figure.

## 6. Paper walk-throughs

These check the schema end to end before any code exists.

### A. "Aaja 5 ota Coke bechiyo" (cash sale, confirmed)

1. Assistant resolves "Coke" → `products` row via `aliases`; reads `selling_price = 60.00`.
2. Inserts `pending_actions` (`tool_name='record_sale'`, args `{product_id, quantity: 5, unit_price: 60.00}`, preview "5 × Coke @ रु 60 = रु 300").
3. User taps **Confirm** → one DB transaction:
   - `idempotency_keys` row inserted (or existing response returned).
   - `transactions` (`type='sale'`, `total_amount=300.00`, `created_via='assistant_voice'`).
   - `transaction_items` (5.000 × 60.00 = 300.00, name/unit/cost snapshots).
   - `stock_movements` (`quantity_delta=−5.000`, `reason='sale'`, `transaction_id`).
   - `inventory.quantity_on_hand −= 5`.
   - `audit_log` (`create`, `channel='assistant_voice'`).
   - `pending_actions.status='confirmed'`.
4. All amounts `NUMERIC` throughout. ✅ Touches only defined tables/columns.

### B. "Rs. 500 ko transport expense add gara"

1. `pending_actions` → preview "Expense: Transport, रु 500".
2. Confirm → `transactions` (`type='expense'`, `category='transport'`, `total_amount=500.00`), `audit_log`. No items, no stock movement. ✅

### C. PAN bill for sale A

1. User opens the sale → **Create bill**, adds customer name.
2. One DB transaction: lock `bill_sequences (business, '2082/83')`, `last_number` 122 → 123; insert `bills` (`bill_number='2082/83-000123'`, seller snapshot from `businesses`, `subtotal=300.00`, `total_amount=300.00`, `amount_in_words`, `transaction_id` = sale A); insert `bill_items`; `audit_log`.
3. Render PDF → upload to Storage → set `pdf_storage_path`.
4. `UNIQUE(transaction_id)` stops a second bill for the same sale. ✅

## 7. Final table list

| # | Table | Source |
|---|---|---|
| 1 | `users` | §9 |
| 2 | `businesses` | §9 |
| 3 | `business_members` | §9 |
| 4 | `product_categories` | §9 |
| 5 | `products` | §9 |
| 6 | `inventory` | §9 |
| 7 | `stock_movements` | §9 |
| 8 | `transactions` | §9 (absorbs `expenses` — proposed) |
| 9 | `transaction_items` | §9 |
| 10 | `bill_sequences` | **added** — gapless numbering |
| 11 | `bills` | §9 |
| 12 | `bill_items` | §9 |
| 13 | `assistant_conversations` | §9 |
| 14 | `assistant_messages` | §9 |
| 15 | `pending_actions` | **added** — confirm-before-write |
| 16 | `audit_log` | **added** — required by §9/§12 text |
| 17 | `idempotency_keys` | **added** — required by §9/§12 text |


> **Migration 0008 (staff invites):** `staff_invites (id, business_id, email lowercased, invited_by, created_at)`, unique per business and email; RLS lets only the owner read or delete. `add_staff_member()` now keeps an invite (returns NULL) when the email has no account; `claim_staff_invite()` joins the caller to the oldest invite for their *confirmed* email when they have no business, and is called from `GET /me`. Both write to `audit_log` (`invite_staff`, `join_by_invite`; cancelling writes `cancel_invite`).
