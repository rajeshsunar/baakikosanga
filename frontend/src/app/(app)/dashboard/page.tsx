"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronRight, PackagePlus, ReceiptText, ShoppingCart, Wallet } from "lucide-react";
import { useSession } from "@/components/auth/SessionProvider";
import { TransactionRow } from "@/components/bookkeeping/TransactionRow";
import { ProductRow } from "@/components/inventory/ProductRow";
import { InstallPrompt } from "@/components/pwa/InstallPrompt";
import { Alert } from "@/components/ui/Alert";
import { LabelText } from "@/components/ui/LabelText";
import { QuickAction } from "@/components/ui/QuickAction";
import { StatCard } from "@/components/ui/StatCard";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels } from "@/i18n/labels";
import { formatNPR } from "@/lib/money";
import type { Dashboard } from "@/types/api";
import { useLanguage } from "@/i18n/language";

// Today = the current day in Nepal time. Figures show "—" until loaded —
// the dashboard never shows invented numbers.
export default function DashboardPage() {
  const { t } = useLanguage();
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
  const money = data?.money;

  return (
    <div className="flex flex-col gap-6">
      <section aria-labelledby="greeting">
        <h1 id="greeting" className="text-title">
          {t({ ne: "नमस्ते", en: "Hello" })}
          {firstName ? `, ${firstName}` : ""} 🙏
        </h1>
        <p className="text-body text-ink-muted">{t({ ne: business.name_ne || business.name, en: business.name })}</p>
      </section>

      <InstallPrompt />

      <section className="grid grid-cols-2 gap-3" aria-label="Today">
        <StatCard label={labels.todaysSales} value={money ? formatNPR(money.today.sales) : null} />
        <StatCard label={labels.todaysExpenses} value={money ? formatNPR(money.today.expenses) : null} />
      </section>

      <section aria-labelledby="quick-actions">
        <h2 id="quick-actions" className="sr-only">
          Quick actions
        </h2>
        <div className="grid grid-cols-2 gap-3">
          <QuickAction icon={ShoppingCart} label={labels.recordSale} tone="mint" onClick={() => router.push("/bookkeeping/new?type=sale")} />
          <QuickAction icon={Wallet} label={labels.addExpense} tone="yellow" onClick={() => router.push("/bookkeeping/new?type=expense")} />
          <QuickAction icon={PackagePlus} label={labels.addStock} tone="peach" onClick={() => router.push("/inventory")} />
          <QuickAction icon={ReceiptText} label={labels.newBill} tone="rose" onClick={() => router.push("/bookkeeping/new?type=sale&bill=1")} />
        </div>
      </section>

      {error && <Alert tone="error">{error}</Alert>}

      <section aria-labelledby="stock-overview" className="flex flex-col gap-3">
        <h2 id="stock-overview">
          <LabelText label={labels.navStock} size="heading" />
        </h2>
        <div className="grid grid-cols-2 gap-3">
          <StatCard label={labels.products} value={stock ? String(stock.active_products) : null} />
          <StatCard
            label={labels.lowStock}
            value={stock ? String(stock.low_stock_count) : null}
            note={stock && stock.out_of_stock_count > 0 ? t({ ne: `${stock.out_of_stock_count} सकियो`, en: `${stock.out_of_stock_count} out of stock` }) : undefined}
          />
          {isOwner && (
            <div className="col-span-2">
              <StatCard
                label={labels.stockValue}
                value={stock?.stock_value ? formatNPR(stock.stock_value) : null}
                note={
                  stock && stock.unpriced_products > 0
                    ? t({
                        ne: `खरिद मूल्य नभएका ${stock.unpriced_products} सामान गनिएनन्`,
                        en: `${stock.unpriced_products} without a purchase price not counted`,
                      })
                    : t({ ne: "खरिद मूल्यमा", en: "at purchase price" })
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
                {t(labels.viewAll)}
                <ChevronRight aria-hidden className="size-4" />
              </Link>
            )}
          </div>
        )}
      </section>

      <section aria-labelledby="recent" className="overflow-hidden rounded-card bg-surface">
        <h2 id="recent" className="px-4 pt-4">
          <LabelText label={labels.recentTransactions} size="heading" />
        </h2>
        {money && money.recent.length === 0 && (
          <p className="p-4 text-body text-ink-muted">{t({ ne: "अहिलेसम्म कुनै कारोबार छैन।", en: "No transactions yet." })}</p>
        )}
        {money && money.recent.length > 0 && (
          <>
            <ul className="mt-2 divide-y divide-sage-300/40">
              {money.recent.map((tx) => (
                <li key={tx.id}>
                  <TransactionRow tx={tx} showDate />
                </li>
              ))}
            </ul>
            <Link href="/bookkeeping" className="flex min-h-12 items-center justify-center gap-1 border-t border-sage-300/40 text-body text-terracotta-700">
              {t(labels.viewAll)}
              <ChevronRight aria-hidden className="size-4" />
            </Link>
          </>
        )}
        {!money && <p className="p-4 text-body text-ink-muted">…</p>}
      </section>
    </div>
  );
}
