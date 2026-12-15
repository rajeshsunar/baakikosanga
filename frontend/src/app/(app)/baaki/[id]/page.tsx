import { Suspense } from "react";
import { CustomerView } from "./CustomerView";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<p className="text-body text-ink-muted">…</p>}>
      {params.then(({ id }) => (
        <CustomerView id={id} />
      ))}
    </Suspense>
  );
}
