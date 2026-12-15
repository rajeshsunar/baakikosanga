/**
 * Client for the FastAPI backend.
 * Only NEXT_PUBLIC_ values may be read here — this code runs in the browser,
 * so it must never touch secret keys.
 */

import { offlineStore } from "@/lib/offline";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    /** Machine-readable code from the backend, e.g. "already_member". */
    public readonly code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** FastAPI errors come as {detail: string}, {detail: {code, message}} or a 422 list. */
async function toApiError(response: Response): Promise<ApiError> {
  let detail: unknown;
  try {
    detail = ((await response.json()) as { detail?: unknown }).detail;
  } catch {
    detail = undefined;
  }
  if (typeof detail === "string") return new ApiError(response.status, detail);
  if (detail && typeof detail === "object" && "message" in detail) {
    const { message, code } = detail as { message: string; code?: string };
    return new ApiError(response.status, message, code);
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { loc?: unknown[]; msg?: string };
    const field = first.loc?.at(-1);
    return new ApiError(response.status, field ? `${String(field)}: ${first.msg}` : (first.msg ?? "Invalid input"));
  }
  return new ApiError(response.status, `Request failed (${response.status})`);
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  /** Supabase access token; sent as a Bearer token. */
  token?: string;
  /** Extra headers, e.g. Idempotency-Key. */
  headers?: Record<string, string>;
  /** A file to send as-is (e.g. a voice recording), instead of a JSON body. */
  blob?: Blob;
  /** "blob" for files such as bill PDFs. */
  responseType?: "json" | "blob";
}

export async function apiRequest<T>(
  path: string,
  { method = "GET", body, blob, token, headers: extra, responseType = "json" }: RequestOptions = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: responseType === "blob" ? "*/*" : "application/json", ...extra };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (blob !== undefined) headers["Content-Type"] = blob.type || "application/octet-stream";
  if (token) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: blob ?? (body === undefined ? undefined : JSON.stringify(body)),
    });
  } catch {
    // No network (and, for reads, no saved copy). Saves are never queued:
    // say plainly that nothing was saved.
    offlineStore.failed();
    throw offlineError(method !== "GET");
  }
  const savedAt = response.headers.get("X-Baaki-Cached-At");
  if (savedAt && response.headers.get("X-Baaki-From-Cache")) offlineStore.stale(Number(savedAt));
  else offlineStore.fresh();
  if (!response.ok) throw await toApiError(response);
  if (response.status === 204) return undefined as T;
  if (responseType === "blob") return (await response.blob()) as T;
  return (await response.json()) as T;
}

function offlineError(write: boolean): ApiError {
  const english = typeof document !== "undefined" && document.documentElement.lang === "en";
  const message = write
    ? english
      ? "You're offline — this was not saved. Try again when you're connected."
      : "इन्टरनेट छैन — यो सेभ भएन। इन्टरनेट आएपछि फेरि गर्नुहोस्।"
    : english
      ? "You're offline and this hasn't been opened before."
      : "इन्टरनेट छैन, र यो पहिले खोलिएको थिएन।";
  return new ApiError(0, message, "offline");
}

/** Unauthenticated GET (health checks). */
export function apiGet<T>(path: string): Promise<T> {
  return apiRequest<T>(path);
}
