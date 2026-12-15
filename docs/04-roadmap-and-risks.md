# 04 — Roadmap, PWA Approach, and Risks

**Status:** Phases 0–6 built. Still open: Phase 3's shopkeeper usability check; Phase 5's test print on the printer you actually use; Phase 6's evaluation with a real (free-tier) model key — accuracy on Nepali and Romanised commands, and asking instead of guessing; Phase 7's voice evaluation on real Nepali recordings from a mid-range Android phone over 4G (built first by decision D30). Phase 8 (PWA & deployment): installable app, offline read-only mode, CSV export, security headers and an assistant rate limit are built and tested; deployment (Render + Vercel) and the remaining checklist items (custom SMTP, PostgREST off, BS calendar and amount-in-words checks, accountant review) are in progress.

---

## 1. Roadmap

The phase order is the brief's (§11). What's added here is **exit criteria** for each phase: §13 says never to claim a feature works until it's implemented and tested, so each phase ends with checks that can actually be run.

Durations assume one developer working with step-by-step guidance. They're estimates to plan around, not commitments.

### Phase 1 — Project foundation · ~1 week

**Build:** GitHub repo; monorepo skeleton (`00-architecture.md` §6); Next.js + TypeScript + Tailwind; FastAPI with health endpoint; Supabase project; `.env` handling with `.env.example` files; Alembic baseline migration; design tokens and fonts from `02-design-system.md`; responsive app shell with bottom navigation; backend Dockerfile.

**Exit criteria:**
- `npm run dev` and `uvicorn` both start cleanly from a fresh clone, following only the README
- Frontend calls backend `/health` and shows the result
- A test page renders mixed Nepali/English text in Hind + Inter with no fallback glyphs, and a column of amounts in tabular numerals
- No secret appears in any committed file (`git grep` check)

### Phase 2 — Authentication & business profile · ~1 week

**Build:** Sign-up, login, logout (Supabase Auth); backend JWT verification; `users`, `businesses`, `business_members`; business profile form including PAN; the `is_member()` RLS function and policies; per-request JWT claims so RLS applies to backend queries.

**Exit criteria:**
- Two test accounts with two businesses: **each cannot read or write the other's data** — verified through the API *and* directly against Postgres with each user's JWT
- An unauthenticated request to any business endpoint returns 401
- PAN field rejects anything that isn't 9 digits

### Phase 3 — Dashboard & inventory · ~2 weeks

**Build:** Categories, products (with aliases), `inventory`, `stock_movements`; add/edit/deactivate product; stock in/out/adjust; inventory list with search and low-stock badges; product history; dashboard with real stock figures.

**Exit criteria:**
- After any sequence of movements, `inventory.quantity_on_hand` equals the sum of the ledger (automated test)
- A product with history cannot be hard-deleted; it deactivates instead
- Weighted quantities (2.5 kg) store and display exactly
- **Usability check:** 3–5 real shopkeepers each add a product and record stock without help

### Phase 4 — Bookkeeping · ~2 weeks

**Build:** Sales, purchases, income, expenses in `transactions` + `transaction_items`; idempotency keys; voiding; audit log; history with filters; daily and monthly summaries; dashboard sales/expense cards.

**Exit criteria:**
- Same request sent twice with the same `Idempotency-Key` creates **one** record (automated test)
- Summaries match hand-calculated totals on a fixed fixture data set, including a sale at 23:50 Nepal time landing on the correct day
- No `float` appears in any money code path (lint/grep check + tests with values like `0.10 + 0.20`)
- Voided rows disappear from every total and appear in the audit log

### Phase 5 — PAN bill generation · ~1.5 weeks

**Build:** Bill creation from a sale or from scratch; customer details; gapless numbering via `bill_sequences`; seller snapshot; WeasyPrint PDF with Devanagari; store in Supabase Storage; download and print.

**Entry requirement:** the PAN bill format questions in `05-open-questions.md` are answered.

**Exit criteria:**
- 50 concurrent bill creations produce 50 consecutive numbers, no gaps, no duplicates (automated test)
- PDF renders Nepali text correctly — conjuncts and matras checked visually on a fixed sample (e.g. *श्री*, *क्ष*, *द्ध*, *बाँकीकोसँग*)
- Printed output verified on the printer type you actually use (see open questions — A4 vs thermal)
- No VAT field or calculation anywhere in the bill

### Phase 6 — AI text assistant · ~2 weeks

**Build:** Orchestrator, tool registry, read and write tools, `pending_actions`, confirmation sheet, number guard, chat UI with loading and error states.

**Exit criteria:**
- The text half of the evaluation set (`03-ai-assistant.md` §10) meets its intent/slot bar
- **Zero** writes happen without a confirm tap (automated test that drives the assistant and inspects the DB)
- Incomplete commands produce a question 100 % of the time on the test subset
- A user of business A cannot get any data from business B through the assistant, including by asking for it explicitly

### Phase 7 — Voice assistant · ~2–3 weeks

**Build:** Recording, upload, STT adapter, transcript display and edit, TTS playback, mic permission states, language switching, voice/text switching mid-conversation.

**Entry requirement:** provider evaluation done and written up.

**Exit criteria:**
- Voice half of the evaluation set meets its bars on a real mid-range Android phone over 4G
- Mic denied → app still fully usable by text and buttons
- Noisy-recording subset doesn't produce silent wrong writes (confirmation always shown)

### Phase 8 — PWA & deployment · ~1–2 weeks

**Build:** Manifest, icons from the Hind logo rebuild, service worker, install prompt, offline states, production deploys (Vercel + Render + Supabase), security review.

**Exit criteria:**
- Installs from Chrome on Android and launches standalone
- Lighthouse PWA installability checks pass; performance tested on a throttled mid-range profile
- Going offline shows cached reads with a "last updated" label and clearly refuses writes
- Security checklist complete: RLS on every table, no service-role key on request paths, CORS locked to the frontend origin, rate limits on auth and assistant endpoints, secrets only in host environment settings
- Auth emails go through a custom SMTP provider (Supabase's built-in mailer allows only a few emails per hour per project and is for development only), "Confirm email" is turned back on, and the email rate limit is raised to match expected sign-ups
- Supabase's auto-generated REST API (PostgREST) is switched off for the `public` schema (Settings → Data API). The app never uses it, and with it on, a signed-in staff member could read columns the API hides from them (purchase prices, sale costs) directly — RLS still limits them to their own business
- The BS calendar table is checked against the officially published calendar for the coming year (years ahead are projections)
- A native Nepali reader checks the bill's amount-in-words for a sample of amounts (`backend/app/core/amount_words.py`; spellings of 1–99 vary), and your accountant confirms the bill layout meets current IRD guidance

**Total:** roughly **12–15 weeks** to a production-ready MVP.

### One sequencing recommendation

The phase order puts text (6) before voice (7). That's right: it proves the tool layer deterministically before speech recognition adds uncertainty on top.

But Nepali speech recognition is the **biggest unknown in the whole project** (risk 1 below). If it turns out to be unusable, that changes the product, and finding out in week 11 is expensive. I recommend running the **STT/TTS evaluation as a small side task during Phases 3–4** — just the recordings and the provider comparison, no app integration. Phase order stays the same; the risk gets retired early. I won't start this without your go-ahead (§13).

## 2. PWA approach

### Manifest

| Field | Value |
|---|---|
| `name` | `बाँकीकोसँग — Baaki Ko Sanga` |
| `short_name` | `बाँकीकोसँग` |
| `lang` | `ne` |
| `start_url` | `/dashboard` |
| `display` | `standalone` |
| `orientation` | `portrait` |
| `theme_color` | `#A36361` (terracotta status bar) |
| `background_color` | `#FBF8F4` (canvas splash) |
| `icons` | 192, 512 (`any`), 512 (`maskable`, full-bleed) — from the Hind app-icon rebuild |

### Service worker — what is cached, and how

Using Serwist (the maintained successor to `next-pwa`).

| Route class | Strategy | Reason |
|---|---|---|
| App shell, JS, CSS, fonts, icons | Precache / cache-first | Instant start, works offline |
| Product list, stock levels, dashboard summary, recent transactions | **Network-first**, fall back to cache | Fresh when online; readable offline with a visible "last updated 10:42" label |
| Generated bill PDFs | Cache-first after first download | Immutable once issued |
| Auth, assistant, all writes (`POST`/`PATCH`/`DELETE`) | **Never cached** | Must be live; a cached write response would be a lie |

### Offline writes — honest scope

The MVP **does not** record sales offline. When offline, write buttons stay visible but the confirmation sheet says plainly: *"You're offline — this was not saved."*

An offline queue that syncs later is possible and the design already supports it — idempotency keys mean a queued sale replayed twice still records once. But it raises real questions (stock conflicts when two devices sell the last unit offline, bill numbers that can't be issued offline) that deserve their own decision. It's listed as a risk and an open question rather than quietly built.

### Install experience

- **Android/Chrome:** capture `beforeinstallprompt` and show our own "Install app / एप इन्स्टल गर्नुहोस्" button after the user's first successful action, not on first visit.
- **iOS Safari:** no install prompt exists; show a one-time hint explaining *Share → Add to Home Screen*.

## 3. Risks

Ordered by impact. The first three are the ones §14 asks about specifically.

### Risk 1 — Nepali speech recognition quality · **High**

Commercial Nepali STT is far less mature than English. Expect trouble with regional accents, code-mixed sentences, local brand names, spoken numbers ("साढे तीन सय"), and shop noise. A mis-heard *quantity* is the dangerous failure.

**Mitigations:** text input always available · transcript shown and editable · every voice-derived write requires a confirmation tap showing the parsed numbers · deterministic number normaliser · product aliases · early evaluation (see recommendation above) · critical-token accuracy, not just WER, as the metric.

### Risk 2 — Financial accuracy · **High**

A business app that gets totals wrong loses trust permanently.

**Mitigations:** `NUMERIC` in the database and `Decimal` in Python, never floats · all arithmetic on the server · one documented rounding rule · idempotency keys against double-records · append-only stock ledger with nightly reconciliation · voids instead of deletes · audit log · Nepal-time day boundaries · fixture-based tests against hand-calculated totals.

### Risk 3 — Data security & tenant isolation · **High**

Businesses' sales and stock are commercially sensitive.

**Mitigations:** RLS on every table · backend queries run under the user's JWT so RLS actually applies · `business_id` never accepted from the client or the model · service-role key confined to system jobs · secrets only in host environment variables · cross-tenant tests in Phase 2 and Phase 6 exit criteria.

### Risk 4 — Offline expectations · **Medium**

Mobile data in Nepal can be intermittent; users may expect to record sales anyway. A PWA can cache reads well; offline writes need a sync design with real edge cases.

**Mitigation:** honest offline UI in the MVP; offline queue as an explicit future decision.

### Risk 5 — Free-tier hosting behaviour · **Medium**

Render's free web services spin down when idle; the first request afterwards can take tens of seconds — terrible for an assistant. Supabase free projects pause after a period of inactivity.

**Mitigation:** free tiers for development; a paid always-on instance for the backend and a paid Supabase plan before real users depend on it. Choose a Supabase region close to Nepal (Mumbai) for latency.

### Risk 6 — Devanagari in PDFs · **Medium**

Many PDF libraries mis-shape Devanagari (broken conjuncts, misplaced matras). A bill with a garbled business name is unusable.

**Mitigation:** WeasyPrint (proper text shaping) with embedded Hind; a visual test sample in the Phase 5 exit criteria.

### Risk 7 — PAN bill legal requirements unknown · **Medium**

The brief doesn't define the mandatory fields or numbering rules for a valid PAN bill.

**Mitigation:** Phase 5 cannot start until these are confirmed (`05-open-questions.md`). Design already supports immutable, gapless, fiscal-year numbering and seller snapshots.

### Risk 8 — LLM cost and latency · **Medium**

Cost per active shop must stay below what a small business will pay.

**Mitigation:** short context, daily caps, usage logging from day one, provider comparison in the evaluation.

### Risk 9 — Usability for low-literacy users · **Medium**

Hard to judge from a desk.

**Mitigation:** icons always labelled, large targets, voice option, minimal steps — and short usability sessions with real shopkeepers at the end of Phases 3 and 6.

### Risk 10 — Scope creep · **Low impact, high likelihood**

Customer credit (*udhaaro*), VAT, reports, multiple shops — all reasonable asks that will come up.

**Mitigation:** §4 and §13 rules; each request is logged in `05-open-questions.md` as a future item, not built.
