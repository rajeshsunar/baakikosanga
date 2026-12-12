"use client";

import { useLanguage } from "@/i18n/language";
import type { Label } from "@/i18n/labels";

interface LabelTextProps {
  label: Label;
  size?: "caption" | "body" | "heading";
  className?: string;
}

const sizes = {
  caption: "text-caption",
  body: "text-body",
  heading: "text-heading",
} as const;

/** A label in the user's language (Nepali or English — one, not both). */
export function LabelText({ label, size = "body", className = "" }: LabelTextProps) {
  const { t } = useLanguage();
  return <span className={`${sizes[size]} ${className}`}>{t(label)}</span>;
}
