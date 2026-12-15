"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronRight, FileText, HandCoins, PackagePlus, ReceiptText, ShoppingCart, TrendingUp, Wallet } from "lucide-react";
import { BalanceText, CustomerAvatar } from "@/components/credit/CreditBits";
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
import { bsLabelOf, nepalToday } from "@/lib/datetime";
import type { Dashboard } from "@/types/api";
import { FitAmount, ProfitCashCard } from "./ProfitCashCard";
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
  const credit = data?.credit;

  return (
    <div className="flex flex-col gap-6">
      <section aria-labelledby="greeting" className="flex items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 id="greeting" className="text-title">
            {t({ ne: "नमस्ते", en: "Hello" })}
            {firstName ? `, ${firstName}` : ""} 🙏
          </h1>
          <p className="truncate text-body text-ink-muted">{t({ ne: business.name_ne || business.name, en: business.name })}</p>
        </div>
        <p className="shrink-0 rounded-full bg-surface px-3 py-1 text-caption text-ink-muted shadow-sm">{t(bsLabelOf(nepalToday()))}</p>
      </section>

      <InstallPrompt />

      {/* Today at a glance: sales up front, expenses and money to collect below. */}
      <section aria-label={t(labels.todaysSales)} className="relative overflow-hidden rounded-card bg-gradient-to-br from-terracotta-700 to-terracotta-500 text-white shadow-md">
        <TrendingUp aria-hidden className="absolute -top-2 -right-2 size-28 text-white/10" />
        <div className="p-5 pb-4">
          <p className="text-body text-white/85">{t(labels.todaysSales)}</p>
          <p className="tabular mt-1 text-display font-medium">{money ? formatNPR(money.today.sales) : "—"}</p>
          {money && money.today.transaction_count > 0 && (
            <p className="text-caption text-white/80">
              {t({ ne: `आज ${money.today.transaction_count} कारोबार`, en: `${money.today.transaction_count} transactions today` })}
            </p>
          )}
        </div>
        <div className="grid grid-cols-2 divide-x divide-white/20 border-t border-white/20 bg-black/5">
          <div className="min-w-0 px-5 py-3">
            <p className="text-caption text-white/80">{t(labels.todaysExpenses)}</p>
            <FitAmount text={money ? formatNPR(money.today.expenses) : "—"} />
          </div>
          {isOwner ? (
            // Restocking shows here; what customers owe moves to the profit/cash card.
            <Link href="/bookkeeping" className="min-w-0 px-5 py-3 hover:bg-white/10">
              <p className="flex items-center gap-1 text-caption text-white/80">
                {t(labels.dashTodaysPurchases)}
                <ChevronRight aria-hidden className="size-3.5" />
              </p>
              <FitAmount text={money?.today.purchases ? formatNPR(money.today.purchases) : "—"} />
            </Link>
          ) : (
            <Link href="/baaki" className="px-5 py-3 hover:bg-white/10">
              <p className="flex items-center gap-1 text-caption text-white/80">
                {t(labels.toCollect)}
                <ChevronRight aria-hidden className="size-3.5" />
              </p>
              <p className="tabular text-body-lg font-medium">{credit ? formatNPR(credit.total_receivable) : "—"}</p>
            </Link>
          )}
        </div>
      </section>

      <section aria-labelledby="quick-actions">
        <h2 id="quick-actions" className="sr-only">
          {t({ ne: "छिटो काम", en: "Quick actions" })}
        </h2>
        <div className="grid grid-cols-3 gap-3">
          <QuickAction icon={ShoppingCart} label={labels.recordSale} tone="mint" onClick={() => router.push("/bookkeeping/new?type=sale")} />
          <QuickAction icon={HandCoins} label={labels.navBaaki} tone="rose" onClick={() => router.push("/baaki")} />
          <QuickAction icon={Wallet} label={labels.addExpense} tone="yellow" onClick={() => router.push("/bookkeeping/new?type=expense")} />
          <QuickAction icon={PackagePlus} label={labels.addStock} tone="peach" onClick={() => router.push("/inventory")} />
          <QuickAction icon={ReceiptText} label={labels.newBill} tone="sage" onClick={() => router.push("/bookkeeping/new?type=sale&bill=1")} />
          <QuickAction icon={FileText} label={labels.bills} tone="mint" onClick={() => router.push("/bills")} />
        </div>
      </section>

      {isOwner && money?.today_profit_cash && <ProfitCashCard today={money.today} view={money.today_profit_cash} receivable={credit?.total_receivable ?? null} />}

      {error && <Alert tone="error">{error}</Alert>}

      {credit && credit.top.length > 0 && (
        <section aria-labelledby="baaki-overview" className="overflow-hidden rounded-card bg-surface shadow-sm">
          <div className="flex items-baseline justify-between px-4 pt-4">
            <h2 id="baaki-overview">
              <LabelText label={{ ne: "धेरै बाँकी भएका", en: "Owe you most" }} size="heading" />
            </h2>
            <span className="text-caption text-ink-muted">
              {t({ ne: `${credit.customers_owing} जना`, en: `${credit.customers_owing} customers` })}
            </span>
          </div>
          <ul className="mt-2 divide-y divide-sage-300/40">
            {credit.top.map((customer) => (
              <li key={customer.id}>
                <Link href={`/baaki/${customer.id}`} className="flex min-h-16 items-center gap-3 px-4 py-2 hover:bg-sage-50">
                  <CustomerAvatar name={customer.name} />
                  <span className="min-w-0 flex-1 truncate text-body">{customer.name}</span>
                  <BalanceText balance={customer.balance} compact />
                </Link>
              </li>
            ))}
          </ul>
          <Link href="/baaki" className="flex min-h-12 items-center justify-center gap-1 border-t border-sage-300/40 text-body text-terracotta-700">
            {t(labels.viewAll)}
            <ChevronRight aria-hidden className="size-4" />
          </Link>
        </section>
      )}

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
