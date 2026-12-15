"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowDownLeft, ArrowUpRight, HandCoins, Search, UserPlus } from "lucide-react";
import { BalanceText, CustomerAvatar } from "@/components/credit/CreditBits";
import { CreditChoiceSheet } from "@/components/credit/CreditChoiceSheet";
import { CustomerForm } from "@/components/credit/CustomerForm";
import { CustomerPicker } from "@/components/credit/CustomerPicker";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { LabelText } from "@/components/ui/LabelText";
import { Sheet } from "@/components/ui/Sheet";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels } from "@/i18n/labels";
import { useLanguage } from "@/i18n/language";
import { bsLabelOf, nepalDateOf } from "@/lib/datetime";
import { formatNPR } from "@/lib/money";
import type { CreditKind, Customer, CustomerList } from "@/types/api";

/** The credit book: who owes how much, most first. */
export function BaakiList() {
  const { t } = useLanguage();
  const api = useApi();
  const router = useRouter();
  const { base } = useBusiness();
  const [query, setQuery] = useState("");
  const [data, setData] = useState<CustomerList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  // "Write credit" / "Got paid": pick the customer, then their form opens.
  const [picking, setPicking] = useState<CreditKind | null>(null);
  const [choosingFor, setChoosingFor] = useState<Customer | null>(null);
  const latest = useRef(0);

  useEffect(() => {
    const request = ++latest.current;
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    const timer = setTimeout(
      () =>
        api<CustomerList>(`${base}/customers?${params}`).then(
          (list) => request === latest.current && setData(list),
          (caught: unknown) => request === latest.current && setError(caught instanceof Error ? caught.message : String(caught)),
        ),
      query ? 250 : 0,
    );
    return () => clearTimeout(timer);
  }, [api, base, query]);

  return (
    <div className="flex flex-col gap-5">
      <section className="relative overflow-hidden rounded-card bg-gradient-to-br from-terracotta-700 to-terracotta-500 p-5 text-white shadow-md">
        <HandCoins aria-hidden className="absolute -right-3 -bottom-4 size-28 text-white/10" />
        <h1 className="text-body text-white/85">{t(labels.toCollect)}</h1>
        <p className="tabular mt-1 text-display font-medium">{data ? formatNPR(data.total_receivable) : "—"}</p>
        <p className="mt-1 text-caption text-white/85">
          {data &&
            t({
              ne: `${data.customers_owing} जना ग्राहकबाट`,
              en: `from ${data.customers_owing} customer${data.customers_owing === 1 ? "" : "s"}`,
            })}
        </p>
      </section>

      <div className="grid grid-cols-2 gap-3">
        <Button variant="secondary" onClick={() => setPicking("given")}>
          <ArrowUpRight aria-hidden className="size-5 text-terracotta-700" />
          {t({ ne: "उधारो लेख्नुहोस्", en: "Write credit" })}
        </Button>
        <Button onClick={() => setPicking("received")}>
          <ArrowDownLeft aria-hidden className="size-5" />
          {t(labels.paymentReceived)}
        </Button>
      </div>

      <div className="flex gap-3">
        <label className="relative block flex-1">
          <span className="sr-only">{t(labels.searchCustomers)}</span>
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-ink-muted" />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t(labels.searchCustomers)}
            className="min-h-14 w-full rounded-control border-2 border-border-strong bg-surface pr-4 pl-12 text-body-lg placeholder:text-ink-muted/70"
          />
        </label>
        <Button onClick={() => setAdding(true)} className="px-4" aria-label={t(labels.addCustomer)}>
          <UserPlus aria-hidden className="size-6" />
        </Button>
      </div>

      {error && <Alert tone="error">{error}</Alert>}
      {!data && !error && <p className="text-body text-ink-muted">…</p>}

      {data && data.items.length === 0 && !query && (
        <EmptyState
          icon={HandCoins}
          title={{ ne: "उधारोको हिसाब यहाँ राख्नुहोस्", en: "Keep your credit book here" }}
          description={{
            ne: "ग्राहक थप्नुहोस्, उधारो र भुक्तानी लेख्नुहोस् — कसको कति बाँकी छ, सधैं थाहा हुन्छ।",
            en: "Add a customer, then record credit and payments — always know who owes what.",
          }}
        />
      )}
      {data && data.items.length === 0 && query && (
        <p className="text-body text-ink-muted">{t({ ne: "केही भेटिएन।", en: "Nothing matches." })}</p>
      )}

      {data && data.items.length > 0 && (
        <section aria-labelledby="customers-heading" className="overflow-hidden rounded-card bg-surface shadow-sm">
          <h2 id="customers-heading" className="px-4 pt-4">
            <LabelText label={labels.customers} size="heading" />
          </h2>
          <ul className="mt-2 divide-y divide-sage-300/40">
            {data.items.map((customer) => (
              <li key={customer.id}>
                <Link href={`/baaki/${customer.id}`} className="flex min-h-18 items-center gap-3 px-4 py-3 hover:bg-sage-50">
                  <CustomerAvatar name={customer.name} />
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="truncate text-body font-medium">{customer.name}</span>
                    <span className="truncate text-caption text-ink-muted">
                      {customer.last_entry_at
                        ? t(bsLabelOf(nepalDateOf(customer.last_entry_at)))
                        : customer.phone ?? t({ ne: "कारोबार छैन", en: "No entries yet" })}
                    </span>
                  </span>
                  <BalanceText balance={customer.balance} />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <CustomerPicker
        open={picking !== null}
        onClose={() => setPicking(null)}
        onPick={(customer) => {
          if (picking === "given") {
            // Credit: goods from stock, or just an amount — the shopkeeper chooses.
            setPicking(null);
            setChoosingFor(customer);
          } else {
            router.push(`/baaki/${customer.id}?add=${picking}`);
          }
        }}
      />

      <CreditChoiceSheet
        customer={choosingFor}
        onClose={() => setChoosingFor(null)}
        onAmountOnly={(customerId) => router.push(`/baaki/${customerId}?add=given`)}
      />

      <Sheet open={adding} onClose={() => setAdding(false)} title={labels.addCustomer}>
        {adding && (
          <CustomerForm
            initialName={query.trim()}
            onSaved={(saved) => router.push(`/baaki/${saved.id}`)}
            onCancel={() => setAdding(false)}
          />
        )}
      </Sheet>
    </div>
  );
}
