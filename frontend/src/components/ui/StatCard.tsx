import type { Label } from "@/i18n/labels";
import { LabelText } from "./LabelText";

interface StatCardProps {
  label: Label;
  /** Pre-formatted value (use formatNPR / formatQuantity), or null while unavailable. */
  value: string | null;
  note?: string;
}

export function StatCard({ label, value, note }: StatCardProps) {
  return (
    <div className="@container rounded-card bg-surface p-4 shadow-sm">
      <LabelText label={label} size="caption" />
      {/* The figure shrinks to the card's own width (container query units), so
          "रु 1,23,456.50" stays on one line in a half-width card on a small phone. */}
      <p
        className="tabular mt-2 font-medium whitespace-nowrap"
        style={{ fontSize: `min(2rem, calc(100cqi / ${((value ?? "—").length * 0.6).toFixed(2)}))`, lineHeight: 1.25 }}
      >
        {value ?? "—"}
      </p>
      {note && <p className="mt-1 text-caption text-ink-muted">{note}</p>}
    </div>
  );
}
