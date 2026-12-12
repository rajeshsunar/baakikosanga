import { Suspense } from "react";
import { TransactionView } from "./TransactionView";

export default function Page({ params, searchParams }: PageProps<"/bookkeeping/[id]">) {
  return (
    <Suspense fallback={<p className="text-body text-ink-muted">…</p>}>
      {Promise.all([params, searchParams]).then(([{ id }, { saved }]) => (
        <TransactionView id={id} justSaved={saved === "1"} />
      ))}
    </Suspense>
  );
}
