"use client";

import { useId, type SelectHTMLAttributes } from "react";
import { useLanguage } from "@/i18n/language";
import { OPTIONAL, type Label } from "@/i18n/labels";

interface SelectFieldProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, "id"> {
  label: Label;
  optional?: boolean;
}

/** Labelled native select — the phone's own picker is the most familiar UI. */
export function SelectField({ label, optional, className = "", children, ...props }: SelectFieldProps) {
  const id = useId();
  const { t } = useLanguage();
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-body font-medium">
        {t(label)}
        {optional && <span className="font-normal text-ink-muted"> {t(OPTIONAL)}</span>}
      </label>
      <select
        id={id}
        className="min-h-14 rounded-control border-2 border-border-strong bg-surface px-4 text-body-lg text-ink"
        {...props}
      >
        {children}
      </select>
    </div>
  );
}
