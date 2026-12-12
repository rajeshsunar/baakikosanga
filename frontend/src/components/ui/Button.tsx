import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Loader2 } from "lucide-react";

type Variant = "primary" | "secondary" | "danger" | "ghost";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  loading?: boolean;
  fullWidth?: boolean;
  children: ReactNode;
}

const variants: Record<Variant, string> = {
  // white on terracotta-700 = 5.36:1
  primary: "bg-terracotta-700 text-white hover:bg-terracotta-700/90",
  secondary: "border-2 border-border-strong bg-surface text-ink hover:bg-sage-50",
  // white on error-600 = 6.66:1
  danger: "bg-error-600 text-white hover:bg-error-600/90",
  ghost: "text-terracotta-700 hover:bg-sage-50",
};

export function Button({
  variant = "primary",
  loading = false,
  fullWidth = false,
  disabled,
  className = "",
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      type="button"
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`inline-flex min-h-14 items-center justify-center gap-2 rounded-control px-5 text-body-lg font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
        variants[variant]
      } ${fullWidth ? "w-full" : ""} ${className}`}
      {...props}
    >
      {loading && <Loader2 aria-hidden className="size-5 animate-spin" />}
      {children}
    </button>
  );
}
