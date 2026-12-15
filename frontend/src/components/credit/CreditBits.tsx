"use client";

import { labels } from "@/i18n/labels";
import { useLanguage } from "@/i18n/language";
import { formatNPR } from "@/lib/money";

// Soft, readable avatar tones; picked from the name so a customer keeps theirs.
const tones = [
  "bg-mint-100 text-sage-700",
  "bg-yellow-100 text-ink",
  "bg-peach-100 text-terracotta-700",
  "bg-rose-100 text-terracotta-700",
  "bg-sage-50 text-sage-700",
];

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  // Devanagari: a whole first syllable reads better than one code point.
  const first = (word: string) => word.match(/^[\u0900-\u097F][\u093E-\u094C\u0900-\u0903]*/u)?.[0] ?? word.charAt(0);
  if (/^[\u0900-\u097F]/.test(parts[0] ?? "")) return first(parts[0]); // one Devanagari syllable reads best
  return (parts.length > 1 ? first(parts[0]) + first(parts[parts.length - 1]) : first(parts[0] ?? "?")).toUpperCase();
}

export function CustomerAvatar({ name, size = "md" }: { name: string; size?: "md" | "lg" }) {
  let hash = 0;
  for (const ch of name) hash = (hash * 31 + ch.codePointAt(0)!) >>> 0;
  return (
    <span
      aria-hidden
      className={`flex shrink-0 items-center justify-center rounded-full font-medium ${tones[hash % tones.length]} ${
        size === "lg" ? "size-16 text-title" : "size-11 text-body"
      }`}
    >
      {initials(name)}
    </span>
  );
}

const isZero = (balance: string) => /^-?0+(\.0+)?$/.test(balance);
const isNegative = (balance: string) => balance.startsWith("-") && !isZero(balance);

/** "owes रु 1,500" in terracotta, "settled" in sage, "advance" when the shop owes them. */
export function BalanceText({ balance, compact = false }: { balance: string; compact?: boolean }) {
  const { t } = useLanguage();
  if (isZero(balance)) {
    return <span className="shrink-0 rounded-full bg-mint-100 px-2.5 py-0.5 text-caption font-medium text-sage-700">{t(labels.settled)}</span>;
  }
  const negative = isNegative(balance);
  return (
    <span className="flex shrink-0 flex-col items-end">
      <span className={`tabular font-medium ${compact ? "text-body" : "text-body-lg"} ${negative ? "text-sage-700" : "text-terracotta-700"}`}>
        {formatNPR(negative ? balance.slice(1) : balance)}
      </span>
      {!compact && <span className="text-caption text-ink-muted">{t(negative ? labels.advance : labels.owes)}</span>}
    </span>
  );
}

export { isZero as balanceIsZero, isNegative as balanceIsNegative };
