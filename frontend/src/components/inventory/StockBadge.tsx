"use client";

import { CircleSlash, TriangleAlert } from "lucide-react";
import { useLanguage } from "@/i18n/language";
import { labels } from "@/i18n/labels";
import { fromApiQuantity } from "@/lib/quantity";
import type { Product } from "@/types/api";

/** Low / out-of-stock badge: colour + icon + word, never colour alone. */
export function StockBadge({ product }: { product: Product }) {
  const { t } = useLanguage();
  if (!product.track_stock || !product.is_active || !product.is_low_stock) return null;
  const out = fromApiQuantity(product.quantity_on_hand) <= 0n;
  const Icon = out ? CircleSlash : TriangleAlert;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-caption font-medium ${
        out ? "bg-rose-100 text-error-600" : "bg-yellow-100 text-ink"
      }`}
    >
      <Icon aria-hidden className="size-3.5" />
      <span>{t(out ? labels.outOfStock : labels.lowStock)}</span>
    </span>
  );
}
