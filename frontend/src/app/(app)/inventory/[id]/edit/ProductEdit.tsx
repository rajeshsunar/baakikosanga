"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronLeft } from "lucide-react";
import { ProductForm } from "@/components/inventory/ProductForm";
import { Alert } from "@/components/ui/Alert";
import { LabelText } from "@/components/ui/LabelText";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { labels } from "@/i18n/labels";
import type { Product } from "@/types/api";
import { useLanguage } from "@/i18n/language";

export function ProductEdit({ id }: { id: string }) {
  const { t } = useLanguage();
  const api = useApi();
  const router = useRouter();
  const { base, isOwner } = useBusiness();
  const [product, setProduct] = useState<Product | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Product>(`${base}/products/${id}`).then(setProduct, (caught: unknown) =>
      setError(caught instanceof Error ? caught.message : String(caught)),
    );
  }, [api, base, id]);

  return (
    <div className="flex flex-col gap-5">
      <Link href={`/inventory/${id}`} className="inline-flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
        <ChevronLeft aria-hidden className="size-5" />
        {t(labels.products)}
      </Link>
      <h1>
        <LabelText label={labels.editProduct} size="heading" />
      </h1>
      {!isOwner ? (
        <Alert tone="error">{t({ ne: "मालिकले मात्र सामान सम्पादन गर्न सक्नुहुन्छ", en: "Only the owner can edit products" })}</Alert>
      ) : error ? (
        <Alert tone="error">{error}</Alert>
      ) : product ? (
        <ProductForm product={product} onSaved={(saved) => router.replace(`/inventory/${saved.id}`)} />
      ) : (
        <p className="text-body text-ink-muted">…</p>
      )}
    </div>
  );
}
