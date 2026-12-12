import type { ReactNode } from "react";
import { CircleAlert, CircleCheck } from "lucide-react";

interface AlertProps {
  tone: "error" | "success";
  children: ReactNode;
}

/** Message box — always icon + text, never colour alone. */
export function Alert({ tone, children }: AlertProps) {
  const Icon = tone === "error" ? CircleAlert : CircleCheck;
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`flex items-start gap-3 rounded-control p-4 text-body ${
        tone === "error" ? "bg-rose-100 text-error-600" : "bg-mint-100 text-sage-700"
      }`}
    >
      <Icon aria-hidden className="mt-0.5 size-5 shrink-0" />
      <div>{children}</div>
    </div>
  );
}
