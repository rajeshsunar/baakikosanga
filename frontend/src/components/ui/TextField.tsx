"use client";

import { useId, type InputHTMLAttributes } from "react";
import { useLanguage } from "@/i18n/language";
import { OPTIONAL, type Label } from "@/i18n/labels";

interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "id"> {
  label: Label;
  hint?: string;
  error?: string;
  optional?: boolean;
}

/** Labelled input in the user's language; hint and error are tied to the field for screen readers. */
export function TextField({ label, hint, error, optional, className = "", ...props }: TextFieldProps) {
  const id = useId();
  const { t } = useLanguage();
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;

  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-body font-medium">
        {t(label)}
        {optional && <span className="font-normal text-ink-muted"> {t(OPTIONAL)}</span>}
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
