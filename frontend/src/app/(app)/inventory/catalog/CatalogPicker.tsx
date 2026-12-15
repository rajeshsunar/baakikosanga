"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Check, ChevronLeft, Search } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { LabelText } from "@/components/ui/LabelText";
import {
  CATALOG_CATEGORIES,
  CATALOG_ITEMS,
  matchesSearch,
  suggestedCost,
  type CatalogCategory,
  type CatalogItem,
} from "@/data/catalog";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { unitLabels } from "@/i18n/labels";
import { useLanguage } from "@/i18n/language";
import { formatNPR } from "@/lib/money";
import { normaliseDigits, parseMoneyInput, parseQuantityInput } from "@/lib/quantity";
import type { Category, Product, ProductInput } from "@/types/api";

interface Picked {
  price: string;
  cost: string;
  stock: string;
}

const norm = (value: string) => value.trim().toLowerCase();

export function CatalogPicker() {
  const { t } = useLanguage();
  const api = useApi();
  const { base, isOwner } = useBusiness();
  const [existing, setExisting] = useState<Set<string> | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState<string | null>(null);
  const [picked, setPicked] = useState<Map<string, Picked>>(new Map());
  const [saving, setSaving] = useState<{ done: number; total: number } | null>(null);
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    api<Product[]>(`${base}/products?status=all`).then(
      (products) => setExisting(new Set(products.flatMap((p) => [norm(p.name), ...(p.name_ne ? [norm(p.name_ne)] : [])]))),
      () => setExisting(new Set()),
    );
    api<Category[]>(`${base}/categories`).then(setCategories, () => setCategories([]));
  }, [api, base]);

  const isAdded = (entry: CatalogItem) => !!existing && (existing.has(norm(entry.en)) || existing.has(norm(entry.ne)));

  const visible = useMemo(
    () => CATALOG_ITEMS.filter((entry) => (!group || entry.category === group) && matchesSearch(entry, query)),
    [group, query],
  );

  const sections = useMemo(
    () =>
      CATALOG_CATEGORIES.map((category) => ({
        category,
        items: visible.filter((entry) => entry.category === category.key),
      })).filter((section) => section.items.length > 0),
    [visible],
  );

  function toggle(entry: CatalogItem) {
    setMessage(null);
    setPicked((current) => {
      const next = new Map(current);
      if (next.has(entry.id)) next.delete(entry.id);
      else next.set(entry.id, { price: String(entry.price), cost: String(suggestedCost(entry)), stock: "" });
      return next;
    });
  }

  function pickAll(items: CatalogItem[]) {
    setMessage(null);
    setPicked((current) => {
      const next = new Map(current);
      for (const entry of items) {
        if (!isAdded(entry) && !next.has(entry.id)) {
          next.set(entry.id, { price: String(entry.price), cost: String(suggestedCost(entry)), stock: "" });
        }
      }
      return next;
    });
  }

  function edit(id: string, field: keyof Picked, value: string) {
    setPicked((current) => {
      const next = new Map(current);
      const row = next.get(id);
      if (row) next.set(id, { ...row, [field]: value });
      return next;
    });
  }

  const invalid = [...picked.values()].some(
    (row) =>
      parseMoneyInput(row.price) === null ||
      (row.cost.trim() !== "" && parseMoneyInput(row.cost) === null) ||
      (row.stock.trim() !== "" && parseQuantityInput(row.stock) === null),
  );

  async function addAll() {
    if (picked.size === 0 || invalid) return;
    const chosen = CATALOG_ITEMS.filter((entry) => picked.has(entry.id));
    const shopCategories = [...categories];
    const categoryId = async (category: CatalogCategory): Promise<string | null> => {
      const found = shopCategories.find(
        (c) => norm(c.name) === norm(category.en) || (c.name_ne && norm(c.name_ne) === norm(category.ne)),
      );
      if (found) return found.id;
      try {
        const created = await api<Category>(`${base}/categories`, {
          method: "POST",
          body: { name: category.en, name_ne: category.ne },
        });
        shopCategories.push(created);
        return created.id;
      } catch {
        return null;
      }
    };

    setSaving({ done: 0, total: chosen.length });
    setMessage(null);
    const added: string[] = [];
    const failed: string[] = [];
    for (const [index, entry] of chosen.entries()) {
      const row = picked.get(entry.id)!;
      const category = CATALOG_CATEGORIES.find((c) => c.key === entry.category)!;
      const stock = normaliseDigits(row.stock) || "0";
      const hasStock = (parseQuantityInput(stock) ?? 0n) > 0n;
      const body: ProductInput = {
        name: entry.en,
        name_ne: entry.ne,
        aliases: entry.aliases ?? [],
        category_id: await categoryId(category),
        unit: entry.unit,
        selling_price: parseMoneyInput(row.price),
        purchase_price: row.cost.trim() ? parseMoneyInput(row.cost) : null,
        // Alert level only once the owner says how much they have; otherwise
        // every newly added item would show as "low stock" straight away.
        low_stock_threshold: hasStock ? String(category.lowStock) : null,
        track_stock: true,
        opening_stock: parseQuantityInput(stock) === null ? "0" : stock,
      };
      try {
        await api<Product>(`${base}/products`, { method: "POST", body });
        added.push(entry.id);
      } catch {
        failed.push(t({ ne: entry.ne, en: entry.en }));
      }
      setSaving({ done: index + 1, total: chosen.length });
    }

    setCategories(shopCategories);
    setExisting((current) => {
      const next = new Set(current);
      for (const entry of chosen.filter((e) => added.includes(e.id))) {
        next.add(norm(entry.en));
        next.add(norm(entry.ne));
      }
      return next;
    });
    setPicked((current) => {
      const next = new Map(current);
      for (const id of added) next.delete(id);
      return next;
    });
    setSaving(null);
    setMessage(
      failed.length === 0
        ? {
            tone: "success",
            text: t({ ne: `${added.length} वटा सामान थपियो।`, en: `${added.length} products added.` }),
          }
        : {
            tone: "error",
            text: t({
              ne: `${added.length} वटा थपियो। यी थपिएनन्: ${failed.join(", ")}`,
              en: `${added.length} added. These were not added: ${failed.join(", ")}`,
            }),
          },
    );
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  if (!isOwner) {
    return <Alert tone="error">{t({ ne: "मालिकले मात्र सामान थप्न सक्नुहुन्छ", en: "Only the owner can add products" })}</Alert>;
  }

  return (
    <div className="flex flex-col gap-4 pb-28">
      <Link href="/inventory" className="inline-flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
        <ChevronLeft aria-hidden className="size-5" />
        {t({ ne: "सामान", en: "Products" })}
      </Link>
      <h1>
        <LabelText label={{ ne: "तयार सूचीबाट सामान थप्नुहोस्", en: "Add from the ready list" }} size="heading" />
      </h1>
      <p className="text-body text-ink-muted">
        {t({
          ne: "आफ्नो पसलमा भएका सामानमा थिच्नुहोस्, अनि तल “थप्नुहोस्” थिच्नुहोस्। मूल्य अनुमानित हो — चाहे बदल्न सकिन्छ।",
          en: "Tap the items your shop sells, then tap “Add” below. Prices are typical — change them if yours differ.",
        })}
      </p>

      {message && <Alert tone={message.tone}>{message.text}</Alert>}
      {message?.tone === "success" && (
        <Link href="/inventory" className="self-start text-body font-medium text-terracotta-700 underline">
          {t({ ne: "मेरो सामानको सूची हेर्नुहोस्", en: "See my products" })}
        </Link>
      )}

      <label className="relative block">
        <span className="sr-only">{t({ ne: "खोज्नुहोस्", en: "Search" })}</span>
        <Search aria-hidden className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-ink-muted" />
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={t({ ne: "खोज्नुहोस्: चिनी, chini, lays…", en: "Search: sugar, chini, lays…" })}
          className="min-h-14 w-full rounded-control border-2 border-border-strong bg-surface pr-4 pl-12 text-body-lg placeholder:text-ink-muted/70"
        />
      </label>

      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" role="group" aria-label="Groups">
        <Chip active={group === null} onClick={() => setGroup(null)} label={{ ne: "सबै", en: "All" }} />
        {CATALOG_CATEGORIES.map((category) => (
          <Chip
            key={category.key}
            active={group === category.key}
            onClick={() => setGroup(group === category.key ? null : category.key)}
            label={{ ne: category.ne, en: category.en }}
          />
        ))}
      </div>

      {existing === null && <p className="text-body text-ink-muted">…</p>}

      {existing !== null && sections.length === 0 && (
        <p className="rounded-card bg-surface p-4 text-body text-ink-muted">
          {t({
            ne: "यो सूचीमा भेटिएन। माथिको “सामान थप्नुहोस्” बाट आफैँ थप्नुहोस्।",
            en: "Not in the list. Add it yourself with “Add product”.",
          })}
        </p>
      )}

      {existing !== null &&
        sections.map(({ category, items }) => {
          const addable = items.filter((entry) => !isAdded(entry) && !picked.has(entry.id));
          return (
            <section key={category.key} className="flex flex-col gap-2">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-body-lg font-semibold">{t({ ne: category.ne, en: category.en })}</h2>
                {addable.length > 1 && (
                  <button
                    type="button"
                    onClick={() => pickAll(items)}
                    className="min-h-11 rounded-control px-3 text-body font-medium text-terracotta-700"
                  >
                    {t({ ne: "सबै छान्नुहोस्", en: "Pick all" })}
                  </button>
                )}
              </div>
              <ul className="divide-y divide-sage-300/40 overflow-hidden rounded-card bg-surface">
                {items.map((entry) => (
                  <CatalogRow
                    key={entry.id}
                    entry={entry}
                    added={isAdded(entry)}
                    picked={picked.get(entry.id)}
                    onToggle={() => toggle(entry)}
                    onEdit={(field, value) => edit(entry.id, field, value)}
                  />
                ))}
              </ul>
            </section>
          );
        })}

      {picked.size > 0 && (
        <div className="sticky bottom-24 z-10 rounded-card bg-surface p-3 shadow-lg ring-1 ring-sage-300/60">
          {invalid && (
            <p className="mb-2 text-body text-error-600">
              {t({ ne: "कुनै मूल्य वा संख्या मिलेन — रातो भएको ठाउँ हेर्नुहोस्।", en: "A price or number is not valid — check the red box." })}
            </p>
          )}
          <Button fullWidth onClick={addAll} loading={saving !== null} disabled={invalid}>
            {saving
              ? t({ ne: `थप्दै… ${saving.done}/${saving.total}`, en: `Adding… ${saving.done}/${saving.total}` })
              : t({ ne: `${picked.size} वटा सामान थप्नुहोस्`, en: `Add ${picked.size} products` })}
          </Button>
        </div>
      )}
    </div>
  );
}

function CatalogRow({
  entry,
  added,
  picked,
  onToggle,
  onEdit,
}: {
  entry: CatalogItem;
  added: boolean;
  picked: Picked | undefined;
  onToggle: () => void;
  onEdit: (field: keyof Picked, value: string) => void;
}) {
  const { t, language } = useLanguage();
  const unit = t(unitLabels[entry.unit]);
  const priceText = `${formatNPR(String(entry.price))} / ${unit}`;

  return (
    <li className={picked ? "bg-mint-100/50" : ""}>
      <button
        type="button"
        onClick={onToggle}
        disabled={added}
        aria-pressed={!!picked}
        className="flex min-h-16 w-full items-center gap-3 px-4 py-2 text-left disabled:opacity-60"
      >
        <span
          aria-hidden
          className={`flex size-7 shrink-0 items-center justify-center rounded-full border-2 ${
            picked || added ? "border-sage-700 bg-sage-700 text-white" : "border-border-strong"
          }`}
        >
          {(picked || added) && <Check className="size-4" />}
        </span>
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="text-body-lg font-medium">{language === "ne" ? entry.ne : entry.en}</span>
          <span className="text-caption text-ink-muted">{language === "ne" ? entry.en : entry.ne}</span>
        </span>
        <span className="shrink-0 text-right text-caption tabular">
          {added ? t({ ne: "थपिसकियो", en: "Added" }) : priceText}
        </span>
      </button>
      {picked && (
        <div className="grid grid-cols-3 gap-2 px-4 pb-3">
          <MiniField
            label={t({ ne: "बेच्ने मूल्य", en: "Sell price" })}
            value={picked.price}
            onChange={(v) => onEdit("price", v)}
            bad={parseMoneyInput(picked.price) === null}
            mode="decimal"
          />
          <MiniField
            label={t({ ne: "किनेको मूल्य", en: "Cost" })}
            value={picked.cost}
            onChange={(v) => onEdit("cost", v)}
            bad={picked.cost.trim() !== "" && parseMoneyInput(picked.cost) === null}
            mode="decimal"
          />
          <MiniField
            label={t({ ne: `अहिले कति ${unit}?`, en: `${unit} in stock` })}
            value={picked.stock}
            onChange={(v) => onEdit("stock", v)}
            bad={picked.stock.trim() !== "" && parseQuantityInput(picked.stock) === null}
            mode="decimal"
            placeholder="0"
          />
        </div>
      )}
    </li>
  );
}

function MiniField({
  label,
  value,
  onChange,
  bad,
  mode,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  bad: boolean;
  mode: "decimal";
  placeholder?: string;
}) {
  return (
    <label className="flex min-w-0 flex-col gap-1">
      <span className="truncate text-caption text-ink-muted">{label}</span>
      <input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        inputMode={mode}
        placeholder={placeholder}
        autoComplete="off"
        aria-invalid={bad || undefined}
        className={`min-h-12 w-full min-w-0 rounded-control border-2 bg-surface px-3 text-body tabular ${
          bad ? "border-error-600" : "border-border-strong"
        }`}
      />
    </label>
  );
}
