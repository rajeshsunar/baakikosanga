"use client";

import { LogOut } from "lucide-react";
import { useSession } from "@/components/auth/SessionProvider";
import { BusinessForm } from "@/components/business/BusinessForm";
import { BilingualText } from "@/components/ui/BilingualText";
import { Button } from "@/components/ui/Button";
import { useApi } from "@/hooks/useApi";
import { labels } from "@/i18n/labels";
import type { Business, BusinessInput } from "@/types/api";
import { ProfileSection } from "./ProfileSection";
import { StaffSection } from "./StaffSection";

export default function SettingsPage() {
  const { me, reload, signOut } = useSession();
  const api = useApi();
  const membership = me.membership!; // guaranteed by <SessionProvider requireBusiness>
  const isOwner = membership.role === "owner";

  async function saveBusiness(payload: BusinessInput) {
    await api<Business>(`/businesses/${membership.business.id}`, { method: "PATCH", body: payload });
    await reload();
  }

  return (
    <div className="flex flex-col gap-8">
      <h1>
        <BilingualText label={labels.settings} size="heading" />
      </h1>

      <section aria-labelledby="business-heading" className="flex flex-col gap-4 rounded-card bg-surface p-4">
        <h2 id="business-heading" className="flex items-center justify-between gap-2">
          <BilingualText label={labels.businessProfile} size="heading" />
          <RoleBadge role={membership.role} />
        </h2>
        {!isOwner && (
          <p className="text-caption text-ink-muted">
            मालिकले मात्र परिवर्तन गर्न सक्छन् · Only the owner can change these details
          </p>
        )}
        <BusinessForm
          key={membership.business.updated_at}
          business={membership.business}
          readOnly={!isOwner}
          submitLabel={labels.save}
          onSubmit={saveBusiness}
        />
      </section>

      <ProfileSection />

      {isOwner && <StaffSection businessId={membership.business.id} />}

      <Button variant="secondary" fullWidth onClick={() => void signOut()}>
        <LogOut aria-hidden className="size-5" />
        {labels.logOut.ne} · {labels.logOut.en}
      </Button>
    </div>
  );
}

function RoleBadge({ role }: { role: "owner" | "staff" }) {
  const label = role === "owner" ? labels.owner : labels.staffRole;
  return (
    <span className={`rounded-full px-3 py-1 text-caption ${role === "owner" ? "bg-yellow-100" : "bg-mint-100"}`}>
      {label.ne} · {label.en}
    </span>
  );
}
