# 02 — Design System

**Status:** Implemented in Phase 1 as Tailwind v4 tokens in `frontend/src/app/globals.css` (`@theme`). Change a token here first, then there.

**Brand:** बाँकीकोसँग · tagline *हर-हिसाब को साथी* · Latin *Baaki Ko Sanga*
**Personality (§7):** warm, friendly, modern, minimal, trustworthy, approachable. Not an enterprise accounting dashboard.

---

## 1. Where the palette comes from

The brief (§7) refers to an attached colour reference image. **No such image exists** — confirmed with you. The only colour source is `Baaki Ko Sanga Logo.html`.

That file is a saved bundle: a gzip+base64 manifest containing three nested pages, each with its own manifest. Unpacking both levels exposes three artboards — **Primary logo**, **Logo on Terracotta**, **App icon** — with their colours as literal hex values in inline styles. The values below are read directly from that markup, not estimated from pixels.

They map onto all six pastels the brief names, plus a sage step and a warm canvas.

## 2. Brand palette

| Token | Hex | Where it appears in the logo | Brief's name (§7) | Role in the app |
|---|---|---|---|---|
| `terracotta-500` | `#A36361` | `बाँकी` on light ground; full background of reverse board and app icon | Terracotta / muted reddish brown | Brand mark, large display, illustration |
| `sage-500` | `#55695D` | `कोसँग`, `हर-हिसाब` | Muted sage green | Secondary text, success, positive figures |
| `sage-300` | `#9EABA2` | Right rule, primary lockup | (lighter sage step) | Decorative dividers only |
| `mint-300` | `#B0D1C5` | Right rule on reverse board; app-icon underline | Soft mint green | Surface accents, selected states |
| `yellow-300` | `#EEC98C` | `बाँकी` on reverse board; app-icon glyph | Warm pastel yellow | Highlights, warnings (as background) |
| `peach-300` | `#E8B2A5` | Left rule on reverse board | Soft peach | Supporting fills |
| `rose-300` | `#D3A2A0` | Left rule, primary lockup | Dusty rose | Supporting fills |
| `canvas` | `#FBF8F4` | Primary artboard background | (warm neutral) | App background |

## 3. Derived tokens — added for accessibility

The brand colours are pastels: excellent as fills, mostly too light to carry text. These additions do the text and interactive work. Each was chosen by computing its contrast, not by eye.

| Token | Hex | Why it exists |
|---|---|---|
| `terracotta-700` | `#975A58` | Brand terracotta measures **4.39** on canvas — fails AA for body text. This darker step measures **5.06** on canvas and **5.36** with white on top. Used for primary buttons, links, focus rings |
| `sage-700` | `#455A4E` | Text on full-strength mint (`4.52`) |
| `ink` | `#1F1E1D` | Primary text |
| `ink-muted` | `#5F5B57` | Secondary text, captions, timestamps |
| `border-strong` | `#838C86` | Input and control outlines — WCAG 1.4.11 requires ≥ 3:1 for UI component boundaries |
| `error-600` | `#A8322A` | Errors. Deliberately redder than terracotta: since terracotta is the *primary action* colour, an error must not look like a button |
| `surface` | `#FFFFFF` | Cards on canvas |
| `mint-100` | `#E4F0EB` | Tinted surfaces (assistant bubbles, selected rows) |
| `sage-50` | `#EEF1EF` | Neutral tinted surface |
| `yellow-100` | `#FBF0DC` | Highlight / warning background |
| `peach-100` | `#FAEAE5` | Soft supporting surface |
| `rose-100` | `#F5E6E5` | Error / destructive-confirm background |

## 4. Measured contrast

Computed with the WCAG 2.x relative-luminance formula. Thresholds: **4.5** normal text · **3.0** large text (≥ 24 px, or ≥ 18.66 px bold) and UI component boundaries.

### Approved pairs

| Foreground | Background | Ratio | Use |
|---|---|---|---|
| `ink` | `canvas` | 15.72 | Body text |
| `ink` | `surface` | 16.64 | Body text on cards |
| `ink` | `mint-100` / `sage-50` | 14.24 / 14.63 | Text on tinted surfaces |
| `ink` | `yellow-100` / `peach-100` / `rose-100` | 14.74 / 14.24 / 13.74 | Text on soft surfaces |
| `ink` | `mint-300` / `yellow-300` / `peach-300` / `rose-300` | 10.12 / 10.60 / 8.99 / 7.49 | Text on full-strength pastel chips |
| `ink-muted` | `canvas` / `surface` / `mint-100` | 6.36 / 6.73 / 5.76 | Secondary text |
| `terracotta-700` | `canvas` / `surface` | 5.06 / 5.36 | Links, text buttons |
| `terracotta-700` | `yellow-100` | 4.75 | Accent text on highlight |
| white | `terracotta-700` | 5.36 | **Primary button label** |
| white | `sage-500` | 5.89 | Secondary filled button label |
| `sage-500` | `canvas` / `surface` / `mint-100` | 5.56 / 5.89 / 5.04 | Positive figures, success text |
| `sage-700` | `mint-300` | 4.52 | Text on mint chips |
| `error-600` | `canvas` / `surface` / `rose-100` | 6.29 / 6.66 / 5.49 | Error text |
| white | `error-600` | 6.66 | Destructive button label |
| `border-strong` | `canvas` / `surface` | 3.27 / 3.47 | Input outlines |

### Restricted pairs

| Pair | Ratio | Rule |
|---|---|---|
| `terracotta-500` on `canvas` | 4.39 | Large display text (≥ 24 px) and icons only. Use `terracotta-700` for anything smaller |
| white on `terracotta-500` | 4.65 | Passes, but narrowly — prefer `terracotta-700` for buttons so hover/pressed states have headroom |
| `yellow-300` on `terracotta-500` | 2.96 | **Logo only.** Logotypes are exempt from WCAG 1.4.3; this pair must never be reused for UI text |
| `sage-300` on `canvas` | 2.25 | Decorative dividers only — never a control boundary |
| `rose-300` on `canvas` | 2.10 | Fills only |

**Never rely on colour alone.** Low-stock, error, and success states always pair colour with an icon *and* a word — some users may not distinguish rose from peach, and colour carries no meaning for screen-reader users.

## 5. Colour usage rules

Following §7's assignment:

| Purpose | Colours |
|---|---|
| Surfaces, secondary backgrounds | `canvas`, `surface`, `mint-100`, `sage-50` |
| Highlights (today's total, new item) | `yellow-100` background, `yellow-300` accents |
| Supporting elements (category chips, illustrations) | `peach-*`, `rose-*` |
| Primary actions, key accents | `terracotta-700` (interactive), `terracotta-500` (brand) |
| Readability | `ink`, `ink-muted`, `border-strong` |

**Restraint rule (§7 "avoid excessive use of all six"):** a single screen uses **terracotta + at most two** of the other brand hues. The rest of the screen is canvas, white and ink.

## 6. Typography

### Families (your decision: Hind everywhere)

| Role | Family | Weight |
|---|---|---|
| Nepali / Devanagari headings | **Hind** | 500 |
| English / Latin headings | **Inter** | 500 |
| Nepali body text and labels | **Hind** | 400 |
| English body text and labels | **Inter** | 400 |
| Every amount, price, total, quantity | **Inter**, `font-variant-numeric: tabular-nums` | 400 / 500 |
| Logo wordmark | **Hind** | 700 (heaviest Hind cut) |

These are exactly the brief's §7 weights. The only change from the logo file is the family: the original logo used Mukta 500/800, and it gets rebuilt in Hind (§8 below).

### One stack, correct glyphs automatically

```css
font-family: "Inter", "Hind", system-ui, sans-serif;
```

Inter contains **no Devanagari glyphs**. So in this order the browser draws Latin characters with Inter and falls through to Hind for every Devanagari character — per character, within the same line. Mixed text like *"आज 5 ota Coke बेचियो"* renders each script in its intended face with no per-span markup.

Hind is loaded with both its `devanagari` and `latin` subsets through `next/font/google`, which self-hosts the files (no runtime call to Google — verified in Phase 1), preventing the "Latin font with missing Devanagari" fallback problem §7 warns about.

### Scale (mobile-first)

| Token | Size / line-height | Use |
|---|---|---|
| `display` | 32 / 40 | Big dashboard figure ("रु 12,450") |
| `title` | 24 / 32 | Screen titles |
| `heading` | 20 / 28 | Section headings |
| `body-lg` | 18 / 28 | **Default body** |
| `body` | 16 / 26 | Dense lists |
| `caption` | 14 / 22 | Timestamps, helper text — never below 14 |

**Why the base is 18 px, not 16:** Devanagari at the same nominal size reads visibly smaller than Latin, because the headline (शिरोरेखा) and matras eat vertical space. Our users include older shopkeepers reading on budget phones in bright shops. Line-heights are generous (≈ 1.55) so upper and lower matras don't collide between lines. Inputs are never below 16 px, which also stops iOS zooming on focus.

### Numbers

- Currency symbol **रु** in both languages, as §4 asks (*NPR / रु*).
- **Nepali digit grouping** (lakh/crore): `रु 1,23,456.00`, not `रु 123,456.00`. `Intl.NumberFormat('en-IN', { minimumFractionDigits: 2 })` produces this grouping.
- Always two decimals on money; quantities show decimals only when non-integer (`5 pcs`, `2.5 kg`).
- Tabular numerals everywhere a number can sit above another number, so columns of amounts align.
- Formatting lives in **one** helper (`lib/money.ts`). The frontend only *formats* numbers the backend computed — it never does arithmetic on money.
- **Western digits** for all amounts (decided — `05-open-questions.md` Q2).

## 7. Layout, touch, and components

### Foundations

| Rule | Value |
|---|---|
| Minimum touch target | **48 × 48 px** (§3 "large touch-friendly buttons") |
| Primary button height | 56 px, full width on mobile |
| Spacing scale | 4 · 8 · 12 · 16 · 24 · 32 · 48 |
| Radii | 12 px controls · 16 px cards · 24 px bottom sheets |
| Icons | Lucide, 24 px, **always paired with a text label** for navigation and primary actions |
| Target device | 360 × 800 Android, mid-range, mobile data |
| Theme | Light only for MVP |

### One language at a time

The interface shows **either Nepali or English, never both side by side** (decided after Phase 4). Signed in, the language saved in the user's profile (Settings → My profile) decides; on the login page a नेपाली / English switch is stored on the phone, and a new account keeps that choice. Default: Nepali. Every label still exists in both languages (`src/i18n/labels.ts`); components render one through `useLanguage()` (`src/i18n/language.tsx`). Not translated: the logo and tagline (brand), the रु sign, and data people type (product names show the Nepali name in Nepali mode when one exists).

### Component inventory (for §8)

| Component | Notes |
|---|---|
| **Bottom navigation** | 4 labelled tabs — Home · Stock · Hisab · Bills — plus a raised centre **mic/assistant** button. Assistant is one tap from everywhere (§8) |
| **Quick-action grid** | 2 × 2 large tiles: *Record sale*, *Add expense*, *Add stock*, *New bill*. Icon + label in the user's language |
| **Stat card** | One figure, one label, optional delta. Big tabular number |
| **Transaction row** | Type icon · description · time · amount (right-aligned, tabular). Voided rows struck through and labelled |
| **Product row** | Name · unit · on-hand quantity · low-stock badge |
| **Low-stock badge** | `yellow-100` fill · warning icon · word "कम स्टक / Low" — not colour alone |
| **Confirmation sheet** | Bottom sheet showing *exactly* what will be saved, with two large buttons: **Confirm** (terracotta-700) and **Change** (outline). Used by both forms and the assistant |
| **Success toast** | Sage icon + "Saved: 5 × Coke, रु 300" — §3 "clear confirmation messages" |
| **Assistant bubble** | User: `surface`; assistant: `mint-100`. Tool results render as structured cards, not prose |
| **Mic button** | 64 px; idle / listening (pulsing ring) / processing / error states, each with a text label |
| **Amount input** | Numeric keypad (`inputmode="decimal"`), रु prefix, tabular digits |
| **Empty state** | Friendly illustration + single next action ("Add your first product") |

### Dashboard (§8) — and nothing more

1. Greeting + business name
2. **Today's sales** and **today's expenses** — two stat cards
3. Stock overview — count of low-stock items, tap to view
4. Quick-action grid
5. Recent transactions — last 5, then "See all"
6. Assistant shortcut — the centre nav button

No charts, no profit graphs, no multi-period comparisons on the home screen. Those belong on the Hisab screen, if anywhere.

## 8. Logo rebuild specification (Hind)

Per your decision, the logo moves from Mukta to Hind. Geometry, colours, and layout are kept from the original artboards; only the face changes. **This is a spec — it is executed in Phase 1 (design tokens) and Phase 8 (PWA icons), not now.**

### Weight change to expect

The original wordmark is Mukta **800**. Hind's heaviest weight is **700**. The rebuilt wordmark will be visibly lighter. If that reads too weak at icon sizes, the fallback is to keep the original Mukta artwork for the mark only — a decision to make once you see it rendered, not now.

### Primary lockup — 1000 × 520, background `#FBF8F4`

| Element | Spec |
|---|---|
| Wordmark | Hind 700, 150 px, line-height 1.35. `बाँकी` in `#A36361`, `कोसँग` in `#55695D`, set solid (no space) |
| Tagline row | Flex row, centred, 20 px gap |
| Left rule | 64 × 6 px, radius 3, `#D3A2A0` |
| Tagline | Hind 500, 46 px. `हर-हिसाब` in `#55695D`, `को साथी` in `#A36361` |
| Right rule | 64 × 6 px, radius 3, `#9EABA2` |

### Reverse lockup — 1000 × 520, background `#A36361`

| Element | Spec |
|---|---|
| Wordmark | `बाँकी` in `#EEC98C`, `कोसँग` in `#FFFFFF` |
| Tagline | Entire line `#FFFFFF` |
| Rules | Left `#E8B2A5`, right `#B0D1C5` |

### App icon — 520 × 520

| Element | Spec |
|---|---|
| Tile | `#A36361`, corner radius 112 px |
| Glyph | `बाँ`, Hind 700, 230 px, `#EEC98C` |
| Underline | 180 × 18 px, radius 9, `#B0D1C5` |

### Production notes

- Final logo files are exported as **SVG with text converted to outlines**, so the mark never depends on a font loading.
- **PWA icon set:** 192 px and 512 px `any`; a 512 px `maskable` version with a **full-bleed** terracotta square and no baked-in radius (Android applies its own mask), with the glyph inside the central 80 % safe zone; 180 px `apple-touch-icon`; 32 px and 16 px favicons.
- At 16–32 px the underline may disappear; check legibility before shipping.
