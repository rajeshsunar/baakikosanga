"use client";

import { TextField } from "@/components/ui/TextField";
import { useLanguage } from "@/i18n/language";
import { labels, type Label } from "@/i18n/labels";

export interface CustomerValues {
  name: string;
  pan: string;
  address: string;
  phone: string;
}

const PAN_ERROR: Label = { ne: "प्यान नं. ९ अङ्कको हुन्छ", en: "A PAN has 9 digits" };
const PHONE_ERROR: Label = { ne: "मान्य फोन नम्बर लेख्नुहोस्", en: "Enter a valid phone number" };

export const cleanPhone = (value: string) => value.replace(/[\s-]/g, "");
export const panValid = (value: string) => !value.trim() || /^\d{9}$/.test(value.trim());
export const phoneValid = (value: string) => !value.trim() || /^\+?\d{7,15}$/.test(cleanPhone(value));

/** Optional buyer details for a PAN bill ("customer information where applicable"). */
export function BillCustomerFields({
  values,
  onChange,
  showErrors,
  withName = true,
}: {
  values: CustomerValues;
  onChange: (values: CustomerValues) => void;
  showErrors: boolean;
  withName?: boolean;
}) {
  const { t } = useLanguage();
  const set = (field: keyof CustomerValues) => (event: { target: { value: string } }) =>
    onChange({ ...values, [field]: event.target.value });
  return (
    <>
      {withName && (
        <TextField label={labels.customerName} value={values.name} onChange={set("name")} maxLength={120} optional autoComplete="off" />
      )}
      <TextField
        label={labels.customerPan}
        value={values.pan}
        onChange={set("pan")}
        inputMode="numeric"
        maxLength={9}
        optional
        autoComplete="off"
        error={(showErrors || values.pan.length === 9) && !panValid(values.pan) ? t(PAN_ERROR) : undefined}
      />
      <TextField label={labels.customerAddress} value={values.address} onChange={set("address")} maxLength={300} optional autoComplete="off" />
      <TextField
        label={labels.customerPhone}
        value={values.phone}
        onChange={set("phone")}
        inputMode="tel"
        maxLength={20}
        optional
        autoComplete="off"
        error={showErrors && !phoneValid(values.phone) ? t(PHONE_ERROR) : undefined}
      />
    </>
  );
}
