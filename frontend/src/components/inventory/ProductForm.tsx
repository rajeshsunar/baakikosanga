"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { SelectField } from "@/components/ui/SelectField";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels, unitLabels } from "@/i18n/labels";
import { ApiError } from "@/lib/api";
import { formatQuantity } from "@/lib/money";
import { parseMoneyInput, parseQuantityInput, toDecimalString } from "@/lib/quantity";
import type { Category, Product, ProductInput, Unit } from "@/types/api";
import { localName, useLanguage, type Translate } from "@/i18n/language";

const NEW_CATEGORY = "__new__";
const units = Object.keys(unitLabels) as Unit[];

interface ProductFormProps {
  /** Omit to create a new product. */
  product?: Product;
  onSaved: (product: Product) => void;
}

function errorMessage(caught: unknown, t: Translate): string {
  if (caught instanceof ApiError && caught.code === "duplicate_name") {
    return t({ ne: "यही नामको सामान पहिले नै छ।", en: "A product with this name already exists." });
  }
  return caught instanceof Error ? caught.message : String(caught);
}

export function ProductForm({ product, onSaved }: ProductFormProps) {
  const { t } = useLanguage();
  const api = useApi();
  const { base, business } = useBusiness();
  const editing = Boolean(product);

  const [categories, setCategories] = useState<Category[]>([]);
  const [name, setName] = useState(product?.name ?? "");
  const [nameNe, setNameNe] = useState(product?.name_ne ?? "");
  const [aliases, setAliases] = useState(product?.aliases.join(", ") ?? "");
  const [categoryId, setCategoryId] = useState(product?.category_id ?? "");
  const [newCategory, setNewCategory] = useState("");
  const [unit, setUnit] = useState<Unit>(product?.unit ?? "pcs");
  const [sellingPrice, setSellingPrice] = useState(product?.selling_price ?? "");
  const [purchasePrice, setPurchasePrice] = useState(product?.purchase_price ?? "");
  const [threshold, setThreshold] = useState(product?.low_stock_threshold ?? "");
  const [trackStock, setTrackStock] = useState(product?.track_stock ?? true);
  const [openingStock, setOpeningStock] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api<Category[]>(`${base}/categories`).then(setCategories, () => setCategories([]));
  }, [api, base]);

  function validate(): { body: ProductInput; problems: Record<string, string> } {
    const problems: Record<string, string> = {};
    const money = (value: string, key: string) => {
      if (!value.trim()) return null;
      const parsed = parseMoneyInput(value);
      if (parsed === null) problems[key] = t({ ne: "मान्य रकम लेख्नुहोस् (जस्तै 150 वा 150.50)", en: "Enter an amount like 150 or 150.50" });
      return parsed;
    };
    const quantity = (value: string, key: string) => {
      if (!value.trim()) return null;
      const parsed = parseQuantityInput(value);
      if (parsed === null) problems[key] = t({ ne: "मान्य परिमाण लेख्नुहोस् (जस्तै 2.5)", en: "Enter a quantity like 2.5" });
      return parsed === null ? null : toDecimalString(parsed);
    };

    if (!name.trim()) problems.name = t({ ne: "नाम चाहिन्छ", en: "Name is required" });
    if (categoryId === NEW_CATEGORY && !newCategory.trim()) problems.newCategory = t({ ne: "समूहको नाम लेख्नुहोस्", en: "Enter a name" });

    const body: ProductInput = {
      name: name.trim(),
      name_ne: nameNe.trim() || null,
      aliases: aliases.split(/[,،\n]/).map((alias) => alias.trim()).filter(Boolean),
      unit,
      selling_price: money(sellingPrice, "sellingPrice"),
      purchase_price: money(purchasePrice, "purchasePrice"),
      track_stock: trackStock,
      low_stock_threshold: trackStock ? quantity(threshold, "threshold") : null,
    };
    if (!editing && trackStock) {
      const opening = quantity(openingStock, "openingStock");
      if (opening) body.opening_stock = opening;
    }
    return { body, problems };
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    const { body, problems } = validate();
    setErrors(problems);
    if (Object.keys(problems).length > 0) return;

    setSaving(true);
    try {
      if (categoryId === NEW_CATEGORY) {
        const created = await api<Category>(`${base}/categories`, { method: "POST", body: { name: newCategory.trim() } });
        setCategories((current) => [...current, created]);
        setCategoryId(created.id);
        body.category_id = created.id;
      } else {
        body.category_id = categoryId || null;
      }
      const saved = editing
        ? await api<Product>(`${base}/products/${product!.id}`, { method: "PATCH", body })
        : await api<Product>(`${base}/products`, { method: "POST", body });
      onSaved(saved);
    } catch (caught) {
      setFormError(errorMessage(caught, t));
    } finally {
      setSaving(false);
    }
  }

  const unitName = unitLabels[unit];

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-5">
      <TextField label={labels.productName} value={name} onChange={(e) => setName(e.target.value)} error={errors.name}
        maxLength={120} autoComplete="off" required />
      <TextField label={labels.productNameNe} value={nameNe} onChange={(e) => setNameNe(e.target.value)}
        maxLength={120} autoComplete="off" optional />
      <TextField label={labels.aliases} value={aliases} onChange={(e) => setAliases(e.target.value)} optional
        autoComplete="off" hint={t({ ne: "अल्पविरामले छुट्याउनुहोस्, जस्तै: कोक, coke", en: "Separate with commas — helps the assistant recognise spoken names" })} />

      <SelectField label={labels.category} value={categoryId} onChange={(e) => setCategoryId(e.target.value)} optional>
        <option value="">— {t({ ne: "कुनै पनि होइन", en: "None" })} —</option>
        {categories.map((category) => (
          <option key={category.id} value={category.id}>
            {t(localName(category))}
          </option>
        ))}
        <option value={NEW_CATEGORY}>+ {t({ ne: "नयाँ समूह", en: "New category" })}</option>
      </SelectField>
      {categoryId === NEW_CATEGORY && (
        <TextField label={labels.newCategory} value={newCategory} onChange={(e) => setNewCategory(e.target.value)}
          error={errors.newCategory} maxLength={60} autoComplete="off" />
      )}

      <SelectField label={labels.unit} value={unit} onChange={(e) => setUnit(e.target.value as Unit)}>
        {units.map((value) => (
          <option key={value} value={value}>
            {t(unitLabels[value])}
          </option>
        ))}
      </SelectField>

      <div className="grid grid-cols-2 gap-3">
        <TextField label={labels.sellingPrice} value={sellingPrice} onChange={(e) => setSellingPrice(e.target.value)}
          error={errors.sellingPrice} inputMode="decimal" placeholder="रु" optional autoComplete="off" />
        <TextField label={labels.purchasePrice} value={purchasePrice} onChange={(e) => setPurchasePrice(e.target.value)}
          error={errors.purchasePrice} inputMode="decimal" placeholder="रु" optional autoComplete="off" />
      </div>

      <label className="flex min-h-14 items-center gap-3 rounded-control bg-surface px-4">
        <input type="checkbox" checked={trackStock} onChange={(e) => setTrackStock(e.target.checked)} className="size-6 accent-terracotta-700" />
        <span className="flex flex-col">
          <span className="text-body font-medium">{t(labels.trackStock)}</span>
          <span className="text-caption text-ink-muted">
            {t({ ne: "सेवा वा खानाको परिकारका लागि बन्द गर्नुहोस्", en: "Turn off for services and dishes" })}
          </span>
        </span>
      </label>

      {trackStock && (
        <div className="grid grid-cols-2 gap-3">
          {!editing && (
            <TextField label={labels.openingStock} value={openingStock} onChange={(e) => setOpeningStock(e.target.value)}
              error={errors.openingStock} inputMode="decimal" placeholder={`0 ${t(unitName)}`} optional autoComplete="off" />
          )}
          <TextField label={labels.lowStockAlert} value={threshold} onChange={(e) => setThreshold(e.target.value)}
            error={errors.threshold} inputMode="decimal" optional autoComplete="off"
            placeholder={`${formatQuantity(business.default_low_stock_threshold)} ${t(unitName)}`}
            hint={threshold ? undefined : t({ ne: "खाली छोडे व्यवसायको सामान्य सीमा", en: "Blank = business default" })} />
        </div>
      )}

      {formError && <Alert tone="error">{formError}</Alert>}

      <Button type="submit" loading={saving} fullWidth>
        {t(labels.save)}
      </Button>
    </form>
  );
}
