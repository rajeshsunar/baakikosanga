"use client";

import { useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels } from "@/i18n/labels";
import { useLanguage } from "@/i18n/language";
import { ApiError } from "@/lib/api";
import { normaliseDigits } from "@/lib/quantity";
import type { CustomerDetail, CustomerInput } from "@/types/api";

const cleanPhone = (value: string) => normaliseDigits(value).replace(/[\s-]/g, "");
const phoneOk = (value: string) => !value.trim() || /^\d{10}$/.test(cleanPhone(value));

/** Add a customer, or change one's details (never their credit history). */
export function CustomerForm({
  customer,
  initialName = "",
  onSaved,
  onCancel,
}: {
  customer?: CustomerDetail;
  initialName?: string;
  onSaved: (saved: CustomerDetail) => void;
  onCancel?: () => void;
}) {
  const { t } = useLanguage();
  const api = useApi();
  const { base } = useBusiness();
  const [name, setName] = useState(customer?.name ?? initialName);
  const [phone, setPhone] = useState(customer?.phone ?? "");
  const [address, setAddress] = useState(customer?.address ?? "");
  const [showErrors, setShowErrors] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    event.stopPropagation(); // may sit inside another form (the sale form)
    setShowErrors(true);
    if (!name.trim() || !phoneOk(phone)) return;
    const body: CustomerInput = {
      name: name.trim(),
      phone: cleanPhone(phone) || null,
      address: address.trim() || null,
      note: customer?.note ?? null,
    };
    setSaving(true);
    setError(null);
    try {
      onSaved(
        await api<CustomerDetail>(customer ? `${base}/customers/${customer.id}` : `${base}/customers`, {
          method: customer ? "PATCH" : "POST",
          body,
        }),
      );
    } catch (caught) {
      setError(
        caught instanceof ApiError && caught.code === "duplicate_name"
          ? t({ ne: "यो नामको ग्राहक पहिले नै छ।", en: "A customer with this name already exists." })
          : caught instanceof Error
            ? caught.message
            : String(caught),
      );
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <TextField
        label={labels.customerName}
        value={name}
        onChange={(e) => setName(e.target.value)}
        maxLength={120}
        autoComplete="off"
        autoFocus
        error={showErrors && !name.trim() ? t({ ne: "नाम लेख्नुहोस्", en: "Enter a name" }) : undefined}
      />
      <TextField
        label={labels.phone}
        value={phone}
        onChange={(e) => setPhone(e.target.value)}
        inputMode="tel"
        autoComplete="off"
        optional
        hint={t({ ne: "सम्झाउने सन्देश पठाउन (जस्तै 98XXXXXXXX)", en: "To send reminders (e.g. 98XXXXXXXX)" })}
        error={showErrors && !phoneOk(phone) ? t({ ne: "१० अङ्कको नम्बर लेख्नुहोस्", en: "Enter a 10-digit number" }) : undefined}
      />
      <TextField label={labels.address} value={address} onChange={(e) => setAddress(e.target.value)} maxLength={300} optional autoComplete="off" />
      {error && <Alert tone="error">{error}</Alert>}
      <div className={onCancel ? "grid grid-cols-2 gap-3" : "flex"}>
        {onCancel && (
          <Button variant="secondary" onClick={onCancel} disabled={saving}>
            {t(labels.cancel)}
          </Button>
        )}
        <Button type="submit" loading={saving} fullWidth={!onCancel}>
          {t(labels.save)}
        </Button>
      </div>
    </form>
  );
}
