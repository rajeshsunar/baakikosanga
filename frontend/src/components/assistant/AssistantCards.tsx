"use client";

import Link from "next/link";
import { ChevronRight, TriangleAlert } from "lucide-react";
import { localName, useLanguage } from "@/i18n/language";
import { labels, transactionTypeLabels, unitLabels } from "@/i18n/labels";
import { formatBS, formatBSMonth } from "@/lib/datetime";
import { formatNPR, formatQuantity } from "@/lib/money";
import type { AssistantCard } from "@/types/api";

/**
 * Cards under an assistant reply. Every figure here comes straight from the
 * backend's tool results — never from the model's sentence (docs/03 §5).
 */
export function AssistantCards({ cards }: { cards: AssistantCard[] }) {
  return (
    <div className="flex flex-col gap-2">
      {cards.map((card, index) => (
        <CardView key={index} card={card} />
      ))}
    </div>
  );
}

function CardView({ card }: { card: AssistantCard }) {
  const { t } = useLanguage();

  if (card.type === "products") {
    return (
      <div className="rounded-card bg-surface p-3 shadow-sm">
        {card.low_stock && <p className="mb-2 text-caption font-medium text-ink-muted">{t(labels.lowStockList)}</p>}
        {card.products.length === 0 ? (
          <p className="text-body text-ink-muted">{t(labels.nothingLow)}</p>
        ) : (
          <ul className="divide-y divide-sage-300/40">
            {card.products.map((product) => (
              <li key={product.product_id}>
                <Link
                  href={`/inventory/${product.product_id}`}
                  className="flex min-h-12 items-center justify-between gap-3 py-2"
                >
                  <span className="min-w-0">
                    <span className="block truncate text-body font-medium">{t(localName(product))}</span>
                    {product.selling_price && (
                      <span className="tabular text-caption text-ink-muted">
                        {formatNPR(product.selling_price)} / {t(unitLabels[product.unit])}
                      </span>
                    )}
                  </span>
                  <span className="flex shrink-0 items-center gap-2">
                    {product.quantity_on_hand !== null && (
                      <span className="tabular text-body">
                        {formatQuantity(product.quantity_on_hand)} {t(unitLabels[product.unit])}
                      </span>
                    )}
                    {product.low_stock && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-yellow-100 px-2 py-0.5 text-caption font-medium text-ink">
                        <TriangleAlert aria-hidden className="size-3.5" />
                        {t(labels.lowStock)}
                      </span>
                    )}
                    <ChevronRight aria-hidden className="size-4 text-ink-muted" />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    );
  }

  if (card.type === "summary") {
    const period =
      card.period === "month"
        ? t(formatBSMonth(card.bs_year, card.bs_month))
        : card.bs_day
          ? t(formatBS({ year: card.bs_year, month: card.bs_month, day: card.bs_day }))
          : "";
    const rows: [keyof typeof labels, string | null | undefined][] = [
      ["sales", card.sales],
      ["otherIncome", card.income],
      ["expenses", card.expenses],
      ["purchases", card.purchases],
      ["profit", card.profit],
    ];
    return (
      <div className="rounded-card bg-surface p-3 shadow-sm">
        <p className="mb-2 text-caption text-ink-muted">{period}</p>
        <dl className="flex flex-col gap-1">
          {rows
            .filter(([, value]) => value !== null && value !== undefined)
            .map(([key, value]) => (
              <div key={key} className="flex justify-between gap-3 text-body">
                <dt>{t(labels[key])}</dt>
                <dd className={`tabular ${key === "sales" || key === "profit" ? "font-medium" : ""}`}>
                  {formatNPR(value as string)}
                </dd>
              </div>
            ))}
          <div className="flex justify-between gap-3 text-caption text-ink-muted">
            <dt>{t(labels.transactionCount)}</dt>
            <dd className="tabular">{card.transaction_count}</dd>
          </div>
        </dl>
      </div>
    );
  }

  return (
    <div className="rounded-card bg-surface p-3 shadow-sm">
      {card.transactions.length === 0 ? (
        <p className="text-body text-ink-muted">{t(labels.noTransactions)}</p>
      ) : (
        <ul className="divide-y divide-sage-300/40">
          {card.transactions.map((tx) => (
            <li key={tx.id}>
              <Link href={`/bookkeeping/${tx.id}`} className="flex min-h-12 items-center justify-between gap-3 py-2">
                <span className="min-w-0">
                  <span className="block truncate text-body">
                    {t(transactionTypeLabels[tx.type])}
                    {tx.description ? ` · ${tx.description}` : ""}
                  </span>
                  <span className="text-caption text-ink-muted">{t(formatBS(tx.date_bs))}</span>
                </span>
                <span className="tabular shrink-0 text-body font-medium">{formatNPR(tx.total_amount)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
