"use client";

import { useEffect } from "react";
import { API_URL } from "@/lib/api";
import { offlineStore } from "@/lib/offline";

/** Registers /sw.js in production builds and tracks the browser's online/offline events. */
export function ServiceWorker() {
  useEffect(() => {
    const online = () => offlineStore.setOnline(true);
    const offline = () => offlineStore.setOnline(false);
    window.addEventListener("online", online);
    window.addEventListener("offline", offline);
    if (!navigator.onLine) offline();

    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator) {
      // The backend's address tells the worker which reads it may keep a copy of.
      const script = `/sw.js?api=${encodeURIComponent(new URL(API_URL).origin)}`;
      navigator.serviceWorker.register(script, { scope: "/", updateViaCache: "none" }).catch(() => {
        // No worker (e.g. private mode): the app still works online.
      });
    }
    return () => {
      window.removeEventListener("online", online);
      window.removeEventListener("offline", offline);
    };
  }, []);
  return null;
}
