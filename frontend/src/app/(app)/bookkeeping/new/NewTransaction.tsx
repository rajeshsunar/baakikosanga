"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronLeft, ChevronRight, HandCoins, PenLine, Plus, ReceiptText, Search, Trash2, TriangleAlert } from "lucide-react";
import { BillCustomerFields, cleanPhone, panValid, phoneValid } from "@/components/bills/BillCustomerFields";
import { billErrorMessage } from "@/components/bills/billErrors";
import { BalanceText, CustomerAvatar } from "@/components/credit/CreditBits";
import { CustomerPicker } from "@/components/credit/CustomerPicker";
import { Alert } from "@/components/ui/Alert";
import { LabelText } from "@/components/ui/LabelText";
import { Button } from "@/components/ui/Button";
import { PAID_IN_FULL, PaidNowField, paidNowAmount, paidNowErrorText, type PaidNowValue } from "@/components/bookkeeping/PaidNow";
import { Chip } from "@/components/ui/Chip";
import { SelectField } from "@/components/ui/SelectField";
import { Sheet } from "@/components/ui/Sheet";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { localName, useLanguage } from "@/i18n/language";
import { useBusiness } from "@/hooks/useBusiness";
import {
  expenseCategoryLabels,
  incomeCategoryLabels,
  labels,
  paymentLabels,
  unitLabels,
  type Label,
} from "@/i18n/labels";
import { addDays } from "@/lib/bs-calendar";
import { bsLabelOf, formatAD, nepalToday } from "@/lib/datetime";
import { createIdempotencyKeeper } from "@/lib/idempotency";
import { formatNPR, formatQuantity } from "@/lib/money";
import {
  fromApiQuantity,
  lineTotalPaisa,
  paisaToDecimalString,
  parseMoneyInput,
  parseQuantityInput,
  toDecimalString,
  toPaisa,
} from "@/lib/quantity";
import type {
  Customer,
  CustomerDetail,
  ExpenseCategory,
  IncomeCategory,
  ItemInput,
  PaymentMethod,
  Product,
  TransactionDetail,
  TransactionInput,
  TransactionType,
  Unit,
} from "@/types/api";

interface Line {
  key: number;
  product: Product | null;
  /** Free-text lines only. */
  name: string;
  quantity: string;
  price: string;
}

type When = "today" | "yesterday" | "other";

const titles: Record<TransactionType, Label> = {
  sale: labels.recordSale,
  purchase: labels.recordPurchase,
  expense: labels.addExpense,
  income: labels.addIncome,
};

const QTY_ERROR: Label = { ne: "मान्य परिमाण लेख्नुहोस् (जस्तै 2.5)", en: "Enter a quantity like 2.5" };
const PRICE_ERROR: Label = { ne: "मान्य मूल्य लेख्नुहोस् (जस्तै 60 वा 60.50)", en: "Enter a price like 60 or 60.50" };
const AMOUNT_ERROR: Label = { ne: "मान्य रकम लेख्नुहोस् (जस्तै 500 वा 500.50)", en: "Enter an amount like 500 or 500.50" };
const DISCOUNT_ERROR: Label = { ne: "छुट जम्मा रकमभन्दा बढी हुन सक्दैन", en: "The discount can't be more than the total" };

export function NewTransaction({
  type,
  withBill = false,
  creditFor,
}: {
  type: TransactionType;
  withBill?: boolean;
  /** Customer id: start as a credit sale for them. */
  creditFor?: string;
}) {
  const { t } = useLanguage();
  const { isOwner } = useBusiness();
  const allowed = type === "sale" || type === "expense" || isOwner;
  return (
    <div className="flex flex-col gap-4">
      <Link href="/bookkeeping" className="inline-flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
        <ChevronLeft aria-hidden className="size-5" />
        {t(labels.navHisab)}
      </Link>
      <h1>
        <LabelText label={titles[type]} size="heading" />
      </h1>
      {allowed ? (
        <TransactionForm type={type} withBill={withBill} creditFor={creditFor} />
      ) : (
        <Alert tone="error">{t({ ne: "यो मालिकले मात्र लेख्न मिल्छ।", en: "Only the owner can record this." })}</Alert>
      )}
    </div>
  );
}

function TransactionForm({ type, withBill, creditFor }: { type: TransactionType; withBill: boolean; creditFor?: string }) {
  const { t } = useLanguage();
  const api = useApi();
  const router = useRouter();
  const { base, business } = useBusiness();
  const hasPan = Boolean(business.pan_number);
  const withItems = type === "sale" || type === "purchase";
  const today = nepalToday();

  const [lines, setLines] = useState<Line[]>([]);
  const [amount, setAmount] = useState("");
  const [category, setCategory] = useState<ExpenseCategory | IncomeCategory>("other");
  const [payment, setPayment] = useState<PaymentMethod>(creditFor ? "credit" : "cash");
  const [party, setParty] = useState("");
  // Credit sales (udhaaro): the customer who will owe the total.
  const [creditCustomer, setCreditCustomer] = useState<Customer | null>(null);
  const [customerPickerOpen, setCustomerPickerOpen] = useState(false);
  const onCredit = payment === "credit";
  // Purchases: paid in full, in part, or later.
  const [paidNow, setPaidNow] = useState<PaidNowValue>(PAID_IN_FULL);

  useEffect(() => {
    if (!creditFor) return;
    api<CustomerDetail>(`${base}/customers/${creditFor}`).then(setCreditCustomer, () => setCreditCustomer(null));
  }, [api, base, creditFor]);
  const [note, setNote] = useState("");
  const [discount, setDiscount] = useState("");
  const [makeBill, setMakeBill] = useState(withBill && type === "sale" && hasPan);
  const [customerPan, setCustomerPan] = useState("");
  const [customerAddress, setCustomerAddress] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [when, setWhen] = useState<When>("today");
  const [otherDate, setOtherDate] = useState(addDays(today, -2));
  const [pickerOpen, setPickerOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [showErrors, setShowErrors] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const nextKey = useRef(1);
  const idempotencyKey = useRef(createIdempotencyKeeper());

  // ── derived ──
  const parsedLines = lines.map((line) => {
    const quantity = parseQuantityInput(line.quantity);
    const price = parseMoneyInput(line.price);
    const valid = quantity !== null && quantity > 0n && price !== null && (line.product !== null || line.name.trim() !== "");
    const total = valid ? lineTotalPaisa(quantity, toPaisa(price)) : null;
    const onHand = line.product?.track_stock ? fromApiQuantity(line.product.quantity_on_hand) : null;
    return { line, quantity, price, valid, total, onHand };
  });
  const parsedAmount = parseMoneyInput(amount);
  const amountValid = parsedAmount !== null && toPaisa(parsedAmount) > 0n;
  const subtotal = withItems
    ? parsedLines.reduce((sum, p) => sum + (p.total ?? 0n), 0n)
    : amountValid
      ? toPaisa(parsedAmount)
      : 0n;
  // Sale only (Q15): an optional discount off the whole sale.
  const parsedDiscount = type === "sale" && discount.trim() ? parseMoneyInput(discount) : "0";
  const discountPaisa = parsedDiscount === null ? null : toPaisa(parsedDiscount);
  const discountValid = discountPaisa !== null && discountPaisa <= subtotal;
  const total = discountValid ? subtotal - discountPaisa : subtotal;
  const billValid = !makeBill || (panValid(customerPan) && phoneValid(customerPhone));
  const creditValid = !onCredit || (creditCustomer !== null && total > 0n);
  const paidNowResult = type === "purchase" ? paidNowAmount(paidNow, total) : {};
  const formValid =
    (withItems ? lines.length > 0 && parsedLines.every((p) => p.valid) : amountValid) &&
    discountValid &&
    billValid &&
    creditValid &&
    !paidNowResult.error;
  const occurredOn = when === "today" ? today : when === "yesterday" ? addDays(today, -1) : otherDate;
  const dateValid = /^\d{4}-\d{2}-\d{2}$/.test(occurredOn) && occurredOn <= today;

  function addProductLine(product: Product) {
    const price = type === "purchase" ? product.purchase_price : product.selling_price;
    setLines((current) => [
      ...current,
      { key: nextKey.current++, product, name: "", quantity: "1", price: price ? price.replace(/\.00$/, "") : "" },
    ]);
    setPickerOpen(false);
  }

  function addFreeLine() {
    setLines((current) => [...current, { key: nextKey.current++, product: null, name: "", quantity: "1", price: "" }]);
    setPickerOpen(false);
  }

  function updateLine(key: number, change: Partial<Line>) {
    setLines((current) => current.map((line) => (line.key === key ? { ...line, ...change } : line)));
  }

  function buildBody(): TransactionInput {
    const body: TransactionInput = {
      type,
      payment_method: payment,
      party_name: (onCredit ? creditCustomer?.name : party.trim()) || null,
      note: note.trim() || null,
    };
    if (onCredit && creditCustomer) body.customer_id = creditCustomer.id;
    if (type === "purchase" && paidNowResult.amount !== undefined) {
      body.amount_paid = paidNowResult.amount;
      if (paidNow.mode === "later") body.payment_method = "other";
    }
    // Today = "now" on the server. Other days: noon Nepal time, safely inside that day.
    if (occurredOn !== today) body.occurred_at = `${occurredOn}T12:00:00+05:45`;
    if (withItems) {
      body.items = parsedLines.map(({ line, quantity, price }): ItemInput => {
        const item: ItemInput = { quantity: toDecimalString(quantity!), unit_price: price! };
        if (line.product) item.product_id = line.product.id;
        else {
          item.name = line.name.trim();
          item.unit = "pcs";
        }
        return item;
      });
    } else {
      body.amount = parsedAmount!;
      body.category = category;
    }
    if (discountPaisa) body.discount = paisaToDecimalString(discountPaisa);
    if (makeBill) {
      body.bill = {
        customer_pan: customerPan.trim() || null,
        customer_address: customerAddress.trim() || null,
        customer_phone: cleanPhone(customerPhone) || null,
      };
    }
    return body;
  }

  function review(event: FormEvent) {
    event.preventDefault();
    setShowErrors(true);
    setError(null);
    if (!formValid || !dateValid) return;
    setConfirming(true);
  }

  async function save() {
    const body = buildBody();
    setSaving(true);
    setError(null);
    try {
      const saved = await api<TransactionDetail>(`${base}/transactions`, {
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey.current(body) },
      });
      router.push(saved.bill_id ? `/bills/${saved.bill_id}?saved=1` : `/bookkeeping/${saved.id}?saved=1`);
    } catch (caught) {
      setConfirming(false);
      setError(billErrorMessage(caught, t));
      setSaving(false);
    }
  }

  const categoryOptions = type === "expense" ? expenseCategoryLabels : incomeCategoryLabels;
  const partyLabel =
    type === "sale" ? labels.customer : type === "purchase" ? labels.supplier : type === "expense" ? labels.paidTo : labels.receivedFrom;
  const dateLabel = bsLabelOf(occurredOn);

  return (
    <>
    <form onSubmit={review} noValidate className="flex flex-col gap-5">
      {withItems ? (
        <section className="flex flex-col gap-3" aria-labelledby="items-heading">
          <h2 id="items-heading">
            <LabelText label={labels.items} size="caption" />
          </h2>
          {parsedLines.map(({ line, quantity, price, total: lineTotal, onHand }) => {
            const qtyError = showErrors || line.quantity ? (quantity === null || quantity === 0n ? t(QTY_ERROR) : undefined) : undefined;
            const priceError = showErrors || line.price ? (price === null ? t(PRICE_ERROR) : undefined) : undefined;
            const unit: Unit = line.product?.unit ?? "pcs";
            const short = type === "sale" && onHand !== null && quantity !== null && quantity > onHand;
            return (
              <div key={line.key} className="flex flex-col gap-3 rounded-card bg-surface p-4">
                <div className="flex items-start justify-between gap-3">
                  {line.product ? (
                    <p className="flex flex-col">
                      <span className="text-body font-medium">{t(localName(line.product))}</span>
                      {line.product.track_stock && (
                        <span className="text-caption text-ink-muted">
                          {t(labels.inStock)}: <span className="tabular">{formatQuantity(line.product.quantity_on_hand)}</span>{" "}
                          {t(unitLabels[unit])}
                        </span>
                      )}
                    </p>
                  ) : (
                    <TextField
                      label={labels.itemName}
                      value={line.name}
                      onChange={(e) => updateLine(line.key, { name: e.target.value })}
                      maxLength={120}
                      error={showErrors && !line.name.trim() ? t({ ne: "नाम लेख्नुहोस्", en: "Enter a name" }) : undefined}
                      className="flex-1"
                      autoFocus
                    />
                  )}
                  <button
                    type="button"
                    onClick={() => setLines((current) => current.filter((l) => l.key !== line.key))}
                    className="flex size-12 shrink-0 items-center justify-center rounded-full text-ink-muted hover:bg-sage-50"
                  >
                    <Trash2 aria-hidden className="size-5" />
                    <span className="sr-only">{t({ ne: "हटाउनुहोस्", en: "Remove" })}</span>
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <TextField
                    label={{ ne: `${labels.quantity.ne} (${unitLabels[unit].ne})`, en: `${labels.quantity.en} (${unitLabels[unit].en})` }}
                    value={line.quantity}
                    onChange={(e) => updateLine(line.key, { quantity: e.target.value })}
                    inputMode="decimal"
                    autoComplete="off"
                    error={qtyError}
                  />
                  <TextField
                    label={labels.price}
                    value={line.price}
                    onChange={(e) => updateLine(line.key, { price: e.target.value })}
                    inputMode="decimal"
                    placeholder="रु"
                    autoComplete="off"
                    error={priceError}
                  />
                </div>
                {lineTotal !== null && (
                  <p className="tabular text-right text-body text-ink-muted">= {formatNPR(paisaToDecimalString(lineTotal))}</p>
                )}
                {short && (
                  <p className="flex items-start gap-2 text-caption text-error-600">
                    <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
                    <span>
                      {t({
                        ne: `स्टकमा ${formatQuantity(line.product!.quantity_on_hand)} मात्र छ — स्टक माइनसमा जानेछ।`,
                        en: `Only ${formatQuantity(line.product!.quantity_on_hand)} in stock — stock will go below zero.`,
                      })}
                    </span>
                  </p>
                )}
              </div>
            );
          })}
          {showErrors && lines.length === 0 && (
            <p className="text-caption text-error-600">{t({ ne: "कम्तीमा एउटा सामान थप्नुहोस्।", en: "Add at least one item." })}</p>
          )}
          <Button variant="secondary" onClick={() => setPickerOpen(true)}>
            <Plus aria-hidden className="size-5" />
            {t(labels.addItem)}
          </Button>
        </section>
      ) : (
        <>
          <TextField
            label={labels.amount}
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            inputMode="decimal"
            placeholder="रु"
            autoComplete="off"
            autoFocus
            error={(showErrors || amount) && !amountValid ? t(AMOUNT_ERROR) : undefined}
          />
          <SelectField label={labels.category} value={category} onChange={(e) => setCategory(e.target.value as ExpenseCategory | IncomeCategory)}>
            {Object.entries(categoryOptions).map(([value, label]) => (
              <option key={value} value={value}>
                {t(label)}
              </option>
            ))}
          </SelectField>
        </>
      )}

      {type === "purchase" && (
        <>
          <PaidNowField value={paidNow} onChange={setPaidNow} totalPaisa={lines.length > 0 ? total : null} />
          {showErrors && paidNowResult.error && (
            <p className="text-body text-error-600">{t(paidNowErrorText(paidNowResult.error))}</p>
          )}
        </>
      )}
      <fieldset className={`flex flex-col gap-2 ${type === "purchase" && paidNow.mode === "later" ? "hidden" : ""}`}>
        <legend className="mb-1.5 text-body font-medium">{t(labels.paymentMethod)}</legend>
        <div className="flex flex-wrap gap-2">
          {(Object.keys(paymentLabels) as PaymentMethod[])
            .filter((method) => method !== "credit" || type === "sale")
            .map((method) => (
              <Chip key={method} active={payment === method} onClick={() => setPayment(method)} label={paymentLabels[method]} />
            ))}
        </div>
        {onCredit && (
          <div className="mt-1 flex flex-col gap-2 rounded-card bg-rose-100 p-3">
            <p className="flex items-center gap-2 text-caption text-ink">
              <HandCoins aria-hidden className="size-4 shrink-0 text-terracotta-700" />
              {t({
                ne: "यो रकम ग्राहकको बाँकीमा जोडिनेछ।",
                en: "The total will be added to what this customer owes.",
              })}
            </p>
            <button
              type="button"
              onClick={() => setCustomerPickerOpen(true)}
              className={`flex min-h-16 items-center gap-3 rounded-control border-2 bg-surface px-3 text-left ${
                showErrors && !creditCustomer ? "border-error-600" : "border-border-strong"
              }`}
            >
              {creditCustomer ? (
                <>
                  <CustomerAvatar name={creditCustomer.name} />
                  <span className="min-w-0 flex-1 truncate text-body font-medium">{creditCustomer.name}</span>
                  <BalanceText balance={creditCustomer.balance} compact />
                </>
              ) : (
                <span className="flex-1 text-body text-ink-muted">{t(labels.chooseCustomer)}</span>
              )}
              <ChevronRight aria-hidden className="size-5 shrink-0 text-ink-muted" />
            </button>
            {showErrors && !creditCustomer && (
              <p className="text-caption text-error-600">{t({ ne: "उधारोका लागि ग्राहक छान्नुहोस्।", en: "Choose who this credit is for." })}</p>
            )}
          </div>
        )}
      </fieldset>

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
            {t(dateLabel)} · {formatAD(occurredOn)}
          </p>
        )}
      </fieldset>

      {!onCredit && (
        <TextField label={partyLabel} value={party} onChange={(e) => setParty(e.target.value)} maxLength={120} optional autoComplete="off" />
      )}
      <TextField label={labels.note} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} optional autoComplete="off" />

      {type === "sale" && (
        <TextField
          label={labels.discount}
          value={discount}
          onChange={(e) => setDiscount(e.target.value)}
          inputMode="decimal"
          placeholder="रु"
          optional
          autoComplete="off"
          error={
            discount.trim()
              ? parsedDiscount === null
                ? t(AMOUNT_ERROR)
                : !discountValid
                  ? t(DISCOUNT_ERROR)
                  : undefined
              : undefined
          }
        />
      )}

      {type === "sale" && (
        <section className="flex flex-col gap-3 rounded-card bg-surface p-4" aria-labelledby="bill-heading">
          <label className="flex min-h-12 items-center gap-3">
            <input
              type="checkbox"
              checked={makeBill}
              disabled={!hasPan}
              onChange={(e) => setMakeBill(e.target.checked)}
              className="size-6 accent-terracotta-700"
            />
            <ReceiptText aria-hidden className="size-5 text-terracotta-700" />
            <span id="bill-heading" className="text-body font-medium">
              {t(labels.makeBill)}
            </span>
          </label>
          {!hasPan && (
            <p className="text-caption text-ink-muted">
              {t({
                ne: "बिल बनाउन पहिले सेटिङमा व्यवसायको प्यान नं. थप्नुहोस्।",
                en: "To issue bills, first add your business PAN in Settings.",
              })}{" "}
              <Link href="/settings" className="text-terracotta-700 underline">
                {t(labels.settings)}
              </Link>
            </p>
          )}
          {makeBill && (
            <>
              <p className="text-caption text-ink-muted">
                {t({
                  ne: "ग्राहकको नाम माथि लेख्नुहोस्। तलका विवरण ऐच्छिक हुन्।",
                  en: "Write the customer's name above. The details below are optional.",
                })}
              </p>
              <BillCustomerFields
                values={{ name: "", pan: customerPan, address: customerAddress, phone: customerPhone }}
                onChange={(v) => {
                  setCustomerPan(v.pan);
                  setCustomerAddress(v.address);
                  setCustomerPhone(v.phone);
                }}
                showErrors={showErrors}
                withName={false}
              />
            </>
          )}
        </section>
      )}

      <div className="flex flex-col gap-1 rounded-card bg-surface p-4" aria-live="polite">
        {discountPaisa !== null && discountPaisa > 0n && discountValid && (
          <>
            <p className="flex justify-between text-body text-ink-muted">
              {t(labels.subtotal)}
              <span className="tabular">{formatNPR(paisaToDecimalString(subtotal))}</span>
            </p>
            <p className="flex justify-between text-body text-ink-muted">
              {t(labels.discount)}
              <span className="tabular">− {formatNPR(paisaToDecimalString(discountPaisa))}</span>
            </p>
          </>
        )}
        <div className="flex items-baseline justify-between">
          <LabelText label={labels.total} size="caption" />
          <span className="tabular text-display font-medium">{formatNPR(paisaToDecimalString(total))}</span>
        </div>
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      <Button type="submit" fullWidth>
        {t(labels.checkAndSave)}
      </Button>

      <ProductPicker open={pickerOpen} onClose={() => setPickerOpen(false)} onPick={addProductLine} onFreeText={addFreeLine} />

      {/* Shows exactly what will be saved, with Confirm / Change (docs/02 confirmation sheet). */}
      <Sheet open={confirming} onClose={() => setConfirming(false)} title={titles[type]}>
        {confirming && (
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-2 rounded-card bg-surface p-4">
              {withItems ? (
                <ul className="flex flex-col gap-1">
                  {parsedLines.map(({ line, quantity, price, total: lineTotal }) => (
                    <li key={line.key} className="flex justify-between gap-3 text-body">
                      <span>
                        {line.product ? t(localName(line.product)) : line.name.trim()} ×{" "}
                        <span className="tabular">{formatQuantity(toDecimalString(quantity!))}</span> @{" "}
                        <span className="tabular">{formatNPR(price!)}</span>
                      </span>
                      <span className="tabular shrink-0">{formatNPR(paisaToDecimalString(lineTotal!))}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-body">
                  {t(categoryOptions[category as keyof typeof categoryOptions])}
                </p>
              )}
              {discountPaisa !== null && discountPaisa > 0n && (
                <p className="flex justify-between border-t border-sage-300/40 pt-2 text-body">
                  {t(labels.discount)}
                  <span className="tabular">− {formatNPR(paisaToDecimalString(discountPaisa))}</span>
                </p>
              )}
              <p className="flex justify-between border-t border-sage-300/40 pt-2 text-heading font-medium">
                {t(labels.total)}
                <span className="tabular">{formatNPR(paisaToDecimalString(total))}</span>
              </p>
              {makeBill && (
                <p className="flex items-center gap-2 text-body text-terracotta-700">
                  <ReceiptText aria-hidden className="size-5" />
                  {t({ ne: "प्यान बिल पनि बन्नेछ", en: "A PAN bill will be issued too" })}
                  {customerPan.trim() && ` · ${t(labels.customerPan)}: ${customerPan.trim()}`}
                </p>
              )}
              {type === "purchase" && paidNowResult.amount !== undefined && (
                <p className="flex justify-between rounded-control bg-yellow-100 px-3 py-2 text-body">
                  {t({ ne: "तिर्न बाँकी", en: "Still to pay" })}
                  <span className="tabular font-medium">
                    {formatNPR(paisaToDecimalString(total - toPaisa(paidNowResult.amount)))}
                  </span>
                </p>
              )}
              <p className="text-caption text-ink-muted">
                {type === "purchase" && paidNow.mode === "later"
                  ? t({ ne: "पछि तिर्ने", en: "Pay later" })
                  : t(paymentLabels[payment])}{" "}
                · {t(dateLabel)} ({formatAD(occurredOn)})
                {!onCredit && party.trim() && ` · ${party.trim()}`}
              </p>
              {onCredit && creditCustomer && (
                <p className="flex items-center gap-2 text-body text-terracotta-700">
                  <HandCoins aria-hidden className="size-5" />
                  {t({
                    ne: `${creditCustomer.name}को बाँकीमा जोडिनेछ`,
                    en: `Added to what ${creditCustomer.name} owes`,
                  })}
                </p>
              )}
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Button variant="secondary" onClick={() => setConfirming(false)} disabled={saving}>
                {t(labels.change)}
              </Button>
              <Button onClick={save} loading={saving}>
                {t(labels.confirm)}
              </Button>
            </div>
          </div>
        )}
      </Sheet>
    </form>
    {/* Outside the sale form: the picker has its own "add customer" form. */}
    <CustomerPicker
      open={customerPickerOpen}
      onClose={() => setCustomerPickerOpen(false)}
      onPick={(customer) => {
        setCreditCustomer(customer);
        setCustomerPickerOpen(false);
      }}
    />
    </>
  );
}

function ProductPicker({
  open,
  onClose,
  onPick,
  onFreeText,
}: {
  open: boolean;
  onClose: () => void;
  onPick: (product: Product) => void;
  onFreeText: () => void;
}) {
  return (
    <Sheet open={open} onClose={onClose} title={labels.addItem}>
      {open && <ProductSearch onPick={onPick} onFreeText={onFreeText} />}
    </Sheet>
  );
}

function ProductSearch({ onPick, onFreeText }: { onPick: (product: Product) => void; onFreeText: () => void }) {
  const { t } = useLanguage();
  const api = useApi();
  const { base } = useBusiness();
  const [query, setQuery] = useState("");
  const [products, setProducts] = useState<Product[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(0);

  // Search as you type, like the stock screen (aliases match too: "कोक" → Coke).
  useEffect(() => {
    const request = ++latest.current;
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    const timer = setTimeout(
      () =>
        api<Product[]>(`${base}/products?${params}`).then(
          (rows) => request === latest.current && setProducts(rows),
          (caught: unknown) => request === latest.current && setError(caught instanceof Error ? caught.message : String(caught)),
        ),
      query ? 250 : 0,
    );
    return () => clearTimeout(timer);
  }, [api, base, query]);

  return (
    <div className="flex flex-col gap-3">
      <label className="relative block">
        <span className="sr-only">
          {t(labels.searchProducts)}
        </span>
        <Search aria-hidden className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-ink-muted" />
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={t(labels.searchProducts)}
          className="min-h-14 w-full rounded-control border-2 border-border-strong bg-surface pr-4 pl-12 text-body-lg placeholder:text-ink-muted/70"
          autoFocus
        />
      </label>
      {error && <Alert tone="error">{error}</Alert>}
      {products === null && !error && <p className="text-body text-ink-muted">…</p>}
      {products && products.length > 0 && (
        <ul className="max-h-[45dvh] divide-y divide-sage-300/40 overflow-y-auto rounded-card bg-surface">
          {products.map((product) => (
            <li key={product.id}>
              <button
                type="button"
                onClick={() => onPick(product)}
                className="flex min-h-14 w-full items-center justify-between gap-3 px-4 py-2 text-left hover:bg-sage-50"
              >
                <span className="min-w-0 truncate text-body">{t(localName(product))}</span>
                <span className="flex shrink-0 flex-col items-end text-caption text-ink-muted">
                  {product.selling_price && <span className="tabular text-body text-ink">{formatNPR(product.selling_price)}</span>}
                  {product.track_stock && (
                    <span className="tabular">
                      {formatQuantity(product.quantity_on_hand)} {t(unitLabels[product.unit])}
                    </span>
                  )}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {products?.length === 0 && <p className="text-body text-ink-muted">{t({ ne: "केही भेटिएन।", en: "Nothing matches." })}</p>}
      <Button variant="secondary" onClick={onFreeText}>
        <PenLine aria-hidden className="size-5" />
        {t(labels.otherItem)}
      </Button>
    </div>
  );
}
