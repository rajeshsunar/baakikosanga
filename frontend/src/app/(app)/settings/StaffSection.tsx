"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { UserPlus } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { LabelText } from "@/components/ui/LabelText";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/TextField";
import { useApi } from "@/hooks/useApi";
import { labels } from "@/i18n/labels";
import type { Member } from "@/types/api";
import { useLanguage } from "@/i18n/language";

/** Owner-only: add staff by email and turn their access off/on. */
export function StaffSection({ businessId }: { businessId: string }) {
  const { t } = useLanguage();
  const api = useApi();
  const [members, setMembers] = useState<Member[] | null>(null);
  const [email, setEmail] = useState("");
  const [adding, setAdding] = useState(false);
  const [pendingUser, setPendingUser] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setMembers(await api<Member[]>(`/businesses/${businessId}/members`));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, [api, businessId]);

  useEffect(() => {
    // Fetching the member list on mount.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  async function addStaff(event: FormEvent) {
    event.preventDefault();
    setAdding(true);
    setError(null);
    setNotice(null);
    try {
      const added = await api<Member>(`/businesses/${businessId}/members`, { method: "POST", body: { email: email.trim() } });
      setNotice(`${added.full_name ?? added.email} — ${t({ ne: "कर्मचारी थपियो", en: "added as staff" })}`);
      setEmail("");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setAdding(false);
    }
  }

  async function setActive(member: Member, isActive: boolean) {
    setPendingUser(member.user_id);
    setError(null);
    setNotice(null);
    try {
      await api<Member>(`/businesses/${businessId}/members/${member.user_id}`, { method: "PATCH", body: { is_active: isActive } });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setPendingUser(null);
    }
  }

  return (
    <section aria-labelledby="staff-heading" className="flex flex-col gap-4 rounded-card bg-surface p-4">
      <h2 id="staff-heading">
        <LabelText label={labels.staff} size="heading" />
      </h2>
      <p className="text-caption text-ink-muted">
        {t({
          ne: "कर्मचारीले बिक्री र खर्च लेख्न र स्टक हेर्न सक्छन्। पहिले उहाँले आफ्नै खाता खोल्नुपर्छ।",
          en: "Staff can record sales and expenses and view stock. They must create their own account first.",
        })}
      </p>

      {members === null && !error && <p className="text-body text-ink-muted">…</p>}
      {members && (
        <ul className="flex flex-col divide-y divide-sage-300/40">
          {members.map((member) => (
            <li key={member.user_id} className="flex min-h-16 items-center justify-between gap-3 py-2">
              <div className="min-w-0">
                <p className={`truncate text-body ${member.is_active ? "" : "text-ink-muted line-through"}`}>
                  {member.full_name ?? member.email}
                </p>
                <p className="truncate text-caption text-ink-muted">
                  {member.role === "owner" ? t(labels.owner) : member.email}
                  {!member.is_active && ` · ${t({ ne: "हटाइएको", en: "removed" })}`}
                </p>
              </div>
              {member.role === "staff" && (
                <Button
                  variant={member.is_active ? "ghost" : "secondary"}
                  className="min-h-12 shrink-0 px-3 text-body"
                  loading={pendingUser === member.user_id}
                  onClick={() => void setActive(member, !member.is_active)}
                >
                  {member.is_active ? t({ ne: "हटाउनुहोस्", en: "Remove" }) : t({ ne: "फर्काउनुहोस्", en: "Restore" })}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={addStaff} className="flex flex-col gap-3">
        <TextField
          label={labels.staffEmail}
          type="email"
          inputMode="email"
          autoComplete="off"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          required
        />
        <Button type="submit" variant="secondary" fullWidth loading={adding}>
          <UserPlus aria-hidden className="size-5" />
          {t(labels.addStaff)}
        </Button>
      </form>

      {error && <Alert tone="error">{error}</Alert>}
      {notice && <Alert tone="success">{notice}</Alert>}
    </section>
  );
}
