"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { Ban, ChevronLeft } from "lucide-react";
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
import type { TransactionDetail } from "@/types/api";
import { useLanguage } from "@/i18n/language";

export function TransactionView({ id, justSaved }: { id: string; justSaved: boolean }) {
  const { t } = useLanguage();
  const api = useApi();
  const { base, isOwner } = useBusiness();
  const [tx, setTx] = useState<TransactionDetail | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [voiding, setVoiding] = useState(false);

  useEffect(() => {
    api<TransactionDetail>(`${base}/transactions/${id}`).then(setTx, (caught: unknown) => {
      if (caught instanceof ApiError && (caught.status === 404 || caught.status === 422)) setNotFound(true);
      else setError(caught instanceof Error ? caught.message : String(caught));
    });
  }, [api, base, id]);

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
        </section>
      )}

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 rounded-card bg-surface p-4 text-body">
        <dt className="text-ink-muted">{t(labels.paymentMethod)}</dt>
        <dd>
          {t(paymentLabels[tx.payment_method])}
        </dd>
        {tx.party_name && (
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
