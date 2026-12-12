"use client";

import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { localName, useLanguage } from "@/i18n/language";
import { labels, unitLabels } from "@/i18n/labels";
import { formatNPR, formatQuantity } from "@/lib/money";
import type { Product } from "@/types/api";
import { StockBadge } from "./StockBadge";

/** Name · unit · on-hand quantity · low-stock badge (docs/02 §9). */
export function ProductRow({ product }: { product: Product }) {
  const { t } = useLanguage();
  const unit = unitLabels[product.unit];
  return (
    <Link
      href={`/inventory/${product.id}`}
      className={`flex min-h-16 items-center gap-3 px-4 py-3 hover:bg-sage-50 ${product.is_active ? "" : "opacity-60"}`}
    >
      <div className="min-w-0 flex-1">
        <p className="truncate text-body-lg font-medium">{t(localName(product))}</p>
        <p className="truncate text-caption text-ink-muted">
          {[
            product.selling_price ? `${formatNPR(product.selling_price)} / ${t(unit)}` : null,
            product.is_active ? null : t(labels.filterInactive),
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1">
        {product.track_stock ? (
          <p className="tabular text-body-lg font-medium">
            {formatQuantity(product.quantity_on_hand)} <span className="text-caption text-ink-muted">{t(unit)}</span>
          </p>
        ) : (
          <p className="text-caption text-ink-muted">—</p>
        )}
        <StockBadge product={product} />
      </div>
      <ChevronRight aria-hidden className="size-5 shrink-0 text-ink-muted" />
    </Link>
  );
}
