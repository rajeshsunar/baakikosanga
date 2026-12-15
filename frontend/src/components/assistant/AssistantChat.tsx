"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import Link from "next/link";
import {
  BookOpen,
  Bot,
  Mic,
  MicOff,
  Package,
  Pencil,
  RotateCcw,
  SendHorizontal,
  ShoppingCart,
  Square,
  Volume2,
  Wallet,
  X,
} from "lucide-react";
import { Alert } from "@/components/ui/Alert";
import { useApi } from "@/hooks/useApi";
import { useBusiness } from "@/hooks/useBusiness";
import { useSpeech } from "@/hooks/useSpeech";
import { useLanguage } from "@/i18n/language";
import { assistantExamples, labels, type Label } from "@/i18n/labels";
import { ApiError } from "@/lib/api";
import {
  recordingSupported,
  startRecording,
  type Recording,
} from "@/lib/wavRecorder";
import type {
  AssistantCard,
  AssistantReply,
  AssistantStatus,
  PendingAction,
  Transcript,
} from "@/types/api";
import { Button } from "@/components/ui/Button";
import { ActionCard } from "./ActionCard";
import { AssistantCards } from "./AssistantCards";

type Entry =
  | { id: string; role: "user"; text: string; voice: boolean }
  | {
      id: string;
      role: "assistant";
      text: string;
      cards: AssistantCard[];
      actions: PendingAction[];
    }
  | { id: string; role: "error"; label: Label | string };

const CONVERSATION_KEY = "baaki.assistant.conversation";
const MIC_EXPLAINED_KEY = "baaki.assistant.micExplained";
const MAX_RECORDING_SECONDS = 30;

type VoiceState = "idle" | "explain" | "recording" | "transcribing";

function errorLabel(caught: unknown): Label | string {
  if (caught instanceof ApiError) {
    if (caught.code === "assistant_busy" || caught.code === "too_many_requests") return labels.assistantBusy;
    if (caught.code === "offline") return caught.message;
    if (caught.code === "assistant_limit_reached") return labels.assistantLimit;
    if (caught.code === "assistant_failed") return labels.assistantFailed;
    if (
      caught.code === "transcription_failed" ||
      caught.code?.startsWith("audio_")
    )
      return labels.notUnderstood;
    return caught.message;
  }
  return labels.assistantFailed;
}

/** Text assistant (Phase 6). Optional — everything it does is also on the normal screens. */
export function AssistantChat() {
  const { t, language } = useLanguage();
  const api = useApi();
  const { base } = useBusiness();
  const {
    canSpeak,
    speakingId,
    speak,
    stop: stopSpeaking,
  } = useSpeech(language);
  const [voice, setVoice] = useState<VoiceState>("idle");
  const [micSupported, setMicSupported] = useState(false);
  const [micBlocked, setMicBlocked] = useState(false);
  const [level, setLevel] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const recordingRef = useRef<Recording | null>(null);
  const finishingRef = useRef(false);
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [remaining, setRemaining] = useState<number | null>(null);
  const [confirmingAll, setConfirmingAll] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    api<AssistantStatus>(`${base}/assistant/status`).then(
      (loaded) => {
        setStatus(loaded);
        setRemaining(loaded.remaining_today);
      },
      (caught: unknown) =>
        setStatusError(
          caught instanceof Error ? caught.message : String(caught),
        ),
    );
    // Continue a recent conversation in this tab (the server closes it after 30 idle minutes).
    setConversationId(sessionStorage.getItem(CONVERSATION_KEY));
    setMicSupported(recordingSupported());
  }, [api, base]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [entries, sending]);

  const send = useCallback(
    async (message: string, spoken = false) => {
      const trimmed = message.trim();
      if (!trimmed || sending) return;
      setText("");
      setSending(true);
      stopSpeaking();
      setEntries((current) => [
        ...current,
        { id: `u-${Date.now()}`, role: "user", text: trimmed, voice: spoken },
      ]);
      try {
        const reply = await api<AssistantReply>(`${base}/assistant/messages`, {
          method: "POST",
          body: {
            text: trimmed,
            conversation_id: conversationId ?? undefined,
            input_mode: spoken ? "voice" : "text",
          },
        });
        // Asked by voice → answered by voice too (when the phone has a voice for the language).
        if (spoken) speak(reply.message_id, reply.text);
        setConversationId(reply.conversation_id);
        sessionStorage.setItem(CONVERSATION_KEY, reply.conversation_id);
        setRemaining(reply.remaining_today);
        const replaced = new Set(reply.replaced_action_ids);
        setEntries((current) => [
          // Records this message prepared replace earlier ones still waiting.
          ...current.map((entry) =>
            entry.role === "assistant" &&
            entry.actions.some((action) => replaced.has(action.id))
              ? {
                  ...entry,
                  actions: entry.actions.map((action) =>
                    replaced.has(action.id)
                      ? { ...action, status: "cancelled" as const }
                      : action,
                  ),
                }
              : entry,
          ),
          {
            id: reply.message_id,
            role: "assistant",
            text: reply.text,
            cards: reply.cards,
            actions: reply.pending_actions,
          },
        ]);
      } catch (caught) {
        if (
          caught instanceof ApiError &&
          caught.code === "assistant_not_configured"
        ) {
          setStatus((current) =>
            current ? { ...current, configured: false } : current,
          );
        }
        setEntries((current) => [
          ...current,
          { id: `e-${Date.now()}`, role: "error", label: errorLabel(caught) },
        ]);
      } finally {
        setSending(false);
        inputRef.current?.focus();
      }
    },
    [api, base, conversationId, sending, speak, stopSpeaking],
  );

  // ── voice input ──

  const addError = useCallback((label: Label | string) => {
    setEntries((current) => [
      ...current,
      { id: `e-${Date.now()}`, role: "error", label },
    ]);
  }, []);

  const finishRecording = useCallback(async () => {
    const recording = recordingRef.current;
    if (!recording || finishingRef.current) return;
    finishingRef.current = true;
    recordingRef.current = null;
    setVoice("transcribing");
    try {
      const result = await recording.stop();
      if (!result || !result.heardSpeech || result.seconds < 0.4) {
        addError(labels.nothingHeard);
        return;
      }
      const transcript = await api<Transcript>(`${base}/assistant/transcribe`, {
        method: "POST",
        blob: result.wav,
      });
      if (!transcript.text) {
        addError(labels.nothingHeard);
        return;
      }
      setVoice("idle");
      // The transcript is shown as the user's message; if it's wrong, "Edit" puts it back in the box.
      await send(transcript.text, true);
    } catch (caught) {
      addError(errorLabel(caught));
    } finally {
      finishingRef.current = false;
      setVoice("idle");
      setLevel(0);
    }
  }, [addError, api, base, send]);

  const beginRecording = useCallback(async () => {
    stopSpeaking();
    try {
      const recording = await startRecording(MAX_RECORDING_SECONDS, {
        onLevel: setLevel,
        onAutoStop: () => void finishRecording(),
      });
      recordingRef.current = recording;
      setMicBlocked(false);
      setElapsed(0);
      setVoice("recording");
    } catch (caught) {
      setVoice("idle");
      if (
        caught instanceof DOMException &&
        (caught.name === "NotAllowedError" || caught.name === "SecurityError")
      ) {
        setMicBlocked(true);
        addError(labels.micDenied);
      } else {
        addError(labels.micUnavailable);
      }
    }
  }, [addError, finishRecording, stopSpeaking]);

  function micPressed() {
    if (micBlocked) {
      // Maybe it was allowed in settings since; try again (the browser decides).
      void beginRecording();
      return;
    }
    if (!localStorage.getItem(MIC_EXPLAINED_KEY)) {
      setVoice("explain");
      return;
    }
    void beginRecording();
  }

  function cancelRecording() {
    recordingRef.current?.cancel();
    recordingRef.current = null;
    setVoice("idle");
    setLevel(0);
  }

  useEffect(() => {
    if (voice !== "recording") return;
    const timer = setInterval(() => setElapsed((seconds) => seconds + 1), 1000);
    return () => clearInterval(timer);
  }, [voice]);

  // Leaving the page stops the microphone.
  useEffect(() => () => recordingRef.current?.cancel(), []);

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(text);
  }

  function editTranscript(value: string) {
    setText(value);
    inputRef.current?.focus();
  }

  function newChat() {
    sessionStorage.removeItem(CONVERSATION_KEY);
    setConversationId(null);
    setEntries([]);
  }

  function updateAction(entryId: string, updated: PendingAction) {
    setEntries((current) =>
      current.map((entry) =>
        entry.id === entryId && entry.role === "assistant"
          ? {
              ...entry,
              actions: entry.actions.map((action) =>
                action.id === updated.id ? updated : action,
              ),
            }
          : entry,
      ),
    );
  }

  /** Confirm every waiting record of one reply, one after another. */
  async function confirmAll(entryId: string, actions: PendingAction[]) {
    setConfirmingAll(entryId);
    try {
      for (const action of actions) {
        if (action.status !== "pending") continue;
        try {
          updateAction(
            entryId,
            await api<PendingAction>(
              `${base}/assistant/actions/${action.id}/confirm`,
              { method: "POST" },
            ),
          );
        } catch (caught) {
          if (
            caught instanceof ApiError &&
            (caught.code === "action_expired" ||
              caught.code === "action_cancelled")
          ) {
            updateAction(entryId, {
              ...action,
              status:
                caught.code === "action_expired" ? "expired" : "cancelled",
            });
            continue;
          }
          setEntries((current) => [
            ...current,
            { id: `e-${Date.now()}`, role: "error", label: errorLabel(caught) },
          ]);
          return;
        }
      }
    } finally {
      setConfirmingAll(null);
    }
  }

  if (statusError) return <Alert tone="error">{statusError}</Alert>;
  if (!status)
    return <p className="text-body text-ink-muted">{t(labels.loading)}</p>;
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
              <div className="ml-auto flex w-fit max-w-[85%] flex-col items-end gap-1">
                <p className="rounded-card rounded-br-sm bg-terracotta-700 px-4 py-2 text-body whitespace-pre-wrap text-white">
                  {entry.voice && (
                    <Mic
                      aria-label={t(labels.spokenMessage)}
                      className="mr-1.5 inline size-4 align-[-2px] opacity-80"
                    />
                  )}
                  {entry.text}
                </p>
                {entry.voice && (
                  <button
                    type="button"
                    onClick={() => editTranscript(entry.text)}
                    className="inline-flex min-h-11 items-center gap-1.5 px-2 text-caption text-terracotta-700"
                  >
                    <Pencil aria-hidden className="size-3.5" />
                    {t(labels.editTranscript)}
                  </button>
                )}
              </div>
            )}
            {entry.role === "assistant" && (
              <div className="flex flex-col gap-2">
                <div className="flex items-start gap-1">
                  <p className="flex w-fit max-w-[85%] items-start gap-2 rounded-card rounded-bl-sm bg-mint-100 px-4 py-2 text-body whitespace-pre-wrap">
                    <Bot
                      aria-hidden
                      className="mt-0.5 size-5 shrink-0 text-sage-700"
                    />
                    <span>{entry.text}</span>
                  </p>
                  {canSpeak && (
                    <button
                      type="button"
                      onClick={() =>
                        speakingId === entry.id
                          ? stopSpeaking()
                          : speak(entry.id, entry.text)
                      }
                      aria-label={t(
                        speakingId === entry.id
                          ? labels.stopSpeaking
                          : labels.playReply,
                      )}
                      className="flex size-11 shrink-0 items-center justify-center rounded-full text-sage-700"
                    >
                      {speakingId === entry.id ? (
                        <Square aria-hidden className="size-4" />
                      ) : (
                        <Volume2 aria-hidden className="size-5" />
                      )}
                    </button>
                  )}
                </div>
                {entry.cards.length > 0 && (
                  <AssistantCards cards={entry.cards} />
                )}
                {entry.actions.map((action) => (
                  <ActionCard
                    key={action.id}
                    action={action}
                    onChange={(updated) => updateAction(entry.id, updated)}
                  />
                ))}
                {entry.actions.filter((action) => action.status === "pending")
                  .length >= 2 && (
                  <Button
                    onClick={() => void confirmAll(entry.id, entry.actions)}
                    loading={confirmingAll === entry.id}
                    disabled={confirmingAll !== null}
                  >
                    {t(labels.confirmAll)} (
                    {
                      entry.actions.filter(
                        (action) => action.status === "pending",
                      ).length
                    }
                    )
                  </Button>
                )}
              </div>
            )}
            {entry.role === "error" && (
              <Alert tone="error">
                {typeof entry.label === "string" ? entry.label : t(entry.label)}
              </Alert>
            )}
          </li>
        ))}
        {voice === "transcribing" && (
          <li>
            <p className="ml-auto flex w-fit items-center gap-2 rounded-card bg-terracotta-700/80 px-4 py-2 text-body text-white">
              <Mic aria-hidden className="size-4 animate-pulse" />
              {t(labels.transcribing)}
            </p>
          </li>
        )}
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
        {voice === "explain" && (
          <div
            role="dialog"
            aria-labelledby="mic-explain-title"
            className="mb-2 rounded-card border-2 border-border-strong bg-surface p-4 shadow-md"
          >
            <p id="mic-explain-title" className="text-body-lg font-medium">
              {t(labels.micExplainTitle)}
            </p>
            <p className="mt-1 text-body">{t(labels.micExplainBody)}</p>
            <div className="mt-3 grid grid-cols-2 gap-3">
              <Button variant="secondary" onClick={() => setVoice("idle")}>
                {t(labels.cancel)}
              </Button>
              <Button
                onClick={() => {
                  localStorage.setItem(MIC_EXPLAINED_KEY, "1");
                  void beginRecording();
                }}
              >
                {t(labels.micContinue)}
              </Button>
            </div>
          </div>
        )}
        {voice === "recording" ? (
          <div
            className="flex items-center gap-2 rounded-card border-2 border-terracotta-700 bg-surface p-2 shadow-md"
            role="status"
          >
            <button
              type="button"
              onClick={cancelRecording}
              aria-label={t(labels.cancel)}
              className="flex size-12 shrink-0 items-center justify-center rounded-full text-ink-muted"
            >
              <X aria-hidden className="size-5" />
            </button>
            <div className="min-w-0 flex-1">
              <p className="flex items-center gap-2 text-body">
                <span
                  aria-hidden
                  className="size-2.5 shrink-0 animate-pulse rounded-full bg-error-600"
                />
                <span className="truncate">{t(labels.listening)}</span>
                <span className="tabular ml-auto text-caption text-ink-muted">
                  0:{String(elapsed).padStart(2, "0")}
                </span>
              </p>
              <div
                aria-hidden
                className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-sage-300/40"
              >
                <div
                  className="h-full rounded-full bg-terracotta-700 transition-[width] duration-100"
                  style={{ width: `${Math.round(level * 100)}%` }}
                />
              </div>
            </div>
            <button
              type="button"
              onClick={() => void finishRecording()}
              className="flex min-h-12 shrink-0 items-center gap-2 rounded-full bg-terracotta-700 px-4 text-body font-medium text-white"
            >
              <Square aria-hidden className="size-4" />
              {t(labels.stopRecording)}
            </button>
          </div>
        ) : (
          <div className="flex items-end gap-2 rounded-card border-2 border-border-strong bg-surface p-2 shadow-md">
            {micSupported && (
              <button
                type="button"
                onClick={micPressed}
                disabled={sending || voice !== "idle"}
                aria-label={t(labels.speak)}
                className={`flex size-12 shrink-0 items-center justify-center rounded-full border-2 disabled:opacity-50 ${
                  micBlocked
                    ? "border-border-strong text-ink-muted"
                    : "border-terracotta-700 text-terracotta-700"
                }`}
              >
                {micBlocked ? (
                  <MicOff aria-hidden className="size-5" />
                ) : (
                  <Mic aria-hidden className="size-5" />
                )}
              </button>
            )}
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
        )}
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
    {
      href: "/bookkeeping/new?type=sale",
      icon: ShoppingCart,
      label: labels.recordSale,
    },
    {
      href: "/bookkeeping/new?type=expense",
      icon: Wallet,
      label: labels.addExpense,
    },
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
            <Link
              href={href}
              className="flex min-h-24 flex-col items-start gap-2 rounded-card bg-surface p-4 shadow-sm"
            >
              <Icon aria-hidden className="size-6 text-terracotta-700" />
              <span className="text-body font-medium">{t(label)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
