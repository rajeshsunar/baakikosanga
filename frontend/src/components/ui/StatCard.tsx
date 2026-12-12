import type { Label } from "@/i18n/labels";
import { BilingualText } from "./BilingualText";

interface StatCardProps {
  label: Label;
  /** Pre-formatted value (use formatNPR / formatQuantity), or null while unavailable. */
  value: string | null;
  note?: string;
}

export function StatCard({ label, value, note }: StatCardProps) {
  return (
    <div className="rounded-card bg-surface p-4 shadow-sm">
      <BilingualText label={label} size="caption" />
      <p className="tabular mt-2 text-display font-medium">{value ?? "—"}</p>
      {note && <p className="mt-1 text-caption text-ink-muted">{note}</p>}
    </div>
  );
}
