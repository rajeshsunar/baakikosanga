"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { PayPurchaseSheet } from "@/components/bookkeeping/PayPurchaseSheet";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels } from "@/i18n/labels";
import { useLanguage } from "@/i18n/language";
import { formatBS } from "@/lib/datetime";
import { formatNPR } from "@/lib/money";
import type { Payable, Payables } from "@/types/api";

/** Purchases with money still to pay, oldest first. Owner only. */
export function PayablesList() {
  const { t } = useLanguage();
  const api = useApi();
  const { base, isOwner } = useBusiness();
  const [data, setData] = useState<Payables | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [paying, setPaying] = useState<Payable | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(() => {
    api<Payables>(`${base}/payables`).then(setData, (caught: unknown) =>
      setError(caught instanceof Error ? caught.message : String(caught)),
    );
  }, [api, base]);

  useEffect(() => {
    if (isOwner) load();
  }, [isOwner, load]);

  const back = (
    <Link href="/bookkeeping" className="inline-flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
      <ChevronLeft aria-hidden className="size-5" />
      {t(labels.navHisab)}
    </Link>
  );

  if (!isOwner) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="info">{t({ ne: "यो मालिकले मात्र हेर्न मिल्छ।", en: "Only the owner can see this." })}</Alert>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {back}
      <h1 className="text-title">{t({ ne: "खरिदमा तिर्न बाँकी", en: "Unpaid purchases" })}</h1>

      {message && <Alert tone="success">{message}</Alert>}
      {error && <Alert tone="error">{error}</Alert>}

      {data && (
        <section className="rounded-card bg-rose-100 p-4">
          <p className="text-caption text-ink-muted">{t({ ne: "जम्मा तिर्न बाँकी", en: "Total still to pay" })}</p>
          <p className="tabular text-display font-medium text-error-600">{formatNPR(data.total_owed)}</p>
          <p className="text-caption text-ink-muted">
            {t({ ne: `${data.items.length} वटा खरिद`, en: `${data.items.length} purchase${data.items.length === 1 ? "" : "s"}` })}
          </p>
        </section>
      )}

      {data && data.items.length === 0 && (
        <p className="rounded-card bg-surface p-4 text-body text-ink-muted">
          {t({ ne: "सबै खरिदको पैसा तिरिसकियो। 🎉", en: "Every purchase is paid. 🎉" })}
        </p>
      )}

      {data && data.items.length > 0 && (
        <ul className="flex flex-col gap-3">
          {data.items.map((item) => (
            <li key={item.transaction_id} className="flex flex-col gap-2 rounded-card bg-surface p-4">
              <Link href={`/bookkeeping/${item.transaction_id}`} className="flex items-start justify-between gap-2">
                <span className="flex min-w-0 flex-col">
                  <span className="truncate text-body font-medium">{item.party_name ?? item.description ?? "—"}</span>
                  {item.party_name && item.description && (
                    <span className="truncate text-caption text-ink-muted">{item.description}</span>
                  )}
                  <span className="text-caption text-ink-muted">
                    {t(formatBS(item.occurred_bs))} · {t({ ne: "कुल", en: "Total" })} {formatNPR(item.total_amount)}
                  </span>
                </span>
                <ChevronRight aria-hidden className="mt-1 size-5 shrink-0 text-ink-muted" />
              </Link>
              <div className="flex items-center justify-between gap-3">
                <span className="flex flex-col">
                  <span className="text-caption text-ink-muted">{t({ ne: "तिर्न बाँकी", en: "Still to pay" })}</span>
                  <span className="tabular text-heading font-medium text-error-600">{formatNPR(item.still_owed)}</span>
                </span>
                <Button onClick={() => setPaying(item)}>{t({ ne: "तिरें", en: "I paid" })}</Button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <PayPurchaseSheet
        transactionId={paying?.transaction_id ?? ""}
        stillOwed={paying?.still_owed ?? "0.00"}
        open={paying !== null}
        onClose={() => setPaying(null)}
        onPaid={(tx) => {
          setPaying(null);
          setMessage(
            t({
              ne: `तिरेको लेखियो। अब बाँकी: ${formatNPR(tx.purchase_still_owed ?? "0.00")}`,
              en: `Payment saved. Still to pay: ${formatNPR(tx.purchase_still_owed ?? "0.00")}`,
            }),
          );
          load();
        }}
      />
    </div>
  );
}
