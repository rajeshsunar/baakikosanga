"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { BookOpen, Bot, Package, RotateCcw, SendHorizontal, ShoppingCart, Wallet } from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { useLanguage } from "@/i18n/language";
import { assistantExamples, labels, type Label } from "@/i18n/labels";
import { ApiError } from "@/lib/api";
import type { AssistantCard, AssistantReply, AssistantStatus, PendingAction } from "@/types/api";
import { ActionCard } from "./ActionCard";
import { AssistantCards } from "./AssistantCards";

type Entry =
  | { id: string; role: "user"; text: string }
  | { id: string; role: "assistant"; text: string; cards: AssistantCard[]; action: PendingAction | null }
  | { id: string; role: "error"; label: Label | string };

const CONVERSATION_KEY = "baaki.assistant.conversation";

function errorLabel(caught: unknown): Label | string {
  if (caught instanceof ApiError) {
    if (caught.code === "assistant_busy") return labels.assistantBusy;
    if (caught.code === "assistant_limit_reached") return labels.assistantLimit;
    if (caught.code === "assistant_failed") return labels.assistantFailed;
    return caught.message;
  }
  return labels.assistantFailed;
}

/** Text assistant (Phase 6). Optional — everything it does is also on the normal screens. */
export function AssistantChat() {
  const { t } = useLanguage();
  const api = useApi();
  const { base } = useBusiness();
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [remaining, setRemaining] = useState<number | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    api<AssistantStatus>(`${base}/assistant/status`).then(
      (loaded) => {
        setStatus(loaded);
        setRemaining(loaded.remaining_today);
      },
      (caught: unknown) => setStatusError(caught instanceof Error ? caught.message : String(caught)),
    );
    // Continue a recent conversation in this tab (the server closes it after 30 idle minutes).
    setConversationId(sessionStorage.getItem(CONVERSATION_KEY));
  }, [api, base]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [entries, sending]);

  const send = useCallback(
    async (message: string) => {
      const trimmed = message.trim();
      if (!trimmed || sending) return;
      setText("");
      setSending(true);
      setEntries((current) => [...current, { id: `u-${Date.now()}`, role: "user", text: trimmed }]);
      try {
        const reply = await api<AssistantReply>(`${base}/assistant/messages`, {
          method: "POST",
          body: { text: trimmed, conversation_id: conversationId ?? undefined },
        });
        setConversationId(reply.conversation_id);
        sessionStorage.setItem(CONVERSATION_KEY, reply.conversation_id);
        setRemaining(reply.remaining_today);
        setEntries((current) => [
          // A new prepared record replaces any earlier one still waiting.
          ...current.map((entry) =>
            reply.pending_action && entry.role === "assistant" && entry.action?.status === "pending"
              ? { ...entry, action: { ...entry.action, status: "cancelled" as const } }
              : entry,
          ),
          {
            id: reply.message_id,
            role: "assistant",
            text: reply.text,
            cards: reply.cards,
            action: reply.pending_action,
          },
        ]);
      } catch (caught) {
        if (caught instanceof ApiError && caught.code === "assistant_not_configured") {
          setStatus((current) => (current ? { ...current, configured: false } : current));
        }
        setEntries((current) => [...current, { id: `e-${Date.now()}`, role: "error", label: errorLabel(caught) }]);
      } finally {
        setSending(false);
        inputRef.current?.focus();
      }
    },
    [api, base, conversationId, sending],
  );

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(text);
  }

  function newChat() {
    sessionStorage.removeItem(CONVERSATION_KEY);
    setConversationId(null);
    setEntries([]);
  }

  function updateAction(entryId: string, updated: PendingAction) {
    setEntries((current) =>
      current.map((entry) => (entry.id === entryId && entry.role === "assistant" ? { ...entry, action: updated } : entry)),
    );
  }

  if (statusError) return <Alert tone="error">{statusError}</Alert>;
  if (!status) return <p className="text-body text-ink-muted">{t(labels.loading)}</p>;
  if (!status.configured) return <AssistantOff />;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-heading font-medium">{t(labels.navAssistant)}</h1>
        {entries.length > 0 && (
          <button
            type="button"
            onClick={newChat}
            className="inline-flex min-h-11 items-center gap-2 rounded-control px-3 text-body text-terracotta-700"
          >
            <RotateCcw aria-hidden className="size-4" />
            {t(labels.newChat)}
          </button>
        )}
      </div>

      {entries.length === 0 && (
        <div className="flex flex-col gap-3">
          <p className="text-body">{t(labels.assistantIntro)}</p>
          <p className="text-caption text-ink-muted">{t(labels.tryAsking)}</p>
          <ul className="flex flex-col gap-2">
            {assistantExamples.map((example) => (
              <li key={example.en}>
                <button
                  type="button"
                  onClick={() => void send(t(example))}
                  className="min-h-12 w-full rounded-control border-2 border-border-strong bg-surface px-4 py-2 text-left text-body"
                >
                  {t(example)}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <ol aria-live="polite" className="flex flex-col gap-3">
        {entries.map((entry) => (
          <li key={entry.id}>
            {entry.role === "user" && (
              <p className="ml-auto w-fit max-w-[85%] rounded-card rounded-br-sm bg-terracotta-700 px-4 py-2 text-body whitespace-pre-wrap text-white">
                {entry.text}
              </p>
            )}
            {entry.role === "assistant" && (
              <div className="flex flex-col gap-2">
                <p className="flex w-fit max-w-[90%] items-start gap-2 rounded-card rounded-bl-sm bg-mint-100 px-4 py-2 text-body whitespace-pre-wrap">
                  <Bot aria-hidden className="mt-0.5 size-5 shrink-0 text-sage-700" />
                  <span>{entry.text}</span>
                </p>
                {entry.cards.length > 0 && <AssistantCards cards={entry.cards} />}
                {entry.action && (
                  <ActionCard action={entry.action} onChange={(updated) => updateAction(entry.id, updated)} />
                )}
              </div>
            )}
            {entry.role === "error" && (
              <Alert tone="error">{typeof entry.label === "string" ? entry.label : t(entry.label)}</Alert>
            )}
          </li>
        ))}
        {sending && (
          <li>
            <p className="flex w-fit items-center gap-2 rounded-card bg-mint-100 px-4 py-2 text-body text-ink-muted">
              <Bot aria-hidden className="size-5 animate-pulse" />
              {t(labels.thinking)}
            </p>
          </li>
        )}
      </ol>
      {/* Room for the input bar above the bottom navigation. */}
      <div ref={endRef} className="h-24" />

      <form
        onSubmit={submit}
        className="fixed inset-x-0 bottom-[calc(6rem+env(safe-area-inset-bottom))] z-10 mx-auto max-w-lg px-4"
      >
        <div className="flex items-end gap-2 rounded-card border-2 border-border-strong bg-surface p-2 shadow-md">
          <label htmlFor="assistant-input" className="sr-only">
            {t(labels.assistantPlaceholder)}
          </label>
          <textarea
            id="assistant-input"
            ref={inputRef}
            value={text}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void send(text);
              }
            }}
            rows={1}
            maxLength={1000}
            placeholder={t(labels.assistantPlaceholder)}
            className="max-h-32 min-h-12 flex-1 resize-none bg-transparent px-2 py-3 text-body outline-none"
          />
          <button
            type="submit"
            disabled={sending || !text.trim()}
            aria-label={t(labels.send)}
            className="flex size-12 shrink-0 items-center justify-center rounded-full bg-terracotta-700 text-white disabled:opacity-50"
          >
            <SendHorizontal aria-hidden className="size-5" />
          </button>
        </div>
        {remaining !== null && remaining <= 20 && (
          <p className="mt-1 text-center text-caption text-ink-muted">
            {t(labels.messagesLeft)}: {remaining}
          </p>
        )}
      </form>
    </div>
  );
}

/** No provider configured: say so plainly and offer the ordinary buttons. */
function AssistantOff() {
  const { t } = useLanguage();
  const links: { href: string; icon: typeof ShoppingCart; label: Label }[] = [
    { href: "/bookkeeping/new?type=sale", icon: ShoppingCart, label: labels.recordSale },
    { href: "/bookkeeping/new?type=expense", icon: Wallet, label: labels.addExpense },
    { href: "/inventory", icon: Package, label: labels.navStock },
    { href: "/bookkeeping", icon: BookOpen, label: labels.navHisab },
  ];
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-heading font-medium">{t(labels.navAssistant)}</h1>
      <Alert tone="info">
        <p className="font-medium">{t(labels.assistantOffTitle)}</p>
        <p>{t(labels.assistantOffBody)}</p>
      </Alert>
      <ul className="grid grid-cols-2 gap-3">
        {links.map(({ href, icon: Icon, label }) => (
          <li key={href}>
            <Link href={href} className="flex min-h-24 flex-col items-start gap-2 rounded-card bg-surface p-4 shadow-sm">
              <Icon aria-hidden className="size-6 text-terracotta-700" />
              <span className="text-body font-medium">{t(label)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
