"use client";

import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { useLanguage } from "@/i18n/language";
import { labels, type Label } from "@/i18n/labels";
import { formatNPR } from "@/lib/money";
import type { Summary, TodayProfitCash } from "@/types/api";

/** "-120.5" → "− रु 120.50"; the backend computed it, we only format. */
export function signedNPR(amount: string): string {
  return amount.startsWith("-") ? `− ${formatNPR(amount.slice(1))}` : formatNPR(amount);
}

const isNegative = (amount: string) => amount.startsWith("-") && /[1-9]/.test(amount);
const isZero = (amount: string) => !/[1-9]/.test(amount);

/**
 * A money figure that shrinks to fit its column (container query units), so
 * "− रु 1,23,456.50" stays on one line in a half-width column on a 390px phone.
 */
export function FitAmount({ text, max = 1.125, className = "" }: { text: string; max?: number; className?: string }) {
  return (
    <span className="@container block min-w-0">
      <span
        className={`tabular block font-medium whitespace-nowrap ${className}`}
        style={{ fontSize: `min(${max}rem, calc(100cqi / ${(text.length * 0.6).toFixed(2)}))` }}
      >
        {text}
      </span>
    </span>
  );
}

function Line({ label, amount, minus = false }: { label: Label; amount: string; minus?: boolean }) {
  const { t } = useLanguage();
  return (
    <div className="flex flex-col">
      <span className="text-caption text-ink-muted">{t(label)}</span>
      <FitAmount text={minus && !isZero(amount) ? `− ${formatNPR(amount)}` : formatNPR(amount)} max={1} />
    </div>
  );
}

function Result({ label, amount }: { label: Label; amount: string }) {
  const { t } = useLanguage();
  const negative = isNegative(amount);
  return (
    <div className="mt-auto flex flex-col border-t border-sage-300/60 pt-2">
      <span className="text-caption font-medium">= {t(label)}</span>
      <FitAmount text={signedNPR(amount)} max={1.25} className={negative ? "text-error-600" : "text-sage-700"} />
    </div>
  );
}

/**
 * Owner only. Two views of today side by side:
 *   Profit — what the shop earned on what it sold (purchases become stock, not cost).
 *   Cash   — money that actually came in and went out today.
 */
export function ProfitCashCard({ today, view, receivable }: { today: Summary; view: TodayProfitCash; receivable: string | null }) {
  const { t } = useLanguage();
  if (view.operating_profit === null || view.cost_of_goods_sold === null || view.cash_in === null || view.cash_out === null || view.net_cash === null) {
    return null;
  }
  const unpriced = view.unpriced_items ?? 0;

  return (
    <section aria-label={`${t(labels.dashProfitTitle)} · ${t(labels.dashCashTitle)}`} className="overflow-hidden rounded-card bg-surface shadow-sm">
      <div className="grid grid-cols-2 divide-x divide-sage-300/40">
        <div className="flex min-w-0 flex-col gap-2 p-4">
          <h2 className="text-body font-medium">{t(labels.dashProfitTitle)}</h2>
          <Line label={labels.sales} amount={today.sales} />
          {!isZero(today.income) && <Line label={labels.otherIncome} amount={today.income} />}
          <Line label={labels.costOfGoods} amount={view.cost_of_goods_sold} minus />
          <Line label={labels.expenses} amount={today.expenses} minus />
          <Result label={labels.dashNetProfit} amount={view.operating_profit} />
        </div>
        <div className="flex min-w-0 flex-col gap-2 p-4">
          <h2 className="text-body font-medium">{t(labels.dashCashTitle)}</h2>
          <div className="flex flex-col">
            <span className="text-caption text-ink-muted">{t(labels.dashCashIn)}</span>
            <FitAmount text={formatNPR(view.cash_in)} max={1} />
            <span className="text-caption text-ink-muted/80">{t(labels.dashCashInNote)}</span>
          </div>
          <div className="flex flex-col">
            <span className="text-caption text-ink-muted">{t(labels.dashCashOut)}</span>
            <FitAmount text={isZero(view.cash_out) ? formatNPR(view.cash_out) : `− ${formatNPR(view.cash_out)}`} max={1} />
            <span className="text-caption text-ink-muted/80">{t(labels.dashCashOutNote)}</span>
          </div>
          <Result label={labels.dashNetCash} amount={view.net_cash} />
        </div>
      </div>
      {unpriced > 0 && (
        <p className="border-t border-sage-300/40 px-4 py-2 text-caption text-ink-muted">
          {t({
            ne: `${unpriced} बिक्रीमा खरिद मूल्य छैन — नाफा बढी देखिन सक्छ`,
            en: `${unpriced === 1 ? "1 sale line has" : `${unpriced} sale lines have`} no purchase price, so profit may be overstated`,
          })}
        </p>
      )}
      {receivable !== null && (
        <Link href="/baaki" className="flex min-h-12 items-center justify-between gap-2 border-t border-sage-300/40 px-4 py-2 hover:bg-sage-50">
          <span className="text-body text-ink-muted">{t(labels.dashCustomersOwe)}</span>
          <span className="flex shrink-0 items-center gap-1 tabular text-body font-medium text-terracotta-700">
            {formatNPR(receivable)}
            <ChevronRight aria-hidden className="size-4" />
          </span>
        </Link>
      )}
      {view.payables && !isZero(view.payables) && (
        <Link href="/bookkeeping/payables" className="flex min-h-12 items-center justify-between gap-2 border-t border-sage-300/40 px-4 py-2 hover:bg-sage-50">
          <span className="text-body text-ink-muted">{t({ ne: "खरिदमा तिर्न बाँकी", en: "You owe on purchases" })}</span>
          <span className="flex shrink-0 items-center gap-1 tabular text-body font-medium text-error-600">
            {formatNPR(view.payables)}
            <ChevronRight aria-hidden className="size-4" />
          </span>
        </Link>
      )}
    </section>
  );
}
