# 03 — AI Assistant (Voice + Text)

**Status:** Text assistant (Phase 6, §11) and voice (Phase 7, §12) built — those sections say what was implemented and how it differs from the proposal below.

---

## 1. Principles

These come straight from the brief (§4, §6, §12) and are non-negotiable:

1. **Optional, never required.** Every action the assistant can take is also reachable through ordinary buttons and forms. Voice is never mandatory; text is never mandatory.
2. **Voice and text are equal.** Same capabilities, same pipeline. The user can switch mid-conversation.
3. **The model never invents a number.** Every figure it states comes from a tool that read the database in that turn.
4. **The model never writes directly.** Writes become *proposals*; the user confirms; then the backend executes the validated proposal.
5. **The assistant is just another client of the service layer.** It calls the same `services/` functions as the UI, with the same validation (see `00-architecture.md` §4).

## 2. Pipeline

```
 ┌───────────── browser ─────────────┐        ┌──────────────────────── backend ─────────────────────────┐
 │                                   │        │                                                           │
 │  [🎤 hold/tap] ─▶ MediaRecorder ──┼─audio─▶│  voice/stt  ──▶ transcript (+confidence)                  │
 │                                   │        │        │                                                  │
 │  [⌨ type]  ─────────────────────── ┼─text──▶│        ▼                                                  │
 │                                   │        │  ai/orchestrator                                          │
 │                                   │        │    • loads last N messages + session context              │
 │                                   │        │    • calls LLM with tool definitions                      │
 │                                   │        │    • for each tool call:                                  │
 │                                   │        │        Pydantic validate ─▶ services/* ─▶ Postgres (RLS)  │
 │                                   │        │        READ  → result goes back to the LLM                │
 │                                   │        │        WRITE → pending_actions row (NOT executed)         │
 │                                   │        │    • loop ≤ 5 tool rounds, then answer                    │
 │                                   │        │        │                                                  │
 │  chat bubble + result cards  ◀────┼────────┼────────┤                                                  │
 │  confirmation sheet          ◀────┼────────┼── preview of pending action                              │
 │  ▶ play reply (optional)     ◀────┼─audio──┼── voice/tts (only if user is in voice mode or taps ▶)    │
 │                                   │        │                                                           │
 │  [Confirm] ───────────────────────┼─id────▶│  POST /assistant/actions/{id}/confirm                     │
 │                                   │        │    re-validate · idempotency · execute · audit            │
 └───────────────────────────────────┘        └───────────────────────────────────────────────────────────┘
```

### Why voice-to-text happens on the server, not in the browser

Chrome on Android offers a free built-in speech API, but it gives us no control over the provider, no confidence scores we can log, inconsistent Nepali support across devices, and no way to evaluate or improve quality. Recording in the browser and transcribing on the backend keeps the provider swappable and measurable. The browser API can be revisited later as a zero-cost fallback.

### Interaction choices

- **Tap-to-talk**, not always-listening. Better for battery, privacy, and noisy shops. Tap once to start, tap again (or 1.5 s of silence) to stop.
- **The transcript appears immediately** as the user's message bubble, so they can see what was heard. If it's wrong, they tap it to edit and resend as text.
- **Spoken replies are short.** The text bubble can hold a table; the spoken version says the one key fact ("आजको बिक्री बाह्र हजार चार सय पचास रुपैयाँ").
- **Microphone permission** is requested only on first mic tap, with a plain-language explanation first. If denied, the mic button shows a clear "turn on microphone in settings" state — and text input still works.

## 3. Tool catalogue

The model sees only these tools. Each has a Pydantic argument schema; the same schema validates the manual form for that operation.

**`business_id` and `user_id` are never tool arguments.** They are injected from the authenticated session. The model cannot address another business, even if a prompt tried to make it.

### Read tools — execute immediately

| Tool | Arguments | Returns |
|---|---|---|
| `find_products` | `query`, `limit` | Matching products (by name, Nepali name, aliases) with id, unit, price, on-hand |
| `get_stock_level` | `product_id` | On-hand quantity, unit, low-stock flag |
| `list_low_stock` | — | Products at or below threshold |
| `get_product_history` | `product_id`, `period` | Recent stock movements |
| `get_sales_summary` | `period` (`today`·`yesterday`·`this_week`·`this_month`·`custom` + dates) | Total, count, top items — computed in SQL |
| `get_expense_summary` | `period`, optional `category` | Total, by category |
| `get_profit_summary` | `period` | Money in, money out, net — per the definition in `01-database-schema.md` §5 |
| `get_transactions` | `period`, optional `type`, `limit` | Recent rows |

`find_products` matters more than it looks: the model resolves "Coke" to a real `product_id` through it, so it never guesses or fabricates an id.

### Write tools — create a proposal, never execute

| Tool | Arguments | Proposal preview |
|---|---|---|
| `record_sale` | `items[{product_id, quantity, unit_price?}]`, `payment_method?`, `occurred_at?` | "5 × Coke @ रु 60 = रु 300 · Cash · Today" |
| `record_purchase` | `items[{product_id, quantity, unit_cost}]`, `supplier?` | "Bought 20 × Wai Wai @ रु 18 = रु 360" |
| `record_expense` | `amount`, `category`, `note?` | "Expense: Transport · रु 500" |
| `record_income` | `amount`, `category`, `note?` | "Income: Other · रु 1,000" |
| `adjust_stock` | `product_id`, `quantity_delta`, `reason` | "Noodles stock +20 (was 12 → will be 32)" |
| `add_product` | `name`, `unit`, `selling_price`, `purchase_price?`, `opening_qty?` | "New product: Basmati Rice · kg · रु 180/kg · 0 in stock" |

**Deliberately excluded from the assistant:** voiding transactions, deleting products, editing prices, cancelling bills, and issuing PAN bills. Those are destructive or legally significant, and they stay in the manual UI where the user sees the full record. This can be revisited after the MVP.

If `unit_price` is omitted in a sale, the backend fills the product's current selling price. If the user *states* a different price, the preview shows both ("रु 55 — usual price रु 60") so a mis-heard number is easy to spot.

## 4. Confirmation flow

1. Model calls a write tool → backend validates → inserts `pending_actions` with the validated payload and a human-readable preview → returns `{pending_action_id, preview}` to the model *and* the UI.
2. UI shows the **confirmation sheet** (same component as manual forms): exactly what will be saved.
3. User taps **Confirm** → client sends only the action id + an idempotency key. It **cannot** send new amounts.
4. Backend re-checks that the action is `pending`, unexpired (10 min), belongs to this user and business, re-validates against current data (product still active, stock still sufficient), then executes via `services/` in one DB transaction and writes `audit_log`.
5. UI shows a success toast with what was recorded (§4 "show users what was recorded").

Corrections: if the user says *"haina, 6 ota"* ("no, 6") while a proposal is pending, the model issues a new proposal and the old one is marked `cancelled`. Only one proposal per conversation is live at a time.

Voice-confirm ("हो" / "yes") is **not** accepted for writes in the MVP — confirmation is a tap. Spoken yes/no is exactly the kind of short, noisy utterance STT gets wrong.

## 5. Anti-hallucination rules

Enforced in three layers, not just by asking nicely in the prompt:

| Layer | Mechanism |
|---|---|
| **Prompt** | System prompt states: never state a money figure or quantity unless it came from a tool result in this turn; if information is missing, ask; never assume a price, quantity, or product |
| **Structure** | Figures are shown to the user primarily as **result cards rendered from tool output**, not from the model's prose. The prose is a short summary around the card |
| **Guard** | After generation, the backend extracts every number in the assistant's text and checks it appears in (or is a formatting of) a tool result from this turn. On mismatch, the message is replaced with the card alone plus a generic sentence, and the event is logged for review |

Missing information always produces a question, never a default:

- *"Coke bechiyo"* (no quantity) → "कति वटा Coke बेच्नुभयो?"
- *"expense add gara"* (no amount) → "कति रुपैयाँको खर्च हो?"

Ambiguity produces a choice, never a guess:

- Two Coke products (250 ml and 500 ml) → "कुन Coke? ① 250 ml (रु 40) ② 500 ml (रु 60)" with tappable options.

## 6. The brief's own example commands, end to end

| Command (§4) | Language | Tools | Result |
|---|---|---|---|
| *"Aaja 5 ota Coke bechiyo."* | Romanised Nepali | `find_products("Coke")` → if one match, `record_sale`; if several, ask which | Proposal → Confirm → recorded |
| *"Aaja ko total sales kati bhayo?"* | Romanised Nepali | `get_sales_summary(today)` | "आजको बिक्री: रु 12,450 (34 वटा कारोबार)" — number from tool |
| *"Mero stock ma kati ota rice baki cha?"* | Romanised Nepali | `find_products("rice")` → `get_stock_level` | If several rice products, list each with its quantity |
| *"Rs. 500 ko transport expense add gara."* | Code-mixed | `record_expense(500, transport)` | Proposal → Confirm → recorded |
| *"Show me this month's income."* | English | `get_profit_summary(this_month)` | Money in, broken into sales and other income |
| *"Add 20 packets of noodles to inventory."* | English | `find_products("noodles")` → `adjust_stock(+20, reason=purchase)`; if the user wants it recorded as a purchase with cost, ask the cost and use `record_purchase` instead | Proposal → Confirm → recorded |

The last one hides a real ambiguity: "add 20 packets" could be a stock correction (no money) or a purchase (money out). The assistant should ask once — *"Did you buy these? If so, at what price?"* — because the answer changes the books.

## 7. Language handling

Real input will mix three forms, often in one sentence:

1. Devanagari Nepali — *आज ५ वटा कोक बेचियो*
2. Romanised Nepali — *aaja 5 ota coke bechiyo*
3. English, and English brand names inside Nepali — *"Wai Wai ko 2 packet"*

Implications:

- **Product matching** uses `products.aliases` plus fuzzy matching across scripts. The owner (or assistant, via `add_product`) can add aliases like "कोक", "coca cola".
- **Numbers** arrive as digits, Devanagari digits (`५`), or words (`पाँच`, `पाँच सय`, `डेढ` = 1.5, `साढे तीन` = 3.5, `दर्जन` = 12). The backend has a small deterministic normaliser for these, covered by unit tests, so the critical values don't depend only on the model.
- **Reply language** follows the user's preference setting; Nepali replies are in Devanagari by default. (Open question: mirror Romanised input? See `05-open-questions.md`.)

## 8. Conversation context

- Context window: the last ~12 messages of the current conversation, plus a compact session note (current pending action, last product discussed). This is enough for follow-ups like *"ani rice?"* ("and rice?") after a stock question.
- A conversation closes after 30 minutes of inactivity; the next message starts a new one.
- Every message, tool call, tool result, transcript, and STT confidence is stored in `assistant_messages` for debugging and evaluation.
- Raw audio is **not** stored by default (privacy, storage cost). Storing a sample with consent may be useful for improving Nepali recognition — open question.

## 9. Safety, cost, and limits

| Concern | Control |
|---|---|
| Cross-business access | No `business_id` in tool args; session-injected; RLS underneath |
| Role misuse | Tools filtered by the user's role before the LLM call (staff don't get `add_product` or `adjust_stock` if you decide so) |
| Prompt injection via stored data | Product names and notes are treated as data in tool results, never as instructions. Write tools still need human confirmation regardless |
| Runaway loops | ≤ 5 tool rounds per user message; per-call timeouts |
| Cost | Per-business daily message cap; short context window; token usage logged per message |
| Keys | LLM and STT/TTS keys exist only in backend environment variables |
| Provider outage | Assistant shows a clear "assistant unavailable — use the buttons below" state with the quick-action grid; nothing else in the app depends on it |

## 10. Provider evaluation — an open task, not a decision

§6 requires testing before choosing. Nothing here pre-selects a winner.

### Candidates

| Capability | To evaluate |
|---|---|
| LLM (tool calling) | OpenAI (the brief's default), plus at least one other major provider with strong tool calling, for comparison on Nepali and Romanised Nepali |
| Speech-to-text | Google Cloud Speech-to-Text (named in §6), Azure AI Speech, and an OpenAI transcription model |
| Text-to-speech | Google Cloud Text-to-Speech (named in §6), Azure AI Speech. **Verify a Nepali voice actually exists** for each: Nepali STT support does not guarantee a Nepali TTS voice |

### Test set

About **150 utterances**, recorded on a mid-range Android phone:

- 50 Devanagari-style Nepali, 50 Romanised / code-mixed, 50 English
- Variants of all six example commands above
- Number-heavy cases: words, decimals, `डेढ`, `साढे`, hundreds and thousands
- Local brand names (Wai Wai, Coke, Real juice, Khukuri, etc.)
- At least 6 speakers — mixed age and gender, and accents from Kathmandu valley, hills, and Terai
- A third recorded with real shop background noise

### Metrics

| Metric | Why it matters | Proposed bar |
|---|---|---|
| **Critical-token accuracy** (numbers + product names correct) | A wrong *quantity* is worse than a wrong filler word; plain WER hides this | ≥ 90 % raw (confirmation catches the rest) |
| Word error rate | General quality, for comparison | Reported, no hard bar |
| Intent + slot accuracy (end to end, text and voice) | Did the right tool get the right arguments? | ≥ 90 % text, ≥ 85 % voice |
| Clarify-instead-of-guess rate on incomplete commands | Directly tests the "ask for missing info" rule | 100 % on the incomplete subset |
| Latency, speech end → transcript shown, over 4G | Perceived speed | p95 ≤ 3 s |
| Latency, send → reply shown | Perceived speed | p95 ≤ 5 s |
| TTS intelligibility & naturalness (5 native listeners, 1–5) | Including correct reading of amounts like "रु 1,250" | Mean ≥ 3.5 |
| Cost per 1,000 interactions | Viability for an early-stage product | Reported, compared |

The bars are proposals for you to adjust. The result of this evaluation is a short written decision added to `docs/` before Phase 7 starts.

## 11. As implemented (Phase 6)

**Provider (D26).** One adapter (`backend/app/ai/llm.py`) for any provider with an OpenAI-compatible `/chat/completions` endpoint and tool calling. That covers the **free tiers** of Google Gemini, Groq and OpenRouter, and a local Ollama. Switching is configuration only: `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` in `backend/.env`. With no key or model set, the assistant says it isn't set up and shows the ordinary buttons; nothing else in the app depends on it. Free tiers have rate limits; a provider "quota used" reply becomes a friendly "busy, try in a minute". **Privacy:** Google's free tier may use requests to improve its products (paid tier: no) — business data the tools return is sent to the provider.

**Tools** (`backend/app/ai/tools.py`). Differences from §3:
- `get_summary` (today, yesterday, this BS month, last BS month, a date) replaces the separate sales / expense / profit summaries — one call returns all three (profit for the owner only). `get_recent_transactions` replaces `get_transactions`.
- Not built: `get_product_history`, `get_stock_level` (folded into `find_products`, which returns stock), `this_week` periods.
- `adjust_stock` does in/out corrections only (return, opening, damage, adjustment). Bought stock goes through `record_purchase`, which needs the cost.
- Staff get the read tools plus `record_sale` and `record_expense` (Q18, D24). The filter is applied before the model call **and** re-checked when a tool runs and when an action is confirmed.

**Several records per message (migration 0007).** One message can prepare several records ("400 for snacks and 5000 for the table"; four items sold) — each is its own card, with a "Confirm all" button when two or more are waiting. The first record a new message prepares cancels the unconfirmed ones from earlier messages, so a correction ("no, 6") can't leave both versions open; the model is told what's waiting and re-prepares anything still wanted. At most 10 per message.

**Unlisted items and line totals.** A sale or purchase line is a listed product (`product_id`) or an item not in the product list (name + unit + price), recorded without stock — the same free-text lines the manual form allows. A price can be given per unit or for the line ("5 kg for 1000" → 200/kg). When a line total doesn't divide exactly (1500 for 7 → 214.29), the sale rounds the unit price up and takes the extra paisa off as a discount so the total is exactly what was said; a purchase asks for the per-unit cost instead.

**Proposals.** A write tool validates its arguments with the same schemas as the manual forms, looks up real prices and stock, and stores a `pending_actions` row with the validated payload and a structured preview (lines, prices, usual price when a different price was said, stock warnings, totals computed exactly). The app renders the preview; Confirm sends only the action id. Confirm runs the stored payload through the ordinary services inside one transaction with the proposal row locked; the action id doubles as the idempotency key, so simultaneous taps record once. Proposals expire after 10 minutes; a new proposal in the same conversation cancels the earlier one.

**Figures.** Read results are returned to the app as **cards** (products, totals, transactions) and the app shows figures from those, not from the model's sentence. The guard (`backend/app/ai/numbers.py`) extracts every number in the reply (Western or Devanagari digits) and checks it against the numbers in this turn's tool results, the user's message and today's date; on a mismatch the sentence is replaced with a short generic one and the event is flagged (`assistant_messages.guarded`). Known limit: numbers written as *words* in the reply ("पाँच सय") aren't checked — the cards still show the real values.

**Numbers in.** Tool arguments accept `५`, `1,250`, `पाँच`, `पाँच सय`, `साढे तीन`, `डेढ`, `२ दर्जन`, `dui saya` and similar, parsed exactly to Decimal; anything ambiguous is refused so the model asks.

**Context.** The last 12 user/assistant messages of the conversation (tool results are not replayed — follow-ups call tools again), plus a note of any proposal waiting for confirmation. A conversation closes after 30 idle minutes. Replies follow the user's language setting; Nepali in Devanagari (Q16, D23).

**Limits.** At most 5 tool rounds per message. A per-business daily cap (default 200, `ASSISTANT_DAILY_LIMIT`; Q19, D25) counts every member's messages since Nepal midnight. The backend holds no database connection while waiting for the model.

**Not yet done (exit criteria still open).** The §10 evaluation needs a real provider key: intent/slot accuracy on the text test set, and the "incomplete command → question" rate. The automated tests use a scripted model, which proves the plumbing and the safety rules (no write without a confirm tap, cross-business isolation) but not the model's Nepali understanding.

## 12. As implemented (Phase 7 — voice)

**Providers (D27, D28).** No new account or cost. Speech to text goes to the same OpenAI-compatible provider and key as the text assistant: the recording is sent to the model as an `input_audio` part with a "write down exactly what was said" instruction (`backend/app/ai/stt.py`); `STT_MODEL` can name a different model. Spoken replies use the phone's own text-to-speech (Web Speech API). This replaces §10's paid candidates (Google Cloud / Azure speech); §2's "transcribe on the server" principle holds, so the provider stays swappable and measurable.

**Recording.** Tap the mic beside the text box (the first time, a short explanation comes before the browser's permission prompt). The browser records 16 kHz, 16-bit mono WAV — the one format every provider accepts — and stops by itself 1.5 s after the speaker pauses, after 8 s with no speech, or at 30 s (`VOICE_MAX_SECONDS`). A level meter and timer show it's listening; ✕ discards it, "Done" sends it early.

**Transcript.** `POST /assistant/transcribe` (body `audio/wav`) checks the file (WAV, PCM 16-bit mono, 8–48 kHz, 0.3–30 s; anything else 415/413/422), checks membership and the daily cap, and returns `{text, seconds}`. Nothing is stored or logged (Q17, D29). The app then sends the transcript as an ordinary message with `input_mode: "voice"`, shown as the user's bubble with a mic mark and an **Edit** button that puts it back in the text box. Silence comes back empty and shows "nothing was heard". Everything after that is the text assistant: a spoken "5 Coke sold" still only *prepares* a sale that needs a Confirm tap, so a misheard number can't be saved silently.

**Spoken replies.** After a spoken message the reply is read aloud; every reply has a ▶ button. Both appear only when the phone has a voice for the user's language — a Hindi voice reading Nepali would mislead, so it isn't used instead. Amounts are read as words the voice handles ("रु 2,295.00" → "2295 रुपैयाँ").

**Microphone refused or unavailable.** The mic shows as off, a message says how to allow it in the browser settings, and typing and every button keep working. Browsers without recording support (or plain-HTTP pages) don't show the mic.

**Known limits.**
- No confidence score: Gemini's chat endpoint doesn't return one, so the "transcript + confidence" of §2 is transcript only.
- Transcription doesn't count towards the daily message cap (the message it produces does). A member could call it repeatedly; the provider's own free-tier limit is the backstop.
- Measured so far only on an English test clip (exact, ~3 s with `gemini-flash-lite-latest`) and silence (empty). **Nepali accuracy and the §10 bars are not yet measured** — they need real recordings (D30).

