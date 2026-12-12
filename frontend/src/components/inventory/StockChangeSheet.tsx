"use client";

import { useState, type FormEvent } from "react";
import { ArrowRight, TriangleAlert } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Sheet } from "@/components/ui/Sheet";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels, reasonLabels, unitLabels, type Label } from "@/i18n/labels";
import { formatQuantity } from "@/lib/money";
import { fromApiQuantity, parseMoneyInput, parseQuantityInput, toDecimalString } from "@/lib/quantity";
import type { Product, StockAction, StockChangeInput } from "@/types/api";

type Reason = NonNullable<StockChangeInput["reason"]>;

const titles: Record<StockAction, Label> = { in: labels.stockIn, out: labels.stockOut, count: labels.stockCount };
const reasons: Record<StockAction, Reason[]> = {
  in: ["purchase", "return", "opening"],
  out: ["damage", "adjustment"],
  count: [],
};

interface StockChangeSheetProps {
  product: Product;
  /** null = closed. */
  action: StockAction | null;
  onClose: () => void;
  onSaved: (product: Product, summary: string) => void;
}

export function StockChangeSheet({ product, action, onClose, onSaved }: StockChangeSheetProps) {
  return (
    <Sheet open={action !== null} onClose={onClose} title={action ? titles[action] : labels.stockIn}>
      {/* Keyed so each opening starts with a fresh form. */}
      {action && <StockChangeForm key={action} product={product} action={action} onSaved={onSaved} onCancel={onClose} />}
    </Sheet>
  );
}

function StockChangeForm({
  product,
  action,
  onSaved,
  onCancel,
}: {
  product: Product;
  action: StockAction;
  onSaved: StockChangeSheetProps["onSaved"];
  onCancel: () => void;
}) {
  const api = useApi();
  const { base } = useBusiness();
  const [quantity, setQuantity] = useState("");
  const [reason, setReason] = useState<Reason | undefined>(reasons[action][0]);
  const [unitCost, setUnitCost] = useState(action === "in" ? (product.purchase_price ?? "") : "");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const unit = unitLabels[product.unit];
  const current = fromApiQuantity(product.quantity_on_hand);
  const parsed = quantity.trim() ? parseQuantityInput(quantity) : null;
  const invalid = quantity.trim() !== "" && (parsed === null || (action !== "count" && parsed === 0n));
  const next =
    parsed === null ? null : action === "count" ? parsed : action === "in" ? current + parsed : current - parsed;
  const showCost = action === "in" && reason === "purchase";

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (parsed === null || invalid) {
      setError("मान्य परिमाण लेख्नुहोस् (जस्तै 2.5) · Enter a quantity like 2.5");
      return;
    }
    const cost = showCost && unitCost.trim() ? parseMoneyInput(unitCost) : null;
    if (showCost && unitCost.trim() && cost === null) {
      setError("मान्य रकम लेख्नुहोस् · Enter a valid cost");
      return;
    }

    setSaving(true);
    setError(null);
    try {
      const body: StockChangeInput = {
        action,
        quantity: toDecimalString(parsed),
        reason: action === "count" ? undefined : reason,
        unit_cost: cost,
        note: note.trim() || null,
      };
      const saved = await api<Product>(`${base}/products/${product.id}/stock`, { method: "POST", body });
      const now = `${formatQuantity(saved.quantity_on_hand)} ${unit.en}`;
      onSaved(
        saved,
        action === "count"
          ? `गन्ती · counted ${now}`
          : `${action === "in" ? "+" : "−"}${formatQuantity(toDecimalString(parsed))} ${unit.en} → ${now}`,
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-body">
        <span className="font-medium">{product.name_ne || product.name}</span>
        <span className="text-ink-muted">
          {" "}
          · {labels.inStock.ne}: <span className="tabular">{formatQuantity(product.quantity_on_hand)}</span> {unit.ne}
        </span>
      </p>

      <TextField
        label={action === "count" ? labels.countedQuantity : labels.quantity}
        value={quantity}
        onChange={(e) => setQuantity(e.target.value)}
        inputMode="decimal"
        placeholder={unit.en}
        error={invalid ? "मान्य परिमाण लेख्नुहोस् (जस्तै 2.5) · Enter a quantity like 2.5" : undefined}
        autoComplete="off"
        autoFocus
      />

      {reasons[action].length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1.5 flex flex-col">
            <span lang="ne" className="text-body font-medium">{labels.reason.ne}</span>
            <span className="text-caption text-ink-muted">{labels.reason.en}</span>
          </legend>
          {reasons[action].map((value) => (
            <label key={value} className="flex min-h-12 items-center gap-3 rounded-control bg-surface px-4">
              <input type="radio" name="reason" value={value} checked={reason === value}
                onChange={() => setReason(value)} className="size-5 accent-terracotta-700" />
              <span lang="ne" className="text-body">{reasonLabels[value].ne}</span>
              <span className="text-caption text-ink-muted">{reasonLabels[value].en}</span>
            </label>
          ))}
        </fieldset>
      )}

      {showCost && (
        <TextField label={labels.unitCost} value={unitCost} onChange={(e) => setUnitCost(e.target.value)}
          inputMode="decimal" placeholder="रु" optional autoComplete="off" />
      )}
      <TextField label={labels.note} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} optional autoComplete="off" />

      {/* Exactly what will be saved, before it is saved (docs/02 confirmation pattern). */}
      {next !== null && !invalid && (
        <div className="flex flex-col gap-2 rounded-control bg-surface p-4" aria-live="polite">
          <p className="tabular flex items-center gap-2 text-heading font-medium">
            {formatQuantity(product.quantity_on_hand)}
            <ArrowRight aria-hidden className="size-5 text-ink-muted" />
            <span className={next < 0n ? "text-error-600" : undefined}>{formatQuantity(toDecimalString(next))}</span>
            <span className="text-body text-ink-muted">{unit.ne}</span>
          </p>
          {next < 0n && (
            <p className="flex items-start gap-2 text-body text-error-600">
              <TriangleAlert aria-hidden className="mt-0.5 size-5 shrink-0" />
              <span>
                स्टक {formatQuantity(toDecimalString(next))} {unit.ne} हुनेछ। खरिद पछि लेख्न सक्नुहुन्छ। · Stock will go to{" "}
                {formatQuantity(toDecimalString(next))} {unit.en}. You can record the purchase later.
              </span>
            </p>
          )}
        </div>
      )}

      {error && <Alert tone="error">{error}</Alert>}

      <div className="grid grid-cols-2 gap-3">
        <Button variant="secondary" onClick={onCancel}>
          <span lang="ne">{labels.cancel.ne}</span>
        </Button>
        <Button type="submit" loading={saving} disabled={parsed === null || invalid}>
          <span lang="ne">{labels.confirm.ne}</span>
        </Button>
      </div>
    </form>
  );
}
