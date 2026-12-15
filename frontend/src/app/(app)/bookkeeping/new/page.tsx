import { Suspense } from "react";
import type { TransactionType } from "@/types/api";
import { NewTransaction } from "./NewTransaction";

const TYPES: readonly TransactionType[] = ["sale", "purchase", "income", "expense"];

// With cacheComponents, searchParams are request-time data: read them inside <Suspense>.
export default function Page({ searchParams }: PageProps<"/bookkeeping/new">) {
  return (
    <Suspense fallback={<p className="text-body text-ink-muted">…</p>}>
      {searchParams.then(({ type, bill, credit }) => {
        const value = TYPES.find((t) => t === type) ?? "sale";
        // ?bill=1 opens a sale with "make a PAN bill" already ticked;
        // ?credit=<customer id> opens a sale on credit for that customer.
        const creditFor = value === "sale" && typeof credit === "string" ? credit : undefined;
        return <NewTransaction key={`${value}-${bill}-${creditFor}`} type={value} withBill={bill === "1"} creditFor={creditFor} />;
      })}
    </Suspense>
  );
}
