"use client";

import { useLanguage } from "@/i18n/language";
import type { Language } from "@/types/api";

const options: { value: Language; label: string }[] = [
  { value: "ne", label: "नेपाली" },
  { value: "en", label: "English" },
];

/** Language switch for signed-out pages. Once signed in, the profile setting decides. */
export function LanguageToggle() {
  const { language, setLanguage } = useLanguage();
  return (
    <div role="radiogroup" aria-label="भाषा / Language" className="inline-flex gap-1 rounded-full bg-sage-50 p-1">
      {options.map(({ value, label }) => (
        <button
          key={value}
          type="button"
          role="radio"
          aria-checked={language === value}
          onClick={() => setLanguage(value)}
          className={`min-h-10 rounded-full px-4 text-body ${language === value ? "bg-surface font-medium shadow-sm" : "text-ink-muted"}`}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
