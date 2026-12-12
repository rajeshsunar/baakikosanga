import type { Label } from "@/i18n/labels";

interface BilingualTextProps {
  label: Label;
  /** Visual size of the Nepali line; English is always one step smaller. */
  size?: "caption" | "body" | "heading";
  className?: string;
}

const nepaliSize = {
  caption: "text-caption",
  body: "text-body",
  heading: "text-heading",
} as const;

/** Nepali primary label with English underneath. */
export function BilingualText({ label, size = "body", className = "" }: BilingualTextProps) {
  return (
    <span className={`flex flex-col ${className}`}>
      <span lang="ne" className={nepaliSize[size]}>
        {label.ne}
      </span>
      <span lang="en" className="text-caption text-ink-muted">
        {label.en}
      </span>
    </span>
  );
}
