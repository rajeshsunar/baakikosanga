import { useId, type InputHTMLAttributes } from "react";
import type { Label } from "@/i18n/labels";

interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "id"> {
  label: Label;
  hint?: string;
  error?: string;
  optional?: boolean;
}

/** Labelled input: Nepali label, English underneath, hint and error tied to the field for screen readers. */
export function TextField({ label, hint, error, optional, className = "", ...props }: TextFieldProps) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;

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
      <input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={[hintId, errorId].filter(Boolean).join(" ") || undefined}
        className={`min-h-14 rounded-control border-2 bg-surface px-4 text-body-lg text-ink placeholder:text-ink-muted/70 ${
          error ? "border-error-600" : "border-border-strong"
        }`}
        {...props}
      />
      {hint && (
        <p id={hintId} className="text-caption text-ink-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="text-caption text-error-600">
          {error}
        </p>
      )}
    </div>
  );
}
