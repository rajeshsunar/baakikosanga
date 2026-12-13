import type { ReactNode } from "react";
import { CircleAlert, CircleCheck, Info } from "lucide-react";

interface AlertProps {
  tone: "error" | "success" | "info";
  children: ReactNode;
}

const tones = {
  error: { icon: CircleAlert, className: "bg-rose-100 text-error-600" },
  success: { icon: CircleCheck, className: "bg-mint-100 text-sage-700" },
  info: { icon: Info, className: "bg-yellow-100 text-ink" },
} as const;

/** Message box — always icon + text, never colour alone. */
export function Alert({ tone, children }: AlertProps) {
  const { icon: Icon, className } = tones[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`flex items-start gap-3 rounded-control p-4 text-body ${className}`}>
      <Icon aria-hidden className="mt-0.5 size-5 shrink-0" />
      <div>{children}</div>
    </div>
  );
}
