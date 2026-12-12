"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronRight, PackagePlus, ReceiptText, ShoppingCart, Wallet } from "lucide-react";
import { useSession } from "@/components/auth/SessionProvider";
import { ProductRow } from "@/components/inventory/ProductRow";
import { Alert } from "@/components/ui/Alert";
import { BilingualText } from "@/components/ui/BilingualText";
import { QuickAction } from "@/components/ui/QuickAction";
import { StatCard } from "@/components/ui/StatCard";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels } from "@/i18n/labels";
import { formatNPR } from "@/lib/money";
import type { Dashboard } from "@/types/api";

// Sales and expense figures stay "—" until bookkeeping exists (Phase 4) —
// the dashboard never shows invented numbers.
export default function DashboardPage() {
  const { me } = useSession();
  const api = useApi();
  const router = useRouter();
  const { base, business, isOwner } = useBusiness();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const firstName = me.user.full_name?.split(" ")[0];

  useEffect(() => {
    api<Dashboard>(`${base}/dashboard`).then(setData, (caught: unknown) =>
      setError(caught instanceof Error ? caught.message : String(caught)),
    );
  }, [api, base]);

  const stock = data?.stock;

  return (
    <div className="flex flex-col gap-6">
      <section aria-labelledby="greeting">
        <h1 id="greeting" className="text-title" lang="ne">
          नमस्ते{firstName ? `, ${firstName}` : ""} 🙏
        </h1>
        <p className="text-body text-ink-muted">
          {business.name_ne ? `${business.name_ne} · ${business.name}` : business.name}
        </p>
      </section>

      <section className="grid grid-cols-2 gap-3" aria-label="Today">
        <StatCard label={labels.todaysSales} value={null} note="Phase 4" />
        <StatCard label={labels.todaysExpenses} value={null} note="Phase 4" />
      </section>

      <section aria-labelledby="quick-actions">
        <h2 id="quick-actions" className="sr-only">
          Quick actions
        </h2>
        <div className="grid grid-cols-2 gap-3">
          <QuickAction icon={ShoppingCart} label={labels.recordSale} tone="mint" disabled />
          <QuickAction icon={Wallet} label={labels.addExpense} tone="yellow" disabled />
          <QuickAction icon={PackagePlus} label={labels.addStock} tone="peach" onClick={() => router.push("/inventory")} />
          <QuickAction icon={ReceiptText} label={labels.newBill} tone="rose" disabled />
        </div>
      </section>

      {error && <Alert tone="error">{error}</Alert>}

      <section aria-labelledby="stock-overview" className="flex flex-col gap-3">
        <h2 id="stock-overview">
          <BilingualText label={labels.navStock} size="heading" />
        </h2>
        <div className="grid grid-cols-2 gap-3">
          <StatCard label={labels.products} value={stock ? String(stock.active_products) : null} />
          <StatCard
            label={labels.lowStock}
            value={stock ? String(stock.low_stock_count) : null}
            note={stock && stock.out_of_stock_count > 0 ? `${stock.out_of_stock_count} सकियो · out` : undefined}
          />
          {isOwner && (
            <div className="col-span-2">
              <StatCard
                label={labels.stockValue}
                value={stock?.stock_value ? formatNPR(stock.stock_value) : null}
                note={
                  stock && stock.unpriced_products > 0
                    ? `खरिद मूल्य नभएका ${stock.unpriced_products} सामान गनिएनन् · ${stock.unpriced_products} without a purchase price not counted`
                    : "खरिद मूल्यमा · at purchase price"
                }
              />
            </div>
          )}
        </div>

        {stock && stock.low_stock.length > 0 && (
          <div className="overflow-hidden rounded-card bg-surface">
            <ul className="divide-y divide-sage-300/40">
              {stock.low_stock.map((product) => (
                <li key={product.id}>
                  <ProductRow product={product} />
                </li>
              ))}
            </ul>
            {stock.low_stock_count > stock.low_stock.length && (
              <Link href="/inventory" className="flex min-h-12 items-center justify-center gap-1 border-t border-sage-300/40 text-body text-terracotta-700">
                <span lang="ne">{labels.viewAll.ne}</span>
                <ChevronRight aria-hidden className="size-4" />
              </Link>
            )}
          </div>
        )}
      </section>

      <section aria-labelledby="recent" className="rounded-card bg-surface p-4">
        <h2 id="recent">
          <BilingualText label={labels.recentTransactions} size="heading" />
        </h2>
        <p className="mt-3 text-body text-ink-muted">No transactions yet.</p>
      </section>
    </div>
  );
}
