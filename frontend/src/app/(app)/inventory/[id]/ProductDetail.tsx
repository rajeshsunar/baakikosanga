"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronLeft, ClipboardCheck, Minus, Pencil, Plus } from "lucide-react";
import { StockBadge } from "@/components/inventory/StockBadge";
import { StockChangeSheet } from "@/components/inventory/StockChangeSheet";
import { Alert } from "@/components/ui/Alert";
import { BilingualText } from "@/components/ui/BilingualText";
import { Button } from "@/components/ui/Button";
import { Sheet } from "@/components/ui/Sheet";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels, reasonLabels, unitLabels, type Label } from "@/i18n/labels";
import { ApiError } from "@/lib/api";
import { formatNepalDateTime } from "@/lib/datetime";
import { formatNPR, formatQuantity } from "@/lib/money";
import type { Movement, Product, ProductDeleteResult, StockAction } from "@/types/api";

const PAGE = 30;

export function ProductDetail({ id }: { id: string }) {
  const api = useApi();
  const router = useRouter();
  const { base, isOwner } = useBusiness();
  const [product, setProduct] = useState<Product | null>(null);
  const [movements, setMovements] = useState<Movement[] | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [action, setAction] = useState<StockAction | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);

  const loadHistory = useCallback(
    async (before?: string) => {
      const params = new URLSearchParams({ limit: String(PAGE) });
      if (before) params.set("before", before);
      const page = await api<Movement[]>(`${base}/products/${id}/movements?${params}`);
      setMovements((current) => (before && current ? [...current, ...page] : page));
      setHasMore(page.length === PAGE);
    },
    [api, base, id],
  );

  useEffect(() => {
    api<Product>(`${base}/products/${id}`).then(
      (loaded) => {
        setProduct(loaded);
        void loadHistory().catch((caught: unknown) => setError(String(caught)));
      },
      (caught: unknown) => {
        if (caught instanceof ApiError && (caught.status === 404 || caught.status === 422)) setNotFound(true);
        else setError(caught instanceof Error ? caught.message : String(caught));
      },
    );
  }, [api, base, id, loadHistory]);

  async function setActive(isActive: boolean) {
    setBusy(true);
    setError(null);
    try {
      setProduct(await api<Product>(`${base}/products/${id}`, { method: "PATCH", body: { is_active: isActive } }));
      setNotice(isActive ? "फेरि सक्रिय भयो · Reactivated" : "निष्क्रिय भयो · Deactivated");
    } catch (caught) {
      setError(
        caught instanceof ApiError && caught.code === "duplicate_name"
          ? "यही नामको अर्को सक्रिय सामान छ। पहिले नाम बदल्नुहोस्। · Another active product has this name — rename one first."
          : caught instanceof Error ? caught.message : String(caught),
      );
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      const result = await api<ProductDeleteResult>(`${base}/products/${id}`, { method: "DELETE" });
      setConfirmDelete(false);
      if (result.result === "deleted") {
        router.replace("/inventory");
        return;
      }
      setProduct(result.product);
      setNotice("इतिहास भएकाले हटाइएन, निष्क्रिय गरियो। · It has history, so it was deactivated instead of deleted.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setBusy(false);
    }
  }

  if (notFound) {
    return (
      <div className="flex flex-col gap-4">
        <BackLink />
        <Alert tone="error">सामान भेटिएन · Product not found</Alert>
      </div>
    );
  }
  if (!product) {
    return (
      <div className="flex flex-col gap-4">
        <BackLink />
        {error ? <Alert tone="error">{error}</Alert> : <p className="text-body text-ink-muted">…</p>}
      </div>
    );
  }

  const unit = unitLabels[product.unit];
  const canChangeStock = isOwner && product.is_active && product.track_stock;

  return (
    <div className="flex flex-col gap-5">
      <BackLink />

      <section className="flex flex-col gap-3 rounded-card bg-surface p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-title">{product.name_ne || product.name}</h1>
            {product.name_ne && <p className="text-body text-ink-muted">{product.name}</p>}
            <p className="mt-1 text-caption text-ink-muted">
              {[product.category_name, `${unit.ne} · ${unit.en}`, product.is_active ? null : "निष्क्रिय / inactive"]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          {isOwner && (
            <Link href={`/inventory/${product.id}/edit`}
              className="flex size-12 shrink-0 items-center justify-center rounded-full text-terracotta-700 hover:bg-sage-50">
              <Pencil aria-hidden className="size-5" />
              <span className="sr-only">{labels.editProduct.ne} · {labels.editProduct.en}</span>
            </Link>
          )}
        </div>

        {product.track_stock ? (
          <div className="flex flex-wrap items-end gap-3">
            <p className="tabular text-display font-medium">
              {formatQuantity(product.quantity_on_hand)} <span className="text-heading text-ink-muted">{unit.ne}</span>
            </p>
            <StockBadge product={product} />
          </div>
        ) : (
          <p className="text-body text-ink-muted">स्टक गनिँदैन · Stock not tracked</p>
        )}

        <dl className="grid grid-cols-2 gap-3 text-body">
          <Fact label={labels.sellingPrice} value={product.selling_price ? formatNPR(product.selling_price) : "—"} />
          {isOwner && <Fact label={labels.purchasePrice} value={product.purchase_price ? formatNPR(product.purchase_price) : "—"} />}
          {product.track_stock && (
            <Fact label={labels.lowStockAlert} value={`${formatQuantity(product.effective_low_stock_threshold)} ${unit.en}`} />
          )}
        </dl>
        {product.aliases.length > 0 && (
          <p className="text-caption text-ink-muted">
            {labels.aliases.ne} · {labels.aliases.en}: {product.aliases.join(", ")}
          </p>
        )}
      </section>

      {notice && <Alert tone="success">{notice}</Alert>}
      {error && <Alert tone="error">{error}</Alert>}

      {canChangeStock && (
        <section className="grid grid-cols-3 gap-2" aria-label="Stock actions">
          <StockButton icon={Plus} label={labels.stockIn} onClick={() => setAction("in")} tone="bg-mint-100" />
          <StockButton icon={Minus} label={labels.stockOut} onClick={() => setAction("out")} tone="bg-peach-100" />
          <StockButton icon={ClipboardCheck} label={labels.stockCount} onClick={() => setAction("count")} tone="bg-yellow-100" />
        </section>
      )}

      {product.track_stock && (
        <section aria-labelledby="history" className="rounded-card bg-surface">
          <h2 id="history" className="p-4 pb-2">
            <BilingualText label={labels.history} size="heading" />
          </h2>
          {movements === null && <p className="px-4 pb-4 text-body text-ink-muted">…</p>}
          {movements?.length === 0 && <p className="px-4 pb-4 text-body text-ink-muted">अहिलेसम्म केही छैन · Nothing yet</p>}
          {movements && movements.length > 0 && (
            <ul className="divide-y divide-sage-300/40">
              {movements.map((movement) => (
                <MovementRow key={movement.id} movement={movement} unit={unit.en} />
              ))}
            </ul>
          )}
          {hasMore && movements && (
            <div className="p-4">
              <Button variant="ghost" fullWidth onClick={() => void loadHistory(movements.at(-1)!.created_at)}>
                <span lang="ne">{labels.loadMore.ne}</span>
              </Button>
            </div>
          )}
        </section>
      )}

      {isOwner && (
        <section className="flex flex-col gap-2">
          {product.is_active ? (
            <Button variant="secondary" loading={busy} onClick={() => void setActive(false)}>
              <span lang="ne">{labels.deactivate.ne}</span>
              <span className="text-caption text-ink-muted">{labels.deactivate.en}</span>
            </Button>
          ) : (
            <Button variant="secondary" loading={busy} onClick={() => void setActive(true)}>
              <span lang="ne">{labels.reactivate.ne}</span>
              <span className="text-caption text-ink-muted">{labels.reactivate.en}</span>
            </Button>
          )}
          <Button variant="ghost" className="text-error-600" onClick={() => setConfirmDelete(true)}>
            <span lang="ne">{labels.deleteProduct.ne}</span>
          </Button>
        </section>
      )}

      <StockChangeSheet
        product={product}
        action={action}
        onClose={() => setAction(null)}
        onSaved={(saved, summary) => {
          setAction(null);
          setProduct(saved);
          setError(null);
          setNotice(`सेभ भयो · Saved: ${summary}`);
          void loadHistory();
        }}
      />

      <Sheet open={confirmDelete} onClose={() => setConfirmDelete(false)} title={labels.deleteProduct}>
        <p className="text-body">
          स्टक इतिहास भएको सामान हटाइँदैन — निष्क्रिय मात्र हुन्छ, ताकि पुराना हिसाब सुरक्षित रहून्। · A product with stock
          history isn&apos;t deleted — it&apos;s deactivated so past records stay intact.
        </p>
        <div className="grid grid-cols-2 gap-3">
          <Button variant="secondary" onClick={() => setConfirmDelete(false)}>
            <span lang="ne">{labels.cancel.ne}</span>
          </Button>
          <Button variant="danger" loading={busy} onClick={() => void remove()}>
            <span lang="ne">{labels.confirm.ne}</span>
          </Button>
        </div>
      </Sheet>
    </div>
  );
}

function BackLink() {
  return (
    <Link href="/inventory" className="inline-flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
      <ChevronLeft aria-hidden className="size-5" />
      <span lang="ne">{labels.products.ne}</span>
    </Link>
  );
}

function Fact({ label, value }: { label: Label; value: string }) {
  return (
    <div>
      <dt>
        <BilingualText label={label} size="caption" />
      </dt>
      <dd className="tabular mt-0.5 text-body-lg font-medium">{value}</dd>
    </div>
  );
}

function StockButton({ icon: Icon, label, onClick, tone }: {
  icon: typeof Plus; label: Label; onClick: () => void; tone: string;
}) {
  return (
    <button type="button" onClick={onClick}
      className={`flex min-h-20 flex-col items-center justify-center gap-1 rounded-card px-2 text-center ${tone}`}>
      <Icon aria-hidden className="size-6 text-terracotta-700" />
      <span lang="ne" className="text-body font-medium leading-tight">{label.ne}</span>
      <span className="text-caption text-ink-muted leading-tight">{label.en}</span>
    </button>
  );
}

function MovementRow({ movement, unit }: { movement: Movement; unit: string }) {
  const positive = !movement.quantity_delta.startsWith("-");
  const reason = reasonLabels[movement.reason];
  const magnitude = movement.quantity_delta.replace("-", "");
  return (
    <li className="flex items-start justify-between gap-3 px-4 py-3">
      <div className="min-w-0">
        <p className="text-body">
          <span lang="ne">{reason.ne}</span> <span className="text-caption text-ink-muted">· {reason.en}</span>
        </p>
        <p className="text-caption text-ink-muted">
          {formatNepalDateTime(movement.created_at)}
          {movement.created_by_name ? ` · ${movement.created_by_name}` : ""}
          {movement.unit_cost ? ` · ${formatNPR(movement.unit_cost)}/${unit}` : ""}
        </p>
        {movement.note && <p className="mt-0.5 text-caption">{movement.note}</p>}
      </div>
      <p className={`tabular shrink-0 text-body-lg font-medium ${positive ? "text-sage-700" : "text-error-600"}`}>
        {positive ? "+" : "−"}
        {formatQuantity(magnitude)} <span className="text-caption text-ink-muted">{unit}</span>
      </p>
    </li>
  );
}
