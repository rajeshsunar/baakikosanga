/**
 * Idempotency keys (docs/01 §3): one per *intent* — one tap of Confirm.
 * If the network drops after the server saved, retrying the same request
 * with the same key returns the original record instead of a duplicate.
 * A changed request gets a new key, so an edit after an error is not
 * mistaken for a retry.
 */

function randomUUID(): string {
  // crypto.randomUUID needs a secure context; a phone testing over the LAN
  // (http://192.168…) doesn't have one, so build a v4 UUID by hand there.
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

/** Returns the same key while the request body is unchanged. */
export function createIdempotencyKeeper() {
  let last: { body: string; key: string } | null = null;
  return (body: unknown): string => {
    const serialised = JSON.stringify(body);
    if (last?.body !== serialised) last = { body: serialised, key: randomUUID() };
    return last.key;
  };
}
