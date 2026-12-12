import { useId, type SelectHTMLAttributes } from "react";
import type { Label } from "@/i18n/labels";

interface SelectFieldProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, "id"> {
  label: Label;
  optional?: boolean;
}

/** Labelled native select — the phone's own picker is the most familiar UI. */
export function SelectField({ label, optional, className = "", children, ...props }: SelectFieldProps) {
  const id = useId();
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="flex flex-col">
        <span lang="ne" className="text-body font-medium">
          {label.ne}
          {optional && <span className="font-normal text-ink-muted"> (ऐच्छिक)</span>}
        </span>
        <span lang="en" className="text-caption text-ink-muted">
          {label.en}
          {optional && " (optional)"}
        </span>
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
