"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import type { AuthError } from "@supabase/supabase-js";
import { Alert } from "@/components/ui/Alert";
import { LabelText } from "@/components/ui/LabelText";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/TextField";
import { labels } from "@/i18n/labels";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";
import { isSupabaseConfigured } from "@/lib/supabase/env";
import { useLanguage, type Translate } from "@/i18n/language";

type Mode = "login" | "signup";

const MIN_PASSWORD = 8;

/** Friendly versions of the Supabase errors users actually hit. */
function describeAuthError(error: AuthError, t: Translate): string {
  switch (error.code) {
    case "invalid_credentials":
      return t({ ne: "इमेल वा पासवर्ड मिलेन।", en: "Email or password is incorrect." });
    case "user_already_exists":
    case "email_exists":
      return t({ ne: "यो इमेलको खाता पहिले नै छ — लग इन गर्नुहोस्।", en: "An account with this email already exists — please log in." });
    case "email_not_confirmed":
      return t({ ne: "पहिले इमेलमा आएको लिंक थिच्नुहोस्।", en: "Please confirm your email first — check your inbox." });
    case "weak_password":
      return t({ ne: `पासवर्ड कम्तीमा ${MIN_PASSWORD} अक्षरको हुनुपर्छ।`, en: `Password must be at least ${MIN_PASSWORD} characters.` });
    case "over_request_rate_limit":
      return t({ ne: "धेरै प्रयास भयो, केही बेरपछि फेरि गर्नुहोस्।", en: "Too many attempts — please wait a moment." });
    case "over_email_send_rate_limit":
      // Supabase's built-in mailer allows only a few emails per hour per project.
      return t({ ne: "अहिले इमेल पठाउन सकिएन, करिब एक घण्टापछि फेरि प्रयास गर्नुहोस्।", en: "We couldn't send the confirmation email right now — please try again in about an hour." });
    default:
      return error.message;
  }
}

interface LoginFormProps {
  next: string;
  callbackFailed: boolean;
}

export function LoginForm({ next, callbackFailed }: LoginFormProps) {
  const { t } = useLanguage();
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState<"form" | "google" | null>(null);
  const [error, setError] = useState<string | null>(
    callbackFailed ? t({ ne: "लग इन पूरा भएन, फेरि प्रयास गर्नुहोस्।", en: "Sign-in didn't complete — please try again." }) : null,
  );
  const [checkEmail, setCheckEmail] = useState(false);

  if (!isSupabaseConfigured) {
    return (
      <Alert tone="error">
        Sign-in isn&apos;t configured yet. Add the Supabase keys to <code>frontend/.env.local</code> (see README).
      </Alert>
    );
  }

  const callbackUrl = (after: string) => `${window.location.origin}/auth/callback?next=${encodeURIComponent(after)}`;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy("form");
    const auth = getSupabaseBrowserClient().auth;

    if (mode === "login") {
      const { error: signInError } = await auth.signInWithPassword({ email, password });
      setBusy(null);
      if (signInError) return setError(describeAuthError(signInError, t));
      router.replace(next);
      router.refresh();
      return;
    }

    const { data, error: signUpError } = await auth.signUp({
      email,
      password,
      options: { emailRedirectTo: callbackUrl("/onboarding"), data: { full_name: fullName.trim() } },
    });
    setBusy(null);
    if (signUpError) return setError(describeAuthError(signUpError, t));
    if (data.session) {
      // Email confirmation is off for this project — signed in immediately.
      router.replace("/onboarding");
      router.refresh();
    } else {
      setCheckEmail(true);
    }
  }

  async function handleGoogle() {
    setError(null);
    setBusy("google");
    const { error: oauthError } = await getSupabaseBrowserClient().auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: callbackUrl(next) },
    });
    // On success the browser leaves for Google; we only get here on failure.
    if (oauthError) {
      setBusy(null);
      setError(describeAuthError(oauthError, t));
    }
  }

  if (checkEmail) {
    return (
      <Alert tone="success">
        <p>
          {t({
            ne: `${email} मा पठाइएको लिंक थिचेर खाता पक्का गर्नुहोस्।`,
            en: `We sent a confirmation link to ${email}. Open it to finish creating your account.`,
          })}
        </p>
      </Alert>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div role="tablist" aria-label={`${t(labels.logIn)} / ${t(labels.signUp)}`} className="grid grid-cols-2 gap-1 rounded-control bg-sage-50 p-1">
        {(["login", "signup"] as const).map((tab) => (
          <button
            key={tab}
            type="button"
            role="tab"
            aria-selected={mode === tab}
            onClick={() => {
              setMode(tab);
              setError(null);
            }}
            className={`min-h-12 rounded-control ${mode === tab ? "bg-surface font-medium shadow-sm" : "text-ink-muted"}`}
          >
            <LabelText label={tab === "login" ? labels.logIn : labels.signUp} className="items-center" />
          </button>
        ))}
      </div>

      <Button variant="secondary" fullWidth onClick={handleGoogle} loading={busy === "google"} disabled={busy !== null}>
        <GoogleMark />
        <LabelText label={labels.continueWithGoogle} className="items-start" />
      </Button>

      <div className="flex items-center gap-3 text-caption text-ink-muted" aria-hidden>
        <span className="h-px flex-1 bg-sage-300" />
        {t({ ne: "वा", en: "or" })}
        <span className="h-px flex-1 bg-sage-300" />
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-4" noValidate={false}>
        {mode === "signup" && (
          <TextField
            label={labels.yourName}
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            autoComplete="name"
            maxLength={120}
            required
          />
        )}
        <TextField
          label={labels.email}
          type="email"
          inputMode="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          required
        />
        <TextField
          label={labels.password}
          type="password"
          autoComplete={mode === "login" ? "current-password" : "new-password"}
          minLength={mode === "signup" ? MIN_PASSWORD : undefined}
          hint={mode === "signup" ? t({ ne: `कम्तीमा ${MIN_PASSWORD} अक्षर`, en: `At least ${MIN_PASSWORD} characters` }) : undefined}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
        />

        {error && <Alert tone="error">{error}</Alert>}

        <Button type="submit" fullWidth loading={busy === "form"} disabled={busy !== null}>
          {mode === "login" ? t(labels.logIn) : t(labels.signUp)}
        </Button>
      </form>
    </div>
  );
}

function GoogleMark() {
  return (
    <svg aria-hidden viewBox="0 0 48 48" className="size-6 shrink-0">
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3 0 5.8 1.1 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
      <path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3 0 5.8 1.1 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
    </svg>
  );
}
