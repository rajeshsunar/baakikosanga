/**
 * Only allow redirects to paths on this site. Prevents "open redirect"
 * attacks where a crafted link like /login?next=https://evil.example
 * sends users elsewhere after signing in.
 */
export function safeNextPath(next: string | null | undefined, fallback = "/dashboard"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return fallback;
  return next;
}
