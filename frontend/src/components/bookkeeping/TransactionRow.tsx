import Link from "next/link";
import { ArrowDownLeft, ArrowUpRight, PackagePlus, ShoppingCart, type LucideIcon } from "lucide-react";
import { expenseCategoryLabels, incomeCategoryLabels, labels, transactionTypeLabels } from "@/i18n/labels";
import { formatBS, formatNepalTime } from "@/lib/datetime";
import { formatNPR } from "@/lib/money";
import type { Transaction, TransactionType } from "@/types/api";
import { useLanguage, type Translate } from "@/i18n/language";

const icons: Record<TransactionType, { icon: LucideIcon; tone: string }> = {
  sale: { icon: ShoppingCart, tone: "bg-mint-100 text-sage-700" },
  income: { icon: ArrowDownLeft, tone: "bg-mint-100 text-sage-700" },
  expense: { icon: ArrowUpRight, tone: "bg-yellow-100 text-ink" },
  purchase: { icon: PackagePlus, tone: "bg-peach-100 text-ink" },
};

/** What a row says on its first line. */
export function describeTransaction(tx: Transaction, t: Translate): string {
  if (tx.description) return tx.description;
  const category =
    tx.type === "expense"
      ? expenseCategoryLabels[tx.category as keyof typeof expenseCategoryLabels]
      : incomeCategoryLabels[tx.category as keyof typeof incomeCategoryLabels];
  return t(category ?? transactionTypeLabels[tx.type]);
}

/** Type icon · description · time · amount. Voided rows are struck through and labelled (docs/02 §7). */
export function TransactionRow({ tx, showDate = false }: { tx: Transaction; showDate?: boolean }) {
  const { t } = useLanguage();
  const { icon: Icon, tone } = icons[tx.type];
  const voided = tx.status === "voided";
  const money = tx.type === "sale" || tx.type === "income" ? "+" : "−";
  return (
    <Link href={`/bookkeeping/${tx.id}`} className="flex min-h-16 items-center gap-3 px-4 py-3 hover:bg-sage-50">
      <span className={`flex size-10 shrink-0 items-center justify-center rounded-full ${tone}`}>
        <Icon aria-hidden className="size-5" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className={`truncate text-body ${voided ? "text-ink-muted line-through" : ""}`}>{describeTransaction(tx, t)}</span>
        <span className="text-caption text-ink-muted">
          {t(transactionTypeLabels[tx.type])}
          {" · "}
          {showDate && `${t(formatBS(tx.occurred_bs))}, `}
          {formatNepalTime(tx.occurred_at)}
          {tx.party_name && ` · ${tx.party_name}`}
          {tx.payment_method === "credit" && !voided && (
            <span className="ml-1 rounded bg-rose-100 px-1.5 font-medium text-terracotta-700">{t(labels.navBaaki)}</span>
          )}
          {voided && (
            <span className="ml-1 rounded bg-rose-100 px-1.5 font-medium text-error-600">
              {t(labels.voided)}
            </span>
          )}
        </span>
      </span>
      <span className={`tabular shrink-0 text-body font-medium ${voided ? "text-ink-muted line-through" : ""}`}>
        {money}
        {formatNPR(tx.total_amount)}
      </span>
    </Link>
  );
}
