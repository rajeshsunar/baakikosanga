"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Ban, ChevronLeft, ChevronRight, ReceiptText, TriangleAlert } from "lucide-react";
import { BillCustomerFields, cleanPhone, panValid, phoneValid, type CustomerValues } from "@/components/bills/BillCustomerFields";
import { billErrorMessage } from "@/components/bills/billErrors";
import { PayPurchaseSheet } from "@/components/bookkeeping/PayPurchaseSheet";
import { describeTransaction } from "@/components/bookkeeping/TransactionRow";
import { Alert } from "@/components/ui/Alert";
import { LabelText } from "@/components/ui/LabelText";
import { Button } from "@/components/ui/Button";
import { Sheet } from "@/components/ui/Sheet";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels, paymentLabels, transactionTypeLabels, unitLabels } from "@/i18n/labels";
import { ApiError } from "@/lib/api";
import { formatBS, formatNepalDateTime, formatNepalTime, nepalDateOf, formatAD } from "@/lib/datetime";
import { formatNPR, formatQuantity } from "@/lib/money";
import { paisaToDecimalString, toPaisa } from "@/lib/quantity";
import type { BillDetail, Product, TransactionDetail } from "@/types/api";
import { localName, useLanguage } from "@/i18n/language";

export function TransactionView({ id, justSaved }: { id: string; justSaved: boolean }) {
  const { t } = useLanguage();
  const api = useApi();
  const { base, isOwner, business } = useBusiness();
  const [tx, setTx] = useState<TransactionDetail | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [voiding, setVoiding] = useState(false);
  const [billing, setBilling] = useState(false);
  const [paying, setPaying] = useState(false);
  // Products this sale just took to (or below) their low-stock level.
  const [lowStock, setLowStock] = useState<Product[]>([]);

  useEffect(() => {
    api<TransactionDetail>(`${base}/transactions/${id}`).then(setTx, (caught: unknown) => {
      if (caught instanceof ApiError && (caught.status === 404 || caught.status === 422)) setNotFound(true);
      else setError(caught instanceof Error ? caught.message : String(caught));
    });
  }, [api, base, id]);

  const soldIds = justSaved && tx?.type === "sale" && tx.status !== "voided"
    ? tx.items.flatMap((item) => (item.product_id ? [item.product_id] : [])).join(",")
    : "";
  useEffect(() => {
    if (!soldIds) return;
    const sold = new Set(soldIds.split(","));
    let cancelled = false;
    // A warning only: if it fails, the sale is still saved, so stay quiet.
    api<Product[]>(`${base}/products?low_stock=true`).then(
      (rows) => {
        if (!cancelled) setLowStock(rows.filter((product) => sold.has(product.id) && product.track_stock));
      },
      () => undefined,
    );
    return () => {
      cancelled = true;
    };
  }, [api, base, soldIds]);

  const back = (
    <Link href="/bookkeeping" className="inline-flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
      <ChevronLeft aria-hidden className="size-5" />
      {t(labels.navHisab)}
    </Link>
  );

  if (notFound) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">{t({ ne: "कारोबार भेटिएन।", en: "Transaction not found." })}</Alert>
      </div>
    );
  }
  if (!tx) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        {error ? <Alert tone="error">{error}</Alert> : <p className="text-body text-ink-muted">…</p>}
      </div>
    );
  }

  const voided = tx.status === "voided";
  const discounted = tx.discount_amount !== "0.00";
  // Exact: paisa as BigInt, never floats.
  const subtotal = paisaToDecimalString(toPaisa(tx.total_amount) + toPaisa(tx.discount_amount));
  const bs = formatBS(tx.occurred_bs);
  const sign = tx.type === "sale" || tx.type === "income" ? "+" : "−";

  return (
    <div className="flex flex-col gap-4">
      {back}

      {justSaved && !voided && (
        <Alert tone="success">
          {t({ ne: "सेभ भयो", en: "Saved" })}: {describeTransaction(tx, t)}, {formatNPR(tx.total_amount)}
        </Alert>
      )}

      {justSaved && !voided && lowStock.length > 0 && (
        <div role="status" className="flex items-start gap-3 rounded-control bg-yellow-100 p-4 text-body text-ink">
          <TriangleAlert aria-hidden className="mt-0.5 size-5 shrink-0 text-terracotta-700" />
          <div className="flex flex-1 flex-col gap-1">
            <p className="font-medium">{t({ ne: "स्टक कम भयो", en: "Low stock" })}</p>
            <ul className="flex flex-col">
              {lowStock.map((product) => {
                const left = `${formatQuantity(product.quantity_on_hand)} ${t(unitLabels[product.unit])}`;
                return (
                  <li key={product.id}>
                    <Link
                      href={`/inventory/${product.id}`}
                      className="flex min-h-12 items-center justify-between gap-2 text-terracotta-700 underline"
                    >
                      <span>
                        {t(localName(product))} —{" "}
                        <span className="tabular">
                          {t({ ne: `अब ${left} मात्र बाँकी`, en: `only ${left} left` })}
                        </span>
                      </span>
                      <ChevronRight aria-hidden className="size-5 shrink-0" />
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        </div>
      )}

      <section className="flex flex-col gap-1 rounded-card bg-surface p-4">
        <LabelText label={transactionTypeLabels[tx.type]} size="caption" />
        <p className={`tabular text-display font-medium ${voided ? "text-ink-muted line-through" : ""}`}>
          {sign}
          {formatNPR(tx.total_amount)}
        </p>
        <p className="text-body">{describeTransaction(tx, t)}</p>
        <p className="text-caption text-ink-muted">
          {t(bs)}, {formatNepalTime(tx.occurred_at)} · {formatAD(nepalDateOf(tx.occurred_at))}
        </p>
        {voided && (
          <div className="mt-2 rounded-control bg-rose-100 p-3 text-body text-error-600">
            <p className="font-medium">
              {t(labels.voided)}
            </p>
            <p>{tx.void_reason}</p>
            <p className="text-caption">
              {tx.voided_by_name} · {tx.voided_at && formatNepalDateTime(tx.voided_at)}
            </p>
          </div>
        )}
      </section>

      {tx.items.length > 0 && (
        <section className="rounded-card bg-surface" aria-labelledby="items">
          <h2 id="items" className="px-4 pt-4">
            <LabelText label={labels.items} size="caption" />
          </h2>
          <ul className="divide-y divide-sage-300/40">
            {tx.items.map((item) => (
              <li key={item.line_no} className="flex items-start justify-between gap-3 px-4 py-3">
                <span className="flex flex-col">
                  <span className="text-body">{item.product_name}</span>
                  <span className="tabular text-caption text-ink-muted">
                    {formatQuantity(item.quantity)} {t(unitLabels[item.unit])} × {formatNPR(item.unit_price)}
                    {item.unit_cost_at_time && ` · ${t(labels.purchasePrice)} ${formatNPR(item.unit_cost_at_time)}`}
                  </span>
                </span>
                <span className="tabular shrink-0 text-body">{formatNPR(item.line_total)}</span>
              </li>
            ))}
          </ul>
          {discounted && (
            <div className="flex flex-col gap-1 border-t border-sage-300/40 px-4 py-3 text-body">
              <p className="flex justify-between text-ink-muted">
                {t(labels.subtotal)}
                <span className="tabular">{formatNPR(subtotal)}</span>
              </p>
              <p className="flex justify-between text-ink-muted">
                {t(labels.discount)}
                <span className="tabular">− {formatNPR(tx.discount_amount)}</span>
              </p>
              <p className="flex justify-between font-medium">
                {t(labels.total)}
                <span className="tabular">{formatNPR(tx.total_amount)}</span>
              </p>
            </div>
          )}
        </section>
      )}

      {tx.type === "purchase" && tx.purchase_unpaid && (
        <section className="flex flex-col gap-2 rounded-card bg-surface p-4" aria-label={t({ ne: "तिर्न बाँकी", en: "Still to pay" })}>
          <p className="flex justify-between text-body text-ink-muted">
            {t({ ne: "खरिद गर्दा तिर्न बाँकी", en: "Left to pay at purchase" })}
            <span className="tabular">{formatNPR(tx.purchase_unpaid)}</span>
          </p>
          {tx.purchase_paid_later && tx.purchase_paid_later !== "0.00" && (
            <p className="flex justify-between text-body text-ink-muted">
              {t({ ne: "पछि तिरेको", en: "Paid since" })}
              <span className="tabular">− {formatNPR(tx.purchase_paid_later)}</span>
            </p>
          )}
          <p className="flex justify-between border-t border-sage-300/40 pt-2 text-heading font-medium">
            {t({ ne: "अझै तिर्न बाँकी", en: "Still to pay" })}
            <span className={`tabular ${tx.purchase_still_owed !== "0.00" ? "text-error-600" : "text-sage-700"}`}>
              {formatNPR(tx.purchase_still_owed ?? "0.00")}
            </span>
          </p>
          {isOwner && !voided && tx.purchase_still_owed && tx.purchase_still_owed !== "0.00" && (
            <Button onClick={() => setPaying(true)}>{t({ ne: "तिरें", en: "I paid" })}</Button>
          )}
          <PayPurchaseSheet
            transactionId={tx.id}
            stillOwed={tx.purchase_still_owed ?? "0.00"}
            open={paying}
            onClose={() => setPaying(false)}
            onPaid={(updated) => {
              setTx(updated);
              setPaying(false);
            }}
          />
        </section>
      )}

      {tx.type === "sale" && tx.bill_id && (
        <Link
          href={`/bills/${tx.bill_id}`}
          className="flex min-h-16 items-center gap-3 rounded-card bg-surface px-4 py-3 hover:bg-sage-50"
        >
          <ReceiptText aria-hidden className="size-6 shrink-0 text-terracotta-700" />
          <span className="flex flex-1 flex-col">
            <span className="text-caption text-ink-muted">{t(labels.bill)}</span>
            <span className="tabular text-body font-medium">{tx.bill_number}</span>
          </span>
          <ChevronRight aria-hidden className="size-5 text-ink-muted" />
        </Link>
      )}
      {tx.type === "sale" && !tx.bill_id && !voided && (
        business.pan_number ? (
          <Button variant="secondary" onClick={() => setBilling(true)}>
            <ReceiptText aria-hidden className="size-5" />
            {t(labels.makeBill)}
          </Button>
        ) : (
          <p className="rounded-card bg-surface p-4 text-caption text-ink-muted">
            {t({
              ne: "बिल बनाउन पहिले सेटिङमा व्यवसायको प्यान नं. थप्नुहोस्।",
              en: "To issue bills, first add your business PAN in Settings.",
            })}{" "}
            <Link href="/settings" className="text-terracotta-700 underline">
              {t(labels.settings)}
            </Link>
          </p>
        )
      )}

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 rounded-card bg-surface p-4 text-body">
        <dt className="text-ink-muted">{t(labels.paymentMethod)}</dt>
        <dd>
          {t(paymentLabels[tx.payment_method])}
        </dd>
        {tx.credit_customer_id && (
          <>
            <dt className="text-ink-muted">{t(labels.navBaaki)}</dt>
            <dd>
              <Link href={`/baaki/${tx.credit_customer_id}`} className="inline-flex items-center gap-1 text-terracotta-700 underline">
                {tx.credit_customer_name}
                <ChevronRight aria-hidden className="size-4" />
              </Link>
            </dd>
          </>
        )}
        {tx.party_name && !tx.credit_customer_id && (
          <>
            <dt className="text-ink-muted">{t(tx.type === "sale" ? labels.customer : tx.type === "purchase" ? labels.supplier : tx.type === "expense" ? labels.paidTo : labels.receivedFrom)}</dt>
            <dd>{tx.party_name}</dd>
          </>
        )}
        {tx.note && (
          <>
            <dt className="text-ink-muted">{t(labels.note)}</dt>
            <dd>{tx.note}</dd>
          </>
        )}
        <dt className="text-ink-muted">{t(labels.recordedBy)}</dt>
        <dd>
          {tx.created_by_name ?? "—"} · {formatNepalDateTime(tx.created_at)}
        </dd>
      </dl>

      {isOwner && !voided && (
        <Button variant="secondary" onClick={() => setVoiding(true)}>
          <Ban aria-hidden className="size-5" />
          {t(labels.voidTransaction)}
        </Button>
      )}

      <Sheet open={billing} onClose={() => setBilling(false)} title={labels.makeBill}>
        {billing && <MakeBillForm tx={tx} onCancel={() => setBilling(false)} />}
      </Sheet>

      <Sheet open={voiding} onClose={() => setVoiding(false)} title={labels.voidTransaction}>
        {voiding && (
          <VoidForm
            tx={tx}
            onCancel={() => setVoiding(false)}
            onVoided={(updated) => {
              setTx(updated);
              setVoiding(false);
            }}
          />
        )}
      </Sheet>
    </div>
  );
}

function VoidForm({
  tx,
  onCancel,
  onVoided,
}: {
  tx: TransactionDetail;
  onCancel: () => void;
  onVoided: (tx: TransactionDetail) => void;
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
      onVoided(await api<TransactionDetail>(`${base}/transactions/${tx.id}/void`, { method: "POST", body: { reason: reason.trim() } }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-body">
        {describeTransaction(tx, t)} · <span className="tabular">{formatNPR(tx.total_amount)}</span>
      </p>
      <p className="text-caption text-ink-muted">
        {t({
          ne: "रद्द गरेपछि यो हिसाबमा गनिँदैन, स्टक फिर्ता हुन्छ, तर रेकर्ड रहन्छ।",
          en: "Once voided it leaves every total and any stock is put back, but the record stays.",
        })}
      </p>
      {tx.credit_customer_name && (
        <p className="text-caption text-error-600">
          {t({
            ne: `${tx.credit_customer_name}को बाँकीबाट यो रकम पनि घट्नेछ।`,
            en: `It will also come off what ${tx.credit_customer_name} owes.`,
          })}
        </p>
      )}
      {tx.bill_number && (
        <p className="text-caption text-error-600">
          {t({
            ne: `यसको बिल (${tx.bill_number}) पनि रद्द हुनेछ।`,
            en: `Its bill (${tx.bill_number}) will be cancelled too.`,
          })}
        </p>
      )}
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

/** Bill an existing sale. Lines, discount and totals come from the sale. */
function MakeBillForm({ tx, onCancel }: { tx: TransactionDetail; onCancel: () => void }) {
  const { t } = useLanguage();
  const api = useApi();
  const router = useRouter();
  const { base } = useBusiness();
  const [values, setValues] = useState<CustomerValues>({ name: tx.party_name ?? "", pan: "", address: "", phone: "" });
  const [showErrors, setShowErrors] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setShowErrors(true);
    if (!panValid(values.pan) || !phoneValid(values.phone)) return;
    setSaving(true);
    setError(null);
    try {
      const bill = await api<BillDetail>(`${base}/bills`, {
        method: "POST",
        body: {
          transaction_id: tx.id,
          customer_name: values.name.trim() || null,
          customer_pan: values.pan.trim() || null,
          customer_address: values.address.trim() || null,
          customer_phone: cleanPhone(values.phone) || null,
        },
      });
      router.push(`/bills/${bill.id}?saved=1`);
    } catch (caught) {
      // A double tap already issued it: go to that bill.
      if (caught instanceof ApiError && caught.code === "already_billed") {
        const fresh = await api<TransactionDetail>(`${base}/transactions/${tx.id}`).catch(() => null);
        if (fresh?.bill_id) return router.push(`/bills/${fresh.bill_id}`);
      }
      setError(billErrorMessage(caught, t));
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-body">
        {describeTransaction(tx, t)} · <span className="tabular font-medium">{formatNPR(tx.total_amount)}</span>
      </p>
      <BillCustomerFields values={values} onChange={setValues} showErrors={showErrors} />
      {error && <Alert tone="error">{error}</Alert>}
      <div className="grid grid-cols-2 gap-3">
        <Button variant="secondary" onClick={onCancel} disabled={saving}>
          {t(labels.cancel)}
        </Button>
        <Button type="submit" loading={saving}>
          {t(labels.makeBill)}
        </Button>
      </div>
    </form>
  );
}
