"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { Ban, ChevronLeft, Download, Printer } from "lucide-react";
import { billErrorMessage } from "@/components/bills/billErrors";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Chip } from "@/components/ui/Chip";
import { Sheet } from "@/components/ui/Sheet";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { useLanguage } from "@/i18n/language";
import { labels, paymentLabels, unitLabels } from "@/i18n/labels";
import { ApiError } from "@/lib/api";
import { formatAD, formatBS, formatNepalDateTime } from "@/lib/datetime";
import { formatNPR, formatQuantity } from "@/lib/money";
import type { BillDetail, BillLanguage, PaperSize } from "@/types/api";

export function BillView({ id, justSaved }: { id: string; justSaved: boolean }) {
  const { t, language } = useLanguage();
  const api = useApi();
  const { base, isOwner } = useBusiness();
  const [bill, setBill] = useState<BillDetail | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paper, setPaper] = useState<PaperSize>("a4");
  const [billLanguage, setBillLanguage] = useState<BillLanguage>(language);
  const [busy, setBusy] = useState<"download" | "print" | null>(null);
  const [cancelling, setCancelling] = useState(false);

  useEffect(() => {
    api<BillDetail>(`${base}/bills/${id}`).then(setBill, (caught: unknown) => {
      if (caught instanceof ApiError && (caught.status === 404 || caught.status === 422)) setNotFound(true);
      else setError(caught instanceof Error ? caught.message : String(caught));
    });
  }, [api, base, id]);

  const back = (
    <Link href="/bills" className="inline-flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
      <ChevronLeft aria-hidden className="size-5" />
      {t(labels.bills)}
    </Link>
  );

  if (notFound || (!bill && error)) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <Alert tone="error">{notFound ? t({ ne: "बिल भेटिएन।", en: "Bill not found." }) : error}</Alert>
      </div>
    );
  }
  if (!bill) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <p className="text-body text-ink-muted">…</p>
      </div>
    );
  }

  const cancelled = bill.status === "cancelled";
  // Language and paper in the name: phones keep earlier downloads, and a file
  // with the same name could open the old copy instead of the one just made.
  const fileName = `bill-${bill.bill_number.replaceAll("/", "-")}-${billLanguage}-${paper}.pdf`;

  /** Fetches the PDF as the signed-in user (the API needs the token, so a plain link won't do). */
  async function fetchPdf(): Promise<string> {
    const blob = await api<Blob>(`${base}/bills/${id}/pdf?lang=${billLanguage}&paper=${paper}`, { responseType: "blob" });
    return URL.createObjectURL(blob);
  }

  async function download() {
    setBusy("download");
    setError(null);
    try {
      const url = await fetchPdf();
      const link = document.createElement("a");
      link.href = url;
      link.download = fileName;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (caught) {
      setError(billErrorMessage(caught, t));
    } finally {
      setBusy(null);
    }
  }

  async function print() {
    // Open the tab now, inside the tap, or the browser blocks it as a pop-up.
    const tab = window.open("", "_blank");
    setBusy("print");
    setError(null);
    try {
      const url = await fetchPdf();
      if (tab) tab.location.href = url;
      else window.location.href = url;
      setTimeout(() => URL.revokeObjectURL(url), 5 * 60_000);
    } catch (caught) {
      tab?.close();
      setError(billErrorMessage(caught, t));
    } finally {
      setBusy(null);
    }
  }

  const sellerName = t({ ne: bill.seller_name_ne || bill.seller_name, en: bill.seller_name });

  return (
    <div className="flex flex-col gap-4">
      {back}

      {justSaved && !cancelled && (
        <Alert tone="success">
          {t({ ne: "बिल बन्यो", en: "Bill issued" })}: <span className="tabular">{bill.bill_number}</span>
        </Alert>
      )}

      {cancelled && (
        <div className="rounded-control bg-rose-100 p-4 text-body text-error-600">
          <p className="font-medium">{t({ ne: "यो बिल रद्द गरिएको छ", en: "This bill has been cancelled" })}</p>
          <p>{bill.cancel_reason}</p>
          <p className="text-caption">
            {bill.cancelled_by_name} · {bill.cancelled_at && formatNepalDateTime(bill.cancelled_at)}
          </p>
        </div>
      )}

      {/* A preview of the printed bill. The PDF is the document of record. */}
      <article className="flex flex-col gap-4 rounded-card bg-surface p-4" aria-label={`${t(labels.bill)} ${bill.bill_number}`}>
        <header className="border-b border-sage-300/60 pb-3 text-center">
          <p className="text-heading font-medium">{sellerName}</p>
          {bill.seller_address && <p className="text-caption text-ink-muted">{bill.seller_address}</p>}
          <p className="text-caption text-ink-muted">
            {t({ ne: "प्यान नं.", en: "PAN" })}: <span className="tabular font-medium text-ink">{bill.seller_pan}</span>
            {bill.seller_phone && ` · ${bill.seller_phone}`}
          </p>
        </header>

        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-body">
          <dt className="text-ink-muted">{t(labels.billNumber)}</dt>
          <dd className={`tabular font-medium ${cancelled ? "line-through" : ""}`}>{bill.bill_number}</dd>
          <dt className="text-ink-muted">{t(labels.date)}</dt>
          <dd>
            {t(formatBS(bill.bill_date_bs))} <span className="text-caption text-ink-muted">· {formatAD(bill.bill_date)}</span>
          </dd>
          <dt className="text-ink-muted">{t(labels.customer)}</dt>
          <dd>{bill.customer_name ?? "—"}</dd>
          {bill.customer_pan && (
            <>
              <dt className="text-ink-muted">{t(labels.customerPan)}</dt>
              <dd className="tabular">{bill.customer_pan}</dd>
            </>
          )}
          {bill.customer_address && (
            <>
              <dt className="text-ink-muted">{t({ ne: "ठेगाना", en: "Address" })}</dt>
              <dd>{bill.customer_address}</dd>
            </>
          )}
          {bill.customer_phone && (
            <>
              <dt className="text-ink-muted">{t({ ne: "फोन", en: "Phone" })}</dt>
              <dd className="tabular">{bill.customer_phone}</dd>
            </>
          )}
          <dt className="text-ink-muted">{t(labels.paymentMethod)}</dt>
          <dd>{t(paymentLabels[bill.payment_method])}</dd>
        </dl>

        <ul className="divide-y divide-sage-300/40 border-y border-sage-300/60">
          {bill.items.map((item) => (
            <li key={item.line_no} className="flex items-start justify-between gap-3 py-2">
              <span className="flex flex-col">
                <span className="text-body">{item.description}</span>
                <span className="tabular text-caption text-ink-muted">
                  {formatQuantity(item.quantity)} {t(unitLabels[item.unit])} × {formatNPR(item.unit_price)}
                </span>
              </span>
              <span className="tabular shrink-0 text-body">{formatNPR(item.line_total)}</span>
            </li>
          ))}
        </ul>

        <div className="flex flex-col gap-1 text-body">
          {bill.discount_amount !== "0.00" && (
            <>
              <p className="flex justify-between text-ink-muted">
                {t(labels.subtotal)}
                <span className="tabular">{formatNPR(bill.subtotal)}</span>
              </p>
              <p className="flex justify-between text-ink-muted">
                {t(labels.discount)}
                <span className="tabular">− {formatNPR(bill.discount_amount)}</span>
              </p>
            </>
          )}
          <p className="flex justify-between text-heading font-medium">
            {t(labels.total)}
            <span className={`tabular ${cancelled ? "line-through" : ""}`}>{formatNPR(bill.total_amount)}</span>
          </p>
          <p className="text-caption text-ink-muted">
            {t(labels.inWords)}: {t({ ne: bill.amount_in_words_ne, en: bill.amount_in_words_en })}
          </p>
        </div>

        <p className="text-caption text-ink-muted">
          {t(labels.issuedBy)}: {bill.issued_by_name ?? "—"} · {formatNepalDateTime(bill.issued_at)}
        </p>
      </article>

      <section className="flex flex-col gap-3 rounded-card bg-surface p-4" aria-label="PDF">
        <div className="flex flex-wrap items-center gap-2">
          <span className="min-w-24 text-body text-ink-muted">{t(labels.paperSize)}</span>
          <Chip active={paper === "a4"} onClick={() => setPaper("a4")} label="A4" />
          <Chip active={paper === "a5"} onClick={() => setPaper("a5")} label="A5" />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="min-w-24 text-body text-ink-muted">{t(labels.billLanguage)}</span>
          <Chip active={billLanguage === "ne"} onClick={() => setBillLanguage("ne")} label="नेपाली" />
          <Chip active={billLanguage === "en"} onClick={() => setBillLanguage("en")} label="English" />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Button variant="secondary" onClick={() => void download()} loading={busy === "download"} disabled={busy !== null}>
            <Download aria-hidden className="size-5" />
            {t(labels.downloadPdf)}
          </Button>
          <Button onClick={() => void print()} loading={busy === "print"} disabled={busy !== null}>
            <Printer aria-hidden className="size-5" />
            {t(labels.print)}
          </Button>
        </div>
        {error && <Alert tone="error">{error}</Alert>}
      </section>

      <Link href={`/bookkeeping/${bill.transaction_id}`} className="inline-flex min-h-12 items-center self-start text-body text-terracotta-700">
        {t(labels.viewSale)}
      </Link>

      {isOwner && !cancelled && (
        <Button variant="secondary" onClick={() => setCancelling(true)}>
          <Ban aria-hidden className="size-5" />
          {t(labels.cancelBill)}
        </Button>
      )}

      <Sheet open={cancelling} onClose={() => setCancelling(false)} title={labels.cancelBill}>
        {cancelling && (
          <CancelForm
            bill={bill}
            onClose={() => setCancelling(false)}
            onCancelled={(updated) => {
              setBill(updated);
              setCancelling(false);
            }}
          />
        )}
      </Sheet>
    </div>
  );
}

function CancelForm({
  bill,
  onClose,
  onCancelled,
}: {
  bill: BillDetail;
  onClose: () => void;
  onCancelled: (bill: BillDetail) => void;
}) {
  const { t } = useLanguage();
  const api = useApi();
  const { base } = useBusiness();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!reason.trim()) {
      setError(t({ ne: "कारण लेख्नुहोस्", en: "Please give a reason" }));
      return;
    }
    setSaving(true);
    setError(null);
    try {
      onCancelled(await api<BillDetail>(`${base}/bills/${bill.id}/cancel`, { method: "POST", body: { reason: reason.trim() } }));
    } catch (caught) {
      setError(billErrorMessage(caught, t));
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <p className="text-body">
        <span className="tabular font-medium">{bill.bill_number}</span> · <span className="tabular">{formatNPR(bill.total_amount)}</span>
      </p>
      <p className="text-caption text-ink-muted">
        {t({
          ne: "बिल रद्द भए पनि यसको नम्बर रहन्छ। बिक्री भने हिसाबमा रहन्छ — बिक्री नै भएको थिएन भने त्यसलाई छुट्टै रद्द गर्नुहोस्।",
          en: "A cancelled bill keeps its number. The sale stays in your books — if it never happened, void the sale too.",
        })}
      </p>
      <TextField label={labels.cancelReason} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} autoFocus autoComplete="off" />
      {error && <Alert tone="error">{error}</Alert>}
      <div className="grid grid-cols-2 gap-3">
        <Button variant="secondary" onClick={onClose} disabled={saving}>
          {t(labels.cancel)}
        </Button>
        <Button type="submit" variant="danger" loading={saving}>
          {t(labels.cancelBill)}
        </Button>
      </div>
    </form>
  );
}
