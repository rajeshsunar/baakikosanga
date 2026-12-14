"use client";

import { useCallback, useEffect, useState } from "react";
import type { Language } from "@/types/api";

/** Turn "रु 2,295.00" into words a voice reads well ("2295 रुपैयाँ"). */
export function spokenText(text: string, language: Language): string {
  const currency = language === "ne" ? "रुपैयाँ" : "rupees";
  const paisaWord = language === "ne" ? "पैसा" : "paisa";
  return text
    .replace(/(?:रु|Rs)\.?\s*(-?[\d,]+)(?:\.(\d{2}))?/g, (_, whole: string, paisa?: string) => {
      const amount = `${whole.replace(/,/g, "")} ${currency}`;
      return paisa && paisa !== "00" ? `${amount} ${Number(paisa)} ${paisaWord}` : amount;
    })
    .replace(/(\d),(\d)/g, "$1$2");
}

function findVoice(language: Language): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis.getVoices();
  return voices.find((voice) => voice.lang.toLowerCase().startsWith(language)) ?? null;
}

/**
 * Spoken replies with the phone's own text-to-speech (free, offline on most
 * phones). Only offered when the phone has a voice for the language — a Hindi
 * voice reading Nepali would mislead, so it isn't used as a stand-in.
 */
export function useSpeech(language: Language) {
  const [voice, setVoice] = useState<SpeechSynthesisVoice | null>(null);
  const [speakingId, setSpeakingId] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const update = () => setVoice(findVoice(language));
    update();
    window.speechSynthesis.addEventListener("voiceschanged", update);
    return () => {
      window.speechSynthesis.removeEventListener("voiceschanged", update);
      window.speechSynthesis.cancel();
    };
  }, [language]);

  const stop = useCallback(() => {
    window.speechSynthesis?.cancel();
    setSpeakingId(null);
  }, []);

  const speak = useCallback(
    (id: string, text: string) => {
      if (!voice) return;
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(spokenText(text, language));
      utterance.voice = voice;
      utterance.lang = voice.lang;
      utterance.onend = () => setSpeakingId((current) => (current === id ? null : current));
      utterance.onerror = utterance.onend;
      setSpeakingId(id);
      window.speechSynthesis.speak(utterance);
    },
    [language, voice],
  );

  return { canSpeak: voice !== null, speakingId, speak, stop };
}
