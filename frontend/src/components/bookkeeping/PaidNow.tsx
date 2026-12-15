"use client";

import { Chip } from "@/components/ui/Chip";
import { TextField } from "@/components/ui/TextField";
import { useLanguage } from "@/i18n/language";
import { formatNPR } from "@/lib/money";
import { paisaToDecimalString, parseMoneyInput, toPaisa } from "@/lib/quantity";

/** How much of a purchase is paid now: all of it, part, or nothing (pay later). */
export type PaidMode = "full" | "part" | "later";

export interface PaidNowValue {
  mode: PaidMode;
  amount: string;
}

export const PAID_IN_FULL: PaidNowValue = { mode: "full", amount: "" };

/**
 * What to send as amount_paid: undefined = paid in full, a decimal string
 * otherwise, or an error message key when the part amount isn't usable.
 */
export function paidNowAmount(
  value: PaidNowValue,
  totalPaisa: bigint | null,
): { amount?: string; error?: "enter_amount" | "more_than_total" } {
  if (value.mode === "full") return {};
  if (value.mode === "later") return { amount: "0" };
  const parsed = value.amount.trim() ? parseMoneyInput(value.amount) : null;
  if (parsed === null) return { error: "enter_amount" };
  if (totalPaisa !== null && toPaisa(parsed) >= totalPaisa) return { error: "more_than_total" };
  return { amount: parsed };
}

export function paidNowErrorText(error: "enter_amount" | "more_than_total") {
  return error === "enter_amount"
    ? { ne: "अहिले कति तिर्नुभयो, लेख्नुहोस्", en: "Enter how much you paid now" }
    : { ne: "तिरेको रकम कुल भन्दा कम हुनुपर्छ (पूरै तिर्नुभयो भने 'पूरै' छान्नुहोस्)", en: "Part payment must be less than the total (choose 'Full' if you paid it all)" };
}

/** Chips + amount field + "still to pay" line, for any purchase form. */
export function PaidNowField({
  value,
  onChange,
  totalPaisa,
}: {
  value: PaidNowValue;
  onChange: (value: PaidNowValue) => void;
  totalPaisa: bigint | null;
}) {
  const { t } = useLanguage();
  const parsed = value.mode === "part" && value.amount.trim() ? parseMoneyInput(value.amount) : null;
  const invalid = value.mode === "part" && value.amount.trim() !== "" && parsed === null;
  const paidPaisa = value.mode === "later" ? 0n : parsed !== null ? toPaisa(parsed) : null;
  const left = totalPaisa !== null && paidPaisa !== null && paidPaisa < totalPaisa ? totalPaisa - paidPaisa : null;

  const options: { mode: PaidMode; label: { ne: string; en: string } }[] = [
    { mode: "full", label: { ne: "पूरै", en: "Full" } },
    { mode: "part", label: { ne: "केही", en: "Part" } },
    { mode: "later", label: { ne: "पछि तिर्छु", en: "Pay later" } },
  ];

  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-1.5 text-body font-medium">{t({ ne: "कति तिर्नुभयो?", en: "How much did you pay?" })}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((option) => (
          <Chip
            key={option.mode}
            active={value.mode === option.mode}
            onClick={() => onChange({ ...value, mode: option.mode })}
            label={option.label}
          />
        ))}
      </div>
      {value.mode === "part" && (
        <TextField
          label={{ ne: "अहिले तिरेको रकम", en: "Paid now" }}
          value={value.amount}
          onChange={(e) => onChange({ ...value, amount: e.target.value })}
          inputMode="decimal"
          placeholder="रु"
          autoComplete="off"
          error={invalid ? t({ ne: "मान्य रकम लेख्नुहोस्", en: "Enter a valid amount" }) : undefined}
        />
      )}
      {left !== null && (
        <p className="flex items-center justify-between gap-3 rounded-control bg-yellow-100 px-4 py-3 text-body">
          <span>{t({ ne: "तिर्न बाँकी", en: "Still to pay" })}</span>
          <span className="tabular font-medium">{formatNPR(paisaToDecimalString(left))}</span>
        </p>
      )}
    </fieldset>
  );
}
