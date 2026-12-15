"use client";

import { useRef, useState, type FormEvent } from "react";
import { ArrowRight, TriangleAlert } from "lucide-react";
import { PAID_IN_FULL, PaidNowField, paidNowAmount, paidNowErrorText, type PaidNowValue } from "@/components/bookkeeping/PaidNow";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { Sheet } from "@/components/ui/Sheet";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels, paymentLabels, reasonLabels, unitLabels, type Label } from "@/i18n/labels";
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
import type { PaidBy, Product, StockAction, StockChangeInput, TransactionDetail, TransactionInput } from "@/types/api";
import { localName, useLanguage } from "@/i18n/language";

type Reason = NonNullable<StockChangeInput["reason"]>;

const titles: Record<StockAction, Label> = { in: labels.stockIn, out: labels.stockOut, count: labels.stockCount };
const reasons: Record<StockAction, Reason[]> = {
  in: ["purchase", "return", "opening"],
  out: ["damage", "adjustment"],
  count: [],
};
const paidByOptions: PaidBy[] = ["cash", "qr_wallet", "bank", "other"];

interface StockChangeSheetProps {
  product: Product;
  /** null = closed. */
  action: StockAction | null;
  onClose: () => void;
  onSaved: (product: Product, summary: string) => void;
}

export function StockChangeSheet({ product, action, onClose, onSaved }: StockChangeSheetProps) {
  return (
    <Sheet open={action !== null} onClose={onClose} title={action ? titles[action] : labels.stockIn}>
      {/* Keyed so each opening starts with a fresh form. */}
      {action && <StockChangeForm key={action} product={product} action={action} onSaved={onSaved} onCancel={onClose} />}
    </Sheet>
  );
}

function StockChangeForm({
  product,
  action,
  onSaved,
  onCancel,
}: {
  product: Product;
  action: StockAction;
  onSaved: StockChangeSheetProps["onSaved"];
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const api = useApi();
  const { base, isOwner } = useBusiness();
  // A purchase is a money record too, and only owners may record purchases
  // (backend: record_transaction). Staff never get the purchase reason.
  const reasonOptions = reasons[action].filter((value) => value !== "purchase" || isOwner);
  const [quantity, setQuantity] = useState("");
  const [reason, setReason] = useState<Reason | undefined>(reasonOptions[0]);
  const [unitCost, setUnitCost] = useState(action === "in" ? (product.purchase_price ?? "").replace(/\.00$/, "") : "");
  const [payment, setPayment] = useState<PaidBy>("cash");
  const [supplier, setSupplier] = useState("");
  const [paidNow, setPaidNow] = useState<PaidNowValue>(PAID_IN_FULL);
  const [note, setNote] = useState("");
  const idempotencyKey = useRef(createIdempotencyKeeper());
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const unit = unitLabels[product.unit];
  const current = fromApiQuantity(product.quantity_on_hand);
  const parsed = quantity.trim() ? parseQuantityInput(quantity) : null;
  const invalid = quantity.trim() !== "" && (parsed === null || (action !== "count" && parsed === 0n));
  const next =
    parsed === null ? null : action === "count" ? parsed : action === "in" ? current + parsed : current - parsed;
  // Stock in as a purchase: recorded as a real purchase in Hisab, which also adds the stock.
  const isPurchase = action === "in" && reason === "purchase";
  const parsedCost = isPurchase && unitCost.trim() ? parseMoneyInput(unitCost) : null;
  const costInvalid = isPurchase && unitCost.trim() !== "" && parsedCost === null;
  const purchaseTotal =
    isPurchase && parsed !== null && !invalid && parsedCost !== null ? lineTotalPaisa(parsed, toPaisa(parsedCost)) : null;

  async function submitPurchase(quantityThousandths: bigint) {
    if (parsedCost === null || toPaisa(parsedCost) <= 0n) {
      setError(t({ ne: "प्रति एकाइ खरिद मूल्य लेख्नुहोस्", en: "Enter the cost per unit" }));
      return;
    }
    const paid = paidNowAmount(paidNow, lineTotalPaisa(quantityThousandths, toPaisa(parsedCost)));
    if (paid.error) {
      setError(t(paidNowErrorText(paid.error)));
      return;
    }
    const body: TransactionInput = {
      type: "purchase",
      items: [{ product_id: product.id, quantity: toDecimalString(quantityThousandths), unit_price: parsedCost }],
      payment_method: paidNow.mode === "later" ? "other" : payment,
      party_name: supplier.trim() || null,
      note: note.trim() || null,
      ...(paid.amount !== undefined ? { amount_paid: paid.amount } : {}),
    };
    setSaving(true);
    setError(null);
    try {
      const tx = await api<TransactionDetail>(`${base}/transactions`, {
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey.current(body) },
      });
      // The purchase moved the stock; fetch the product for the new quantity.
      const saved = await api<Product>(`${base}/products/${product.id}`);
      const now = `${formatQuantity(saved.quantity_on_hand)} ${t(unit)}`;
      onSaved(
        saved,
        `+${formatQuantity(toDecimalString(quantityThousandths))} ${t(unit)} → ${now}. ${t({
          ne: `${formatNPR(tx.total_amount)} को खरिद हिसाबमा पनि लेखियो।`,
          en: `Purchase of ${formatNPR(tx.total_amount)} recorded in Hisab too.`,
        })}${
          tx.purchase_still_owed && tx.purchase_still_owed !== "0.00"
            ? ` ${t({ ne: `तिर्न बाँकी: ${formatNPR(tx.purchase_still_owed)}`, en: `Still to pay: ${formatNPR(tx.purchase_still_owed)}` })}`
            : ""
        }`,
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (parsed === null || invalid) {
      setError(t({ ne: "मान्य परिमाण लेख्नुहोस् (जस्तै 2.5)", en: "Enter a quantity like 2.5" }));
      return;
    }
    if (isPurchase) return submitPurchase(parsed);

    setSaving(true);
    setError(null);
    try {
      const body: StockChangeInput = {
        action,
        quantity: toDecimalString(parsed),
        reason: action === "count" ? undefined : reason,
        unit_cost: null,
        note: note.trim() || null,
      };
      const saved = await api<Product>(`${base}/products/${product.id}/stock`, { method: "POST", body });
      const now = `${formatQuantity(saved.quantity_on_hand)} ${t(unit)}`;
      onSaved(
        saved,
        action === "count"
          ? `${t({ ne: "गन्ती", en: "Counted" })}: ${now}`
          : `${action === "in" ? "+" : "−"}${formatQuantity(toDecimalString(parsed))} ${t(unit)} → ${now}`,
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-body">
        <span className="font-medium">{t(localName(product))}</span>
        <span className="text-ink-muted">
          {" "}
          · {t(labels.inStock)}: <span className="tabular">{formatQuantity(product.quantity_on_hand)}</span> {t(unit)}
        </span>
      </p>

      <TextField
        label={action === "count" ? labels.countedQuantity : labels.quantity}
        value={quantity}
        onChange={(e) => setQuantity(e.target.value)}
        inputMode="decimal"
        placeholder={t(unit)}
        error={invalid ? t({ ne: "मान्य परिमाण लेख्नुहोस् (जस्तै 2.5)", en: "Enter a quantity like 2.5" }) : undefined}
        autoComplete="off"
        autoFocus
      />

      {reasonOptions.length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1.5 flex flex-col">
            <span className="text-body font-medium">{t(labels.reason)}</span>
          </legend>
          {reasonOptions.map((value) => (
            <label key={value} className="flex min-h-12 items-center gap-3 rounded-control bg-surface px-4">
              <input type="radio" name="reason" value={value} checked={reason === value}
                onChange={() => setReason(value)} className="size-5 accent-terracotta-700" />
              <span className="text-body">{t(reasonLabels[value])}</span>
            </label>
          ))}
        </fieldset>
      )}

      {isPurchase && (
        <>
          <TextField label={labels.unitCost} value={unitCost} onChange={(e) => setUnitCost(e.target.value)}
            inputMode="decimal" placeholder="रु" autoComplete="off"
            error={costInvalid ? t({ ne: "मान्य रकम लेख्नुहोस्", en: "Enter a valid cost" }) : undefined} />
          <PaidNowField value={paidNow} onChange={setPaidNow} totalPaisa={purchaseTotal} />
          {paidNow.mode !== "later" && (
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-1.5 text-body font-medium">{t(labels.paymentMethod)}</legend>
              <div className="flex flex-wrap gap-2">
                {paidByOptions.map((method) => (
                  <Chip key={method} active={payment === method} onClick={() => setPayment(method)} label={paymentLabels[method]} />
                ))}
              </div>
            </fieldset>
          )}
          <TextField label={labels.supplier} value={supplier} onChange={(e) => setSupplier(e.target.value)}
            maxLength={120} optional autoComplete="off" />
        </>
      )}
      <TextField label={labels.note} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} optional autoComplete="off" />

      {/* Exactly what will be saved, before it is saved (docs/02 confirmation pattern). */}
      {next !== null && !invalid && (
        <div className="flex flex-col gap-2 rounded-control bg-surface p-4" aria-live="polite">
          <p className="tabular flex items-center gap-2 text-heading font-medium">
            {formatQuantity(product.quantity_on_hand)}
            <ArrowRight aria-hidden className="size-5 text-ink-muted" />
            <span className={next < 0n ? "text-error-600" : undefined}>{formatQuantity(toDecimalString(next))}</span>
            <span className="text-body text-ink-muted">{t(unit)}</span>
          </p>
          {purchaseTotal !== null && (
            <p className="flex items-center justify-between gap-3 text-body">
              <span>
                {t({ ne: "खरिद", en: "Purchase" })}: {formatQuantity(toDecimalString(parsed!))} {t(unit)} × {formatNPR(parsedCost!)}
              </span>
              <span className="tabular font-medium">{formatNPR(paisaToDecimalString(purchaseTotal))}</span>
            </p>
          )}
          {isPurchase && (
            <p className="text-caption text-ink-muted">
              {t({
                ne: "यो खरिद हिसाबमा पनि लेखिन्छ — छुट्टै खर्च लेख्नु पर्दैन।",
                en: "This is also recorded as a purchase in Hisab — no need to enter it again.",
              })}
            </p>
          )}
          {next < 0n && (
            <p className="flex items-start gap-2 text-body text-error-600">
              <TriangleAlert aria-hidden className="mt-0.5 size-5 shrink-0" />
              <span>
                {t({
                  ne: `स्टक ${formatQuantity(toDecimalString(next))} ${unit.ne} हुनेछ।`,
                  en: `Stock will go to ${formatQuantity(toDecimalString(next))} ${unit.en}.`,
                })}
              </span>
            </p>
          )}
        </div>
      )}

      {error && <Alert tone="error">{error}</Alert>}

      <div className="grid grid-cols-2 gap-3">
        <Button variant="secondary" onClick={onCancel}>
          {t(labels.cancel)}
        </Button>
        <Button type="submit" loading={saving} disabled={parsed === null || invalid || costInvalid}>
          {t(labels.confirm)}
        </Button>
      </div>
    </form>
  );
}
