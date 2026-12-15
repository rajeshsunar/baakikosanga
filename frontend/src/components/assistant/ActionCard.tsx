"use client";

import { useState } from "react";
import Link from "next/link";
import { CircleCheck, Clock, TriangleAlert, UserPlus, X } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { localName, useLanguage } from "@/i18n/language";
import {
  expenseCategoryLabels,
  incomeCategoryLabels,
  labels,
  paymentLabels,
  reasonLabels,
  transactionTypeLabels,
  unitLabels,
  type Label,
} from "@/i18n/labels";
import { ApiError } from "@/lib/api";
import { formatNPR, formatQuantity } from "@/lib/money";
import type { ActionPreview, PendingAction, PreviewCustomer } from "@/types/api";

/**
 * A record the assistant prepared. Nothing is saved until Confirm; Confirm
 * sends only the action id, so what's saved is exactly what's shown here.
 */
export function ActionCard({
  action,
  onChange,
}: {
  action: PendingAction;
  onChange: (updated: PendingAction) => void;
}) {
  const { t } = useLanguage();
  const api = useApi();
  const { base } = useBusiness();
  const [busy, setBusy] = useState<"confirm" | "cancel" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function decide(kind: "confirm" | "cancel") {
    setBusy(kind);
    setError(null);
    try {
      onChange(await api<PendingAction>(`${base}/assistant/actions/${action.id}/${kind}`, { method: "POST" }));
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "action_expired") {
        onChange({ ...action, status: "expired" });
      } else if (caught instanceof ApiError && caught.code === "action_cancelled") {
        onChange({ ...action, status: "cancelled" });
      } else {
        setError(caught instanceof Error ? caught.message : String(caught));
      }
    } finally {
      setBusy(null);
    }
  }

  const resultHref =
    action.result_type === "transaction"
      ? `/bookkeeping/${action.result_id}`
      : action.result_type === "product"
        ? `/inventory/${action.result_id}`
        : action.result_type === "customer"
          ? `/baaki/${action.result_id}`
          : null;

  return (
    <section
      aria-label={t(labels.checkAndConfirm)}
      className={`rounded-card border-2 bg-surface p-4 shadow-sm ${
        action.status === "pending" ? "border-terracotta-700" : "border-sage-300/60"
      }`}
    >
      <PreviewView preview={action.preview} />

      {action.status === "pending" && (
        <>
          <p className="mt-3 text-caption text-ink-muted">{t(labels.willBeSaved)}</p>
          {error && (
            <p role="alert" className="mt-2 text-body text-error-600">
              {error}
            </p>
          )}
          <div className="mt-3 grid grid-cols-2 gap-3">
            <Button variant="secondary" onClick={() => decide("cancel")} loading={busy === "cancel"} disabled={busy !== null}>
              {t(labels.cancel)}
            </Button>
            <Button onClick={() => decide("confirm")} loading={busy === "confirm"} disabled={busy !== null}>
              {t(labels.confirm)}
            </Button>
          </div>
        </>
      )}
      {action.status === "confirmed" && (
        <p role="status" className="mt-3 flex items-center justify-between gap-3 text-body text-sage-700">
          <span className="flex items-center gap-2">
            <CircleCheck aria-hidden className="size-5" />
            {t(labels.savedDone)}
          </span>
          {resultHref && (
            <Link href={resultHref} className="min-h-11 content-center font-medium text-terracotta-700 underline">
              {t(labels.view)}
            </Link>
          )}
        </p>
      )}
      {action.status === "cancelled" && (
        <p role="status" className="mt-3 flex items-center gap-2 text-body text-ink-muted">
          <X aria-hidden className="size-5" />
          {t(labels.cancelledDone)}
        </p>
      )}
      {action.status === "expired" && (
        <p role="status" className="mt-3 flex items-center gap-2 text-body text-ink-muted">
          <Clock aria-hidden className="size-5" />
          {t(labels.expiredDone)}
        </p>
      )}
    </section>
  );
}

function Row({ label, value, strong = false }: { label: Label | string; value: string; strong?: boolean }) {
  const { t } = useLanguage();
  return (
    <div className={`flex justify-between gap-3 ${strong ? "text-body-lg font-medium" : "text-body"}`}>
      <dt>{typeof label === "string" ? label : t(label)}</dt>
      <dd className="tabular text-right">{value}</dd>
    </div>
  );
}

/** Who, and what they will owe after this record. */
function CustomerBalance({ customer }: { customer: PreviewCustomer }) {
  const { t } = useLanguage();
  return (
    <div className="mt-3 rounded-control bg-rose-100 p-3">
      <p className="flex items-center gap-2 text-body font-medium">
        {customer.name}
        {customer.new && (
          <span className="inline-flex items-center gap-1 rounded-full bg-surface px-2 py-0.5 text-caption text-terracotta-700">
            <UserPlus aria-hidden className="size-3.5" />
            {t({ ne: "नयाँ ग्राहक", en: "New customer" })}
          </span>
        )}
      </p>
      <dl className="mt-1 flex flex-col gap-0.5 text-caption">
        <div className="flex justify-between gap-3">
          <dt>{t({ ne: "अहिले बाँकी", en: "Owes now" })}</dt>
          <dd className="tabular">{formatNPR(customer.balance_before.replace(/^-/, ""))}</dd>
        </div>
        <div className="flex justify-between gap-3 font-medium text-terracotta-700">
          <dt>{t({ ne: "पछि बाँकी", en: "Will owe" })}</dt>
          <dd className="tabular">{formatNPR(customer.balance_after.replace(/^-/, ""))}</dd>
        </div>
      </dl>
    </div>
  );
}

function PreviewView({ preview }: { preview: ActionPreview }) {
  const { t } = useLanguage();
  const day = (d: "today" | "yesterday") => t(d === "today" ? labels.today : labels.yesterday);

  if (preview.kind === "sale" || preview.kind === "purchase") {
    const hasDiscount = preview.discount !== "0.00";
    return (
      <div>
        <h3 className="text-body-lg font-medium">
          {t(transactionTypeLabels[preview.kind])} · {day(preview.day)}
        </h3>
        <ul className="mt-2 flex flex-col gap-2">
          {preview.lines.map((line, index) => (
            <li key={index}>
              <div className="flex justify-between gap-3 text-body">
                <span className="min-w-0">
                  <span className="block font-medium">{t(localName(line))}</span>
                  <span className="tabular text-caption text-ink-muted">
                    {formatQuantity(line.quantity)} {t(unitLabels[line.unit])} × {formatNPR(line.unit_price)}
                  </span>
                </span>
                <span className="tabular shrink-0">{formatNPR(line.line_total)}</span>
              </div>
              {line.usual_price && (
                <p className="tabular mt-1 text-caption text-ink">
                  {t(labels.usualPrice)}: {formatNPR(line.usual_price)}
                </p>
              )}
              {line.unlisted && <p className="mt-1 text-caption text-ink-muted">{t(labels.notInList)}</p>}
              {line.short_of_stock && line.on_hand !== null && (
                <p className="mt-1 flex items-center gap-1 text-caption text-error-600">
                  <TriangleAlert aria-hidden className="size-3.5" />
                  {t(labels.shortOfStock)} ({t(labels.stockNow)}: {formatQuantity(line.on_hand)})
                </p>
              )}
            </li>
          ))}
        </ul>
        <dl className="mt-3 flex flex-col gap-1 border-t border-sage-300/40 pt-3">
          {hasDiscount && <Row label={labels.subtotal} value={formatNPR(preview.subtotal)} />}
          {hasDiscount && <Row label={labels.discount} value={`− ${formatNPR(preview.discount)}`} />}
          <Row label={labels.total} value={formatNPR(preview.total)} strong />
          <Row label={labels.paymentMethod} value={t(paymentLabels[preview.payment_method])} />
          {preview.party_name && !preview.customer && (
            <Row label={preview.kind === "sale" ? labels.customer : labels.supplier} value={preview.party_name} />
          )}
        </dl>
        {preview.customer && <CustomerBalance customer={preview.customer} />}
      </div>
    );
  }

  if (preview.kind === "credit_given" || preview.kind === "credit_payment") {
    const given = preview.kind === "credit_given";
    return (
      <div>
        <h3 className="text-body-lg font-medium">
          {t(given ? labels.creditGiven : labels.paymentReceived)} · {day(preview.day)}
        </h3>
        <dl className="mt-2 flex flex-col gap-1">
          {given && preview.note && <Row label={{ ne: "सामान", en: "Goods" }} value={preview.note} />}
          {!given && <Row label={labels.paymentMethod} value={t(paymentLabels[preview.payment_method])} />}
          <Row label={labels.amount} value={`${given ? "+" : "−"} ${formatNPR(preview.amount)}`} strong />
        </dl>
        <CustomerBalance customer={preview.customer} />
      </div>
    );
  }

  if (preview.kind === "expense" || preview.kind === "income") {
    const categories: Record<string, Label> = preview.kind === "expense" ? expenseCategoryLabels : incomeCategoryLabels;
    return (
      <div>
        <h3 className="text-body-lg font-medium">
          {t(transactionTypeLabels[preview.kind])} · {day(preview.day)}
        </h3>
        <dl className="mt-2 flex flex-col gap-1">
          <Row label={labels.category} value={t(categories[preview.category] ?? categories.other)} />
          {preview.note && <Row label={labels.note} value={preview.note} />}
          <Row label={labels.paymentMethod} value={t(paymentLabels[preview.payment_method])} />
          <Row label={labels.amount} value={formatNPR(preview.amount)} strong />
        </dl>
      </div>
    );
  }

  if (preview.kind === "stock") {
    const unit = t(unitLabels[preview.unit]);
    return (
      <div>
        <h3 className="text-body-lg font-medium">
          {t(preview.change === "in" ? labels.stockIn : labels.stockOut)} · {t(localName(preview))}
        </h3>
        <dl className="mt-2 flex flex-col gap-1">
          <Row label={labels.reason} value={t(reasonLabels[preview.reason as keyof typeof reasonLabels] ?? reasonLabels.adjustment)} />
          <Row
            label={labels.quantity}
            value={`${preview.change === "in" ? "+" : "−"}${formatQuantity(preview.quantity)} ${unit}`}
            strong
          />
          <Row label={labels.stockNow} value={`${formatQuantity(preview.on_hand_before)} ${unit}`} />
          <Row label={labels.stockAfter} value={`${formatQuantity(preview.on_hand_after)} ${unit}`} />
        </dl>
      </div>
    );
  }

  if (preview.kind !== "product") return null;
  return (
    <div>
      <h3 className="text-body-lg font-medium">
        {t(labels.newProduct)} · {t(localName(preview))}
      </h3>
      <dl className="mt-2 flex flex-col gap-1">
        <Row label={labels.unit} value={t(unitLabels[preview.unit])} />
        {preview.selling_price && <Row label={labels.sellingPrice} value={formatNPR(preview.selling_price)} />}
        {preview.purchase_price && <Row label={labels.purchasePrice} value={formatNPR(preview.purchase_price)} />}
        <Row label={labels.openingStock} value={`${formatQuantity(preview.opening_stock)} ${t(unitLabels[preview.unit])}`} />
      </dl>
    </div>
  );
}
