"use client";

import { useEffect, useState } from "react";
import { Download, Share, X } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { useLanguage } from "@/i18n/language";
import { labels } from "@/i18n/labels";

type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };

const DISMISSED_KEY = "baaki.install.dismissed";

/**
 * "Put the app on your home screen." Android/Chrome: our own button for the
 * browser's install prompt. iPhone Safari has no prompt, so it explains
 * Share → Add to Home Screen. Hidden once installed or dismissed.
 */
export function InstallPrompt() {
  const { t } = useLanguage();
  const [event, setEvent] = useState<InstallEvent | null>(null);
  const [ios, setIos] = useState(false);
  const [hidden, setHidden] = useState(true);

  useEffect(() => {
    const standalone =
      window.matchMedia("(display-mode: standalone)").matches || (navigator as { standalone?: boolean }).standalone === true;
    if (standalone || localStorage.getItem(DISMISSED_KEY)) return;
    const isIos = /iphone|ipad|ipod/i.test(navigator.userAgent) && !/crios|fxios/i.test(navigator.userAgent);
    // Reading the device once on mount is the point here.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setIos(isIos);
    if (isIos) setHidden(false);
    const capture = (e: Event) => {
      e.preventDefault();
      setEvent(e as InstallEvent);
      setHidden(false);
    };
    const installed = () => setHidden(true);
    window.addEventListener("beforeinstallprompt", capture);
    window.addEventListener("appinstalled", installed);
    return () => {
      window.removeEventListener("beforeinstallprompt", capture);
      window.removeEventListener("appinstalled", installed);
    };
  }, []);

  if (hidden || (!event && !ios)) return null;

  function dismiss() {
    localStorage.setItem(DISMISSED_KEY, "1");
    setHidden(true);
  }

  async function install() {
    if (!event) return;
    await event.prompt();
    const { outcome } = await event.userChoice;
    setEvent(null);
    if (outcome === "accepted") setHidden(true);
  }

  return (
    <section className="relative rounded-card border-2 border-terracotta-700 bg-surface p-4 pr-12" aria-labelledby="install-title">
      <button
        type="button"
        onClick={dismiss}
        aria-label={t(labels.close)}
        className="absolute top-1 right-1 flex size-11 items-center justify-center text-ink-muted"
      >
        <X aria-hidden className="size-5" />
      </button>
      <h2 id="install-title" className="text-body-lg font-medium">
        {t(labels.installTitle)}
      </h2>
      {ios ? (
        <p className="mt-1 flex flex-wrap items-center gap-1 text-body">
          {t(labels.installIosBefore)} <Share aria-label="Share" className="inline size-5" /> {t(labels.installIosAfter)}
        </p>
      ) : (
        <>
          <p className="mt-1 text-body">{t(labels.installBody)}</p>
          <Button className="mt-3" onClick={() => void install()}>
            <Download aria-hidden className="size-5" />
            {t(labels.installButton)}
          </Button>
        </>
      )}
    </section>
  );
}
