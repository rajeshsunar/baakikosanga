"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronLeft } from "lucide-react";
import { ProductForm } from "@/components/inventory/ProductForm";
import { Alert } from "@/components/ui/Alert";
import { BilingualText } from "@/components/ui/BilingualText";
import { useBusiness } from "@/hooks/useBusiness";
import { labels } from "@/i18n/labels";

export function NewProduct() {
  const router = useRouter();
  const { isOwner } = useBusiness();
  return (
    <div className="flex flex-col gap-5">
      <Link href="/inventory" className="inline-flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
        <ChevronLeft aria-hidden className="size-5" />
        <span lang="ne">{labels.products.ne}</span>
      </Link>
      <h1>
        <BilingualText label={labels.addProduct} size="heading" />
      </h1>
      {isOwner ? (
        <ProductForm onSaved={(saved) => router.replace(`/inventory/${saved.id}`)} />
      ) : (
        <Alert tone="error">मालिकले मात्र सामान थप्न सक्नुहुन्छ · Only the owner can add products</Alert>
      )}
    </div>
  );
}
