"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Package, Plus, Search } from "lucide-react";
import { ProductRow } from "@/components/inventory/ProductRow";
import { Alert } from "@/components/ui/Alert";
import { BilingualText } from "@/components/ui/BilingualText";
import { EmptyState } from "@/components/ui/EmptyState";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels, type Label } from "@/i18n/labels";
import type { Category, Product } from "@/types/api";

type Filter = "all" | "low" | "inactive";

const filters: { value: Filter; label: Label }[] = [
  { value: "all", label: labels.filterAll },
  { value: "low", label: labels.filterLow },
  { value: "inactive", label: labels.filterInactive },
];

function Chip({ active, onClick, label }: { active: boolean; onClick: () => void; label: Label | string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`min-h-11 shrink-0 rounded-full border-2 px-4 text-body ${
        active ? "border-terracotta-700 bg-terracotta-700 text-white" : "border-border-strong bg-surface text-ink"
      }`}
    >
      {typeof label === "string" ? label : <span lang="ne">{label.ne}</span>}
    </button>
  );
}

export function InventoryList() {
  const api = useApi();
  const { base, isOwner } = useBusiness();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [categoryId, setCategoryId] = useState<string | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [products, setProducts] = useState<Product[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(0);

  useEffect(() => {
    api<Category[]>(`${base}/categories`).then(setCategories, () => setCategories([]));
  }, [api, base]);

  useEffect(() => {
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    if (filter === "low") params.set("low_stock", "true");
    if (filter === "inactive") params.set("status", "inactive");
    if (categoryId) params.set("category_id", categoryId);

    const request = ++latest.current;
    // Short pause while typing so each keystroke isn't a request.
    const timer = setTimeout(
      () => {
        api<Product[]>(`${base}/products?${params}`).then(
          (rows) => {
            if (request !== latest.current) return; // a newer search finished first
            setProducts(rows);
            setError(null);
          },
          (caught: unknown) => {
            if (request === latest.current) setError(caught instanceof Error ? caught.message : String(caught));
          },
        );
      },
      query ? 250 : 0,
    );
    return () => clearTimeout(timer);
  }, [api, base, query, filter, categoryId]);

  const unfiltered = !query.trim() && filter === "all" && !categoryId;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <h1>
          <BilingualText label={labels.products} size="heading" />
        </h1>
        {isOwner && (
          <Link
            href="/inventory/new"
            className="inline-flex min-h-12 items-center gap-2 rounded-control bg-terracotta-700 px-4 text-body font-medium text-white"
          >
            <Plus aria-hidden className="size-5" />
            <span lang="ne">{labels.addProduct.ne}</span>
          </Link>
        )}
      </div>

      <label className="relative block">
        <span className="sr-only">
          {labels.searchProducts.ne} · {labels.searchProducts.en}
        </span>
        <Search aria-hidden className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-ink-muted" />
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={`${labels.searchProducts.ne} · ${labels.searchProducts.en}`}
          className="min-h-14 w-full rounded-control border-2 border-border-strong bg-surface pr-4 pl-12 text-body-lg placeholder:text-ink-muted/70"
        />
      </label>

      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" role="group" aria-label="Filter">
        {filters.map((item) => (
          <Chip key={item.value} active={filter === item.value} onClick={() => setFilter(item.value)} label={item.label} />
        ))}
        {categories.map((category) => (
          <Chip
            key={category.id}
            active={categoryId === category.id}
            onClick={() => setCategoryId(categoryId === category.id ? null : category.id)}
            label={category.name_ne || category.name}
          />
        ))}
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      {products === null && !error && <p className="text-body text-ink-muted">…</p>}

      {products?.length === 0 &&
        (unfiltered ? (
          <EmptyState
            icon={Package}
            title={labels.addProduct}
            description={
              isOwner
                ? "पहिलो सामान थप्नुहोस्। · Add your first product to start tracking stock."
                : "मालिकले सामान थपेपछि यहाँ देखिन्छ। · Products appear here once the owner adds them."
            }
          />
        ) : (
          <p className="rounded-card bg-surface p-4 text-body text-ink-muted">
            केही भेटिएन। · Nothing matches.
          </p>
        ))}

      {products && products.length > 0 && (
        <ul className="divide-y divide-sage-300/40 overflow-hidden rounded-card bg-surface">
          {products.map((product) => (
            <li key={product.id}>
              <ProductRow product={product} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
