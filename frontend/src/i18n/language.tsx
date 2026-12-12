"use client";

import { useCallback, useEffect, useSyncExternalStore } from "react";
import type { Label } from "@/i18n/labels";
import type { Language } from "@/types/api";

/**
 * The app shows ONE language at a time (Nepali or English).
 *
 * Source of truth: the signed-in user's saved profile language. SessionProvider
 * copies it here whenever /me loads. Before sign-in (login page) the choice
 * made on the phone is used. Default: Nepali.
 */

/** `t` passed to helpers that live outside a component. */
export type Translate = (label: Label) => string;

const STORAGE_KEY = "bks-language";
const listeners = new Set<() => void>();

function read(): Language {
  try {
    return localStorage.getItem(STORAGE_KEY) === "en" ? "en" : "ne";
  } catch {
    return "ne"; // storage blocked (private mode)
  }
}

export function setLanguage(language: Language): void {
  try {
    if (read() === language) return;
    localStorage.setItem(STORAGE_KEY, language);
  } catch {
    /* storage blocked — nothing to persist */
  }
  listeners.forEach((notify) => notify());
}

function subscribe(notify: () => void): () => void {
  listeners.add(notify);
  const onStorage = (event: StorageEvent) => event.key === STORAGE_KEY && notify();
  window.addEventListener("storage", onStorage); // other tabs
  return () => {
    listeners.delete(notify);
    window.removeEventListener("storage", onStorage);
  };
}

/** A record's name in each language: the Nepali name falls back to the English one. */
export function localName(item: { name: string; name_ne: string | null }): Label {
  return { ne: item.name_ne || item.name, en: item.name };
}

/** The current language, and `t(label)` → the text in that language. */
export function useLanguage() {
  // Server render and first paint use Nepali; the stored choice applies on hydration.
  const language = useSyncExternalStore(subscribe, read, () => "ne" as Language);

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  const t = useCallback((label: Label) => label[language], [language]);
  return { language, t, setLanguage };
}
