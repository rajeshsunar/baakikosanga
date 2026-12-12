import type { LucideIcon } from "lucide-react";
import type { Label } from "@/i18n/labels";
import { BilingualText } from "./BilingualText";

interface EmptyStateProps {
  icon: LucideIcon;
  title: Label;
  description: string;
}

export function EmptyState({ icon: Icon, title, description }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-card bg-surface px-6 py-12 text-center">
      <Icon aria-hidden className="size-12 text-sage-500" />
      <BilingualText label={title} size="heading" className="items-center" />
      <p className="max-w-xs text-body text-ink-muted">{description}</p>
    </div>
  );
}
