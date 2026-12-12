import { Suspense } from "react";
import { ProductEdit } from "./ProductEdit";

export default function Page({ params }: PageProps<"/inventory/[id]/edit">) {
  return (
    <Suspense fallback={<p className="text-body text-ink-muted">…</p>}>
      {params.then(({ id }) => (
        <ProductEdit id={id} />
      ))}
    </Suspense>
  );
}
