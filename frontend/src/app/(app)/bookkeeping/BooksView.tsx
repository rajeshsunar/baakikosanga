"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowDownLeft, BookOpen, ChevronLeft, ChevronRight, Download, HandCoins, PackagePlus, ReceiptText, ShoppingCart, Wallet, type LucideIcon } from "lucide-react";
import { TransactionRow } from "@/components/bookkeeping/TransactionRow";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { LabelText } from "@/components/ui/LabelText";
import { Chip } from "@/components/ui/Chip";
import { EmptyState } from "@/components/ui/EmptyState";
import { StatCard } from "@/components/ui/StatCard";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels, type Label } from "@/i18n/labels";
import { FIRST_AD, shiftMonth, toBS, addDays } from "@/lib/bs-calendar";
import { bsLabelOf, formatAD, formatBS, formatBSMonth, nepalToday } from "@/lib/datetime";
import { formatNPR } from "@/lib/money";
import type { Summary, Transaction, TransactionPage, TransactionType } from "@/types/api";
import { useLanguage } from "@/i18n/language";

type Period = "day" | "month";
type TypeFilter = TransactionType | "all";

const PAGE = 30;

interface Loaded {
  view: string;
  summary: Summary;
  rows: Transaction[];
  cursor: string | null;
}

function NewButton({ href, icon: Icon, label, tone }: { href: string; icon: LucideIcon; label: Label; tone: string }) {
  const { t } = useLanguage();
  return (
    <Link href={href} className={`flex min-h-14 items-center gap-2 rounded-control px-3 ${tone}`}>
      <Icon aria-hidden className="size-5 shrink-0" />
      <span className="text-body leading-tight font-medium">{t(label)}</span>
    </Link>
  );
}

export function BooksView() {
  const { t, language } = useLanguage();
  const api = useApi();
  const { base, isOwner } = useBusiness();
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const today = nepalToday();
  const thisMonth = toBS(today)!;

  const [period, setPeriod] = useState<Period>("day");
  const [day, setDay] = useState(today);
  const [month, setMonth] = useState({ year: thisMonth.year, month: thisMonth.month });
  const [typeFilter, setTypeFilter] = useState<TypeFilter>("all");
  // Everything shown is tagged with the view it was loaded for, so switching
  // period or filter shows "…" instead of the previous view's numbers.
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [failure, setFailure] = useState<{ view: string; message: string } | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  const summaryPath =
    period === "day" ? `${base}/summary?period=day&date=${day}` : `${base}/summary?period=month&bs_year=${month.year}&bs_month=${month.month}`;
  const view = `${summaryPath}|${typeFilter}`;

  const fetchRows = useCallback(
    (summary: Summary, after: string | null) => {
      const params = new URLSearchParams({ from: summary.start_date, to: summary.end_date, limit: String(PAGE) });
      if (typeFilter !== "all") params.set("type", typeFilter);
      if (after) params.set("cursor", after);
      return api<TransactionPage>(`${base}/transactions?${params}`);
    },
    [api, base, typeFilter],
  );

  useEffect(() => {
    let current = true;
    api<Summary>(summaryPath)
      .then(async (summary) => {
        const page = await fetchRows(summary, null);
        if (current) setLoaded({ view, summary, rows: page.items, cursor: page.next_cursor });
      })
      .catch((caught: unknown) => {
        if (current) setFailure({ view, message: caught instanceof Error ? caught.message : String(caught) });
      });
    return () => {
      current = false;
    };
  }, [api, summaryPath, fetchRows, view]);

  /** The month's transactions as a CSV file for the accountant (owner only). */
  async function downloadCsv() {
    setExporting(true);
    setExportError(null);
    try {
      const params = new URLSearchParams({ bs_year: String(month.year), bs_month: String(month.month), lang: language });
      const blob = await api<Blob>(`${base}/transactions/export?${params}`, { responseType: "blob" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `hisab-${month.year}-${String(month.month).padStart(2, "0")}.csv`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (caught) {
      setExportError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setExporting(false);
    }
  }

  async function loadMore() {
    if (!loaded?.cursor) return;
    setLoadingMore(true);
    try {
      const page = await fetchRows(loaded.summary, loaded.cursor);
      setLoaded((prev) => (prev && prev.view === loaded.view ? { ...prev, rows: [...prev.rows, ...page.items], cursor: page.next_cursor } : prev));
    } catch (caught) {
      setFailure({ view: loaded.view, message: caught instanceof Error ? caught.message : String(caught) });
    } finally {
      setLoadingMore(false);
    }
  }

  const current = loaded?.view === view ? loaded : null;
  const error = failure?.view === view ? failure.message : null;
  const summary = current?.summary ?? null;
  const rows = current?.rows ?? null;
  const cursor = current?.cursor ?? null;

  // ── period navigation (never past today, never before the calendar) ──
  const canGoBack = period === "day" ? day > FIRST_AD : !(month.year === 2063 && month.month === 1);
  const canGoForward = period === "day" ? day < today : month.year * 12 + month.month < thisMonth.year * 12 + thisMonth.month;
  function step(by: number) {
    if (period === "day") setDay(addDays(day, by));
    else setMonth(shiftMonth(month.year, month.month, by));
  }
  const heading =
    period === "day"
      ? { main: bsLabelOf(day), sub: day === today ? `${t(labels.today)} · ${formatAD(day)}` : formatAD(day) }
      : { main: formatBSMonth(month.year, month.month), sub: summary?.period === "month" ? `${formatAD(summary.start_date)} – ${formatAD(summary.end_date)}` : "" };

  const types: { value: TypeFilter; label: Label }[] = [
    { value: "all", label: labels.filterAll },
    { value: "sale", label: labels.sales },
    { value: "expense", label: labels.expenses },
    ...(isOwner ? [{ value: "purchase" as const, label: labels.purchases }, { value: "income" as const, label: labels.otherIncome }] : []),
  ];

  const s = summary;
  const profitNote =
    s && s.unpriced_sale_lines
      ? t({
          ne: `${s.unpriced_sale_lines} बिक्रीमा खरिद मूल्य छैन — नाफा बढी देखिन सक्छ`,
          en: `${s.unpriced_sale_lines === 1 ? "1 sale line has" : `${s.unpriced_sale_lines} sale lines have`} no purchase price, so profit may be overstated`,
        })
      : t({ ne: "बिक्री − बेचेको सामानको लागत + अन्य आम्दानी − खर्च", en: "sales − cost of goods sold + other income − expenses" });
  const activeDays = s?.days?.filter((d) => d.sales !== "0.00" || d.expenses !== "0.00" || d.income !== "0.00").reverse() ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1>
        <LabelText label={labels.navHisab} size="heading" />
      </h1>

      <div className="grid grid-cols-2 gap-2">
        <NewButton href="/bookkeeping/new?type=sale" icon={ShoppingCart} label={labels.recordSale} tone="bg-mint-100 text-sage-700" />
        <NewButton href="/bookkeeping/new?type=expense" icon={Wallet} label={labels.addExpense} tone="bg-yellow-100 text-ink" />
        {isOwner && (
          <>
            <NewButton href="/bookkeeping/new?type=purchase" icon={PackagePlus} label={labels.recordPurchase} tone="bg-peach-100 text-ink" />
            <NewButton href="/bookkeeping/new?type=income" icon={ArrowDownLeft} label={labels.addIncome} tone="bg-surface text-ink" />
          </>
        )}
        <NewButton href="/bills" icon={ReceiptText} label={labels.bills} tone="bg-rose-100 text-terracotta-700" />
        <NewButton href="/baaki" icon={HandCoins} label={labels.navBaaki} tone="bg-surface text-terracotta-700" />
      </div>

      <div className="flex gap-2" role="group" aria-label="Period">
        <Chip active={period === "day"} onClick={() => setPeriod("day")} label={labels.day} />
        <Chip active={period === "month"} onClick={() => setPeriod("month")} label={labels.month} />
      </div>

      <div className="flex items-center justify-between gap-2 rounded-card bg-surface p-2">
        <button type="button" onClick={() => step(-1)} disabled={!canGoBack}
          className="flex size-12 items-center justify-center rounded-full hover:bg-sage-50 disabled:opacity-30">
          <ChevronLeft aria-hidden className="size-6" />
          <span className="sr-only">{t({ ne: "अघिल्लो", en: "Previous" })}</span>
        </button>
        <p className="flex flex-col items-center text-center">
          <span className="text-heading font-medium">{t(heading.main)}</span>
          <span className="text-caption text-ink-muted">{heading.sub}</span>
        </p>
        <button type="button" onClick={() => step(1)} disabled={!canGoForward}
          className="flex size-12 items-center justify-center rounded-full hover:bg-sage-50 disabled:opacity-30">
          <ChevronRight aria-hidden className="size-6" />
          <span className="sr-only">{t({ ne: "पछिल्लो", en: "Next" })}</span>
        </button>
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      <section className="grid grid-cols-2 gap-3" aria-label="Totals">
        <StatCard label={labels.sales} value={s ? formatNPR(s.sales) : null} />
        <StatCard label={labels.expenses} value={s ? formatNPR(s.expenses) : null} />
        {isOwner ? (
          <>
            <div className="col-span-2">
              <StatCard label={labels.profit} value={s?.profit ? formatNPR(s.profit) : null} note={profitNote} />
            </div>
            <StatCard label={labels.purchases} value={s?.purchases ? formatNPR(s.purchases) : null} note={t({ ne: "स्टकमा गयो", en: "went into stock" })} />
            <StatCard label={labels.otherIncome} value={s ? formatNPR(s.income) : null} />
          </>
        ) : (
          s && s.income !== "0.00" && <StatCard label={labels.otherIncome} value={formatNPR(s.income)} />
        )}
      </section>

      {isOwner && period === "month" && (
        <div className="flex flex-col gap-2">
          <Button variant="secondary" onClick={() => void downloadCsv()} loading={exporting}>
            <Download aria-hidden className="size-5" />
            {t(labels.downloadCsv)}
          </Button>
          <p className="text-caption text-ink-muted">{t(labels.downloadCsvNote)}</p>
          {exportError && <Alert tone="error">{exportError}</Alert>}
        </div>
      )}

      {period === "month" && activeDays.length > 0 && (
        <section className="rounded-card bg-surface" aria-labelledby="daily">
          <h2 id="daily" className="px-4 pt-4">
            <LabelText label={labels.daily} size="caption" />
          </h2>
          <ul className="divide-y divide-sage-300/40">
            {activeDays.map((d) => (
              <li key={d.date}>
                <button type="button" onClick={() => { setPeriod("day"); setDay(d.date); }}
                  className="flex min-h-12 w-full items-center justify-between gap-3 px-4 py-2 text-left hover:bg-sage-50">
                  <span className="text-body">{t(formatBS(d.bs_date))}</span>
                  <span className="tabular flex flex-col items-end text-caption">
                    <span className="text-body">{formatNPR(d.sales)}</span>
                    {d.expenses !== "0.00" && <span className="text-ink-muted">{t(labels.expenses)} {formatNPR(d.expenses)}</span>}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="flex flex-col gap-3" aria-labelledby="tx-list">
        <h2 id="tx-list">
          <LabelText label={labels.transactions} size="caption" />
        </h2>
        <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" role="group" aria-label="Type">
          {types.map((t) => (
            <Chip key={t.value} active={typeFilter === t.value} onClick={() => setTypeFilter(t.value)} label={t.label} />
          ))}
        </div>
        {rows === null && !error && <p className="text-body text-ink-muted">…</p>}
        {rows?.length === 0 && (
          <EmptyState icon={BookOpen} title={labels.noTransactions}
            description={t({ ne: "माथिका बटनबाट बिक्री वा खर्च लेख्नुहोस्।", en: "Record a sale or expense with the buttons above." })} />
        )}
        {rows && rows.length > 0 && (
          <ul className="divide-y divide-sage-300/40 overflow-hidden rounded-card bg-surface">
            {rows.map((tx) => (
              <li key={tx.id}>
                <TransactionRow tx={tx} showDate={period === "month"} />
              </li>
            ))}
          </ul>
        )}
        {cursor && (
          <button type="button" onClick={() => void loadMore()} disabled={loadingMore}
            className="min-h-12 rounded-control text-body text-terracotta-700 hover:bg-sage-50 disabled:opacity-60">
            {t(labels.loadMore)}
          </button>
        )}
      </section>
    </div>
  );
}
