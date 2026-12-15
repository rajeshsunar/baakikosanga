/**
 * Offline state for the banner (Phase 8): whether the device is offline, and
 * when the data on screen was last fetched live (set when the service worker
 * answers from its saved copy).
 */

type State = { offline: boolean; staleSince: number | null };

let state: State = { offline: false, staleSince: null };
const listeners = new Set<() => void>();

function set(next: Partial<State>) {
  const merged = { ...state, ...next };
  if (merged.offline === state.offline && merged.staleSince === state.staleSince) return;
  state = merged;
  listeners.forEach((listener) => listener());
}

export const offlineStore = {
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  get: () => state,
  serverState: { offline: false, staleSince: null } as State,
  /** A live answer arrived: online, nothing stale. */
  fresh: () => set({ offline: false, staleSince: null }),
  /** An answer came from the saved copy made at `at` (ms). Keeps the oldest. */
  stale: (at: number) => set({ offline: true, staleSince: state.staleSince ? Math.min(state.staleSince, at) : at }),
  /** The network failed and there was no saved copy. */
  failed: () => set({ offline: true }),
  setOnline: (online: boolean) => set(online ? { offline: false } : { offline: true }),
};

const CACHE_USER_KEY = "baaki.cache.user";

/** Saved API answers belong to one user: drop them when another signs in, or on sign-out. */
export async function clearSavedData(): Promise<void> {
  try {
    localStorage.removeItem(CACHE_USER_KEY);
    if ("caches" in window) await caches.delete("api");
  } catch {
    // Private mode or storage blocked: nothing to clear.
  }
}

export async function claimSavedDataFor(userId: string): Promise<void> {
  try {
    if (localStorage.getItem(CACHE_USER_KEY) !== userId) {
      if ("caches" in window) await caches.delete("api");
      localStorage.setItem(CACHE_USER_KEY, userId);
    }
  } catch {
    // ignore
  }
}
