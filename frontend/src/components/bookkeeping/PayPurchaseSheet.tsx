"use client";

import { useRef, useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { Sheet } from "@/components/ui/Sheet";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels, paymentLabels } from "@/i18n/labels";
import { useLanguage } from "@/i18n/language";
import { createIdempotencyKeeper } from "@/lib/idempotency";
import { formatNPR } from "@/lib/money";
import { parseMoneyInput, toPaisa } from "@/lib/quantity";
import type { PaidBy, TransactionDetail } from "@/types/api";

const methods: PaidBy[] = ["cash", "qr_wallet", "bank", "other"];

/** "तिरें": pay some or all of what's left on a purchase. Owner only. */
export function PayPurchaseSheet({
  transactionId,
  stillOwed,
  open,
  onClose,
  onPaid,
}: {
  transactionId: string;
  stillOwed: string;
  open: boolean;
  onClose: () => void;
  onPaid: (tx: TransactionDetail) => void;
}) {
  return (
    <Sheet open={open} onClose={onClose} title={{ ne: "खरिदको पैसा तिरें", en: "Pay for this purchase" }}>
      {open && <PayForm key={transactionId} transactionId={transactionId} stillOwed={stillOwed} onPaid={onPaid} onCancel={onClose} />}
    </Sheet>
  );
}

function PayForm({
  transactionId,
  stillOwed,
  onPaid,
  onCancel,
}: {
  transactionId: string;
  stillOwed: string;
  onPaid: (tx: TransactionDetail) => void;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const api = useApi();
  const { base } = useBusiness();
  const [amount, setAmount] = useState(stillOwed.replace(/\.00$/, ""));
  const [method, setMethod] = useState<PaidBy>("cash");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const idempotencyKey = useRef(createIdempotencyKeeper());

  const parsed = amount.trim() ? parseMoneyInput(amount) : null;
  const tooMuch = parsed !== null && toPaisa(parsed) > toPaisa(stillOwed);
  const invalid = amount.trim() !== "" && (parsed === null || toPaisa(parsed) <= 0n);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (parsed === null || invalid || tooMuch) {
      setError(t({ ne: "बाँकी भन्दा बढी नहुने गरी रकम लेख्नुहोस्", en: "Enter an amount up to what is left" }));
      return;
    }
    const body = { amount: parsed, payment_method: method };
    setSaving(true);
    setError(null);
    try {
      const tx = await api<TransactionDetail>(`${base}/transactions/${transactionId}/payments`, {
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey.current(body) },
      });
      onPaid(tx);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="flex items-center justify-between rounded-control bg-yellow-100 px-4 py-3 text-body">
        {t({ ne: "तिर्न बाँकी", en: "Still to pay" })}
        <span className="tabular font-medium">{formatNPR(stillOwed)}</span>
      </p>
      <TextField
        label={{ ne: "कति तिर्नुभयो?", en: "How much did you pay?" }}
        value={amount}
        onChange={(e) => setAmount(e.target.value)}
        inputMode="decimal"
        placeholder="रु"
        autoComplete="off"
        autoFocus
        error={
          invalid
            ? t({ ne: "मान्य रकम लेख्नुहोस्", en: "Enter a valid amount" })
            : tooMuch
              ? t({ ne: "बाँकी भन्दा बढी भयो", en: "That's more than is left" })
              : undefined
        }
      />
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-body font-medium">{t(labels.paymentMethod)}</legend>
        <div className="flex flex-wrap gap-2">
          {methods.map((value) => (
            <Chip key={value} active={method === value} onClick={() => setMethod(value)} label={paymentLabels[value]} />
          ))}
        </div>
      </fieldset>
      {error && <Alert tone="error">{error}</Alert>}
      <div className="grid grid-cols-2 gap-3">
        <Button type="button" variant="secondary" onClick={onCancel}>
          {t(labels.cancel)}
        </Button>
        <Button type="submit" disabled={saving}>
          {t({ ne: "तिरें", en: "Paid" })}
        </Button>
      </div>
    </form>
  );
}
