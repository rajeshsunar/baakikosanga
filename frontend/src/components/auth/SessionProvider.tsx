"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { setLanguage, useLanguage } from "@/i18n/language";
import { claimSavedDataFor, clearSavedData } from "@/lib/offline";
import { ApiError, apiRequest } from "@/lib/api";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";
import { isSupabaseConfigured } from "@/lib/supabase/env";
import type { Me } from "@/types/api";

interface Session {
  me: Me;
  /** A fresh access token for backend calls (supabase-js refreshes it automatically). */
  getToken: () => Promise<string>;
  /** Re-fetch /me after changing the profile or business. */
  reload: () => Promise<void>;
  signOut: () => Promise<void>;
}

const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession must be used inside <SessionProvider>");
  return session;
}

interface SessionProviderProps {
  children: ReactNode;
  /** Send users without a business to onboarding (true inside the main app). */
  requireBusiness: boolean;
}

/**
 * Loads the signed-in user and their business once, and shares it with every
 * page. Handles the three "not ready" cases: signed out → /login,
 * no business yet → /onboarding, already has a business → away from onboarding.
 */
export function SessionProvider({ children, requireBusiness }: SessionProviderProps) {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { t } = useLanguage();

  const getToken = useCallback(async () => {
    const { data } = await getSupabaseBrowserClient().auth.getSession();
    const token = data.session?.access_token;
    if (!token) throw new ApiError(401, "Not signed in");
    return token;
  }, []);

  const signOut = useCallback(async () => {
    await clearSavedData();
    await getSupabaseBrowserClient().auth.signOut();
    router.replace("/login");
    router.refresh();
  }, [router]);

  const reload = useCallback(async () => {
    try {
      const loaded = await apiRequest<Me>("/me", { token: await getToken() });
      setError(null);
      if (requireBusiness && !loaded.membership) {
        router.replace("/onboarding");
        return;
      }
      if (!requireBusiness && loaded.membership) {
        router.replace("/dashboard");
        return;
      }
      // Inside the app the saved profile language decides. During onboarding the
      // choice made on the login page stays, and is saved with the new business.
      if (requireBusiness) setLanguage(loaded.user.preferred_language);
      // Saved offline copies belong to this user only.
      await claimSavedDataFor(loaded.user.id);
      setMe(loaded);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        await signOut();
        return;
      }
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, [getToken, requireBusiness, router, signOut]);

  useEffect(() => {
    if (!isSupabaseConfigured) return;
    // Loading /me on mount is the point of this provider.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void reload();
    const { data } = getSupabaseBrowserClient().auth.onAuthStateChange((event) => {
      if (event === "SIGNED_OUT") {
        void clearSavedData();
        router.replace("/login");
      }
    });
    return () => data.subscription.unsubscribe();
  }, [reload, router]);

  const value = useMemo(() => (me ? { me, getToken, reload, signOut } : null), [me, getToken, reload, signOut]);

  if (!isSupabaseConfigured) {
    return (
      <Notice>
        Sign-in isn&apos;t configured yet. Add <code>NEXT_PUBLIC_SUPABASE_URL</code> and{" "}
        <code>NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY</code> to <code>frontend/.env.local</code> (see README).
      </Notice>
    );
  }
  if (error) {
    return (
      <Notice>
        <span role="alert">
          {t({ ne: "खाता खोल्न सकिएन:", en: "Couldn't load your account:" })} {error}
        </span>
        <button type="button" onClick={() => void reload()} className="mt-4 min-h-12 rounded-control bg-terracotta-700 px-6 text-white">
          {t({ ne: "फेरि प्रयास गर्नुहोस्", en: "Try again" })}
        </button>
      </Notice>
    );
  }
  if (!value) {
    return (
      <Notice>
        <Loader2 aria-hidden className="size-8 animate-spin text-terracotta-700" />
        <span className="sr-only">Loading</span>
      </Notice>
    );
  }
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center px-6 text-center text-body text-ink-muted">
      {children}
    </div>
  );
}
