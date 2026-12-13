# बाँकीकोसँग · Baaki Ko Sanga

*हर-हिसाब को साथी* — simple, AI-assisted business management for small shops in Nepal.
Mobile-first PWA: inventory, bookkeeping, PAN bills, and a Nepali/English voice + text assistant.

| Folder | What |
|---|---|
| `frontend/` | Next.js 16 + React + TypeScript + Tailwind CSS v4 |
| `backend/` | Python FastAPI modular monolith, SQLAlchemy (async) + Alembic |
| `docs/` | Architecture, schema, design system, assistant, roadmap, open questions |

Start with [`docs/00-architecture.md`](docs/00-architecture.md).

## Status

| Phase | | Status |
|---|---|---|
| 0 | Architecture & design docs | ✅ Done |
| 1 | Project foundation | ✅ Done (Docker image build not yet verified) |
| 2 | Authentication & business profile | ✅ Done — isolation tests pass against the dev project |
| 3 | Dashboard & inventory | ✅ Built and tested — shopkeeper usability check still to do |
| 4 | Bookkeeping | ✅ Built and tested — sales, purchases, income, expenses, voiding, daily / BS-monthly summaries |
| 5 | PAN bills | ✅ Built and tested — bills for sales, gapless numbers per fiscal year, A4/A5 PDF in Nepali or English, cancel; still to do: a test print on your real printer |
| 6 | AI text assistant | Next |

## Prerequisites

- Node.js 20+ and npm
- Python 3.12+ (developed on 3.14)
- Git
- Docker Desktop (to build the backend image)
- A free [Supabase](https://supabase.com) project — needed from Phase 2

## Run locally

Commands are for **Git Bash** on Windows (PowerShell equivalents noted).

### 1. Backend — http://localhost:8000

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # macOS/Linux: .venv/bin/python
cp .env.example .env                                         # PowerShell: Copy-Item .env.example .env
.venv/Scripts/python -m uvicorn app.main:app --reload
```

Check: open http://localhost:8000/health → `{"status":"ok", ..., "database":"not_configured"}`.
Interactive API docs (development only): http://localhost:8000/docs

### 2. Frontend — http://localhost:3000

In a second terminal:

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Check: http://localhost:3000 → dashboard shell. http://localhost:3000/design-check → fonts, amounts, palette, and a live backend status.

### 3. Connect Supabase (database + sign-in)

Use a **development** project for local work; create a separate one for production later.

1. Create a project at supabase.com — choose the **Mumbai** region (closest to Nepal).
2. **Database** — Project Settings → Database → Connection string → **URI** (session pooler). Put it in `backend/.env` as `DATABASE_URL=...` with your database password filled in.
3. **API keys** — Project Settings → API:
   - Project URL → `SUPABASE_URL` in `backend/.env` **and** `NEXT_PUBLIC_SUPABASE_URL` in `frontend/.env.local`
   - Publishable key (`sb_publishable_…`) → `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` in `frontend/.env.local`
   - If your database password contains `@ : / ? # [ ]` or spaces, URL-encode them in `DATABASE_URL` (e.g. `@` → `%40`) — or reset the password to letters and digits only
4. **Apply migrations** (creates tables, security rules and sign-up trigger):
   ```bash
   cd backend
   .venv/Scripts/alembic upgrade head
   ```
5. **Auth settings** — Authentication → URL Configuration:
   - Site URL: `http://localhost:3000`
   - Redirect URLs: add `http://localhost:3000/auth/callback`
   - Authentication → Providers → Email: set minimum password length to **8**.
6. **Google sign-in** — in [Google Cloud Console](https://console.cloud.google.com/apis/credentials): create an OAuth client ID (type *Web application*), and add the callback URL that Supabase shows under Authentication → Providers → Google as an authorized redirect URI. Paste the client ID and secret into that Supabase page and enable Google.
7. Restart both servers. `/health` should report `"database":"ok"`, and http://localhost:3000 should send you to the login page.

### 4. PDF bills (Phase 5)

Bill PDFs are made with WeasyPrint, which needs the **Pango** text library. Without it the app still works, but *Download* / *Print* on a bill says PDFs aren't set up.

- **Docker / Render (Linux):** nothing to do — the Dockerfile installs it.
- **Windows (local development):** point the backend at a folder of Pango DLLs in `backend/.env`, then restart it:
  ```
  WEASYPRINT_DLL_DIRECTORIES=C:\Users\user\.baaki\pango\bin
  ```
  That folder holds the MSYS2 UCRT64 Pango packages, unpacked on their own (checksums verified against repo.msys2.org). Alternatively, with an up-to-date MSYS2, run `pacman -S mingw-w64-ucrt-x86_64-pango` and use `C:\msys64\ucrt64\bin`.

The fonts (Hind, plus Noto Sans Devanagari for the digits ०–९) are bundled in `backend/app/bills/fonts`, so PDFs look the same on every machine.

### 5. Integration tests (Phase 2–5 exit checks)

These tests create throw-away accounts in your **development** project, then delete them. They prove that one business can't read or change another's data (through the API *and* directly in Postgres) and that staff permissions hold. For inventory they also prove that current stock always equals the sum of the stock history, even with simultaneous changes; that a product with history can't be deleted; and that 2.5 kg stays exactly 2.5. For bookkeeping they prove that a retried save (same `Idempotency-Key`) records once, even when sent simultaneously; that daily and monthly totals match hand-calculated figures, including a sale at 23:50 Nepal time; that voided entries leave every total; and that nobody, not even the database owner, can edit a recorded transaction. For bills they prove that 50 bills issued at the same moment get 50 consecutive numbers with no gaps or duplicates (even with failed attempts mixed in), that a bill can't be edited, and that a voided sale's bill is cancelled.

Add to `backend/.env` (test-only — never put the service-role key in the frontend or production settings):

```
SUPABASE_ANON_KEY=...          # Project Settings → API Keys → "Legacy API keys" tab → anon
SUPABASE_SERVICE_ROLE_KEY=...  # same tab → service_role
```

```bash
cd backend
.venv/Scripts/python -m pytest tests/integration -v
```

## Tests

```bash
cd backend && .venv/Scripts/python -m pytest      # API tests
cd frontend && npm run typecheck && npm run lint  # type check + lint
```

## Docker (backend)

```bash
cd backend
docker build -t baaki-backend .
docker run --rm -p 8000:8000 --env-file .env baaki-backend
```

## Security rules

- Secrets live only in `backend/.env` (local) or the host's environment settings (Render/Vercel). `.env` files are git-ignored.
- The frontend may only hold `NEXT_PUBLIC_*` values — the Supabase **anon** key is fine, the **service-role** key never.
- All money is computed by the backend as exact decimals; the frontend only formats it.
