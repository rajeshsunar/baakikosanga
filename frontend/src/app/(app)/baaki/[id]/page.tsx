import { Suspense } from "react";
import { CustomerView } from "./CustomerView";

// ?add=given|received opens that form straight away (from the credit book's buttons).
export default function Page({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ add?: string | string[] }>;
}) {
  return (
    <Suspense fallback={<p className="text-body text-ink-muted">…</p>}>
      {Promise.all([params, searchParams]).then(([{ id }, { add }]) => (
        <CustomerView key={id} id={id} openForm={add === "given" || add === "received" ? add : undefined} />
      ))}
    </Suspense>
  );
}
