"use client";

import { useEffect, useRef, useState } from "react";
import { Search, UserPlus } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Sheet } from "@/components/ui/Sheet";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels } from "@/i18n/labels";
import { useLanguage } from "@/i18n/language";
import type { Customer, CustomerList } from "@/types/api";
import { CustomerAvatar, BalanceText } from "./CreditBits";
import { CustomerForm } from "./CustomerForm";

/** Bottom sheet: search the customers, pick one, or add a new one on the spot. */
export function CustomerPicker({
  open,
  onClose,
  onPick,
}: {
  open: boolean;
  onClose: () => void;
  onPick: (customer: Customer) => void;
}) {
  return (
    <Sheet open={open} onClose={onClose} title={labels.chooseCustomer}>
      {open && <CustomerSearch onPick={onPick} />}
    </Sheet>
  );
}

function CustomerSearch({ onPick }: { onPick: (customer: Customer) => void }) {
  const { t } = useLanguage();
  const api = useApi();
  const { base } = useBusiness();
  const [query, setQuery] = useState("");
  const [customers, setCustomers] = useState<Customer[] | null>(null);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(0);

  useEffect(() => {
    const request = ++latest.current;
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    const timer = setTimeout(
      () =>
        api<CustomerList>(`${base}/customers?${params}`).then(
          (list) => request === latest.current && setCustomers(list.items),
          (caught: unknown) => request === latest.current && setError(caught instanceof Error ? caught.message : String(caught)),
        ),
      query ? 250 : 0,
    );
    return () => clearTimeout(timer);
  }, [api, base, query]);

  if (adding) {
    return <CustomerForm initialName={query.trim()} onSaved={onPick} onCancel={() => setAdding(false)} />;
  }

  return (
    <div className="flex flex-col gap-3">
      <label className="relative block">
        <span className="sr-only">{t(labels.searchCustomers)}</span>
        <Search aria-hidden className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-ink-muted" />
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={t(labels.searchCustomers)}
          className="min-h-14 w-full rounded-control border-2 border-border-strong bg-surface pr-4 pl-12 text-body-lg placeholder:text-ink-muted/70"
          autoFocus
        />
      </label>
      {error && <Alert tone="error">{error}</Alert>}
      {customers === null && !error && <p className="text-body text-ink-muted">…</p>}
      {customers && customers.length > 0 && (
        <ul className="max-h-[45dvh] divide-y divide-sage-300/40 overflow-y-auto rounded-card bg-surface">
          {customers.map((customer) => (
            <li key={customer.id}>
              <button
                type="button"
                onClick={() => onPick(customer)}
                className="flex min-h-16 w-full items-center gap-3 px-4 py-2 text-left hover:bg-sage-50"
              >
                <CustomerAvatar name={customer.name} />
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate text-body">{customer.name}</span>
                  {customer.phone && <span className="tabular text-caption text-ink-muted">{customer.phone}</span>}
                </span>
                <BalanceText balance={customer.balance} compact />
              </button>
            </li>
          ))}
        </ul>
      )}
      {customers?.length === 0 && <p className="text-body text-ink-muted">{t({ ne: "केही भेटिएन।", en: "Nothing matches." })}</p>}
      <Button variant="secondary" onClick={() => setAdding(true)}>
        <UserPlus aria-hidden className="size-5" />
        {t(labels.addCustomer)}
      </Button>
    </div>
  );
}
