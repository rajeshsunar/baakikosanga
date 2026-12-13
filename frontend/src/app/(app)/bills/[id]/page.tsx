import { Suspense } from "react";
import { BillView } from "./BillView";

export default function Page({ params, searchParams }: PageProps<"/bills/[id]">) {
  return (
    <Suspense fallback={<p className="text-body text-ink-muted">…</p>}>
      {Promise.all([params, searchParams]).then(([{ id }, { saved }]) => (
        <BillView id={id} justSaved={saved === "1"} />
      ))}
    </Suspense>
  );
}
