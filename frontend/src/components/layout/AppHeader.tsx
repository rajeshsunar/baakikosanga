"use client";

import Link from "next/link";
import { Settings } from "lucide-react";
import { useSession } from "@/components/auth/SessionProvider";
import { labels } from "@/i18n/labels";
import { localName, useLanguage } from "@/i18n/language";

export function AppHeader() {
  const { t } = useLanguage();
  const { me } = useSession();
  const business = me.membership?.business;

  return (
    <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-sage-300/40 bg-canvas/95 px-4 py-3 backdrop-blur">
      <div className="min-w-0">
        <p className="text-heading font-bold leading-none" lang="ne">
          <span className="text-terracotta-500">बाँकी</span>
          <span className="text-sage-500">कोसँग</span>
        </p>
        <p className="mt-1 truncate text-caption text-ink-muted">{business && t(localName(business))}</p>
      </div>
      <Link
        href="/settings"
        className="flex size-12 shrink-0 items-center justify-center rounded-full text-ink-muted hover:bg-sage-50"
      >
        <Settings aria-hidden className="size-6" />
        <span className="sr-only">
          {t(labels.settings)}
        </span>
      </Link>
    </header>
  );
}
