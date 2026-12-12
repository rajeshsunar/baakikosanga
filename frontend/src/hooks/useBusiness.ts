"use client";

import { useSession } from "@/components/auth/SessionProvider";

/** The signed-in user's business and role. Only use inside the (app) shell,
 *  where SessionProvider guarantees a membership. */
export function useBusiness() {
  const { me } = useSession();
  const membership = me.membership;
  if (!membership) throw new Error("useBusiness() needs a business membership");
  return {
    business: membership.business,
    businessId: membership.business.id,
    role: membership.role,
    isOwner: membership.role === "owner",
    base: `/businesses/${membership.business.id}`,
  };
}
