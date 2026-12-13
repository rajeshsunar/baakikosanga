"use client";

import { useState } from "react";
import { LogOut } from "lucide-react";
import { useSession } from "@/components/auth/SessionProvider";
import { BusinessForm } from "@/components/business/BusinessForm";
import { LabelText } from "@/components/ui/LabelText";
import { Button } from "@/components/ui/Button";
import { useApi } from "@/hooks/useApi";
import { labels } from "@/i18n/labels";
import type { Business, BusinessInput } from "@/types/api";
import { ProfileSection } from "./ProfileSection";
import { StaffSection } from "./StaffSection";
import { useLanguage } from "@/i18n/language";

export default function SettingsPage() {
  const { t } = useLanguage();
  const { me, reload, signOut } = useSession();
  const api = useApi();
  const membership = me.membership!; // guaranteed by <SessionProvider requireBusiness>
  const [businessSaved, setBusinessSaved] = useState(false);
  const isOwner = membership.role === "owner";

  async function saveBusiness(payload: BusinessInput) {
    await api<Business>(`/businesses/${membership.business.id}`, { method: "PATCH", body: payload });
    // The reload re-creates the form (keyed by updated_at) with the saved data;
    // tell the new form to keep showing "Saved".
    setBusinessSaved(true);
    await reload();
  }

  return (
    <div className="flex flex-col gap-8">
      <h1>
        <LabelText label={labels.settings} size="heading" />
      </h1>

      <section aria-labelledby="business-heading" className="flex flex-col gap-4 rounded-card bg-surface p-4">
        <h2 id="business-heading" className="flex items-center justify-between gap-2">
          <LabelText label={labels.businessProfile} size="heading" />
          <RoleBadge role={membership.role} />
        </h2>
        {!isOwner && (
          <p className="text-caption text-ink-muted">
            {t({ ne: "मालिकले मात्र परिवर्तन गर्न सक्छन्", en: "Only the owner can change these details" })}
          </p>
        )}
        <BusinessForm
          key={membership.business.updated_at}
          business={membership.business}
          readOnly={!isOwner}
          submitLabel={labels.save}
          onSubmit={saveBusiness}
          justSaved={businessSaved}
        />
      </section>

      <ProfileSection />

      {isOwner && <StaffSection businessId={membership.business.id} />}

      <Button variant="secondary" fullWidth onClick={() => void signOut()}>
        <LogOut aria-hidden className="size-5" />
        {t(labels.logOut)}
      </Button>
    </div>
  );
}

function RoleBadge({ role }: { role: "owner" | "staff" }) {
  const { t } = useLanguage();
  const label = role === "owner" ? labels.owner : labels.staffRole;
  return (
    <span className={`rounded-full px-3 py-1 text-caption ${role === "owner" ? "bg-yellow-100" : "bg-mint-100"}`}>
      {t(label)}
    </span>
  );
}
