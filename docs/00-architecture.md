# 00 — Architecture Overview

**Product:** Baaki Ko Sanga · बाँकीकोसँग · *हर-हिसाब को साथी*
**Status:** Approved. Phase 1 (foundation) built — see the root README for how to run it.
**Source brief:** `Application building prompt.md` (referenced below as "the brief", with section numbers like §4).

---

## 1. What we are building, in plain English

Baaki Ko Sanga is a phone-first business app for small shops and businesses in Nepal — kirana stores, grocers, cafés, guesthouses, small service businesses.

Today most of these owners keep records in a notebook, on paper bills, in their head, or through an outside accountant. That works until it doesn't: the owner can't answer "how much did I sell today?" without adding up pages, stock runs out without warning, and bills are handwritten.

Existing accounting software doesn't fix this, because it assumes the user already understands accounting, reads comfortably, and is happy navigating dense screens. Many of our users don't, and some have limited literacy.

So the product has to feel like talking to a helpful assistant, not like operating a ledger. A shopkeeper should be able to say *"Aaja 5 ota Coke bechiyo"*, see exactly what will be recorded, tap **Confirm**, and be done. Someone who prefers buttons should be able to do the same thing without ever touching the microphone.

## 2. Scope fence

### In scope — the MVP is exactly these four features (§4)

| # | Feature | One-line summary |
|---|---|---|
| 1 | **AI voice & text assistant** | Nepali/English, voice or typed, answers from real data and records transactions via validated backend tools |
| 2 | **Inventory** | Products, categories, prices, stock levels, stock movements, low-stock alerts, product history |
| 3 | **Bookkeeping** | Income, expenses, sales, purchases, transaction history, daily/monthly summaries, basic profit |
| 4 | **PAN bill generation** | Create, save, PDF, download, print PAN bills |

### Explicitly NOT in scope

These are excluded by the brief and must not appear as planned work:

- VAT bill generation
- VAT return filing
- Automated VAT calculation or VAT compliance
- Automated IRD tax return generation
- Full IRD compliance automation
- Native Flutter / Android / iOS apps — the MVP is a PWA only (§5)
- Any feature outside the four above without asking first (§13)

PAN bill generation is a **document-generation** feature. It is not tax compliance automation, and the docs never treat it as such.

## 3. System architecture

```
┌────────────────────────────────────────────────────────────────────┐
│  Phone / desktop browser                                           │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │  Next.js PWA  (React · TypeScript · Tailwind)                │  │
│  │  • Screens: dashboard, inventory, bookkeeping, bills, chat   │  │
│  │  • Mic capture (MediaRecorder) · audio playback              │  │
│  │  • Service worker: app shell + read caches                   │  │
│  │  • Holds ONLY the Supabase anon key + user session JWT       │  │
│  └───────────────┬───────────────────────────┬──────────────────┘  │
└──────────────────┼───────────────────────────┼─────────────────────┘
                   │ HTTPS + Bearer JWT        │ Supabase Auth
                   ▼                           ▼ (sign-in / refresh)
┌──────────────────────────────────┐   ┌─────────────────────────────┐
│  FastAPI backend (modular        │   │  Supabase                   │
│  monolith, Python)               │   │  • Postgres (+ RLS)         │
│                                  │──▶│  • Auth                     │
│  routers/  → HTTP layer          │   │  • Storage (bill PDFs)      │
│  schemas/  → Pydantic validation │   └─────────────────────────────┘
│  services/ → ALL business logic  │
│             & ALL money math     │   ┌─────────────────────────────┐
│  ai/       → LLM orchestration,  │──▶│  LLM provider (tool calls)  │
│              tool registry       │   └─────────────────────────────┘
│  voice/    → STT / TTS adapters  │   ┌─────────────────────────────┐
│  billing/  → PDF rendering       │──▶│  STT / TTS provider         │
│                                  │   │  (to be chosen by eval)     │
│  Holds: service-role key, LLM    │   └─────────────────────────────┘
│  key, STT/TTS keys               │
└──────────────────────────────────┘
```

### Why the frontend never talks to the LLM or voice provider directly

Secret API keys can never live in browser code (§6, §12). Every AI and voice call goes **browser → our backend → provider**. That also gives us one place to enforce validation, rate limits, cost limits, and logging.

### Why the AI goes through the same services as the buttons

The assistant does not get its own path to the database. When the user taps **Record sale** or says *"5 Coke bechiyo"*, both end up calling the same `services/sales.record_sale(...)` function with the same validation. The AI is just another client of the service layer. That's the single most important design decision in this document — it's what makes "the AI must never bypass backend validation" (§12) structurally true rather than a policy we hope to remember.

## 4. The trust boundary

Stated once here and referenced throughout the other docs:

> **The frontend and the LLM are both untrusted inputs.**
>
> 1. Every request is authenticated (Supabase JWT) and scoped to a `business_id` the user is a member of — checked server-side, not taken from the request body on trust.
> 2. Every payload is validated by Pydantic before it reaches a service.
> 3. Every monetary figure — totals, subtotals, profit, summaries — is computed by the backend from database rows. Neither the browser nor the model computes money.
> 4. Every AI tool call is re-validated exactly as if a user had submitted the same form.
> 5. Every write that changes money or stock requires explicit user confirmation before commit (§4, §12).
> 6. Postgres Row Level Security is the second wall: even a backend bug that forgets a `business_id` filter cannot leak another business's rows when queries run with the user's JWT.

## 5. Technology stack

The brief's stack (§6) is sound; I recommend keeping it. One-line reasons:

| Layer | Choice | Why |
|---|---|---|
| Frontend framework | **Next.js (App Router)** | File-based routing matches the screen list; good PWA tooling; first-class Vercel deploy |
| UI library | **React** | Component reuse across the four features; largest ecosystem |
| Language | **TypeScript** | Catches shape mismatches between API responses and UI — matters when money fields are involved |
| Styling | **Tailwind CSS v4** | Design tokens (palette, type, spacing) live in one `@theme` block in `globals.css`; enforces consistency (§7) |
| PWA | **Web App Manifest + service worker** (e.g. Serwist/next-pwa) | Installable on Android, app-like shell, offline read caching |
| Backend | **Python + FastAPI** | Fast to build, async, auto-generated OpenAPI docs for Postman testing; Python has the best PDF and AI SDK ecosystem |
| Validation | **Pydantic v2** | One schema validates both form submissions and AI tool arguments |
| Architecture | **Modular monolith** | One deployable, clear internal modules; microservices would add ops cost with no benefit at this size (§6) |
| Database | **Supabase Postgres** | Real relational DB with `NUMERIC`, FKs, constraints, RLS |
| Auth | **Supabase Auth** | Phone/email sign-in, JWTs the backend can verify, `auth.uid()` usable in RLS policies |
| File storage | **Supabase Storage** | Not used yet: bill PDFs are rendered on request from the unchanging bill instead of being stored (D20). Kept for later needs such as voice recordings |
| DB access from Python | **SQLAlchemy 2 (async) + Alembic** | Explicit SQL control, typed models, versioned migrations; `Decimal` maps natively to `NUMERIC` |
| LLM | **Any provider with reliable tool/function calling** — OpenAI is the brief's default | Final pick after an eval on Nepali + Romanised-Nepali commands (see `03-ai-assistant.md`) |
| Speech-to-text / text-to-speech | **To be chosen by evaluation** — Google Cloud STT/TTS is the first candidate | The brief (§6) requires testing Nepali quality, latency and cost before committing |
| PDF generation | **WeasyPrint** (HTML/CSS → PDF) | Renders Devanagari correctly via real font shaping (HarfBuzz); bills can be designed as HTML. ReportLab is the fallback but has historically weak Devanagari shaping |
| Frontend hosting | **Vercel** | Zero-config Next.js, free tier is adequate early |
| Backend hosting | **Render** | Simple Python deploys; **note** free-tier cold starts — see risks |
| Tooling | VS Code, Git, GitHub, Postman, Figma | As specified (§6) |

### One recommendation to flag (not a change yet)

WeasyPrint needs system libraries (Pango) on the server. That's straightforward on Render with a Docker deploy, but it means the backend should ship as a **Dockerfile from day one** rather than a bare `requirements.txt` build. I'll raise this again at Phase 1 before acting on it, per §13.

## 6. Monorepo layout

Follows §10, with additions marked `+` and explained below.

```
baaki-ko-sanga/
├── frontend/
│   ├── public/
│   │   ├── icons/                 # PWA icons, generated from the app-icon artboard
│   │   └── manifest.json
│   ├── src/
│   │   ├── app/
│   │   │   ├── globals.css        # design tokens (Tailwind v4 @theme)
│   │   │   ├── (auth)/login/
│   │   │   ├── dashboard/
│   │   │   ├── inventory/
│   │   │   ├── bookkeeping/
│   │   │   ├── bills/
│   │   │   └── assistant/
│   │   ├── components/
│   │   │   ├── ui/           +    # buttons, cards, sheets — design-system primitives
│   │   │   └── features/     +    # inventory/, bookkeeping/, bills/, assistant/
│   │   ├── hooks/
│   │   ├── lib/                   # api client, supabase client, money formatting
│   │   ├── i18n/             +    # ne.json, en.json
│   │   └── types/
│   └── package.json
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/                  # config, security, JWT verification, errors
│   │   ├── database/              # engine, session, base
│   │   ├── models/                # SQLAlchemy models
│   │   ├── schemas/               # Pydantic request/response + tool-arg schemas
│   │   ├── routers/               # thin HTTP layer
│   │   ├── services/              # ALL business logic and money math
│   │   ├── ai/               +    # orchestrator, tool registry, prompts
│   │   ├── voice/            +    # STT/TTS provider adapters
│   │   └── billing/          +    # PDF templates + renderer
│   ├── migrations/           +    # Alembic
│   ├── tests/                +
│   ├── Dockerfile            +
│   └── requirements.txt
│
├── supabase/                 +    # RLS policies & SQL kept under version control
├── docs/
├── .gitignore
└── README.md
```

**Why the additions:**

- `ai/`, `voice/`, `billing/` — the brief puts everything under `services/`. These three have provider-specific code (SDKs, prompts, templates) that's different in kind from business logic. Separating them keeps `services/` pure and testable. They still *call* `services/`; they never touch the DB themselves.
- `migrations/` — database changes must be versioned and repeatable, not hand-applied in the Supabase dashboard.
- `tests/` — §13 requires testing each feature before moving on; tests need a home from Phase 1.
- `supabase/` — RLS policies are security code and belong in git.
- `i18n/` — Nepali and English strings in one place rather than scattered through components.
- `components/ui` vs `components/features` — reusable primitives vs feature-specific compositions (§6 "reusable components").

## 7. Related documents

| Doc | Covers |
|---|---|
| `01-database-schema.md` | Tables, relationships, money types, RLS, idempotency, audit |
| `02-design-system.md` | Palette (from logo), contrast, typography, logo rebuild, components |
| `03-ai-assistant.md` | Voice + text pipeline, tool catalogue, safety rules, provider eval |
| `04-roadmap-and-risks.md` | Phases with exit criteria, PWA approach, risks |
| `05-open-questions.md` | Missing requirements that need your decision |
