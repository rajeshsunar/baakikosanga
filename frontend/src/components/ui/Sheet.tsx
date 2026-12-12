"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import type { Label } from "@/i18n/labels";
import { useLanguage } from "@/i18n/language";
import { LabelText } from "./LabelText";

interface SheetProps {
  open: boolean;
  onClose: () => void;
  title: Label;
  children: ReactNode;
}

/**
 * Bottom sheet built on the native <dialog>: focus is trapped, Escape and
 * the back gesture close it, and screen readers announce it as a dialog.
 */
export function Sheet({ open, onClose, title, children }: SheetProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const { t } = useLanguage();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(event) => {
        if (event.target === ref.current) onClose(); // tap on the backdrop
      }}
      className="fixed inset-x-0 top-auto bottom-0 mx-auto mb-0 max-h-[92dvh] w-full max-w-lg overflow-y-auto rounded-t-sheet bg-canvas text-ink backdrop:bg-ink/40"
    >
      {open && (
        <div className="flex flex-col gap-4 p-4 pb-8">
          <div className="flex items-start justify-between gap-3">
            <h2>
              <LabelText label={title} size="heading" />
            </h2>
            <button
              type="button"
              onClick={onClose}
              className="flex size-12 shrink-0 items-center justify-center rounded-full text-ink-muted hover:bg-sage-50"
            >
              <X aria-hidden className="size-6" />
              <span className="sr-only">{t({ ne: "बन्द", en: "Close" })}</span>
            </button>
          </div>
          {children}
        </div>
      )}
    </dialog>
  );
}
