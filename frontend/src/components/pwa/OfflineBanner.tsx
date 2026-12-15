"use client";

import { useSyncExternalStore } from "react";
import { WifiOff } from "lucide-react";
import { useLanguage } from "@/i18n/language";
import { labels } from "@/i18n/labels";
import { offlineStore } from "@/lib/offline";

function time(ms: number, language: string): string {
  return new Intl.DateTimeFormat(language === "en" ? "en-IN" : "ne-NP", {
    timeZone: "Asia/Kathmandu",
    hour: "numeric",
    minute: "2-digit",
    day: "numeric",
    month: "short",
  }).format(ms);
}

/** "Offline — last updated 10:42 — nothing can be saved now." Shown above every screen. */
export function OfflineBanner() {
  const { t, language } = useLanguage();
  const { offline, staleSince } = useSyncExternalStore(offlineStore.subscribe, offlineStore.get, () => offlineStore.serverState);
  if (!offline) return null;
  return (
    <div role="status" className="sticky top-0 z-20 flex items-start gap-2 bg-yellow-100 px-4 py-2 text-body text-ink">
      <WifiOff aria-hidden className="mt-0.5 size-5 shrink-0" />
      <p>
        <span className="font-medium">{t(labels.offlineTitle)}</span>{" "}
        {staleSince ? `${t(labels.lastUpdated)} ${time(staleSince, language)}. ` : ""}
        {t(labels.offlineNoSaving)}
      </p>
    </div>
  );
}
