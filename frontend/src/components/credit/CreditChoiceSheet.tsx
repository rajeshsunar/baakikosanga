"use client";

import Link from "next/link";
import { ChevronRight, PencilLine, ShoppingCart, type LucideIcon } from "lucide-react";
import { Sheet } from "@/components/ui/Sheet";
import { labels, type Label } from "@/i18n/labels";
import { useLanguage } from "@/i18n/language";

const optionClass = "flex min-h-20 w-full items-center gap-4 rounded-control bg-surface p-4 text-left shadow-sm hover:bg-sage-50";

function OptionBody({ icon: Icon, tone, title, note }: { icon: LucideIcon; tone: string; title: Label; note: Label }) {
  const { t } = useLanguage();
  return (
    <>
      <span className={`flex size-12 shrink-0 items-center justify-center rounded-full ${tone}`}>
        <Icon aria-hidden className="size-6" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="text-body-lg font-medium">{t(title)}</span>
        <span className="text-caption text-ink-muted">{t(note)}</span>
      </span>
      <ChevronRight aria-hidden className="size-5 shrink-0 text-ink-muted" />
    </>
  );
}

/**
 * "Write credit": goods picked from stock (a credit sale — stock goes down),
 * or just an amount with a note. `customer` null = closed.
 */
export function CreditChoiceSheet({
  customer,
  onClose,
  onAmountOnly,
}: {
  customer: { id: string; name: string } | null;
  onClose: () => void;
  onAmountOnly: (customerId: string) => void;
}) {
  return (
    <Sheet open={customer !== null} onClose={onClose} title={labels.creditChoiceTitle}>
      {customer && (
        <div className="flex flex-col gap-3">
          <p className="truncate text-body text-ink-muted">{customer.name}</p>
          <Link href={`/bookkeeping/new?type=sale&credit=${customer.id}`} className={optionClass}>
            <OptionBody icon={ShoppingCart} tone="bg-mint-100 text-sage-700" title={labels.creditChoiceStock} note={labels.creditChoiceStockNote} />
          </Link>
          <button type="button" onClick={() => onAmountOnly(customer.id)} className={optionClass}>
            <OptionBody icon={PencilLine} tone="bg-rose-100 text-terracotta-700" title={labels.creditChoiceAmount} note={labels.creditChoiceAmountNote} />
          </button>
        </div>
      )}
    </Sheet>
  );
}
