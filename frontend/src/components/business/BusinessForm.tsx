"use client";

import { useState, type FormEvent } from "react";
import { BedDouble, Ellipsis, ShoppingBasket, Store, UtensilsCrossed, Wrench, type LucideIcon } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/TextField";
import { businessTypeLabels, labels } from "@/i18n/labels";
import type { Business, BusinessInput, BusinessType } from "@/types/api";
import { useLanguage, type Translate } from "@/i18n/language";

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
function validate(values: Values, t: Translate): Partial<Record<keyof Values, string>> {
  const errors: Partial<Record<keyof Values, string>> = {};
  if (!values.name.trim()) errors.name = t({ ne: "नाम चाहिन्छ", en: "Name is required" });
  if (values.pan_number.trim() && !/^[0-9]{9}$/.test(values.pan_number.trim())) {
    errors.pan_number = t({ ne: "प्यान ९ अंकको हुन्छ", en: "PAN must be exactly 9 digits" });
  }
  const phoneDigits = values.phone.replace(/[\s-]/g, "");
  if (!phoneDigits) {
    errors.phone = t({ ne: "फोन नम्बर चाहिन्छ", en: "Phone number is required" });
  } else if (!/^[0-9]{10}$/.test(phoneDigits)) {
    errors.phone = t({ ne: "फोन नम्बर ठ्याक्कै १० अंकको हुनुपर्छ", en: "Phone number must be exactly 10 digits" });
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
  /** Start with "Saved" showing — for a form re-created with freshly saved data. */
  justSaved?: boolean;
}

export function BusinessForm({ business, readOnly = false, submitLabel, onSubmit, justSaved = false }: BusinessFormProps) {
  const { t } = useLanguage();
  const initial = toValues(business);
  const [values, setValues] = useState<Values>(initial);
  const [errors, setErrors] = useState<Partial<Record<keyof Values, string>>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [saved, setSaved] = useState(justSaved);
  const [saving, setSaving] = useState(false);

  const set = (key: keyof Values) => (value: string) => {
    setValues((current) => ({ ...current, [key]: value }));
    setSaved(false);
  };

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const found = validate(values, t);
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

        <div role="radiogroup" aria-label={t(labels.businessType)} className="flex flex-col gap-2">
          <p className="text-body font-medium">{t(labels.businessType)}</p>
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
                  <span className="text-body">{t(businessTypeLabels[type])}</span>
                </button>
              );
            })}
          </div>
        </div>

        <TextField
          label={labels.phone}
          type="tel"
          inputMode="numeric"
          autoComplete="tel-national"
          placeholder="98XXXXXXXX"
          value={values.phone}
          // Digits only, at most 10.
          onChange={(event) => set("phone")(event.target.value.replace(/[^0-9]/g, "").slice(0, 10))}
          error={errors.phone}
          maxLength={10}
          required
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
          hint={t({ ne: "PAN बिल बनाउन चाहिन्छ — पछि थप्न सकिन्छ", en: "Needed for PAN bills — you can add it later" })}
          maxLength={9}
          optional
        />
      </fieldset>

      {serverError && <Alert tone="error">{serverError}</Alert>}
      {saved && business && <Alert tone="success">{t({ ne: "सेभ भयो", en: "Saved" })}</Alert>}

      {!readOnly && (
        <Button type="submit" fullWidth loading={saving}>
          {t(submitLabel)}
        </Button>
      )}
    </form>
  );
}
