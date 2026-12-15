"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ChevronLeft, ChevronRight, LogOut, RefreshCw, Store, UserRound, type LucideIcon } from "lucide-react";
import { useSession } from "@/components/auth/SessionProvider";
import { BusinessForm } from "@/components/business/BusinessForm";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { LabelText } from "@/components/ui/LabelText";
import { useApi } from "@/hooks/useApi";
import { useLanguage } from "@/i18n/language";
import { labels } from "@/i18n/labels";
import type { Business, BusinessInput } from "@/types/api";

type Path = "choose" | "owner" | "staff";

/** How often the staff screen checks whether the owner has added them. */
const STAFF_CHECK_MS = 15_000;

/**
 * First screen for a signed-in user with no business. Owners create their
 * shop; staff don't — they wait for the owner to add their email, so a staff
 * member can never end up owning a separate, empty shop by mistake.
 */
export function Onboarding() {
  const { t, language } = useLanguage();
  const router = useRouter();
  const api = useApi();
  const { me, reload, signOut } = useSession();
  const [path, setPath] = useState<Path>("choose");
  const firstName = me.user.full_name?.split(" ")[0];

  async function createBusiness(payload: BusinessInput) {
    await api<Business>("/businesses", { method: "POST", body: payload });
    // Keep the language chosen on the login page (a new profile starts as Nepali).
    if (language !== me.user.preferred_language) {
      await api("/me", { method: "PATCH", body: { preferred_language: language } });
    }
    router.replace("/dashboard");
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-title">
          {t({ ne: "नमस्ते", en: "Hello" })}
          {firstName ? `, ${firstName}` : ""} 🙏
        </h1>
        {path === "owner" ? (
          <LabelText label={labels.setUpBusiness} size="heading" />
        ) : path === "choose" ? (
          <p className="text-heading">{t({ ne: "तपाईं को हुनुहुन्छ?", en: "Which one are you?" })}</p>
        ) : null}
      </div>

      {path === "choose" && (
        <div className="flex flex-col gap-3">
          <Choice
            icon={Store}
            title={t({ ne: "मेरो आफ्नै पसल छ", en: "I own a shop" })}
            body={t({ ne: "पसलको विवरण भरेर सुरु गर्नुहोस्।", en: "Set up your shop and start." })}
            onClick={() => setPath("owner")}
          />
          <Choice
            icon={UserRound}
            title={t({ ne: "म कर्मचारी हुँ", en: "I work at a shop (staff)" })}
            body={t({ ne: "पसलको विवरण भर्नु पर्दैन — मालिकले थपिदिनुहुन्छ।", en: "No shop details needed — the owner adds you." })}
            onClick={() => setPath("staff")}
          />
        </div>
      )}

      {path === "owner" && (
        <>
          <BackButton onClick={() => setPath("choose")} />
          <BusinessForm submitLabel={labels.getStarted} onSubmit={createBusiness} />
        </>
      )}

      {path === "staff" && (
        <StaffWaiting email={me.user.email} reload={reload} signOut={signOut} onBack={() => setPath("choose")} />
      )}
    </div>
  );
}

function Choice({ icon: Icon, title, body, onClick }: { icon: LucideIcon; title: string; body: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex min-h-20 items-center gap-4 rounded-card bg-surface p-4 text-left shadow-sm active:bg-yellow-100"
    >
      <Icon aria-hidden className="size-8 shrink-0 text-terracotta-700" />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="text-body-lg font-semibold">{title}</span>
        <span className="text-caption text-ink-muted">{body}</span>
      </span>
      <ChevronRight aria-hidden className="size-5 shrink-0 text-ink-muted" />
    </button>
  );
}

function BackButton({ onClick }: { onClick: () => void }) {
  const { t } = useLanguage();
  return (
    <button type="button" onClick={onClick} className="flex min-h-12 items-center gap-1 self-start text-body text-terracotta-700">
      <ChevronLeft aria-hidden className="size-5" />
      {t({ ne: "पछाडि", en: "Back" })}
    </button>
  );
}

function StaffWaiting({
  email,
  reload,
  signOut,
  onBack,
}: {
  email: string | null;
  reload: () => Promise<void>;
  signOut: () => Promise<void>;
  onBack: () => void;
}) {
  const { t } = useLanguage();
  const [checking, setChecking] = useState(false);
  const [checkedOnce, setCheckedOnce] = useState(false);

  // Look again now and then; reload() opens the shop as soon as the owner has added this email.
  useEffect(() => {
    const timer = window.setInterval(() => void reload(), STAFF_CHECK_MS);
    return () => window.clearInterval(timer);
  }, [reload]);

  async function checkNow() {
    setChecking(true);
    try {
      await reload();
    } finally {
      setChecking(false);
      setCheckedOnce(true);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <BackButton onClick={onBack} />
      <section className="flex flex-col gap-3 rounded-card bg-surface p-4">
        <h2 className="text-heading">{t({ ne: "पसलको मालिकलाई भन्नुहोस्", en: "Ask your shop owner" })}</h2>
        <p className="text-body">
          {t({
            ne: "मालिकले आफ्नो एपमा सेटिङ → कर्मचारीमा गएर यो इमेल थप्नुहोस्:",
            en: "The owner opens Settings → Staff in their app and adds this email:",
          })}
        </p>
        <p className="break-all rounded-control bg-yellow-100 px-3 py-2 text-body-lg font-semibold">{email}</p>
        <p className="text-caption text-ink-muted">
          {t({
            ne: "थपिएपछि यो पेज आफैँ पसलमा खुल्छ। पसलको विवरण भर्नु पर्दैन।",
            en: "Once added, this page opens the shop by itself. You don't need to fill in any shop details.",
          })}
        </p>
      </section>

      {checkedOnce && !checking && (
        <Alert tone="info">{t({ ne: "अझै थपिएको छैन।", en: "Not added yet." })}</Alert>
      )}

      <Button fullWidth loading={checking} onClick={() => void checkNow()}>
        <RefreshCw aria-hidden className="size-5" />
        {t({ ne: "फेरि जाँच्नुहोस्", en: "Check again" })}
      </Button>
      <Button variant="ghost" fullWidth onClick={() => void signOut()}>
        <LogOut aria-hidden className="size-5" />
        {t({ ne: "अर्को इमेलले खोल्नुहोस् (लग आउट)", en: "Use a different email (log out)" })}
      </Button>
    </div>
  );
}
