"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  ArrowDownLeft,
  ArrowUpRight,
  Ban,
  ChevronLeft,
  MessageCircle,
  MessageSquareText,
  Pencil,
  Phone,
  ShoppingCart,
} from "lucide-react";
import { BalanceText, CustomerAvatar, balanceIsNegative, balanceIsZero } from "@/components/credit/CreditBits";
import { CreditChoiceSheet } from "@/components/credit/CreditChoiceSheet";
import { CustomerForm } from "@/components/credit/CustomerForm";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { LabelText } from "@/components/ui/LabelText";
import { Sheet } from "@/components/ui/Sheet";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels, paymentLabels, type Label } from "@/i18n/labels";
import { localName, useLanguage } from "@/i18n/language";
import { ApiError } from "@/lib/api";
import { addDays } from "@/lib/bs-calendar";
import { bsLabelOf, formatAD, formatBS, formatNepalTime, nepalToday } from "@/lib/datetime";
import { createIdempotencyKeeper } from "@/lib/idempotency";
import { formatNPR } from "@/lib/money";
import { paisaToDecimalString, parseMoneyInput, toPaisa } from "@/lib/quantity";
import type { CreditEntry, CreditEntryInput, CreditKind, CustomerDetail, PaidBy } from "@/types/api";

export function CustomerView({ id, openForm }: { id: string; openForm?: CreditKind }) {
  const { t } = useLanguage();
  const api = useApi();
  const { base, isOwner } = useBusiness();
  const [customer, setCustomer] = useState<CustomerDetail | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [entryKind, setEntryKind] = useState<CreditKind | null>(openForm ?? null);
  const [editing, setEditing] = useState(false);
  // "Credit given": first choose goods from stock or just an amount.
  const [choosing, setChoosing] = useState(false);
  const [voiding, setVoiding] = useState<CreditEntry | null>(null);
  const [flash, setFlash] = useState<string | null>(null);

  const load = useCallback(
    () =>
      api<CustomerDetail>(`${base}/customers/${id}`).then(setCustomer, (caught: unknown) => {
        if (caught instanceof ApiError && (caught.status === 404 || caught.status === 422)) setNotFound(true);
        else setError(caught instanceof Error ? caught.message : String(caught));
      }),
    [api, base, id],
  );
  useEffect(() => {
    load();
  }, [load]);

  const back = (
    <Link href="/baaki" className="inline-flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
      <ChevronLeft aria-hidden className="size-5" />
      {t(labels.navBaaki)}
    </Link>
  );

  if (notFound) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">{t({ ne: "ग्राहक भेटिएन।", en: "Customer not found." })}</Alert>
      </div>
    );
  }
  if (!customer) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        {error ? <Alert tone="error">{error}</Alert> : <p className="text-body text-ink-muted">…</p>}
      </div>
    );
  }

  const owes = !balanceIsZero(customer.balance) && !balanceIsNegative(customer.balance);

  return (
    <div className="flex flex-col gap-5">
      {back}

      <section className="flex flex-col gap-4 rounded-card bg-surface p-5 shadow-sm">
        <div className="flex items-center gap-4">
          <CustomerAvatar name={customer.name} size="lg" />
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-title">{customer.name}</h1>
            {customer.phone && <p className="tabular text-body text-ink-muted">{customer.phone}</p>}
            {customer.address && <p className="truncate text-caption text-ink-muted">{customer.address}</p>}
          </div>
          <button
            type="button"
            onClick={() => setEditing(true)}
            className="flex size-12 shrink-0 items-center justify-center rounded-full text-ink-muted hover:bg-sage-50"
          >
            <Pencil aria-hidden className="size-5" />
            <span className="sr-only">{t(labels.editDetails)}</span>
          </button>
        </div>

        <div className={`overflow-hidden rounded-control ${owes ? "bg-rose-100" : "bg-mint-100"}`} aria-live="polite">
          <div className="p-4 pb-3">
            <LabelText label={owes ? labels.owes : balanceIsZero(customer.balance) ? labels.settled : labels.advance} size="caption" />
            <p className={`tabular text-display font-medium whitespace-nowrap ${owes ? "text-terracotta-700" : "text-sage-700"}`}>
              {formatNPR(customer.balance.replace(/^-/, ""))}
            </p>
          </div>
          <dl className="grid grid-cols-2 divide-x divide-ink/10 border-t border-ink/10 text-caption">
            <div className="px-4 py-2">
              <dt className="text-ink-muted">{t(labels.creditGiven)}</dt>
              <dd className="tabular font-medium">{formatNPR(customer.total_given)}</dd>
            </div>
            <div className="px-4 py-2">
              <dt className="text-ink-muted">{t(labels.paymentReceived)}</dt>
              <dd className="tabular font-medium">{formatNPR(customer.total_received)}</dd>
            </div>
          </dl>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Button variant="secondary" onClick={() => setChoosing(true)}>
            <ArrowUpRight aria-hidden className="size-5 text-terracotta-700" />
            {t(labels.creditGiven)}
          </Button>
          <Button onClick={() => setEntryKind("received")} disabled={!owes}>
            <ArrowDownLeft aria-hidden className="size-5" />
            {t(labels.paymentReceived)}
          </Button>
        </div>

        {owes && customer.phone && <Reminders name={customer.name} phone={customer.phone} balance={customer.balance} />}
      </section>

      {flash && <Alert tone="success">{flash}</Alert>}

      <section aria-labelledby="history" className="overflow-hidden rounded-card bg-surface shadow-sm">
        <h2 id="history" className="px-4 pt-4">
          <LabelText label={labels.creditHistory} size="heading" />
        </h2>
        {customer.entries.length === 0 ? (
          <p className="p-4 text-body text-ink-muted">
            {t({ ne: "अहिलेसम्म केही लेखिएको छैन।", en: "Nothing recorded yet." })}
          </p>
        ) : (
          <ul className="mt-2 divide-y divide-sage-300/40">
            {customer.entries.map((entry) => (
              <li key={entry.id}>
                <EntryRow entry={entry} canVoid={isOwner && entry.status === "posted" && !entry.transaction_id} onVoid={() => setVoiding(entry)} />
              </li>
            ))}
          </ul>
        )}
      </section>

      <Sheet
        open={entryKind !== null}
        onClose={() => setEntryKind(null)}
        title={entryKind === "received" ? labels.paymentReceived : labels.creditGiven}
      >
        {entryKind && (
          <EntryForm
            customer={customer}
            kind={entryKind}
            onSaved={(saved, message) => {
              setCustomer(saved);
              setEntryKind(null);
              setFlash(message);
            }}
          />
        )}
      </Sheet>

      <CreditChoiceSheet
        customer={choosing ? customer : null}
        onClose={() => setChoosing(false)}
        onAmountOnly={() => {
          setChoosing(false);
          setEntryKind("given");
        }}
      />

      <Sheet open={editing} onClose={() => setEditing(false)} title={labels.editDetails}>
        {editing && (
          <CustomerForm
            customer={customer}
            onSaved={(saved) => {
              setCustomer(saved);
              setEditing(false);
            }}
            onCancel={() => setEditing(false)}
          />
        )}
      </Sheet>

      <Sheet open={voiding !== null} onClose={() => setVoiding(null)} title={labels.voidTransaction}>
        {voiding && (
          <VoidEntryForm
            entry={voiding}
            onCancel={() => setVoiding(null)}
            onVoided={(saved) => {
              setCustomer(saved);
              setVoiding(null);
            }}
          />
        )}
      </Sheet>
    </div>
  );
}

/** WhatsApp, SMS and call — the message is written in the app's language. */
function Reminders({ name, phone, balance }: { name: string; phone: string; balance: string }) {
  const { t } = useLanguage();
  const { business } = useBusiness();
  const shop = t(localName(business));
  const message = t({
    ne: `नमस्ते ${name} जी, ${shop} मा तपाईंको ${formatNPR(balance)} बाँकी छ। सुविधा अनुसार तिरिदिनुहोला। धन्यवाद! 🙏`,
    en: `Hello ${name}, you have ${formatNPR(balance)} due at ${shop}. Please pay when convenient. Thank you! 🙏`,
  });
  const links: { href: string; icon: typeof Phone; label: Label; className: string }[] = [
    {
      href: `https://wa.me/977${phone}?text=${encodeURIComponent(message)}`,
      icon: MessageCircle,
      label: { ne: "WhatsApp", en: "WhatsApp" },
      className: "bg-mint-100 text-sage-700",
    },
    { href: `sms:${phone}?body=${encodeURIComponent(message)}`, icon: MessageSquareText, label: { ne: "SMS", en: "SMS" }, className: "bg-yellow-100 text-ink" },
    { href: `tel:${phone}`, icon: Phone, label: { ne: "फोन", en: "Call" }, className: "bg-peach-100 text-terracotta-700" },
  ];
  return (
    <div className="flex flex-col gap-2">
      <LabelText label={labels.sendReminder} size="caption" className="text-ink-muted" />
      <div className="grid grid-cols-3 gap-2">
        {links.map(({ href, icon: Icon, label, className }) => (
          <a
            key={href}
            href={href}
            target={href.startsWith("https") ? "_blank" : undefined}
            rel="noopener noreferrer"
            className={`flex min-h-14 flex-col items-center justify-center gap-0.5 rounded-control text-caption font-medium ${className}`}
          >
            <Icon aria-hidden className="size-5" />
            {t(label)}
          </a>
        ))}
      </div>
    </div>
  );
}

function EntryRow({ entry, canVoid, onVoid }: { entry: CreditEntry; canVoid: boolean; onVoid: () => void }) {
  const { t } = useLanguage();
  const given = entry.kind === "given";
  const voided = entry.status === "voided";
  const Icon = entry.transaction_id ? ShoppingCart : given ? ArrowUpRight : ArrowDownLeft;
  const title = entry.transaction_description ?? entry.note ?? t(given ? labels.creditGiven : labels.paymentReceived);
  const body = (
    <>
      <span
        className={`flex size-10 shrink-0 items-center justify-center rounded-full ${given ? "bg-rose-100 text-terracotta-700" : "bg-mint-100 text-sage-700"}`}
      >
        <Icon aria-hidden className="size-5" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className={`truncate text-body ${voided ? "text-ink-muted line-through" : ""}`}>{title}</span>
        <span className="text-caption text-ink-muted">
          {t(formatBS(entry.occurred_bs))}, {formatNepalTime(entry.occurred_at)}
          {entry.payment_method && ` · ${t(paymentLabels[entry.payment_method])}`}
          {voided && <span className="ml-1 rounded bg-rose-100 px-1.5 font-medium text-error-600">{t(labels.voided)}</span>}
        </span>
      </span>
      <span className="flex shrink-0 flex-col items-end">
        <span className={`tabular text-body font-medium ${voided ? "text-ink-muted line-through" : given ? "text-terracotta-700" : "text-sage-700"}`}>
          {given ? "+" : "−"}
          {formatNPR(entry.amount)}
        </span>
        {entry.running_balance !== null && (
          <span className="tabular text-caption text-ink-muted">
            {t({ ne: "बाँकी", en: "Bal." })} {formatNPR(entry.running_balance.replace(/^-/, ""))}
          </span>
        )}
      </span>
    </>
  );
  return (
    <div className="flex items-center">
      {entry.transaction_id ? (
        <Link href={`/bookkeeping/${entry.transaction_id}`} className="flex min-h-16 flex-1 items-center gap-3 px-4 py-3 hover:bg-sage-50">
          {body}
        </Link>
      ) : (
        <div className="flex min-h-16 flex-1 items-center gap-3 px-4 py-3">{body}</div>
      )}
      {canVoid && (
        <button
          type="button"
          onClick={onVoid}
          className="mr-2 flex size-11 shrink-0 items-center justify-center rounded-full text-ink-muted hover:bg-rose-100 hover:text-error-600"
        >
          <Ban aria-hidden className="size-5" />
          <span className="sr-only">{t(labels.voidTransaction)}</span>
        </button>
      )}
    </div>
  );
}

type When = "today" | "yesterday" | "other";

function EntryForm({
  customer,
  kind,
  onSaved,
}: {
  customer: CustomerDetail;
  kind: CreditKind;
  onSaved: (saved: CustomerDetail, message: string) => void;
}) {
  const { t } = useLanguage();
  const api = useApi();
  const { base } = useBusiness();
  const today = nepalToday();
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState<PaidBy>("cash");
  const [note, setNote] = useState("");
  const [when, setWhen] = useState<When>("today");
  const [otherDate, setOtherDate] = useState(addDays(today, -2));
  const [showErrors, setShowErrors] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const idempotencyKey = useRef(createIdempotencyKeeper());

  const parsed = parseMoneyInput(amount);
  const paisa = parsed === null ? null : toPaisa(parsed);
  const balance = toPaisa(customer.balance);
  const tooMuch = kind === "received" && paisa !== null && paisa > balance;
  const valid = paisa !== null && paisa > 0n && !tooMuch;
  const after = paisa !== null && valid ? (kind === "given" ? balance + paisa : balance - paisa) : null;
  const occurredOn = when === "today" ? today : when === "yesterday" ? addDays(today, -1) : otherDate;
  const dateValid = /^\d{4}-\d{2}-\d{2}$/.test(occurredOn) && occurredOn <= today;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setShowErrors(true);
    if (!valid || !dateValid) return;
    const body: CreditEntryInput = { kind, amount: parsed!, note: note.trim() || null };
    if (kind === "received") body.payment_method = method;
    if (occurredOn !== today) body.occurred_at = `${occurredOn}T12:00:00+05:45`;
    setSaving(true);
    setError(null);
    try {
      const saved = await api<CustomerDetail>(`${base}/customers/${customer.id}/entries`, {
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey.current(body) },
      });
      onSaved(
        saved,
        t(
          kind === "given"
            ? { ne: `${formatNPR(parsed!)} उधारो लेखियो।`, en: `${formatNPR(parsed!)} credit recorded.` }
            : { ne: `${formatNPR(parsed!)} भुक्तानी लेखियो।`, en: `${formatNPR(parsed!)} payment recorded.` },
        ),
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
      setSaving(false);
    }
  }

  const amountError =
    showErrors || amount
      ? paisa === null || paisa <= 0n
        ? t({ ne: "मान्य रकम लेख्नुहोस् (जस्तै 500)", en: "Enter an amount like 500" })
        : tooMuch
          ? t({
              ne: `${formatNPR(customer.balance)} भन्दा बढी लिन मिल्दैन`,
              en: `Can't be more than the ${formatNPR(customer.balance)} owed`,
            })
          : undefined
      : undefined;

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-body text-ink-muted">{customer.name}</p>
      <TextField
        label={kind === "given" ? { ne: "कति रकम उधारो?", en: "How much on credit?" } : { ne: "कति पैसा पाउनुभयो?", en: "How much was paid?" }}
        value={amount}
        onChange={(e) => setAmount(e.target.value)}
        inputMode="decimal"
        placeholder="रु"
        autoComplete="off"
        autoFocus
        error={amountError}
      />
      {kind === "given" && (
        <TextField
          label={{ ne: "के सामान लगे?", en: "What was taken?" }}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={300}
          optional
          autoComplete="off"
          placeholder={t({ ne: "जस्तै: चामल ५ केजी, तेल १ लिटर", en: "e.g. rice 5 kg, oil 1 litre" })}
        />
      )}
      {kind === "received" && (
        <>
          {!balanceIsZero(customer.balance) && (
            <button
              type="button"
              onClick={() => setAmount(customer.balance.replace(/\.00$/, ""))}
              className="self-start rounded-full bg-mint-100 px-4 py-2 text-body text-sage-700"
            >
              {t({ ne: `पूरै चुक्ता (${formatNPR(customer.balance)})`, en: `Full amount (${formatNPR(customer.balance)})` })}
            </button>
          )}
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1.5 text-body font-medium">{t(labels.paymentMethod)}</legend>
            <div className="flex flex-wrap gap-2">
              {(["cash", "qr_wallet", "bank", "other"] as PaidBy[]).map((m) => (
                <Chip key={m} active={method === m} onClick={() => setMethod(m)} label={paymentLabels[m]} />
              ))}
            </div>
          </fieldset>
        </>
      )}
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-body font-medium">{t(labels.when)}</legend>
        <div className="flex flex-wrap gap-2">
          <Chip active={when === "today"} onClick={() => setWhen("today")} label={labels.today} />
          <Chip active={when === "yesterday"} onClick={() => setWhen("yesterday")} label={labels.yesterday} />
          <Chip active={when === "other"} onClick={() => setWhen("other")} label={labels.otherDate} />
        </div>
        {when === "other" && (
          <TextField
            label={labels.date}
            type="date"
            value={otherDate}
            max={today}
            onChange={(e) => setOtherDate(e.target.value)}
            error={showErrors && !dateValid ? t({ ne: "आजसम्मको मिति छान्नुहोस्", en: "Choose a date up to today" }) : undefined}
          />
        )}
        {dateValid && (
          <p className="text-caption text-ink-muted">
            {t(bsLabelOf(occurredOn))} · {formatAD(occurredOn)}
          </p>
        )}
      </fieldset>
      {kind === "received" && (
        <TextField label={labels.note} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} optional autoComplete="off" />
      )}
      {after !== null && (
        <p className="flex items-baseline justify-between rounded-control bg-surface p-4 text-body">
          {t({ ne: "अब बाँकी", en: "New balance" })}
          <span className="tabular text-heading font-medium">{formatNPR(paisaToDecimalString(after < 0n ? -after : after))}</span>
        </p>
      )}
      {error && <Alert tone="error">{error}</Alert>}
      <Button type="submit" loading={saving} fullWidth>
        {t(labels.save)}
      </Button>
    </form>
  );
}

function VoidEntryForm({
  entry,
  onCancel,
  onVoided,
}: {
  entry: CreditEntry;
  onCancel: () => void;
  onVoided: (saved: CustomerDetail) => void;
}) {
  const { t } = useLanguage();
  const api = useApi();
  const { base } = useBusiness();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!reason.trim()) {
      setError(t({ ne: "कारण लेख्नुहोस्", en: "Please give a reason" }));
      return;
    }
    setSaving(true);
    setError(null);
    try {
      onVoided(await api<CustomerDetail>(`${base}/credit-entries/${entry.id}/void`, { method: "POST", body: { reason: reason.trim() } }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-body">
        {t(entry.kind === "given" ? labels.creditGiven : labels.paymentReceived)} · <span className="tabular">{formatNPR(entry.amount)}</span>
      </p>
      <p className="text-caption text-ink-muted">
        {t({
          ne: "रद्द गरेपछि यो बाँकीमा गनिँदैन, तर रेकर्ड रहन्छ।",
          en: "Once voided it no longer counts towards the balance, but the record stays.",
        })}
      </p>
      <TextField label={labels.voidReason} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} autoFocus autoComplete="off" />
      {error && <Alert tone="error">{error}</Alert>}
      <div className="grid grid-cols-2 gap-3">
        <Button variant="secondary" onClick={onCancel} disabled={saving}>
          {t(labels.cancel)}
        </Button>
        <Button type="submit" variant="danger" loading={saving}>
          {t(labels.voidTransaction)}
        </Button>
      </div>
    </form>
  );
}
