"use client";

import { useState, type FormEvent } from "react";
import { BedDouble, Ellipsis, ShoppingBasket, Store, UtensilsCrossed, Wrench, type LucideIcon } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/TextField";
import { businessTypeLabels, labels } from "@/i18n/labels";
import type { Business, BusinessInput, BusinessType } from "@/types/api";

const typeIcons: Record<BusinessType, LucideIcon> = {
  kirana: Store,
  grocery: ShoppingBasket,
  restaurant: UtensilsCrossed,
  hotel: BedDouble,
  service: Wrench,
  other: Ellipsis,
};

interface Values {
  name: string;
  name_ne: string;
  business_type: BusinessType;
  phone: string;
  address: string;
  pan_number: string;
}

function toValues(business?: Business): Values {
  return {
    name: business?.name ?? "",
    name_ne: business?.name_ne ?? "",
    business_type: business?.business_type ?? "kirana",
    phone: business?.phone ?? "",
    address: business?.address ?? "",
    pan_number: business?.pan_number ?? "",
  };
}

/** Same rules as the backend, checked early so users get instant feedback. */
function validate(values: Values): Partial<Record<keyof Values, string>> {
  const errors: Partial<Record<keyof Values, string>> = {};
  if (!values.name.trim()) errors.name = "नाम चाहिन्छ · Name is required";
  if (values.pan_number.trim() && !/^[0-9]{9}$/.test(values.pan_number.trim())) {
    errors.pan_number = "प्यान ९ अंकको हुन्छ · PAN must be exactly 9 digits";
  }
  const phoneDigits = values.phone.replace(/[\s-]/g, "");
  if (phoneDigits && !/^\+?[0-9]{7,15}$/.test(phoneDigits)) {
    errors.phone = "७–१५ अंकको नम्बर · 7–15 digits";
  }
  return errors;
}

/** Only fields that changed; blank optional fields become null (cleared). */
function toPayload(values: Values, initial: Values, isCreate: boolean): BusinessInput {
  const payload: BusinessInput = {};
  for (const key of Object.keys(values) as (keyof Values)[]) {
    const value = values[key].trim();
    if (!isCreate && value === initial[key].trim()) continue;
    if (isCreate && value === "") continue;
    (payload as Record<string, string | null>)[key] = value === "" ? null : value;
  }
  return payload;
}

interface BusinessFormProps {
  business?: Business;
  readOnly?: boolean;
  submitLabel: { ne: string; en: string };
  onSubmit: (payload: BusinessInput) => Promise<void>;
}

export function BusinessForm({ business, readOnly = false, submitLabel, onSubmit }: BusinessFormProps) {
  const initial = toValues(business);
  const [values, setValues] = useState<Values>(initial);
  const [errors, setErrors] = useState<Partial<Record<keyof Values, string>>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);

  const set = (key: keyof Values) => (value: string) => {
    setValues((current) => ({ ...current, [key]: value }));
    setSaved(false);
  };

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const found = validate(values);
    setErrors(found);
    setServerError(null);
    if (Object.keys(found).length > 0) return;

    const payload = toPayload(values, initial, !business);
    if (business && Object.keys(payload).length === 0) {
      setSaved(true);
      return;
    }
    setSaving(true);
    try {
      await onSubmit(payload);
      setSaved(true);
    } catch (caught) {
      setServerError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-5">
      <fieldset disabled={readOnly || saving} className="flex flex-col gap-5">
        <TextField
          label={labels.businessName}
          value={values.name}
          onChange={(event) => set("name")(event.target.value)}
          error={errors.name}
          maxLength={120}
          autoComplete="organization"
          required
        />
        <TextField
          label={labels.businessNameNe}
          value={values.name_ne}
          onChange={(event) => set("name_ne")(event.target.value)}
          lang="ne"
          maxLength={120}
          optional
        />

        <div role="radiogroup" aria-label={`${labels.businessType.ne} · ${labels.businessType.en}`} className="flex flex-col gap-2">
          <p className="flex flex-col">
            <span lang="ne" className="text-body font-medium">{labels.businessType.ne}</span>
            <span lang="en" className="text-caption text-ink-muted">{labels.businessType.en}</span>
          </p>
          <div className="grid grid-cols-2 gap-2">
            {(Object.keys(businessTypeLabels) as BusinessType[]).map((type) => {
              const Icon = typeIcons[type];
              const selected = values.business_type === type;
              return (
                <button
                  key={type}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => set("business_type")(type)}
                  className={`flex min-h-16 items-center gap-2 rounded-control border-2 px-3 text-left ${
                    selected ? "border-terracotta-700 bg-yellow-100" : "border-transparent bg-surface"
                  }`}
                >
                  <Icon aria-hidden className={`size-6 shrink-0 ${selected ? "text-terracotta-700" : "text-sage-500"}`} />
                  <span className="flex flex-col">
                    <span lang="ne" className="text-body">{businessTypeLabels[type].ne}</span>
                    <span lang="en" className="text-caption text-ink-muted">{businessTypeLabels[type].en}</span>
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <TextField
          label={labels.phone}
          type="tel"
          inputMode="tel"
          autoComplete="tel"
          value={values.phone}
          onChange={(event) => set("phone")(event.target.value)}
          error={errors.phone}
          optional
        />
        <TextField
          label={labels.address}
          value={values.address}
          onChange={(event) => set("address")(event.target.value)}
          autoComplete="street-address"
          maxLength={300}
          optional
        />
        <TextField
          label={labels.panNumber}
          inputMode="numeric"
          value={values.pan_number}
          onChange={(event) => set("pan_number")(event.target.value)}
          error={errors.pan_number}
          hint="PAN बिल बनाउन चाहिन्छ — पछि थप्न सकिन्छ · Needed for PAN bills — you can add it later"
          maxLength={9}
          optional
        />
      </fieldset>

      {serverError && <Alert tone="error">{serverError}</Alert>}
      {saved && business && <Alert tone="success">सेभ भयो · Saved</Alert>}

      {!readOnly && (
        <Button type="submit" fullWidth loading={saving}>
          {submitLabel.ne} · {submitLabel.en}
        </Button>
      )}
    </form>
  );
}
