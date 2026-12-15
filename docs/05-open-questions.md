# 05 — Open Questions & Missing Requirements

The brief (§14) asks to **identify missing requirements instead of making assumptions.** These are the gaps found while reading the brief and the logo file.

Each one has a **recommended default**, so work isn't blocked — but none of these defaults will be built until you confirm or change them. They're grouped by the phase they block.

---

## Already decided (recorded for reference)

| # | Question | Decision |
|---|---|---|
| D1 | Devanagari font: Hind (brief) or Mukta (logo)? | **Hind everywhere**; logo rebuilt in Hind 700 |
| D2 | Canonical brand name | **बाँकीकोसँग** · tagline **हर-हिसाब को साथी** · Latin **Baaki Ko Sanga** |
| D3 | Colour source (brief's reference image does not exist) | **Derived from the logo file's markup** |
| D4 | First deliverable | Architecture docs only; wait for approval before Phase 1 |
| D5 | Q1 — backend as a Docker deploy | **Yes** — `backend/Dockerfile` |
| D6 | Q2 — digits for amounts | **Western digits**, lakh/crore grouping, रु prefix — `frontend/src/lib/money.ts` |
| D7 | Q3 — sign-in | **Email + password and Google** (Supabase Auth) |
| D8 | Q4 — roles | **Owner + Staff**, as proposed below |
| D9 | Q5 — businesses per user | **One** in the MVP — enforced in `create_business()` / `add_staff_member()`; the schema supports many |
| D10 | Q6 — units | **Default taken:** fixed list `pcs kg g ltr ml packet box plate service`, no conversion — CHECK in migration 0003; easy to extend |
| D11 | Q7 — stock below zero | **Default taken:** allowed; the stock sheet shows "Stock will go to −2" before confirming |
| D12 | Staff and cost prices *(Phase 3 detail of Q4)* | Staff see stock and selling prices; **purchase prices and stock value are hidden** from staff (they reveal margins) |
| D13 | Q8 — "basic profit" | **Trading view:** sales − cost of goods sold − expenses (owner only) |
| D14 | Q9 — expenses table | **Default taken:** folded into `transactions` (`type = 'expense'`) |
| D15 | Q10 — payment methods | **Default taken:** labels only — cash, QR / wallet, bank, other; no gateway |
| D16 | Q11 — calendar | **Bikram Sambat:** BS dates shown with AD secondary; daily totals use Nepal-time days, monthly totals use BS months |
| D17 | Q12 — returns | **Default taken:** void a whole transaction with a reason; no partial returns |
| D18 | Interface language | **One at a time** (Nepali or English), from the profile setting; was Nepali + English together |
| D19 | Q13 — PAN bill rules | **Default taken:** immutable bills; gapless numbers per business per fiscal year (`2083/84-000001`); seller details copied at issue; cancel with a reason, never delete. Every bill belongs to a sale |
| D20 | Q14 — printer | **Default taken:** A4 and A5 PDF, in Nepali or English; rendered on request (not stored). 80 mm thermal later |
| D21 | Q15 — bill charges | **Default taken:** discount only, held on the sale so sales and profit include it. No VAT, no other charges |
| D22 | Amount in words | Both languages, South Asian grouping (lakh, crore). Nepali number words to be checked by a native reader before customer use |
| D23 | Q16 — reply script | **Default taken:** replies follow the user's language setting; Nepali in Devanagari even for Romanised input |
| D24 | Q18 — staff and the assistant | **Default taken:** staff can record sales and expenses through the assistant; purchases, other income, stock changes and new products are owner-only |
| D25 | Q19 — cost ceiling | **Default taken:** 200 assistant messages per business per Nepal day (`ASSISTANT_DAILY_LIMIT`) |
| D27 | Voice to text | **Gemini, same free key** (D26): the app records 16 kHz mono WAV in the browser; the backend sends it to the model as audio and returns a transcript. Switchable with `STT_MODEL`. Free-tier audio may be used by Google |
| D28 | Spoken replies | **The phone's own text-to-speech** (free). A play button only when the phone has a voice for the language (no Hindi stand-in for Nepali); replies to spoken messages are spoken automatically |
| D29 | Q17 — voice recordings | **Default taken:** audio is never stored or logged; only the transcript, as an ordinary message marked `voice` |
| D30 | Q20 — speech evaluation | **Build first, measure before real customers:** the owner records Nepali clips later; Phase 7's exit bar is measured on them |
| D34 | Shop phone | **Required, exactly 10 digits** (e.g. 98XXXXXXXX) when creating a business and when editing it (owner's request). Checked in the API and the form; older businesses without a phone must add one the next time they save settings |
| D35 | Staff not yet signed up | **Invites:** the owner can add any email as staff. With no account yet it becomes a pending invite (owner can cancel); the person joins as staff on first sign-in with that email, once confirmed (migration 0008). A new user with no business first chooses **"I own a shop"** (shop form) or **"I'm staff"** (no form: shows their email to give the owner, checks every 15 s and on "Check again"), so staff never create a separate shop by mistake. Trade-off: the owner can now tell whether an email already has an account |
| D31 | Q22 — hosting | **Free demo first:** Vercel Hobby (frontend), Render free with Docker (backend), Supabase free. Known limits: Vercel Hobby is non-commercial only; Render sleeps after 15 idle minutes (~1 min to wake); Supabase pauses after a week idle. Paid plans before real shops rely on it |
| D32 | Q21 — offline | **Default taken:** read-only. The installed app opens offline with the last-seen pages and data, a banner with the last-updated time, and saves refused plainly. No offline queue |
| D33 | Q24 — export | **CSV export added** (owner's request): a BS month's transactions from the Hisab screen, owner only, for the accountant |
| D26 | Assistant provider | **Free tier only** (no budget): any OpenAI-compatible provider with tool calling, set in `backend/.env` — Gemini (default address) or Groq. Free-tier data may be used by the provider; revisit before real customers |

---

## Blocks Phase 1 — Foundation

### Q1. Backend as a Docker deploy? — ✅ decided (D5)
WeasyPrint (for Nepali PDFs) needs system libraries, so the backend is easiest to ship as a Dockerfile on Render.
**Default:** Yes, Dockerfile from day one.

### Q2. Western or Devanagari digits for amounts? — ✅ decided (D6)
`रु 1,250.00` or `रु १,२५०.००`? Inter's tabular numerals only cover Western digits; Devanagari digits would come from Hind and are not tabular.
**Default:** Western digits everywhere for amounts (common on Nepali receipts and in apps like eSewa/Khalti), with Nepali-language labels around them.

---

## Blocks Phase 2 — Auth & business profile

### Q3. How do users sign in? — ✅ decided (D7)
Phone + SMS OTP is the most natural for this audience, but Supabase's built-in SMS providers (e.g. Twilio) are costly for Nepal delivery, and local SMS gateways aren't built in.
**Default:** Email + password (or Google sign-in) for the MVP; phone OTP evaluated as a follow-up.

### Q4. Roles — owner vs staff — ✅ decided (D8)
§9 includes `business_members`, but no section says what different members may do.
**Default:** two roles.
- **Owner:** everything.
- **Staff:** record sales and expenses, view stock. Cannot void, edit prices, delete or deactivate products, cancel bills, or see profit.

### Q5. Can one user have several businesses? — ✅ decided (D9)
The schema already allows it.
**Default:** Allowed in data, but the MVP UI shows one business; a switcher comes later if needed.

---

## Blocks Phase 3 — Inventory

### Q6. Units of measure — ✅ default taken (D10)
Not specified, but kirana stock is mixed (pieces, kg, litres, packets).
**Default:** fixed list — `pcs`, `kg`, `g`, `ltr`, `ml`, `packet`, `box`, `plate`, `service` — chosen per product. No unit conversion (buying in boxes, selling in pieces) in the MVP.

### Q7. Selling below zero stock? — ✅ default taken (D11)
Shops often sell before they've entered the purchase.
**Default:** Allowed, with a warning ("Stock will go to −2"). Blocking the sale would push people back to the notebook.

---

## Blocks Phase 4 — Bookkeeping

### Q8. What does "basic profit" mean? — ✅ decided (D13): trading view
Two reasonable definitions give very different numbers on a day you restock:
- **Cash view:** money in − money out. Simple, but buying a month of stock shows a big "loss" that day.
- **Trading view:** sales − cost of the goods sold − expenses. More accurate, but depends on purchase prices being entered.

**Default:** show the cash view labelled **"Money in / Money out"** and avoid the word "profit" until you choose.

### Q9. Keep `expenses` as its own table? — ✅ decided (D14)
`01-database-schema.md` recommends folding it into `transactions` (`type = 'expense'`) for a single money ledger.
**Default:** fold it in.

### Q10. Payment methods — ✅ decided (D15)
**Default:** labels only — Cash, QR / wallet (eSewa, Khalti, Fonepay), Bank, Other. **No payment-gateway integration** (out of scope). (- Dynamic QR generation for each bill, Merchant/payment provider integration, Automatic amount prefill, Payment status verification, Automatic bill status update after verified payment.)

### Q11. Calendar — ✅ decided (D16)
Bikram Sambat (BS) is what most shopkeepers think in; Gregorian (AD) is what systems store.
**Default:** store UTC timestamps; **display BS** dates in the Nepali UI with AD shown secondarily; English UI shows AD. Daily and monthly summaries follow BS months in the Nepali UI.

### Q12. Returns and refunds — ✅ decided (D17)
Not mentioned anywhere.
**Default:** MVP supports **voiding** a whole transaction (with reason). Partial returns come later.

---

## Blocks Phase 5 — PAN bills

### Q13. Mandatory content and format of a valid PAN bill — ✅ decided (D19): default
The brief lists fields (§4) but not the legal requirements. Please confirm, ideally with your accountant or current IRD guidance:
- Which fields are mandatory, and in which language(s)
- Whether the buyer's PAN is required above some amount
- Whether "amount in words" is required (and in Nepali, English, or both)
- Whether bills need a fiscal-year prefix and how numbering must work
- Rules for cancelling a bill once issued

**Default design** (already supports all of these): immutable bills, gapless per-fiscal-year numbering like `2082/83-000123`, seller details snapshot, cancellation with reason rather than deletion. **Not built:** VAT anything.

### Q14. Printer type — ✅ decided (D20): default
Many shops print on **58 mm or 80 mm thermal receipt printers**, not A4. The layout differs completely.
**Default:** A4/A5 PDF initially; design for future 80mm thermal support.

### Q15. Bill-level charges — ✅ decided (D21): default
§4 says "applicable charges and totals." Which charges? Discount? Delivery? Service charge (common in restaurants)?
**Default:** discount only. Others added on request. No tax lines.

---

## Blocks Phase 6–7 — Assistant

### Q16. Reply script for Romanised input — ✅ decided (D23): default
If a user types *"aaja ko sales kati bhayo"*, should the reply be Devanagari (*आजको बिक्री…*) or Romanised?
**Default:** Devanagari, following the user's language setting.

### Q17. Store voice recordings? — ✅ decided (D29): default
Keeping some audio (with consent) would help measure and improve Nepali recognition. It's also personal data.
**Default:** don't store audio; store transcripts and confidence only.

### Q18. Can staff use the assistant's write tools? — ✅ decided (D24): default
**Default:** staff can record sales and expenses through the assistant; product and stock changes are owner-only.

### Q19. Assistant cost ceiling — ✅ decided (D25): default
**Default:** a per-business daily message cap (e.g. 200) until real usage data exists.

### Q20. STT/TTS early evaluation — ✅ decided (D30): build first, record and measure later
`04-roadmap-and-risks.md` recommends recording and testing Nepali speech during Phases 3–4 to retire the biggest risk early.
**Default:** do it, as a side task, if you approve.

---

## Blocks Phase 8 — PWA & deployment

### Q21. Offline sales — ✅ decided (D32): default
**Default:** no offline writes in the MVP; reads cached with a "last updated" label.

### Q22. Hosting budget — ✅ decided (D31): free demo first
Free tiers sleep or pause (cold starts, paused DB).
**Default:** free during development; paid always-on backend and paid database before real users.

### Q23. Data region
**Default:** Supabase in Mumbai (closest region to Nepal).

### Q24. Data export and backup — ✅ decided (D33): CSV export
Owners may want their records out (for an accountant).
**Default:** CSV export of transactions — **flagged as a scope question**, since it's not one of the four features. Supabase's built-in backups cover disaster recovery.

---

## Product questions (not blocking)

### Q25. Pricing / subscription model
Not mentioned in the brief. Affects whether usage limits, plans, or billing logic are needed later.

### Q26. Logo weight
The Hind rebuild will be lighter (700 vs Mukta's 800). If it looks too weak at small icon sizes, keep the original Mukta artwork for the mark only?
**Default:** decide after seeing the rebuild rendered in Phase 1.

---

## Future possibilities — explicitly out of MVP scope

Recorded so they aren't lost, and so they aren't built (§4, §13):

- ~~**Customer credit / *udhaaro* tracking**~~ — **built 2026-12-15** at the owner's request (migration 0009, `/baaki` screens): customers, an append-only credit ledger (credit given / payment received, owner-only void), sales on credit (`payment_method = credit`, linked to the customer in the same step; voiding the sale voids the credit), a payment can't exceed what is owed, and WhatsApp / SMS reminders. The assistant does not record credit yet.
- VAT bills, VAT returns, IRD compliance automation — excluded by §4.
- Offline sales with sync.
- Payment-gateway integration.
- Multi-branch businesses and business switcher.
- Reports beyond daily/monthly summaries; charts.
- Native Android/iOS apps — excluded by §5.
