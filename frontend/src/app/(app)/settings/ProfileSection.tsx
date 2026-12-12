"use client";

import { useState, type FormEvent } from "react";
import { useSession } from "@/components/auth/SessionProvider";
import { Alert } from "@/components/ui/Alert";
import { LabelText } from "@/components/ui/LabelText";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { labels } from "@/i18n/labels";
import type { Language, User } from "@/types/api";
import { useLanguage } from "@/i18n/language";

const languages: { value: Language; label: string }[] = [
  { value: "ne", label: "नेपाली" },
  { value: "en", label: "English" },
];

export function ProfileSection() {
  const { t } = useLanguage();
  const { me, reload } = useSession();
  const api = useApi();
  const [fullName, setFullName] = useState(me.user.full_name ?? "");
  const [language, setLanguage] = useState<Language>(me.user.preferred_language);
  const [status, setStatus] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setStatus("saving");
    setError(null);
    try {
      await api<User>("/me", {
        method: "PATCH",
        body: { full_name: fullName.trim() || null, preferred_language: language },
      });
      await reload();
      setStatus("saved");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
      setStatus("idle");
    }
  }

  return (
    <section aria-labelledby="profile-heading" className="rounded-card bg-surface p-4">
      <h2 id="profile-heading" className="mb-1">
        <LabelText label={labels.myProfile} size="heading" />
      </h2>
      <p className="mb-4 text-caption text-ink-muted">{me.user.email}</p>

      <form onSubmit={handleSubmit} className="flex flex-col gap-5">
        <TextField
          label={labels.yourName}
          value={fullName}
          onChange={(event) => {
            setFullName(event.target.value);
            setStatus("idle");
          }}
          autoComplete="name"
          maxLength={120}
        />

        <div role="radiogroup" aria-label={t(labels.language)} className="flex flex-col gap-2">
          <LabelText label={labels.language} />
          <div className="grid grid-cols-2 gap-2">
            {languages.map(({ value, label }) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={language === value}
                onClick={() => {
                  setLanguage(value);
                  setStatus("idle");
                }}
                className={`min-h-14 rounded-control border-2 ${
                  language === value ? "border-terracotta-700 bg-yellow-100 font-medium" : "border-transparent bg-sage-50"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {error && <Alert tone="error">{error}</Alert>}
        {status === "saved" && <Alert tone="success">{t({ ne: "सेभ भयो", en: "Saved" })}</Alert>}

        <Button type="submit" variant="secondary" fullWidth loading={status === "saving"}>
          {t(labels.save)}
        </Button>
      </form>
    </section>
  );
}
