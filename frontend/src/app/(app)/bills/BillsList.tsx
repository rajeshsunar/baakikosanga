"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronRight, Plus, ReceiptText } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { LabelText } from "@/components/ui/LabelText";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { useLanguage } from "@/i18n/language";
import { labels } from "@/i18n/labels";
import { formatBS } from "@/lib/datetime";
import { formatNPR } from "@/lib/money";
import type { Bill, BillPage } from "@/types/api";

/** All bills, newest first. A new bill starts from a sale (every bill belongs to one). */
export function BillsList() {
  const { t } = useLanguage();
  const api = useApi();
  const { base, business } = useBusiness();
  const [bills, setBills] = useState<Bill[] | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  useEffect(() => {
    api<BillPage>(`${base}/bills?limit=30`).then(
      (page) => {
        setBills(page.items);
        setCursor(page.next_cursor);
      },
      (caught: unknown) => setError(caught instanceof Error ? caught.message : String(caught)),
    );
  }, [api, base]);

  async function loadMore() {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const page = await api<BillPage>(`${base}/bills?limit=30&cursor=${encodeURIComponent(cursor)}`);
      setBills((current) => [...(current ?? []), ...page.items]);
      setCursor(page.next_cursor);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <h1>
          <LabelText label={labels.bills} size="heading" />
        </h1>
        <Link
          href="/bookkeeping/new?type=sale&bill=1"
          className="inline-flex min-h-12 items-center gap-2 rounded-control bg-terracotta-700 px-4 text-body font-medium text-white"
        >
          <Plus aria-hidden className="size-5" />
          {t(labels.newBill)}
        </Link>
      </div>

      {!business.pan_number && (
        <Alert tone="info">
          {t({
            ne: "बिल बनाउन पहिले सेटिङमा व्यवसायको प्यान नं. थप्नुहोस्।",
            en: "To issue bills, first add your business PAN in Settings.",
          })}{" "}
          <Link href="/settings" className="underline">
            {t(labels.settings)}
          </Link>
        </Alert>
      )}

      {error && <Alert tone="error">{error}</Alert>}
      {bills === null && !error && <p className="text-body text-ink-muted">…</p>}
      {bills?.length === 0 && (
        <div className="flex flex-col items-center gap-3 rounded-card bg-surface px-6 py-12 text-center">
          <ReceiptText aria-hidden className="size-12 text-sage-500" />
          <p className="text-heading">{t(labels.noBills)}</p>
          <p className="max-w-xs text-body text-ink-muted">
            {t({
              ne: "बिक्री लेख्दा “प्यान बिल बनाउनुहोस्” छान्नुहोस्, वा कुनै बिक्री खोलेर बिल बनाउनुहोस्।",
              en: "Tick “Make a PAN bill” when recording a sale, or open a sale and make its bill.",
            })}
          </p>
        </div>
      )}
      {bills && bills.length > 0 && (
        <ul className="divide-y divide-sage-300/40 rounded-card bg-surface">
          {bills.map((bill) => (
            <BillRow key={bill.id} bill={bill} />
          ))}
        </ul>
      )}
      {cursor && (
        <button
          type="button"
          onClick={() => void loadMore()}
          disabled={loadingMore}
          className="min-h-12 rounded-control text-body text-terracotta-700 hover:bg-sage-50 disabled:opacity-60"
        >
          {t(labels.loadMore)}
        </button>
      )}
    </div>
  );
}

function BillRow({ bill }: { bill: Bill }) {
  const { t } = useLanguage();
  const cancelled = bill.status === "cancelled";
  return (
    <li>
      <Link href={`/bills/${bill.id}`} className="flex min-h-16 items-center gap-3 px-4 py-3 hover:bg-sage-50">
        <span className="flex min-w-0 flex-1 flex-col">
          <span className={`tabular text-body font-medium ${cancelled ? "text-ink-muted line-through" : ""}`}>
            {bill.bill_number}
          </span>
          <span className="truncate text-caption text-ink-muted">
            {t(formatBS(bill.bill_date_bs))}
            {bill.customer_name && ` · ${bill.customer_name}`}
            {cancelled && (
              <span className="ml-1 rounded bg-rose-100 px-1.5 font-medium text-error-600">{t(labels.cancelled)}</span>
            )}
          </span>
        </span>
        <span className={`tabular shrink-0 text-body font-medium ${cancelled ? "text-ink-muted line-through" : ""}`}>
          {formatNPR(bill.total_amount)}
        </span>
        <ChevronRight aria-hidden className="size-5 shrink-0 text-ink-muted" />
      </Link>
    </li>
  );
}
