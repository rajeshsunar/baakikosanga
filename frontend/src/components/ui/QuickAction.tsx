import type { LucideIcon } from "lucide-react";
import type { Label } from "@/i18n/labels";
import { LabelText } from "./LabelText";

interface QuickActionProps {
  icon: LucideIcon;
  label: Label;
  /** Tile background — one of the soft pastel surfaces. */
  tone: "mint" | "yellow" | "peach" | "rose" | "sage";
  disabled?: boolean;
  onClick?: () => void;
}

const toneClass = {
  mint: "bg-mint-100",
  yellow: "bg-yellow-100",
  peach: "bg-peach-100",
  rose: "bg-rose-100",
  sage: "bg-sage-50",
} as const;

/** Labelled tile for the dashboard quick-action grid: icon in a bubble, label below (min 48px target). */
export function QuickAction({ icon: Icon, label, tone, disabled, onClick }: QuickActionProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-disabled={disabled}
      className={`flex min-h-24 flex-col items-center justify-center gap-2 rounded-card px-2 py-3 text-center transition-transform active:scale-95 ${toneClass[tone]} disabled:opacity-60`}
    >
      <span className="flex size-11 items-center justify-center rounded-full bg-surface/80 shadow-sm">
        <Icon aria-hidden className="size-6 text-terracotta-700" />
      </span>
      <LabelText label={label} size="caption" className="leading-tight font-medium" />
    </button>
  );
}
