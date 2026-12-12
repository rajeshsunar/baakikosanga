import type { LucideIcon } from "lucide-react";
import type { Label } from "@/i18n/labels";
import { BilingualText } from "./BilingualText";

interface QuickActionProps {
  icon: LucideIcon;
  label: Label;
  /** Tile background — one of the soft pastel surfaces. */
  tone: "mint" | "yellow" | "peach" | "rose";
  disabled?: boolean;
  onClick?: () => void;
}

const toneClass = {
  mint: "bg-mint-100",
  yellow: "bg-yellow-100",
  peach: "bg-peach-100",
  rose: "bg-rose-100",
} as const;

/** Large, labelled tile for the dashboard quick-action grid (min 48px target). */
export function QuickAction({ icon: Icon, label, tone, disabled, onClick }: QuickActionProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-disabled={disabled}
      className={`flex min-h-24 flex-col items-start gap-2 rounded-card p-4 text-left ${toneClass[tone]} disabled:opacity-60`}
    >
      <Icon aria-hidden className="size-7 text-terracotta-700" />
      <BilingualText label={label} />
    </button>
  );
}
