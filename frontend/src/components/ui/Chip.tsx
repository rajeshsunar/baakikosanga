"use client";

import { useLanguage } from "@/i18n/language";
import type { Label } from "@/i18n/labels";

/** Toggle chip for filters and short choices. */
export function Chip({ active, onClick, label }: { active: boolean; onClick: () => void; label: Label | string }) {
  const { t } = useLanguage();
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`min-h-11 shrink-0 rounded-full border-2 px-4 text-body ${
        active ? "border-terracotta-700 bg-terracotta-700 text-white" : "border-border-strong bg-surface text-ink"
      }`}
    >
      {typeof label === "string" ? label : t(label)}
    </button>
  );
}
