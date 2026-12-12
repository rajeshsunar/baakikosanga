"use client";

import { useRouter } from "next/navigation";
import { useSession } from "@/components/auth/SessionProvider";
import { BusinessForm } from "@/components/business/BusinessForm";
import { BilingualText } from "@/components/ui/BilingualText";
import { useApi } from "@/hooks/useApi";
import { labels } from "@/i18n/labels";
import type { Business, BusinessInput } from "@/types/api";

export function Onboarding() {
  const router = useRouter();
  const api = useApi();
  const { me } = useSession();
  const firstName = me.user.full_name?.split(" ")[0];

  async function createBusiness(payload: BusinessInput) {
    await api<Business>("/businesses", { method: "POST", body: payload });
    router.replace("/dashboard");
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-title" lang="ne">
          नमस्ते{firstName ? `, ${firstName}` : ""} 🙏
        </h1>
        <BilingualText label={labels.setUpBusiness} size="heading" />
      </div>
      <BusinessForm submitLabel={labels.getStarted} onSubmit={createBusiness} />
    </div>
  );
}
