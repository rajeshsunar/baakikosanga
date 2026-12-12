import { Suspense } from "react";
import { ProductDetail } from "./ProductDetail";

// With cacheComponents, route params are request-time data: read them
// inside <Suspense> (node_modules/next/dist/docs/.../dynamic-routes.md).
export default function Page({ params }: PageProps<"/inventory/[id]">) {
  return (
    <Suspense fallback={<p className="text-body text-ink-muted">…</p>}>
      {params.then(({ id }) => (
        <ProductDetail id={id} />
      ))}
    </Suspense>
  );
}
