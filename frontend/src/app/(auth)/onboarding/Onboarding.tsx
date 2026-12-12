"use client";

import { useRouter } from "next/navigation";
import { useSession } from "@/components/auth/SessionProvider";
import { BusinessForm } from "@/components/business/BusinessForm";
import { LabelText } from "@/components/ui/LabelText";
import { useApi } from "@/hooks/useApi";
import { useLanguage } from "@/i18n/language";
import { labels } from "@/i18n/labels";
import type { Business, BusinessInput } from "@/types/api";

export function Onboarding() {
  const { t, language } = useLanguage();
  const router = useRouter();
  const api = useApi();
  const { me } = useSession();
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
        <LabelText label={labels.setUpBusiness} size="heading" />
      </div>
      <BusinessForm submitLabel={labels.getStarted} onSubmit={createBusiness} />
    </div>
  );
}
