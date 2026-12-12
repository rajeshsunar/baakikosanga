"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronLeft } from "lucide-react";
import { ProductForm } from "@/components/inventory/ProductForm";
import { Alert } from "@/components/ui/Alert";
import { LabelText } from "@/components/ui/LabelText";
import { useBusiness } from "@/hooks/useBusiness";
import { labels } from "@/i18n/labels";
import { useLanguage } from "@/i18n/language";

export function NewProduct() {
  const { t } = useLanguage();
  const router = useRouter();
  const { isOwner } = useBusiness();
  return (
    <div className="flex flex-col gap-5">
      <Link href="/inventory" className="inline-flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
        <ChevronLeft aria-hidden className="size-5" />
        {t(labels.products)}
      </Link>
      <h1>
        <LabelText label={labels.addProduct} size="heading" />
      </h1>
      {isOwner ? (
        <ProductForm onSaved={(saved) => router.replace(`/inventory/${saved.id}`)} />
      ) : (
        <Alert tone="error">{t({ ne: "मालिकले मात्र सामान थप्न सक्नुहुन्छ", en: "Only the owner can add products" })}</Alert>
      )}
    </div>
  );
}
